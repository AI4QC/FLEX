from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from rdkit import Chem

from .phase1_config import Phase1Config
from .phase1_rdkit_utils import (
    apply_rule_filters,
    canonicalize_smiles,
)


logger = logging.getLogger(__name__)


def _ensure_llm_rag_on_path() -> None:
    """
    Add LLM_RAG_V3/src to sys.path so we can reuse the existing
    SiliconFlow client code.
    """
    this_file = Path(__file__).resolve()
    project_root = this_file.parents[2]
    llm_src = project_root / "LLM_RAG_V3" / "src"
    if str(llm_src) not in sys.path:
        sys.path.append(str(llm_src))


_ensure_llm_rag_on_path()

try:
    from llm_siliconflow import (  # type: ignore[import]
        create_siliconflow_client,
        call_qwen_vl_for_text,
        safe_parse_json_array,
    )
except Exception as exc:  # pragma: no cover - environment specific
    logger.warning(
        "Failed to import llm_siliconflow from LLM_RAG_V3/src: %s", exc
    )
    create_siliconflow_client = None  # type: ignore[assignment]
    call_qwen_vl_for_text = None  # type: ignore[assignment]
    safe_parse_json_array = None  # type: ignore[assignment]


def build_expansion_prompt(seed_batch: List[Dict[str, Any]]) -> str:
    """
    Construct an English prompt for Qwen to expand fluorinated
    electrolyte candidates.
    """
    lines: List[str] = []
    # Role and expertise
    lines.append(
        "You are an expert synthetic chemist, molecular design specialist, "
        "and electrolyte formulation expert for rechargeable Li and Na batteries."
    )
    lines.append(
        "You are helping to design fluorinated electrolyte molecules for "
        "Li/Na battery electrolytes."
    )
    lines.append("")
    lines.append(
        "You are given a small set of validated seed molecules with "
        "SMILES strings. Your task is to propose new, realistic "
        "organic molecules that could serve as electrolyte solvents, "
        "co-solvents, or additives."
    )
    lines.append(
        "Each new molecule should be designed by making chemically reasonable "
        "modifications to the given seeds: for example functional-group "
        "substitutions, chain-length changes, introduction or removal of "
        "fluorinated groups, or combinations of common solvent motifs."
    )
    lines.append(
        "Try to stay within the general design space of typical liquid "
        "electrolyte solvents and additives (carbonates, ethers, esters, "
        "nitriles, sulfones, fluorinated analogues, etc.), rather than "
        "inventing completely unrelated structures."
    )
    lines.append(
        "Avoid obviously unstable or hypervalent structures, and avoid "
        "charged salts or completely disconnected fragments. Aim for "
        "neutral organic molecules or very weakly polar ones that are "
        "reasonable as liquid electrolytes."
    )
    lines.append("")
    lines.append("Seed molecules (one per line: ID | name | SMILES):")
    for rec in seed_batch:
        sid = rec.get("id", "")
        name = rec.get("name", "")
        smiles = rec.get("smiles_canonical") or rec.get("smiles_raw") or ""
        lines.append(f"- {sid} | {name} | {smiles}")
    lines.append("")
    lines.append(
        "Please return a JSON array. Each element should have the keys "
        '`parent_smiles`, `new_smiles`, and `design_rationale`.'
    )
    lines.append(
        "Use `parent_smiles` to copy one of the given seed SMILES that "
        "you used as a starting point."
    )
    lines.append(
        "Example output (format only, not real chemistry):\n"
        '[{"parent_smiles": "O=C1OCC(F)O1", '
        '"new_smiles": "O=C1OCC(F)(F)O1", '
        '"design_rationale": "added one extra fluorine to increase '
        'oxidative stability"}]'
    )
    return "\n".join(lines)


