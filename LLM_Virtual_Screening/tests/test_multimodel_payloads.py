import json
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "LLM_Virtual_Screening/scripts/build_model_payloads.py"
RUNNER = ROOT / "LLM_Virtual_Screening/scripts/run_prompt_sweep.py"
SMOKE = ROOT / "LLM_Virtual_Screening/scripts/run_provider_smoke_tests.py"
VALIDATOR = ROOT / "LLM_Virtual_Screening/scripts/validate_llm_selection.py"
BENCHMARK = ROOT / "LLM_Virtual_Screening/scripts/benchmark_model_run.py"
FULL_AGGREGATOR = ROOT / "LLM_Virtual_Screening/scripts/aggregate_full_run_nominees.py"
REVIEW_BUILDER = ROOT / "LLM_Virtual_Screening/scripts/build_model_benchmark_review_packet.py"
AVAILABILITY_ANNOTATOR = ROOT / "LLM_Virtual_Screening/scripts/annotate_commercial_availability.py"
FEEDBACK_PROMPT_BUILDER = ROOT / "LLM_Virtual_Screening/scripts/build_experimental_feedback_prompt.py"
SMILES_REPAIR = ROOT / "LLM_Virtual_Screening/scripts/repair_smiles_copy_selection.py"
USAGE_SUMMARY = ROOT / "LLM_Virtual_Screening/scripts/summarize_llm_usage.py"


