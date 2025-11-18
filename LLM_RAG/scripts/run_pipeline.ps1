$ErrorActionPreference = 'Stop'
$Conda = 'H:\Anaconda\condabin\conda.bat'
$RepoRoot = Split-Path $PSScriptRoot -Parent

New-Item -ItemType Directory -Force -Path "$RepoRoot\data\raw" | Out-Null
New-Item -ItemType Directory -Force -Path "$RepoRoot\data\clean" | Out-Null
New-Item -ItemType Directory -Force -Path "$RepoRoot\logs" | Out-Null

Write-Host "[1/4] Crossref retrieval"
& $Conda run -n dig python "$RepoRoot\Upload\scripts\retrieval_crossref.py"

Write-Host "[2/4] LLM generation"
try {
  $resp = Invoke-WebRequest -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2
  if ($resp.StatusCode -eq 200) {
    & $Conda run -n dig python "$RepoRoot\Upload\LLM\generate_ollama.py" --n 25 --model qwen2.5:7b-instruct-q4_K_M --threads 10
  } else {
    & $Conda run -n dig python "$RepoRoot\Upload\LLM\llm_generate_stub.py"
  }
} catch {
  & $Conda run -n dig python "$RepoRoot\Upload\LLM\llm_generate_stub.py"
}

Write-Host "[3/4] RDKit validate + 3D"
& $Conda run -n dig python "$RepoRoot\Upload\scripts\clean_validate.py"

Write-Host "[4/4] Done. Files in data/raw & data/clean"

