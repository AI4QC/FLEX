from __future__ import annotations

import tempfile
import sys
import unittest
import http.client
import json
from collections import Counter
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from Molecular_Space_Definition.src.analysis import space_analysis
from Molecular_Space_Generation.src.config import (
    GenerationConfig,
    ensure_generation_dirs,
    make_default_config,
)
from Molecular_Space_Generation.src.adaptive_strategy import (
    build_adaptive_round_metrics,
    build_adaptive_strategy_targets,
    build_dynamic_refill_targets,
    build_llm_yield_metrics,
    build_prompt_feedback,
)
from Molecular_Space_Generation.src.context_builder import build_generation_context
from Molecular_Space_Generation.src.filters import filter_candidates
from Molecular_Space_Generation.src.generator import (
    _build_seed_pool,
    _balance_seed_usage,
    _make_batch_tasks,
    _mix_generated_anchors,
    _rotate_rows,
    _template_generate_for_strategy,
    _normalize_source_seed_ids,
    create_chat_client,
    generate_candidates,
)
from Molecular_Space_Generation.src.build_iteration_seed_space import build_iteration_seed_space
from Molecular_Space_Generation.src.io_utils import resolve_io_path
from Molecular_Space_Generation.src.pipeline import build_arg_parser, run_pipeline
from Molecular_Space_Generation.src.pipeline import _prepare_config
from Molecular_Space_Generation.src.prompt_builder import build_generation_prompt
from Molecular_Space_Generation.src.pubchem_validator import PubChemValidationResult
from Molecular_Space_Generation.src import pubchem_validator
from Molecular_Space_Generation.src.rulebook_builder import build_rulebook
from Molecular_Space_Generation.src.selector import select_candidates
from Molecular_Space_Generation.src.space_data import (
    load_seed_dataset_with_smiles_clusters,
    resolve_smiles_space_file,
)
from Molecular_Space_Generation.src.space_mapper import _ecfp_feature, map_candidates_to_space
from Molecular_Space_Generation.src.strategy_modes import configure_cluster_centric_strategies
from Molecular_Space_Generation.src.plot_generated_space_overlay import write_overlay_reports
from Molecular_Space_Generation.src.plan_staged_expansion import build_staged_plan


REPO_ROOT = Path(__file__).resolve().parents[2]


def _sandbox_writable_dirs(config: GenerationConfig, base: Path) -> GenerationConfig:
    """Point every repo-tracked write target at `base`.

    GenerationConfig defaults `docs_dir` and `config_dir` at
    Molecular_Space_Generation/{docs,configs}, which is correct for a real run -
    those two rule sources are committed pipeline inputs - but means
    build_rulebook would overwrite tracked files during a test. Redirecting
    output_dir alone is not enough. A test must never write into the working tree.
    """
    config.output_dir = base / "generation_outputs"
    config.assets_dir = base / "assets"
    config.docs_dir = base / "docs"
    config.config_dir = base / "configs"
    return config


