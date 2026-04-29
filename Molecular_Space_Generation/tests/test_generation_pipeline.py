from __future__ import annotations

import tempfile
import sys
import unittest
import http.client
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from Molecular_Space_Definition.scripts.analysis import space_analysis
from Molecular_Space_Generation.scripts.config import make_default_config, ensure_generation_dirs
from Molecular_Space_Generation.scripts.context_builder import build_generation_context
from Molecular_Space_Generation.scripts.filters import filter_candidates
from Molecular_Space_Generation.scripts.generator import (
    _build_seed_pool,
    _template_generate_for_strategy,
    _normalize_source_seed_ids,
    generate_candidates,
)
from Molecular_Space_Generation.scripts.io_utils import resolve_io_path
from Molecular_Space_Generation.scripts.pipeline import build_arg_parser, run_pipeline
from Molecular_Space_Generation.scripts.prompt_builder import build_generation_prompt
from Molecular_Space_Generation.scripts.pubchem_validator import PubChemValidationResult
from Molecular_Space_Generation.scripts import pubchem_validator
from Molecular_Space_Generation.scripts.rulebook_builder import build_rulebook
from Molecular_Space_Generation.scripts.selector import select_candidates
from Molecular_Space_Generation.scripts.space_data import (
    load_seed_dataset_with_smiles_clusters,
    resolve_smiles_space_file,
)
from Molecular_Space_Generation.scripts.space_mapper import _ecfp_feature, map_candidates_to_space


