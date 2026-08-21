param(
    [string]$Tag = "canary01",
    [string]$Py = "python",
    [string]$RegistryJson = "LLM_Virtual_Screening\configs\model_registry_multikey_split.json",
    [int]$BatchCount = 1,
    [int]$Workers = 4,
    [int]$WorkersPerModel = 4,
    [double]$DelaySec = 1.0,
    [ValidateSet("global", "model")]
    [string]$DelayScope = "model",
    [int]$TimeoutSec = 2400,
    [string[]]$Models = @(),
    [string]$BaseRequestGlob = "li_full_v6_dryrun_20260615_p*_t0p5.request.json",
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

function Add-EnvName {
    param(
        [System.Collections.Generic.List[string]]$Names,
        [string]$Name
    )
    if (-not $Name) {
        return
    }
    $CleanName = $Name.Trim()
    if ($CleanName -and -not $Names.Contains($CleanName)) {
        [void]$Names.Add($CleanName)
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

$Registry = Get-Content -Raw -LiteralPath $RegistryJson | ConvertFrom-Json
$EnvNames = [System.Collections.Generic.List[string]]::new()
foreach ($Model in $Registry.models) {
    if ($ModelTags.Count -gt 0 -and $ModelTags -notcontains $Model.tag) {
        continue
    }
    $EnvName = $null
    if ($Model.PSObject.Properties.Name -contains "api_key_env") {
        $EnvName = [string]$Model.api_key_env
    } elseif ($Registry.provider.PSObject.Properties.Name -contains "api_key_env") {
        $EnvName = [string]$Registry.provider.api_key_env
    }
    Add-EnvName -Names $EnvNames -Name $EnvName
    if ($Registry.provider.PSObject.Properties.Name -contains "api_key_env_aliases") {
        foreach ($Alias in @($Registry.provider.api_key_env_aliases)) {
            Add-EnvName -Names $EnvNames -Name ([string]$Alias)
        }
    }
    if ($Model.PSObject.Properties.Name -contains "api_key_env_aliases") {
        foreach ($Alias in @($Model.api_key_env_aliases)) {
            Add-EnvName -Names $EnvNames -Name ([string]$Alias)
        }
    }
}

$EnvStatus = foreach ($EnvName in $EnvNames) {
    $Scope = Import-ApiKeyFromPersistentEnv -Name $EnvName
    [pscustomobject]@{
        Name = $EnvName
        Scope = $Scope
        KeyInfo = Get-ApiKeyPublicFingerprint -Name $EnvName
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
Write-Host "  key scopes:"
$EnvStatus | Format-Table -AutoSize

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
    "--compact-names",
    "--allow-unverified-models"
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
    "--api-key-env", "UNUSED_SPLIT_API_KEY",
    "--base-url", "https://unused.invalid",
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
    "--allow-unverified-models",
    "--group-output-by-model",
    "--group-progress"
)
if ($AllowValidationFailures) {
    $RunArgs += "--allow-validation-failures"
}
if ($RerunSuccessful) {
    $RunArgs += "--rerun-successful"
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
