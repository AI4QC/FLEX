from __future__ import annotations

import hashlib
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Set

import pandas as pd
from rdkit import Chem

from Molecular_Space_Definition.scripts.common.chemistry_utils import (
    canonicalize_smiles,
    classify_electrolyte_family,
    molecule_element_set,
    validate_neutral_single_component_smiles,
)

from .config import GenerationConfig
from .io_utils import path_exists, read_csv, write_csv
from .progress import ProgressBar
from .pubchem_validator import PubChemValidator


logger = logging.getLogger(__name__)

REACTIVE_SMARTS = [
    "[N-]=[N+]=N",
    "OO",
    "C(=O)Cl",
]

FILTER_SCHEMA_VERSION = "incremental_v1"
FILTER_ID_COLUMNS = ["raw_record_key", "filter_schema_version"]
FILTER_OUTPUT_COLUMNS = [
    "candidate_id",
    "source_seed_ids",
    "target_strategy",
    "target_cluster",
    "llm_reported_target_cluster",
    "new_smiles",
    "design_rationale",
    "generator_backend",
    "seed_smiles",
    "seed_family",
    "llm_batch_id",
    "llm_attempt",
    "llm_prompt_hash",
    "llm_response_chars",
    "llm_elapsed_sec",
    "generation_round",
    "raw_record_key",
    "filter_schema_version",
    "smiles_canonical",
    "rule_pass",
    "rule_fail_reason",
    "pubchem_checked",
    "pubchem_status",
    "pubchem_cids",
    "pubchem_error",
    "pubchem_query_smiles",
    "electrolyte_family",
    "mw",
    "n_atoms",
    "n_heavy_atoms",
    "formula_rdkit",
    "formal_charge",
    "n_fragments",
    "element_set",
]


def _filtered_path(config: GenerationConfig) -> Path:
    return config.output_dir / "filtered" / "candidates_filtered.csv"


def _raw_record_key(record: Dict[str, Any]) -> str:
    identity = {
        "candidate_id": str(record.get("candidate_id", "")),
        "llm_batch_id": str(record.get("llm_batch_id", "")),
        "target_strategy": str(record.get("target_strategy", "")),
        "target_cluster": str(record.get("target_cluster", "")),
        "new_smiles": str(record.get("new_smiles", "")),
        "source_seed_ids": record.get("source_seed_ids", []),
        "generator_backend": str(record.get("generator_backend", "")),
    }
    encoded = json.dumps(identity, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:24]


def _load_incremental_history(raw_records: List[Dict[str, Any]], config: GenerationConfig) -> tuple[pd.DataFrame | None, Set[str], Set[str]]:
    if str(getattr(config, "filter_mode", "incremental")).lower() != "incremental":
        return None, set(), set()
    path = _filtered_path(config)
    if not path_exists(path):
        return None, set(), set()
    try:
        history = read_csv(path)
    except Exception as exc:
        logger.warning("Incremental filter fallback to full rescan: cannot read existing filtered CSV: %s", exc)
        return None, set(), set()
    if history.empty or not set(FILTER_ID_COLUMNS).issubset(history.columns):
        logger.info("Incremental filter fallback to full rescan: existing filtered CSV has no incremental schema.")
        return None, set(), set()
    if set(history["filter_schema_version"].dropna().astype(str)) != {FILTER_SCHEMA_VERSION}:
        logger.info("Incremental filter fallback to full rescan: filter schema version changed.")
        return None, set(), set()

    current_keys = {_raw_record_key(record) for record in raw_records}
    history = history[history["raw_record_key"].astype(str).isin(current_keys)].copy()
    if len(history) > len(current_keys):
        logger.info("Incremental filter fallback to full rescan: filtered history is larger than current raw set.")
        return None, set(), set()
    if bool(getattr(config, "filter_retry_pending", False)) and "pubchem_status" in history.columns:
        pending_mask = history["pubchem_status"].fillna("").astype(str) == "pending"
        pending_count = int(pending_mask.sum())
        if pending_count:
            logger.info("Incremental filter will retry %d PubChem-pending rows.", pending_count)
            history = history.loc[~pending_mask].copy()
    elif "pubchem_status" in history.columns:
        pending_count = int((history["pubchem_status"].fillna("").astype(str) == "pending").sum())
        if pending_count:
            logger.info(
                "Incremental filter reuses %d PubChem-pending rows; pass --filter-retry-pending to recheck them.",
                pending_count,
            )
    history_keys = set(history["raw_record_key"].astype(str))
    seen_canonical = set(history["smiles_canonical"].dropna().astype(str)) if "smiles_canonical" in history else set()
    return history, history_keys, seen_canonical


