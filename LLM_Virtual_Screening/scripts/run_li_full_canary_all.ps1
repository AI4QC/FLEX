param(
    [string]$Tag = "canary01",
    [string]$Py = "python",
    [string]$RegistryJson = "LLM_Virtual_Screening\configs\model_registry.json",
    [string]$RoutesJson = "",
    [int]$BatchCount = 1,
    [int]$Workers = 4,
    [int]$WorkersPerModel = 4,
    [double]$DelaySec = 1.0,
    [ValidateSet("global", "model")]
    [string]$DelayScope = "model",
    [int]$TimeoutSec = 2400,
    [string[]]$Models = @(),
    [string]$BaseRequestGlob = "li_full_v6_dryrun_p*_t0p5.request.json",
    [switch]$DryRun,
    [switch]$AllowValidationFailures,
    [switch]$RerunSuccessful
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

if (-not (Get-Command $Py -ErrorAction SilentlyContinue)) {
    throw "Python not found: $Py"
}
if ($BatchCount -lt 1) {
    throw "BatchCount must be at least 1"
}
if ($Workers -lt 1) {
    throw "Workers must be at least 1"
}
if ($WorkersPerModel -lt 0) {
    throw "WorkersPerModel cannot be negative"
}
if (-not (Test-Path -LiteralPath $RegistryJson)) {
    throw "Registry not found: $RegistryJson"
}

$ModelTags = @()
foreach ($ModelArg in $Models) {
    foreach ($Part in ($ModelArg -split ",")) {
        $ModelTag = $Part.Trim()
        if ($ModelTag) {
            $ModelTags += $ModelTag
        }
    }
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

$BaseRequestDir = "LLM_Virtual_Screening\data\prompt_payloads"
$BaseRequests = @(
    Get-ChildItem -Path $BaseRequestDir -Filter $BaseRequestGlob |
        Sort-Object @{ Expression = {
            if ($_.Name -match '_p(\d+)_') { [int]$Matches[1] } else { [int]::MaxValue }
        } }, Name |
        Select-Object -First $BatchCount
)
if ($BaseRequests.Count -eq 0) {
    throw "No base request payloads found in $BaseRequestDir with pattern $BaseRequestGlob. Run run_li_full_dryrun.ps1 first."
}

$RunId = "li_full_v6_$Tag"
$ModelPayloadDir = "LLM_Virtual_Screening\data\prompt_payloads\$RunId"
$ReportDir = "LLM_Virtual_Screening\reports\prompt_runs\$RunId"
$ValidationDir = "LLM_Virtual_Screening\reports\validation\$RunId"
$RequestListPath = Join-Path $ModelPayloadDir "base_requests.txt"

Write-Host "Full-DFT all-model canary:"
Write-Host "  run:       $RunId"
Write-Host "  registry:  $RegistryJson"
Write-Host "  batches:   $($BaseRequests.Count)"
Write-Host "  workers:   $Workers"
Write-Host "  per model: $WorkersPerModel"
Write-Host "  delay scope: $DelayScope"
Write-Host "  dry run:   $([bool]$DryRun)"
Write-Host "  rerun successful: $([bool]$RerunSuccessful)"

$RequestListParent = Split-Path -Parent $RequestListPath
if (-not (Test-Path -LiteralPath $RequestListParent)) {
    New-Item -ItemType Directory -Force -Path $RequestListParent | Out-Null
}
$BaseRequests | ForEach-Object { $_.FullName } | Set-Content -LiteralPath $RequestListPath -Encoding UTF8

$BuildArgs = @(
    "LLM_Virtual_Screening\scripts\build_model_payloads.py",
    "--registry-json", $RegistryJson,
    "--request-list", $RequestListPath
)
$BuildArgs += @(
    "--output-dir", $ModelPayloadDir,
    "--compact-names"
)
if ($ModelTags.Count -gt 0) {
    $BuildArgs += "--models"
    $BuildArgs += $ModelTags
}
Invoke-Step "Build all-model canary payloads" $BuildArgs

$RunArgs = @(
    "LLM_Virtual_Screening\scripts\run_prompt_sweep.py",
    "--request-dir", $ModelPayloadDir,
    "--request-glob", "*/*.request.json",
    "--report-dir", $ReportDir,
    "--validation-dir", $ValidationDir,
    "--api-key-env", "FLEX_API_KEY",
    "--base-url", "https://endpoint.example.invalid",
    "--endpoint", "/unused",
    "--min-candidates", "12",
    "--max-candidates", "20",
    "--repeats", "1",
    "--workers", "$Workers",
    "--workers-per-model", "$WorkersPerModel",
    "--delay-sec", "$DelaySec",
    "--delay-scope", "$DelayScope",
    "--timeout-sec", "$TimeoutSec",
    "--list-limit", "25",
    "--group-output-by-model",
    "--group-progress"
)
if ($AllowValidationFailures) {
    $RunArgs += "--allow-validation-failures"
}
if ($RerunSuccessful) {
    $RunArgs += "--rerun-successful"
}
if ($RoutesJson) {
    $RunArgs += @("--routes-json", $RoutesJson)
}
if ($DryRun) {
    $RunArgs += "--dry-run"
}
Invoke-Step "All-model canary run" $RunArgs

Write-Host ""
Write-Host "All-model canary step complete."
if ($DryRun) {
    Write-Host "Dry-run only. No API request was sent."
} else {
    Write-Host "Review reports under $ReportDir and validation under $ValidationDir."
}
