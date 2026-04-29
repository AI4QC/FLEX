from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[2]
GEN_DIR = PROJECT_ROOT / "Molecular_Space_Generation"
DEF_DIR = PROJECT_ROOT / "Molecular_Space_Definition"
DEFAULT_SPACE_DIR = DEF_DIR / "outputs" / "space_analysis" / "selected_best_methods"
DEFAULT_SEED_CSV = DEFAULT_SPACE_DIR / "data" / "analysis_dataset.csv"


@dataclass
class GenerationConfig:
    space_dir: Path = DEFAULT_SPACE_DIR
    seed_csv: Path = DEFAULT_SEED_CSV
    output_dir: Path = GEN_DIR / "outputs" / "generation"
    assets_dir: Path = GEN_DIR / "assets"
    docs_dir: Path = GEN_DIR / "docs"
    config_dir: Path = GEN_DIR / "configs"
    default_model: str = "Pro/MiniMaxAI/MiniMax-M2.5"
    progress: str = "auto"
    generator_backend: str = "template"
    selector_backend: str = "heuristic"
    smiles_transformer_device: str = "auto"
    smiles_transformer_batch_size: int = 0
    preflight_model_assets: bool = True
    pubchem_validation: str = "auto"
    pubchem_timeout_sec: float = 15.0
    pubchem_max_retries: int = 2
    pubchem_rate_limit_sec: float = 0.25
    target_unique: int = 20000
    oversample_factor: float = 4.5
    adaptive_generation: bool = False
    max_candidates_per_prompt: int = 12
    prompt_seed_batch_size: int = 12
    llm_temperature: float = 0.25
    llm_max_tokens: int = 3000
    llm_timeout_sec: float = 90.0
    llm_max_retries: int = 3
    llm_retry_base_sec: float = 5.0
    llm_rate_limit_sec: float = 2.0
    llm_workers: int = 1
    llm_enable_thinking: bool = False
    max_llm_rounds: int = 20
    resume: bool = True
    strategy_targets: Dict[str, int] = field(
        default_factory=lambda: {"A": 12000, "B": 6000, "C": 2000}
    )
    strategy_templates: Dict[str, Dict[str, object]] = field(
        default_factory=lambda: {
            "A": {
                "name": "conservative_expansion",
                "target_clusters": [2, 7, 9],
                "corroboration": {
                    "gnn": [1, 4, 6, 9],
                    "ecfp": [1, 3, 4],
                },
                "allowed_edits": [
                    "single_site_fluorination_shift",
                    "chain_length_tuning",
                    "branching_switch",
                    "ring_substituent_tuning",
                ],
                "forbidden_patterns": [
                    "salt_like_disconnection",
                    "polymer_repeat_unit",
                    "multi_fragment_output",
                ],
            },
            "B": {
                "name": "bridge_expansion",
                "target_clusters": [4, 6],
                "corroboration": {
                    "gnn": [5, 8, 9],
                    "ecfp": [4],
                },
                "allowed_edits": [
                    "ether_bridge_recombination",
                    "ester_carboxylate_grafting",
                    "carbonate_bridge_design",
                    "dual_seed_fragment_stitching",
                ],
                "forbidden_patterns": [
                    "high_charge_bridge",
                    "reactive_acyl_halide",
                    "multi_fragment_output",
                ],
            },
            "C": {
                "name": "frontier_exploration",
                "target_clusters": [1, 3, 5, 8],
                "corroboration": {
                    "gnn": [2, 3, 7, 10],
                    "ecfp": [],
                },
                "allowed_edits": [
                    "specialist_additive_scaffold_shift",
                    "high_fluorination_variation",
                    "heteroatom_motif_exploration",
                    "larger_fragment_replacement",
                ],
                "forbidden_patterns": [
                    "noise_cluster_copying",
                    "polymer_repeat_unit",
                    "multi_fragment_output",
                ],
            },
        }
    )


def make_default_config() -> GenerationConfig:
    return GenerationConfig()


def ensure_generation_dirs(config: GenerationConfig) -> None:
    for path in [
        config.output_dir,
        config.output_dir / "context",
        config.output_dir / "raw",
        config.output_dir / "filtered",
        config.output_dir / "mapped",
        config.output_dir / "final",
        config.output_dir / "reports",
        config.output_dir / "pubchem",
        config.output_dir / "llm_logs",
        config.output_dir / "llm_logs" / "prompts",
        config.output_dir / "llm_logs" / "responses",
        config.output_dir / "llm_logs" / "failures",
        config.output_dir / "checkpoints",
        config.assets_dir,
        config.docs_dir,
        config.config_dir,
    ]:
        path.mkdir(parents=True, exist_ok=True)
