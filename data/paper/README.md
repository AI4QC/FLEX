# FLEX paper data

Download the archive for the measurement or calculation you want to check.
Each archive includes a README, a file manifest and a name map.
The [reproduction guide](../../docs/paper_reproduction.md) links the paper's figures and tables to the underlying records.

| Archive | Contents | Where to start |
|---|---|---|
| [Data1.zip](Data1.zip) | Electrochemical endpoints, scoring and sensitivity | Figs. 3–4 and Tables S8–S11. Use `conditions.csv` for individual concentrations and `scores.csv` for concentration medians. |
| [Data2.zip](Data2.zip) | DFT settings, redox and bond data, optimised coordinates | Fig. 6, Figs. S26–S28 and S37, Tables S13–S14 and S30. |
| [Data3.zip](Data3.zip) | Molecular dynamics settings, coordination, radial distributions and enrichment | Fig. 6, Figs. S29–S34 and Tables S15–S16. |
| [Data4.zip](Data4.zip) | Prompts, model judgements, nomination pools, rankings and rationales | Figs. 3 and 6, Figs. S25 and S34–S37, Tables S17–S29. The rationale excerpts for Table S28 are in `C3/selected_anhydride_rationales.csv`. |
| [SourceData_Figure5.zip](SourceData_Figure5.zip) | SEM source metadata, XPS spectra, XRD profiles and pouch-cell measurements | Fig. 5a–g, Fig. S24 and Table S12. Start with `index.csv`. |

## Reading the data

- [Published names](../naming_map.csv) link the identifiers in the paper to those in the archived inputs. File names retain the original identifiers.
- For the four-endpoint composite score, use the median at each endpoint across concentrations. For correlations, use the mean change in Coulombic efficiency and the medians of the other endpoints (Supplementary Note 12).
- The Li‖Li polarisation step was 0.4 mA cm⁻². Historical model inputs use the earlier 0.5 label. See `PROTOCOL_ERRATUM.md` and `current_protocol/polarization_steps.csv` in Data4.
- For Fig. 5g, use `fig5g_14Ah_charge_discharge.csv`. The 0.1C discharge curves correspond to cycle 3 for F027 and cycle 4 for P031 in the Fig. S24 cycling file, `si_large_pouch_cycles.csv`.
- The corresponding authors can provide original electrochemical workbooks and SEM images on reasonable request.

## Archived figure names

| Files in Data4 under `figure_data/` | Figure in the paper |
|---|---|
| `S19_E1_*` and `S20_E2_*` | S25 |
| `S33_plotted_values.csv` | S34 and S36 |
| `S31_E4_*` | S35a–f |
| `S32_E5_*` and `S32_source.csv` | S35g |
| `S34_E7_*` | S37a,b |

The `candidate_check/S35_*` files in Data2 contain the DFT comparison for Fig. S37c.

## Verification

Run `sha256sum -c SHA256SUMS` in this directory to verify all five downloads.
Each `manifest.json` lists the size and SHA-256 of the files inside its archive.
In Data4, `analysis/` and `experiment/` identify original source locations relative to the authors' analysis and experimental directories.
Provenance hashes refer to the original records. The manifest covers the public copies.
