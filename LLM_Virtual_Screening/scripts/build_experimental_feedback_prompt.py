"""Build frozen v007 prompt variants from v006 and reviewed feedback records."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE_PROMPT = ROOT / "LLM_Virtual_Screening/prompts/li_metal_additive_v006.jsonl"
DEFAULT_FEEDBACK = ROOT / "LLM_Virtual_Screening/configs/li_metal_additive_v007_feedback.json"
PROMPT_DIR = ROOT / "LLM_Virtual_Screening/prompts"
SCHEMA_PATH = "LLM_Virtual_Screening/schemas/llm_candidate_selection_li_v007.schema.json"
P4_SCHEMA_PATH = "LLM_Virtual_Screening/schemas/llm_candidate_selection_li_v007_p4.schema.json"
INSERT_MARKER = "Candidate cards will be inserted after this instruction."
OUTPUT_SHAPE_MARKER = "Return JSON in this exact shape:\n"


def load_single_jsonl(path: Path) -> dict[str, Any]:
    records = [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if len(records) != 1:
        raise ValueError(f"expected exactly one prompt record in {path}, found {len(records)}")
    return records[0]


def feedback_block(feedback: dict[str, Any], variant: str, harden_output: bool = False) -> tuple[str, str]:
    variants = feedback["variants"]
    if variant not in variants:
        raise ValueError(f"unknown variant {variant!r}; choose from {sorted(variants)}")
    spec = variants[variant]
    identity_is_private = variant in {"p3", "p4"} or harden_output
    guardrails = [
        "Output reliability guardrails:",
        "- Feedback records, when present, are calibration context, not selectable candidates. Output only candidate_id values present in the current Candidate cards.",
        "- For every selected candidate, copy candidate_id and smiles together from the same current card; never reconstruct either value from memory.",
        "- Return 12 to 20 candidate objects, never fewer than 12 and never more than 20. Each candidate_id and rank must be unique.",
        "- Do not emit duplicate-check rows, review placeholders, diagnostic candidates, invented suffixes, or any ID that is not an exact current-card candidate_id.",
        "- Every candidate object must contain exactly the schema keys with exact spelling. Use llm_score_0to100, never a substitute such as llm_score_0to50, llm_score_0to_score, llm_score_0to_size, or llm_score.",
        "- risk_flags must be a non-empty array. Use [\"none\"] only when no listed risk flag applies; never return an empty risk_flags array.",
        "- Before returning JSON, verify all selected IDs are current-card IDs, ranks are consecutive, and every schema-required outer and candidate key is present with its exact spelling, including self_check and known_risks.",
        "- Keep each rationale and risk statement concise while preserving candidate-specific evidence.",
    ]
    if variant == "p0":
        return spec["prompt_version"], "\n".join(guardrails)
    lines = [
        "Experimental-feedback calibration module (preliminary, candidate-specific):",
        f"Evidence status: {feedback['evidence_status']}.",
        f"Limitations: {feedback['limitations']}",
        "Exact feedback records:",
    ]
    for blind_id in spec["observation_ids"]:
        record = feedback["observations"][blind_id]
        if identity_is_private:
            identity = f"feedback_record_id={blind_id}; reference_smiles={record['smiles']}"
        else:
            identity = f"{blind_id}; candidate_id={record['candidate_id']}; smiles={record['smiles']}"
        lines.extend(
            [
                f"- {identity}; outcome={record['outcome']}.",
                f"  Observation: {record['observation']}",
                f"  Interpretation boundary: {record['interpretation_boundary']}",
            ]
        )
    if spec["include_human_insights"]:
        lines.append("Human-reviewed cross-case insights:")
        lines.extend(f"- {insight}" for insight in feedback["human_insights"])
    lines.extend(
        [
            "Feedback-use rules:",
            "1. Use these cases as directional calibration, not as hard structural filters or proof for an untested molecule.",
            (
                "2. For an exact reference_smiles match, the preliminary observation may be cited in evidence_used with the prefix experimental_feedback; retain its limitations."
                if identity_is_private
                else "2. For an exact candidate_id and exact SMILES match, the preliminary observation may be cited in evidence_used with the prefix experimental_feedback; retain its limitations."
            ),
            "3. For any analogue, cite only supplied candidate-card fields in evidence_used. Never copy experimental values or outcome labels from a feedback case to an analogue.",
            "4. Do not automatically select an exact feedback case, and do not automatically reject an analogue of a negative or mixed case.",
            "5. Explicitly balance controlled interphase formation against irreversible loss, high-current stability, voltage-window risk, concentration dependence, and possible anode-to-full-cell translation failure.",
            "6. Do not state a mechanistic hypothesis as an experimental fact and do not invent missing protocols, replicates, uncertainty, QC, or measurements.",
            "7. If a feedback identity exactly matches a current card by candidate_id plus SMILES or by reference_smiles, treat it as the same tested molecule, not an analogue; candidate-specific observed outcomes take precedence over cross-case insights.",
        ]
    )
    if identity_is_private:
        lines.extend(guardrails)
    if spec.get("include_innovation_hypotheses"):
        lines.extend(
            [
                "Controlled innovation module:",
                "- After completing the evidence-constrained ranking, provide 0 to 3 non-obvious but testable hypotheses bound to selected current-card candidates.",
                "- Each hypothesis must state the idea and expected role, cite its explicit structural/DFT evidence and approved design prior or feedback insight, and give one validation direction plus the key failure risk.",
                "- Phrase the statement as a possibility using may or could. Do not claim superior performance, outperforming behavior, reaction order, bond-energy change, or another unsupplied calculation as fact.",
                "- In basis, copy at least one explicit card field as field=value (for example dft.LUMO_eV=-1.2 or structural_family=ester). Field values must match the card; do not relabel structural_family. Keep inferred motifs and mechanisms in statement as hypotheses.",
                "- Allowed numeric evidence fields are dft.HOMO_eV, dft.LUMO_eV, dft.gap_eV, dft.dipole_moment_debye, dft.esp_max_kcal_mol, dft.esp_min_kcal_mol, dft.esp_variance_kcal2_mol2; basic_descriptors.mw, n_heavy_atoms, formal_charge, n_fluorine, n_oxygen, n_nitrogen, n_sulfur; and space_context.cluster_label or cluster_confidence.",
                "- Do not cite n_chlorine, n_bromine, another absent descriptor, or a differently capitalized field as candidate-card evidence.",
                "- If structural_family=other, describe visible atoms, bonds, or a generic heterocycle rather than assigning a new named or hybrid scaffold.",
                "- Innovation is optional and is not an automatic score bonus. Quality is more important than count: return fewer than 3, including 0, unless each hypothesis is distinct and grounded. Do not force a hypothesis, override basic chemical compatibility, invent measurements or literature facts, or propose a new molecule or SMILES.",
                "- Return these records only in the outer innovation_hypotheses array with candidate_id, statement, basis, and validation_and_risk.",
                "- Each innovation_hypotheses object must contain exactly those four keys; do not add smiles, score, confidence, mechanism, or other fields.",
            ]
        )
    if variant == "p4" and harden_output:
        lines.extend(
            [
                "Failed-batch output correction:",
                "- Apply the allowed-field list above literally; the previous output used an absent or mismatched field.",
            ]
        )
    return spec["prompt_version"], "\n".join(lines)


def add_p4_output_contract(user: str) -> str:
    required = "Required JSON keys: prompt_version, target, selection_mode, candidates, batch_diversity_note, scoring_summary, rejected_or_deprioritized_patterns, self_check."
    if required not in user:
        raise ValueError("base prompt is missing the required-keys contract")
    user = user.replace(required, required[:-1] + ", innovation_hypotheses.")
    if OUTPUT_SHAPE_MARKER not in user:
        raise ValueError("base prompt is missing the exact JSON shape")
    before, shape_and_after = user.split(OUTPUT_SHAPE_MARKER, 1)
    shape_line, after = shape_and_after.split("\n", 1)
    shape = json.loads(shape_line)
    shape["innovation_hypotheses"] = [
        {
            "candidate_id": "COPY_SELECTED_CANDIDATE_ID",
            "statement": "single-line non-obvious and testable hypothesis phrased with may or could",
            "basis": "single-line explicit card field=value basis with values copied from the card",
            "validation_and_risk": "single-line validation direction and key failure risk",
        }
    ]
    compact_shape = json.dumps(shape, ensure_ascii=False, separators=(",", ":"))
    return before + OUTPUT_SHAPE_MARKER + compact_shape + "\n" + after


def build_prompt(
    base: dict[str, Any], feedback: dict[str, Any], variant: str, harden_output: bool = False
) -> dict[str, Any]:
    prompt_version, module = feedback_block(feedback, variant, harden_output=harden_output)
    prompt = dict(base)
    # Delivery prompts are model-agnostic; the run registry must set the API model.
    prompt["model"] = None
    user = str(prompt["user"])
    if INSERT_MARKER not in user:
        raise ValueError(f"base prompt is missing insertion marker: {INSERT_MARKER}")
    user = user.replace("li_metal_additive_v006", prompt_version)
    if variant != "p0":
        exact_match = "exact reference_smiles match" if variant in {"p3", "p4"} or harden_output else "exact candidate_id and exact SMILES match"
        user = user.replace(
            "evidence_used must cite only explicit fields from structural_family, basic_descriptors, space_context, and dft.",
            f"evidence_used must cite only explicit fields from structural_family, basic_descriptors, space_context, and dft, except that an {exact_match} may also cite its supplied experimental_feedback record.",
        )
    user = user.replace(INSERT_MARKER, f"{module}\n\n{INSERT_MARKER}")
    if variant == "p4":
        user = add_p4_output_contract(user)
    prompt["user"] = user
    prompt["prompt_id"] = prompt_version
    prompt["expected_output_schema"] = P4_SCHEMA_PATH if variant == "p4" else SCHEMA_PATH
    prompt["notes"] = (
        f"Prompt-context variant {variant.upper()} derived from frozen v006. "
        "Candidate pool, card fields, output contract, temperature, and thinking-disabled setting are unchanged. "
        "The API model must be injected by the run registry."
        + " Output-only guardrails are enabled for formal runs."
    )
    return prompt


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=("p0", "p1", "p2", "p3", "p4"), required=True)
    parser.add_argument("--base-prompt", type=Path, default=DEFAULT_BASE_PROMPT)
    parser.add_argument("--feedback-json", type=Path, default=DEFAULT_FEEDBACK)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument(
        "--harden-output",
        action="store_true",
        help="Hide global feedback candidate IDs and add concise candidate-copy/schema guardrails.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    base = load_single_jsonl(args.base_prompt)
    feedback = json.loads(args.feedback_json.read_text(encoding="utf-8"))
    prompt = build_prompt(base, feedback, args.variant, harden_output=args.harden_output)
    output = args.output or PROMPT_DIR / f"li_metal_additive_v007_{args.variant}.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(prompt, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {prompt['prompt_id']}: {output}")


if __name__ == "__main__":
    main()
