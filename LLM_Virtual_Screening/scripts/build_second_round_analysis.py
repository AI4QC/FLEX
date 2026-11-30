"""Build audited Top20, union, consensus, and cross-round analysis tables."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from LLM_Virtual_Screening.scripts.build_model_benchmark_review_packet import (
    rank_model_candidates,
)


ROOT = Path(__file__).resolve().parents[2]
MODELS = ("claude", "gpt", "gemini", "qwen", "minimax")
PROMPTS = ("P1", "P2", "P3", "P4")
CARD_FIELDS = (
    "analysis_id", "name", "smiles_canonical", "formula", "roles",
    "electrolyte_family", "mw", "x", "y", "cluster_label",
    "dft_dataset_status", "dft_HOMO_eV", "dft_LUMO_eV", "dft_gap_eV",
    "dft_dipole_moment_debye", "dft_esp_max_kcal_mol",
    "dft_esp_min_kcal_mol", "dft_esp_variance_kcal2_mol2",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def card_values(card: dict[str, Any]) -> dict[str, Any]:
    return {field: card.get(field, "") for field in CARD_FIELDS}


def eligible(candidate: dict[str, Any]) -> bool:
    return (
        candidate.get("selection_category") == "dft_supported_shortlist"
        and candidate.get("intended_role") in {"additive", "possible_additive"}
    )


def load_cards(path: Path) -> dict[str, dict[str, Any]]:
    cards = {row["candidate_id"]: row for row in read_jsonl(path)}
    if len(cards) != 24_327:
        raise ValueError(f"expected 24,327 unique candidate cards, found {len(cards)}")
    return cards


def load_nominations(
    runtime_root: Path,
    accepted_root: Path,
    cards: dict[str, dict[str, Any]],
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    output: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for model in MODELS:
        model_dir = accepted_root / model
        manifest = read_json(model_dir / "manifest.json")
        index_path = model_dir / "accepted_parts.csv"
        if manifest["accepted_parts_csv_sha256"] != sha256(index_path):
            raise ValueError(f"accepted index hash mismatch: {model}")
        index = read_csv(index_path)
        if len(index) != 848 or len({(r["phase"], r["part"]) for r in index}) != 848:
            raise ValueError(f"accepted index coverage mismatch: {model}")
        for prompt in PROMPTS:
            nominations: list[dict[str, Any]] = []
            for row in (r for r in index if r["phase"] == prompt):
                selection_path = runtime_root / row["selection_path"]
                if sha256(selection_path) != row["selection_sha256"]:
                    raise ValueError(f"selection hash mismatch: {selection_path}")
                selection = read_json(selection_path)
                candidates = selection.get("candidates", [])
                innovation = {
                    str(item.get("candidate_id")): item
                    for item in selection.get("innovation_hypotheses", [])
                    if isinstance(item, dict) and item.get("candidate_id")
                }
                selected_count = len(candidates)
                for candidate in candidates:
                    if not eligible(candidate):
                        continue
                    candidate_id = str(candidate["candidate_id"])
                    if candidate_id not in cards:
                        raise ValueError(f"unknown candidate: {candidate_id}")
                    rank = int(candidate["rank"])
                    nominations.append(
                        {
                            "model": model,
                            "prompt": prompt,
                            "part": row["part"],
                            "candidate_id": candidate_id,
                            "llm_score_0to100": float(candidate["llm_score_0to100"]),
                            "local_rank": rank,
                            "selected_count": selected_count,
                            "normalized_local_rank": (selected_count - rank + 1) / selected_count,
                            "confidence": float(candidate.get("confidence") or 0),
                            "review_priority": candidate.get("review_priority", ""),
                            "score_basis": candidate.get("score_basis", ""),
                            "main_mechanism": candidate.get("main_mechanism", ""),
                            "evidence_used": ";".join(candidate.get("evidence_used") or []),
                            "why_it_may_help": candidate.get("why_it_may_help", ""),
                            "known_risks": candidate.get("known_risks", ""),
                            "risk_flags": ";".join(candidate.get("risk_flags") or []),
                            "missing_evidence": ";".join(candidate.get("missing_evidence") or []),
                            "innovation_statement": innovation.get(candidate_id, {}).get("statement", ""),
                            "innovation_basis": innovation.get(candidate_id, {}).get("basis", ""),
                            "innovation_validation_and_risk": innovation.get(candidate_id, {}).get("validation_and_risk", ""),
                            "source_selection_sha256": row["selection_sha256"],
                            **card_values(cards[candidate_id]),
                        }
                    )
            if len({row["candidate_id"] for row in nominations}) != len(nominations):
                raise ValueError(f"duplicate candidate nomination: {model}/{prompt}")
            output[model, prompt] = nominations
    return output


def ranking_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        -row["llm_score_0to100"],
        -row["normalized_local_rank"],
        -row["confidence"],
        row["candidate_id"],
    )


def build_top20(nominations: dict[tuple[str, str], list[dict[str, Any]]], top_n: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for prompt in PROMPTS:
        for model in MODELS:
            ranked = sorted(nominations[model, prompt], key=ranking_key)[:top_n]
            if len(ranked) != top_n:
                raise ValueError(f"fewer than {top_n} eligible candidates: {model}/{prompt}")
            for model_rank, row in enumerate(ranked, start=1):
                rows.append({**row, "model": model, "prompt": prompt, "model_rank": model_rank})
    return rows


def ranking_record(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "model_tag": row["model"],
        "candidate_id": row["candidate_id"],
        "llm_score_0to100": row["llm_score_0to100"],
        "normalized_rank_score": row["normalized_local_rank"],
        "confidence": row["confidence"],
        "rank": row["local_rank"],
        "selection_category": "dft_supported_shortlist",
        "review_priority": row["review_priority"],
        "intended_role": "additive",
        "risk_flags": row["risk_flags"],
        "candidate_batch_id": row["part"],
        "request_part": row["part"],
    }


def build_availability_top20(
    nominations: dict[tuple[str, str], list[dict[str, Any]]],
    cards: dict[str, dict[str, Any]],
    availability: dict[str, dict[str, str]],
    *,
    top_n: int,
    preselect_n: int,
    availability_weight: float,
) -> list[dict[str, Any]]:
    summary = {
        candidate_id: {**card, "smiles": card["smiles_canonical"]}
        for candidate_id, card in cards.items()
    }
    output: list[dict[str, Any]] = []
    preselected_candidates: set[str] = set()
    for prompt in PROMPTS:
        records = [
            ranking_record(row)
            for model in MODELS
            for row in nominations[model, prompt]
        ]
        preselected = rank_model_candidates(
            records,
            summary,
            MODELS,
            top_per_model=preselect_n,
            availability_by_candidate={},
            availability_weight=availability_weight,
        )
        if len(preselected) != len(MODELS) * preselect_n:
            raise ValueError(f"incomplete Top{preselect_n} preselection: {prompt}")
        allowed = {(row["model_tag"], row["candidate_id"]) for row in preselected}
        preselected_candidates.update(candidate_id for _, candidate_id in allowed)
        missing = sorted({candidate_id for _, candidate_id in allowed} - set(availability))
        if missing:
            raise ValueError(
                f"availability does not cover {prompt} Top{preselect_n}: {missing[:5]}"
            )
        weighted = rank_model_candidates(
            records,
            summary,
            MODELS,
            top_per_model=top_n,
            availability_by_candidate=availability,
            availability_weight=availability_weight,
            allowed_model_candidates=allowed,
        )
        source = {
            (row["model"], row["candidate_id"]): row
            for model in MODELS
            for row in nominations[model, prompt]
        }
        for row in weighted:
            original = source[row["model_tag"], row["candidate_id"]]
            output.append(
                {
                    **original,
                    "model": row["model_tag"],
                    "prompt": prompt,
                    "model_rank": row["model_rank"],
                    "model_rank_score_0to100": row["model_rank_score_0to100"],
                    "combined_score_0to100": row["combined_score_0to100"],
                    "availability_status": row["availability_status"],
                    "availability_score_0to5": row["availability_score_0to5"],
                }
            )
    extra = sorted(set(availability) - preselected_candidates)
    if extra:
        raise ValueError(f"availability contains candidates outside the Top{preselect_n} union: {extra[:5]}")
    return output


def build_unions(top20: list[dict[str, Any]], cards: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in top20:
        grouped[row["prompt"], row["candidate_id"]].append(row)
    rows: list[dict[str, Any]] = []
    for (prompt, candidate_id), votes in grouped.items():
        scores = [row["llm_score_0to100"] for row in votes]
        combined_scores = [float(row.get("combined_score_0to100", row["llm_score_0to100"])) for row in votes]
        model_scores = [float(row.get("model_rank_score_0to100", row["llm_score_0to100"])) for row in votes]
        normalized = [row["normalized_local_rank"] for row in votes]
        models = sorted(row["model"] for row in votes)
        rows.append(
            {
                "prompt": prompt,
                "candidate_id": candidate_id,
                "model_support": len(models),
                "supporting_models": ";".join(models),
                "mean_combined_score_0to100": round(statistics.mean(combined_scores), 6),
                "max_combined_score_0to100": max(combined_scores),
                "mean_model_rank_score_0to100": round(statistics.mean(model_scores), 6),
                "mean_llm_score_0to100": round(statistics.mean(scores), 6),
                "median_llm_score_0to100": round(statistics.median(scores), 6),
                "max_llm_score_0to100": max(scores),
                "mean_normalized_local_rank": round(statistics.mean(normalized), 6),
                "availability_status": votes[0].get("availability_status", ""),
                "availability_score_0to5": votes[0].get("availability_score_0to5", ""),
                **{f"selected_by_{model}": int(model in models) for model in MODELS},
                **card_values(cards[candidate_id]),
            }
        )
    rows.sort(
        key=lambda row: (
            PROMPTS.index(row["prompt"]),
            -row["model_support"],
            -row["mean_combined_score_0to100"],
            -row["max_combined_score_0to100"],
            -row["mean_llm_score_0to100"],
            -row["max_llm_score_0to100"],
            -row["mean_normalized_local_rank"],
            row["candidate_id"],
        )
    )
    return rows


def build_prompt_membership(unions: list[dict[str, Any]], cards: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    support = {(row["prompt"], row["candidate_id"]): row["model_support"] for row in unions}
    candidates = sorted({row["candidate_id"] for row in unions if row["model_support"] >= 3})
    return [
        {
            "candidate_id": candidate_id,
            **{f"{prompt}_votes": support.get((prompt, candidate_id), 0) for prompt in PROMPTS},
            **{f"{prompt}_consensus": int(support.get((prompt, candidate_id), 0) >= 3) for prompt in PROMPTS},
            **card_values(cards[candidate_id]),
        }
        for candidate_id in candidates
    ]


def build_cross_round(
    prompt_membership: list[dict[str, Any]],
    first_round: list[dict[str, str]],
    cards: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    first = {row["candidate_id"]: row for row in first_round}
    second = {row["candidate_id"]: row for row in prompt_membership}
    rows: list[dict[str, Any]] = []
    for candidate_id in sorted(set(first) | set(second)):
        p4_votes = int(second.get(candidate_id, {}).get("P4_votes", 0))
        first_votes = int(first.get(candidate_id, {}).get("model_support", 0))
        if first_votes >= 3 and p4_votes >= 3:
            status = "retained_first_to_p4"
        elif first_votes >= 3:
            status = "first_round_only"
        elif p4_votes >= 3:
            status = "new_in_p4"
        else:
            status = "other_second_round_prompt_consensus"
        rows.append(
            {
                "candidate_id": candidate_id,
                "first_round_blind_id": first.get(candidate_id, {}).get("blind_id", ""),
                "first_round_votes": first_votes,
                **{f"{prompt}_votes": int(second.get(candidate_id, {}).get(f"{prompt}_votes", 0)) for prompt in PROMPTS},
                "first_to_p4_status": status,
                **card_values(cards[candidate_id]),
            }
        )
    return rows


def records(path: Path) -> int:
    return max(0, sum(1 for _ in path.open(encoding="utf-8-sig")) - 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "LLM_Virtual_Screening/results/second_round")
    parser.add_argument("--candidate-cards", type=Path)
    parser.add_argument("--accepted-root", type=Path)
    parser.add_argument("--first-round-consensus", type=Path, required=True)
    parser.add_argument("--availability-csv", type=Path)
    parser.add_argument("--top-n", type=int, default=20)
    parser.add_argument("--preselect-n", type=int, default=200)
    parser.add_argument("--availability-weight", type=float, default=0.10)
    args = parser.parse_args()

    if not 0.0 <= args.availability_weight <= 1.0:
        raise ValueError("availability weight must be between 0 and 1")
    if args.top_n > args.preselect_n:
        raise ValueError("top-n cannot exceed preselection size")

    runtime_root = args.runtime_root.resolve()
    candidate_path = args.candidate_cards or runtime_root / "LLM_Virtual_Screening/data/candidate_pool/rebuilt_20260822/candidate_cards_v004.jsonl"
    accepted_root = args.accepted_root or runtime_root / "LLM_Virtual_Screening/reports/formal_campaign/accepted"
    output = args.output_dir.resolve()
    availability_path = (args.availability_csv or output / "availability.csv").resolve()
    cards = load_cards(candidate_path)
    first_round = read_csv(args.first_round_consensus)
    for row in first_round:
        if row["candidate_id"] not in cards:
            raise ValueError(f"first-round candidate absent from cards: {row['candidate_id']}")

    nominations = load_nominations(runtime_root, accepted_root, cards)
    availability_rows = read_csv(availability_path)
    availability = {
        row["candidate_id"]: row for row in availability_rows if row.get("candidate_id")
    }
    if len(availability) != len(availability_rows):
        raise ValueError("availability table contains empty or duplicate candidate IDs")
    if any(row.get("availability_status") == "annotation_error" for row in availability_rows):
        raise ValueError("availability table contains unresolved annotation errors")
    top20 = build_availability_top20(
        nominations,
        cards,
        availability,
        top_n=args.top_n,
        preselect_n=args.preselect_n,
        availability_weight=args.availability_weight,
    )
    unions = build_unions(top20, cards)
    consensus = [row for row in unions if row["model_support"] >= 3]
    membership = build_prompt_membership(unions, cards)
    cross_round = build_cross_round(membership, first_round, cards)
    p4_pool = [row for row in unions if row["prompt"] == "P4"]

    files: list[tuple[Path, list[dict[str, Any]], list[str]]] = [
        (output / "rankings/model_prompt_top20.csv", top20,
         ["prompt", "model", "model_rank", "part", "candidate_id", "model_rank_score_0to100", "combined_score_0to100", "availability_status", "availability_score_0to5", "llm_score_0to100", "local_rank", "selected_count", "normalized_local_rank", "confidence", "review_priority", *CARD_FIELDS, "score_basis", "main_mechanism", "evidence_used", "why_it_may_help", "known_risks", "risk_flags", "missing_evidence", "innovation_statement", "innovation_basis", "innovation_validation_and_risk", "source_selection_sha256"]),
        (output / "consensus/prompt_top20_union.csv", unions,
         ["prompt", "candidate_id", "model_support", "supporting_models", "mean_combined_score_0to100", "max_combined_score_0to100", "mean_model_rank_score_0to100", "availability_status", "availability_score_0to5", "mean_llm_score_0to100", "median_llm_score_0to100", "max_llm_score_0to100", "mean_normalized_local_rank", *[f"selected_by_{m}" for m in MODELS], *CARD_FIELDS]),
        (output / "consensus/prompt_consensus_ge3.csv", consensus,
         ["prompt", "candidate_id", "model_support", "supporting_models", "mean_combined_score_0to100", "max_combined_score_0to100", "mean_model_rank_score_0to100", "availability_status", "availability_score_0to5", "mean_llm_score_0to100", "median_llm_score_0to100", "max_llm_score_0to100", "mean_normalized_local_rank", *CARD_FIELDS]),
        (output / "comparisons/prompt_consensus_membership.csv", membership,
         ["candidate_id", *[f"{p}_votes" for p in PROMPTS], *[f"{p}_consensus" for p in PROMPTS], *CARD_FIELDS]),
        (output / "comparisons/cross_round_consensus.csv", cross_round,
         ["candidate_id", "first_round_blind_id", "first_round_votes", *[f"{p}_votes" for p in PROMPTS], "first_to_p4_status", *CARD_FIELDS]),
        (output / "expert_review/p4_review_pool_internal.csv", p4_pool,
         ["prompt", "candidate_id", "model_support", "supporting_models", "mean_combined_score_0to100", "max_combined_score_0to100", "mean_model_rank_score_0to100", "availability_status", "availability_score_0to5", "mean_llm_score_0to100", "median_llm_score_0to100", "max_llm_score_0to100", "mean_normalized_local_rank", *CARD_FIELDS]),
    ]
    for path, rows, fields in files:
        write_csv(path, rows, fields)

    summary = {
        "campaign_id": "sr2_v007_20260822_r1",
        "models": list(MODELS),
        "prompts": list(PROMPTS),
        "top_n_per_model_prompt": args.top_n,
        "preselection_n_per_model_prompt": args.preselect_n,
        "availability_weight": args.availability_weight,
        "model_rank_score": "0.70*llm_score + 0.20*normalized_local_rank*100 + 0.10*confidence*100",
        "combined_score": "(1-availability_weight)*model_rank_score + availability_weight*availability_score_0to5*20",
        "availability_candidates": len(availability_rows),
        "prompt_union_counts": {p: sum(row["prompt"] == p for row in unions) for p in PROMPTS},
        "prompt_consensus_ge3_counts": {p: sum(row["prompt"] == p for row in consensus) for p in PROMPTS},
        "p4_review_pool_count": len(p4_pool),
        "first_round_reference_count": len(first_round),
        "prompt_consensus_membership_count": len(membership),
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    artifacts = []
    for path, _, _ in files:
        artifacts.append({"path": path.relative_to(output).as_posix(), "records": records(path), "sha256": sha256(path)})
    artifacts.append({"path": "summary.json", "records": None, "sha256": sha256(output / "summary.json")})
    if availability_path.parent == output:
        artifacts.append(
            {
                "path": availability_path.name,
                "records": records(availability_path),
                "sha256": sha256(availability_path),
            }
        )
    for nested in ("expert_review/manifest.json", "figures/manifest.json"):
        nested_path = output / nested
        if nested_path.is_file():
            artifacts.append({"path": nested, "records": None, "sha256": sha256(nested_path)})
    manifest = {
        "schema_version": "second_round_analysis_v2",
        "source": {
            "candidate_cards_sha256": sha256(candidate_path),
            "accepted_composite_manifest_sha256": {m: sha256(accepted_root / m / "manifest.json") for m in MODELS},
            "first_round_consensus_sha256": sha256(args.first_round_consensus),
            "availability_sha256": sha256(availability_path),
        },
        "artifacts": artifacts,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
