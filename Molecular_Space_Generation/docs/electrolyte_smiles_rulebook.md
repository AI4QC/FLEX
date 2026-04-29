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
  size=75, dominant_families=ester:22; other:16; carbonate:13
  dominant_roles=solvent:43; additive:26; co-solvent:18
  representatives=mol_0151 O=C1OC(F)C(F)C(F)O1; mol_0552 CC1OCOC1C(F)(F)F; mol_0538 O=C1CC(F)OC(F)O1
- Cluster 7
  size=90, dominant_families=other:47; ether:33; nitrile:8
  dominant_roles=solvent:46; co-solvent:45; additive:19
  representatives=mol_0171 COC(F)(F)C(F)(F)F; mol_0232 FC(F)CC(F)(F)F; mol_0299 COC(F)(F)C(F)F
- Cluster 9
  size=66, dominant_families=ether:55; other:8; acetal:3
  dominant_roles=solvent:46; co-solvent:34; diluent:11
  representatives=mol_0020 CC(F)(F)C(F)(F)OC(F)F; mol_0211 COC(C(F)(F)F)C(F)(F)F; mol_0595 COC(F)C(F)(F)C(F)(F)F

### Strategy B - bridge_expansion
- Target clusters: 4, 6
- Allowed edits: ether_bridge_recombination, ester_carboxylate_grafting, carbonate_bridge_design, dual_seed_fragment_stitching
- Forbidden boundaries: high_charge_bridge, reactive_acyl_halide, multi_fragment_output
- Cluster 4
  size=47, dominant_families=other:18; ether:17; ester:5
  dominant_roles=solvent:40; co-solvent:13; other:6
  representatives=mol_0651 OCCF; mol_0155 CCOC(F)CF; mol_0212 OCC(F)F
- Cluster 6
  size=64, dominant_families=ester:28; carbonate:16; sulfone:11
  dominant_roles=solvent:41; additive:24; co-solvent:24
  representatives=mol_0286 CCOC(=O)C(F)(F)F; mol_0404 COC(=O)CC(F)(F)F; mol_0036 CC(=O)OCC(F)(F)F

### Strategy C - frontier_exploration
- Target clusters: 1, 3, 5, 8
- Allowed edits: specialist_additive_scaffold_shift, high_fluorination_variation, heteroatom_motif_exploration, larger_fragment_replacement
- Forbidden boundaries: noise_cluster_copying, polymer_repeat_unit, multi_fragment_output
- Cluster 1
  size=27, dominant_families=other:24; ether:3
  dominant_roles=additive:19; solvent:11; co-solvent:3
  representatives=mol_0674 FC(F)(F)C1COP(OCC(F)(F)C(F)(F)F)O1; mol_0043 O=P(OCC(F)(F)F)(OCC(F)(F)F)OCC(F)(F)F; mol_0263 FC(F)(F)COP(OCC(F)(F)F)OCC(F)(F)F
- Cluster 3
  size=47, dominant_families=sulfone:24; sulfoxide:12; other:11
  dominant_roles=additive:26; solvent:21; co-solvent:7
  representatives=mol_0255 O=S(=O)(NS(=O)(=O)C(F)(F)C(F)F)C(F)(F)F; mol_0305 O=S(=O)(C(F)F)N(C(F)(F)F)S(=O)(=O)C(F)(F)F; mol_0429 CN(C)S(=O)(=O)C(F)(F)F
- Cluster 5
  size=26, dominant_families=ester:13; ether:5; carbonate:4
  dominant_roles=solvent:16; co-solvent:8; additive:7
  representatives=mol_0032 CCOC(=O)C(F)(F)C(F)(F)F; mol_0031 COC(=O)C(F)(F)C(F)(F)F; mol_0140 COC(=O)OC(F)(F)C(C)(F)F
- Cluster 8
  size=53, dominant_families=other:29; ether:18; ester:5
  dominant_roles=co-solvent:22; solvent:17; additive:16
  representatives=mol_0621 FC(F)(F)CC(F)(F)C(F)(F)OC(F)(F)C(F)(F)CC(F)(F)F; mol_0368 OCC(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)F; mol_0616 CC(F)(F)C(F)(F)OC(F)(F)C(F)(F)C(F)(F)C(F)(F)F

## Output Schema
- JSON array with fixed keys: `source_seed_ids`, `target_strategy`, `target_cluster`, `new_smiles`, `design_rationale`.
