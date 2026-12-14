# FLEX paper data

Download the archive for the measurement or calculation you want to check.
These five archives group the public data by topic. Each includes a README, a manifest and a name map. The accompanying Supplementary Data are organised separately by figure, table and note in `Index.csv`.
The [reproduction guide](../../docs/paper_reproduction.md) links the paper's figures and tables to the underlying records.

| Archive | Contents | Where to start |
|---|---|---|
| [Data1.zip](Data1.zip) | Electrochemical endpoints, scoring and sensitivity | Figs. 3–4 and Tables S8–S11. Use `conditions.csv` for individual concentrations and `scores.csv` for concentration medians. |
| [Data2.zip](Data2.zip) | DFT settings, redox and bond data, optimised coordinates | Fig. 6, Figs. S27–S29 and S38, Tables S14–S15 and S31. |
| [Data3.zip](Data3.zip) | Molecular dynamics settings, coordination, radial distributions and enrichment | Fig. 6, Figs. S30–S35 and Tables S16–S17. |
| [Data4.zip](Data4.zip) | Prompts, model judgements, nomination pools, rankings and rationales | Figs. 3 and 6, Figs. S26 and S35–S38, Tables S18–S30. The rationale excerpts for Table S29 are in `C3/selected_anhydride_rationales.csv`. |
| [SourceData_Figure5.zip](SourceData_Figure5.zip) | SEM source metadata, XPS spectra, XRD profiles, pouch-cell measurements and literature comparison | Fig. 5a–g, Figs. S24–S25 and Tables S12–S13. Start with `index.csv`. |

## Reading the data

- [Published names](../naming_map.csv) link the identifiers in the paper to those in the archived inputs. File names retain the original identifiers.
- For the four-endpoint composite score, use the median at each endpoint across concentrations. For correlations, use the mean change in Coulombic efficiency and the medians of the other endpoints (Supplementary Note 12).
- The Li‖Li polarisation step was 0.4 mA cm⁻². Historical model inputs use the earlier 0.5 label. See `PROTOCOL_ERRATUM.md` and `current_protocol/polarization_steps.csv` in Data4.
- For Fig. 5g, use `fig5g_14Ah_charge_discharge.csv`. The 0.1C discharge curves correspond to cycle 3 for F027 and cycle 4 for P031 in the Fig. S24 cycling file, `si_large_pouch_cycles.csv`.
- For Fig. S25 and Table S13, `pouch_benchmark.csv` lists both formulations and 18 literature records from 13 references, including test conditions and source locations.
- The corresponding authors can provide underlying electrochemical and characterisation data, optimised structures, simulation outputs and detailed model responses on reasonable request.

## Archived figure names

| Files in Data4 under `figure_data/` | Figure in the paper |
|---|---|
| `S19_E1_*` and `S20_E2_*` | S26 |
| `S33_plotted_values.csv` | S35 and S37 |
| `S31_E4_*` | S36a–f |
| `S32_E5_*` and `S32_source.csv` | S36g |
| `S34_E7_*` | S38a,b |

The `candidate_check/S35_*` files in Data2 contain the DFT comparison for Fig. S38c.

## Verification

Run `sha256sum -c SHA256SUMS` in this directory to verify all five downloads.
Each `manifest.json` lists the size and SHA-256 of the files inside its archive.
In Data4, `analysis/` and `experiment/` identify original source locations relative to the authors' analysis and experimental directories.
Provenance hashes refer to the original records. The manifest covers the public copies.
