# FLEX Source Data

The four workbooks contain 19 worksheets for the panels in Figs. 2, 3, 4
and 6. Schematic panels contain descriptive metadata. The source data for
Supplementary Fig. 9 are provided as a separate CSV.

`panels/` contains flat source tables with English headers. The XLSX builder
reads these CSVs and `workbook_spec.json`. Source identifiers, SHA-256 hashes
and definitions accompany the worksheet tables. Number formatting controls
how stored numeric values are displayed. Published names and original file
identifiers are linked in [naming_map.csv](../../../data/naming_map.csv).

Fig. 2b lists five direct metrics for each of the three representations.
Each representation score is the equal-weight mean of its five
min–max-normalised metrics, with largest-cluster fraction reversed.
For the two-dimensional UMAP projections used for trustworthiness (Supplementary Table S1),
values at k = 15 are averaged over three seeds.
The worksheet gives the plotted UMAP coordinates and cluster labels for all
three representations. The SMILES Transformer coordinates also supply the
stage-0 inset in Fig. 2c.

Fig. 3d reports expert testing priority for the two review pools.
The 24 plotted means for Fig. S9 are in
[S09_explanation_ratings.csv](supplementary/S09_explanation_ratings.csv),
with exact means and individual ratings in Table S6. Fig. 4e contains the
108 normalised concentration-specific observations, their scaling anchors
and the composite scores. Source data for the interfacial characterisation
and pouch-cell tests (Fig. 5) are available in
[SourceData_Figure5.zip](../../../data/paper/SourceData_Figure5.zip), including the 14 Ah curves (Fig. 5g), cycling data (Fig. S24) and literature comparison (Fig. S25 and Table S13).

Source identifiers of the form `author_retained:<SHA256>` link to file
records in `manifest.json` and `workbook_spec.json`. These identify
repository inputs where available and give SHA-256 and byte counts for
author-retained inputs.

See [the panel/source map and rebuild instructions](../../../docs/source_data.md)
and [the experimental data guide](../experimental/README.md).