def _write_filter_checkpoint(
    *,
    history_df: pd.DataFrame | None,
    rows: List[Dict[str, Any]],
    raw_records: List[Dict[str, Any]],
    config: GenerationConfig,
) -> None:
    new_df = pd.DataFrame(rows, columns=FILTER_OUTPUT_COLUMNS)
    if history_df is not None and not history_df.empty:
        df = pd.concat([history_df, new_df], ignore_index=True, sort=False)
    else:
        df = new_df
    if df.empty:
        return
    current_order = {_raw_record_key(record): idx for idx, record in enumerate(raw_records)}
    df["_raw_order"] = df["raw_record_key"].map(current_order)
    df = df.sort_values("_raw_order").drop(columns=["_raw_order"]).reset_index(drop=True)
    write_csv(df, _filtered_path(config))

SHORTHAND_PATTERNS = [
    re.compile(pattern, flags=re.IGNORECASE)
    for pattern in [
        r"CF3",
        r"CF2H",
        r"\bEt\b",
        r"\bPh\b",
        r"SiMe3",
        r"FCH2",
        r"F2C",
        r"CH\(",
        r"C\(F\)\(F\)H",
    ]
]


def _seed_descriptor_bounds(seed_df: pd.DataFrame) -> Dict[str, Dict[str, float]]:
    bounds: Dict[str, Dict[str, float]] = {}
    for strategy in {"A", "B", "C"}:
        subset = seed_df
        bounds[strategy] = {
            "mw_min": float(subset["mw"].quantile(0.05)),
            "mw_max": float(subset["mw"].quantile(0.95) * (1.15 if strategy == "C" else 1.05)),
            "heavy_min": float(subset["n_heavy_atoms"].quantile(0.05)),
            "heavy_max": float(subset["n_heavy_atoms"].quantile(0.95) + (4 if strategy == "C" else 2)),
        }
    return bounds


def _has_reactive_pattern(smiles: str) -> bool:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return True
    for smarts in REACTIVE_SMARTS:
        patt = Chem.MolFromSmarts(smarts)
        if patt is not None and mol.HasSubstructMatch(patt):
            return True
    return False


def _has_shorthand_notation(text: str) -> bool:
    if not text:
        return False
    return any(pattern.search(text) is not None for pattern in SHORTHAND_PATTERNS)


def _build_filter_row(
    record: Dict[str, Any],
    raw_key: str,
    canonical: str,
    reasons: List[str],
    desc: Dict[str, Any],
    local_rule_pass: bool,
    pubchem_result,
) -> Dict[str, Any]:
    if pubchem_result.status == "not_found":
        reasons.append("pubchem_not_found")
    elif pubchem_result.status == "pending":
        reasons.append("pubchem_pending")

    rule_pass = local_rule_pass and pubchem_result.status in {"found", "skipped_disabled"}
    return {
        **record,
        "raw_record_key": raw_key,
        "filter_schema_version": FILTER_SCHEMA_VERSION,
        "smiles_canonical": canonical,
        "rule_pass": bool(rule_pass),
        "rule_fail_reason": ";".join(dict.fromkeys(reasons)),
        "pubchem_checked": bool(pubchem_result.checked),
        "pubchem_status": pubchem_result.status,
        "pubchem_cids": ";".join(str(cid) for cid in pubchem_result.cids),
        "pubchem_error": pubchem_result.error,
        "pubchem_query_smiles": pubchem_result.query_smiles,
        "electrolyte_family": desc.get("electrolyte_family") or classify_electrolyte_family(canonical or ""),
        "mw": desc.get("mw"),
        "n_atoms": desc.get("n_atoms"),
        "n_heavy_atoms": desc.get("n_heavy_atoms"),
        "formula_rdkit": desc.get("formula_rdkit"),
        "formal_charge": desc.get("formal_charge"),
        "n_fragments": desc.get("n_fragments"),
        "element_set": desc.get("element_set"),
    }


