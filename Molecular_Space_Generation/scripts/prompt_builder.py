from __future__ import annotations

from typing import Any, Dict, List


def build_generation_prompt(
    strategy_rule: Dict[str, Any],
    cluster_rule: Dict[str, Any],
    seed_batch: List[Dict[str, Any]],
    target_count: int,
) -> str:
    lines: List[str] = []
    lines.append("You are an expert computational chemist designing fluorinated liquid-electrolyte molecules.")
    lines.append("Generate molecules close to the provided electrolyte seed space, not arbitrary chemistry.")
    lines.append("")
    lines.append(f"Strategy: {strategy_rule['strategy']} ({strategy_rule['name']})")
    lines.append(f"Target cluster: {cluster_rule['target_cluster']}")
    lines.append(f"Allowed edits: {', '.join(cluster_rule['allowed_edits'])}")
    lines.append(f"Forbidden boundaries: {', '.join(cluster_rule['forbidden_boundaries'])}")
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
    lines.append("- Keep design rationale short.")
    lines.append("")
    lines.append(f"Return exactly {target_count} candidates if possible.")
    lines.append("Seed molecules from the requested target cluster:")
    for row in seed_batch:
        lines.append(
            f"- {row['analysis_id']} | family={row['electrolyte_family']} | {row['smiles_canonical']}"
        )
    lines.append("")
    lines.append("JSON object keys: source_seed_ids, target_strategy, target_cluster, new_smiles, design_rationale")
    return "\n".join(lines)
