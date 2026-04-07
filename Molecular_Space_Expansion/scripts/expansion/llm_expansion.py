from __future__ import annotations

import logging
import sys
from pathlib import Path
from collections import defaultdict
from typing import Any, Dict, List, Optional

from rdkit import Chem

from .expansion_config import ExpansionConfig
from .chemistry_utils import (
    apply_rule_filters,
    assess_llm_seed_eligibility,
    canonicalize_smiles,
    classify_electrolyte_family,
)


logger = logging.getLogger(__name__)


def _build_qwen_extra_body(model_name: str) -> Dict[str, Any]:
    """
    Disable thinking mode explicitly for Qwen3.5-style models when supported
    by the OpenAI-compatible backend.
    """
    if "Qwen/Qwen3.5" in model_name:
        return {
            "enable_thinking": False,
            "chat_template_kwargs": {"enable_thinking": False},
        }
    return {}


def _save_llm_raw_response(
    raw_text: str,
    batch_index: int,
    config: ExpansionConfig,
) -> None:
    """
    Optionally persist raw LLM responses for debugging parse failures.
    """
    if not config.save_llm_raw_output or config.llm_raw_output_dir is None:
        return

    out_dir = Path(config.llm_raw_output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"batch_{batch_index:04d}.txt"
    out_path.write_text(raw_text, encoding="utf-8")


def _ensure_llm_rag_on_path() -> None:
    """
    Add the project root to sys.path so LLM_RAG_V3 can be imported
    as a package and keep its relative imports working.
    """
    this_file = Path(__file__).resolve()
    project_root = this_file.parents[3]
    if str(project_root) not in sys.path:
        sys.path.append(str(project_root))


_ensure_llm_rag_on_path()

try:
    from LLM_RAG_V3.src.llm_siliconflow import (  # type: ignore[import]
        create_siliconflow_client,
        call_qwen_vl_for_text,
        safe_parse_json_array,
    )
except Exception as exc:  # pragma: no cover - environment specific
    logger.warning(
        "Failed to import llm_siliconflow from LLM_RAG_V3.src: %s", exc
    )
    create_siliconflow_client = None  # type: ignore[assignment]
    call_qwen_vl_for_text = None  # type: ignore[assignment]
    safe_parse_json_array = None  # type: ignore[assignment]


def _select_expandable_seeds(
    seed_records: List[Dict[str, Any]],
    config: ExpansionConfig,
) -> List[Dict[str, Any]]:
    """
    Keep only seeds suitable for neutral organic molecule expansion.
    """
    eligible: List[Dict[str, Any]] = []
    skipped = 0
    for rec in seed_records:
        smiles = str(rec.get("smiles_canonical") or rec.get("smiles_raw") or "").strip()
        llm_expandable = rec.get("llm_expandable")
        if isinstance(llm_expandable, bool):
            if llm_expandable:
                eligible.append(rec)
            else:
                skipped += 1
            continue

        ok, _, _ = assess_llm_seed_eligibility(smiles, config)
        if ok:
            eligible.append(rec)
        else:
            skipped += 1

    logger.info(
        "Selected %d expandable seed(s) for LLM generation; skipped %d unsuitable seed(s).",
        len(eligible),
        skipped,
    )
    return eligible


def _build_seed_batches(
    seed_records: List[Dict[str, Any]],
    config: ExpansionConfig,
) -> List[List[Dict[str, Any]]]:
    """
    Group seeds by coarse electrolyte family, then batch within each family.
    """
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for rec in seed_records:
        family = str(
            rec.get("electrolyte_family")
            or classify_electrolyte_family(str(rec.get("smiles_canonical") or ""))
        )
        grouped[family].append(rec)

    batches: List[List[Dict[str, Any]]] = []
    batch_size = max(1, config.seeds_per_batch)
    for family in sorted(grouped.keys()):
        family_records = grouped[family]
        logger.info(
            "Preparing %d seed(s) in family '%s' for LLM batching.",
            len(family_records),
            family,
        )
        for start in range(0, len(family_records), batch_size):
            batches.append(family_records[start : start + batch_size])
    return batches


def build_expansion_prompt(
    seed_batch: List[Dict[str, Any]],
    config: ExpansionConfig,
    family: str,
) -> str:
    """
    Construct an English prompt for Qwen to expand fluorinated
    electrolyte candidates.
    """
    target_count = max(
        config.llm_min_candidates_per_batch,
        min(
            config.llm_max_candidates_per_batch,
            len(seed_batch) * config.llm_candidates_per_seed,
        ),
    )
    lines: List[str] = []
    lines.append(
        "You are an expert computational chemist for Li/Na battery electrolytes."
    )
    lines.append(
        "Generate fluorinated organic electrolyte candidates derived from the seed molecules."
    )
    lines.append("")
    lines.append(
        "Given validated literature seed molecules, propose realistic neutral organic molecules "
        "that could act as electrolyte solvents, co-solvents, or additives."
    )
    lines.append(
        f"The current seed batch belongs mainly to the electrolyte family: {family}."
    )
    lines.append(
        "Each proposal must be a chemically reasonable modification of one seed molecule."
    )
    lines.append(
        "Stay close to fluorinated carbonates, ethers, esters, nitriles, sulfones, acetals, "
        "and related neutral solvent-like molecules."
    )
    lines.append(
        "Constraints:"
    )
    lines.append(
        "1. Output only neutral, closed-shell, single-component organic molecules."
    )
    lines.append(
        "2. Allowed elements: C, H, O, F, N, S only."
    )
    lines.append(
        "3. No salts, no charged species, no radicals, no metal atoms, no isotopes."
    )
    lines.append(
        "4. No disconnected fragments, no wildcard atoms, no placeholder atoms."
    )
    lines.append(
        "5. Avoid hypervalent atoms and obviously unstable structures."
    )
    lines.append(
        "6. The SMILES must be syntactically valid, with balanced parentheses and valid ring closures."
    )
    lines.append(
        "7. Prefer molecules likely to be isolable and purchasable or at least chemically plausible."
    )
    lines.append(
        "8. Prefer moderate-sized molecules typically compatible with liquid electrolytes."
    )
    lines.append("")
    lines.append(
        f"Return exactly {target_count} candidate molecules if possible."
    )
    lines.append(
        "Use multiple seeds across the batch. Avoid duplicates and avoid simply copying a seed unchanged."
    )
    lines.append(
        "Stay close to the scaffold and functional-group neighborhood of the seed molecules in this batch."
    )
    lines.append(
        "Keep `design_rationale` short, ideally under 16 words."
    )
    lines.append(
        "Silently check each `new_smiles` for SMILES syntax validity and basic chemical plausibility."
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
        "Output format requirements:"
    )
    lines.append(
        "1. Return only a JSON array."
    )
    lines.append(
        "2. Do not include markdown fences, prose, comments, or explanations outside the JSON array."
    )
    lines.append(
        "3. Each JSON object must have exactly these keys: "
        '`parent_smiles`, `new_smiles`, `design_rationale`.'
    )
    lines.append(
        "4. `parent_smiles` must exactly match one of the provided seed SMILES."
    )
    lines.append(
        "5. `new_smiles` must be a new molecule, not identical to any seed."
    )
    lines.append(
        "6. Do not output thinking process, analysis, chain-of-thought, or any text before the JSON array."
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
    config: ExpansionConfig,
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
    extra_body = _build_qwen_extra_body(model_name)
    logger.info(
        "Using model %s with extra_body=%s",
        model_name,
        extra_body if extra_body else "{}",
    )

    expanded: List[Dict[str, Any]] = []
    counter = 0
    seed_smiles_set = {
        str(rec.get("smiles_canonical"))
        for rec in seed_records
        if rec.get("smiles_canonical")
    }
    seen_smiles = set(seed_smiles_set)
    eligible_seeds = _select_expandable_seeds(seed_records, config)
    if not eligible_seeds:
        logger.warning("No suitable seed molecules remained for LLM expansion.")
        return []

    batches = _build_seed_batches(eligible_seeds, config)
    indices = range(len(batches))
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

        batch = batches[i]
        family = str(batch[0].get("electrolyte_family") or "other") if batch else "other"
        prompt = build_expansion_prompt(batch, config, family)
        logger.info(
            "Requesting LLM expansion for batch %d (size %d, family=%s)",
            i,
            len(batch),
            family,
        )

        try:
            raw_text = call_qwen_vl_for_text(
                client=client,
                model=model_name,
                system_prompt="You are a careful computational chemist.",
                user_prompt=prompt,
                temperature=0.3,
                max_tokens=config.llm_max_tokens,
                extra_body=extra_body,
            )
        except Exception as exc:  # pragma: no cover - network specific
            logger.warning("LLM call failed for batch %d: %s", i, exc)
            continue

        _save_llm_raw_response(raw_text, i, config)
        logger.debug(
            "Batch %d raw response length: %d characters",
            i,
            len(raw_text),
        )
        if not raw_text.strip():
            logger.warning(
                "Batch %d returned empty text after response extraction. Check upstream choice debug logs.",
                i,
            )

        try:
            objs = safe_parse_json_array(raw_text)
        except Exception as exc:  # pragma: no cover
            logger.warning("Failed to parse LLM output for batch %d: %s", i, exc)
            continue

        logger.info(
            "Batch %d parsed %d JSON object(s) from LLM output.",
            i,
            len(objs),
        )
        if not objs:
            logger.warning(
                "Batch %d produced no parseable candidate objects.",
                i,
            )

        accepted_in_batch = 0
        duplicate_in_batch = 0
        invalid_in_batch = 0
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
            if not rdkit_parse_ok or canon is None:
                invalid_in_batch += 1
                continue
            if canon in seen_smiles or canon in seed_smiles_set:
                duplicate_in_batch += 1
                continue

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
                "electrolyte_family": family,
            }
            record.update(desc_pre)

            expanded.append(record)
            seen_smiles.add(canon)
            counter += 1
            accepted_in_batch += 1

        logger.info(
            "Batch %d accepted %d valid unique candidate(s); invalid=%d, duplicate=%d, cumulative total=%d.",
            i,
            accepted_in_batch,
            invalid_in_batch,
            duplicate_in_batch,
            counter,
        )

    logger.info("Generated %d expanded candidate molecules via LLM.", counter)
    return expanded


def run_llm_expansion(
    seed_records: List[Dict[str, Any]],
    config: ExpansionConfig,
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
