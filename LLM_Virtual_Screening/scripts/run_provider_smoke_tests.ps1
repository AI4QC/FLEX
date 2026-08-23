param(
    [string]$Tag = "provider_smoke",
    [string]$Py = "python",
    [string]$RegistryJson = "LLM_Virtual_Screening\configs\model_registry_multikey_split.json",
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

Write-Host "Provider smoke test:"
Write-Host "  tag:       $Tag"
Write-Host "  registry:  $RegistryJson"
Write-Host "  dry run:   $([bool]$DryRun)"
Write-Host "  key scopes:"
$EnvStatus | Format-Table -AutoSize

$RunArgs = @(
    "LLM_Virtual_Screening\scripts\run_provider_smoke_tests.py",
    "--registry-json", $RegistryJson,
    "--tag", $Tag,
    "--timeout-sec", "$TimeoutSec",
    "--max-tokens", "$MaxTokens",
    "--allow-unverified-models"
)
if ($ModelTags.Count -gt 0) {
    $RunArgs += "--models"
    $RunArgs += $ModelTags
}
if ($DryRun) {
    $RunArgs += "--dry-run"
}

& $Py @RunArgs
if ($LASTEXITCODE -ne 0) {
    throw "Provider smoke test failed (exit code $LASTEXITCODE)"
}
