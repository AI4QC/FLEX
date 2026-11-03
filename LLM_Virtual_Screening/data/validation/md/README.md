# MD numerical evidence

The 28 systems comprise one base-electrolyte reference and nine additives at
three target loadings (1, 3, 5 wt%). Each additive/loading has one seed. Production
and analysis durations, actual compositions, actual mass fractions, temperatures,
forcefield, charge model and sampling intervals are preserved in systems.csv.
Do not interpret temporal blocks as independent replicate uncertainty.

RDF curves report their original atom/site definitions. site_definitions.csv
explicitly distinguishes the existing O/N donor molecule union and solvent all-O
metrics from a carbonyl-only interpretation. first_shell.csv keeps molecule and
atom coordination quantities separate. enrichment.csv preserves the bulk neutral
mole-fraction normalization and cutoff/time-window diagnostics. time_blocks.csv
contains descriptive, correlated time-series blocks, not confidence intervals.
Single-seed enrichment supports coarse categories, not exact performance ranking;
relative depletion does not mean absence of Li+ contact or electrode localization.
The accepted enrichment interpretation is <=0.5 depleted, >=1.5 enriched, otherwise
intermediate. Parent data retain original limitation strings and source hashes.

forcefield_sources.csv binds the original parameter sources/commits; ion_parameters.csv
records the executed ionic charge scaling separately from neutral RESP charges.
No parameter download, trajectory regeneration or physical revalidation occurred.
