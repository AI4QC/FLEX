$ErrorActionPreference = "Stop"

$repoRoot = "H:\Work\RA_Work\Electrolyte_ML_Project-feature-chemical-space-expansion\Electrolyte_ML_Project-feature-chemical-space-expansion"
Set-Location $repoRoot

if ([string]::IsNullOrWhiteSpace($env:SILICONFLOW_API_KEY)) {
    throw "SILICONFLOW_API_KEY is not set. Set it in this PowerShell session before starting stage6-stage10."
}

python -m Molecular_Space_Generation.scripts.run_staged_expansion_auto `
  --repo-root "." `
  --root-output-dir "Molecular_Space_Generation\outputs\staged_generation_20k_current822" `
  --completed-stage-dir "Molecular_Space_Generation\outputs\staged_generation_20k_current822\stage_05_target_2000" `
  --completed-stage-index 5 `
  --final-stage-index 10 `
  --next-target-unique 2000 `
  --min-selected 2000 `
  --original-jsonl "Molecular_Space_Definition\outputs\space_analysis\current_822\data\inputs\final_library_822_space_input.jsonl" `
  --model "Pro/zai-org/GLM-5" `
  --llm-provider siliconflow `
  --llm-workers 6 `
  --pubchem-timeout-sec 15 `
  --pubchem-max-retries 3 `
  --pubchem-rate-limit-sec 0.25 `
  --pubchem-workers 4 `
  --pubchem-stage-recovery-attempts 2 `
  --pubchem-circuit-breaker-errors 0 `
  --smiles-transformer-device cpu `
  --smiles-transformer-batch-size 128 `
  --space-analysis-device cpu `
  --space-analysis-batch-size 128 `
  --run-space-analysis `
  --plot-evolution `
  --post-stage-pending-recovery-attempts 1 `
  --refill-budget-mode stage_target `
  --stage-output-suffix frontier_open_v2