def load_runner_module():
    spec = importlib.util.spec_from_file_location("run_prompt_sweep_for_test", RUNNER)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load run_prompt_sweep.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_smoke_module():
    scripts_dir = str(SMOKE.parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    spec = importlib.util.spec_from_file_location("run_provider_smoke_tests_for_test", SMOKE)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load run_provider_smoke_tests.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_validator_module():
    spec = importlib.util.spec_from_file_location("validate_llm_selection_for_test", VALIDATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load validate_llm_selection.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_benchmark_module():
    spec = importlib.util.spec_from_file_location("benchmark_model_run_for_test", BENCHMARK)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load benchmark_model_run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_full_aggregator_module():
    spec = importlib.util.spec_from_file_location("aggregate_full_run_nominees_for_test", FULL_AGGREGATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load aggregate_full_run_nominees.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_review_builder_module():
    spec = importlib.util.spec_from_file_location("build_model_benchmark_review_packet_for_test", REVIEW_BUILDER)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load build_model_benchmark_review_packet.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_availability_annotator_module():
    spec = importlib.util.spec_from_file_location("annotate_commercial_availability_for_test", AVAILABILITY_ANNOTATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load annotate_commercial_availability.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_feedback_prompt_builder_module():
    spec = importlib.util.spec_from_file_location("build_experimental_feedback_prompt_for_test", FEEDBACK_PROMPT_BUILDER)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load build_experimental_feedback_prompt.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_smiles_repair_module():
    scripts_dir = str(SMILES_REPAIR.parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    spec = importlib.util.spec_from_file_location("repair_smiles_copy_selection_for_test", SMILES_REPAIR)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load repair_smiles_copy_selection.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_usage_summary_module():
    spec = importlib.util.spec_from_file_location("summarize_llm_usage_for_test", USAGE_SUMMARY)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load summarize_llm_usage.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MultiModelPayloadTests(TestCase):
    def test_runner_loads_request_list_and_rejects_conflicting_sources(self) -> None:
        runner = load_runner_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            request = root / "p001.request.json"
            request.write_text("{}", encoding="utf-8")
            request_list = root / "requests.txt"
            request_list.write_text(f"# comment\n{request}\n", encoding="utf-8")
            args = runner.argparse.Namespace(
                request_json=None, request_list=request_list,
                request_dir=root, request_glob="*.none",
            )
            self.assertEqual(runner.request_paths(args), [request])
            args.request_json = [str(request)]
            with self.assertRaisesRegex(ValueError, "either"):
                runner.request_paths(args)

    def test_usage_summary_handles_openai_anthropic_gemini_and_missing_usage(self) -> None:
        usage = load_usage_summary_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            root.mkdir()
            responses = [
                {"model": "qwen", "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}},
                {"model": "mini", "provider_raw_response": {"usage": {"input_tokens": 50, "output_tokens": 10}}},
                {"model": "gemini", "provider_raw_response": {"usageMetadata": {"promptTokenCount": 30, "candidatesTokenCount": 5, "totalTokenCount": 35}}},
                {"model": "qwen", "choices": []},
            ]
            for index, response in enumerate(responses):
                (root / f"r{index}.raw_response.json").write_text(json.dumps(response), encoding="utf-8")
            rows = usage.summarize(
                [root],
                {"qwen": {"input_per_million": 2.0, "output_per_million": 4.0}},
            )
            by_model = {row["model"]: row for row in rows}
            self.assertEqual(by_model["qwen"]["raw_responses"], 2)
            self.assertEqual(by_model["qwen"]["responses_with_usage"], 1)
            self.assertEqual(by_model["qwen"]["known_cost"], 0.00028)
            self.assertFalse(by_model["qwen"]["cost_complete"])
            self.assertEqual(by_model["mini"]["total_tokens"], 60)
            self.assertEqual(by_model["gemini"]["total_tokens"], 35)
    def test_progress_line_reports_done_failures_and_eta(self) -> None:
        runner = load_runner_module()
        line = runner.progress_line(done=2, total=5, failures=1, started_at=runner.time.monotonic() - 10)

        self.assertIn("[", line)
        self.assertIn("2/5 done", line)
        self.assertIn("failed 1", line)
        self.assertIn("elapsed", line)
        self.assertIn("eta", line)

    def test_failure_summary_truncates_long_error_details(self) -> None:
        runner = load_runner_module()
        long_detail = "x" * 600
        summary = runner.format_failure_summary(["short failure", long_detail], max_items=2, max_chars=120)

        self.assertIn("Failure summary:", summary)
        self.assertIn("short failure", summary)
        self.assertIn("...", summary)
        self.assertLess(len(summary), 400)

    def test_resume_success_manifest_uses_stable_request_key(self) -> None:
        runner = load_runner_module()
        request_path = Path("minimax/p001_minimax.request.json")

        self.assertEqual(
            runner.stable_output_stem(request_path, repeat_index=1),
            "p001_minimax_rep1",
        )
        self.assertEqual(
            runner.make_output_stem(request_path, repeat_index=1),
            "p001_minimax_rep1",
        )
        self.assertEqual(
            runner.stable_output_stem(request_path, repeat_index=2),
            "p001_minimax_rep2",
        )

    def test_existing_success_manifest_controls_resume_skip(self) -> None:
        runner = load_runner_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            manifest = tmp_path / "p001_minimax_rep1.success.json"
            self.assertFalse(runner.success_manifest_is_valid(manifest))

            request = tmp_path / "request.json"
            selection = tmp_path / "selection.json"
            raw = tmp_path / "raw.json"
            validation = tmp_path / "selection.validation.json"
            request.write_text("{}", encoding="utf-8")
            selection.write_text("{}", encoding="utf-8")
            raw.write_text("{}", encoding="utf-8")
            validation.write_text(json.dumps({"valid": True, "error_count": 0}), encoding="utf-8")
            manifest.write_text(
                json.dumps(
                    {
                        "ok": True,
                        "request_name": "p001_minimax.request.json",
                        "request_path": str(request),
                        "repeat_index": 1,
                        "selection_path": str(selection),
                        "raw_response_path": str(raw),
                        "validation_path": str(validation),
                        "validation_status": "passed",
                    }
                ),
                encoding="utf-8",
            )
            self.assertTrue(runner.success_manifest_is_valid(manifest))
            validation.write_text(json.dumps({"valid": False, "error_count": 1}), encoding="utf-8")
            self.assertFalse(runner.success_manifest_is_valid(manifest))

    def test_skipped_success_manifest_requires_explicit_smoke_opt_in(self) -> None:
        runner = load_runner_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            for name in ("request.json", "selection.json", "raw.json"):
                (tmp_path / name).write_text("{}", encoding="utf-8")
            manifest = tmp_path / "success.json"
            manifest.write_text(
                json.dumps(
                    {
                        "ok": True,
                        "request_path": str(tmp_path / "request.json"),
                        "selection_path": str(tmp_path / "selection.json"),
                        "raw_response_path": str(tmp_path / "raw.json"),
                        "validation_status": "skipped",
                    }
                ),
                encoding="utf-8",
            )

            self.assertFalse(runner.success_manifest_is_valid(manifest))
            self.assertTrue(runner.success_manifest_is_valid(manifest, allow_skipped=True))

    def test_stale_success_manifest_is_fail_closed(self) -> None:
        runner = load_runner_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest = Path(temp_dir) / "request.success.json"
            manifest.write_text('{"ok":true,"validation_status":"passed"}', encoding="utf-8")
            self.assertTrue(runner.stale_success_manifest_exists(manifest))
            self.assertFalse(runner.stale_success_manifest_exists(Path(temp_dir) / "missing.success.json"))

    def test_write_success_manifest_records_validation_state(self) -> None:
        runner = load_runner_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            request_path = tmp_path / "p001_minimax.request.json"
            selection_path = tmp_path / "selection.json"
            raw_path = tmp_path / "raw.json"
            validation_dir = tmp_path / "validation"
            request_path.write_text("{}", encoding="utf-8")
            selection_path.write_text("{}", encoding="utf-8")
            raw_path.write_text("{}", encoding="utf-8")
            validation_dir.mkdir()
            (validation_dir / "selection.validation.json").write_text(
                json.dumps({"valid": True, "error_count": 0}), encoding="utf-8"
            )
            manifest = tmp_path / "p001_minimax_rep1.success.json"

            runner.write_success_manifest(
                manifest,
                request_path,
                1,
                "minimax",
                selection_path,
                raw_path,
                validation_dir,
                "passed",
            )

            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertTrue(data["ok"])
            self.assertEqual(data["validation_status"], "passed")
            self.assertEqual(data["repeat_index"], 1)
            self.assertEqual(data["model_tag"], "minimax")
            # resolve() both sides: on macOS /var is a symlink to /private/var,
            # so the production code's resolved path differs textually from the
            # raw tempfile path while pointing at the same file.
            self.assertEqual(
                Path(data["selection_path"]).resolve(), selection_path.resolve()
            )
            self.assertEqual(set(data["sha256"]), {"request", "selection", "raw_response", "validation"})

    def test_workers_per_model_derive_total_worker_count(self) -> None:
        runner = load_runner_module()
        totals_by_tag = runner.Counter({"claude": 212, "gpt": 212, "gemini": 212, "qwen": 212, "minimax": 212})

        self.assertEqual(runner.effective_worker_count(1060, totals_by_tag, workers=4, workers_per_model=4), 20)
        self.assertEqual(runner.effective_worker_count(5, totals_by_tag, workers=4, workers_per_model=4), 5)
        self.assertEqual(runner.effective_worker_count(1060, totals_by_tag, workers=4, workers_per_model=0), 4)

    def test_interleave_request_paths_round_robins_model_tags(self) -> None:
        runner = load_runner_module()
        paths = [
            Path("claude/p001.request.json"),
            Path("claude/p002.request.json"),
            Path("gpt/p001.request.json"),
            Path("gpt/p002.request.json"),
        ]

        interleaved = runner.interleave_request_paths(paths)

        self.assertEqual([str(path) for path in interleaved], [
            str(Path("claude/p001.request.json")),
            str(Path("gpt/p001.request.json")),
            str(Path("claude/p002.request.json")),
            str(Path("gpt/p002.request.json")),
        ])

    def test_split_provider_registries_define_expected_model_families(self) -> None:
        expected = {
            "model_registry_aicodemirror.json": {
                "provider": "aicodemirror",
                "base_url": "https://api.aicodemirror.com/api/codex/backend-api/codex/v1",
                "endpoint": "/chat/completions",
                "api_key_env": "AICODEMIRROR_GPT_API_KEY",
                "tags": ["gpt"],
                "model_ids": ["gpt-5.5"],
            },
            "model_registry_aicodemirror_gemini.json": {
                "provider": "aicodemirror_gemini",
                "base_url": "https://api.aicodemirror.com/api/gemini",
                "endpoint": "/v1beta/models/{model}:generateContent",
                "api_key_env": "GEMINI_API_KEY",
                "api_shape": "gemini_generate_content",
                "tags": ["gemini"],
                "model_ids": ["gemini-3.1-pro-preview"],
            },
            "model_registry_dashscope.json": {
                "provider": "dashscope",
                "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                "endpoint": "/chat/completions",
                "api_key_env": None,
                "tags": ["qwen"],
                "model_ids": ["qwen3.7-max"],
            },
            "model_registry_micuapi_split.json": {
                "provider": "micuapi",
                "base_url": "https://api-slb.micuapi.ai/v1",
                "endpoint": "/chat/completions",
                "api_key_env": None,
                "tags": ["claude"],
                "model_ids": ["claude-opus-4-8"],
            },
            "model_registry_multikey_split.json": {
                "provider": "split_multikey",
                "base_url": None,
                "endpoint": None,
                "api_key_env": None,
                "tags": ["claude", "gpt", "gemini", "qwen", "minimax"],
                "model_ids": [
                    "claude-opus-4-8",
                    "gpt-5.5",
                    "gemini-3.1-pro-preview",
                    "qwen3.7-max",
                    "minimax-m3",
                ],
            },
        }

        for filename, spec in expected.items():
            with self.subTest(filename=filename):
                registry_path = ROOT / "LLM_Virtual_Screening/configs" / filename
                registry = json.loads(registry_path.read_text(encoding="utf-8"))
                provider = registry["provider"]
                models = registry["models"]

                self.assertEqual(provider["name"], spec["provider"])
                if spec["base_url"] is not None:
                    self.assertEqual(provider["base_url"], spec["base_url"])
                    self.assertEqual(provider["endpoint"], spec["endpoint"])
                    if spec["api_key_env"] is not None:
                        self.assertEqual(provider["api_key_env"], spec["api_key_env"])
                    self.assertEqual(provider["api_shape"], spec.get("api_shape", "openai_chat_completions"))
                self.assertEqual([model["tag"] for model in models], spec["tags"])
                self.assertEqual([model["model_id"] for model in models], spec["model_ids"])
                if filename == "model_registry_multikey_split.json":
                    self.assertTrue(all(model["verified"] is True for model in models))
                    self.assertEqual([model["api_key_env"] for model in models], [
                        "AICODEMIRROR_CLAUDE_API_KEY",
                        "AICODEMIRROR_GPT_API_KEY",
                        "GEMINI_API_KEY",
                        "DASHSCOPE_QWEN_API_KEY",
                        "MINIMAX_API_KEY",
                    ])
                    self.assertEqual(models[3]["api_key_env_aliases"], ["DASHSCOPE_API_KEY"])
                    self.assertIs(models[3]["stream"], False)
                    self.assertEqual(models[0]["api_shape"], "anthropic_messages")
                    self.assertEqual(models[0]["base_url"], "https://api.aicodemirror.ai/api/claudecode")
                    self.assertEqual(models[0]["endpoint"], "/v1/messages")
                    self.assertTrue(models[1]["ignore_environment_proxy"])
                    self.assertTrue(models[1]["stream"])
                    self.assertEqual(models[1]["api_shape"], "openai_responses")
                    self.assertEqual(models[1]["endpoint"], "/responses")
                    self.assertEqual(models[1]["extra_request_headers"]["Originator"], "codex-tui")
                    self.assertEqual(models[1]["extra_request_fields"]["reasoning"]["effort"], "none")
                    self.assertIn("complete one valid JSON object", models[1]["final_output_guardrail"])
                    self.assertEqual(models[2]["api_shape"], "gemini_generate_content")
                    self.assertEqual(models[0]["anthropic_auth_style"], "authorization")
                    self.assertIs(models[0]["stream"], True)
                    self.assertFalse(models[2]["gemini_send_key_query"])
                    self.assertEqual(models[2]["gemini_response_mime_type"], "application/json")
                    self.assertEqual(models[2]["gemini_thinking_level"], "low")
                    self.assertNotIn("DASHSCOPE_MINIMAX_API_KEY", [model["api_key_env"] for model in models])
                    self.assertEqual(models[4]["base_url"], "https://token.ai-galaxy.com/v1")
                    self.assertEqual(models[4]["endpoint"], "/chat/completions")
                    self.assertEqual(models[4]["api_key_env"], "MINIMAX_API_KEY")
                    self.assertEqual(models[4]["api_shape"], "openai_chat_completions")
                    self.assertIs(models[4]["stream"], False)
                    self.assertNotIn("anthropic_auth_style", models[4])
                    self.assertIs(models[4]["strict_json_schema"], True)
                    self.assertIs(models[4]["bind_candidate_identity_schema"], True)
                    self.assertIs(models[4]["append_candidate_id_whitelist"], True)
                    self.assertIn("current Candidate cards", models[4]["final_output_guardrail"])

                else:
                    self.assertTrue(all(model["verified"] is False for model in models))
                if filename == "model_registry_micuapi_split.json":
                    self.assertEqual(models[0]["api_shape"], "anthropic_messages")
                    self.assertEqual(models[0]["base_url"], "https://www.micuapi.ai")
                    self.assertEqual(models[0]["endpoint"], "/v1/messages")
                if filename == "model_registry_dashscope.json":
                    self.assertEqual([model["api_key_env"] for model in models], ["DASHSCOPE_QWEN_API_KEY"])
                    self.assertEqual(models[0]["api_key_env_aliases"], ["DASHSCOPE_API_KEY"])

    def test_model_payload_can_attach_provider_strict_json_schema(self) -> None:
        scripts_dir = str(SCRIPT.parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        spec = importlib.util.spec_from_file_location("build_model_payloads_schema_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            schema = root / "schema.json"
            schema.write_text(json.dumps({"type": "object", "properties": {}, "additionalProperties": False}), encoding="utf-8")
            base = {
                "model": None, "messages": [], "metadata": {
                    "prompt_id": "p-test", "expected_output_schema": str(schema),
                }
            }
            payload = module.build_payload(
                base, root / "request.json", {"name": "test"},
                {"tag": "minimax", "vendor": "MiniMax", "model_id": "minimax-m3", "verified": True, "strict_json_schema": True},
            )
            self.assertEqual(payload["response_format"]["type"], "json_schema")
            self.assertTrue(payload["response_format"]["json_schema"]["strict"])
            self.assertEqual(payload["metadata"]["structured_output_mode"], "json_schema_strict")

    def test_strict_schema_can_bind_candidate_identity_to_current_batch(self) -> None:
        scripts_dir = str(SCRIPT.parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        spec = importlib.util.spec_from_file_location("build_model_payloads_bound_schema_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            schema = root / "schema.json"
            schema.write_text(json.dumps({
                "type": "object", "properties": {"candidates": {"items": {"properties": {
                    "candidate_id": {"type": "string"}, "smiles": {"type": "string"}
                }}}}
            }), encoding="utf-8")
            batch = root / "batch.jsonl"
            batch.write_text(
                "\n".join(json.dumps(card) for card in [
                    {"candidate_id": "VS_1", "smiles": "CC"},
                    {"candidate_id": "VS_2", "smiles": "CO"},
                ]), encoding="utf-8"
            )
            base = {"model": None, "messages": [], "metadata": {
                "prompt_id": "p-test", "expected_output_schema": str(schema),
                "candidate_batch_jsonl": str(batch),
            }}
            payload = module.build_payload(
                base, root / "request.json", {"name": "test"},
                {"tag": "minimax", "vendor": "MiniMax", "model_id": "minimax-m3", "verified": True,
                 "strict_json_schema": True, "bind_candidate_identity_schema": True},
            )
            properties = payload["response_format"]["json_schema"]["schema"]["properties"]["candidates"]["items"]["properties"]
            self.assertEqual(properties["candidate_id"]["enum"], ["VS_1", "VS_2"])
            self.assertEqual(properties["smiles"]["enum"], ["CC", "CO"])
            self.assertTrue(payload["metadata"]["candidate_identity_schema_bound"])

    def test_model_payload_can_append_provider_final_output_guardrail(self) -> None:
        scripts_dir = str(SCRIPT.parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        spec = importlib.util.spec_from_file_location("build_model_payloads_final_guardrail_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        base = {"model": None, "messages": [{"role": "user", "content": "Candidate cards: []"}], "metadata": {}}
        payload = module.build_payload(
            base, Path("request.json"), {"name": "test"},
            {"tag": "minimax", "vendor": "MiniMax", "model_id": "minimax-m3", "verified": True,
             "final_output_guardrail": "Use current-card IDs only."},
        )
        self.assertTrue(payload["messages"][-1]["content"].endswith("Use current-card IDs only."))
        self.assertTrue(payload["metadata"]["final_output_guardrail_applied"])
        self.assertEqual(base["messages"][-1]["content"], "Candidate cards: []")

    def test_model_payload_can_append_current_batch_candidate_id_whitelist(self) -> None:
        scripts_dir = str(SCRIPT.parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        spec = importlib.util.spec_from_file_location("build_model_payloads_whitelist_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            batch = Path(tmp) / "batch.jsonl"
            batch.write_text(
                "\n".join(json.dumps(card) for card in [
                    {"candidate_id": "VS_1", "smiles": "CC"},
                    {"candidate_id": "VS_2", "smiles": "CO"},
                ]), encoding="utf-8"
            )
            base = {"model": None, "messages": [{"role": "user", "content": "Candidate cards"}], "metadata": {
                "candidate_batch_jsonl": str(batch),
            }}
            payload = module.build_payload(
                base, Path(tmp) / "request.json", {"name": "test"},
                {"tag": "minimax", "vendor": "MiniMax", "model_id": "minimax-m3", "verified": True,
                 "append_candidate_id_whitelist": True},
            )
            self.assertTrue(payload["messages"][-1]["content"].endswith("VS_1, VS_2"))
            self.assertTrue(payload["metadata"]["candidate_id_whitelist_appended"])

    def test_first_pass_resume_detects_any_retained_attempt_artifact(self) -> None:
        runner = load_runner_module()
        with tempfile.TemporaryDirectory() as tmp:
            report_dir = Path(tmp)
            request = report_dir / "p001_minimax.request.json"
            self.assertFalse(runner.request_attempt_exists(report_dir, request, 1))
            (report_dir / "p001_minimax_rep1.error.txt").write_text("transport error", encoding="utf-8")
            self.assertTrue(runner.request_attempt_exists(report_dir, request, 1))

    def test_chat_completion_request_payload_drops_internal_metadata(self) -> None:
        runner = load_runner_module()
        payload = {
            "model": "test-model",
            "messages": [{"role": "user", "content": "test"}],
            "metadata": {"api_key_env": "SHOULD_NOT_BE_SENT"},
            "stream": False,
        }

        streaming = runner.build_chat_completion_request_payload(payload, stream=True)
        non_streaming = runner.build_chat_completion_request_payload(
            payload,
            stream=False,
            omit_fields=["response_format", "thinking"],
        )

        self.assertNotIn("metadata", streaming)
        self.assertTrue(streaming["stream"])
        self.assertNotIn("metadata", non_streaming)
        self.assertNotIn("stream", non_streaming)
        self.assertNotIn("response_format", non_streaming)
        self.assertNotIn("thinking", non_streaming)

        minimax_payload = {
            "model": "MiniMax-M3",
            "messages": [{"role": "user", "content": "test"}],
            "max_tokens": 2048,
            "response_format": {"type": "json_object"},
            "thinking": {"type": "disabled"},
        }
        minimax_request = runner.build_chat_completion_request_payload(
            minimax_payload,
            stream=True,
            omit_fields=["response_format"],
            extra_fields={"reasoning_split": False},
            copy_max_tokens_to_max_completion_tokens=True,
        )
        self.assertNotIn("response_format", minimax_request)
        self.assertEqual(minimax_request["thinking"], {"type": "disabled"})
        self.assertIs(minimax_request["reasoning_split"], False)
        self.assertEqual(minimax_request["max_completion_tokens"], 2048)

    def test_smoke_api_request_preview_matches_openai_request_shape(self) -> None:
        smoke = load_smoke_module()
        payload = {
            "model": "MiniMax-M3",
            "messages": [{"role": "user", "content": "test"}],
            "metadata": {"api_key_env": "SHOULD_NOT_BE_SENT"},
            "max_tokens": 256,
            "response_format": {"type": "json_object"},
            "thinking": {"type": "disabled"},
        }
        config = {
            "api_shape": "openai_chat_completions",
            "omit_request_fields": ["response_format"],
            "extra_request_fields": {"reasoning_split": False},
            "copy_max_tokens_to_max_completion_tokens": True,
        }

        preview = smoke.build_api_request_preview(payload, config, stream=True)

        self.assertNotIn("metadata", preview)
        self.assertNotIn("response_format", preview)
        self.assertTrue(preview["stream"])
        self.assertEqual(preview["thinking"], {"type": "disabled"})
        self.assertIs(preview["reasoning_split"], False)
        self.assertEqual(preview["max_completion_tokens"], 256)

    def test_smoke_api_request_preview_preserves_minimax_anthropic_thinking(self) -> None:
        smoke = load_smoke_module()
        payload = {
            "model": "MiniMax-M3",
            "messages": [{"role": "user", "content": "test"}],
            "max_tokens": 256,
            "thinking": {"type": "disabled"},
        }
        config = {
            "api_shape": "anthropic_messages",
            "preserve_request_fields": ["thinking"],
            "anthropic_content_blocks": True,
        }

        preview = smoke.build_api_request_preview(payload, config, stream=True)

        self.assertEqual(preview["thinking"], {"type": "disabled"})
        self.assertTrue(preview["stream"])
        self.assertEqual(preview["messages"][0]["content"][0], {"type": "text", "text": "test"})

    def test_minimax_anthropic_headers_can_use_x_api_key_without_version(self) -> None:
        runner = load_runner_module()

        headers = runner.anthropic_messages_headers(
            "secret-test-key",
            runner.DEFAULT_ANTHROPIC_VERSION,
            auth_style="x-api-key",
            send_version=False,
        )

        self.assertEqual(headers["x-api-key"], "secret-test-key")
        self.assertNotIn("Authorization", headers)
        self.assertNotIn("anthropic-version", headers)

    def test_gemini_auth_headers_include_google_api_key_header(self) -> None:
        runner = load_runner_module()
        headers = runner.gemini_auth_headers("secret-test-key")

        self.assertEqual(headers["x-goog-api-key"], "secret-test-key")
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(headers["Accept"], "application/json")
        self.assertEqual(runner.gemini_auth_headers("secret-test-key", accept="text/event-stream")["Accept"], "text/event-stream")
        self.assertIsNone(runner.gemini_query_params("secret-test-key", send_key_query=False))
        self.assertEqual(runner.gemini_query_params("secret-test-key", send_key_query=True), {"key": "secret-test-key"})

    def test_api_key_validation_rejects_non_ascii_placeholder_text(self) -> None:
        runner = load_runner_module()

        with self.assertRaisesRegex(RuntimeError, "non-ASCII"):
            runner.clean_api_key_value("MICUAPI_MINIMAX_API_KEY", "你的MiniMax对应MicuAPI key")
        with self.assertRaisesRegex(RuntimeError, "wrapping quote"):
            runner.clean_api_key_value("MICUAPI_MINIMAX_API_KEY", '"sk-real-looking-token"')
        with self.assertRaisesRegex(RuntimeError, "placeholder"):
            runner.clean_api_key_value("MICUAPI_MINIMAX_API_KEY", "...")

        self.assertEqual(runner.clean_api_key_value("TEST_KEY", "  sk-valid_test.123  "), "sk-valid_test.123")
        fingerprint = runner.api_key_public_fingerprint("  sk-valid_test.123  ")
        self.assertIn("len=17", fingerprint)
        self.assertIn("sha256_12=", fingerprint)
        self.assertNotIn("sk-valid", fingerprint)

    def test_provider_error_classification_and_abort_state(self) -> None:
        runner = load_runner_module()
        self.assertEqual(runner.classify_provider_error("HTTP 401: invalid api key"), "authentication")
        self.assertEqual(runner.classify_provider_error("HTTP 429: rate limit"), "rate_limit")
        self.assertEqual(runner.classify_provider_error("HTTP 429: insufficient_quota"), "billing_or_quota")
        self.assertEqual(
            runner.classify_provider_error('HTTP 400: {"code":"Arrearage","message":"overdue-payment"}'),
            "billing_or_quota",
        )
        self.assertEqual(runner.classify_provider_error("HTTP 503: unavailable"), "provider_server_error")
        self.assertEqual(
            runner.classify_provider_error("SSLError: UNEXPECTED_EOF_WHILE_READING"),
            "transport_error",
        )
        self.assertEqual(runner.classify_provider_error("账户余额不足"), "billing_or_quota")
        state = runner.new_provider_abort_state()
        self.assertIsNone(runner.provider_abort_reason(state))
        runner.trip_provider_abort(state, "billing_or_quota: test")
        self.assertEqual(runner.provider_abort_reason(state), "billing_or_quota: test")

    def test_safe_writer_replaces_atomically_without_temp_residue(self) -> None:
        runner = load_runner_module()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "result.json"
            runner.write_json_safely(path, {"value": 1})
            runner.write_json_safely(path, {"value": 2})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"value": 2})
            self.assertEqual(list(path.parent.glob(".*.tmp")), [])

    def test_billing_error_trips_model_circuit_breaker(self) -> None:
        runner = load_runner_module()
        key_env = "TEST_BILLING_ABORT_API_KEY"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            request = root / "p001_qwen.request.json"
            request.write_text(
                json.dumps(
                    {
                        "model": "test-model",
                        "messages": [],
                        "metadata": {
                            "model_tag": "qwen", "model_verified": True,
                            "provider_base_url": "https://example.invalid/v1",
                            "provider_endpoint": "/chat/completions",
                            "api_key_env": key_env, "api_shape": "openai_chat_completions",
                        },
                    }
                ),
                encoding="utf-8",
            )
            args = runner.argparse.Namespace(
                group_output_by_model=False, report_dir=root / "reports",
                validation_dir=root / "validation", rerun_successful=False,
                repeats=1,
                delay_scope="global", delay_sec=0, timeout_sec=10, stream=False,
                skip_validation=True, allow_validation_failures=False,
                candidate_batch_jsonl=root / "batch.jsonl",
                validator_script=runner.ROOT / "LLM_Virtual_Screening/scripts/validate_llm_selection.py",
                min_candidates=12, max_candidates=20,
                target_id="long_life_li_metal_battery_additive",
            )
            old_post = runner.post_model_request
            old_key = runner.os.environ.get(key_env)
            calls = []

            def fail_for_billing(*unused_args, **unused_kwargs):
                calls.append(1)
                raise RuntimeError("HTTP 402: insufficient balance")

            runner.post_model_request = fail_for_billing
            runner.os.environ[key_env] = "test-key"
            abort_states = {"qwen": runner.new_provider_abort_state()}
            try:
                first = runner.run_one_request(
                    request, 1, args, runner.threading.Lock(),
                    (runner.threading.Lock(), [0.0]), {}, {}, abort_states,
                )
                second = runner.run_one_request(
                    request, 1, args, runner.threading.Lock(),
                    (runner.threading.Lock(), [0.0]), {}, {}, abort_states,
                )
            finally:
                runner.post_model_request = old_post
                if old_key is None:
                    runner.os.environ.pop(key_env, None)
                else:
                    runner.os.environ[key_env] = old_key
            self.assertEqual(first[0], 1)
            self.assertIn("billing_or_quota", first[1])
            self.assertEqual(second[0], 1)
            self.assertIn("skipped after fatal", second[1])
            self.assertEqual(len(calls), 1)

    def test_api_key_resolver_uses_primary_before_alias(self) -> None:
        runner = load_runner_module()
        primary = "TEST_DASHSCOPE_QWEN_API_KEY"
        alias = "TEST_DASHSCOPE_API_KEY"
        old_primary = runner.os.environ.get(primary)
        old_alias = runner.os.environ.get(alias)
        config = {"api_key_env": primary, "api_key_env_aliases": [alias]}

        try:
            runner.os.environ.pop(primary, None)
            runner.os.environ.pop(alias, None)
            with self.assertRaisesRegex(RuntimeError, "aliases"):
                runner.resolve_api_key_from_env(config)

            runner.os.environ[alias] = "sk-alias-token"
            used_env, key = runner.resolve_api_key_from_env(config)
            self.assertEqual(used_env, alias)
            self.assertEqual(key, "sk-alias-token")

            runner.os.environ[primary] = "sk-primary-token"
            used_env, key = runner.resolve_api_key_from_env(config)
            self.assertEqual(used_env, primary)
            self.assertEqual(key, "sk-primary-token")
            self.assertEqual(runner.api_key_env_source(config), primary)
        finally:
            if old_primary is None:
                runner.os.environ.pop(primary, None)
            else:
                runner.os.environ[primary] = old_primary
            if old_alias is None:
                runner.os.environ.pop(alias, None)
            else:
                runner.os.environ[alias] = old_alias

    def test_gemini_request_payload_uses_generate_content_shape(self) -> None:
        runner = load_runner_module()
        payload = {
            "model": "gemini-test",
            "temperature": 0.5,
            "top_p": 1.0,
            "max_tokens": 12000,
            "messages": [
                {"role": "system", "content": "System rule"},
                {"role": "user", "content": "User task"},
            ],
        }

        converted = runner.build_gemini_generate_content_payload(payload, thinking_level="low")

        self.assertEqual(converted["generationConfig"]["temperature"], 0.5)
        self.assertEqual(converted["generationConfig"]["topP"], 1.0)
        self.assertEqual(converted["generationConfig"]["maxOutputTokens"], 12000)
        self.assertEqual(converted["generationConfig"]["responseMimeType"], "application/json")
        self.assertEqual(converted["generationConfig"]["thinkingConfig"], {"thinkingLevel": "low"})
        self.assertEqual(converted["systemInstruction"]["parts"][0]["text"], "System rule")
        self.assertEqual(converted["contents"][0]["parts"][0]["text"], "User task")

        no_mime = runner.build_gemini_generate_content_payload(payload, response_mime_type=None)
        self.assertNotIn("responseMimeType", no_mime["generationConfig"])

    def test_gemini_generate_content_can_ignore_system_proxy(self) -> None:
        runner = load_runner_module()
        response = MagicMock()
        response.status_code = 200
        response.text = '{"candidates":[]}'
        response.json.return_value = {
            "candidates": [
                {
                    "content": {"parts": [{"text": '{"ok":true}'}]},
                    "finishReason": "STOP",
                }
            ]
        }
        session = MagicMock()
        session.__enter__.return_value = session
        session.post.return_value = response
        with patch("requests.Session", return_value=session):
            result = runner.post_gemini_generate_content(
                {"model": "gemini-test", "messages": [{"role": "user", "content": "test"}]},
                "secret",
                {
                    "url": "https://example.invalid/generateContent",
                    "ignore_environment_proxy": True,
                },
                10,
            )
        self.assertFalse(session.trust_env)
        self.assertEqual(result["provider_response_shape"], "gemini_generate_content")

    def test_strict_provider_smoke_keeps_schema_without_candidate_binding(self) -> None:
        smoke = load_smoke_module()
        model = smoke.smoke_model_config(
            {
                "tag": "minimax",
                "strict_json_schema": True,
                "bind_candidate_identity_schema": True,
                "append_candidate_id_whitelist": True,
                "final_output_guardrail": "candidate-only",
            }
        )
        self.assertTrue(model["strict_json_schema"])
        self.assertFalse(model["bind_candidate_identity_schema"])
        self.assertFalse(model["append_candidate_id_whitelist"])
        self.assertNotIn("final_output_guardrail", model)
        self.assertTrue(smoke.smoke_base_payload(2048)["metadata"]["expected_output_schema"].endswith("provider_smoke.schema.json"))

    def test_anthropic_messages_payload_uses_messages_shape(self) -> None:
        runner = load_runner_module()
        payload = {
            "model": "claude-test",
            "temperature": 0.5,
            "top_p": 1.0,
            "max_tokens": 12000,
            "messages": [
                {"role": "system", "content": "System rule"},
                {"role": "user", "content": "User task"},
            ],
        }

        converted = runner.build_anthropic_messages_payload(payload, stream=True)

        self.assertEqual(converted["model"], "claude-test")
        self.assertEqual(converted["max_tokens"], 12000)
        self.assertEqual(converted["system"], "System rule")
        self.assertEqual(converted["messages"], [{"role": "user", "content": "User task"}])
        self.assertTrue(converted["stream"])

        minimax_payload = {
            "model": "MiniMax-M3",
            "max_tokens": 256,
            "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": "User task"}],
        }
        minimax_converted = runner.build_anthropic_messages_payload(
            minimax_payload,
            stream=True,
            preserve_fields=["thinking"],
            content_blocks=True,
        )
        self.assertEqual(minimax_converted["thinking"], {"type": "disabled"})
        self.assertEqual(minimax_converted["messages"][0]["content"][0], {"type": "text", "text": "User task"})

    def test_stream_text_extraction_handles_multiple_provider_shapes(self) -> None:
        runner = load_runner_module()

        openai_parts, _ = runner.extract_stream_text_parts({"choices": [{"delta": {"content": "openai"}}]})
        anthropic_parts, _ = runner.extract_stream_text_parts(
            {"type": "content_block_delta", "delta": {"text": "anthropic"}}
        )
        text_parts, _ = runner.extract_stream_text_parts({"text": "plain"})

        self.assertEqual(openai_parts, ["openai"])
        self.assertEqual(anthropic_parts, ["anthropic"])
        self.assertEqual(text_parts, ["plain"])

    def test_reasoning_stream_chunks_are_diagnostic_only(self) -> None:
        runner = load_runner_module()
        event = {"choices": [{"delta": {"content": "", "reasoning_content": "private scratch text"}}]}

        content_parts, _ = runner.extract_stream_text_parts(event)
        reasoning_parts = runner.extract_stream_reasoning_parts(event)
        sanitized = runner.sanitize_stream_event_for_error(event)
        sanitized_text = json.dumps(sanitized, ensure_ascii=False)

        self.assertEqual(content_parts, [])
        self.assertEqual(reasoning_parts, ["private scratch text"])
        self.assertNotIn("private scratch text", sanitized_text)
        self.assertIn("<redacted reasoning", sanitized_text)

    def test_gemini_response_is_normalized_to_chat_completion_shape(self) -> None:
        runner = load_runner_module()
        response = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {"text": "{\"prompt_version\":\"li_metal_additive_v006\"}"}
                        ]
                    },
                    "finishReason": "STOP",
                }
            ]
        }

        normalized = runner.normalize_gemini_response(response, "gemini-test")

        self.assertEqual(normalized["model"], "gemini-test")
        self.assertEqual(normalized["choices"][0]["message"]["content"], "{\"prompt_version\":\"li_metal_additive_v006\"}")

    def test_extract_content_json_accepts_markdown_fenced_json(self) -> None:
        runner = load_runner_module()
        response = {
            "choices": [
                {
                    "message": {
                        "content": "```json\n{\"ok\": true}\n```"
                    }
                }
            ]
        }

        self.assertEqual(runner.extract_content_json(response), {"ok": True})

    def test_extract_content_json_accepts_zero_width_and_mojibake_prefixes(self) -> None:
        runner = load_runner_module()
        for prefix in ("\ufeff", "\u200b", "\u00e2\u0080\u008b", "\u00ef\u00bb\u00bf"):
            response = {"choices": [{"message": {"content": prefix + '{"ok": true}'}}]}
            self.assertEqual(runner.extract_content_json(response), {"ok": True})

    def test_extract_content_json_accepts_prose_before_selection_object(self) -> None:
        runner = load_runner_module()
        selection = {
            "prompt_version": "li_metal_additive_v007_p4",
            "target": "long_life_li_metal_battery_additive",
            "selection_mode": "candidate_id_only",
            "candidates": [],
        }
        response = {
            "choices": [{"message": {"content": "I reviewed the batch first.\n" + json.dumps(selection)}}]
        }

        self.assertEqual(runner.extract_content_json(response), selection)

    def test_gemini_sse_events_are_parsed(self) -> None:
        runner = load_runner_module()

        class FakeResponse:
            def iter_lines(self, decode_unicode=True):
                del decode_unicode
                yield 'data: {"candidates":[{"content":{"parts":[{"text":"{\\"ok\\":"}]},"finishReason":null}]}'
                yield ""
                yield 'data: {"candidates":[{"content":{"parts":[{"text":"true}"}]},"finishReason":"STOP"}]}'
                yield ""
                yield "data: [DONE]"

        events = runner.iter_sse_json_events(FakeResponse())
        parts = [runner.gemini_response_text_and_finish(event)[0] for event in events]

        self.assertEqual(parts, ['{"ok":', "true}"])

    def test_anthropic_headers_can_use_bearer_only_for_micu(self) -> None:
        runner = load_runner_module()

        headers = runner.anthropic_messages_headers(
            "secret-test-key",
            "2023-06-01",
            user_agent="claude-cli/2.0.76 (external, cli)",
            auth_style="authorization",
        )

        self.assertEqual(headers["Authorization"], "Bearer secret-test-key")
        self.assertNotIn("x-api-key", headers)
        self.assertEqual(headers["User-Agent"], "claude-cli/2.0.76 (external, cli)")

    def test_builds_verified_model_payload_without_mutating_base(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            request_dir = tmp_path / "requests"
            output_dir = tmp_path / "model_requests"
            registry = tmp_path / "registry.json"
            base_request = request_dir / "batch_p01_t0p5.request.json"
            request_dir.mkdir()

            base_payload = {
                "model": "deepseek-v4-pro",
                "temperature": 0.5,
                "messages": [{"role": "user", "content": "test"}],
                "metadata": {"candidate_batch_id": "batch_p01"},
            }
            base_request.write_text(json.dumps(base_payload), encoding="utf-8")
            registry.write_text(
                json.dumps(
                    {
                        "provider": {
                            "name": "aihubmix",
                            "base_url": "https://aihubmix.com/v1",
                            "endpoint": "/chat/completions",
                            "api_key_env": "AIHUBMIX_API_KEY",
                            "api_key_env_aliases": ["AIHUBMIX_FALLBACK_API_KEY"],
                        },
                        "models": [
                            {
                                "tag": "gpt",
                                "vendor": "OpenAI",
                                "model_id": "gpt-test",
                                "verified": True,
                                "stream": False,
                                "extra_request_fields": {"reasoning_split": False},
                                "copy_max_tokens_to_max_completion_tokens": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--registry-json",
                    str(registry),
                    "--request-dir",
                    str(request_dir),
                    "--request-glob",
                    "*.request.json",
                    "--output-dir",
                    str(output_dir),
                    "--models",
                    "gpt",
                    "--compact-names",
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)
            written = output_dir / "gpt" / "p001_gpt.request.json"
            self.assertTrue(written.exists())
            model_payload = json.loads(written.read_text(encoding="utf-8"))
            original_payload = json.loads(base_request.read_text(encoding="utf-8"))

            self.assertEqual(original_payload["model"], "deepseek-v4-pro")
            self.assertEqual(model_payload["model"], "gpt-test")
            self.assertEqual(model_payload["metadata"]["model_tag"], "gpt")
            self.assertEqual(model_payload["metadata"]["provider"], "aihubmix")
            self.assertEqual(model_payload["metadata"]["api_key_env_aliases"], ["AIHUBMIX_FALLBACK_API_KEY"])
            self.assertEqual(model_payload["metadata"]["base_request_json"], str(base_request))
            self.assertIs(model_payload["metadata"]["stream"], False)
            self.assertEqual(model_payload["metadata"]["extra_request_fields"], {"reasoning_split": False})
            self.assertIs(model_payload["metadata"]["copy_max_tokens_to_max_completion_tokens"], True)

    def test_builds_payloads_from_request_list_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            request_dir = tmp_path / "requests"
            output_dir = tmp_path / "model_requests"
            registry = tmp_path / "registry.json"
            request_list = tmp_path / "request_list.txt"
            request_dir.mkdir()

            request_paths = []
            for index in range(1, 4):
                request_path = request_dir / f"batch_p{index:02d}_t0p5.request.json"
                request_path.write_text(
                    json.dumps(
                        {
                            "model": "base-model",
                            "temperature": 0.5,
                            "messages": [{"role": "user", "content": f"test {index}"}],
                        }
                    ),
                    encoding="utf-8",
                )
                request_paths.append(request_path)
            request_list.write_text("\n".join(str(path) for path in request_paths), encoding="utf-8")
            registry.write_text(
                json.dumps(
                    {
                        "provider": {
                            "name": "test_provider",
                            "base_url": "https://example.invalid/v1",
                            "endpoint": "/chat/completions",
                            "api_key_env": "TEST_API_KEY",
                        },
                        "models": [
                            {
                                "tag": "gpt",
                                "vendor": "OpenAI",
                                "model_id": "gpt-test",
                                "verified": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--registry-json",
                    str(registry),
                    "--request-list",
                    str(request_list),
                    "--output-dir",
                    str(output_dir),
                    "--models",
                    "gpt",
                    "--compact-names",
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn("Base request count: 3", completed.stdout)
            self.assertTrue((output_dir / "gpt" / "p001_gpt.request.json").exists())
            self.assertTrue((output_dir / "gpt" / "p002_gpt.request.json").exists())
            self.assertTrue((output_dir / "gpt" / "p003_gpt.request.json").exists())

    def test_partial_payload_build_does_not_overwrite_full_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            request_dir = tmp_path / "requests"
            output_dir = tmp_path / "model_requests"
            registry = tmp_path / "registry.json"
            request_dir.mkdir()
            (request_dir / "batch_p01_t0p5.request.json").write_text(
                json.dumps({"model": "base", "messages": [], "metadata": {}}),
                encoding="utf-8",
            )
            registry.write_text(
                json.dumps(
                    {
                        "provider": {"name": "test", "api_shape": "mixed"},
                        "models": [
                            {"tag": "gpt", "vendor": "OpenAI", "model_id": "gpt-test", "verified": True},
                            {"tag": "qwen", "vendor": "Alibaba", "model_id": "qwen-test", "verified": True},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            base_args = [
                sys.executable,
                str(SCRIPT),
                "--registry-json",
                str(registry),
                "--request-dir",
                str(request_dir),
                "--request-glob",
                "*.request.json",
                "--output-dir",
                str(output_dir),
                "--compact-names",
            ]
            full = subprocess.run(base_args, cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(full.returncode, 0, full.stderr)
            canonical = output_dir / "model_payload_manifest.json"
            full_manifest = canonical.read_text(encoding="utf-8")

            partial = subprocess.run(base_args + ["--models", "gpt"], cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(partial.returncode, 0, partial.stderr)
            self.assertEqual(canonical.read_text(encoding="utf-8"), full_manifest)
            sidecar = json.loads((output_dir / "model_payload_manifest_gpt.json").read_text(encoding="utf-8"))
            self.assertEqual(sidecar["model_tags"], ["gpt"])

    def test_unverified_model_requires_explicit_allow_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            request_dir = tmp_path / "requests"
            output_dir = tmp_path / "model_requests"
            registry = tmp_path / "registry.json"
            request_dir.mkdir()
            (request_dir / "batch_p01_t0p5.request.json").write_text(
                json.dumps({"model": "old", "messages": [], "metadata": {}}),
                encoding="utf-8",
            )
            registry.write_text(
                json.dumps(
                    {
                        "provider": {
                            "name": "aihubmix",
                            "base_url": "https://aihubmix.com/v1",
                            "endpoint": "/chat/completions",
                            "api_key_env": "AIHUBMIX_API_KEY",
                        },
                        "models": [
                            {
                                "tag": "claude",
                                "vendor": "Anthropic",
                                "model_id": "replace-with-current-aihubmix-claude-id",
                                "verified": False,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--registry-json",
                    str(registry),
                    "--request-dir",
                    str(request_dir),
                    "--output-dir",
                    str(output_dir),
                    "--models",
                    "claude",
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )

            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("unverified", completed.stderr.lower())

    def test_runner_refuses_unverified_payload_before_api_call(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            request = tmp_path / "p001_claude.request.json"
            request.write_text(
                json.dumps(
                    {
                        "model": "replace-with-current-aihubmix-claude-id",
                        "messages": [],
                        "metadata": {"model_tag": "claude", "model_verified": False},
                    }
                ),
                encoding="utf-8",
            )

            completed = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "--request-json",
                    str(request),
                    "--api-key-env",
                    "MISSING_TEST_API_KEY",
                    "--base-url",
                    "https://aihubmix.com/v1",
                    "--endpoint",
                    "/chat/completions",
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )

            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("unverified", completed.stderr.lower())

    def test_runner_recreates_grouped_output_dir_before_writing_response(self) -> None:
        runner = load_runner_module()
        key_env = "TEST_SAFE_WRITE_API_KEY"

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            request = tmp_path / "requests" / "p001_claude.request.json"
            request.parent.mkdir()
            request.write_text(
                json.dumps(
                    {
                        "model": "test-model",
                        "messages": [{"role": "user", "content": "test"}],
                        "metadata": {
                            "model_tag": "claude",
                            "provider_base_url": "https://example.test/v1",
                            "provider_endpoint": "/chat/completions",
                            "api_key_env": key_env,
                            "api_shape": "openai_chat_completions",
                        },
                    }
                ),
                encoding="utf-8",
            )
            args = runner.argparse.Namespace(
                base_url="https://fallback.invalid/v1",
                endpoint="/chat/completions",
                api_key_env=key_env,
                api_shape="openai_chat_completions",
                stream=False,
                timeout_sec=10,
                repeats=1,
                group_output_by_model=True,
                report_dir=tmp_path / "reports",
                validation_dir=tmp_path / "validation",
                skip_validation=True,
                rerun_successful=False,
                delay_sec=0,
                delay_scope="global",
            )

            report_model_dir = args.report_dir / "claude"
            old_post_model_request = runner.post_model_request
            old_key = runner.os.environ.get(key_env)
            runner.os.environ[key_env] = "sk-test-safe-write"

            def fake_post_model_request(payload, api_key, config, timeout_sec, stream):
                del payload, api_key, config, timeout_sec, stream
                report_model_dir.rmdir()
                return {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps({"ok": True}, ensure_ascii=False)
                            }
                        }
                    ]
                }

            runner.post_model_request = fake_post_model_request
            try:
                code, detail, tag = runner.run_one_request(
                    request,
                    1,
                    args,
                    runner.threading.Lock(),
                    (runner.threading.Lock(), [0.0]),
                    {},
                    {},
                )
            finally:
                runner.post_model_request = old_post_model_request
                if old_key is None:
                    runner.os.environ.pop(key_env, None)
                else:
                    runner.os.environ[key_env] = old_key

            self.assertEqual(code, 0, detail)
            self.assertIsNone(detail)
            self.assertEqual(tag, "claude")
            self.assertTrue(list(report_model_dir.glob("*.raw_response.json")))
            self.assertTrue(list(report_model_dir.glob("*.selection.json")))

    def test_safe_text_writers_handle_long_windows_paths(self) -> None:
        runner = load_runner_module()
        validator = load_validator_module()
        base = ROOT / "LLM_Virtual_Screening/reports/validation/long_path_write_test"
        long_dir = base / ("a" * 60) / ("b" * 60) / ("c" * 60)
        runner_path = long_dir / "runner.selection.validation.json"
        validator_path = long_dir / "validator.selection.validation.json"
        runner_json_path = long_dir / "runner.request.json"
        selection_path = long_dir / "selection.json"
        cards_path = long_dir / "candidate_cards.jsonl"

        try:
            if runner.os.name == "nt":
                self.assertGreater(len(str(runner_path.resolve())), 260)
                self.assertGreater(len(str(validator_path.resolve())), 260)
            runner.write_text_safely(runner_path, "runner-ok")
            validator.write_text_safely(validator_path, "validator-ok")
            runner.write_text_safely(runner_json_path, json.dumps({"ok": True}))
            validator.write_text_safely(selection_path, json.dumps({"target": "test"}))
            validator.write_text_safely(cards_path, json.dumps({"candidate_id": "VS_TEST"}) + "\n")

            self.assertEqual(runner.filesystem_path(runner_path).read_text(encoding="utf-8"), "runner-ok")
            self.assertEqual(validator.filesystem_path(validator_path).read_text(encoding="utf-8"), "validator-ok")
            self.assertEqual(runner.load_json(runner_json_path), {"ok": True})
            self.assertEqual(validator.load_json_or_wrapped_content(selection_path), {"target": "test"})
            self.assertEqual(validator.load_candidate_cards(cards_path)["VS_TEST"]["candidate_id"], "VS_TEST")
        finally:
            shutil.rmtree(str(runner.filesystem_path(base)), ignore_errors=True)

    def test_benchmark_classifies_runtime_errors_separately_from_model_output(self) -> None:
        benchmark = load_benchmark_module()
        cases = {
            "Response ended prematurely": ("runtime_provider", "response_ended_prematurely", False, True),
            "SSLEOFError unexpected EOF occurred in violation of protocol": (
                "runtime_provider",
                "ssl_eof_or_connection",
                False,
                True,
            ),
            "HTTP 502: Cloudflare bad gateway": ("runtime_provider", "cloudflare_502_bad_gateway", False, True),
            "HTTP 524: Cloudflare timeout": ("runtime_provider", "cloudflare_524_timeout", False, True),
            "HTTP 500 input new_sensitive policy filter": ("runtime_provider", "provider_policy_filter", False, True),
            "FileNotFoundError while writing raw_response.json": ("local_filesystem", "local_filesystem_path", False, False),
        }

        for message, expected in cases.items():
            with self.subTest(message=message):
                classified = benchmark.classify_error_message(message)
                self.assertEqual(
                    (
                        classified.category,
                        classified.subtype,
                        classified.counts_as_model_output_issue,
                        classified.counts_as_runtime_issue,
                    ),
                    expected,
                )

    def test_benchmark_classifies_model_output_stability_errors(self) -> None:
        benchmark = load_benchmark_module()
        cases = {
            "SMILES mismatch for VS_C001: output 'A', expected 'B'": "smiles_copy_mismatch",
            "candidate_id not in supplied batch: VS_C090_no_card": "bad_candidate_id",
            "duplicate candidate_id: VS_C123": "duplicate_candidate_id",
            "candidate #2 has extra keys: ['foo']": "schema_extra_keys",
            "risk_flags must be a non-empty array": "risk_flags_invalid",
            "Expecting ',' delimiter: line 1 column 15642 (char 15641)": "json_truncated_or_malformed",
            "Gemini response stopped at MAX_TOKENS before a complete JSON answer": "max_tokens_truncated_output",
        }

        for message, subtype in cases.items():
            with self.subTest(message=message):
                classified = benchmark.classify_error_message(message)
                self.assertEqual(classified.category, "model_output")
                self.assertEqual(classified.subtype, subtype)
                self.assertTrue(classified.counts_as_model_output_issue)
                self.assertFalse(classified.counts_as_runtime_issue)

    def test_benchmark_extracts_tail_validation_issues_from_checkpoint_notes(self) -> None:
        benchmark = load_benchmark_module()
        checkpoint_rows = [
            {
                "checkpoint": "test checkpoint",
                "remaining_failure_notes": (
                    "GPT: one premature response end, one provider SSL/connection EOF, and two "
                    "SMILES-copy mismatches; MiniMax: three bad candidate IDs, two "
                    "duplicate-candidate failures, and four SMILES-copy mismatches; Qwen: one "
                    "SMILES-copy mismatch."
                ),
            }
        ]

        rows = benchmark.parse_tail_validation_issues(checkpoint_rows)
        counts = {
            (row["model_tag"], row["category"], row["subtype"]): row["issue_count"]
            for row in rows
        }

        self.assertEqual(counts[("gpt", "runtime_provider", "response_ended_prematurely")], 1)
        self.assertEqual(counts[("gpt", "runtime_provider", "ssl_eof_or_connection")], 1)
        self.assertEqual(counts[("gpt", "model_output", "smiles_copy_mismatch")], 2)
        self.assertEqual(counts[("minimax", "model_output", "bad_candidate_id")], 3)
        self.assertEqual(counts[("minimax", "model_output", "duplicate_candidate_id")], 2)
        self.assertEqual(counts[("minimax", "model_output", "smiles_copy_mismatch")], 4)
        self.assertEqual(counts[("qwen", "model_output", "smiles_copy_mismatch")], 1)

    def test_full_aggregator_excludes_controls_from_eligible_consensus(self) -> None:
        aggregator = load_full_aggregator_module()

        self.assertTrue(
            aggregator.eligible_nomination(
                {
                    "selection_category": "dft_supported_shortlist",
                    "intended_role": "additive",
                }
            )
        )
        self.assertFalse(
            aggregator.eligible_nomination(
                {
                    "selection_category": "deprioritized_or_control",
                    "intended_role": "deprioritized_additive",
                }
            )
        )
        self.assertFalse(aggregator.eligible_nomination({}))
        self.assertFalse(
            aggregator.eligible_nomination(
                {"selection_category": "unknown", "intended_role": "additive"}
            )
        )

    def test_v006_validator_enforces_checked_in_schema_contract(self) -> None:
        validator = load_validator_module()
        cards = {}
        candidates = []
        for rank in range(1, 13):
            candidate_id = f"VS_{rank:03d}"
            smiles = f"C{'C' * rank}F"
            cards[candidate_id] = {
                "candidate_id": candidate_id,
                "smiles": smiles,
                "structural_family": "ester",
                "dft": {"status": "complete_sp_esp", "LUMO_eV": -1.2},
            }
            candidates.append(
                {
                    "rank": rank,
                    "candidate_id": candidate_id,
                    "smiles": smiles,
                    "selection_category": "dft_supported_shortlist",
                    "evidence_tier": "complete_dft",
                    "dft_action": "use_existing_dft",
                    "intended_role": "additive",
                    "llm_score_0to100": 90 - rank,
                    "score_basis": "supplied structure and DFT fields",
                    "main_mechanism": "candidate SEI-forming pathway",
                    "evidence_used": ["supplied DFT"],
                    "why_it_may_help": "plausible interphase contribution",
                    "known_risks": "unknown formulation compatibility",
                    "risk_flags": ["none"],
                    "missing_evidence": ["wet-lab validation"],
                    "purchase_or_synthesis_note": "availability requires review",
                    "confidence": 0.6,
                    "review_priority": "medium",
                }
            )
        selection = {
            "prompt_version": "li_metal_additive_v006",
            "target": "long_life_li_metal_battery_additive",
            "selection_mode": "rank_from_supplied_candidate_cards",
            "candidates": candidates,
            "batch_diversity_note": "kept structural diversity",
            "scoring_summary": "ranked supplied cards only",
            "rejected_or_deprioritized_patterns": [],
            "self_check": {
                "all_candidate_ids_from_input": True,
                "all_smiles_copied_from_input": True,
                "no_new_molecules_proposed": True,
                "no_invented_dft_values": True,
                "risk_flags_assigned": True,
                "llm_scores_assigned": True,
            },
        }

        self.assertTrue(validator.validate_selection(selection, cards, 12, 20, validator.TARGET_ID)["valid"])
        invalid = json.loads(json.dumps(selection))
        del invalid["candidates"][0]["evidence_tier"]
        invalid["unexpected"] = True
        invalid["candidates"][1]["rank"] = 99
        report = validator.validate_selection(invalid, cards, 12, 20, validator.TARGET_ID)
        self.assertFalse(report["valid"])
        self.assertTrue(any("missing keys" in error for error in report["errors"]))
        self.assertTrue(any("extra keys" in error for error in report["errors"]))
        self.assertTrue(any("ranks are not exactly" in error for error in report["errors"]))

    def test_v007_p2_prompt_uses_all_feedback_cases_and_strict_contract(self) -> None:
        builder = load_feedback_prompt_builder_module()
        validator = load_validator_module()
        base = builder.load_single_jsonl(builder.DEFAULT_BASE_PROMPT)
        feedback = json.loads(builder.DEFAULT_FEEDBACK.read_text(encoding="utf-8"))

        prompt = builder.build_prompt(base, feedback, "p2")

        self.assertEqual(prompt["prompt_id"], "li_metal_additive_v007_p2")
        self.assertEqual(prompt["thinking"], {"type": "disabled"})
        self.assertIn("B031", prompt["user"])
        self.assertIn("B016", prompt["user"])
        self.assertIn("B034", prompt["user"])
        self.assertNotIn("Human-reviewed cross-case insights:", prompt["user"])
        self.assertIn("li_metal_additive_v007_p2", validator.STRICT_CONTRACTS)

    def test_v007_p0_has_output_guardrails_without_experimental_feedback(self) -> None:
        builder = load_feedback_prompt_builder_module()
        validator = load_validator_module()
        base = builder.load_single_jsonl(builder.DEFAULT_BASE_PROMPT)
        feedback = json.loads(builder.DEFAULT_FEEDBACK.read_text(encoding="utf-8"))

        prompt = builder.build_prompt(base, feedback, "p0")

        self.assertEqual(prompt["prompt_id"], "li_metal_additive_v007_p0")
        self.assertIsNone(prompt["model"])
        self.assertIn("Output reliability guardrails:", prompt["user"])
        self.assertNotIn("Exact feedback records:", prompt["user"])
        self.assertNotIn("experimental_feedback record", prompt["user"])
        self.assertIn("li_metal_additive_v007_p0", validator.STRICT_CONTRACTS)

    def test_v007_p3_prompt_hides_global_feedback_ids_and_adds_output_guardrails(self) -> None:
        builder = load_feedback_prompt_builder_module()
        base = builder.load_single_jsonl(builder.DEFAULT_BASE_PROMPT)
        feedback = json.loads(builder.DEFAULT_FEEDBACK.read_text(encoding="utf-8"))

        prompt = builder.build_prompt(base, feedback, "p3")

        self.assertIn("feedback_record_id=B031", prompt["user"])
        self.assertIn("Human-reviewed cross-case insights:", prompt["user"])
        self.assertIn("Output reliability guardrails:", prompt["user"])
        self.assertIn("not selectable candidates", prompt["user"])
        self.assertNotIn(f"candidate_id={feedback['observations']['B031']['candidate_id']}", prompt["user"])
        self.assertNotIn(f"candidate_id={feedback['observations']['B016']['candidate_id']}", prompt["user"])
        self.assertNotIn(f"candidate_id={feedback['observations']['B034']['candidate_id']}", prompt["user"])

    def test_v007_p4_adds_minimal_grounded_innovation_contract(self) -> None:
        builder = load_feedback_prompt_builder_module()
        validator = load_validator_module()
        base = builder.load_single_jsonl(builder.DEFAULT_BASE_PROMPT)
        feedback = json.loads(builder.DEFAULT_FEEDBACK.read_text(encoding="utf-8"))

        prompt = builder.build_prompt(base, feedback, "p4")

        self.assertEqual(prompt["prompt_id"], "li_metal_additive_v007_p4")
        self.assertEqual(prompt["thinking"], {"type": "disabled"})
        self.assertTrue(prompt["expected_output_schema"].endswith("llm_candidate_selection_li_v007_p4.schema.json"))
        self.assertIn("Controlled innovation module:", prompt["user"])
        self.assertIn('"innovation_hypotheses"', prompt["user"])
        self.assertIn("0 to 3", prompt["user"])
        self.assertIn("If structural_family=other", prompt["user"])
        self.assertIn("exactly those four keys", prompt["user"])
        self.assertIn("Do not cite n_chlorine", prompt["user"])
        self.assertIn("return fewer than 3, including 0", prompt["user"])
        self.assertNotIn(f"candidate_id={feedback['observations']['B031']['candidate_id']}", prompt["user"])
        self.assertIn("li_metal_additive_v007_p4", validator.STRICT_CONTRACTS)

        recovery_prompt = builder.build_prompt(base, feedback, "p4", harden_output=True)
        self.assertIn("Failed-batch output correction:", recovery_prompt["user"])
        self.assertIn("Apply the allowed-field list above literally", recovery_prompt["user"])

        cards = {}
        candidates = []
        for rank in range(1, 13):
            candidate_id = f"VS_{rank:03d}"
            smiles = f"C{'C' * rank}F"
            cards[candidate_id] = {
                "candidate_id": candidate_id,
                "smiles": smiles,
                "structural_family": "ester",
                "dft": {"status": "complete_sp_esp", "LUMO_eV": -1.2},
            }
            candidates.append(
                {
                    "rank": rank, "candidate_id": candidate_id, "smiles": smiles,
                    "selection_category": "dft_supported_shortlist", "evidence_tier": "complete_dft",
                    "dft_action": "use_existing_dft", "intended_role": "additive",
                    "llm_score_0to100": 90 - rank, "score_basis": "supplied structure and DFT",
                    "main_mechanism": "candidate SEI pathway", "evidence_used": ["supplied DFT"],
                    "why_it_may_help": "plausible interphase contribution", "known_risks": "unknown formulation risk",
                    "risk_flags": ["none"], "missing_evidence": ["wet-lab validation"],
                    "purchase_or_synthesis_note": "unknown", "confidence": 0.6,
                    "review_priority": "medium",
                }
            )
        selection = {
            "prompt_version": "li_metal_additive_v007_p4", "target": validator.TARGET_ID,
            "selection_mode": validator.SELECTION_MODE, "candidates": candidates,
            "batch_diversity_note": "diverse", "scoring_summary": "balanced",
            "rejected_or_deprioritized_patterns": [],
            "self_check": {
                "all_candidate_ids_from_input": True, "all_smiles_copied_from_input": True,
                "no_new_molecules_proposed": True, "no_invented_dft_values": True,
                "risk_flags_assigned": True, "llm_scores_assigned": True,
            },
            "innovation_hypotheses": [{
                "candidate_id": "VS_001", "statement": "this candidate may form a testable interphase",
                "basis": "dft.LUMO_eV=-1.2 and structural_family=ester plus approved prior",
                "validation_and_risk": "concentration series; failure risk is continuous consumption",
            }],
        }
        self.assertTrue(validator.validate_selection(selection, cards, 12, 20, validator.TARGET_ID)["valid"])

        invalid = json.loads(json.dumps(selection))
        invalid["innovation_hypotheses"][0]["candidate_id"] = "VS_NOT_SELECTED"
        del invalid["innovation_hypotheses"][0]["basis"]
        report = validator.validate_selection(invalid, cards, 12, 20, validator.TARGET_ID)
        self.assertFalse(report["valid"])
        self.assertTrue(any("must be selected" in error for error in report["errors"]))
        self.assertTrue(any("missing keys" in error for error in report["errors"]))

        unsupported = json.loads(json.dumps(selection))
        unsupported["innovation_hypotheses"][0]["statement"] = "This candidate outperforms known additives."
        unsupported["innovation_hypotheses"][0]["basis"] = "Bond dissociation energy is lowered."
        report = validator.validate_selection(unsupported, cards, 12, 20, validator.TARGET_ID)
        self.assertFalse(report["valid"])
        self.assertTrue(any("may or could" in error for error in report["errors"]))
        self.assertTrue(any("explicit candidate-card field" in error for error in report["errors"]))
        self.assertTrue(any("unsupported certainty" in error for error in report["errors"]))

        mismatched = json.loads(json.dumps(selection))
        mismatched["innovation_hypotheses"][0]["basis"] = "dft.LUMO_eV=-2.5 and structural_family=lactam"
        report = validator.validate_selection(mismatched, cards, 12, 20, validator.TARGET_ID)
        self.assertFalse(report["valid"])
        self.assertTrue(any("does not match card value" in error for error in report["errors"]))

    def test_v007_p1_can_enable_output_guardrails_without_adding_other_feedback(self) -> None:
        builder = load_feedback_prompt_builder_module()
        base = builder.load_single_jsonl(builder.DEFAULT_BASE_PROMPT)
        feedback = json.loads(builder.DEFAULT_FEEDBACK.read_text(encoding="utf-8"))

        prompt = builder.build_prompt(base, feedback, "p1", harden_output=True)

        self.assertEqual(prompt["prompt_id"], "li_metal_additive_v007_p1")
        self.assertIsNone(prompt["model"])
        self.assertIn("feedback_record_id=B031", prompt["user"])
        self.assertNotIn("feedback_record_id=B016", prompt["user"])
        self.assertNotIn("Human-reviewed cross-case insights:", prompt["user"])
        self.assertIn("Output-only guardrails are enabled", prompt["notes"])
        self.assertIn("never fewer than 12", prompt["user"])
        self.assertIn("duplicate-check rows", prompt["user"])
        self.assertIn("llm_score_0to_size", prompt["user"])
        self.assertIn("risk_flags must be a non-empty array", prompt["user"])

    def test_v007_unknown_variant_cannot_fall_back_to_loose_validation(self) -> None:
        validator = load_validator_module()
        report = validator.validate_selection(
            {
                "prompt_version": "li_metal_additive_v007_unknown",
                "target": validator.TARGET_ID,
                "selection_mode": validator.SELECTION_MODE,
                "candidates": [],
                "self_check": {},
            },
            {},
            0,
            20,
            validator.TARGET_ID,
        )

        self.assertFalse(report["valid"])
        self.assertTrue(any("unsupported v007" in error for error in report["errors"]))

    def test_smiles_repair_changes_only_validator_proven_copy_error(self) -> None:
        repair = load_smiles_repair_module()
        validator = load_validator_module()
        cards = {}
        candidates = []
        for rank in range(1, 13):
            candidate_id = f"VS_{rank:03d}"
            smiles = f"C{'C' * rank}F"
            cards[candidate_id] = {"candidate_id": candidate_id, "smiles": smiles, "dft": {"status": "complete_sp_esp"}}
            candidates.append({
                "rank": rank, "candidate_id": candidate_id, "smiles": smiles,
                "selection_category": "dft_supported_shortlist", "evidence_tier": "complete_dft",
                "dft_action": "use_existing_dft", "intended_role": "additive",
                "llm_score_0to100": 90 - rank, "score_basis": "supplied fields",
                "main_mechanism": "SEI pathway", "evidence_used": ["supplied DFT"],
                "why_it_may_help": "possible interphase", "known_risks": "unknown",
                "risk_flags": ["none"], "missing_evidence": ["experiment"],
                "purchase_or_synthesis_note": "unknown", "confidence": 0.6,
                "review_priority": "medium",
            })
        selection = {
            "prompt_version": "li_metal_additive_v007_p2", "target": validator.TARGET_ID,
            "selection_mode": validator.SELECTION_MODE, "candidates": candidates,
            "batch_diversity_note": "diverse", "scoring_summary": "balanced",
            "rejected_or_deprioritized_patterns": [],
            "self_check": {"all_candidate_ids_from_input": True, "all_smiles_copied_from_input": True,
                           "no_new_molecules_proposed": True, "no_invented_dft_values": True,
                           "risk_flags_assigned": True, "llm_scores_assigned": True},
        }
        selection["candidates"][3]["smiles"] = "WRONG"

        repaired, repairs, report = repair.repair_selection(selection, cards)

        self.assertTrue(report["valid"])
        self.assertEqual(repairs[0]["candidate_id"], "VS_004")
        self.assertEqual(repaired["candidates"][3]["smiles"], cards["VS_004"]["smiles"])
        self.assertEqual(repaired["candidates"][3]["llm_score_0to100"], selection["candidates"][3]["llm_score_0to100"])

    def test_full_aggregator_consensus_first_sorting(self) -> None:
        aggregator = load_full_aggregator_module()
        cards = {
            "VS_A": {"candidate_id": "VS_A", "smiles_canonical": "A", "electrolyte_family": "ether", "cluster_label": 1},
            "VS_B": {"candidate_id": "VS_B", "smiles_canonical": "B", "electrolyte_family": "ester", "cluster_label": 2},
        }
        records = [
            {
                "candidate_id": "VS_A",
                "model_tag": "gpt",
                "selection_category": "dft_supported_shortlist",
                "intended_role": "additive",
                "llm_score_0to100": 70,
                "confidence": 0.5,
                "normalized_rank_score": 0.5,
                "rank": 4,
                "review_priority": "medium",
                "risk_flags": ["none"],
            },
            {
                "candidate_id": "VS_A",
                "model_tag": "qwen",
                "selection_category": "dft_supported_shortlist",
                "intended_role": "additive",
                "llm_score_0to100": 68,
                "confidence": 0.5,
                "normalized_rank_score": 0.4,
                "rank": 5,
                "review_priority": "medium",
                "risk_flags": ["none"],
            },
            {
                "candidate_id": "VS_B",
                "model_tag": "claude",
                "selection_category": "dft_supported_shortlist",
                "intended_role": "additive",
                "llm_score_0to100": 95,
                "confidence": 0.9,
                "normalized_rank_score": 1.0,
                "rank": 1,
                "review_priority": "high",
                "risk_flags": ["none"],
            },
        ]

        rows = aggregator.add_prelim_ranks(aggregator.aggregate_by_candidate(records, cards, ["claude", "gpt", "qwen"]))

        self.assertEqual(rows[0]["candidate_id"], "VS_A")
        self.assertEqual(rows[0]["model_count_eligible"], 2)
        self.assertEqual(rows[1]["candidate_id"], "VS_B")
        self.assertEqual(rows[1]["model_count_eligible"], 1)

    def test_full_aggregator_model_summary_counts_unique_candidates(self) -> None:
        aggregator = load_full_aggregator_module()
        records = [
            {
                "candidate_id": "VS_A",
                "model_tag": "gpt",
                "selection_category": "dft_supported_shortlist",
                "intended_role": "additive",
                "llm_score_0to100": 80,
                "review_priority": "high",
            },
            {
                "candidate_id": "VS_A",
                "model_tag": "gpt",
                "selection_category": "deprioritized_or_control",
                "intended_role": "deprioritized_additive",
                "llm_score_0to100": 30,
                "review_priority": "control",
            },
            {
                "candidate_id": "VS_B",
                "model_tag": "qwen",
                "selection_category": "dft_supported_shortlist",
                "intended_role": "additive",
                "llm_score_0to100": 75,
                "review_priority": "medium",
            },
        ]
        batches = [
            {"model_tag": "gpt", "selected_count": 2},
            {"model_tag": "qwen", "selected_count": 1},
        ]

        rows = {
            row["model_tag"]: row
            for row in aggregator.model_summary(records, batches, ["gpt", "qwen"])
        }

        self.assertEqual(rows["gpt"]["nomination_records"], 2)
        self.assertEqual(rows["gpt"]["eligible_nomination_records"], 1)
        self.assertEqual(rows["gpt"]["unique_candidates_all"], 1)
        self.assertEqual(rows["gpt"]["control_records"], 1)
        self.assertEqual(rows["qwen"]["unique_candidates_eligible"], 1)

    def test_full_aggregator_deduplicates_csv_fieldnames(self) -> None:
        aggregator = load_full_aggregator_module()

        self.assertEqual(
            aggregator.unique_fieldnames(["candidate_id", "smiles", "candidate_id", "rank"]),
            ["candidate_id", "smiles", "rank"],
        )

    def test_review_builder_excludes_controls_and_ranks_per_model(self) -> None:
        builder = load_review_builder_module()
        records = [
            {
                "model_tag": "gpt",
                "candidate_id": "VS_CONTROL",
                "selection_category": "deprioritized_or_control",
                "intended_role": "deprioritized_additive",
                "llm_score_0to100": "99",
                "normalized_rank_score": "1.0",
                "rank": "1",
                "confidence": "0.9",
            },
            {
                "model_tag": "gpt",
                "candidate_id": "VS_KEEP",
                "selection_category": "dft_supported_shortlist",
                "intended_role": "additive",
                "llm_score_0to100": "80",
                "normalized_rank_score": "0.8",
                "rank": "2",
                "confidence": "0.6",
            },
        ]
        summary = {
            "VS_CONTROL": {"candidate_id": "VS_CONTROL", "smiles": "C"},
            "VS_KEEP": {"candidate_id": "VS_KEEP", "smiles": "F"},
        }

        rows = builder.rank_model_candidates(records, summary, ["gpt"], top_per_model=20, availability_by_candidate={})

        self.assertEqual([row["candidate_id"] for row in rows], ["VS_KEEP"])
        self.assertEqual(rows[0]["model_rank"], 1)
        self.assertEqual(rows[0]["availability_status"], "pending")

    def test_review_builder_pending_availability_is_not_scored_as_real(self) -> None:
        builder = load_review_builder_module()
        records = [
            {
                "model_tag": "qwen",
                "candidate_id": "VS_A",
                "selection_category": "dft_supported_shortlist",
                "intended_role": "additive",
                "llm_score_0to100": "70",
                "normalized_rank_score": "0.5",
                "rank": "3",
                "confidence": "0.4",
            }
        ]
        summary = {"VS_A": {"candidate_id": "VS_A", "smiles": "COF"}}

        rows = builder.rank_model_candidates(records, summary, ["qwen"], top_per_model=20, availability_by_candidate={})

        self.assertEqual(rows[0]["availability_score_0to5"], "")
        self.assertEqual(rows[0]["availability_weight_applied"], "no")
        self.assertEqual(rows[0]["draft_status"], "availability_pending_model_only")
        self.assertEqual(rows[0]["combined_score_0to100"], rows[0]["model_rank_score_0to100"])

    def test_review_builder_deduplicates_blind_rows_across_models(self) -> None:
        builder = load_review_builder_module()
        per_model_rows = [
            {
                "model_tag": "gpt",
                "model_rank": 1,
                "candidate_id": "VS_SHARED",
                "model_rank_score_0to100": "91.0000",
                "llm_score_0to100": "90",
                "rank": "1",
                "confidence": "0.8",
            },
            {
                "model_tag": "qwen",
                "model_rank": 1,
                "candidate_id": "VS_SHARED",
                "model_rank_score_0to100": "89.0000",
                "llm_score_0to100": "88",
                "rank": "1",
                "confidence": "0.7",
            },
        ]
        summary = {
            "VS_SHARED": {
                "candidate_id": "VS_SHARED",
                "smiles": "COF",
                "formula": "CH3FO",
                "electrolyte_family": "ether",
            }
        }

        blind_rows, private_rows, membership_rows = builder.build_blind_review_rows(per_model_rows, summary, seed=7)

        self.assertEqual(len(blind_rows), 1)
        self.assertEqual(len(private_rows), 1)
        self.assertEqual(len(membership_rows), 2)
        self.assertEqual(private_rows[0]["selected_by_models"], "gpt;qwen")
        self.assertEqual(membership_rows[0]["blind_id"], blind_rows[0]["blind_id"])
        self.assertEqual(membership_rows[1]["blind_id"], blind_rows[0]["blind_id"])

    def test_review_builder_blind_packet_hides_private_and_model_fields(self) -> None:
        builder = load_review_builder_module()
        per_model_rows = [
            {
                "model_tag": "gpt",
                "model_rank": 1,
                "candidate_id": "VS_A",
                "model_rank_score_0to100": "91.0000",
                "llm_score_0to100": "90",
                "rank": "1",
                "confidence": "0.8",
            }
        ]
        summary = {
            "VS_A": {
                "candidate_id": "VS_A",
                "smiles": "COF",
                "formula": "CH3FO",
                "roles": "seed role",
                "dft_source": "private_source",
                "dft_generated_pool_index": "123",
            }
        }

        blind_rows, _private_rows, _membership_rows = builder.build_blind_review_rows(per_model_rows, summary, seed=1)
        blind_fields = set(blind_rows[0].keys())

        self.assertNotIn("candidate_id", blind_fields)
        self.assertFalse(any(field.startswith("model") for field in blind_fields))
        self.assertFalse(any("llm" in field for field in blind_fields))
        self.assertFalse(any("confidence" in field for field in blind_fields))
        self.assertFalse(any(field in {"roles", "origin", "dft_source", "dft_generated_pool_index"} for field in blind_fields))

    def test_review_builder_rejects_inconsistent_blind_mapping(self) -> None:
        builder = load_review_builder_module()
        blind_rows = [{"blind_id": "B001", "smiles": "COF"}]
        private_rows = [
            {
                "blind_id": "B001",
                "candidate_id": "VS_A",
                "smiles": "COF",
                "selected_by_models": "gpt",
                "model_count_in_topn": 1,
            }
        ]
        membership_rows = [{"blind_id": "B001", "candidate_id": "VS_WRONG", "model_tag": "gpt"}]

        with self.assertRaisesRegex(ValueError, "candidate_id mismatch"):
            builder.validate_blind_mapping(blind_rows, private_rows, membership_rows)

    def test_review_builder_visual_html_uses_blind_fields_only(self) -> None:
        builder = load_review_builder_module()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "blind_packet_visual.html"
            summary = builder.write_visual_html(
                output,
                [
                    {
                        "blind_id": "B001",
                        "smiles": "COF",
                        "formula": "CH3FO",
                        "structural_family": "ether",
                        "mw": "66.0",
                        "n_heavy_atoms": "4",
                        "n_fluorine": "1",
                        "n_oxygen": "1",
                        "n_nitrogen": "0",
                        "n_sulfur": "0",
                        "dft_HOMO_eV": "-8.0",
                        "dft_LUMO_eV": "-1.0",
                        "dft_gap_eV": "7.0",
                        "dft_esp_min_kcal_mol": "-30",
                        "dft_esp_max_kcal_mol": "40",
                        "dft_dipole_moment_debye": "2.0",
                        "dft_volume_ang3": "100",
                    }
                ],
                [{"blind_id": "B001", "candidate_id": "VS_SECRET", "selected_by_models": "gpt"}],
                {"VS_SECRET": {"pubchem_cid": "123", "cas_numbers": "111-11-1"}},
                "packet",
                image_fetcher=lambda cid: "data:image/png;base64,AA==",
                solvent_benchmarks=[
                    {
                        "label": "EC",
                        "name": "ethylene carbonate",
                        "smiles": "O=C1OCCO1",
                        "formula": "C3H4O3",
                        "HOMO_eV": "-8.474",
                        "LUMO_eV": "0.051",
                        "gap_eV": "8.525",
                        "dipole_moment_debye": "7.642",
                        "imag_freq_count": "0",
                        "esp_status": "available",
                        "esp_min_kcal_mol": "-50.485",
                        "esp_max_kcal_mol": "51.923",
                        "esp_variance_kcal2_mol2": "354.315",
                        "volume_ang3": "98.151",
                    }
                ],
            )

            html = output.read_text(encoding="utf-8")

        self.assertEqual(summary["image_rows"], 1)
        self.assertIn("B001", html)
        self.assertIn("data:image/png;base64,AA==", html)
        self.assertIn("111-11-1", html)
        self.assertIn('type="number"', html)
        self.assertIn("<textarea", html)
        self.assertIn("Export scores CSV", html)
        self.assertIn("Export filled HTML", html)
        self.assertIn("EC/DMC/EMC solvent baselines", html)
        self.assertIn("ESP min / max", html)
        self.assertIn("ESP variance", html)
        self.assertIn("-50.485 / 51.923", html)
        self.assertIn("354.315", html)
        self.assertIn("1-5 score anchors", html)
        self.assertIn("easy direct purchase", html)
        self.assertIn("ethylene carbonate", html)
        self.assertNotIn("did not produce ESP", html)
        self.assertNotIn("one imaginary frequency", html)
        self.assertIn("collectRowsFromDom", html)
        self.assertIn("embeddedReviewState", html)
        self.assertIn("_filled.html", html)
        self.assertIn('replace(/[\\r\\n]+/g, " ")', html)
        self.assertIn('"\\ufeff" + lines.join', html)
        self.assertNotIn("VS_SECRET", html)
        self.assertNotIn("gpt", html)
        self.assertNotIn("candidate_id", html)

    def test_review_builder_visual_html_can_render_chinese_version(self) -> None:
        builder = load_review_builder_module()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "blind_packet_visual_zh.html"
            builder.write_visual_html(
                output,
                [
                    {
                        "blind_id": "B001",
                        "smiles": "COF",
                        "formula": "CH3FO",
                        "structural_family": "ether",
                    }
                ],
                [{"blind_id": "B001", "candidate_id": "VS_SECRET"}],
                {"VS_SECRET": {"pubchem_cid": "123"}},
                "packet",
                image_fetcher=lambda cid: "data:image/png;base64,AA==",
                language="zh",
                solvent_benchmarks=[
                    {
                        "label": "EC",
                        "name": "ethylene carbonate",
                        "smiles": "O=C1OCCO1",
                        "formula": "C3H4O3",
                        "HOMO_eV": "-8.474",
                        "LUMO_eV": "0.051",
                        "gap_eV": "8.525",
                        "dipole_moment_debye": "7.642",
                        "imag_freq_count": "0",
                        "esp_status": "available",
                        "esp_min_kcal_mol": "-50.485",
                        "esp_max_kcal_mol": "51.923",
                        "esp_variance_kcal2_mol2": "354.315",
                        "volume_ang3": "98.151",
                    }
                ],
            )
            html = output.read_text(encoding="utf-8")

        self.assertIn("盲审评分包", html)
        self.assertIn("导出评分 CSV", html)
        self.assertIn("导出已填写 HTML", html)
        self.assertIn("未找到", html)
        self.assertIn("1-5 分锚点", html)
        self.assertIn("EC/DMC/EMC 溶剂基准", html)
        self.assertIn("ESP 最小/最大", html)
        self.assertIn("-50.485 / 51.923", html)
        self.assertIn("很容易购买", html)
        self.assertNotIn("VS_SECRET", html)

    def test_review_builder_visual_html_uses_cached_images_before_fetch(self) -> None:
        builder = load_review_builder_module()

        def fail_fetch(_cid: str) -> str:
            raise AssertionError("image fetcher should not be called when cache is available")

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "blind_packet_visual.html"
            summary = builder.write_visual_html(
                output,
                [{"blind_id": "B001", "smiles": "COF", "formula": "CH3FO"}],
                [{"blind_id": "B001", "candidate_id": "VS_SECRET"}],
                {"VS_SECRET": {"pubchem_cid": "123"}},
                "packet",
                image_fetcher=fail_fetch,
                image_cache_by_blind={"B001": "data:image/png;base64,CACHED=="},
            )
            html = output.read_text(encoding="utf-8")

        self.assertEqual(summary["image_rows"], 1)
        self.assertEqual(summary["cached_image_rows"], 1)
        self.assertIn("data:image/png;base64,CACHED==", html)
        self.assertNotIn("VS_SECRET", html)

    def test_review_builder_availability_template_uses_generic_topn_names(self) -> None:
        builder = load_review_builder_module()
        per_model_rows = [
            {
                "model_tag": "gpt",
                "model_rank": 120,
                "candidate_id": "VS_A",
                "model_rank_score_0to100": "70.0000",
            },
            {
                "model_tag": "qwen",
                "model_rank": 15,
                "candidate_id": "VS_A",
                "model_rank_score_0to100": "80.0000",
            },
        ]
        summary = {
            "VS_A": {
                "candidate_id": "VS_A",
                "smiles": "COF",
                "formula": "CH3FO",
                "electrolyte_family": "ether",
            }
        }

        rows = builder.build_availability_template(per_model_rows, summary)

        self.assertIn("model_count_in_topn", rows[0])
        self.assertNotIn("model_count_in_top20", rows[0])
        self.assertEqual(rows[0]["model_count_in_topn"], 2)
        self.assertEqual(rows[0]["best_model_rank"], 15)

    def test_review_builder_can_write_shortlist_pool_without_blind_packet(self) -> None:
        builder = load_review_builder_module()
        records = []
        summary = {}
        for index in range(1, 4):
            cid = f"VS_{index}"
            records.append(
                {
                    "model_tag": "gpt",
                    "candidate_id": cid,
                    "selection_category": "dft_supported_shortlist",
                    "intended_role": "additive",
                    "llm_score_0to100": str(90 - index),
                    "normalized_rank_score": "0.5",
                    "rank": str(index),
                    "confidence": "0.5",
                }
            )
            summary[cid] = {"candidate_id": cid, "smiles": f"C{index}", "formula": "C", "electrolyte_family": "other"}

        per_model = builder.rank_model_candidates(records, summary, ["gpt"], top_per_model=2, availability_by_candidate={})
        availability = builder.build_availability_template(per_model, summary)

        self.assertEqual(len(per_model), 2)
        self.assertEqual(len(availability), 2)
        self.assertEqual({row["availability_status"] for row in availability}, {"pending"})

    def test_review_builder_can_restrict_weighted_review_to_existing_pool(self) -> None:
        builder = load_review_builder_module()
        records = [
            {
                "model_tag": "gpt",
                "candidate_id": "VS_OUTSIDE",
                "selection_category": "dft_supported_shortlist",
                "intended_role": "additive",
                "llm_score_0to100": "99",
                "normalized_rank_score": "1.0",
                "rank": "1",
                "confidence": "1.0",
            },
            {
                "model_tag": "gpt",
                "candidate_id": "VS_POOL",
                "selection_category": "dft_supported_shortlist",
                "intended_role": "additive",
                "llm_score_0to100": "70",
                "normalized_rank_score": "0.5",
                "rank": "5",
                "confidence": "0.5",
            },
        ]
        summary = {
            "VS_OUTSIDE": {"candidate_id": "VS_OUTSIDE", "smiles": "C"},
            "VS_POOL": {"candidate_id": "VS_POOL", "smiles": "F"},
        }
        availability = {"VS_OUTSIDE": {"availability_score_0to5": "5"}, "VS_POOL": {"availability_score_0to5": "0"}}

        rows = builder.rank_model_candidates(
            records,
            summary,
            ["gpt"],
            top_per_model=20,
            availability_by_candidate=availability,
            allowed_model_candidates={("gpt", "VS_POOL")},
        )

        self.assertEqual([row["candidate_id"] for row in rows], ["VS_POOL"])

    def test_availability_annotator_extracts_cas_like_synonyms(self) -> None:
        annotator = load_availability_annotator_module()

        cas_numbers = annotator.extract_cas_numbers(
            [
                "4,4,5,5-Tetrafluoro-1,3-dioxolan-2-one",
                "183301-46-4",
                "SCHEMBL140235",
            ]
        )

        self.assertEqual(cas_numbers, ["183301-46-4"])

    def test_availability_annotator_scores_conservative_vendor_evidence(self) -> None:
        annotator = load_availability_annotator_module()

        no_evidence = annotator.score_availability([])
        one_catalog = annotator.score_availability(
            [
                {
                    "source": "PubChem Chemical Vendors",
                    "vendor": "TestVendor",
                    "evidence_type": "catalog_listing",
                    "url": "https://pubchem.ncbi.nlm.nih.gov/compound/1#section=Chemical-Vendors",
                }
            ]
        )
        multi_catalog = annotator.score_availability(
            [
                {"source": "PubChem Chemical Vendors", "vendor": "VendorA", "evidence_type": "catalog_listing", "url": "u1"},
                {"source": "ChemicalBook", "vendor": "VendorB", "evidence_type": "supplier_listing", "url": "u2"},
            ]
        )

        self.assertEqual(no_evidence["availability_score_0to5"], "0")
        self.assertEqual(no_evidence["availability_status"], "no_supplier_evidence")
        self.assertEqual(one_catalog["availability_score_0to5"], "3")
        self.assertEqual(one_catalog["availability_status"], "catalog_supplier_evidence")
        self.assertEqual(multi_catalog["availability_score_0to5"], "4")
        self.assertEqual(multi_catalog["availability_status"], "multiple_supplier_evidence")

    def test_availability_annotator_never_scores_pubchem_identity_only_as_available(self) -> None:
        annotator = load_availability_annotator_module()
        row = {"candidate_id": "VS_A", "smiles": "COF", "formula": "CH3FO"}
        identity = {
            "cid": "123",
            "title": "test compound",
            "cas_numbers": ["111-11-1"],
            "synonyms": ["test compound", "111-11-1"],
        }

        annotated, evidence = annotator.annotate_row_from_evidence(row, identity, [])

        self.assertEqual(annotated["availability_score_0to5"], "0")
        self.assertEqual(annotated["availability_status"], "no_supplier_evidence")
        self.assertEqual(annotated["pubchem_cid"], "123")
        self.assertEqual(annotated["cas_numbers"], "111-11-1")
        self.assertEqual(evidence, [])

    def test_availability_annotator_does_not_treat_databases_as_vendors(self) -> None:
        annotator = load_availability_annotator_module()

        self.assertEqual(annotator.vendor_from_url("https://www.surechembl.org/chemical/26081932"), "")
        self.assertEqual(annotator.vendor_from_url("https://www.chemspider.com/Chemical-Structure.123.html"), "")
        self.assertEqual(annotator.vendor_from_url("http://www.bldpharm.com/products/183301-46-4.html"), "BLD Pharm")

    def test_availability_annotator_resume_skips_completed_rows(self) -> None:
        annotator = load_availability_annotator_module()

        class FakeClient:
            def __init__(self) -> None:
                self.calls = []

            def compound_identity(self, smiles):
                self.calls.append(smiles)
                return {"cid": smiles, "title": smiles, "cas_numbers": [], "synonyms": []}

            def supplier_evidence(self, identity, smiles):
                return []

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            annotator.write_csv(
                out / "availability_annotated.csv",
                [
                    {
                        "candidate_id": "VS_DONE",
                        "smiles": "C",
                        "availability_status": "no_supplier_evidence",
                        "availability_score_0to5": "0",
                    }
                ],
                annotator.ANNOTATED_FIELDS,
            )
            fake = FakeClient()
            annotated, _evidence, _errors = annotator.annotate_rows(
                [
                    {"candidate_id": "VS_DONE", "smiles": "C", "formula": "C"},
                    {"candidate_id": "VS_NEW", "smiles": "CO", "formula": "CH4O"},
                ],
                fake,
                output_dir=out,
                checkpoint_every=1,
                resume=True,
            )

        self.assertEqual(fake.calls, ["CO"])
        self.assertEqual({row["candidate_id"] for row in annotated}, {"VS_DONE", "VS_NEW"})

    def test_availability_annotator_retry_errors_only_reprocesses_annotation_errors(self) -> None:
        annotator = load_availability_annotator_module()

        class FakeClient:
            def __init__(self) -> None:
                self.calls = []

            def compound_identity(self, smiles):
                self.calls.append(smiles)
                return {"cid": "123", "title": "fixed", "cas_numbers": [], "synonyms": []}

            def supplier_evidence(self, identity, smiles):
                return [
                    {
                        "source": "PubChem Chemical Vendors",
                        "vendor": "PubChem-listed vendor",
                        "evidence_type": "catalog_listing",
                        "url": "https://pubchem.ncbi.nlm.nih.gov/compound/123#section=Chemical-Vendors",
                        "match_basis": "pubchem_cid_vendor_section",
                        "confidence": "medium",
                    }
                ]

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            annotator.write_csv(
                out / "availability_annotated.csv",
                [
                    {
                        "candidate_id": "VS_DONE",
                        "smiles": "C",
                        "availability_status": "no_supplier_evidence",
                        "availability_score_0to5": "0",
                    },
                    {
                        "candidate_id": "VS_ERR",
                        "smiles": "CO",
                        "availability_status": "annotation_error",
                        "availability_score_0to5": "0",
                    },
                ],
                annotator.ANNOTATED_FIELDS,
            )
            annotator.write_csv(
                out / "errors.csv",
                [
                    {
                        "candidate_id": "VS_ERR",
                        "smiles": "CO",
                        "error_type": "HTTPError",
                        "error": "temporary",
                    }
                ],
                ["candidate_id", "smiles", "error_type", "error"],
            )
            fake = FakeClient()
            annotated, _evidence, errors = annotator.annotate_rows(
                [
                    {"candidate_id": "VS_DONE", "smiles": "C", "formula": "C"},
                    {"candidate_id": "VS_ERR", "smiles": "CO", "formula": "CH4O"},
                ],
                fake,
                output_dir=out,
                checkpoint_every=1,
                resume=True,
                retry_errors=True,
            )

        by_id = {row["candidate_id"]: row for row in annotated}
        self.assertEqual(fake.calls, ["CO"])
        self.assertEqual(by_id["VS_ERR"]["availability_status"], "catalog_supplier_evidence")
        self.assertEqual(errors, [])