def generate_expanded_candidates(
    seed_records: List[Dict[str, Any]],
    config: Phase1Config,
    model: Optional[str] = None,
    max_new: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Call Qwen via SiliconFlow to generate new candidate SMILES.
    """
    if create_siliconflow_client is None or call_qwen_vl_for_text is None:
        logger.warning(
            "LLM client is not available; skipping LLM expansion."
        )
        return []

    if safe_parse_json_array is None:
        logger.warning(
            "safe_parse_json_array is not available; skipping LLM expansion."
        )
        return []

    client = create_siliconflow_client()
    model_name = model or config.default_model

    expanded: List[Dict[str, Any]] = []
    counter = 0

    batch_size = max(1, config.seeds_per_batch)
    indices = range(0, len(seed_records), batch_size)
    # Optional progress bar over LLM batches.
    try:
        from tqdm import tqdm  # type: ignore[import]

        indices = tqdm(indices, desc="LLM expansion batches")
    except Exception:
        pass

    for i in indices:
        if config.max_new_candidates is not None and counter >= config.max_new_candidates:
            break
        if max_new is not None and counter >= max_new:
            break

        batch = seed_records[i : i + batch_size]
        prompt = build_expansion_prompt(batch)
        logger.info(
            "Requesting LLM expansion for batch %d (size %d)",
            i // batch_size,
            len(batch),
        )

        try:
            raw_text = call_qwen_vl_for_text(
                client=client,
                model=model_name,
                system_prompt="You are a careful computational chemist.",
                user_prompt=prompt,
                temperature=0.3,
                max_tokens=2048,
            )
        except Exception as exc:  # pragma: no cover - network specific
            logger.warning("LLM call failed for batch %d: %s", i // batch_size, exc)
            continue

        try:
            objs = safe_parse_json_array(raw_text)
        except Exception as exc:  # pragma: no cover
            logger.warning("Failed to parse LLM output for batch %d: %s", i // batch_size, exc)
            continue

        for obj in objs:
            if max_new is not None and counter >= max_new:
                break
            if config.max_new_candidates is not None and counter >= config.max_new_candidates:
                break

            new_smiles_raw = str(obj.get("new_smiles", "")).strip()
            if not new_smiles_raw:
                # Try common alternative keys
                new_smiles_raw = str(obj.get("smiles", "")).strip()
            if not new_smiles_raw:
                continue

            parent_smiles = str(
                obj.get("parent_smiles", "")
                or obj.get("seed_smiles", "")
            ).strip()
            if not parent_smiles and batch:
                # Fallback: use first seed in batch
                parent_smiles = (
                    batch[0].get("smiles_canonical")
                    or batch[0].get("smiles_raw")
                    or ""
                )

            design_rationale = str(
                obj.get("design_rationale", "")
                or obj.get("rationale", "")
            ).strip()

            canon = canonicalize_smiles(new_smiles_raw)
            rdkit_parse_ok = canon is not None and Chem.MolFromSmiles(canon) is not None

            rule_valid_pre, reasons_pre, desc_pre = apply_rule_filters(
                canon or new_smiles_raw, config
            )

            record: Dict[str, Any] = {
                "id": f"llm_{counter+1:06d}",
                "parent_id": batch[0].get("id") if batch else None,
                "source": "LLM_expansion",
                "parent_smiles": parent_smiles,
                "new_smiles_raw": new_smiles_raw,
                "smiles_canonical": canon,
                "design_rationale": design_rationale,
                "rdkit_parse_ok": rdkit_parse_ok,
                "rdkit_sanitize_ok": "sanitize_error" not in " ".join(reasons_pre),
                "element_ok": "forbidden_element" not in reasons_pre,
                "rule_valid_preliminary": rule_valid_pre,
                "rule_fail_reason_preliminary": ";".join(reasons_pre),
            }
            record.update(desc_pre)

            expanded.append(record)
            counter += 1

    logger.info("Generated %d expanded candidate molecules via LLM.", counter)
    return expanded


def run_llm_expansion(
    seed_records: List[Dict[str, Any]],
    config: Phase1Config,
    model: Optional[str] = None,
    max_new: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Public entry point used by the main pipeline.
    """
    return generate_expanded_candidates(
        seed_records=seed_records,
        config=config,
        model=model,
        max_new=max_new,
    )
