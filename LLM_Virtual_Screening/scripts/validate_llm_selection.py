"""Validate constrained LLM virtual-screening outputs.

The validator checks the deterministic contract: selected IDs must come from
the supplied candidate batch, SMILES must be copied exactly, output count must
match the requested range, evidence use must not claim missing DFT fields or
MD/transport labels in the current DFT-only workflow, and the strict self-check
flags must be true.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]

DEFAULT_BATCH = ROOT / "LLM_Virtual_Screening/data/prompt_batches/li50.jsonl"
DEFAULT_OUTPUT_DIR = ROOT / "LLM_Virtual_Screening/reports/validation"
SCHEMA_DIR = ROOT / "LLM_Virtual_Screening/schemas"
STRICT_SCHEMA_PATHS = {
    "li_metal_additive_v006": SCHEMA_DIR / "llm_candidate_selection_li_v006.schema.json",
    "li_metal_additive_v007_p0": SCHEMA_DIR / "llm_candidate_selection_li_v007.schema.json",
    "li_metal_additive_v007_p1": SCHEMA_DIR / "llm_candidate_selection_li_v007.schema.json",
    "li_metal_additive_v007_p2": SCHEMA_DIR / "llm_candidate_selection_li_v007.schema.json",
    "li_metal_additive_v007_p3": SCHEMA_DIR / "llm_candidate_selection_li_v007.schema.json",
    "li_metal_additive_v007_p4": SCHEMA_DIR / "llm_candidate_selection_li_v007_p4.schema.json",
}

TARGET_ID = "long_life_li_metal_battery_additive"
SELECTION_MODE = "rank_from_supplied_candidate_cards"

REQUIRED_CANDIDATE_KEYS = {
    "rank",
    "candidate_id",
    "smiles",
    "intended_role",
    "main_mechanism",
    "evidence_used",
    "why_it_may_help",
    "known_risks",
    "risk_flags",
    "missing_evidence",
    "purchase_or_synthesis_note",
    "confidence",
}

OPTIONAL_CANDIDATE_KEYS = {
    "selection_category",
    "evidence_tier",
    "dft_action",
    "review_priority",
    "llm_score_1to5",
    "llm_score_0to100",
    "score_basis",
}

ALLOWED_CANDIDATE_KEYS = REQUIRED_CANDIDATE_KEYS | OPTIONAL_CANDIDATE_KEYS
ALLOWED_INTENDED_ROLES = {"additive", "possible_additive", "deprioritized_additive"}
ALLOWED_SELECTION_CATEGORIES = {
    "dft_supported_shortlist",
    "dft_priority_shortlist",
    "deprioritized_or_control",
}
ALLOWED_EVIDENCE_TIERS = {"complete_dft", "partial_dft", "missing_dft_structural_only"}
ALLOWED_DFT_ACTIONS = {"use_existing_dft", "prioritize_new_dft", "deprioritize_for_now"}
ALLOWED_REVIEW_PRIORITIES = {"high", "medium", "low", "control"}
ALLOWED_RISK_FLAGS = {
    "none",
    "over_reduction_lumo_too_low",
    "insufficient_reduction_lumo_too_high",
    "narrow_gap_oxidative_instability",
    "high_mw_formulation_risk",
    "excessive_fluorination_pfas",
    "toxic_or_moisture_sensitive_isocyanate",
    "halogen_corrosion_risk_br_i",
    "halogen_reactivity_or_corrosion_risk",
    "phenol_or_free_oh_li_reactivity",
    "hydrolytic_instability",
    "acidic_proton_or_salt_reactivity",
    "weak_sei_former_solvent_like",
    "aromatic_inert_or_poor_sei_pathway",
    "low_functional_density_alkyl_bulk",
    "unknown_purchasability",
}
REQUIRED_SELF_CHECK = {
    "all_candidate_ids_from_input",
    "all_smiles_copied_from_input",
    "no_new_molecules_proposed",
    "no_invented_dft_values",
    "risk_flags_assigned",
    "no_md_or_transport_evidence_used",
}
OPTIONAL_SELF_CHECK = {
    "llm_scores_assigned",
}


def load_strict_contract(path: Path) -> dict[str, Any]:
    """Load a checked-in schema as the field-contract authority."""
    schema = json.loads(path.read_text(encoding="utf-8"))
    candidate_schema = schema["properties"]["candidates"]["items"]
    self_check_schema = schema["properties"]["self_check"]
    innovation_schema = schema["properties"].get("innovation_hypotheses")
    contract = {
        "top_required": set(schema["required"]),
        "top_allowed": set(schema["properties"]),
        "candidate_required": set(candidate_schema["required"]),
        "candidate_allowed": set(candidate_schema["properties"]),
        "candidate_enums": {
            key: set(value.get("enum", value.get("items", {}).get("enum", [])))
            for key, value in candidate_schema["properties"].items()
            if "enum" in value or "enum" in value.get("items", {})
        },
        "self_check_required": set(self_check_schema["required"]),
        "self_check_allowed": set(self_check_schema["properties"]),
        "min_candidates": int(schema["properties"]["candidates"]["minItems"]),
        "max_candidates": int(schema["properties"]["candidates"]["maxItems"]),
    }
    if innovation_schema is not None:
        item_schema = innovation_schema["items"]
        contract["innovation"] = {
            "min_items": int(innovation_schema.get("minItems", 0)),
            "max_items": int(innovation_schema["maxItems"]),
            "required": set(item_schema["required"]),
            "allowed": set(item_schema["properties"]),
        }
    return contract


STRICT_CONTRACTS = {
    prompt_version: load_strict_contract(path)
    for prompt_version, path in STRICT_SCHEMA_PATHS.items()
}

MD_EVIDENCE_TERMS = {
    "md",
    "automd",
    "self_diffusion",
    "self-diffusion",
    "rdf",
    "radial distribution",
    "coordination number",
    "liquid density",
    "transport label",
}

RATIONALE_MD_TERMS = {
    "md",
    "automd",
    "self_diffusion",
    "self-diffusion",
    "rdf",
    "radial distribution",
    "transport label",
}

TRANSPORT_VALUE_PATTERN = re.compile(
    r"\b(diffusion|viscosity|conductivity|mobility)\b[^.;,]{0,40}\b[-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?",
    re.IGNORECASE,
)
INNOVATION_EVIDENCE_MARKERS = ("dft.", "basic_descriptors", "structural_family", "space_context")
INNOVATION_UNSUPPORTED_CERTAINTY = re.compile(
    r"\b(outperforms?|superior|proven|guarantees?|bond[- ](?:dissociation )?energy (?:is )?(?:lowered|reduced))\b",
    re.IGNORECASE,
)
INNOVATION_NUMERIC_FIELD = re.compile(
    r"\b(dft|basic_descriptors|space_context)\.([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(-?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
INNOVATION_FAMILY_FIELD = re.compile(r"\bstructural_family\s*=\s*([A-Za-z0-9_-]+)", re.IGNORECASE)


def innovation_basis_errors(basis: str, card: dict[str, Any], index: int) -> list[str]:
    errors: list[str] = []
    numeric_claims = INNOVATION_NUMERIC_FIELD.findall(basis)
    family_claims = INNOVATION_FAMILY_FIELD.findall(basis)
    if not numeric_claims and not family_claims:
        return [f"innovation hypothesis #{index} basis must copy at least one explicit field=value"]
    for group, key, raw_value in numeric_claims:
        container = card.get(group.lower())
        actual = container.get(key) if isinstance(container, dict) else None
        if not isinstance(actual, (int, float)) or isinstance(actual, bool):
            errors.append(f"innovation hypothesis #{index} cites unknown numeric field {group}.{key}")
            continue
        claimed = float(raw_value)
        tolerance = max(0.1, abs(float(actual)) * 0.001)
        if not math.isclose(claimed, float(actual), rel_tol=0.001, abs_tol=tolerance):
            errors.append(
                f"innovation hypothesis #{index} {group}.{key}={claimed:g} does not match card value {actual}"
            )
    actual_family = str(card.get("structural_family", ""))
    for claimed_family in family_claims:
        if claimed_family != actual_family:
            errors.append(
                f"innovation hypothesis #{index} structural_family={claimed_family} does not match card value {actual_family}"
            )
    return errors


def load_json_or_wrapped_content(path: Path) -> dict[str, Any]:
    safe_path = filesystem_path(path)
    if not safe_path.exists():
        raise FileNotFoundError(path)
    raw = safe_path.read_text(encoding="utf-8-sig").strip()
    if not raw:
        raise ValueError(f"empty output file: {path}")
    parsed = json.loads(raw)
    if isinstance(parsed, dict) and "choices" in parsed:
        content = parsed["choices"][0]["message"]["content"]
        return json.loads(content)
    if isinstance(parsed, dict) and "message" in parsed and isinstance(parsed["message"], dict):
        content = parsed["message"].get("content")
        if isinstance(content, str):
            return json.loads(content)
    if not isinstance(parsed, dict):
        raise ValueError("top-level LLM output must be a JSON object")
    return parsed


def load_candidate_cards(path: Path) -> dict[str, dict[str, Any]]:
    safe_path = filesystem_path(path)
    if not safe_path.exists():
        raise FileNotFoundError(path)
    cards: dict[str, dict[str, Any]] = {}
    with safe_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            card = json.loads(line)
            candidate_id = str(card["candidate_id"])
            cards[candidate_id] = card
    if not cards:
        raise ValueError(f"no candidate cards found in {path}")
    return cards


def check(condition: bool, errors: list[str], message: str) -> None:
    if not condition:
        errors.append(message)


def contains_md_evidence_claim(text: str) -> bool:
    lower = text.lower()
    return any(term in lower for term in MD_EVIDENCE_TERMS)


def contains_md_rationale_claim(text: str) -> bool:
    lower = text.lower()
    return any(term in lower for term in RATIONALE_MD_TERMS)


def validate_selection(
    selection: dict[str, Any],
    cards: dict[str, dict[str, Any]],
    min_candidates: int,
    max_candidates: int,
    target_id: str,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    check(selection.get("target") == target_id, errors, f"target must be {target_id!r}")
    check(selection.get("selection_mode") == SELECTION_MODE, errors, f"selection_mode must be {SELECTION_MODE!r}")
    prompt_version = str(selection.get("prompt_version", ""))
    check(bool(prompt_version), errors, "prompt_version is required")
    strict_contract = STRICT_CONTRACTS.get(prompt_version)
    is_strict = strict_contract is not None
    if prompt_version.startswith("li_metal_additive_v007") and not is_strict:
        errors.append(f"unsupported v007 prompt_version: {prompt_version!r}")
    if is_strict:
        check(selection.get("target") == TARGET_ID, errors, f"strict target must be {TARGET_ID!r}")
        missing_top = sorted(strict_contract["top_required"] - set(selection))
        extra_top = sorted(set(selection) - strict_contract["top_allowed"])
        if missing_top:
            errors.append(f"selection missing keys: {missing_top}")
        if extra_top:
            errors.append(f"selection has extra keys: {extra_top}")
        for key in ("batch_diversity_note", "scoring_summary"):
            if not isinstance(selection.get(key), str):
                errors.append(f"{key} must be a string")
        rejected = selection.get("rejected_or_deprioritized_patterns")
        if not isinstance(rejected, list) or any(not isinstance(item, str) for item in rejected):
            errors.append("rejected_or_deprioritized_patterns must be an array of strings")
    requires_llm_score_1to5 = prompt_version in {"li_metal_additive_v003", "li_metal_additive_v004"}
    requires_llm_score_0to100 = prompt_version in {"li_metal_additive_v005", *STRICT_CONTRACTS}
    requires_llm_scores = requires_llm_score_1to5 or requires_llm_score_0to100
    score_key = "llm_score_0to100" if requires_llm_score_0to100 else "llm_score_1to5"
    requires_md_self_check = prompt_version not in {
        "li_metal_additive_v004",
        "li_metal_additive_v005",
        *STRICT_CONTRACTS,
    }

    candidates = selection.get("candidates")
    check(isinstance(candidates, list), errors, "candidates must be an array")
    if not isinstance(candidates, list):
        candidates = []
    effective_min = strict_contract["min_candidates"] if is_strict else min_candidates
    effective_max = strict_contract["max_candidates"] if is_strict else max_candidates
    check(
        effective_min <= len(candidates) <= effective_max,
        errors,
        f"candidates length must be between {effective_min} and {effective_max}",
    )

    seen_ids: set[str] = set()
    seen_ranks: set[int] = set()
    for index, candidate in enumerate(candidates, start=1):
        if not isinstance(candidate, dict):
            errors.append(f"candidate #{index} must be an object")
            continue

        required_keys = strict_contract["candidate_required"] if is_strict else REQUIRED_CANDIDATE_KEYS
        allowed_keys = strict_contract["candidate_allowed"] if is_strict else ALLOWED_CANDIDATE_KEYS
        missing = sorted(required_keys - set(candidate))
        if requires_llm_scores and not is_strict:
            missing.extend(sorted({score_key, "score_basis"} - set(candidate)))
        extra = sorted(set(candidate) - allowed_keys)
        if missing:
            errors.append(f"candidate #{index} missing keys: {missing}")
        if extra:
            errors.append(f"candidate #{index} has extra keys: {extra}")

        rank = candidate.get("rank")
        if not isinstance(rank, int) or isinstance(rank, bool):
            errors.append(f"candidate #{index} rank must be integer")
        else:
            if rank < 1:
                errors.append(f"candidate #{index} rank must be at least 1")
            if rank in seen_ranks:
                errors.append(f"duplicate rank: {rank}")
            seen_ranks.add(rank)

        raw_candidate_id = candidate.get("candidate_id")
        if not isinstance(raw_candidate_id, str):
            errors.append(f"candidate #{index} candidate_id must be a string")
        candidate_id = str(raw_candidate_id or "")
        if not candidate_id:
            errors.append(f"candidate #{index} candidate_id is empty")
        elif candidate_id in seen_ids:
            errors.append(f"duplicate candidate_id: {candidate_id}")
        else:
            seen_ids.add(candidate_id)

        if candidate_id not in cards:
            errors.append(f"candidate_id not in supplied batch: {candidate_id}")
            expected_smiles = None
        else:
            expected_smiles = cards[candidate_id].get("smiles")
        if expected_smiles is not None and candidate.get("smiles") != expected_smiles:
            errors.append(
                f"SMILES mismatch for {candidate_id}: output {candidate.get('smiles')!r}, expected {expected_smiles!r}"
            )
        if not isinstance(candidate.get("smiles"), str):
            errors.append(f"{candidate_id} smiles must be a string")

        if candidate.get("intended_role") not in ALLOWED_INTENDED_ROLES:
            errors.append(f"{candidate_id} intended_role must be one of {sorted(ALLOWED_INTENDED_ROLES)}")

        selection_category = candidate.get("selection_category")
        evidence_tier = candidate.get("evidence_tier")
        dft_action = candidate.get("dft_action")
        review_priority = candidate.get("review_priority")
        enum_sets = strict_contract["candidate_enums"] if is_strict else {
            "selection_category": ALLOWED_SELECTION_CATEGORIES,
            "evidence_tier": ALLOWED_EVIDENCE_TIERS,
            "dft_action": ALLOWED_DFT_ACTIONS,
            "intended_role": ALLOWED_INTENDED_ROLES,
            "review_priority": ALLOWED_REVIEW_PRIORITIES,
            "risk_flags": ALLOWED_RISK_FLAGS,
        }
        for key, value in (
            ("selection_category", selection_category),
            ("evidence_tier", evidence_tier),
            ("dft_action", dft_action),
            ("review_priority", review_priority),
        ):
            if value is not None and value not in enum_sets[key]:
                errors.append(f"{candidate_id} {key} must be one of {sorted(enum_sets[key])}")

        for list_key in ("evidence_used", "missing_evidence"):
            value = candidate.get(list_key)
            if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                errors.append(f"{candidate_id} {list_key} must be an array of strings")
        risk_flags = candidate.get("risk_flags")
        if not isinstance(risk_flags, list) or not risk_flags:
            errors.append(f"{candidate_id} risk_flags must be a non-empty array")
        else:
            allowed_risk_flags = enum_sets["risk_flags"]
            unknown_flags = sorted(str(flag) for flag in risk_flags if str(flag) not in allowed_risk_flags)
            if unknown_flags:
                errors.append(f"{candidate_id} risk_flags contain unsupported values: {unknown_flags}")
            if "none" in risk_flags and len(risk_flags) > 1:
                errors.append(f"{candidate_id} risk_flags cannot mix 'none' with other flags")

        confidence = candidate.get("confidence")
        if (
            not isinstance(confidence, (int, float))
            or isinstance(confidence, bool)
            or not 0 <= float(confidence) <= 1
        ):
            errors.append(f"{candidate_id} confidence must be a number between 0 and 1")

        llm_score = candidate.get(score_key)
        if requires_llm_scores and llm_score is None:
            errors.append(f"{candidate_id} {score_key} is required for {prompt_version}")
        elif llm_score is not None:
            if not isinstance(llm_score, (int, float)) or isinstance(llm_score, bool):
                errors.append(f"{candidate_id} {score_key} must be numeric")
            elif requires_llm_score_0to100 and not 0 <= float(llm_score) <= 100:
                errors.append(f"{candidate_id} {score_key} must be a number between 0 and 100")
            elif not requires_llm_score_0to100 and not 1 <= float(llm_score) <= 5:
                errors.append(f"{candidate_id} {score_key} must be a number between 1 and 5")

        for text_key in [
            "main_mechanism",
            "why_it_may_help",
            "known_risks",
            "purchase_or_synthesis_note",
        ]:
            value = candidate.get(text_key)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{candidate_id} {text_key} must be a non-empty string")
        if "score_basis" in candidate and (
            not isinstance(candidate.get("score_basis"), str) or not candidate.get("score_basis", "").strip()
        ):
            errors.append(f"{candidate_id} score_basis must be a non-empty string when supplied")

        if candidate_id in cards:
            dft_status = cards[candidate_id].get("dft", {}).get("status")
            evidence_text = json.dumps(candidate.get("evidence_used", []), ensure_ascii=False).lower()
            rationale_text = json.dumps(
                {
                    "main_mechanism": candidate.get("main_mechanism"),
                    "score_basis": candidate.get("score_basis"),
                    "why_it_may_help": candidate.get("why_it_may_help"),
                    "known_risks": candidate.get("known_risks"),
                    "risk_flags": candidate.get("risk_flags"),
                    "purchase_or_synthesis_note": candidate.get("purchase_or_synthesis_note"),
                },
                ensure_ascii=False,
            )
            if dft_status == "missing" and "dft" in evidence_text:
                errors.append(f"{candidate_id} references DFT evidence even though DFT status is missing")
            if contains_md_evidence_claim(evidence_text):
                errors.append(f"{candidate_id} cites MD/transport fields as evidence in a DFT-only workflow")
            if contains_md_rationale_claim(rationale_text):
                errors.append(f"{candidate_id} uses MD-specific claims in a DFT-only workflow")
            if TRANSPORT_VALUE_PATTERN.search(evidence_text) or TRANSPORT_VALUE_PATTERN.search(rationale_text):
                errors.append(f"{candidate_id} claims a specific transport value in a DFT-only workflow")
            if selection_category == "dft_supported_shortlist" and dft_status == "missing":
                errors.append(f"{candidate_id} cannot be dft_supported_shortlist because DFT is missing")
            if evidence_tier == "complete_dft" and dft_status != "complete_sp_esp":
                errors.append(f"{candidate_id} evidence_tier complete_dft requires complete_sp_esp, got {dft_status}")
            if evidence_tier == "missing_dft_structural_only" and dft_status != "missing":
                warnings.append(f"{candidate_id} evidence_tier says missing DFT, but card DFT status is {dft_status}")
            if dft_action == "use_existing_dft" and dft_status == "missing":
                errors.append(f"{candidate_id} cannot use_existing_dft because DFT is missing")
            if dft_action == "prioritize_new_dft" and dft_status != "missing":
                warnings.append(f"{candidate_id} prioritize_new_dft used although DFT status is {dft_status}")

    if candidates and seen_ranks:
        expected_ranks = set(range(1, len(candidates) + 1))
        if seen_ranks != expected_ranks:
            message = f"ranks are not exactly 1..{len(candidates)}: {sorted(seen_ranks)}"
            if is_strict:
                errors.append(message)
            else:
                warnings.append(message)

    innovation_contract = strict_contract.get("innovation") if is_strict else None
    if innovation_contract is not None:
        hypotheses = selection.get("innovation_hypotheses")
        if not isinstance(hypotheses, list):
            errors.append("innovation_hypotheses must be an array")
        else:
            if not innovation_contract["min_items"] <= len(hypotheses) <= innovation_contract["max_items"]:
                errors.append(
                    "innovation_hypotheses length must be between "
                    f"{innovation_contract['min_items']} and {innovation_contract['max_items']}"
                )
            innovation_ids: set[str] = set()
            for index, hypothesis in enumerate(hypotheses, start=1):
                if not isinstance(hypothesis, dict):
                    errors.append(f"innovation hypothesis #{index} must be an object")
                    continue
                missing = sorted(innovation_contract["required"] - set(hypothesis))
                extra = sorted(set(hypothesis) - innovation_contract["allowed"])
                if missing:
                    errors.append(f"innovation hypothesis #{index} missing keys: {missing}")
                if extra:
                    errors.append(f"innovation hypothesis #{index} has extra keys: {extra}")
                candidate_id = hypothesis.get("candidate_id")
                if not isinstance(candidate_id, str) or not candidate_id:
                    errors.append(f"innovation hypothesis #{index} candidate_id must be a non-empty string")
                elif candidate_id not in seen_ids:
                    errors.append(f"innovation candidate_id must be selected in this output: {candidate_id}")
                elif candidate_id in innovation_ids:
                    errors.append(f"duplicate innovation candidate_id: {candidate_id}")
                else:
                    innovation_ids.add(candidate_id)
                for key in ("statement", "basis", "validation_and_risk"):
                    value = hypothesis.get(key)
                    if not isinstance(value, str) or not value.strip():
                        errors.append(f"innovation hypothesis #{index} {key} must be a non-empty string")
                statement = str(hypothesis.get("statement", ""))
                basis = str(hypothesis.get("basis", ""))
                if statement and not re.search(r"\b(may|could)\b", statement, re.IGNORECASE):
                    errors.append(f"innovation hypothesis #{index} statement must be phrased with may or could")
                if basis and not any(marker in basis.lower() for marker in INNOVATION_EVIDENCE_MARKERS):
                    errors.append(f"innovation hypothesis #{index} basis must cite an explicit candidate-card field")
                if INNOVATION_UNSUPPORTED_CERTAINTY.search(statement + " " + basis):
                    errors.append(f"innovation hypothesis #{index} contains an unsupported certainty claim")
                if basis and isinstance(candidate_id, str) and candidate_id in cards:
                    errors.extend(innovation_basis_errors(basis, cards[candidate_id], index))

    if requires_llm_score_0to100:
        scores_0to100 = [
            float(candidate["llm_score_0to100"])
            for candidate in candidates
            if isinstance(candidate, dict) and isinstance(candidate.get("llm_score_0to100"), (int, float))
        ]
        if len(scores_0to100) >= 2 and max(scores_0to100) - min(scores_0to100) < 10:
            warnings.append("llm_score_0to100 range is narrower than 10 points for this batch")

    self_check = selection.get("self_check")
    check(isinstance(self_check, dict), errors, "self_check must be an object")
    if isinstance(self_check, dict):
        required_self_check = (
            set(strict_contract["self_check_required"])
            if is_strict
            else set(REQUIRED_SELF_CHECK)
        )
        if not requires_md_self_check and not is_strict:
            required_self_check.discard("no_md_or_transport_evidence_used")
        missing = sorted(required_self_check - set(self_check))
        if requires_llm_scores and not is_strict and "llm_scores_assigned" not in self_check:
            missing.append("llm_scores_assigned")
        allowed_self_check = (
            strict_contract["self_check_allowed"]
            if is_strict
            else REQUIRED_SELF_CHECK | OPTIONAL_SELF_CHECK
        )
        extra = sorted(set(self_check) - allowed_self_check)
        if missing:
            errors.append(f"self_check missing keys: {missing}")
        if extra:
            errors.append(f"self_check has extra keys: {extra}")
        for key in sorted(required_self_check):
            if self_check.get(key) is not True:
                errors.append(f"self_check.{key} must be true")
        for key in sorted(OPTIONAL_SELF_CHECK if not is_strict else set()):
            if key in self_check and self_check.get(key) is not True:
                errors.append(f"self_check.{key} must be true when supplied")

    return {
        "valid": not errors,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "selected_count": len(candidates),
        "selected_candidate_ids": [str(candidate.get("candidate_id", "")) for candidate in candidates if isinstance(candidate, dict)],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("llm_output_json", type=Path)
    parser.add_argument("--candidate-batch-jsonl", type=Path, default=DEFAULT_BATCH)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report-name", default=None)
    parser.add_argument("--min-candidates", type=int, default=12)
    parser.add_argument("--max-candidates", type=int, default=20)
    parser.add_argument("--target-id", default=TARGET_ID)
    return parser.parse_args()


def filesystem_path(path: Path) -> Path:
    resolved = path.resolve()
    if os.name != "nt":
        return resolved
    text = str(resolved)
    if text.startswith("\\\\?\\"):
        return Path(text)
    if text.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + text.lstrip("\\"))
    return Path("\\\\?\\" + text)


def write_text_safely(path: Path, text: str) -> None:
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text(text, encoding="utf-8")


def main() -> None:
    args = parse_args()
    selection = load_json_or_wrapped_content(args.llm_output_json)
    cards = load_candidate_cards(args.candidate_batch_jsonl)
    report = validate_selection(selection, cards, args.min_candidates, args.max_candidates, args.target_id)

    report_name = args.report_name or f"{args.llm_output_json.stem}.validation.json"
    report_path = args.report_dir / report_name
    write_text_safely(report_path, json.dumps(report, indent=2, ensure_ascii=False))

    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not report["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
