from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict

from .io_utils import mkdir_path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
GEN_DIR = PROJECT_ROOT / "Molecular_Space_Generation"
DEF_DIR = PROJECT_ROOT / "Molecular_Space_Definition"
CURRENT_SPACE_DIR = DEF_DIR / "outputs" / "space_analysis" / "current_822"
LEGACY_SPACE_DIR = DEF_DIR / "outputs" / "space_analysis" / "selected_best_methods"
DEFAULT_SPACE_DIR = CURRENT_SPACE_DIR if CURRENT_SPACE_DIR.exists() else LEGACY_SPACE_DIR
DEFAULT_SEED_CSV = DEFAULT_SPACE_DIR / "data" / "analysis_dataset.csv"
DEFAULT_LLM_PROVIDER = "openai_compatible"


def configured_llm_model() -> str:
    return os.environ.get("FLEX_LLM_MODEL") or "GLM-5"


@dataclass
class GenerationConfig:
    space_dir: Path = DEFAULT_SPACE_DIR
    seed_csv: Path = DEFAULT_SEED_CSV
    output_dir: Path = GEN_DIR / "outputs" / "generation"
    assets_dir: Path = GEN_DIR / "assets"
    docs_dir: Path = GEN_DIR / "docs"
    config_dir: Path = GEN_DIR / "configs"
    default_model: str = field(default_factory=configured_llm_model)
    progress: str = "auto"
    generator_backend: str = "template"
    selector_backend: str = "heuristic"
    strategy_mode: str = "legacy_abc"
    smiles_transformer_device: str = "auto"
    smiles_transformer_batch_size: int = 0
    preflight_model_assets: bool = True
    pubchem_validation: str = "auto"
    pubchem_timeout_sec: float = 15.0
    pubchem_max_retries: int = 3
    pubchem_rate_limit_sec: float = 0.25
    pubchem_workers: int = 4
    pubchem_stage_recovery_attempts: int = 2
    pubchem_circuit_breaker_errors: int = 25
    pubchem_circuit_breaker_cooldown_sec: float = 300.0
    filter_mode: str = "incremental"
    filter_retry_pending: bool = False
    filter_checkpoint_interval: int = 500
    keep_all_selected_above_target: bool = True
    target_unique: int = 20000
    oversample_factor: float = 4.5
    adaptive_generation: bool = False
    adaptive_exploration_fraction: float = 0.18
    max_candidates_per_prompt: int = 12
    prompt_seed_batch_size: int = 12
    llm_temperature: float = 0.25
    llm_provider: str = DEFAULT_LLM_PROVIDER
    llm_base_url: str = ""
    llm_api_key_env: str = ""
    llm_max_tokens: int = 3000
    llm_timeout_sec: float = 90.0
    llm_max_retries: int = 3
    llm_retry_base_sec: float = 5.0
    llm_rate_limit_sec: float = 2.0
    llm_workers: int = 1
    llm_enable_thinking: bool = False
    max_llm_rounds: int = 20
    early_stop_poor_rounds: bool = False
    early_stop_min_found_rate: float = 0.02
    early_stop_min_new_found: int = 20
    early_stop_patience: int = 2
    llm_raw_dedup: bool = True
    llm_yield_window_refills: int = 3
    llm_min_strategy_accept_rate: float = 0.03
    llm_low_yield_cap: int = 12
    llm_seed_rotation: bool = True
    llm_seed_usage_balancing: bool = True
    llm_prompt_variation: bool = True
    llm_diversity_focus: bool = True
    llm_batch_avoid_recent: int = 16
    adaptive_budget_mode: str = "balanced"
    adaptive_quota_mode: str = "strategy"
    refill_budget_mode: str = "stage_target"
    refill_min_budget: int = 0
    refill_budget_multiplier: float = 1.0
    dynamic_probe_per_strategy: int = 2
    dynamic_pause_patience: int = 3
    dynamic_pause_min_raw: int = 8
    dynamic_max_cluster_fraction: float = 0.30
    dynamic_productive_budget_fraction: float = 0.70
    dynamic_productive_cluster_slack: float = 0.35
    dynamic_depth_throttle: bool = True
    dynamic_local_throttle_min_multiplier: float = 0.25
    dynamic_local_throttle_yield_threshold: float = 0.08
    dynamic_local_throttle_collapse_threshold: float = 0.70
    dynamic_open_growth_multiplier: float = 1.35
    max_active_strategies_per_refill: int = 0
    coverage_reserve_fraction: float = 0.20
    exploration_reserve_fraction: float = 0.10
    strategy_pause_min_accept_rate: float = 0.03
    strategy_pause_patience: int = 2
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
        mkdir_path(path)
