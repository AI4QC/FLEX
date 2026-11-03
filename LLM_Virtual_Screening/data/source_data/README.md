# Main-figure Source Data

`SourceData_Figure2.xlsx`, `SourceData_Figure3.xlsx`, `SourceData_Figure4.xlsx`
and `SourceData_Figure6.xlsx` contain 24 panel worksheets. Schematic panels
contain descriptive metadata.

`panels/` contains flat source tables with English headers. The XLSX builder
reads these CSVs and `workbook_spec.json`. Source identifiers, SHA-256 hashes
and definitions accompany the worksheet tables. Stored numeric values retain
source precision; number formatting controls the display.

Figure 2e contains 15 direct metric values across three representations.
Overall score: equal-weight mean of the five min–max-normalised direct metrics (Fig. 2 legend).
The worksheet includes normalization and overall-score formulas.
Figure 3d averages equal-weight Expert1 and Expert2 evaluations over five
matched blocks. Missing observations remain empty.

Source identifiers of the form `author_retained:<SHA256>` identify source
files retained by the authors and available on request. The full SHA-256 and
file size are recorded in `manifest.json` and `workbook_spec.json`.

See [the panel/source map and rebuild instructions](../../../docs/source_data.md)
and [the experimental data guide](../experimental/README.md).
