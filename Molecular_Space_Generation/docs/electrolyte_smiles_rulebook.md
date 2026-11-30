# Electrolyte SMILES Rulebook

## Global Rules
- Return only neutral, single-component, closed-shell molecules that RDKit can parse and sanitize.
- Stay near the current electrolyte seed space; do not free-drift into unrelated chemistry.
- Do not output salts, metals, radicals, isotopic labels, wildcard atoms, placeholders, or multi-fragment molecules.
- Do not use chemistry shorthand such as CF3, CF2H, Et, Ph, SiMe3, FCH2, or F2C. Output full valid SMILES only.
- Avoid copying seed molecules unchanged.
- Return a strict JSON array with fixed keys: source_seed_ids, target_strategy, target_cluster, new_smiles, design_rationale.
- Keep design_rationale short and chemistry-focused.

## Strategy Rules
### Strategy A - conservative_expansion
- Target clusters: 2, 7, 9
- Allowed edits: single_site_fluorination_shift, chain_length_tuning, branching_switch, ring_substituent_tuning
- Forbidden boundaries: salt_like_disconnection, polymer_repeat_unit, multi_fragment_output
- Cluster 2
  size=50, dominant_families=other:33; sulfoxide:9; ether:4
  dominant_roles=additive:30; solvent:17; co-solvent:8
  representatives=mol_0595 `CO[Si](C)(OC)C(F)(F)F`; mol_0633 `CO[Si](C)(CC(F)(F)F)OC`; mol_0614 `C[Si](C)(C)OC(=O)C(F)(F)F`
- Cluster 7
  size=49, dominant_families=ether:47; acetal:2
  dominant_roles=solvent:38; co-solvent:30; diluent:27
  representatives=mol_0563 `FC(F)(F)COCC(F)(F)F`; mol_0702 `FC(F)C(F)OCC(F)(F)F`; mol_0697 `FC(F)COC(F)(F)C(F)F`
- Cluster 9
  size=58, dominant_families=ether:24; other:20; ester:5
  dominant_roles=solvent:44; co-solvent:12; other:9
  representatives=mol_0203 `OCCF`; mol_0730 `COCC(F)F`; mol_0167 `CCOC(F)F`

### Strategy B - bridge_expansion
- Target clusters: 4, 6
- Allowed edits: ether_bridge_recombination, ester_carboxylate_grafting, carbonate_bridge_design, dual_seed_fragment_stitching
- Forbidden boundaries: high_charge_bridge, reactive_acyl_halide, multi_fragment_output
- Cluster 4
  size=135, dominant_families=ester:50; carbonate:34; other:24
  dominant_roles=solvent:89; additive:47; co-solvent:42
  representatives=mol_0334 `CCOC(=O)C(F)(F)F`; mol_0437 `COC(=O)CC(F)(F)F`; mol_0147 `CC(=O)OCC(F)(F)F`
- Cluster 6
  size=44, dominant_families=ether:38; acetal:6
  dominant_roles=co-solvent:29; solvent:28; diluent:9
  representatives=mol_0619 `FC(F)C(F)OC(F)(F)C(F)C(F)F`; mol_0707 `FC(F)C(F)OC(C(F)F)C(F)(F)F`; mol_0754 `FC(F)(F)COCC(F)(F)C(F)(F)F`

### Strategy C - frontier_exploration
- Target clusters: 1, 3, 5, 8
- Allowed edits: specialist_additive_scaffold_shift, high_fluorination_variation, heteroatom_motif_exploration, larger_fragment_replacement
- Forbidden boundaries: noise_cluster_copying, polymer_repeat_unit, multi_fragment_output
- Cluster 1
  size=43, dominant_families=phosphate:23; other:14; phosphite:6
  dominant_roles=additive:33; solvent:14; co-solvent:10
  representatives=mol_0815 `O=P(O)(OCC(F)(F)F)OCC(F)(F)F`; mol_0778 `COP(=O)(OCC(F)(F)F)OCC(F)(F)F`; mol_0263 `CP(=O)(OCC(F)(F)F)OCC(F)(F)F`
- Cluster 3
  size=86, dominant_families=ester:25; ether:16; carbonate:15
  dominant_roles=solvent:53; additive:29; co-solvent:21
  representatives=mol_0608 `O=C1OCC(C(F)(F)F)O1`; mol_0280 `O=C1COC(C(F)(F)F)O1`; mol_0356 `O=C1OC(F)C(F)C(F)O1`
- Cluster 5
  size=89, dominant_families=other:79; nitrile:10
  dominant_roles=solvent:37; co-solvent:36; additive:25
  representatives=mol_0022 `FC(C(F)(F)F)C(F)(F)F`; mol_0395 `FC(F)C(F)(F)C(F)(F)F`; mol_0480 `FC(F)(F)C(F)(F)C(F)(F)F`
- Cluster 8
  size=110, dominant_families=ether:80; other:22; acetal:7
  dominant_roles=solvent:63; co-solvent:53; additive:19
  representatives=mol_0037 `COC(C(F)F)C(F)(F)F`; mol_0687 `COCC(F)(F)C(F)(F)F`; mol_0603 `CC(F)(F)OCC(F)C(F)F`

## Output Schema
- JSON array with fixed keys: `source_seed_ids`, `target_strategy`, `target_cluster`, `new_smiles`, `design_rationale`.
