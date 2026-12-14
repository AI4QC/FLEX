# Computational validation tables

`dft_summary_prospective.csv` contains 14 A/B/C set memberships for 13 unique
molecules. VS_C01909 belongs to A and B. The table reports calculated redox
properties, cleavage annotations and computational screening-window membership.
`dft_summary_tested.csv` joins nine tested additives with the F6 evidence,
neutral orbital and counterpoise association tables. Field names distinguish
free neutral orbitals, EC-relative redox values and gas electronic association.

`dft/` contains DFT method routes, orbital energies, association energies,
first-electron bond information, net defluorination endpoints and coordinate
indices. `md/` contains simulation settings, RDF curves, first-shell quantities,
enrichment and time-block summaries. `md_summary.csv` joins all 28 systems:
BE and nine additive systems at target loadings of 1/3/5 wt%. Actual loading
and analysis windows are explicit. BE enrichment is not applicable and is blank.

`paper_source/S32_source.csv` contains model-support counts for Fig. S36g.
`paper_source/S35_source.csv` and `paper_source/S35_membership_source.csv`
contain the redox coordinates and A/B/C memberships for Fig. S38c.
`dft_summary_prospective.csv` supplies the candidate values in Table S31.
`paper_source/score_heatmap_source.csv` contains the raw-score table provided
in [Data4.zip](../../../data/paper/Data4.zip).
Rebuild these four tables, tested DFT and MD summaries, and model-support counts
from the repository root:

```console
python LLM_Virtual_Screening/scripts/rebuild_public_analysis.py --out analysis-output
```

The command uses public CSVs and writes seven rebuilt tables and a check report.
DFT calculation results are inputs to this table assembly. Figure layouts use
manual PowerPoint assembly. Calculation methods are described in
`../../configs/validation_protocol.json`, `dft/actual_method_routes.csv` and
`md/README.md`. Source hashes are recorded in `curation_manifest.json`;
package file hashes are recorded in `manifest.json`.
