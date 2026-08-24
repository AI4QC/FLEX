from __future__ import annotations

from typing import Any, Dict, List


def build_generation_prompt(
    strategy_rule: Dict[str, Any],
    cluster_rule: Dict[str, Any],
    seed_batch: List[Dict[str, Any]],
    target_count: int,
    feedback: Dict[str, Any] | None = None,
) -> str:
    feedback = feedback or {}
    mode = str(feedback.get("mode") or "balanced")
    lines: List[str] = []
    lines.append("You are an expert computational chemist designing fluorinated liquid-electrolyte molecules.")
    lines.append("Generate chemically valid fluorinated electrolyte-like molecules near or moderately beyond the provided seed space.")
    lines.append("")
    lines.append(f"Strategy: {strategy_rule['strategy']} ({strategy_rule['name']})")
    if strategy_rule.get("generation_depth"):
        lines.append(f"Generation depth: {strategy_rule['generation_depth']}")
    depth = str(strategy_rule.get("generation_depth") or "")
    if depth == "open":
        lines.append(f"Reference cluster: {cluster_rule['target_cluster']} (loose context only, not a required mapped target)")
    else:
        lines.append(f"Target cluster: {cluster_rule['target_cluster']}")
    lines.append(f"Generation mode: {mode}")
    diversity_focus = str(feedback.get("diversity_focus") or "").strip()
    if diversity_focus:
        lines.append(f"Batch diversity focus: {diversity_focus}")
    prompt_variation = str(feedback.get("prompt_variation") or "").strip()
    if prompt_variation:
        lines.append(f"Batch variation instruction: {prompt_variation}")
    lines.append(f"Strategy intent: {', '.join(cluster_rule['allowed_edits'])}")
    lines.append(f"Hard exclusions: {', '.join(cluster_rule['forbidden_boundaries'])}")
    lines.append(f"Cluster dominant families: {cluster_rule['dominant_families'] or 'unknown'}")
    lines.append(f"Cluster dominant roles: {cluster_rule['dominant_roles'] or 'unknown'}")
    lines.append(
        "Cluster scale: "
        f"size={cluster_rule['cluster_size']}, "
        f"fraction={cluster_rule['cluster_fraction']:.3f}, "
        f"median_mw={cluster_rule['median_mw']:.1f}, "
        f"median_n_fluorine={cluster_rule['median_n_fluorine']:.1f}"
    )
    lines.append("")
    if depth == "open":
        lines.append("Loose reference molecules from the sparse-space neighborhood:")
    else:
        lines.append("Target-cluster representative molecules:")
    for rep in cluster_rule["representative_examples"]:
        lines.append(
            f"- {rep['analysis_id']} | family={rep['electrolyte_family']} | {rep['smiles_canonical']}"
        )
    lines.append("")
    lines.append("Global rules:")
    lines.append("- Return only neutral, single-component, closed-shell molecules.")
    lines.append("- Output only a JSON array with the fixed keys.")
    lines.append("- Use full valid SMILES only. Do not use shorthand such as CF3, CF2H, Et, Ph, SiMe3, FCH2, or F2C.")
    lines.append("- Do not copy seed molecules unchanged.")
    lines.append("- Do not return any SMILES already listed in this prompt.")
    lines.append("- Make every returned candidate structurally distinct from the others in the same JSON array.")
    lines.append("- Prefer different valid structures across candidates; do not repeat one scaffold with only trivial notation changes.")
    lines.append("- Every candidate must contain at least one fluorine atom.")
    lines.append("- Keep design rationale short.")
    if mode == "known_analog":
        lines.append("- Prefer PubChem-like analogs close to the seeds, but you may change scaffold, linker, ring, chain, and fluorination pattern when chemically valid.")
    elif mode == "boundary_bridge":
        lines.append("- Build moderate analogs between seed motifs; scaffold changes are allowed if the molecule remains electrolyte-like.")
    elif mode == "blank_region_probe":
        lines.append("- Explore less-covered nearby chemistry; validity, neutrality, and PubChem-like realism matter more than any fixed edit recipe.")
        lines.append("- Do not stay too close to a single seed; vary the scaffold or heteroatom environment while keeping electrolyte relevance.")
    elif mode == "open_space_probe":
        lines.append("- Explore plausible PubChem-like chemistry in sparse mapped space; seed molecules are loose context, not templates.")
        lines.append("- Recombine motifs across nearby clusters when chemically reasonable, rather than only making local analogs.")
        lines.append("- Prefer candidates that could fill gaps between known clusters over candidates that are tiny edits of a seed.")
    if depth == "local":
        lines.append("- Generate local-neighborhood analogs that should map back to the target cluster; validated generated anchors may be used as new seeds.")
    elif depth == "boundary":
        lines.append("- Explore the target cluster boundary and adjacent valid electrolyte-like chemistry.")
    elif depth == "frontier":
        lines.append("- Controlled frontier exploration: use seeds as relevance context, then propose valid fluorinated electrolyte molecules that may map near, between, or just outside existing clusters.")
        lines.append("- Prefer moderate novelty in sparse edge regions: cross-motif recombination, alternative linkers, ring/open-chain swaps, heteroatom-neighborhood changes, and different fluorination placement are encouraged when still PubChem-like.")
        lines.append("- Avoid exact target-cluster optimization and direct seed analogs; aim for interpretable edge or neighboring sparse-region molecules.")
    elif depth == "open":
        lines.append("- Open exploration: treat the reference cluster only as a vocabulary of electrolyte motifs, not as a target to map back into.")
        lines.append("- Prefer PubChem-like molecules expected to land in gaps between clusters, adjacent sparse regions, or newly emerging subregions rather than rank-1 target-cluster analogs.")
        lines.append("- Make larger but chemically reasonable motif changes: combine motifs across families, change scaffold topology, alter heteroatom neighborhoods, vary fluorination placement, and switch between ring and open-chain forms.")
        lines.append("- Stay within valid neutral single-component fluorinated electrolyte chemistry; do not drift into salts, polymers, radicals, organometallic complexes, or implausible molecules.")
    if diversity_focus:
        lines.append("- Use the batch diversity focus as a suggestion, not a strict recipe; avoid repeating obvious prior analogs.")
    if prompt_variation:
        lines.append("- Use the batch variation instruction to avoid repeating the same seed transformations used in nearby batches.")
    lines.append("")
    successful_smiles = [str(value) for value in feedback.get("successful_smiles", []) if str(value).strip()]
    if successful_smiles:
        lines.append("Recent successful PubChem-found anchors; use them as style guides, not copies:")
        for smiles in successful_smiles[:10]:
            lines.append(f"- {smiles}")
        lines.append("")
    avoid_smiles = [str(value) for value in feedback.get("avoid_smiles", []) if str(value).strip()]
    if avoid_smiles:
        lines.append("Recent rejected SMILES to avoid exactly and avoid close repeats:")
        for smiles in avoid_smiles[:24]:
            lines.append(f"- {smiles}")
        lines.append("")
    global_avoid_smiles = [str(value) for value in feedback.get("global_avoid_smiles", []) if str(value).strip()]
    if global_avoid_smiles:
        lines.append("Previously seen generated SMILES; do not return these exactly:")
        for smiles in global_avoid_smiles[:48]:
            lines.append(f"- {smiles}")
        lines.append("")
    batch_avoid_smiles = [str(value) for value in feedback.get("batch_avoid_smiles", []) if str(value).strip()]
    if batch_avoid_smiles:
        lines.append("SMILES already emitted in nearby batches; avoid these exactly:")
        for smiles in batch_avoid_smiles[:24]:
            lines.append(f"- {smiles}")
        lines.append("")
    seed_anchor_smiles = [str(value) for value in feedback.get("seed_anchor_smiles", []) if str(value).strip()]
    if seed_anchor_smiles:
        if depth == "open":
            lines.append("Validated open-space anchors from previous rounds; use them as sparse-region style guides and do not copy them:")
        else:
            lines.append("Validated generated anchors from previous rounds; mutate these lightly and do not copy them:")
        for smiles in seed_anchor_smiles[:12]:
            lines.append(f"- {smiles}")
        lines.append("")
    lines.append(f"Return exactly {target_count} candidates if possible.")
    if depth == "open":
        lines.append("Loose seed-context molecules; use them to understand electrolyte relevance, not as templates to modify:")
    else:
        lines.append("Seed molecules from the requested target cluster:")
    for row in seed_batch:
        lines.append(
            f"- {row['analysis_id']} | family={row['electrolyte_family']} | {row['smiles_canonical']}"
        )
    lines.append("")
    lines.append("JSON object keys: source_seed_ids, target_strategy, target_cluster, new_smiles, design_rationale")
    return "\n".join(lines)
