from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Set


PROJECT_ROOT = Path(__file__).resolve().parents[3]


@dataclass
class ExpansionConfig:
    """
    Configuration container for molecular expansion.

    All paths are stored as absolute Path objects to make the
    scripts robust to different working directories.
    """

    seed_jsonl: Path
    data_dir: Path
    base_mols_jsonl: Path
    expanded_raw_jsonl: Path
    candidates_csv: Path
    pubchem_cache_json: Path

    # LLM configuration
    default_model: str = "Qwen/Qwen2.5-72B-Instruct"
    seeds_per_batch: int = 20
    max_new_candidates: int | None = None
    llm_candidates_per_seed: int = 4
    llm_min_candidates_per_batch: int = 8
    llm_max_candidates_per_batch: int = 16
    llm_max_tokens: int = 2048
    save_llm_raw_output: bool = False
    llm_raw_output_dir: Path | None = None

    # RDKit rule thresholds
    allowed_elements: Set[str] = field(
        default_factory=lambda: {"C", "H", "O", "F"}
    )
    allow_nitrogen: bool = True
    allow_sulfur: bool = True
    mw_min: float = 50.0
    mw_max: float = 600.0
    n_atoms_min: int = 4
    n_atoms_max: int = 80

    # PubChem configuration
    pubchem_max_retries: int = 2
    pubchem_timeout: float = 10.0  # seconds
    max_pubchem_workers: int = 4


def make_default_expansion_config() -> ExpansionConfig:
    """
    Build an ExpansionConfig object with default project-relative paths.
    """
    seed_jsonl = (
        PROJECT_ROOT
        / "LLM_RAG_V3"
        / "results"
        / "clean_data_result"
        / "fluorinated_electrolytes_clean.jsonl"
    )

    data_dir = PROJECT_ROOT / "Molecular_Space_Expansion" / "data"
    base_mols_jsonl = data_dir / "base_molecules_canonical.jsonl"
    expanded_raw_jsonl = data_dir / "expanded_candidates_raw.jsonl"
    candidates_csv = data_dir / "candidates_with_feasibility.csv"
    pubchem_cache_json = data_dir / "pubchem_cache.json"
    llm_raw_output_dir = data_dir / "llm_raw_responses"

    config = ExpansionConfig(
        seed_jsonl=seed_jsonl,
        data_dir=data_dir,
        base_mols_jsonl=base_mols_jsonl,
        expanded_raw_jsonl=expanded_raw_jsonl,
        candidates_csv=candidates_csv,
        pubchem_cache_json=pubchem_cache_json,
        llm_raw_output_dir=llm_raw_output_dir,
    )

    # Optionally extend allowed elements with N and S.
    if config.allow_nitrogen:
        config.allowed_elements.add("N")
    if config.allow_sulfur:
        config.allowed_elements.add("S")

    return config

