# Split-Provider Interface Configuration

Date: 2026-06-15

## Decision

Use separate model-level providers and API keys while keeping the same v006
prompt, candidate batches, temperature, output schema, validation, and
aggregation logic. The active all-model registry is:

```text
LLM_Virtual_Screening/configs/model_registry_multikey_split.json
```

The active all-model setting is `workers_per_model=4`. With five model tags,
the full 212-batch screen uses up to 20 total workers; a one-batch canary uses
only the five available model requests.

| Model tag | Model ID | Provider | API shape | API key env | Target | 2026-06-15 canary status |
|---|---|---|---|---|---|---|
| `claude` | `claude-opus-4-8` | MicuAPI | Anthropic Messages | `MICUAPI_CLAUDE_API_KEY` | `https://www.micuapi.ai/v1/messages` | `api-slb` returned HTTP 401 while `www` passed with the same key; active route switched to `www` |
| `gpt` | `gpt-5.5` | AICodeMirror | OpenAI Chat Completions | `AICODEMIRROR_GPT_API_KEY` | `https://api.aicodemirror.com/api/codex/backend-api/codex/v1/chat/completions` | passed one-batch validation |
| `gemini` | `gemini-3.1-pro-preview` | AICodeMirror Gemini | Gemini `generateContent` | `GEMINI_API_KEY` | `https://api.aicodemirror.com/api/gemini/v1beta/models/{model}:generateContent` | streaming 100-card route returned truncated JSON; active route now retries non-stream `generateContent` with `application/json` |
| `qwen` | `qwen3.7-max` | DashScope Beijing endpoint | OpenAI Chat Completions | `DASHSCOPE_QWEN_API_KEY` (`DASHSCOPE_API_KEY` fallback) | `https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions` | produced valid one-batch selection after long-path validation fix |
| `minimax` | `MiniMax-M3` | MiniMax official | Anthropic Messages | `MINIMAX_API_KEY` | `https://api.minimaxi.com/anthropic/v1/messages` | active replacement after MicuAPI returned reasoning-only/HTTP 524, DashScope returned product-not-activated, and the old OpenAI-compatible host hit TLS EOF locally |

## Runtime Settings

- The frozen v006 prompt keeps `thinking: {"type": "disabled"}`. Previous
  v003-v006 prompt tuning and validation also used disabled thinking mode.
- Do not enable Qwen/Gemini reasoning or thinking for the first canary/full
  screen. That would change the frozen comparison protocol and should be a
  separate A/B run if needed.
- Use `workers_per_model=4` for all-model canaries/full runs. The runner
  interleaves request submission across model tags, derives total workers from
  model count, and applies launch delay independently within each model tag.
- `run_prompt_sweep.py` prints one progress bar per model tag when called by
  `run_li_full_canary_all.ps1`, including completed count, failed count,
  elapsed time, and ETA. Failed requests write `.error.txt` files and print a
  short terminal failure summary.
- The runner strips internal payload `metadata` before sending Chat Completions
  requests to providers.
- Claude now uses MicuAPI's main `www.micuapi.ai` Anthropic-compatible
  `/v1/messages` route with `anthropic-version=2023-06-01`, Bearer-only auth,
  and a Claude external `User-Agent`. The `api-slb` route is retained only as a
  probe after it returned HTTP 401 with the same key that passed on `www`.
- Qwen uses DashScope with `DASHSCOPE_QWEN_API_KEY` and accepts
  `DASHSCOPE_API_KEY` only as a local fallback alias matching Alibaba Cloud
  examples. The HTTP request sends a Bearer token and does not expose the local
  variable name to DashScope. The active route stays on the Beijing/mainland
  host `https://dashscope.aliyuncs.com/compatible-mode/v1`.
- MiniMax M3 now uses the official MiniMax Anthropic-compatible endpoint with
  `MINIMAX_API_KEY`. The runner preserves v006
  `thinking: {"type":"disabled"}` in the Anthropic request body and sends the
  API key through `X-Api-Key`, matching the current MiniMax endpoint behavior.
- Stream empty-content errors now report reasoning character counts and redact
  reasoning text in sampled SSE events instead of storing chain-of-thought text
  in `.error.txt`.
