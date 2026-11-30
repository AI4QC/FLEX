param(
    [string]$Tag = "provider_smoke",
    [string]$Py = "python",
    [string]$RegistryJson = "LLM_Virtual_Screening\configs\model_registry.json",
    [string]$RoutesJson = "",
    [string[]]$Models = @(),
    [int]$TimeoutSec = 180,
    [int]$MaxTokens = 2048,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

if (-not (Get-Command $Py -ErrorAction SilentlyContinue)) {
    throw "Python not found: $Py"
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

Write-Host "Provider smoke test:"
Write-Host "  tag:       $Tag"
Write-Host "  registry:  $RegistryJson"
Write-Host "  dry run:   $([bool]$DryRun)"

$RunArgs = @(
    "LLM_Virtual_Screening\scripts\run_provider_smoke_tests.py",
    "--registry-json", $RegistryJson,
    "--tag", $Tag,
    "--timeout-sec", "$TimeoutSec",
    "--max-tokens", "$MaxTokens"
)
if ($ModelTags.Count -gt 0) {
    $RunArgs += "--models"
    $RunArgs += $ModelTags
}
if ($RoutesJson) {
    $RunArgs += @("--routes-json", $RoutesJson)
}
if ($DryRun) {
    $RunArgs += "--dry-run"
}

& $Py @RunArgs
if ($LASTEXITCODE -ne 0) {
    throw "Provider smoke test failed (exit code $LASTEXITCODE)"
}
