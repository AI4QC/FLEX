# MD numerical evidence

The 28 systems comprise one base-electrolyte reference and nine additives at
three target loadings (1, 3, 5 wt%). Each additive/loading has one seed.
`systems.csv` records production and analysis durations, actual compositions,
mass fractions, temperatures, forcefield, charge model and sampling intervals.

`rdf_curves.csv` reports RDF curves using the atom/site definitions in
`site_definitions.csv`. The O/N donor metric uses the union of donor molecules;
solvent oxygen metrics include all O atoms. `first_shell.csv` distinguishes
molecule and atom coordination quantities. `enrichment.csv` uses bulk neutral
mole-fraction normalization and includes cutoff and time-window diagnostics.
`time_blocks.csv` describes correlated time-series blocks within each seed.
Temporal variation and single-seed results describe sampling within each run;
independent-seed replicate uncertainty requires independent trajectories.

Enrichment categories are <=0.5 depleted, >=1.5 enriched, otherwise intermediate.
These broad categories describe bulk coordination. Relative depletion can
coexist with Li+ contact; electrode localization requires interface measurements.

`forcefield_sources.csv` records parameter sources and commits.
`ion_parameters.csv` records ionic charge scaling separately from neutral RESP
charges. Source hashes accompany the simulation tables.