def filter_candidates(raw_records: List[Dict[str, Any]], seed_df: pd.DataFrame, config: GenerationConfig) -> pd.DataFrame:
    descriptor_bounds = _seed_descriptor_bounds(seed_df)
    pubchem_validator = PubChemValidator(config)
    minimal_hard_filters = getattr(config, "strategy_mode", "legacy_abc") == "cluster"
    seed_canonical: Set[str] = set(seed_df["smiles_canonical"].dropna().astype(str))
    seed_element_union: Set[str] = set()
    for smiles in seed_canonical:
        mol = Chem.MolFromSmiles(smiles)
        if mol is not None:
            seed_element_union.update(molecule_element_set(mol))

    history_df, processed_keys, historical_seen = _load_incremental_history(raw_records, config)
    rows: List[Dict[str, Any]] = []
    seen: Set[str] = set(historical_seen)
    pass_count = int(history_df["rule_pass"].sum()) if history_df is not None and "rule_pass" in history_df else 0
    new_records = [
        record
        for record in raw_records
        if history_df is None or _raw_record_key(record) not in processed_keys
    ]
    if history_df is not None:
        logger.info(
            "Incremental filter reused %d existing rows and will scan %d new raw rows.",
            len(history_df),
            len(new_records),
        )
    checkpoint_interval = max(0, int(getattr(config, "filter_checkpoint_interval", 0)))
    processed_new = 0
    progress = ProgressBar("Filter", len(new_records), mode=getattr(config, "progress", "auto"))
    pending_local: List[Dict[str, Any]] = []
    for record in raw_records:
        raw_key = _raw_record_key(record)
        if history_df is not None and raw_key in processed_keys:
            continue
        strategy = str(record.get("target_strategy", ""))
        new_smiles = str(record.get("new_smiles", "")).strip()
        canonical = canonicalize_smiles(new_smiles)
        valid, reasons, desc = validate_neutral_single_component_smiles(canonical or new_smiles)

        if _has_shorthand_notation(new_smiles):
            reasons.append("shorthand_notation")
        if not canonical:
            reasons.append("canonicalization_failed")
        if canonical and canonical in seed_canonical:
            reasons.append("copied_seed")
        if canonical and canonical in seen:
            reasons.append("duplicate_candidate")
        if canonical and _has_reactive_pattern(canonical):
            reasons.append("reactive_pattern")

        if canonical:
            mol = Chem.MolFromSmiles(canonical)
            if mol is not None:
                candidate_elements = set(molecule_element_set(mol))
                if "F" not in candidate_elements:
                    reasons.append("missing_fluorine")
                element_subset_ok = candidate_elements.issubset(seed_element_union)
                if not minimal_hard_filters and not element_subset_ok:
                    reasons.append("outside_seed_element_space")

            bounds = descriptor_bounds.get(strategy, descriptor_bounds["A"])
            mw = float(desc.get("mw", 0.0))
            heavy = float(desc.get("n_heavy_atoms", 0.0))
            if not minimal_hard_filters and (mw < bounds["mw_min"] or mw > bounds["mw_max"]):
                reasons.append("mw_outside_strategy_envelope")
            if not minimal_hard_filters and (heavy < bounds["heavy_min"] or heavy > bounds["heavy_max"]):
                reasons.append("heavy_atoms_outside_strategy_envelope")

        local_rule_pass = valid and len(reasons) == 0
        if canonical:
            seen.add(canonical)

        pending_local.append(
            {
                "record": record,
                "raw_key": raw_key,
                "canonical": canonical or "",
                "reasons": reasons,
                "desc": desc,
                "local_rule_pass": local_rule_pass,
            }
        )
    workers = max(1, int(getattr(config, "pubchem_workers", 1)))
    if workers <= 1 or len(pending_local) <= 1:
        for item in pending_local:
            pubchem_result = pubchem_validator.validate(
                item["canonical"],
                local_rule_pass=bool(item["local_rule_pass"]),
            )
            row = _build_filter_row(
                item["record"],
                item["raw_key"],
                item["canonical"],
                list(item["reasons"]),
                item["desc"],
                bool(item["local_rule_pass"]),
                pubchem_result,
            )
            rows.append(row)
            if bool(row["rule_pass"]):
                pass_count += 1
            processed_new += 1
            if checkpoint_interval and processed_new % checkpoint_interval == 0:
                _write_filter_checkpoint(
                    history_df=history_df,
                    rows=rows,
                    raw_records=raw_records,
                    config=config,
                )
                logger.info("Filter checkpoint wrote %d newly scanned rows.", processed_new)
            progress.update(1, suffix=f"scan_pass={pass_count}")
    else:
        logger.info("PubChem validation will use %d workers with shared rate limiting.", workers)
        results_by_index: Dict[int, Any] = {}
        with ThreadPoolExecutor(max_workers=workers) as executor:
            future_to_index = {
                executor.submit(
                    pubchem_validator.validate,
                    item["canonical"],
                    bool(item["local_rule_pass"]),
                ): idx
                for idx, item in enumerate(pending_local)
            }
            for future in as_completed(future_to_index):
                idx = future_to_index[future]
                results_by_index[idx] = future.result()
                progress.update(1, suffix=f"pubchem_done={len(results_by_index)}")

        progress.close()
        progress = ProgressBar("FilterWrite", len(pending_local), mode=getattr(config, "progress", "auto"))
        for idx, item in enumerate(pending_local):
            row = _build_filter_row(
                item["record"],
                item["raw_key"],
                item["canonical"],
                list(item["reasons"]),
                item["desc"],
                bool(item["local_rule_pass"]),
                results_by_index[idx],
            )
            rows.append(row)
            if bool(row["rule_pass"]):
                pass_count += 1
            processed_new += 1
            if checkpoint_interval and processed_new % checkpoint_interval == 0:
                _write_filter_checkpoint(
                    history_df=history_df,
                    rows=rows,
                    raw_records=raw_records,
                    config=config,
                )
                logger.info("Filter checkpoint wrote %d newly scanned rows.", processed_new)
            progress.update(1, suffix=f"scan_pass={pass_count}")
    progress.close()

    _write_filter_checkpoint(
        history_df=history_df,
        rows=rows,
        raw_records=raw_records,
        config=config,
    )
    df = read_csv(_filtered_path(config))
    write_csv(df, _filtered_path(config))
    return df
