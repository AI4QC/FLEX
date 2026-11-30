from __future__ import annotations

from typing import Any, Dict, List

from .config import GenerationConfig
from .io_utils import write_json, write_markdown


GLOBAL_RULES = [
    "Return only neutral, single-component, closed-shell molecules that RDKit can parse and sanitize.",
    "Stay near the current electrolyte seed space; do not free-drift into unrelated chemistry.",
    "Do not output salts, metals, radicals, isotopic labels, wildcard atoms, placeholders, or multi-fragment molecules.",
    "Do not use chemistry shorthand such as CF3, CF2H, Et, Ph, SiMe3, FCH2, or F2C. Output full valid SMILES only.",
    "Avoid copying seed molecules unchanged.",
    "Return a strict JSON array with fixed keys: source_seed_ids, target_strategy, target_cluster, new_smiles, design_rationale.",
    "Keep design_rationale short and chemistry-focused.",
]


def _smiles_cluster_summary_map(context: Dict[str, Any]) -> Dict[int, Dict[str, Any]]:
    rows = context["cluster_summaries"]["smiles_transformer"]
    return {
        int(row["cluster_label"]): row
        for row in rows
    }


def _strategy_rule_section(strategy_key: str, spec: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    representatives = context["representatives"]["smiles_transformer"]
    cluster_summary_map = _smiles_cluster_summary_map(context)
    cluster_rules: List[Dict[str, Any]] = []

    for cluster_id in spec["target_clusters"]:
        summary = cluster_summary_map.get(int(cluster_id), {})
        reps = representatives.get(str(cluster_id), [])[:3]
        cluster_rules.append(
            {
                "target_cluster": int(cluster_id),
                "cluster_size": int(summary.get("size", 0) or 0),
                "cluster_fraction": float(summary.get("fraction", 0.0) or 0.0),
                "median_mw": float(summary.get("median_mw", 0.0) or 0.0),
                "median_n_fluorine": float(summary.get("median_n_fluorine", 0.0) or 0.0),
                "dominant_families": str(summary.get("dominant_families", "")),
                "dominant_roles": str(summary.get("dominant_roles", "")),
                "representative_examples": [
                    {
                        "analysis_id": row.get("analysis_id", ""),
                        "name": row.get("name", ""),
                        "smiles_canonical": row.get("smiles_canonical", ""),
                        "electrolyte_family": row.get("electrolyte_family", ""),
                    }
                    for row in reps
                ],
                "allowed_edits": list(spec["allowed_edits"]),
                "forbidden_boundaries": list(spec["forbidden_patterns"]),
            }
        )

    return {
        "strategy": strategy_key,
        "name": spec["name"],
        "generation_depth": spec.get("generation_depth"),
        "target_clusters": [int(cluster_id) for cluster_id in spec["target_clusters"]],
        "allowed_edits": list(spec["allowed_edits"]),
        "forbidden_patterns": list(spec["forbidden_patterns"]),
        "corroboration": spec["corroboration"],
        "cluster_rules": cluster_rules,
    }


def build_rulebook(context: Dict[str, Any], config: GenerationConfig) -> Dict[str, Any]:
    strategy_rules = [
        _strategy_rule_section(strategy_key, spec, context)
        for strategy_key, spec in config.strategy_templates.items()
    ]
    rulebook = {
        "global_rules": GLOBAL_RULES,
        "strategies": strategy_rules,
        "llm_output_schema": [
            "source_seed_ids",
            "target_strategy",
            "target_cluster",
            "new_smiles",
            "design_rationale",
        ],
    }
    write_json(rulebook, config.output_dir / "context" / "cluster_rulebook.json")
    write_json(
        {
            "target_unique": config.target_unique,
            "oversample_factor": config.oversample_factor,
            "strategy_targets": config.strategy_targets,
            "strategies": strategy_rules,
        },
        config.config_dir / "cluster_generation_plan.json",
    )
    write_markdown(_render_rulebook_markdown(rulebook), config.docs_dir / "electrolyte_smiles_rulebook.md")
    return rulebook


def _render_rulebook_markdown(rulebook: Dict[str, Any]) -> str:
    lines = ["# Electrolyte SMILES Rulebook", ""]
    lines.append("## Global Rules")
    for rule in rulebook["global_rules"]:
        lines.append(f"- {rule}")
    lines.append("")
    lines.append("## Strategy Rules")
    for strategy in rulebook["strategies"]:
        lines.append(f"### Strategy {strategy['strategy']} - {strategy['name']}")
        lines.append(f"- Target clusters: {', '.join(str(x) for x in strategy['target_clusters'])}")
        lines.append(f"- Allowed edits: {', '.join(strategy['allowed_edits'])}")
        lines.append(f"- Forbidden boundaries: {', '.join(strategy['forbidden_patterns'])}")
        for cluster in strategy["cluster_rules"]:
            lines.append(f"- Cluster {cluster['target_cluster']}")
            lines.append(f"  size={cluster['cluster_size']}, dominant_families={cluster['dominant_families']}")
            lines.append(f"  dominant_roles={cluster['dominant_roles']}")
            rep_text = "; ".join(
                f"{item['analysis_id']} `{item['smiles_canonical']}`"
                for item in cluster["representative_examples"]
            ) or "No representatives available."
            lines.append(f"  representatives={rep_text}")
        lines.append("")
    lines.append("## Output Schema")
    lines.append(
        "- JSON array with fixed keys: `source_seed_ids`, `target_strategy`, `target_cluster`, `new_smiles`, `design_rationale`."
    )
    return "\n".join(lines) + "\n"
