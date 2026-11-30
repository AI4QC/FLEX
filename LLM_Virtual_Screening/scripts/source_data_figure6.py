"""Prepare source tables for the current Figure 6 from accepted evidence and artwork."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd


ENDPOINTS = {
    "anode_CE": ("CE", "delta_ce_pp", "mean", 1, "mean_delta_ce_pp"),
    "full_cell_retention": ("R80", "retention80_pct", "median", 1, "median_R80_pct"),
    "float49": ("Float", "float49_uA", "median", -1, "negative_median_floating_current_uA"),
    "polar05": ("Polar.", "polarisation_step4_mV", "median", -1, "negative_median_polarisation_step4_mV"),
}
FEATURES = {
    "committee": ("Blind consensus", None, 1),
    "lumo_ev": ("−LUMO", "lumo_ev", -1),
    "homo_ev": ("−HOMO", "homo_ev", -1),
    "delta_E_red_V": ("ΔEred (Li⁺)", "delta_E_red_V", 1),
    "net_defluorination_V": ("Edefl", "net_defluorination_V", 1),
    "delta_E_ox_V": ("ΔEox", "delta_E_ox_V", 1),
    "MD_enrichment": ("MD enrich.", "MD_enrichment", 1),
}
SHOWN_CORRELATIONS = [
    [0.69, 0.69, 0.55, 0.46],
    [0.18, 0.22, 0.48, 0.05],
    [0.57, 0.77, 0.80, 0.50],
    [0.60, 0.15, 0.03, -0.27],
    [0.65, 0.38, 0.39, 0.27],
    [0.62, 0.63, 0.68, 0.45],
    [-0.37, 0.13, -0.20, 0.10],
]
CONCENTRATIONS = (1, 3, 5)
CE_THRESHOLD_PP = 0.5
REDUCTION_WINDOW_V = 1.5
OXIDATION_WINDOW_V = -0.2


def _csv(archive, member):
    with archive.open(member) as stream:
        return pd.read_csv(stream, float_precision="round_trip")


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _spearman(x, y):
    return x.rank(method="average").corr(y.rank(method="average"))


def _conditions(archive, pairs):
    conditions = _csv(archive, "conditions.csv").query("candidate != 'BE'")
    conditions = conditions.set_index(["candidate", "concentration"], verify_integrity=True)
    assert set(conditions.index) == {
        (candidate, concentration) for candidate in pairs.index for concentration in CONCENTRATIONS
    }
    endpoint_inputs = pd.DataFrame(index=pairs.index)
    for axis, (_, field, aggregation, sign, column) in ENDPOINTS.items():
        by_concentration = conditions[field].unstack().loc[pairs.index, list(CONCENTRATIONS)]
        np.testing.assert_allclose(
            by_concentration, pairs[[f"{axis}_{level}wt" for level in CONCENTRATIONS]], rtol=0, atol=1e-12
        )
        aggregate = by_concentration.agg(aggregation, axis=1)
        np.testing.assert_allclose(aggregate, pairs[f"{axis}_aggregate"], rtol=0, atol=1e-12)
        endpoint_inputs[column] = sign * aggregate
    return conditions, endpoint_inputs


def _panel_c(pairs, endpoints, data4):
    heat = _csv(data4, "C3/F6_heatmap.csv").set_index(["feature", "endpoint"], verify_integrity=True)
    blind = _csv(data4, "A/A2_cells.csv").query("role == 'committee' and kind == 'ordinal'")
    assert len(blind) == 36 and blind.valid.all()
    blind = blind.set_index(["axis", "id"], verify_integrity=True)
    points = pairs[["molecule", "candidate_id", "blind_id"]].join(endpoints)
    for _, (_, feature, sign) in FEATURES.items():
        if feature is not None:
            points[f"oriented_{feature}"] = sign * pairs[feature]

    for axis, (_, _, _, _, endpoint) in ENDPOINTS.items():
        predictions = blind.loc[axis].reindex(pairs.blind_id)
        np.testing.assert_allclose(
            pd.to_numeric(predictions.actual), endpoints[endpoint], rtol=0, atol=1e-12
        )
        points[f"blind_consensus_score_for_{endpoint}"] = pd.to_numeric(predictions.prediction).to_numpy()

    records = []
    for row, (feature_key, (label, feature, _)) in enumerate(FEATURES.items(), start=1):
        for col, (axis, (endpoint_label, _, _, _, endpoint)) in enumerate(ENDPOINTS.items(), start=1):
            source = heat.loc[(feature_key, axis)]
            if feature is None:
                feature_column = f"blind_consensus_score_for_{endpoint}"
            else:
                feature_column = f"oriented_{feature}"
            rho = _spearman(points[feature_column], points[endpoint])
            shown = SHOWN_CORRELATIONS[row - 1][col - 1]
            assert source.n == 9 and np.isclose(rho, source.rho, rtol=0, atol=1e-12)
            assert round(source.rho, 2) == shown
            assert _sha256(data4.read(source.source)) == source.source_sha256
            records.append({
                "row_order": row,
                "column_order": col,
                "descriptor": label,
                "endpoint": endpoint_label,
                "rho": source.rho,
                "rho_as_displayed": shown,
                "n": int(source.n),
                "descriptor_input_column": feature_column,
                "endpoint_input_column": endpoint,
                "Supplementary_Data_4_member": source.source,
                "source_sha256": source.source_sha256,
            })
    return pd.DataFrame(records), points.reset_index()


def _panel_d(data4, pairs, space, density_ids, public_checks, naming):
    checks = _csv(data4, "C3/molecule_checks.csv")
    pd.testing.assert_frame_equal(checks[public_checks.columns], public_checks)
    nominations = checks.query("pool == 'primary'").copy()
    ranks = _csv(data4, "C3/rankings.csv").query("ranking == 'primary_S_Top20'")
    spec = json.loads(data4.read("C3/analysis_spec.json"))
    tested = pd.DataFrame(spec["analysis_population"]["known_tested_identities"]).set_index("feedback_record_id")
    assert tested.reindex(pairs.index).candidate_id.eq(pairs.candidate_id).all()
    assert tested.reindex(pairs.index).reference_smiles.eq(pairs.SMILES).all()
    assert ranks.groupby(["version", "model"]).size().eq(20).all()

    # The accepted identity rule removes tested candidate IDs and their literal-SMILES aliases.
    retained = ranks[~(ranks.candidate_id.isin(tested.candidate_id) | ranks.smiles.isin(tested.reference_smiles))]
    union = retained.groupby(["version", "candidate_id"]).agg(
        original_smiles=("smiles", "first"), supporting_member_count=("model", "nunique")
    )
    nominations_by_key = nominations.set_index(["version", "candidate_id"], verify_integrity=True)
    pd.testing.assert_frame_equal(
        nominations_by_key[["original_smiles", "supporting_member_count"]].sort_index(), union.sort_index()
    )
    nominations = nominations.merge(space, on="candidate_id", how="left", validate="many_to_one")
    assert nominations[["UMAP_1", "UMAP_2"]].notna().all().all()
    nominations = nominations.rename(columns={"version": "original_prompt"})
    published_candidates = nominations.candidate_id.map(lambda value: naming("candidate", value))
    if "published_name" in nominations:
        assert published_candidates.eq(nominations.published_name).all()
    nominations = nominations.drop(
        columns=["pool", "cluster_label", "published_name", "original_id", "version_published_name"],
        errors="ignore",
    )
    nominations.insert(0, "published_name", published_candidates)
    nominations.insert(1, "original_id", nominations.candidate_id)
    nominations.insert(0, "prompt", nominations.original_prompt.map(lambda name: naming("prompt", name)))
    assert nominations[["alpha_F_carbonyl", "cyclic_anhydride"]].notna().all().all()

    summary = nominations.groupby(["prompt", "original_prompt"], sort=False).agg(
        untested_nominations=("candidate_id", "size"),
        alpha_F_carbonyl_count=("alpha_F_carbonyl", "sum"),
        cyclic_anhydride_count=("cyclic_anhydride", "sum"),
    ).reset_index()
    assert summary.iloc[:, 1:].values.tolist() == [["P4", 67, 14, 5], ["P5", 60, 29, 5]]
    summary["alpha_F_carbonyl_share"] = summary.alpha_F_carbonyl_count / summary.untested_nominations
    summary["cyclic_anhydride_share"] = summary.cyclic_anhydride_count / summary.untested_nominations
    declared = _csv(data4, "C3/composition.csv").query(
        "ranking == 'primary' and population == 'untested_composition' and group == 'union'"
    ).set_index("version")
    for observed, published in (
        ("untested_nominations", "total"),
        ("alpha_F_carbonyl_count", "alpha_fluorinated_carbonyl_positive"),
        ("cyclic_anhydride_count", "cyclic_anhydride_positive"),
    ):
        assert summary.set_index("original_prompt")[observed].eq(declared[published]).all()

    density = density_ids.merge(space, on="candidate_id", how="left", validate="one_to_one")
    assert len(density) == 21131 and density[["UMAP_1", "UMAP_2"]].notna().all().all()
    return nominations, summary, density


def _spin_provenance(work, ppt, pairs, bonds, read):
    dft = work / "si/calculation/dft"
    audit_path = work / "proposal_20261128/listed_edits/branch_e/audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    grid_manifest_path = dft / "grid_sources.csv"
    grids = read(grid_manifest_path).set_index(["task", "kind"], verify_integrity=True)
    render_manifest_path = dft / "native/vmd_manifest.json"
    renders = {row["image"]: row for row in json.loads(render_manifest_path.read_text(encoding="utf-8"))}
    sources = [ppt, audit_path, grid_manifest_path, render_manifest_path]
    rows = []
    with ZipFile(ppt) as deck:
        for original_id, route in (("R2-012", "CE"), ("B031", "CE + R80")):
            pair = pairs.loc[original_id]
            evidence = audit["sources"][pair.molecule]
            image = work / Path(evidence["source"].replace("\\", "/"))
            media_name = f"ppt/media/f6e_{pair.molecule.lower()}_spin_scf.png"
            grid = grids.loc[(f"{original_id}__li_complex_radical", "Spin=SCF")]
            render = renders[image.name]
            cube = dft / "grids" / grid.cube_file
            assert cube.name == render["source"]
            assert _sha256(image.read_bytes()) == evidence["source_sha256"]
            assert _sha256(deck.read(media_name)) == evidence["embedded_png_sha256"]
            assert _sha256(cube.read_bytes()) == render["source_sha256"]
            assert _sha256(gzip.decompress(cube.read_bytes())) == grid.cube_uncompressed_sha256
            before, after = bonds.loc[original_id].reindex(["li_plus_complex", "li_complex_radical"]).length_A
            np.testing.assert_allclose([before, after], evidence["C–F_bond_length_before_after_A"], rtol=0, atol=1e-12)
            sources.extend([image, cube])
            crop = evidence["crop_pixels"]
            rows.append({
                "molecule": pair.molecule,
                "original_id": original_id,
                "candidate_id": pair.candidate_id,
                "route": route,
                "state": "One-electron-reduced Li⁺ complex",
                "C_F_length_before_A": before,
                "C_F_length_after_A": after,
                "C_F_cleaved": pair.first_electron_cleavage == "C-F",
                "isosurface_abs_e_per_bohr3": render["isovalue"],
                "grid_software": grid.software,
                "wavefunction_fchk_sha256": grid.fchk_sha256,
                "grid_filename": cube.name,
                "grid_gzip_sha256": render["source_sha256"],
                "grid_uncompressed_sha256": grid.cube_uncompressed_sha256,
                "render_filename": image.name,
                "render_sha256": evidence["source_sha256"],
                "crop_left_px": crop[0],
                "crop_top_px": crop[1],
                "crop_right_px": crop[2],
                "crop_bottom_px": crop[3],
                "cropped_render_sha256": evidence["embedded_png_sha256"],
                "renderer": "VMD 1.9.3 / TachyonInternal",
                "availability": "Author-retained grid and render. See Fig. 6e for the plotted images and contact the corresponding author for the original assets.",
            })
    return pd.DataFrame(rows), sources, audit["concentrations_with_delta_ce_gt_0.5_pp"]


def prepare_figure6(fig, canon, manuscript, base, panel, section, read, naming):
    """Register the five current panel sheets via the shared source-data builder."""
    work = fig / "work/F6"
    pdf = manuscript / "figures/main/Figure6.pdf"
    ppt = fig / "work/review_icons_20261129/F6/Figure6.pptx"
    results = manuscript / "sections/3_Results.tex"
    data1_path, data2_path, data3_path, data4_path = [
        manuscript / f"data/SI/Data{number}.zip" for number in range(1, 5)
    ]
    df = pd.DataFrame([{
        "content_type": "Schematic",
        "description": "Five voting models and a non-voting chair locked blind predictions for nine additives, reviewed electrochemical, DFT and MD evidence, then rescreened with retained rules.",
        "input_prompt": naming("prompt", "P4"),
        "original_input_prompt": "P4",
        "rescreen_prompt": naming("prompt", "P5"),
        "original_rescreen_prompt": "P5",
    }])
    panel(6, "a", "Mechanism analysis and rescreening", [
        section("F6_a_schematic", df, [pdf, ppt, results], "Workflow schematic.")
    ])

    mapping_path = fig / "work/F4/proposal_20261128/F4_label_mapping.csv"
    mapping = read(mapping_path).sort_values("order").set_index("source_id", verify_integrity=True)
    with ZipFile(data1_path) as data1, ZipFile(data2_path) as data2,             ZipFile(data3_path) as data3, ZipFile(data4_path) as data4:
        pairs = _csv(data4, "C3/F6_evidence_pairs.csv").set_index("molecule", verify_integrity=True)
        assert len(mapping) == len(pairs) == 9 and set(mapping.index) == set(pairs.index)
        pairs = pairs.loc[mapping.index].rename_axis("original_id")
        pairs.insert(0, "molecule", [naming("candidate", value) for value in pairs.index])
        assert pairs.molecule.eq(mapping.display_id).all()
        identity = pairs[["molecule", "candidate_id", "SMILES"]]

        redox = _csv(data2, "redox.csv").set_index("label", verify_integrity=True)
        bonds = _csv(data2, "first_electron_bonds.csv").set_index(["label", "state"], verify_integrity=True)
        cleavage = bonds.xs("li_complex_radical", level="state").loc[
            lambda rows: rows.interpretation == "coupled-cleavage", "atomic_numbers"
        ].map({"6-9": "C-F", "16-8": "S-O"})
        assert pairs.first_electron_cleavage.eq(cleavage.reindex(pairs.index, fill_value="none")).all()
        md = _csv(data3, "first_shell.csv").query("target_wt_percent == 3").set_index("label", verify_integrity=True)
        assert set(md.index) == set(pairs.index)
        dft_columns = ["E_red_free_V", "E_red_Li_complex_V", "E_ox_free_V"]
        dft_source = identity.join(mapping[["order", "group"]]).join(redox[dft_columns + ["complex_reduction_state"]])
        dft_source["E_red_Li_coordination_shift_V"] = dft_source.E_red_Li_complex_V - dft_source.E_red_free_V
        dft_source["first_electron_cleavage"] = pairs.first_electron_cleavage
        reference = redox.loc[["EC"], dft_columns].rename_axis("reference_molecule").reset_index()
        md_source = identity.drop(columns="SMILES").join(md[["target_wt_percent", "system", "additive_molecule_CN"]])
        md_source = md_source.rename(columns={"system": "original_system_id"})
        md_source["system"] = md_source.molecule + md_source.original_system_id.str.extract(r"(_seed\d+)$")[0]
        md_source["additive_molecules_per_100_Li_shells"] = 100 * md_source.additive_molecule_CN
        assert md_source.additive_molecules_per_100_Li_shells.round(1).tolist() == [0.7, 0.7, 0.9, 0.2, 1.8, 2.6, 7.6, 4.6, 0.3]
        assert round(reference.E_red_Li_complex_V.iloc[0], 3) == 0.591
        assert round(dft_source.loc["R2-062", "E_red_free_V"], 3) == -0.022

        panel(6, "b", "Reduction, first-electron cleavage and Li⁺ shell population", [
            section("F6_b_DFT_reduction", dft_source.drop(columns="E_ox_free_V").reset_index(),
                    [data2_path, data4_path, mapping_path, pdf, ppt],
                    "Reduction potentials in V vs Li/Li⁺. The coordination shift is the Li⁺-coordinated potential minus the free potential. Cleavage describes the optimized one-electron-reduced Li⁺ complex."),
            section("F6_b_EC_reference", reference.drop(columns="E_ox_free_V"), [data2_path, pdf],
                    "The dotted line uses the Li⁺-coordinated EC potential, rounded to 0.591 V in the figure."),
            section("F6_b_MD_shell_counts", md_source.reset_index(), [data3_path, data4_path, mapping_path, pdf],
                    "Mean distinct additive molecules per 100 Li⁺ first solvation shells at nominal 3 wt%. The plotted value is 100 times the additive molecular coordination number."),
        ])

        conditions, endpoints = _conditions(data1, pairs)
        correl, correl_inputs = _panel_c(pairs, endpoints, data4)
        assert round(_spearman(dft_source.E_red_free_V, endpoints.mean_delta_ce_pp), 2) == 0.35
        panel(6, "c", "Spearman correlations with electrochemical endpoints", [
            section("F6_c_correlations", correl, [data1_path, data4_path, pdf],
                    "All 28 coefficients across nine additives. The plotted values are rounded to two decimal places. Polarisation is at the 0.4 mA cm⁻² fourth current step."),
            section("F6_c_paired_inputs", correl_inputs, [data1_path, data4_path],
                    "Inputs are oriented as in the figure. ΔCE is the mean across concentrations, and the other endpoints are concentration medians. Spearman uses average ranks for ties."),
        ])

        space_path = fig / "source/data/tables/space.csv"
        density_path = work / "data/c3/density_ids.csv"
        public_checks_path = base / "results/third_round/molecule_checks.csv"
        space = read(space_path).rename(columns={"x": "UMAP_1", "y": "UMAP_2"})
        nominations, summary, density = _panel_d(data4, pairs, space, read(density_path), read(public_checks_path), naming)
        panel(6, "d", "Untested nominations in shared UMAP coordinates", [
            section("F6_d_nominations", nominations, [data4_path, public_checks_path, space_path, pdf],
                    "Union of the original per-model top 20 after removing tested identities and literal-SMILES aliases without replacement. Fill marks α-fluorocarbonyl structures and outlines mark cyclic anhydrides."),
            section("F6_d_motif_counts", summary, [data4_path, public_checks_path],
                    "Counts are per unique candidate. Each share uses the full untested pool for its prompt."),
            section("F6_d_density_reference", density, [density_path, space_path, work / "scripts/c3_layout.py"],
                    "The shared density uses 21,131 library points. A 200-by-200 histogram over UMAP 1 [-8.10101198, 17.70294698] and UMAP 2 [-4.871341532, 23.052238932] is smoothed with a Gaussian kernel (σ = 2 bins, truncated at 8 bins in each direction). Contour levels are quantiles 0.25, 0.5, 0.7, 0.85, 0.94 and 0.985 of smoothed values above 0.015."),
        ])

        design = identity.drop(columns="SMILES").copy()
        ec = redox.loc["EC"]
        design["delta_E_red_Li_vs_EC_V"] = dft_source.E_red_Li_complex_V - ec.E_red_Li_complex_V
        design["delta_E_ox_free_vs_EC_V"] = dft_source.E_ox_free_V - ec.E_ox_free_V
        np.testing.assert_allclose(
            design[["delta_E_red_Li_vs_EC_V", "delta_E_ox_free_vs_EC_V"]],
            pairs[["delta_E_red_V", "delta_E_ox_V"]], rtol=0, atol=1e-12
        )
        ce = conditions.delta_ce_pp.unstack().loc[pairs.index, list(CONCENTRATIONS)]
        for concentration in CONCENTRATIONS:
            design[f"delta_ce_{concentration}wt_pp"] = ce[concentration]
        design["delta_ce_threshold_pp"] = CE_THRESHOLD_PP
        design["concentrations_above_threshold"] = ce.gt(CE_THRESHOLD_PP).sum(axis=1)
        design["concentrations_tested"] = ce.notna().sum(axis=1)
        design["median_R80_pct"] = endpoints.median_R80_pct
        design["first_electron_cleavage"] = pairs.first_electron_cleavage
        design["C_F_cleavage_ring"] = design.first_electron_cleavage.eq("C-F")
        design["reduction_window_min_V"] = REDUCTION_WINDOW_V
        design["oxidation_window_min_V"] = OXIDATION_WINDOW_V
        design["in_design_window"] = (
            design.delta_E_red_Li_vs_EC_V.ge(REDUCTION_WINDOW_V) & design.delta_E_ox_free_vs_EC_V.ge(OXIDATION_WINDOW_V)
        )
        assert design.in_design_window.eq(pairs.in_display_window).all()
        spin, spin_sources, plotted_counts = _spin_provenance(work, ppt, pairs, bonds, read)
        assert design.set_index("molecule").concentrations_above_threshold.to_dict() == plotted_counts
        panel(6, "e", "Redox design map and one-electron spin density", [
            section("F6_e_redox_map", design.reset_index(), [data1_path, data2_path, data4_path, pdf, ppt],
                    "Both potentials are relative to EC in the corresponding state. Fill counts tested concentrations with ΔCE strictly greater than 0.5 percentage points. Marker area scales with median R80. The window uses inclusive lower limits."),
            section("F6_e_spin_density", spin, [data2_path, pdf, *spin_sources],
                    "Positive and negative SCF spin densities are shown at ±0.003 electrons bohr⁻³. SHA-256 identifies the author-retained grids and renders, including the raster crops embedded in the figure artwork."),
        ])