def _normalize_rows(values: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    norms = np.where(norms > 0, norms, 1.0)
    return values / norms


class GenerationPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.config = make_default_config()
        self.config.output_dir = Path(self.tempdir.name) / "generation_test"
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
        config = make_default_config()
        config.space_dir = base_dir
        config.seed_csv = base_dir / "data" / "analysis_dataset.csv"
        config.output_dir = base_dir / "generation_outputs"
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

        ecfp_projection = pd.DataFrame(
            {
                "analysis_id": ["mol_0001", "mol_0002", "mol_0003"],
                "cluster_label": [0, 1, 2],
            }
        )
        ecfp_projection.to_csv(ecfp_dir / "ecfp_projection.csv", index=False)
        np.save(resolve_io_path(ecfp_dir / "ecfp_features.npy"), np.vstack([_ecfp_feature(smiles) for smiles in dataset["smiles_canonical"]]))

        smiles_projection = pd.DataFrame(
            {
                "analysis_id": ["mol_0001", "mol_0002", "mol_0003"],
                "cluster_label": [2, 7, 9],
            }
        )
        smiles_projection.to_csv(smiles_dir / "smiles_transformer_projection.csv", index=False)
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
        self.assertEqual(context["n_seed_molecules"], 680)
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
        with mock.patch(
            "Molecular_Space_Generation.scripts.pubchem_validator.query_pubchem_cids",
            return_value=PubChemValidationResult(
                status="found",
                cids=[123],
                query_smiles="CCOC(=O)OC(F)(F)F",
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
                        "new_smiles": "CCOC(=O)OC(F)(F)F",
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
        with mock.patch(
            "Molecular_Space_Generation.scripts.pubchem_validator.query_pubchem_cids",
            return_value=PubChemValidationResult(
                status="not_found",
                cids=[],
                query_smiles="CCOC(=O)OC(F)(F)F",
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
                        "new_smiles": "CCOC(=O)OC(F)(F)F",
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
        with mock.patch(
            "Molecular_Space_Generation.scripts.pubchem_validator.query_pubchem_cids",
            return_value=PubChemValidationResult(
                status="pending",
                cids=[],
                error="HTTP 429",
                query_smiles="CCOC(=O)OC(F)(F)F",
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
                        "new_smiles": "CCOC(=O)OC(F)(F)F",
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
            "Molecular_Space_Generation.scripts.pubchem_validator.urlopen",
            side_effect=http.client.RemoteDisconnected("remote closed connection"),
        ):
            result = pubchem_validator.query_pubchem_cids("CCOC(=O)OC(F)(F)F", self.config)
        self.assertEqual(result.status, "pending")
        self.assertIn("remote closed connection", result.error)

    def test_missing_fluorine_blocks_candidate_before_pubchem(self) -> None:
        self.config.generator_backend = "llm"
        seed_df = pd.read_csv(self.config.seed_csv)
        with mock.patch(
            "Molecular_Space_Generation.scripts.pubchem_validator.query_pubchem_cids",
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
        records = [
            {
                "candidate_id": "A_000001",
                "source_seed_ids": ["mol_0001"],
                "target_strategy": "A",
                "target_cluster": 2,
                "new_smiles": "CCOC(=O)OC(F)(F)F",
                "design_rationale": "pubchem found 1",
            },
            {
                "candidate_id": "A_000002",
                "source_seed_ids": ["mol_0002"],
                "target_strategy": "A",
                "target_cluster": 2,
                "new_smiles": "CCOC(=O)OC(F)(F)F",
                "design_rationale": "duplicate",
            },
        ]
        with mock.patch(
            "Molecular_Space_Generation.scripts.pubchem_validator.query_pubchem_cids",
            return_value=PubChemValidationResult(
                status="found",
                cids=[123],
                query_smiles="CCOC(=O)OC(F)(F)F",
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
                "Molecular_Space_Generation.scripts.space_mapper._compute_candidate_smiles_transformer_features",
                return_value=candidate_embeddings,
            ):
                mapped = map_candidates_to_space(filtered_df, config)

        self.assertEqual(mapped.loc[0, "smiles_transformer_cluster"], 2)
        self.assertAlmostEqual(float(mapped.loc[0, "target_cluster_rank_in_smiles_space"]), 1.0)
        self.assertEqual(mapped.loc[1, "smiles_transformer_cluster"], 7)
        self.assertGreater(float(mapped.loc[1, "target_cluster_rank_in_smiles_space"]), 1.0)
        self.assertEqual(mapped.loc[0, "space_mapper_mode"], "smiles_transformer_real_v1")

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

    def test_template_flow_selects_quota(self) -> None:
        context = build_generation_context(self.config)
        rulebook = build_rulebook(context, self.config)
        raw_records = generate_candidates(context, rulebook, self.config)
        seed_df = pd.read_csv(self.config.seed_csv)
        filtered_df = filter_candidates(raw_records, seed_df, self.config)
        with mock.patch(
            "Molecular_Space_Generation.scripts.space_mapper._compute_candidate_smiles_transformer_features",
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

    def test_all_stage_writes_outputs(self) -> None:
        with mock.patch(
            "Molecular_Space_Generation.scripts.space_mapper._compute_candidate_smiles_transformer_features",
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

    def test_cli_overrides_new_parameters(self) -> None:
        parser = build_arg_parser()
        args = parser.parse_args(
            [
                "--model",
                "Pro/MiniMaxAI/MiniMax-M2.5",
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
                "--adaptive-generation",
                "--max-llm-rounds",
                "9",
                "--llm-enable-thinking",
                "--pubchem-validation",
                "on",
                "--pubchem-timeout-sec",
                "11",
                "--pubchem-max-retries",
                "5",
                "--pubchem-rate-limit-sec",
                "0.4",
            ]
        )
        self.assertEqual(args.model, "Pro/MiniMaxAI/MiniMax-M2.5")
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
        self.assertTrue(args.adaptive_generation)
        self.assertEqual(args.max_llm_rounds, 9)
        self.assertTrue(args.llm_enable_thinking)
        self.assertEqual(args.pubchem_validation, "on")
        self.assertEqual(args.pubchem_timeout_sec, 11)
        self.assertEqual(args.pubchem_max_retries, 5)
        self.assertEqual(args.pubchem_rate_limit_sec, 0.4)

    @mock.patch("Molecular_Space_Generation.scripts.generator.time.sleep", return_value=None)
    @mock.patch("Molecular_Space_Generation.scripts.generator.call_siliconflow_text")
    @mock.patch("Molecular_Space_Generation.scripts.generator.create_siliconflow_client")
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

    @mock.patch("Molecular_Space_Generation.scripts.generator.time.sleep", return_value=None)
    @mock.patch("Molecular_Space_Generation.scripts.generator.call_siliconflow_text")
    @mock.patch("Molecular_Space_Generation.scripts.generator.create_siliconflow_client")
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

    @mock.patch("Molecular_Space_Generation.scripts.generator.time.sleep", return_value=None)
    @mock.patch("Molecular_Space_Generation.scripts.generator.call_siliconflow_text")
    @mock.patch("Molecular_Space_Generation.scripts.generator.create_siliconflow_client")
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

    @mock.patch("Molecular_Space_Generation.scripts.generator.time.sleep", return_value=None)
    @mock.patch("Molecular_Space_Generation.scripts.generator.call_siliconflow_text")
    @mock.patch("Molecular_Space_Generation.scripts.generator.create_siliconflow_client")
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
            "Molecular_Space_Generation.scripts.space_mapper._compute_candidate_smiles_transformer_features",
            side_effect=fake_embedder,
        ):
            with mock.patch(
                "Molecular_Space_Generation.scripts.pubchem_validator.query_pubchem_cids",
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
