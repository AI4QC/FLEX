from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from .commercial_check import check_commercial_availability
from .expansion_config import ExpansionConfig, make_default_expansion_config
from .expansion_io import load_seed_molecules, write_csv, write_jsonl
from .llm_expansion import run_llm_expansion
from .chemistry_utils import (
    apply_rule_filters,
    assess_llm_seed_eligibility,
    canonicalize_smiles,
    classify_electrolyte_family,
)


logger = logging.getLogger(__name__)


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build fluorinated electrolyte candidates and "
            "filter by chemical rules and commercial availability."
        )
    )
    parser.add_argument(
        "--seed-jsonl",
        type=str,
        default=None,
        help="Path to seed JSONL file "
        "(default: LLM_RAG_V3/results/clean_data_result/fluorinated_electrolytes_clean.jsonl)",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default=None,
        help="Directory for molecular expansion output data (default: Molecular_Space_Expansion/data).",
    )
    parser.add_argument(
        "--skip-llm",
        action="store_true",
        help="Skip LLM-based expansion and only process seed molecules.",
    )
    parser.add_argument(
        "--max-new",
        type=int,
        default=None,
        help="Maximum number of LLM-generated new candidates.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Override default Qwen model name.",
    )
    parser.add_argument(
        "--llm-seeds-per-batch",
        type=int,
        default=None,
        help="Override the number of seed molecules per LLM batch.",
    )
    parser.add_argument(
        "--llm-candidates-per-seed",
        type=int,
        default=None,
        help="Target number of proposed candidates per seed within a batch.",
    )
    parser.add_argument(
        "--llm-max-tokens",
        type=int,
        default=None,
        help="Override the max_tokens value for each LLM response.",
    )
    parser.add_argument(
        "--save-llm-raw",
        action="store_true",
        help="Save raw LLM responses for each batch under the data directory.",
    )
    parser.add_argument(
        "--skip-commercial",
        action="store_true",
        help="Skip PubChem-based commercial availability checks.",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        help="Logging level (DEBUG, INFO, WARNING, ERROR).",
    )
    return parser


def _configure_logging(level: str) -> None:
    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def _prepare_config(args: argparse.Namespace) -> ExpansionConfig:
    config = make_default_expansion_config()

    if args.data_dir:
        data_dir = Path(args.data_dir).resolve()
        config.data_dir = data_dir
        config.base_mols_jsonl = data_dir / "base_molecules_canonical.jsonl"
        config.expanded_raw_jsonl = data_dir / "expanded_candidates_raw.jsonl"
        config.candidates_csv = data_dir / "candidates_with_feasibility.csv"
        config.pubchem_cache_json = data_dir / "pubchem_cache.json"
        config.llm_raw_output_dir = data_dir / "llm_raw_responses"

    if args.seed_jsonl:
        config.seed_jsonl = Path(args.seed_jsonl).resolve()

    if args.max_new is not None:
        config.max_new_candidates = args.max_new

    if args.model:
        config.default_model = args.model

    if args.llm_seeds_per_batch is not None:
        config.seeds_per_batch = max(1, args.llm_seeds_per_batch)

    if args.llm_candidates_per_seed is not None:
        config.llm_candidates_per_seed = max(1, args.llm_candidates_per_seed)

    if args.llm_max_tokens is not None:
        config.llm_max_tokens = max(256, args.llm_max_tokens)

    if args.save_llm_raw:
        config.save_llm_raw_output = True

    return config


def load_and_canonicalize_seeds(config: ExpansionConfig) -> List[Dict[str, Any]]:
    """
    Load seed molecules and assign IDs and canonical SMILES.
    """
    raw_records = load_seed_molecules(config.seed_jsonl)

    # Optional progress bar over seed molecules.
    iterable = raw_records
    try:
        from tqdm import tqdm  # type: ignore[import]

        iterable = tqdm(raw_records, desc="Canonicalizing seed molecules")
    except Exception:
        pass

    base_records: List[Dict[str, Any]] = []

    for idx, rec in enumerate(iterable):
        smiles_raw = str(rec.get("smiles", "")).strip()
        if not smiles_raw:
            continue

        smiles_canon = canonicalize_smiles(smiles_raw) or smiles_raw
        mol_id = f"seed_{idx+1:04d}"

        name = rec.get("molecule_name") or rec.get("name") or ""
        formula = rec.get("formula", "")

        rule_valid, reasons, desc = apply_rule_filters(smiles_canon, config)
        llm_expandable, llm_reasons, llm_desc = assess_llm_seed_eligibility(
            smiles_canon, config
        )
        family = classify_electrolyte_family(smiles_canon)

        base_record: Dict[str, Any] = {
            "id": mol_id,
            "parent_id": mol_id,
            "source": "literature",
            "smiles_raw": smiles_raw,
            "smiles_canonical": smiles_canon,
            "name": name,
            "formula": formula,
            "from_dois": rec.get("dois", []),
            "roles": rec.get("roles", []),
            "rule_valid": rule_valid,
            "rule_fail_reason": ";".join(reasons),
            "llm_expandable": llm_expandable,
            "llm_seed_fail_reason": ";".join(llm_reasons),
            "electrolyte_family": family,
        }
        base_record.update(desc)
        base_record.update(llm_desc)
        base_records.append(base_record)

    logger.info("Prepared %d canonical seed molecules.", len(base_records))
    return base_records


