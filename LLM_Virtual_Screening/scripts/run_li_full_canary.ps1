param(
    [string]$Tag = "canary",
    [string]$Py = "python",
    [string]$ProviderName = "AICodeMirror",
    [string]$RegistryJson = "LLM_Virtual_Screening\configs\model_registry_aicodemirror.json",
    [string]$ApiKeyEnv = "AICODEMIRROR_GPT_API_KEY",
    [string]$BaseUrl = "https://api.aicodemirror.com/api/codex/backend-api/codex/v1",
    [string]$Endpoint = "/chat/completions",
    [int]$BatchCount = 1,
    [int]$Workers = 4,
    [double]$DelaySec = 1.0,
    [int]$TimeoutSec = 2400,
    [string[]]$Models = @(),
    [string]$BaseRequestGlob = "li_full_v6_dryrun_20260615_p*_t0p5.request.json",
    [switch]$DryRun,
    [switch]$AllowValidationFailures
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

function Import-ApiKeyFromPersistentEnv {
    param(
        [string]$Name
    )
    $ProcessValue = [Environment]::GetEnvironmentVariable($Name, "Process")
    if ($ProcessValue) {
        [Environment]::SetEnvironmentVariable($Name, $ProcessValue.Trim(), "Process")
        return "process"
    }

    $UserValue = [Environment]::GetEnvironmentVariable($Name, "User")
    if ($UserValue) {
        [Environment]::SetEnvironmentVariable($Name, $UserValue.Trim(), "Process")
        return "user"
    }

    $MachineValue = [Environment]::GetEnvironmentVariable($Name, "Machine")
    if ($MachineValue) {
        [Environment]::SetEnvironmentVariable($Name, $MachineValue.Trim(), "Process")
        return "machine"
    }

    return "missing"
}

function Get-ApiKeyPublicFingerprint {
    param(
        [string]$Name
    )
    $Value = [Environment]::GetEnvironmentVariable($Name, "Process")
    if (-not $Value) {
        return "missing"
    }
    $Trimmed = $Value.Trim()
    if (-not $Trimmed) {
        return "empty"
    }
    $Bytes = [System.Text.Encoding]::UTF8.GetBytes($Trimmed)
    $Sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $HashBytes = $Sha.ComputeHash($Bytes)
    } finally {
        $Sha.Dispose()
    }
    $HashHex = -join ($HashBytes | ForEach-Object { $_.ToString("x2") })
    return "len=$($Trimmed.Length) sha256_12=$($HashHex.Substring(0, 12))"
}

$ProviderSlug = ($ProviderName.ToLowerInvariant() -replace "[^a-z0-9]+", "_").Trim("_")
$RunId = "li_full_v6_$($ProviderSlug)_$Tag"
$BaseRequestDir = "LLM_Virtual_Screening\data\prompt_payloads"
$BaseRequests = @(
    Get-ChildItem -Path $BaseRequestDir -Filter $BaseRequestGlob |
        Sort-Object Name |
        Select-Object -First $BatchCount
)
if ($BaseRequests.Count -eq 0) {
    throw "No base request payloads found in $BaseRequestDir with pattern $BaseRequestGlob. Run run_li_full_dryrun.ps1 first."
}

$ModelPayloadDir = "LLM_Virtual_Screening\data\prompt_payloads\canary_$($ProviderSlug)_$Tag"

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

$ApiKeyScope = Import-ApiKeyFromPersistentEnv -Name $ApiKeyEnv
$ApiKeyInfo = Get-ApiKeyPublicFingerprint -Name $ApiKeyEnv

Write-Host "Full-DFT canary:"
Write-Host "  run:       $RunId"
Write-Host "  provider:  $ProviderName"
Write-Host "  batches:   $($BaseRequests.Count)"
Write-Host "  workers:   $Workers"
Write-Host "  api key:   $ApiKeyEnv ($ApiKeyScope; $ApiKeyInfo)"
Write-Host "  dry run:   $([bool]$DryRun)"

$BuildArgs = @(
    "LLM_Virtual_Screening\scripts\build_model_payloads.py",
    "--registry-json", $RegistryJson,
    "--request-json"
)
$BuildArgs += @($BaseRequests | ForEach-Object { $_.FullName })
$BuildArgs += @(
    "--output-dir", $ModelPayloadDir,
    "--compact-names",
    "--allow-unverified-models"
)
if ($Models.Count -gt 0) {
    $BuildArgs += "--models"
    $BuildArgs += $Models
}
Invoke-Step "Build $ProviderName canary payloads" $BuildArgs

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
    "--delay-sec", "$DelaySec",
    "--timeout-sec", "$TimeoutSec",
    "--list-limit", "25",
    "--allow-unverified-models"
)
if ($AllowValidationFailures) {
    $RunArgs += "--allow-validation-failures"
}
if ($DryRun) {
    $RunArgs += "--dry-run"
}
Invoke-Step "$ProviderName canary run" $RunArgs

Write-Host ""
Write-Host "Canary step complete for $ProviderName."
if ($DryRun) {
    Write-Host "Dry-run only. No API request was sent."
} else {
    Write-Host "Review reports under LLM_Virtual_Screening\reports\prompt_runs\$RunId and validation under LLM_Virtual_Screening\reports\validation\$RunId."
}
