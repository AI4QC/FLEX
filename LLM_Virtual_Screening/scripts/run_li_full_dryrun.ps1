param(
    [string]$Tag = "dryrun",
    [string]$Py = "python",
    [int]$RandomSeed = 20260615,
    [int]$ChunkSize = 100,
    [int]$Workers = 4,
    [string]$ProviderName = "UserEndpoints",
    [string]$RegistryJson = "LLM_Virtual_Screening\configs\model_registry.json",
    [string]$RoutesJson = "",
    [string]$StageDftCsv = "LLM_Virtual_Screening\data\dft_labels\dft_ml_library_stage01_10_final_20260613\dft_ml_library_stage01_10_final_20260613\dft_ml_library_stage01_10_final_20260613.csv",
    [string]$ApiKeyEnv = "FLEX_API_KEY",
    [string]$BaseUrl = "https://endpoint.example.invalid",
    [string]$Endpoint = "/unused",
    [switch]$AllowUnverifiedModels
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$RunId = "li_full_v6_$Tag"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

if (-not (Get-Command $Py -ErrorAction SilentlyContinue)) {
    throw "Python not found: $Py"
}

if (-not (Test-Path -LiteralPath $StageDftCsv -PathType Leaf)) {
    throw "The original DFT snapshot is required for this wrapper. Pass its path with -StageDftCsv. To use an existing candidate batch, run build_prompt_payload.py directly."
}

function Invoke-Step {
    param(
        [string]$Name,
        [string[]]$CommandArgs
    )
    Write-Host ""
    Write-Host "==> $Name"
    & $Py @CommandArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Step failed: $Name (exit code $LASTEXITCODE)"
    }
}

Write-Host "Full-DFT local dry-run IDs:"
Write-Host "  run:       $RunId"
Write-Host "  seed:      $RandomSeed"
Write-Host "  chunk:     $ChunkSize"
Write-Host "  provider:  $ProviderName"
Write-Host "  workers:   $Workers"
Write-Host "  api calls: disabled"

Invoke-Step "Build full candidate pool from stage01-10 DFT labels" @(
    "LLM_Virtual_Screening\scripts\build_candidate_pool.py",
    "--stage-dft-csv", $StageDftCsv,
    "--version", "v004"
)

Invoke-Step "Build generated-only complete-DFT full batch" @(
    "LLM_Virtual_Screening\scripts\build_candidate_batch.py",
    "--candidate-pool-csv", "LLM_Virtual_Screening\data\candidate_pool\candidate_cards_v004.csv",
    "--batch-id", $RunId,
    "--batch-size", "0",
    "--mode", "stage_dft_full",
    "--random-seed", "$RandomSeed"
)

Invoke-Step "Random split into fixed 100-card batches" @(
    "LLM_Virtual_Screening\scripts\split_prompt_batch.py",
    "--batch-id", $RunId,
    "--chunk-size", "$ChunkSize",
    "--shuffle",
    "--random-seed", "$RandomSeed"
)

$BatchFiles = @(Get-ChildItem -Path "LLM_Virtual_Screening\data\prompt_batches\$($RunId)_p*.jsonl" | Sort-Object Name)
if ($BatchFiles.Count -eq 0) {
    throw "No split batch files found for $RunId"
}

foreach ($BatchFile in $BatchFiles) {
    Invoke-Step "Build base payload $($BatchFile.BaseName)" @(
        "LLM_Virtual_Screening\scripts\build_prompt_payload.py",
        "--prompt-jsonl", "LLM_Virtual_Screening\prompts\li_metal_additive_v006.jsonl",
        "--candidate-batch-jsonl", $BatchFile.FullName,
        "--temperatures", "0.5"
    )
}

$ShortTag = $Tag
if ($ShortTag.StartsWith("dryrun_")) {
    $ShortTag = $ShortTag.Substring(7)
}
$ModelPayloadDir = "LLM_Virtual_Screening\data\prompt_payloads\mm_$ShortTag"

$ModelPayloadArgs = @(
    "LLM_Virtual_Screening\scripts\build_model_payloads.py",
    "--registry-json", $RegistryJson,
    "--request-glob", "$($RunId)_p*_t0p5.request.json",
    "--output-dir", $ModelPayloadDir,
    "--compact-names"
)
if ($AllowUnverifiedModels) {
    $ModelPayloadArgs += "--allow-unverified-models"
}
Invoke-Step "Build per-model $ProviderName payload copies" $ModelPayloadArgs

$RunArgs = @(
    "LLM_Virtual_Screening\scripts\run_prompt_sweep.py",
    "--request-dir", $ModelPayloadDir,
    "--request-glob", "*/*.request.json",
    "--report-dir", "LLM_Virtual_Screening\reports\prompt_runs\$RunId",
    "--validation-dir", "LLM_Virtual_Screening\reports\validation\$RunId",
    "--api-key-env", $ApiKeyEnv,
    "--base-url", $BaseUrl,
    "--endpoint", $Endpoint,
    "--min-candidates", "12",
    "--max-candidates", "20",
    "--repeats", "1",
    "--workers", "$Workers",
    "--delay-sec", "1",
    "--timeout-sec", "2400",
    "--list-limit", "25",
    "--dry-run"
)

if ($RoutesJson) {
    $RunArgs += @("--routes-json", $RoutesJson)
}
Invoke-Step "$ProviderName runner dry-run only" $RunArgs

Write-Host ""
Write-Host "Dry-run complete. No API request was sent."
Write-Host "Before real runs: pass smoke/canary validation, load model-specific API keys, and get user approval."