- Gemini requests send `GEMINI_API_KEY` only as the `x-goog-api-key` header,
  matching the user-provided AICodeMirror curl examples. The active canary uses
  the documented non-stream `generateContent` endpoint and requests
  `generationConfig.responseMimeType=application/json` after the SSE route
  returned truncated JSON on the 100-card batch.

## Interface Notes

The AICodeMirror dashboard screenshots show separate GPT and Gemini surfaces:

- GPT uses OpenAI-compatible Chat Completions at
  `https://api.aicodemirror.com/api/codex/backend-api/codex/v1/chat/completions`.
- AICodeMirror Gemini supports Gemini-compatible `generateContent` and
  `streamGenerateContent`; the active route uses
  `https://api.aicodemirror.com/api/gemini/v1beta/models/{model}:generateContent`
  with `GEMINI_API_KEY` because the streaming 100-card route truncated JSON.
- The local Codex CLI AICodeMirror config uses
  `base_url = "https://api.aicodemirror.com/api/codex/backend-api/codex"` and
  `wire_api = "responses"`. Do not mix it with this project runner.

DashScope remains the official Alibaba Cloud OpenAI-compatible route for Qwen:

```text
https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions
```

This is the Beijing/mainland DashScope host used in the project.

## Sources

- AICodeMirror GPT and Gemini routes: user-provided dashboard screenshots on
  2026-06-15.
- Gemini REST `generateContent` / `streamGenerateContent` shape:
  `https://ai.google.dev/api/generate-content`.
- MicuAPI route/status and supported endpoint metadata:
  `https://www.micuapi.ai/api/status` and
  `https://www.micuapi.ai/api/pricing`.
- MicuAPI external compatibility guidance:
  `https://docs.micuapi.ai/external-compat`.
- MicuAPI external User-Agent guidance:
  `https://docs.micuapi.ai/external-ua`.
- Alibaba Cloud DashScope OpenAI-compatible route:
  `https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope`.
- MiniMax M3 thinking control:
  `https://platform.minimax.io/docs/api-reference/text-openai-api`.

## API Key Loading

Load keys into the current PowerShell session before a real canary:

```powershell
$env:MICUAPI_CLAUDE_API_KEY = "..."
$env:AICODEMIRROR_GPT_API_KEY = "..."
$env:GEMINI_API_KEY = "..."
$env:DASHSCOPE_QWEN_API_KEY = "..."
$env:MINIMAX_API_KEY = "..."
# Optional fallback only if a single DashScope key should be reused:
# $env:DASHSCOPE_API_KEY = "..."
```

For persistent user-level settings:

```powershell
[Environment]::SetEnvironmentVariable("MICUAPI_CLAUDE_API_KEY", "...", "User")
[Environment]::SetEnvironmentVariable("AICODEMIRROR_GPT_API_KEY", "...", "User")
[Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "...", "User")
[Environment]::SetEnvironmentVariable("DASHSCOPE_QWEN_API_KEY", "...", "User")
[Environment]::SetEnvironmentVariable("MINIMAX_API_KEY", "...", "User")
# Optional fallback only:
# [Environment]::SetEnvironmentVariable("DASHSCOPE_API_KEY", "...", "User")
```

After persistent updates, open a new terminal. Never write real keys into repo
files, Markdown, JSON registries, notebooks, or shell history exports.
Use real printable ASCII provider tokens only; placeholder text or copied
Chinese instructions will be rejected before the HTTP request is sent. Literal
wrapping quotes around a token are also rejected. The PowerShell wrappers print
only a non-reversible key diagnostic (`len` and `sha256_12`) so repeated runs
can confirm whether the same process key was actually used without exposing the
token.

The all-model canary PowerShell wrapper attempts to import each required key
from the Windows User or Machine environment into its current process before
launching Python, including declared fallback aliases. It prints only the
source scope (`process`, `user`, `machine`, or `missing`) and key fingerprint,
never the key value.

Check whether the current process can see the variables without printing them:

```powershell
foreach ($n in "MICUAPI_CLAUDE_API_KEY","AICODEMIRROR_GPT_API_KEY","GEMINI_API_KEY","DASHSCOPE_QWEN_API_KEY","MINIMAX_API_KEY","DASHSCOPE_API_KEY") {
  [pscustomobject]@{ Name = $n; Loaded = [bool][Environment]::GetEnvironmentVariable($n, "Process") }
}
```

## Smoke Test Command

Tiny all-model smoke test:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File LLM_Virtual_Screening\scripts\run_provider_smoke_tests.ps1 `
  -RegistryJson LLM_Virtual_Screening\configs\model_registry_multikey_split.json `
  -Tag provider_smoke_allmodels_current_r1 `
  -Models claude,gpt,gemini,qwen,minimax `
  -TimeoutSec 240 `
  -MaxTokens 2048
```

Subset smoke test after a route edit:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File LLM_Virtual_Screening\scripts\run_provider_smoke_tests.ps1 `
  -RegistryJson LLM_Virtual_Screening\configs\model_registry_multikey_split.json `
  -Tag provider_smoke_failed_subset_r1 `
  -Models gemini,minimax `
  -TimeoutSec 240 `
  -MaxTokens 2048
```

Gemini-only smoke test:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File LLM_Virtual_Screening\scripts\run_provider_smoke_tests.ps1 `
  -RegistryJson LLM_Virtual_Screening\configs\model_registry_aicodemirror_gemini.json `
  -Tag provider_smoke_gemini_current_r1 `
  -Models gemini `
  -TimeoutSec 240 `
  -MaxTokens 2048
```

## Canary Command

Run all five canaries together with one 100-card batch and per-model four-worker
concurrency:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File LLM_Virtual_Screening\scripts\run_li_full_canary_all.ps1 `
  -RegistryJson LLM_Virtual_Screening\configs\model_registry_multikey_split.json `
  -Tag canary_allmodels_current_r1 `
  -Models claude,gpt,gemini,qwen,minimax `
  -BatchCount 1 `
  -Workers 4 `
  -WorkersPerModel 4 `
  -TimeoutSec 3600
```

The 2026-06-17 canary
`li_full_v6_canary_allmodels_anthropic_minimax_r1` passed validation for all
five active model tags. The active registry entries in
`configs/model_registry_multikey_split.json` are therefore marked
`verified=true` for the first formal v006 full run.

Formal 212-batch command:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File LLM_Virtual_Screening\scripts\run_li_full_canary_all.ps1 `
  -RegistryJson LLM_Virtual_Screening\configs\model_registry_multikey_split.json `
  -Tag full_allmodels_v006_r1 `
  -Models claude,gpt,gemini,qwen,minimax `
  -BatchCount 212 `
  -Workers 4 `
  -WorkersPerModel 4 `
  -TimeoutSec 3600
```

Rerun the same command with the same tag after interruption or balance refill;
successful requests are skipped by default. Add `-RerunSuccessful` only to
force reruns of already successful requests.

These commands write raw/error files under:

```text
LLM_Virtual_Screening/reports/prompt_runs/<tag>/<model_tag>/
LLM_Virtual_Screening/reports/validation/li_full_v6_<tag>/<model_tag>/
```

Dry-run without API calls:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File LLM_Virtual_Screening\scripts\run_li_full_canary_all.ps1 `
  -Tag canary01_dryrun `
  -BatchCount 1 `
  -Workers 4 `
  -WorkersPerModel 4 `
  -DryRun
```

Output layout:

```text
LLM_Virtual_Screening/data/prompt_payloads/li_full_v6_<tag>/<model_tag>/p001_<model_tag>.request.json
LLM_Virtual_Screening/reports/prompt_runs/li_full_v6_<tag>/<model_tag>/
LLM_Virtual_Screening/reports/validation/li_full_v6_<tag>/<model_tag>/
```

## Stop Gate

Registry entries start as `verified=false` and are marked `verified=true` only
after account-specific canary validation. Before any new paid or real full
screening protocol:

1. Load API keys only from the shell or Windows environment.
2. Run the one-batch all-model canary.
3. Confirm parseable JSON output under the frozen v006 prompt.
4. Confirm context length, output length, latency, rate limits, and billing.
5. Set `verified=true` only for models that pass canary validation.
6. Get explicit user approval before the full 212-batch run.