def _normalize_rows(values: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    norms = np.where(norms > 0, norms, 1.0)
    return values / norms


# These tests cycle through the real seed feature matrix. The matrix belongs to
# the current_822 space analysis and is stored separately from the repository.
SEED_FEATURES = (
    make_default_config().space_dir / "data" / "st" / "smiles_transformer_features.npy"
)
needs_seed_features = unittest.skipUnless(
    SEED_FEATURES.is_file(),
    f"needs the aligned current_822/data/st/{SEED_FEATURES.name} from the space analysis",
)


class GenerationPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.config = _sandbox_writable_dirs(
            make_default_config(), Path(self.tempdir.name)
        )
        self.config.target_unique = 100
        self.config.strategy_targets = {"A": 40, "B": 35, "C": 25}
        self.config.generator_backend = "template"
        self.config.preflight_model_assets = False
        ensure_generation_dirs(self.config)

    def _seed_feature_cycle_embedder(self, smiles_list: list[str], **_kwargs: object) -> np.ndarray:
        seed_features = np.load(resolve_io_path(resolve_smiles_space_file(self.config, "smiles_transformer_features.npy")))
        rows = np.vstack([seed_features[idx % len(seed_features)] for idx in range(len(smiles_list))]).astype(np.float32)
        return _normalize_rows(rows)

    def _build_minimal_space_assets(self, base_dir: Path) -> GenerationConfig:
        config = _sandbox_writable_dirs(make_default_config(), base_dir)
        config.space_dir = base_dir
        config.seed_csv = base_dir / "data" / "analysis_dataset.csv"
        config.preflight_model_assets = False
        ensure_generation_dirs(config)

        data_dir = base_dir / "data"
        ecfp_dir = data_dir / "ecfp"
        smiles_dir = data_dir / "smiles_transformer_pretrained"
        ecfp_dir.mkdir(parents=True, exist_ok=True)
        smiles_dir.mkdir(parents=True, exist_ok=True)

        dataset = pd.DataFrame(
            [
                {"analysis_id": "mol_0001", "smiles_canonical": "CCO", "electrolyte_family": "other", "mw": 46.0, "n_heavy_atoms": 3},
                {"analysis_id": "mol_0002", "smiles_canonical": "CCF", "electrolyte_family": "other", "mw": 48.0, "n_heavy_atoms": 3},
                {"analysis_id": "mol_0003", "smiles_canonical": "CCN", "electrolyte_family": "other", "mw": 45.0, "n_heavy_atoms": 3},
            ]
        )
        dataset.to_csv(config.seed_csv, index=False)
        (data_dir / "dataset_summary.json").write_text(
            json.dumps({"n_analysis_records": int(len(dataset))}),
            encoding="utf-8",
        )
        (data_dir / "method_summary.json").write_text(
            json.dumps(
                {
                    "methods": [
                        {"name": "smiles_transformer", "feature_dim": 3, "n_clusters": 3, "n_noise": 0},
                        {"name": "ecfp", "feature_dim": 2048, "n_clusters": 3, "n_noise": 0},
                    ]
                }
            ),
            encoding="utf-8",
        )

        ecfp_projection = pd.DataFrame(
            {
                "analysis_id": ["mol_0001", "mol_0002", "mol_0003"],
                "cluster_label": [0, 1, 2],
            }
        )
        ecfp_projection.to_csv(ecfp_dir / "ecfp_projection.csv", index=False)
        pd.DataFrame(
            {
                "cluster_label": [0, 1, 2],
                "n_molecules": [1, 1, 1],
            }
        ).to_csv(ecfp_dir / "ecfp_cluster_summary.csv", index=False)
        pd.DataFrame(
            {
                "cluster_label": [0, 1, 2],
                "analysis_id": ["mol_0001", "mol_0002", "mol_0003"],
                "smiles_canonical": ["CCO", "CCF", "CCN"],
            }
        ).to_csv(ecfp_dir / "ecfp_representatives.csv", index=False)
        np.save(resolve_io_path(ecfp_dir / "ecfp_features.npy"), np.vstack([_ecfp_feature(smiles) for smiles in dataset["smiles_canonical"]]))

        smiles_projection = pd.DataFrame(
            {
                "analysis_id": ["mol_0001", "mol_0002", "mol_0003"],
                "cluster_label": [2, 7, 9],
                "x": [0.0, 1.0, 0.0],
                "y": [0.0, 0.0, 1.0],
            }
        )
        smiles_projection.to_csv(smiles_dir / "smiles_transformer_projection.csv", index=False)
        pd.DataFrame(
            {
                "cluster_label": [2, 7, 9],
                "n_molecules": [1, 1, 1],
            }
        ).to_csv(smiles_dir / "smiles_transformer_cluster_summary.csv", index=False)
        pd.DataFrame(
            {
                "cluster_label": [2, 7, 9],
                "analysis_id": ["mol_0001", "mol_0002", "mol_0003"],
                "smiles_canonical": ["CCO", "CCF", "CCN"],
            }
        ).to_csv(smiles_dir / "smiles_transformer_representatives.csv", index=False)
        np.save(
            resolve_io_path(smiles_dir / "smiles_transformer_features.npy"),
            np.asarray(
                [
                    [1.0, 0.0, 0.0],
                    [0.0, 1.0, 0.0],
                    [0.0, 0.0, 1.0],
                ],
                dtype=np.float32,
            ),
        )
        return config

    def test_rulebook_context_loads(self) -> None:
        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        expected_seed_count = len(pd.read_csv(self.config.seed_csv))
        self.assertEqual(context["n_seed_molecules"], expected_seed_count)
        self.assertIn("strategies", rulebook)
        self.assertEqual(len(rulebook["strategies"]), 3)
        first_cluster_rule = rulebook["strategies"][0]["cluster_rules"][0]
        self.assertIn("dominant_families", first_cluster_rule)
        self.assertIn("representative_examples", first_cluster_rule)

    def test_build_seed_pool_uses_projection_clusters(self) -> None:
        seeds_df = load_seed_dataset_with_smiles_clusters(self.config)
        subset = _build_seed_pool(seeds_df, 2)
        self.assertGreater(len(subset), 0)
        self.assertTrue((subset["smiles_transformer_cluster_label"] == 2).all())

    def test_prompt_includes_cluster_profile_and_representatives(self) -> None:
        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        strategy_rule = next(item for item in rulebook["strategies"] if item["strategy"] == "A")
        cluster_rule = next(item for item in strategy_rule["cluster_rules"] if item["target_cluster"] == 2)
        seeds_df = load_seed_dataset_with_smiles_clusters(self.config)
        seed_batch = _build_seed_pool(seeds_df, 2).head(3).to_dict(orient="records")
        prompt = build_generation_prompt(strategy_rule, cluster_rule, seed_batch, target_count=3)
        self.assertIn("Target cluster: 2", prompt)
        self.assertIn("Cluster dominant families:", prompt)
        self.assertIn("Use full valid SMILES only. Do not use shorthand such as CF3", prompt)
        self.assertIn(cluster_rule["representative_examples"][0]["analysis_id"], prompt)

    def test_filter_flags_shorthand_notation(self) -> None:
        seed_df = pd.read_csv(self.config.seed_csv)
        filtered = filter_candidates(
            [
                {
                    "candidate_id": "A_000001",
                    "source_seed_ids": ["mol_0001"],
                    "target_strategy": "A",
                    "target_cluster": 2,
                    "new_smiles": "COC(=O)OC(CF3)2",
                    "design_rationale": "invalid shorthand",
                }
            ],
            seed_df,
            self.config,
        )
        self.assertFalse(bool(filtered.loc[0, "rule_pass"]))
        self.assertIn("shorthand_notation", filtered.loc[0, "rule_fail_reason"])
        self.assertEqual(filtered.loc[0, "pubchem_status"], "skipped_disabled")

    def test_pubchem_found_allows_llm_candidate(self) -> None:
        self.config.generator_backend = "llm"
        seed_df = pd.read_csv(self.config.seed_csv)
        smiles = "FC(F)(F)CNC(F)(F)F"
        with mock.patch(
            "Molecular_Space_Generation.src.pubchem_validator.query_pubchem_cids",
            return_value=PubChemValidationResult(
                status="found",
                cids=[123],
                query_smiles=smiles,
                checked=True,
            ),
        ) as query:
            filtered = filter_candidates(
                [
                    {
                        "candidate_id": "A_000001",
                        "source_seed_ids": ["mol_0001"],
                        "target_strategy": "A",
                        "target_cluster": 2,
                        "new_smiles": smiles,
                        "design_rationale": "pubchem found",
                    }
                ],
                seed_df,
                self.config,
            )
        self.assertTrue(bool(filtered.loc[0, "rule_pass"]))
        self.assertEqual(filtered.loc[0, "pubchem_status"], "found")
        self.assertEqual(str(filtered.loc[0, "pubchem_cids"]), "123")
        self.assertEqual(query.call_count, 1)

    def test_pubchem_not_found_blocks_candidate(self) -> None:
        self.config.generator_backend = "llm"
        seed_df = pd.read_csv(self.config.seed_csv)
        smiles = "FC(F)(F)CNC(F)(F)F"
        with mock.patch(
            "Molecular_Space_Generation.src.pubchem_validator.query_pubchem_cids",
            return_value=PubChemValidationResult(
                status="not_found",
                cids=[],
                query_smiles=smiles,
                checked=True,
            ),
        ):
            filtered = filter_candidates(
                [
                    {
                        "candidate_id": "A_000001",
                        "source_seed_ids": ["mol_0001"],
                        "target_strategy": "A",
                        "target_cluster": 2,
                        "new_smiles": smiles,
                        "design_rationale": "pubchem missing",
                    }
                ],
                seed_df,
                self.config,
            )
        self.assertFalse(bool(filtered.loc[0, "rule_pass"]))
        self.assertEqual(filtered.loc[0, "pubchem_status"], "not_found")
        self.assertIn("pubchem_not_found", filtered.loc[0, "rule_fail_reason"])

    def test_pubchem_pending_blocks_candidate_without_permanent_cache(self) -> None:
        self.config.generator_backend = "llm"
        seed_df = pd.read_csv(self.config.seed_csv)
        smiles = "FC(F)(F)CNC(F)(F)F"
        with mock.patch(
            "Molecular_Space_Generation.src.pubchem_validator.query_pubchem_cids",
            return_value=PubChemValidationResult(
                status="pending",
                cids=[],
                error="HTTP 429",
                query_smiles=smiles,
                checked=True,
            ),
        ):
            filtered = filter_candidates(
                [
                    {
                        "candidate_id": "A_000001",
                        "source_seed_ids": ["mol_0001"],
                        "target_strategy": "A",
                        "target_cluster": 2,
                        "new_smiles": smiles,
                        "design_rationale": "pubchem pending",
                    }
                ],
                seed_df,
                self.config,
            )
        self.assertFalse(bool(filtered.loc[0, "rule_pass"]))
        self.assertEqual(filtered.loc[0, "pubchem_status"], "pending")
        self.assertIn("pubchem_pending", filtered.loc[0, "rule_fail_reason"])
        cache_path = self.config.output_dir / "pubchem" / "pubchem_cache.jsonl"
        self.assertFalse(cache_path.exists())

    def test_pubchem_remote_disconnect_returns_pending(self) -> None:
        self.config.generator_backend = "llm"
        self.config.pubchem_max_retries = 0
        with mock.patch(
            "Molecular_Space_Generation.src.pubchem_validator.urlopen",
            side_effect=http.client.RemoteDisconnected("remote closed connection"),
        ):
            result = pubchem_validator.query_pubchem_cids("CCOC(=O)OC(F)(F)F", self.config)
        self.assertEqual(result.status, "pending")
        self.assertIn("remote closed connection", result.error)

    def test_missing_fluorine_blocks_candidate_before_pubchem(self) -> None:
        self.config.generator_backend = "llm"
        seed_df = pd.read_csv(self.config.seed_csv)
        with mock.patch(
            "Molecular_Space_Generation.src.pubchem_validator.query_pubchem_cids",
            return_value=PubChemValidationResult(
                status="found",
                cids=[8054],
                query_smiles="COCCOC(C)=O",
                checked=True,
            ),
        ) as query:
            filtered = filter_candidates(
                [
                    {
                        "candidate_id": "B_000001",
                        "source_seed_ids": ["mol_0001"],
                        "target_strategy": "B",
                        "target_cluster": 4,
                        "new_smiles": "COCCOC(C)=O",
                        "design_rationale": "non-fluorinated PubChem molecule",
                    }
                ],
                seed_df,
                self.config,
            )
        self.assertFalse(bool(filtered.loc[0, "rule_pass"]))
        self.assertIn("missing_fluorine", filtered.loc[0, "rule_fail_reason"])
        self.assertEqual(filtered.loc[0, "pubchem_status"], "skipped_local_fail")
        self.assertEqual(query.call_count, 0)

    def test_pubchem_cache_avoids_repeated_query(self) -> None:
        self.config.generator_backend = "llm"
        seed_df = pd.read_csv(self.config.seed_csv)
        smiles = "FC(F)(F)CNC(F)(F)F"
        records = [
            {
                "candidate_id": "A_000001",
                "source_seed_ids": ["mol_0001"],
                "target_strategy": "A",
                "target_cluster": 2,
                "new_smiles": smiles,
                "design_rationale": "pubchem found 1",
            },
            {
                "candidate_id": "A_000002",
                "source_seed_ids": ["mol_0002"],
                "target_strategy": "A",
                "target_cluster": 2,
                "new_smiles": smiles,
                "design_rationale": "duplicate",
            },
        ]
        with mock.patch(
            "Molecular_Space_Generation.src.pubchem_validator.query_pubchem_cids",
            return_value=PubChemValidationResult(
                status="found",
                cids=[123],
                query_smiles=smiles,
                checked=True,
            ),
        ) as query:
            filtered = filter_candidates(records, seed_df, self.config)
        self.assertEqual(query.call_count, 1)
        self.assertTrue(bool(filtered.loc[0, "rule_pass"]))
        self.assertFalse(bool(filtered.loc[1, "rule_pass"]))

    def test_normalize_source_seed_ids(self) -> None:
        allowed = {"mol_0001", "mol_0002"}
        self.assertEqual(
            _normalize_source_seed_ids(["mol_0002", "mol_9999"], allowed_seed_ids=allowed, fallback_seed_id="mol_0001"),
            ["mol_0002"],
        )
        self.assertEqual(
            _normalize_source_seed_ids([1, "mol_9999"], allowed_seed_ids=allowed, fallback_seed_id="mol_0001"),
            ["mol_0001"],
        )

    def test_template_generator_fills_raw_cluster_targets(self) -> None:
        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        seeds_df = load_seed_dataset_with_smiles_clusters(self.config)
        strategy_rule = next(item for item in rulebook["strategies"] if item["strategy"] == "B")
        rows = _template_generate_for_strategy("B", strategy_rule, seeds_df, target_raw_count=40)
        self.assertEqual(len(rows), 40)
        self.assertEqual(len({row["new_smiles"] for row in rows}), 40)
        self.assertEqual({int(row["target_cluster"]) for row in rows}, {4, 6})

    def test_space_mapper_real_mapping_with_mock_embeddings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_root:
            config = self._build_minimal_space_assets(Path(temp_root) / "space")
            filtered_df = pd.DataFrame(
                [
                    {"candidate_id": "A_000001", "target_strategy": "A", "target_cluster": 2, "smiles_canonical": "CCCO", "rule_pass": True},
                    {"candidate_id": "A_000002", "target_strategy": "A", "target_cluster": 9, "smiles_canonical": "CCCF", "rule_pass": True},
                ]
            )
            candidate_embeddings = _normalize_rows(
                np.asarray(
                    [
                        [0.99, 0.01, 0.0],
                        [0.05, 0.95, 0.10],
                    ],
                    dtype=np.float32,
                )
            )
            with mock.patch(
                "Molecular_Space_Generation.src.space_mapper._compute_candidate_smiles_transformer_features",
                return_value=candidate_embeddings,
            ):
                mapped = map_candidates_to_space(filtered_df, config)

        self.assertEqual(mapped.loc[0, "smiles_transformer_cluster"], 2)
        self.assertAlmostEqual(float(mapped.loc[0, "target_cluster_rank_in_smiles_space"]), 1.0)
        self.assertEqual(mapped.loc[1, "smiles_transformer_cluster"], 7)
        self.assertGreater(float(mapped.loc[1, "target_cluster_rank_in_smiles_space"]), 1.0)
        self.assertEqual(mapped.loc[0, "space_mapper_mode"], "smiles_transformer_real_v1")

    def test_space_mapper_allows_st_only_space_without_ecfp_assets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_root:
            config = self._build_minimal_space_assets(Path(temp_root) / "space")
            ecfp_dir = config.space_dir / "data" / "ecfp"
            for path in ecfp_dir.glob("*"):
                path.unlink()
            ecfp_dir.rmdir()
            context = build_generation_context(config)
            self.assertIn("smiles_transformer", context["cluster_summaries"])
            self.assertNotIn("ecfp", context["cluster_summaries"])

            filtered_df = pd.DataFrame(
                [
                    {
                        "candidate_id": "A_000001",
                        "target_strategy": "A",
                        "target_cluster": 2,
                        "smiles_canonical": "CCCO",
                        "rule_pass": True,
                    },
                ]
            )
            candidate_embeddings = _normalize_rows(np.asarray([[0.99, 0.01, 0.0]], dtype=np.float32))
            with mock.patch(
                "Molecular_Space_Generation.src.space_mapper._compute_candidate_smiles_transformer_features",
                return_value=candidate_embeddings,
            ):
                mapped = map_candidates_to_space(filtered_df, config)

        self.assertEqual(mapped.loc[0, "smiles_transformer_cluster"], 2)
        self.assertEqual(mapped.loc[0, "nearest_seed_ecfp"], "")
        self.assertAlmostEqual(float(mapped.loc[0, "ecfp_similarity"]), 0.0)
        self.assertTrue(pd.isna(mapped.loc[0, "ecfp_cluster"]))

    def test_smiles_transformer_runtime_installs_import_shims_before_pretrain_load(self) -> None:
        with tempfile.TemporaryDirectory() as temp_root:
            model_dir = Path(temp_root)
            (model_dir / "trfm_12_23000.pkl").write_bytes(b"stub")
            (model_dir / "vocab.pkl").write_bytes(b"stub")

            shim_state = {"called": False}

            class ShimVerified(RuntimeError):
                pass

            def fake_shim(helper_dir: Path) -> None:
                self.assertEqual(helper_dir, model_dir)
                shim_state["called"] = True

            def fake_load_local_module(module_name: str, module_path: Path):
                self.assertEqual(module_path.parent, model_dir)
                if module_name == "build_vocab":
                    return type("BuildVocabModule", (), {"WordVocab": object})
                if module_name == "pretrain_trfm":
                    self.assertTrue(shim_state["called"])
                    raise ShimVerified("shim installed before pretrain import")
                raise AssertionError(f"Unexpected helper module request: {module_name}")

            fake_torch = type("FakeTorch", (), {})()
            with mock.patch.dict(sys.modules, {"torch": fake_torch}):
                with mock.patch.object(space_analysis, "_resolve_smiles_transformer_helper_dir", return_value=model_dir):
                    with mock.patch.object(space_analysis, "_ensure_smiles_transformer_import_shims", side_effect=fake_shim):
                        with mock.patch.object(space_analysis, "_load_local_module", side_effect=fake_load_local_module):
                            with self.assertRaises(ShimVerified):
                                space_analysis.compute_smiles_transformer_features(
                                    ["CCO"],
                                    str(model_dir),
                                    "cpu",
                                    1,
                                )

    def test_large_space_hdbscan_configs_avoid_overfragmented_small_clusters(self) -> None:
        configs = space_analysis.candidate_hdbscan_configs(6311)
        self.assertNotIn((8, 1), configs)
        self.assertNotIn((10, 2), configs)
        self.assertGreaterEqual(min(cluster_size for cluster_size, _ in configs), 50)
        self.assertGreaterEqual(min(min_samples for _, min_samples in configs), 12)
        self.assertEqual(space_analysis.cluster_count_preference_score(12), 1.0)
        self.assertEqual(space_analysis.cluster_count_preference_score(298), 0.0)

    @needs_seed_features

    def test_template_flow_selects_quota(self) -> None:
        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        raw_records = generate_candidates(context, rulebook, self.config)
        seed_df = pd.read_csv(self.config.seed_csv)
        filtered_df = filter_candidates(raw_records, seed_df, self.config)
        with mock.patch(
            "Molecular_Space_Generation.src.space_mapper._compute_candidate_smiles_transformer_features",
            side_effect=self._seed_feature_cycle_embedder,
        ):
            mapped_df = map_candidates_to_space(filtered_df, self.config)
            selected = select_candidates(mapped_df, self.config)
        self.assertEqual(int((selected["target_strategy"] == "A").sum()), 40)
        self.assertGreater(len(selected), 0)
        self.assertGreaterEqual(selected["target_strategy"].nunique(), 1)
        self.assertTrue(
            {"selector_score", "selection_reason", "smiles_transformer_cluster", "coverage_strict"}.issubset(selected.columns)
        )

    def test_selector_cluster_quota_refill(self) -> None:
        self.config.strategy_targets = {"A": 3, "B": 0, "C": 0}
        mapped_df = pd.DataFrame(
            [
                {
                    "candidate_id": "A_000001",
                    "target_strategy": "A",
                    "target_cluster": 2,
                    "rule_pass": True,
                    "smiles_transformer_cluster": 2,
                    "smiles_transformer_similarity": 0.70,
                    "ecfp_similarity": 0.80,
                    "target_cluster_centroid_similarity": 0.90,
                    "target_cluster_rank_in_smiles_space": 1.0,
                    "smiles_transformer_non_noise_cluster_count": 10.0,
                },
                {
                    "candidate_id": "A_000002",
                    "target_strategy": "A",
                    "target_cluster": 2,
                    "rule_pass": True,
                    "smiles_transformer_cluster": 2,
                    "smiles_transformer_similarity": 0.68,
                    "ecfp_similarity": 0.79,
                    "target_cluster_centroid_similarity": 0.88,
                    "target_cluster_rank_in_smiles_space": 1.0,
                    "smiles_transformer_non_noise_cluster_count": 10.0,
                },
                {
                    "candidate_id": "A_000003",
                    "target_strategy": "A",
                    "target_cluster": 7,
                    "rule_pass": True,
                    "smiles_transformer_cluster": 7,
                    "smiles_transformer_similarity": 0.72,
                    "ecfp_similarity": 0.75,
                    "target_cluster_centroid_similarity": 0.91,
                    "target_cluster_rank_in_smiles_space": 1.0,
                    "smiles_transformer_non_noise_cluster_count": 10.0,
                },
                {
                    "candidate_id": "A_000004",
                    "target_strategy": "A",
                    "target_cluster": 7,
                    "rule_pass": True,
                    "smiles_transformer_cluster": 6,
                    "smiles_transformer_similarity": 0.60,
                    "ecfp_similarity": 0.65,
                    "target_cluster_centroid_similarity": 0.70,
                    "target_cluster_rank_in_smiles_space": 2.0,
                    "smiles_transformer_non_noise_cluster_count": 10.0,
                },
            ]
        )
        selected = select_candidates(mapped_df, self.config)
        self.assertEqual(len(selected), 3)
        self.assertGreaterEqual(int((selected["target_cluster"] == 2).sum()), 1)
        self.assertGreaterEqual(int((selected["target_cluster"] == 7).sum()), 1)

    @needs_seed_features

    def test_all_stage_writes_outputs(self) -> None:
        with mock.patch(
            "Molecular_Space_Generation.src.space_mapper._compute_candidate_smiles_transformer_features",
            side_effect=self._seed_feature_cycle_embedder,
        ):
            result = run_pipeline(self.config, "all")
        self.assertGreater(int(result["raw_count"]), 0)
        self.assertGreater(int(result["mapped_count"]), 0)
        self.assertGreater(int(result["selected_count"]), 0)
        self.assertTrue((self.config.output_dir / "mapped" / "candidates_mapped.csv").exists())
        self.assertTrue((self.config.output_dir / "reports" / "selection_summary.md").exists())
        self.assertTrue((self.config.output_dir / "final" / "candidates_selected_20k.csv").exists())
        self.assertTrue((self.config.output_dir / "reports" / "run_manifest.json").exists())
        self.assertTrue((self.config.output_dir / "reports" / "frontier_open_space_summary.csv").exists())
        self.assertTrue((self.config.output_dir / "reports" / "frontier_open_cluster_examples.csv").exists())

    def test_configured_chat_client_requires_an_endpoint(self) -> None:
        with mock.patch.dict("os.environ", {"FLEX_LLM_API_KEY": "example-key", "FLEX_LLM_BASE_URL": ""}):
            with self.assertRaisesRegex(RuntimeError, "FLEX_LLM_BASE_URL"):
                create_chat_client()

    def test_configured_chat_client_accepts_shared_and_explicit_settings(self) -> None:
        with mock.patch.dict(
            "os.environ",
            {
                "FLEX_LLM_BASE_URL": "https://api.example.test/v1",
                "FLEX_LLM_API_KEY": "example-key",
                "FLEX_LLM_MODEL": "example-model",
                "CUSTOM_API_KEY": "custom-key",
            },
        ):
            with create_chat_client() as client:
                self.assertEqual(str(client.base_url), "https://api.example.test/v1/")
                self.assertEqual(client.api_key, "example-key")
            with create_chat_client(provider="custom", base_url="https://alt.example.test/v1") as client:
                self.assertEqual(str(client.base_url), "https://alt.example.test/v1/")
                self.assertEqual(client.api_key, "custom-key")
            self.assertEqual(GenerationConfig().default_model, "example-model")

    def test_cli_overrides_new_parameters(self) -> None:
        parser = build_arg_parser()
        args = parser.parse_args(
            [
                "--model",
                "GLM-5",
                "--output-dir",
                "tmp_generation_stage",
                "--llm-provider",
                "custom",
                "--llm-base-url",
                "https://api.example.test/v1",
                "--llm-api-key-env",
                "CUSTOM_API_KEY",
                "--strategy-mode",
                "cluster",
                "--progress",
                "on",
                "--llm-max-retries",
                "4",
                "--llm-max-tokens",
                "1500",
                "--llm-timeout-sec",
                "45",
                "--llm-rate-limit-sec",
                "1.5",
                "--llm-workers",
                "4",
                "--llm-retry-base-sec",
                "3.0",
                "--max-candidates-per-prompt",
                "6",
                "--prompt-seed-batch-size",
                "8",
                "--oversample-factor",
                "2.5",
                "--adaptive-exploration-fraction",
                "0.22",
                "--adaptive-generation",
                "--max-llm-rounds",
                "9",
                "--llm-enable-thinking",
                "--early-stop-poor-rounds",
                "--early-stop-min-found-rate",
                "0.015",
                "--early-stop-min-new-found",
                "12",
                "--early-stop-patience",
                "3",
                "--no-llm-raw-dedup",
                "--llm-yield-window-refills",
                "4",
                "--llm-min-strategy-accept-rate",
                "0.04",
                "--llm-low-yield-cap",
                "7",
                "--no-llm-seed-rotation",
                "--no-llm-seed-usage-balancing",
                "--no-llm-prompt-variation",
                "--no-llm-diversity-focus",
                "--llm-batch-avoid-recent",
                "9",
                "--adaptive-budget-mode",
                "economical",
                "--adaptive-quota-mode",
                "dynamic",
                "--dynamic-probe-per-strategy",
                "3",
                "--dynamic-pause-patience",
                "4",
                "--dynamic-pause-min-raw",
                "10",
                "--dynamic-max-cluster-fraction",
                "0.35",
                "--dynamic-productive-budget-fraction",
                "0.72",
                "--dynamic-productive-cluster-slack",
                "0.40",
                "--no-dynamic-depth-throttle",
                "--dynamic-local-throttle-min-multiplier",
                "0.30",
                "--dynamic-local-throttle-yield-threshold",
                "0.07",
                "--dynamic-local-throttle-collapse-threshold",
                "0.75",
                "--dynamic-open-growth-multiplier",
                "1.35",
                "--max-active-strategies-per-refill",
                "8",
                "--coverage-reserve-fraction",
                "0.25",
                "--exploration-reserve-fraction",
                "0.15",
                "--strategy-pause-min-accept-rate",
                "0.04",
                "--strategy-pause-patience",
                "3",
                "--pubchem-validation",
                "on",
                "--pubchem-timeout-sec",
                "11",
                "--pubchem-max-retries",
                "5",
                "--pubchem-rate-limit-sec",
                "0.4",
                "--pubchem-workers",
                "4",
                "--filter-mode",
                "full",
            ]
        )
        self.assertEqual(args.model, "GLM-5")
        self.assertEqual(args.output_dir, "tmp_generation_stage")
        self.assertEqual(args.llm_provider, "custom")
        self.assertEqual(args.llm_base_url, "https://api.example.test/v1")
        self.assertEqual(args.llm_api_key_env, "CUSTOM_API_KEY")
        self.assertEqual(args.strategy_mode, "cluster")
        self.assertEqual(args.progress, "on")
        self.assertEqual(args.llm_max_retries, 4)
        self.assertEqual(args.llm_max_tokens, 1500)
        self.assertEqual(args.llm_timeout_sec, 45)
        self.assertEqual(args.llm_rate_limit_sec, 1.5)
        self.assertEqual(args.llm_workers, 4)
        self.assertEqual(args.llm_retry_base_sec, 3.0)
        self.assertEqual(args.max_candidates_per_prompt, 6)
        self.assertEqual(args.prompt_seed_batch_size, 8)
        self.assertEqual(args.oversample_factor, 2.5)
        self.assertEqual(args.adaptive_exploration_fraction, 0.22)
        self.assertTrue(args.adaptive_generation)
        self.assertEqual(args.max_llm_rounds, 9)
        self.assertTrue(args.llm_enable_thinking)
        self.assertTrue(args.early_stop_poor_rounds)
        self.assertEqual(args.early_stop_min_found_rate, 0.015)
        self.assertEqual(args.early_stop_min_new_found, 12)
        self.assertEqual(args.early_stop_patience, 3)
        self.assertFalse(args.llm_raw_dedup)
        self.assertEqual(args.llm_yield_window_refills, 4)
        self.assertEqual(args.llm_min_strategy_accept_rate, 0.04)
        self.assertEqual(args.llm_low_yield_cap, 7)
        self.assertFalse(args.llm_seed_rotation)
        self.assertFalse(args.llm_seed_usage_balancing)
        self.assertFalse(args.llm_prompt_variation)
        self.assertFalse(args.llm_diversity_focus)
        self.assertEqual(args.llm_batch_avoid_recent, 9)
        self.assertEqual(args.adaptive_budget_mode, "economical")
        self.assertEqual(args.adaptive_quota_mode, "dynamic")
        self.assertEqual(args.dynamic_probe_per_strategy, 3)
        self.assertEqual(args.dynamic_pause_patience, 4)
        self.assertEqual(args.dynamic_pause_min_raw, 10)
        self.assertEqual(args.dynamic_max_cluster_fraction, 0.35)
        self.assertEqual(args.dynamic_productive_budget_fraction, 0.72)
        self.assertEqual(args.dynamic_productive_cluster_slack, 0.40)
        self.assertFalse(args.dynamic_depth_throttle)
        self.assertEqual(args.dynamic_local_throttle_min_multiplier, 0.30)
        self.assertEqual(args.dynamic_local_throttle_yield_threshold, 0.07)
        self.assertEqual(args.dynamic_local_throttle_collapse_threshold, 0.75)
        self.assertEqual(args.dynamic_open_growth_multiplier, 1.35)
        self.assertEqual(args.max_active_strategies_per_refill, 8)
        self.assertEqual(args.coverage_reserve_fraction, 0.25)
        self.assertEqual(args.exploration_reserve_fraction, 0.15)
        self.assertEqual(args.strategy_pause_min_accept_rate, 0.04)
        self.assertEqual(args.strategy_pause_patience, 3)
        self.assertEqual(args.pubchem_validation, "on")
        self.assertEqual(args.pubchem_timeout_sec, 11)
        self.assertEqual(args.pubchem_max_retries, 5)
        self.assertEqual(args.pubchem_rate_limit_sec, 0.4)
        self.assertEqual(args.pubchem_workers, 4)
        self.assertEqual(args.filter_mode, "full")

    def test_prepare_config_applies_output_dir(self) -> None:
        parser = build_arg_parser()
        with tempfile.TemporaryDirectory() as temp_root:
            output_dir = Path(temp_root) / "stage_01"
            args = parser.parse_args(["--output-dir", str(output_dir), "--target-unique", "50"])
            config = _prepare_config(args)
            self.assertEqual(config.output_dir, output_dir.resolve())
            self.assertTrue((output_dir / "reports").exists())

    def test_staged_plan_builds_incremental_stage_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temp_root:
            root = Path(temp_root) / "staged"
            plan = build_staged_plan(
                total_new=5000,
                stage_size=2000,
                root_output_dir=root,
                original_seed_csv=Path("seed.csv"),
                space_dir=Path("space"),
                model="model-x",
                llm_provider="custom",
                llm_base_url="https://api.example.test/v1",
                llm_api_key_env="CUSTOM_API_KEY",
            )
        self.assertEqual(plan["target_unique_new_this_stage"].tolist(), [2000, 4000, 5000])
        self.assertIn("--output-dir", plan.loc[0, "run_command"])
        self.assertIn("--llm-provider custom", plan.loc[0, "run_command"])
        self.assertIn("--selected-csv", plan.loc[1, "build_next_seed_command"])

    def test_build_iteration_seed_space_merges_selected_pubchem_found(self) -> None:
        with tempfile.TemporaryDirectory() as temp_root:
            config = self._build_minimal_space_assets(Path(temp_root) / "space")
            selected_csv = Path(temp_root) / "selected.csv"
            pd.DataFrame(
                [
                    {
                        "candidate_id": "cand_1",
                        "smiles_canonical": "CCOC(=O)OC(F)(F)F",
                        "rule_pass": True,
                        "pubchem_status": "found",
                        "smiles_transformer_cluster": 2,
                        "electrolyte_family": "carbonate",
                        "mw": 178.0,
                        "n_heavy_atoms": 10,
                    },
                    {
                        "candidate_id": "cand_2",
                        "smiles_canonical": "CCOC(=O)OC(F)(F)F",
                        "rule_pass": True,
                        "pubchem_status": "found",
                        "smiles_transformer_cluster": 2,
                    },
                    {
                        "candidate_id": "cand_3",
                        "smiles_canonical": "CC(F)(F)F",
                        "rule_pass": True,
                        "pubchem_status": "not_found",
                        "smiles_transformer_cluster": 1,
                    },
                ]
            ).to_csv(selected_csv, index=False)
            output_csv = Path(temp_root) / "iteration_seed.csv"
            merged = build_iteration_seed_space(
                original_seed_csv=config.seed_csv,
                space_dir=config.space_dir,
                selected_csvs=[selected_csv],
                output_csv=output_csv,
                iteration=1,
                run_label="unit_test",
            )
            self.assertTrue(output_csv.exists())
            self.assertEqual(int((merged["seed_origin"].astype(str) == "generated_stage_1").sum()), 1)
            self.assertEqual(merged["smiles_canonical"].nunique(), len(merged))
            self.assertIn("smiles_transformer_cluster_label", merged.columns)

    def test_overlay_reports_use_nearest_seed_projection(self) -> None:
        with tempfile.TemporaryDirectory() as temp_root:
            config = self._build_minimal_space_assets(Path(temp_root) / "space")
            selected_csv = Path(temp_root) / "selected.csv"
            pd.DataFrame(
                [
                    {
                        "candidate_id": "cand_1",
                        "target_strategy": "cl02_open",
                        "target_cluster": 2,
                        "smiles_canonical": "CCOC(=O)OC(F)(F)F",
                        "nearest_seed_smiles_transformer": "mol_0001",
                        "smiles_transformer_cluster": 2,
                        "smiles_transformer_similarity": 0.8,
                        "target_cluster_rank_in_smiles_space": 1.0,
                        "selector_score": 0.7,
                    }
                ]
            ).to_csv(selected_csv, index=False)
            out_dir = Path(temp_root) / "overlay"
            overlay_csv, summary_csv, fig_path = write_overlay_reports(selected_csv, config.space_dir, out_dir)
            self.assertTrue(overlay_csv.exists())
            self.assertTrue(summary_csv.exists())
            self.assertTrue(fig_path.exists())

    def test_incremental_filter_blocks_cross_round_duplicate(self) -> None:
        seed_df = load_seed_dataset_with_smiles_clusters(self.config)
        self.config.generator_backend = "llm"
        self.config.pubchem_validation = "on"
        self.config.filter_mode = "incremental"
        ensure_generation_dirs(self.config)
        first_records = [
            {
                "candidate_id": "A_000001",
                "target_strategy": "A",
                "target_cluster": 2,
                "new_smiles": "FC(F)(F)CNC(F)(F)F",
                "design_rationale": "first pass",
            }
        ]
        second_records = first_records + [
            {
                "candidate_id": "A_000002",
                "target_strategy": "A",
                "target_cluster": 2,
                "new_smiles": "FC(F)(F)CNC(F)(F)F",
                "design_rationale": "cross round duplicate",
            }
        ]

        with mock.patch(
            "Molecular_Space_Generation.src.pubchem_validator.query_pubchem_cids",
            return_value=PubChemValidationResult(
                status="found",
                cids=[123],
                query_smiles="FC(F)(F)CNC(F)(F)F",
                checked=True,
            ),
        ) as query:
            first = filter_candidates(first_records, seed_df, self.config)
            self.assertEqual(len(first), 1)
            self.assertTrue(bool(first.loc[0, "rule_pass"]))
            self.assertIn("raw_record_key", first.columns)
            second = filter_candidates(second_records, seed_df, self.config)
        self.assertEqual(query.call_count, 1)
        self.assertEqual(len(second), 2)
        duplicate = second[second["candidate_id"] == "A_000002"].iloc[0]
        self.assertFalse(bool(duplicate["rule_pass"]))
        self.assertIn("duplicate_candidate", duplicate["rule_fail_reason"])

    def test_incremental_filter_does_not_retry_pending_by_default(self) -> None:
        seed_df = load_seed_dataset_with_smiles_clusters(self.config)
        self.config.generator_backend = "llm"
        self.config.pubchem_validation = "on"
        self.config.filter_mode = "incremental"
        self.config.filter_retry_pending = False
        ensure_generation_dirs(self.config)
        first_records = [
            {
                "candidate_id": "A_000001",
                "target_strategy": "A",
                "target_cluster": 2,
                "new_smiles": "FC(F)(F)CNC(F)(F)F",
                "design_rationale": "pending first pass",
            }
        ]
        second_records = first_records + [
            {
                "candidate_id": "A_000002",
                "target_strategy": "A",
                "target_cluster": 2,
                "new_smiles": "N#CC(F)(F)F",
                "design_rationale": "new second pass",
            }
        ]

        with mock.patch(
            "Molecular_Space_Generation.src.pubchem_validator.query_pubchem_cids",
            side_effect=[
                PubChemValidationResult(
                    status="pending",
                    cids=[],
                    error="HTTP 503",
                    query_smiles="FC(F)(F)CNC(F)(F)F",
                    checked=True,
                ),
                PubChemValidationResult(
                    status="found",
                    cids=[456],
                    query_smiles="N#CC(F)(F)F",
                    checked=True,
                ),
            ],
        ) as query:
            first = filter_candidates(first_records, seed_df, self.config)
            self.assertEqual(first.loc[0, "pubchem_status"], "pending")
            second = filter_candidates(second_records, seed_df, self.config)

        self.assertEqual(query.call_count, 2)
        self.assertEqual(len(second), 2)
        pending = second[second["candidate_id"] == "A_000001"].iloc[0]
        added = second[second["candidate_id"] == "A_000002"].iloc[0]
        self.assertEqual(pending["pubchem_status"], "pending")
        self.assertEqual(added["pubchem_status"], "found")
        self.assertTrue(bool(added["rule_pass"]))

    def test_incremental_filter_falls_back_for_legacy_filtered_file(self) -> None:
        seed_df = load_seed_dataset_with_smiles_clusters(self.config)
        self.config.filter_mode = "incremental"
        ensure_generation_dirs(self.config)
        legacy = pd.DataFrame(
            [
                {
                    "candidate_id": "legacy",
                    "target_strategy": "A",
                    "target_cluster": 2,
                    "new_smiles": "CCOC(=O)OC(F)(F)F",
                    "smiles_canonical": "CCOC(=O)OC(F)(F)F",
                    "rule_pass": True,
                }
            ]
        )
        legacy.to_csv(self.config.output_dir / "filtered" / "candidates_filtered.csv", index=False)
        filtered = filter_candidates(
            [
                {
                    "candidate_id": "A_000001",
                    "target_strategy": "A",
                    "target_cluster": 2,
                    "new_smiles": "CCOC(=O)OC(F)(F)F",
                    "design_rationale": "fallback rescan",
                }
            ],
            seed_df,
            self.config,
        )
        self.assertEqual(len(filtered), 1)
        self.assertIn("raw_record_key", filtered.columns)

    def test_prompt_feedback_adds_adaptive_guidance(self) -> None:
        strategy_rule = {
            "strategy": "C",
            "name": "frontier_exploration",
        }
        cluster_rule = {
            "target_cluster": 8,
            "allowed_edits": ["heteroatom_motif_exploration"],
            "forbidden_boundaries": ["multi_fragment_output"],
            "dominant_families": "carbonate",
            "dominant_roles": "solvent",
            "cluster_size": 10,
            "cluster_fraction": 0.1,
            "median_mw": 150.0,
            "median_n_fluorine": 2.0,
            "representative_examples": [
                {"analysis_id": "mol_0001", "electrolyte_family": "carbonate", "smiles_canonical": "CCOC(F)F"}
            ],
        }
        prompt = build_generation_prompt(
            strategy_rule,
            cluster_rule,
            [{"analysis_id": "mol_0001", "electrolyte_family": "carbonate", "smiles_canonical": "CCOC(F)F"}],
            2,
            feedback={
                "mode": "blank_region_probe",
                "diversity_focus": "alter scaffold topology",
                "successful_smiles": ["CCOC(F)(F)F"],
                "avoid_smiles": ["CCOC(F)F"],
                "batch_avoid_smiles": ["CCCOC(F)(F)F"],
                "seed_anchor_smiles": ["CCOC(=O)OC(F)(F)F"],
            },
        )
        self.assertIn("Generation mode: blank_region_probe", prompt)
        self.assertIn("Batch diversity focus: alter scaffold topology", prompt)
        self.assertIn("Recent successful PubChem-found anchors", prompt)
        self.assertIn("Recent rejected SMILES", prompt)
        self.assertIn("SMILES already emitted in nearby batches", prompt)
        self.assertIn("Validated generated anchors", prompt)
        self.assertIn("Every candidate must contain at least one fluorine atom", prompt)

    def test_seed_rotation_and_diversity_focus_change_batch_prompts(self) -> None:
        seed_rows = [
            {"analysis_id": f"mol_{idx:04d}", "smiles_canonical": f"CC{idx}F", "electrolyte_family": "other"}
            for idx in range(1, 7)
        ]
        rotated = _rotate_rows(seed_rows, 2)
        self.assertEqual(rotated[0]["analysis_id"], "mol_0003")
        self.config.prompt_seed_batch_size = 3
        self.config.max_candidates_per_prompt = 2
        self.config.max_llm_rounds = 2
        self.config.llm_diversity_focus = True
        tasks = list(_make_batch_tasks("cl02_frontier", 2, seed_rows, 6, self.config))
        self.assertGreaterEqual(len(tasks), 3)
        self.assertTrue(tasks[0].diversity_focus)
        self.assertNotEqual(tasks[0].diversity_focus, tasks[1].diversity_focus)

    def test_seed_usage_balancing_prioritizes_less_used_seeds(self) -> None:
        seed_rows = [
            {"analysis_id": "mol_heavy", "smiles_canonical": "CC(F)F"},
            {"analysis_id": "mol_light", "smiles_canonical": "CCOC(F)F"},
            {"analysis_id": "mol_unused", "smiles_canonical": "CCCOC(F)F"},
        ]
        balanced = _balance_seed_usage(
            seed_rows,
            Counter({"mol_heavy": 10, "mol_light": 2}),
            offset=0,
        )
        self.assertEqual(balanced[0]["analysis_id"], "mol_unused")
        self.assertEqual(balanced[-1]["analysis_id"], "mol_heavy")

    def test_prompt_includes_batch_variation_instruction(self) -> None:
        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        strategy_rule = next(item for item in rulebook["strategies"] if item["strategy"] == "A")
        cluster_rule = next(item for item in strategy_rule["cluster_rules"] if item["target_cluster"] == 2)
        seeds_df = load_seed_dataset_with_smiles_clusters(self.config)
        seed_batch = _build_seed_pool(seeds_df, 2).head(2).to_dict(orient="records")
        prompt = build_generation_prompt(
            strategy_rule,
            cluster_rule,
            seed_batch,
            target_count=2,
            feedback={"prompt_variation": "Use an under-sampled scaffold family."},
        )
        self.assertIn("Batch variation instruction: Use an under-sampled scaffold family.", prompt)
        self.assertIn("avoid repeating the same seed transformations", prompt)

    def test_generated_anchors_are_mixed_into_refill_seed_rows(self) -> None:
        seed_rows = [
            {
                "analysis_id": "mol_0001",
                "smiles_canonical": "CCOC(F)F",
                "electrolyte_family": "carbonate",
                "smiles_transformer_cluster_label": 2,
            }
        ]
        mixed = _mix_generated_anchors(
            seed_rows,
            {"seed_anchor_smiles": ["CCOC(=O)OC(F)(F)F"]},
            "A",
            2,
        )
        self.assertGreater(len(mixed), len(seed_rows))
        self.assertTrue(str(mixed[0]["analysis_id"]).startswith("generated_anchor_A_2"))
        self.assertEqual(mixed[0]["smiles_transformer_cluster_label"], 2)

    def test_adaptive_metrics_and_targets_expand_collapsed_strategy(self) -> None:
        raw_records = [
            {"target_strategy": "A", "target_cluster": 2, "new_smiles": "CCOC(F)F"},
            {"target_strategy": "A", "target_cluster": 2, "new_smiles": "CCOC(F)F"},
            {"target_strategy": "A", "target_cluster": 2, "new_smiles": "CCOC(F)(F)F"},
            {"target_strategy": "B", "target_cluster": 4, "new_smiles": "CCOC(C)(F)F"},
        ]
        filtered_df = pd.DataFrame(
            [
                {"target_strategy": "A", "target_cluster": 2, "rule_pass": False, "pubchem_status": "skipped_local_fail", "rule_fail_reason": "duplicate_candidate", "smiles_canonical": "CCOC(F)F"},
                {"target_strategy": "A", "target_cluster": 2, "rule_pass": False, "pubchem_status": "skipped_local_fail", "rule_fail_reason": "copied_seed;duplicate_candidate", "smiles_canonical": "CCOC(F)F"},
                {"target_strategy": "A", "target_cluster": 2, "rule_pass": True, "pubchem_status": "found", "rule_fail_reason": "", "smiles_canonical": "CCOC(F)(F)F"},
                {"target_strategy": "B", "target_cluster": 4, "rule_pass": True, "pubchem_status": "found", "rule_fail_reason": "", "smiles_canonical": "CCOC(C)(F)F"},
            ]
        )
        selected_df = pd.DataFrame(
            [
                {"target_strategy": "A", "target_cluster": 2, "smiles_canonical": "CCOC(F)(F)F"},
                {"target_strategy": "B", "target_cluster": 4, "smiles_canonical": "CCOC(C)(F)F"},
            ]
        )

        metrics = build_adaptive_round_metrics(0, raw_records, filtered_df, selected_df, self.config)
        a2 = metrics[(metrics["target_strategy"] == "A") & (metrics["target_cluster"] == 2)].iloc[0]
        self.assertEqual(int(a2["duplicate_count"]), 2)
        self.assertEqual(int(a2["selected_count"]), 1)

        targets = build_adaptive_strategy_targets({"A": 10, "B": 0, "C": 0}, metrics, self.config)
        self.assertGreater(targets["A"], 10)

        feedback = build_prompt_feedback("A", metrics, filtered_df, selected_df)
        self.assertIn(feedback["mode"], {"boundary_bridge", "blank_region_probe", "known_analog"})
        self.assertIn("CCOC(F)(F)F", feedback["successful_smiles"])
        self.assertIn("CCOC(F)F", feedback["avoid_smiles"])

    def test_adaptive_targets_shift_budget_when_a_collapses(self) -> None:
        metrics = pd.DataFrame(
            [
                {
                    "target_strategy": "A",
                    "target_cluster": 2,
                    "raw_count": 1000,
                    "selected_count": 20,
                    "duplicate_count": 900,
                    "copied_seed_count": 50,
                },
                {
                    "target_strategy": "B",
                    "target_cluster": 4,
                    "raw_count": 300,
                    "selected_count": 45,
                    "duplicate_count": 90,
                    "copied_seed_count": 20,
                },
                {
                    "target_strategy": "C",
                    "target_cluster": 8,
                    "raw_count": 120,
                    "selected_count": 30,
                    "duplicate_count": 20,
                    "copied_seed_count": 5,
                },
            ]
        )
        self.config.adaptive_exploration_fraction = 0.2
        targets = build_adaptive_strategy_targets({"A": 100, "B": 20, "C": 0}, metrics, self.config)
        self.assertGreater(targets["B"], 20)
        self.assertGreater(targets["C"], 0)
        self.assertLess(targets["A"], 250)

    def test_llm_yield_metrics_cap_low_acceptance_strategy(self) -> None:
        metrics = pd.DataFrame(
            [
                {
                    "target_strategy": "cl06_frontier",
                    "target_cluster": 6,
                    "raw_count": 100,
                    "selected_count": 20,
                    "pubchem_found_count": 20,
                    "duplicate_count": 10,
                    "copied_seed_count": 5,
                },
                {
                    "target_strategy": "cl08_boundary",
                    "target_cluster": 8,
                    "raw_count": 100,
                    "selected_count": 20,
                    "pubchem_found_count": 20,
                    "duplicate_count": 10,
                    "copied_seed_count": 5,
                },
            ]
        )
        self.config.strategy_templates = {
            "cl06_frontier": {"generation_depth": "frontier", "target_clusters": [6]},
            "cl08_boundary": {"generation_depth": "boundary", "target_clusters": [8]},
        }
        self.config.llm_min_strategy_accept_rate = 0.03
        self.config.llm_low_yield_cap = 6
        targets = build_adaptive_strategy_targets(
            {"cl06_frontier": 80, "cl08_boundary": 80},
            metrics,
            self.config,
            {
                "cl06_frontier": {"batches": 20, "parsed": 120, "accepted": 2, "accept_rate": 0.0167},
                "cl08_boundary": {"batches": 20, "parsed": 120, "accepted": 18, "accept_rate": 0.15},
            },
        )
        self.assertLessEqual(targets["cl06_frontier"], 6)
        self.assertGreater(targets["cl08_boundary"], targets["cl06_frontier"])

    def test_economical_budget_mode_limits_active_strategies(self) -> None:
        strategies = {
            "cl01_local": (1, "local", 0.08),
            "cl03_frontier": (3, "frontier", 0.10),
            "cl05_boundary": (5, "boundary", 0.07),
            "cl06_local": (6, "local", 0.02),
            "cl07_frontier": (7, "frontier", 0.06),
            "cl08_boundary": (8, "boundary", 0.09),
        }
        self.config.strategy_templates = {
            name: {"target_clusters": [cluster], "generation_depth": depth}
            for name, (cluster, depth, _rate) in strategies.items()
        }
        rows = []
        for name, (cluster, _depth, rate) in strategies.items():
            rows.append(
                {
                    "target_strategy": name,
                    "target_cluster": cluster,
                    "raw_count": 100,
                    "selected_count": int(rate * 100),
                    "pubchem_found_count": int(rate * 100),
                    "duplicate_count": 10,
                    "copied_seed_count": 5,
                }
            )
        self.config.adaptive_budget_mode = "economical"
        self.config.max_active_strategies_per_refill = 3
        self.config.coverage_reserve_fraction = 0.34
        self.config.exploration_reserve_fraction = 0.34
        self.config.strategy_pause_min_accept_rate = 0.03
        self.config.strategy_pause_patience = 2
        targets = build_adaptive_strategy_targets(
            {name: 50 for name in strategies},
            pd.DataFrame(rows),
            self.config,
            {
                "cl06_local": {"batches": 20, "parsed": 120, "accepted": 1, "accept_rate": 0.008},
                "cl03_frontier": {"batches": 20, "parsed": 120, "accepted": 20, "accept_rate": 0.167},
                "cl08_boundary": {"batches": 20, "parsed": 120, "accepted": 18, "accept_rate": 0.15},
                "cl01_local": {"batches": 20, "parsed": 120, "accepted": 12, "accept_rate": 0.10},
            },
        )
        active = [name for name, value in targets.items() if value > 0]
        self.assertLessEqual(len(active), 3)
        self.assertEqual(targets["cl06_local"], 0)
        self.assertGreater(targets["cl03_frontier"], 0)

    def test_dynamic_refill_targets_shift_budget_to_productive_strategies(self) -> None:
        self.config.strategy_mode = "cluster"
        self.config.target_unique = 120
        self.config.adaptive_quota_mode = "dynamic"
        self.config.dynamic_probe_per_strategy = 1
        self.config.dynamic_pause_patience = 2
        self.config.dynamic_pause_min_raw = 10
        self.config.dynamic_max_cluster_fraction = 0.60
        self.config.strategy_templates = {
            "cl02_local": {"target_clusters": [2], "generation_depth": "local"},
            "cl02_boundary": {"target_clusters": [2], "generation_depth": "boundary"},
            "cl07_local": {"target_clusters": [7], "generation_depth": "local"},
            "cl07_frontier": {"target_clusters": [7], "generation_depth": "frontier"},
        }
        selected_df = pd.DataFrame(
            [
                {"target_strategy": "cl02_boundary", "target_cluster": 2},
                {"target_strategy": "cl02_boundary", "target_cluster": 2},
            ]
        )
        round0 = pd.DataFrame(
            [
                {"round_index": 0, "target_strategy": "cl02_boundary", "target_cluster": 2, "raw_count": 20, "selected_count": 5, "pubchem_found_count": 5, "duplicate_count": 1, "copied_seed_count": 0},
                {"round_index": 0, "target_strategy": "cl07_local", "target_cluster": 7, "raw_count": 20, "selected_count": 0, "pubchem_found_count": 0, "duplicate_count": 18, "copied_seed_count": 0},
                {"round_index": 0, "target_strategy": "cl02_local", "target_cluster": 2, "raw_count": 10, "selected_count": 1, "pubchem_found_count": 1, "duplicate_count": 1, "copied_seed_count": 0},
                {"round_index": 0, "target_strategy": "cl07_frontier", "target_cluster": 7, "raw_count": 10, "selected_count": 1, "pubchem_found_count": 1, "duplicate_count": 1, "copied_seed_count": 0},
            ]
        )
        round1 = pd.DataFrame(
            [
                {"round_index": 1, "target_strategy": "cl02_boundary", "target_cluster": 2, "raw_count": 40, "selected_count": 12, "pubchem_found_count": 12, "duplicate_count": 2, "copied_seed_count": 0},
                {"round_index": 1, "target_strategy": "cl07_local", "target_cluster": 7, "raw_count": 40, "selected_count": 0, "pubchem_found_count": 0, "duplicate_count": 36, "copied_seed_count": 0},
                {"round_index": 1, "target_strategy": "cl02_local", "target_cluster": 2, "raw_count": 20, "selected_count": 2, "pubchem_found_count": 2, "duplicate_count": 2, "copied_seed_count": 0},
                {"round_index": 1, "target_strategy": "cl07_frontier", "target_cluster": 7, "raw_count": 20, "selected_count": 3, "pubchem_found_count": 3, "duplicate_count": 2, "copied_seed_count": 0},
            ]
        )
        targets = build_dynamic_refill_targets(
            selected_df,
            self.config,
            [round0, round1],
            {
                "cl02_boundary": {"batches": 6, "parsed": 60, "accepted": 50, "accept_rate": 0.83},
                "cl07_local": {"batches": 6, "parsed": 60, "accepted": 1, "accept_rate": 0.017},
            },
        )
        self.assertGreater(targets["cl02_boundary"], targets["cl07_local"])
        self.assertEqual(targets["cl07_local"], 0)
        self.assertGreater(sum(targets.values()), 0)

    def test_dynamic_refill_uses_productive_full_clusters_at_tail(self) -> None:
        self.config.strategy_mode = "cluster"
        self.config.target_unique = 120
        self.config.adaptive_quota_mode = "dynamic"
        self.config.dynamic_probe_per_strategy = 1
        self.config.dynamic_productive_cluster_slack = 1.0
        self.config.dynamic_productive_budget_fraction = 0.85
        self.config.dynamic_max_cluster_fraction = 0.80
        self.config.strategy_templates = {
            "cl02_local": {"target_clusters": [2], "generation_depth": "local"},
            "cl02_boundary": {"target_clusters": [2], "generation_depth": "boundary"},
            "cl07_local": {"target_clusters": [7], "generation_depth": "local"},
            "cl07_boundary": {"target_clusters": [7], "generation_depth": "boundary"},
        }
        selected_df = pd.DataFrame(
            [{"target_strategy": "cl02_boundary", "target_cluster": 2} for _ in range(80)]
            + [{"target_strategy": "cl07_local", "target_cluster": 7} for _ in range(10)]
        )
        round0 = pd.DataFrame(
            [
                {"round_index": 0, "target_strategy": "cl02_boundary", "target_cluster": 2, "raw_count": 100, "selected_count": 30, "pubchem_found_count": 30, "duplicate_count": 5, "copied_seed_count": 0},
                {"round_index": 0, "target_strategy": "cl02_local", "target_cluster": 2, "raw_count": 80, "selected_count": 20, "pubchem_found_count": 20, "duplicate_count": 5, "copied_seed_count": 0},
                {"round_index": 0, "target_strategy": "cl07_local", "target_cluster": 7, "raw_count": 40, "selected_count": 0, "pubchem_found_count": 0, "duplicate_count": 30, "copied_seed_count": 0},
                {"round_index": 0, "target_strategy": "cl07_boundary", "target_cluster": 7, "raw_count": 40, "selected_count": 1, "pubchem_found_count": 1, "duplicate_count": 20, "copied_seed_count": 0},
            ]
        )
        targets = build_dynamic_refill_targets(
            selected_df,
            self.config,
            [round0],
            {
                "cl02_boundary": {"batches": 4, "parsed": 80, "accepted": 60, "accept_rate": 0.75},
                "cl02_local": {"batches": 4, "parsed": 80, "accepted": 50, "accept_rate": 0.625},
                "cl07_local": {"batches": 4, "parsed": 80, "accepted": 2, "accept_rate": 0.025},
            },
        )
        self.assertGreater(targets["cl02_boundary"] + targets["cl02_local"], 0)
        self.assertGreater(sum(targets.values()), targets["cl07_local"])

    def test_depth_aware_throttle_reduces_low_yield_local_budget(self) -> None:
        self.config.strategy_mode = "cluster"
        self.config.target_unique = 160
        self.config.adaptive_quota_mode = "dynamic"
        self.config.dynamic_probe_per_strategy = 1
        self.config.dynamic_depth_throttle = True
        self.config.dynamic_local_throttle_min_multiplier = 0.25
        self.config.dynamic_local_throttle_yield_threshold = 0.08
        self.config.dynamic_local_throttle_collapse_threshold = 0.70
        self.config.dynamic_open_growth_multiplier = 1.30
        self.config.dynamic_productive_cluster_slack = 1.0
        self.config.dynamic_productive_budget_fraction = 0.85
        self.config.dynamic_max_cluster_fraction = 0.90
        self.config.strategy_templates = {
            "cl02_local": {"target_clusters": [2], "generation_depth": "local"},
            "cl02_boundary": {"target_clusters": [2], "generation_depth": "boundary"},
            "cl02_frontier": {"target_clusters": [2], "generation_depth": "frontier"},
            "cl02_open": {"target_clusters": [2], "generation_depth": "open"},
            "cl07_local": {"target_clusters": [7], "generation_depth": "local"},
            "cl07_boundary": {"target_clusters": [7], "generation_depth": "boundary"},
            "cl07_frontier": {"target_clusters": [7], "generation_depth": "frontier"},
            "cl07_open": {"target_clusters": [7], "generation_depth": "open"},
        }
        selected_df = pd.DataFrame(
            [{"target_strategy": "cl02_boundary", "target_cluster": 2} for _ in range(20)]
            + [{"target_strategy": "cl07_open", "target_cluster": 7} for _ in range(10)]
        )
        round0 = pd.DataFrame(
            [
                {"round_index": 0, "target_strategy": "cl02_local", "target_cluster": 2, "raw_count": 100, "selected_count": 2, "pubchem_found_count": 2, "duplicate_count": 85, "copied_seed_count": 5},
                {"round_index": 0, "target_strategy": "cl02_boundary", "target_cluster": 2, "raw_count": 80, "selected_count": 14, "pubchem_found_count": 14, "duplicate_count": 10, "copied_seed_count": 2},
                {"round_index": 0, "target_strategy": "cl02_frontier", "target_cluster": 2, "raw_count": 80, "selected_count": 12, "pubchem_found_count": 12, "duplicate_count": 8, "copied_seed_count": 1},
                {"round_index": 0, "target_strategy": "cl02_open", "target_cluster": 2, "raw_count": 50, "selected_count": 15, "pubchem_found_count": 15, "duplicate_count": 0, "copied_seed_count": 0},
                {"round_index": 0, "target_strategy": "cl07_local", "target_cluster": 7, "raw_count": 100, "selected_count": 1, "pubchem_found_count": 1, "duplicate_count": 86, "copied_seed_count": 6},
                {"round_index": 0, "target_strategy": "cl07_boundary", "target_cluster": 7, "raw_count": 80, "selected_count": 10, "pubchem_found_count": 10, "duplicate_count": 12, "copied_seed_count": 2},
                {"round_index": 0, "target_strategy": "cl07_frontier", "target_cluster": 7, "raw_count": 80, "selected_count": 9, "pubchem_found_count": 9, "duplicate_count": 10, "copied_seed_count": 2},
                {"round_index": 0, "target_strategy": "cl07_open", "target_cluster": 7, "raw_count": 50, "selected_count": 18, "pubchem_found_count": 18, "duplicate_count": 0, "copied_seed_count": 0},
            ]
        )
        targets = build_dynamic_refill_targets(
            selected_df,
            self.config,
            [round0],
            {
                "cl02_local": {"batches": 10, "parsed": 160, "accepted": 10, "accept_rate": 0.0625},
                "cl07_local": {"batches": 10, "parsed": 160, "accepted": 8, "accept_rate": 0.05},
                "cl02_open": {"batches": 8, "parsed": 120, "accepted": 60, "accept_rate": 0.50},
                "cl07_open": {"batches": 8, "parsed": 120, "accepted": 65, "accept_rate": 0.542},
            },
        )
        local_total = targets["cl02_local"] + targets["cl07_local"]
        exploration_total = (
            targets["cl02_boundary"]
            + targets["cl02_frontier"]
            + targets["cl02_open"]
            + targets["cl07_boundary"]
            + targets["cl07_frontier"]
            + targets["cl07_open"]
        )
        self.assertLess(local_total, exploration_total)
        self.assertLessEqual(targets["cl02_local"], 2)
        self.assertGreater(targets["cl02_open"] + targets["cl07_open"], 0)

    def test_dynamic_refill_stage_target_budget_does_not_shrink_at_tail(self) -> None:
        self.config.strategy_mode = "cluster"
        self.config.target_unique = 100
        self.config.adaptive_quota_mode = "dynamic"
        self.config.refill_budget_mode = "stage_target"
        self.config.refill_budget_multiplier = 1.0
        self.config.dynamic_probe_per_strategy = 1
        self.config.dynamic_max_cluster_fraction = 1.0
        self.config.dynamic_depth_throttle = False
        self.config.strategy_templates = {
            "cl02_boundary": {"target_clusters": [2], "generation_depth": "boundary"},
            "cl07_frontier": {"target_clusters": [7], "generation_depth": "frontier"},
        }
        selected_df = pd.DataFrame(
            [{"target_strategy": "cl02_boundary", "target_cluster": 2} for _ in range(98)]
        )
        targets = build_dynamic_refill_targets(selected_df, self.config, [], {})
        self.assertGreaterEqual(sum(targets.values()), 100)

    def test_dynamic_refill_remaining_budget_preserves_old_tail_behavior(self) -> None:
        self.config.strategy_mode = "cluster"
        self.config.target_unique = 100
        self.config.adaptive_quota_mode = "dynamic"
        self.config.refill_budget_mode = "remaining"
        self.config.dynamic_probe_per_strategy = 1
        self.config.dynamic_max_cluster_fraction = 1.0
        self.config.dynamic_depth_throttle = False
        self.config.strategy_templates = {
            "cl02_boundary": {"target_clusters": [2], "generation_depth": "boundary"},
            "cl07_frontier": {"target_clusters": [7], "generation_depth": "frontier"},
        }
        selected_df = pd.DataFrame(
            [{"target_strategy": "cl02_boundary", "target_cluster": 2} for _ in range(98)]
        )
        targets = build_dynamic_refill_targets(selected_df, self.config, [], {})
        self.assertLess(sum(targets.values()), 100)

    def test_build_llm_yield_metrics_reads_recent_refills(self) -> None:
        ensure_generation_dirs(self.config)
        path = self.config.output_dir / "checkpoints" / "llm_success_batches.jsonl"
        path.write_text(
            "\n".join(
                [
                    '{"batch_id":"refill001_cl01_local_c01_r001_b0001","strategy":"cl01_local","status":"success","parsed_count":6,"accepted_count":6}',
                    '{"batch_id":"refill002_cl01_local_c01_r001_b0001","strategy":"cl01_local","status":"success","parsed_count":6,"accepted_count":1}',
                    '{"batch_id":"refill002_cl02_frontier_c02_r001_b0001","strategy":"cl02_frontier","status":"success","parsed_count":6,"accepted_count":3}',
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        self.config.llm_yield_window_refills = 1
        metrics = build_llm_yield_metrics(self.config)
        self.assertAlmostEqual(metrics["cl01_local"]["accept_rate"], 1 / 6, places=5)
        self.assertAlmostEqual(metrics["cl02_frontier"]["accept_rate"], 3 / 6, places=5)

    def test_test_config_never_writes_inside_the_repository(self) -> None:
        # Regression guard: GenerationConfig defaults docs_dir and config_dir at
        # tracked repo directories, so build_rulebook used to overwrite
        # Molecular_Space_Generation/configs/cluster_generation_plan.json and
        # docs/electrolyte_smiles_rulebook.md on every test run.
        for attr in ("output_dir", "assets_dir", "docs_dir", "config_dir"):
            path = Path(getattr(self.config, attr)).resolve()
            self.assertFalse(
                path.is_relative_to(REPO_ROOT),
                f"config.{attr} points inside the repository at {path}",
            )

    def test_cluster_strategy_mode_builds_depth_strategies(self) -> None:
        config = _sandbox_writable_dirs(
            make_default_config(), Path(self.tempdir.name)
        )
        config.target_unique = 90
        configure_cluster_centric_strategies(config)
        self.assertTrue(config.strategy_templates)
        self.assertEqual(sum(config.strategy_targets.values()), 90)
        depths = {spec.get("generation_depth") for spec in config.strategy_templates.values()}
        self.assertEqual(depths, {"local", "boundary", "frontier", "open"})
        clusters = {int(spec["target_clusters"][0]) for spec in config.strategy_templates.values()}
        self.assertGreaterEqual(len(clusters), 3)

    def test_open_prompt_uses_loose_context_blank_space_language(self) -> None:
        configure_cluster_centric_strategies(self.config)
        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        strategy_rule = next(item for item in rulebook["strategies"] if item["strategy"].endswith("_open"))
        cluster_id = int(strategy_rule["target_clusters"][0])
        cluster_rule = next(item for item in strategy_rule["cluster_rules"] if item["target_cluster"] == cluster_id)
        seeds_df = load_seed_dataset_with_smiles_clusters(self.config)
        seed_batch = _build_seed_pool(seeds_df, cluster_id).head(2).to_dict(orient="records")
        prompt = build_generation_prompt(
            strategy_rule,
            cluster_rule,
            seed_batch,
            target_count=2,
            feedback={"mode": "open_space_probe"},
        )
        self.assertIn("Generation depth: open", prompt)
        self.assertIn("seed molecules are loose context, not templates", prompt)
        self.assertIn("Reference cluster:", prompt)
        self.assertIn("loose context only", prompt)
        self.assertIn("gaps between clusters", prompt)

    def test_open_selector_rewards_moderate_novelty_without_strict_hit(self) -> None:
        self.config.strategy_mode = "legacy_abc"
        self.config.strategy_targets = {"cl02_open": 2}
        self.config.strategy_templates = {"cl02_open": {"target_clusters": [2], "generation_depth": "open"}}
        mapped_df = pd.DataFrame(
            [
                {
                    "candidate_id": "open_strict",
                    "target_strategy": "cl02_open",
                    "target_cluster": 2,
                    "smiles_canonical": "CCOC(F)F",
                    "rule_pass": True,
                    "smiles_transformer_cluster": 2,
                    "target_cluster_rank_in_smiles_space": 1.0,
                    "target_cluster_centroid_similarity": 0.95,
                    "smiles_transformer_non_noise_cluster_count": 8,
                    "ecfp_similarity": 0.80,
                    "smiles_transformer_similarity": 0.95,
                    "pubchem_status": "found",
                },
                {
                    "candidate_id": "open_band",
                    "target_strategy": "cl02_open",
                    "target_cluster": 2,
                    "smiles_canonical": "CCOC(=O)OC(F)(F)F",
                    "rule_pass": True,
                    "smiles_transformer_cluster": 7,
                    "target_cluster_rank_in_smiles_space": 3.0,
                    "target_cluster_centroid_similarity": 0.70,
                    "smiles_transformer_non_noise_cluster_count": 8,
                    "ecfp_similarity": 0.72,
                    "smiles_transformer_similarity": 0.62,
                    "pubchem_status": "found",
                },
            ]
        )
        selected = select_candidates(mapped_df, self.config)
        self.assertEqual(selected.loc[0, "candidate_id"], "open_band")
        self.assertEqual(float(selected.loc[0, "coverage_strict"]), 0.0)
        self.assertGreater(float(selected.loc[0, "exploration_score"]), float(selected.loc[1, "exploration_score"]))

    def test_frontier_selector_prefers_edge_novelty_over_seed_copy_similarity(self) -> None:
        self.config.strategy_mode = "legacy_abc"
        self.config.strategy_targets = {"cl02_frontier": 2}
        self.config.strategy_templates = {"cl02_frontier": {"target_clusters": [2], "generation_depth": "frontier"}}
        mapped_df = pd.DataFrame(
            [
                {
                    "candidate_id": "frontier_seed_like",
                    "target_strategy": "cl02_frontier",
                    "target_cluster": 2,
                    "smiles_canonical": "CCOC(F)F",
                    "rule_pass": True,
                    "smiles_transformer_cluster": 2,
                    "target_cluster_rank_in_smiles_space": 1.0,
                    "target_cluster_centroid_similarity": 0.95,
                    "smiles_transformer_non_noise_cluster_count": 8,
                    "ecfp_similarity": 0.85,
                    "smiles_transformer_similarity": 0.96,
                    "pubchem_status": "found",
                },
                {
                    "candidate_id": "frontier_edge",
                    "target_strategy": "cl02_frontier",
                    "target_cluster": 2,
                    "smiles_canonical": "CCOC(=O)N(CF)C(F)F",
                    "rule_pass": True,
                    "smiles_transformer_cluster": 4,
                    "target_cluster_rank_in_smiles_space": 3.0,
                    "target_cluster_centroid_similarity": 0.76,
                    "smiles_transformer_non_noise_cluster_count": 8,
                    "ecfp_similarity": 0.55,
                    "smiles_transformer_similarity": 0.68,
                    "pubchem_status": "found",
                },
            ]
        )
        selected = select_candidates(mapped_df, self.config)
        self.assertEqual(selected.loc[0, "candidate_id"], "frontier_edge")
        self.assertGreater(float(selected.loc[0, "selector_score"]), float(selected.loc[1, "selector_score"]))

    def test_cluster_mode_selector_uses_total_quota_not_strategy_quota(self) -> None:
        self.config.strategy_mode = "cluster"
        self.config.target_unique = 3
        configure_cluster_centric_strategies(self.config)
        mapped_df = pd.DataFrame(
            [
                {
                    "candidate_id": "x1",
                    "target_strategy": "cl02_frontier",
                    "target_cluster": 2,
                    "smiles_canonical": "CCOC(F)(F)F",
                    "rule_pass": True,
                    "smiles_transformer_cluster": 2,
                    "target_cluster_rank_in_smiles_space": 1.0,
                    "target_cluster_centroid_similarity": 0.9,
                    "smiles_transformer_non_noise_cluster_count": 8,
                    "ecfp_similarity": 0.5,
                    "smiles_transformer_similarity": 0.5,
                },
                {
                    "candidate_id": "x2",
                    "target_strategy": "cl07_boundary",
                    "target_cluster": 7,
                    "smiles_canonical": "CCOC(=O)OC(F)(F)F",
                    "rule_pass": True,
                    "smiles_transformer_cluster": 7,
                    "target_cluster_rank_in_smiles_space": 1.0,
                    "target_cluster_centroid_similarity": 0.9,
                    "smiles_transformer_non_noise_cluster_count": 8,
                    "ecfp_similarity": 0.5,
                    "smiles_transformer_similarity": 0.5,
                },
                {
                    "candidate_id": "x3",
                    "target_strategy": "cl09_local",
                    "target_cluster": 9,
                    "smiles_canonical": "FC(F)(F)OC(F)(F)F",
                    "rule_pass": True,
                    "smiles_transformer_cluster": 9,
                    "target_cluster_rank_in_smiles_space": 1.0,
                    "target_cluster_centroid_similarity": 0.9,
                    "smiles_transformer_non_noise_cluster_count": 8,
                    "ecfp_similarity": 0.5,
                    "smiles_transformer_similarity": 0.5,
                },
            ]
        )
        selected = select_candidates(mapped_df, self.config)
        self.assertEqual(len(selected), 3)

    def test_cluster_mode_keeps_all_selected_above_target(self) -> None:
        self.config.strategy_mode = "cluster"
        self.config.target_unique = 2
        self.config.keep_all_selected_above_target = True
        configure_cluster_centric_strategies(self.config)
        rows = []
        smiles_values = ["CCOC(F)(F)F", "CCCOC(F)(F)F", "FC(F)(F)CNC(F)(F)F"]
        for idx, cluster in enumerate([2, 2, 7]):
            rows.append(
                {
                    "candidate_id": f"x{idx}",
                    "target_strategy": "cl02_local" if cluster == 2 else "cl07_local",
                    "target_cluster": cluster,
                    "smiles_canonical": smiles_values[idx],
                    "rule_pass": True,
                    "smiles_transformer_cluster": cluster,
                    "target_cluster_rank_in_smiles_space": 1.0,
                    "target_cluster_centroid_similarity": 0.9,
                    "smiles_transformer_non_noise_cluster_count": 8,
                    "ecfp_similarity": 0.5,
                    "smiles_transformer_similarity": 0.5,
                    "pubchem_status": "found",
                }
            )
        selected = select_candidates(pd.DataFrame(rows), self.config)
        self.assertEqual(len(selected), 3)

    @mock.patch("Molecular_Space_Generation.src.generator.time.sleep", return_value=None)
    @mock.patch("Molecular_Space_Generation.src.generator.call_chat_text")
    @mock.patch("Molecular_Space_Generation.src.generator.create_chat_client")
    def test_llm_retry_resume_and_failure_logs(
        self,
        mock_create_client: mock.Mock,
        mock_call_llm: mock.Mock,
        _mock_sleep: mock.Mock,
    ) -> None:
        self.config.generator_backend = "llm"
        self.config.strategy_targets = {"A": 3, "B": 0, "C": 0}
        self.config.strategy_templates["A"]["target_clusters"] = [2]
        self.config.oversample_factor = 1.0
        self.config.prompt_seed_batch_size = 1000
        self.config.max_candidates_per_prompt = 3
        self.config.max_llm_rounds = 1
        self.config.llm_max_retries = 1
        self.config.llm_raw_dedup = False
        ensure_generation_dirs(self.config)

        mock_create_client.return_value = object()
        mock_call_llm.side_effect = [
            RuntimeError("transient api error"),
            "["
            '{"source_seed_ids":["mol_0001"],"target_strategy":"A","target_cluster":2,"new_smiles":"CCOC(F)(F)F","design_rationale":"retry success"},'
            '{"source_seed_ids":["mol_0002"],"target_strategy":"A","target_cluster":2,"new_smiles":"CCOC(C)F","design_rationale":"batch item 2"},'
            '{"source_seed_ids":["mol_0003"],"target_strategy":"A","target_cluster":2,"new_smiles":"CCOC(C)(F)F","design_rationale":"batch item 3"}'
            "]",
        ]

        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        first_records = generate_candidates(context, rulebook, self.config)
        self.assertEqual(len(first_records), 3)

        failure_log = self.config.output_dir / "llm_logs" / "failures" / "failed_batches.jsonl"
        success_log = self.config.output_dir / "checkpoints" / "llm_success_batches.jsonl"
        prompt_dir = self.config.output_dir / "llm_logs" / "prompts"
        response_dir = self.config.output_dir / "llm_logs" / "responses"
        self.assertTrue(failure_log.exists())
        self.assertTrue(success_log.exists())
        self.assertTrue(any(prompt_dir.iterdir()))
        self.assertTrue(any(response_dir.iterdir()))

        first_call_count = mock_call_llm.call_count
        second_records = generate_candidates(context, rulebook, self.config)
        self.assertEqual(len(second_records), len(first_records))
        self.assertEqual(mock_call_llm.call_count, first_call_count)

    @mock.patch("Molecular_Space_Generation.src.generator.time.sleep", return_value=None)
    @mock.patch("Molecular_Space_Generation.src.generator.call_chat_text")
    @mock.patch("Molecular_Space_Generation.src.generator.create_chat_client")
    def test_llm_parallel_workers_generate_batches(
        self,
        mock_create_client: mock.Mock,
        mock_call_llm: mock.Mock,
        _mock_sleep: mock.Mock,
    ) -> None:
        self.config.generator_backend = "llm"
        self.config.resume = False
        self.config.strategy_targets = {"A": 4, "B": 0, "C": 0}
        self.config.strategy_templates["A"]["target_clusters"] = [2]
        self.config.oversample_factor = 1.0
        self.config.prompt_seed_batch_size = 1000
        self.config.max_candidates_per_prompt = 1
        self.config.max_llm_rounds = 4
        self.config.llm_workers = 2
        self.config.llm_rate_limit_sec = 0.0
        ensure_generation_dirs(self.config)

        mock_create_client.return_value = object()
        mock_call_llm.side_effect = [
            f'[{{"source_seed_ids":[],"target_cluster":2,"new_smiles":"CCOC(F)F{i}","design_rationale":"parallel {i}"}}]'
            for i in range(4)
        ]

        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        records = generate_candidates(context, rulebook, self.config)

        self.assertEqual(len(records), 4)
        self.assertEqual(mock_call_llm.call_count, 4)
        self.assertEqual(len({row["llm_batch_id"] for row in records}), 4)

    @mock.patch("Molecular_Space_Generation.src.generator.time.sleep", return_value=None)
    @mock.patch("Molecular_Space_Generation.src.generator.call_chat_text")
    @mock.patch("Molecular_Space_Generation.src.generator.create_chat_client")
    def test_llm_additional_mode_appends_shortage_batches(
        self,
        mock_create_client: mock.Mock,
        mock_call_llm: mock.Mock,
        _mock_sleep: mock.Mock,
    ) -> None:
        self.config.generator_backend = "llm"
        self.config.resume = True
        self.config.strategy_targets = {"A": 2, "B": 0, "C": 0}
        self.config.strategy_templates["A"]["target_clusters"] = [2]
        self.config.oversample_factor = 1.0
        self.config.prompt_seed_batch_size = 1000
        self.config.max_candidates_per_prompt = 2
        self.config.max_llm_rounds = 1
        self.config.llm_rate_limit_sec = 0.0
        self.config.llm_raw_dedup = False
        ensure_generation_dirs(self.config)

        mock_create_client.return_value = object()
        mock_call_llm.side_effect = [
            '[{"source_seed_ids":[],"target_cluster":2,"new_smiles":"CCOC(F)F","design_rationale":"initial"}]',
            '[{"source_seed_ids":[],"target_cluster":2,"new_smiles":"CCOC(C)F","design_rationale":"refill"}]',
        ]

        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        first_records = generate_candidates(context, rulebook, self.config)
        refill_records = generate_candidates(
            context,
            rulebook,
            self.config,
            strategy_targets={"A": 1, "B": 0, "C": 0},
            additional_mode=True,
            batch_namespace="refill001",
        )

        self.assertEqual(len(first_records), 1)
        self.assertEqual(len(refill_records), 2)
        self.assertTrue(any(str(row["llm_batch_id"]).startswith("refill001_") for row in refill_records))

    @mock.patch("Molecular_Space_Generation.src.generator.time.sleep", return_value=None)
    @mock.patch("Molecular_Space_Generation.src.generator.call_chat_text")
    @mock.patch("Molecular_Space_Generation.src.generator.create_chat_client")
    def test_llm_raw_dedup_skips_seed_and_duplicate_outputs(
        self,
        mock_create_client: mock.Mock,
        mock_call_llm: mock.Mock,
        _mock_sleep: mock.Mock,
    ) -> None:
        self.config.generator_backend = "llm"
        self.config.resume = False
        self.config.strategy_targets = {"A": 4, "B": 0, "C": 0}
        self.config.strategy_templates["A"]["target_clusters"] = [2]
        self.config.oversample_factor = 1.0
        self.config.prompt_seed_batch_size = 1000
        self.config.max_candidates_per_prompt = 4
        self.config.max_llm_rounds = 1
        self.config.llm_rate_limit_sec = 0.0
        self.config.llm_raw_dedup = True
        ensure_generation_dirs(self.config)

        seed_smiles = str(_build_seed_pool(load_seed_dataset_with_smiles_clusters(self.config), 2).iloc[0]["smiles_canonical"])
        mock_create_client.return_value = object()
        mock_call_llm.return_value = (
            "["
            f'{{"source_seed_ids":[],"target_cluster":2,"new_smiles":"{seed_smiles}","design_rationale":"copy seed"}},'
            '{"source_seed_ids":[],"target_cluster":2,"new_smiles":"CCCOC(F)(F)F","design_rationale":"new"}'
            ',{"source_seed_ids":[],"target_cluster":2,"new_smiles":"CCCOC(F)(F)F","design_rationale":"duplicate"}'
            "]"
        )

        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        records = generate_candidates(context, rulebook, self.config)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["new_smiles"], "CCCOC(F)(F)F")

    @mock.patch("Molecular_Space_Generation.src.generator.time.sleep", return_value=None)
    @mock.patch("Molecular_Space_Generation.src.generator.call_chat_text")
    @mock.patch("Molecular_Space_Generation.src.generator.create_chat_client")
    @needs_seed_features
    def test_llm_integration_yields_nonzero_soft_coverage(
        self,
        mock_create_client: mock.Mock,
        mock_call_llm: mock.Mock,
        _mock_sleep: mock.Mock,
    ) -> None:
        self.config.generator_backend = "llm"
        self.config.resume = False
        self.config.strategy_targets = {"A": 3, "B": 0, "C": 0}
        self.config.oversample_factor = 1.0
        self.config.prompt_seed_batch_size = 1000
        self.config.max_candidates_per_prompt = 3
        self.config.max_llm_rounds = 1
        ensure_generation_dirs(self.config)

        candidate_cluster_map = {
            "O=C1OCC(F)(C(F)(F)F)O1": 2,
            "CCOC(=O)C(C)(F)C(F)(F)F": 7,
            "FC(F)(F)OC(F)(F)C(F)(F)F": 9,
        }
        projection = pd.read_csv(resolve_io_path(resolve_smiles_space_file(self.config, "smiles_transformer_projection.csv")))
        seed_features = np.load(resolve_io_path(resolve_smiles_space_file(self.config, "smiles_transformer_features.npy")))
        cluster_feature = {
            cluster: seed_features[projection.index[projection["cluster_label"] == cluster][0]]
            for cluster in {2, 7, 9}
        }

        def fake_embedder(smiles_list: list[str], **_kwargs: object) -> np.ndarray:
            rows = np.vstack([cluster_feature[candidate_cluster_map[smiles]] for smiles in smiles_list]).astype(np.float32)
            return _normalize_rows(rows)

        mock_create_client.return_value = object()
        mock_call_llm.side_effect = [
            '[{"source_seed_ids":[],"target_strategy":"ignored","target_cluster":999,"new_smiles":"O=C1OCC(F)(C(F)(F)F)O1","design_rationale":"cluster 2"}]',
            '[{"source_seed_ids":[],"target_strategy":"ignored","target_cluster":999,"new_smiles":"CCOC(=O)C(C)(F)C(F)(F)F","design_rationale":"cluster 7"}]',
            '[{"source_seed_ids":[],"target_strategy":"ignored","target_cluster":999,"new_smiles":"FC(F)(F)OC(F)(F)C(F)(F)F","design_rationale":"cluster 9"}]',
        ]

        with mock.patch(
            "Molecular_Space_Generation.src.space_mapper._compute_candidate_smiles_transformer_features",
            side_effect=fake_embedder,
        ):
            with mock.patch(
                "Molecular_Space_Generation.src.pubchem_validator.query_pubchem_cids",
                side_effect=lambda smiles, _config: PubChemValidationResult(
                    status="found",
                    cids=[1000 + len(smiles)],
                    query_smiles=smiles,
                    checked=True,
                ),
            ):
                result = run_pipeline(self.config, "all")

        self.assertEqual(int(result["selected_count"]), 3)
        selected = pd.read_csv(self.config.output_dir / "final" / "candidates_selected_20k.csv")
        self.assertTrue((selected["coverage_score"] > 0.0).all())
        self.assertGreaterEqual(int(selected["coverage_strict"].sum()), 1)
        self.assertTrue((selected["pubchem_status"] == "found").all())


if __name__ == "__main__":
    unittest.main()


class RecordedPathTests(unittest.TestCase):
    """Provenance records must not carry the writer's disk layout.

    The staged-generation records shipped with entries like
    `C:\\Users\\<name>\\...`, which is wrong on every machine but one and tells a
    later reader nothing they can act on. `docs/repository_conventions.md` asks for
    repo-relative paths; this pins that the recording helpers honour it.
    """

    def test_paths_inside_the_repository_are_recorded_relative(self) -> None:
        from Molecular_Space_Generation.src.io_utils import REPO_ROOT, record_path

        target = REPO_ROOT / "Molecular_Space_Definition" / "outputs" / "x.csv"
        self.assertEqual(
            record_path(target), "Molecular_Space_Definition/outputs/x.csv"
        )
        # Forward slashes even when written on Windows, so one record reads the
        # same everywhere.
        self.assertNotIn("\\", record_path(target))

    def test_paths_outside_the_repository_keep_their_location(self) -> None:
        from Molecular_Space_Generation.src.io_utils import record_path

        outside = Path(tempfile.gettempdir()).resolve() / "external_export.csv"
        self.assertEqual(record_path(outside), str(outside))

    def test_recorded_paths_resolve_back_including_older_absolute_records(self) -> None:
        from Molecular_Space_Generation.src.io_utils import (
            REPO_ROOT,
            record_path,
            recorded_path,
        )

        target = REPO_ROOT / "Molecular_Space_Generation" / "outputs" / "stage.json"
        self.assertEqual(recorded_path(record_path(target)), target)
        # Manifests already on disk carry absolute paths; they must keep working.
        self.assertEqual(recorded_path(str(target)), target)