def combine_and_deduplicate(
    seeds: List[Dict[str, Any]],
    expansions: List[Dict[str, Any]],
    config: ExpansionConfig,
) -> List[Dict[str, Any]]:
    """
    Combine seed and LLM-expanded molecules and deduplicate by
    canonical SMILES.
    """
    all_records = list(seeds) + list(expansions)
    unique: Dict[str, Dict[str, Any]] = {}

    for rec in all_records:
        smi = rec.get("smiles_canonical")
        if not smi:
            continue
        existing = unique.get(smi)
        if existing is None:
            unique[smi] = rec
            continue

        # Prefer literature (seed) records over LLM expansions.
        if existing.get("source") == "literature":
            continue
        if rec.get("source") == "literature":
            unique[smi] = rec
            continue
        # For two expansions with the same SMILES we simply keep the first.

    # Re-apply rule filters uniformly for all unique molecules.
    for rec in unique.values():
        smi = rec.get("smiles_canonical")
        rule_valid, reasons, desc = apply_rule_filters(smi, config)
        rec["rule_valid"] = rule_valid
        rec["rule_fail_reason"] = ";".join(reasons)
        rec.update(desc)

    logger.info("After deduplication, %d unique molecules remain.", len(unique))
    return list(unique.values())


def add_commercial_info(
    records: List[Dict[str, Any]],
    config: ExpansionConfig,
) -> None:
    """
    Enrich records in-place with commercial availability information.
    """
    smiles_list = [rec["smiles_canonical"] for rec in records if rec.get("smiles_canonical")]
    smiles_list = list(dict.fromkeys(smiles_list))  # unique order-preserving

    if not smiles_list:
        logger.info("No molecules to query for commercial availability.")
        return

    info_map = check_commercial_availability(smiles_list, config)

    for rec in records:
        smi = rec.get("smiles_canonical")
        info = info_map.get(smi, {})
        rec["has_pubchem"] = bool(info.get("has_pubchem", False))
        rec["cas_number"] = info.get("cas_number")
        rec["has_vendor_info"] = bool(info.get("has_vendor_info", False))
        rec["is_commercial"] = bool(info.get("is_commercial", False))


def build_final_dataframe(records: List[Dict[str, Any]]) -> pd.DataFrame:
    """
    Convert final candidate records to a tidy DataFrame.
    """
    df = pd.DataFrame.from_records(records)

    # Optional helper columns
    if "roles" in df.columns:
        df["seed_roles"] = df["roles"].apply(
            lambda x: ";".join(x) if isinstance(x, list) else ""
        )
    if "from_dois" in df.columns:
        df["from_dois"] = df["from_dois"].apply(
            lambda x: ";".join(x) if isinstance(x, list) else ""
        )

    # Define a sensible column order; keep unknown columns at the end.
    preferred = [
        "id",
        "parent_id",
        "source",
        "name",
        "smiles_canonical",
        "smiles_raw",
        "formula",
        "mw",
        "n_atoms",
        "n_heavy_atoms",
        "rule_valid",
        "rule_fail_reason",
        "has_pubchem",
        "cas_number",
        "has_vendor_info",
        "is_commercial",
        "seed_roles",
        "from_dois",
        "design_rationale",
    ]
    cols = [c for c in preferred if c in df.columns] + [
        c for c in df.columns if c not in preferred
    ]
    df = df.loc[:, cols]
    return df


def main(argv: list[str] | None = None) -> None:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.log_level)

    config = _prepare_config(args)
    logger.info("Using seed file: %s", config.seed_jsonl)
    logger.info("Data directory: %s", config.data_dir)
    logger.info(
        "LLM settings: model=%s, seeds_per_batch=%d, candidates_per_seed=%d, max_tokens=%d, save_raw=%s",
        args.model or config.default_model,
        config.seeds_per_batch,
        config.llm_candidates_per_seed,
        config.llm_max_tokens,
        config.save_llm_raw_output,
    )

    # Step 1: load and canonicalize seeds
    seeds = load_and_canonicalize_seeds(config)
    write_jsonl(seeds, config.base_mols_jsonl)

    # Step 2: LLM expansion (optional)
    if args.skip_llm:
        logger.info("Skipping LLM-based expansion as requested.")
        expansions: List[Dict[str, Any]] = []
    else:
        expansions = run_llm_expansion(
            seeds,
            config=config,
            model=args.model,
            max_new=args.max_new,
        )
        write_jsonl(expansions, config.expanded_raw_jsonl)

    # Step 3: combine and deduplicate
    combined = combine_and_deduplicate(seeds, expansions, config)

    # Step 4: commercial availability (optional)
    if args.skip_commercial:
        logger.info("Skipping commercial availability checks as requested.")
        for rec in combined:
            rec.setdefault("has_pubchem", False)
            rec.setdefault("cas_number", None)
            rec.setdefault("has_vendor_info", False)
            rec.setdefault("is_commercial", False)
    else:
        add_commercial_info(combined, config)

    # Step 5: build DataFrame and write CSV
    df = build_final_dataframe(combined)
    write_csv(df, config.candidates_csv)
    logger.info(
        "Molecular expansion completed. Final candidate table saved to %s",
        config.candidates_csv,
    )


if __name__ == "__main__":
    main()
