# Main-figure Source Data

`SourceData_Figure2.xlsx`, `SourceData_Figure3.xlsx`, `SourceData_Figure4.xlsx`
and `SourceData_Figure6.xlsx` contain 24 panel worksheets. Schematic panels have
descriptive metadata. Figure 5 and SI workbooks are excluded.

`panels/` preserves the flat source tables with English headers. The XLSX builder
reads these CSVs and `workbook_spec.json` directly. Source inputs, source hashes
and definitions are recorded beside each worksheet's tables. Stored numeric
values retain source precision; display formatting is separate.

Figure 2e's original overall-score table is unavailable. Its marked formulas
reconstruct the caption-defined comparison from 15 direct metric inputs.
Figure 3d uses the authors' confirmed evaluator labels Expert1 and Expert2;
existing rating values and equal weighting are unchanged. Missing observations
are not invented.

See [the panel/source map and rebuild instructions](../../../docs/source_data.md)
and [the experimental data guide](../experimental/README.md). `manifest.json`
records original input and flat-export hashes; `workbook_qa.json` records XLSX
hashes/ranges, and `verification.json` records saved-file and trace checks.
