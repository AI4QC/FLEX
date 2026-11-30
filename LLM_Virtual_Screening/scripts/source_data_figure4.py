"""Build the source-data sections for the five panels in the accepted Figure 4."""

import json

import numpy as np
import pandas as pd


# The source key for step 4 is historical. Only the current label is exported.
ENDPOINTS = {
    "delta_ce_pp": ("delta_ce_pp", "percentage points", 1),
    "retention80_pct": ("retention80_pct", "percent", 1),
    "float49_uA": ("float49_uA", "µA", -1),
    "polar05_mV": ("polarisation_step4_mV", "mV", -1),
}
CONCENTRATIONS = (1, 3, 5)


def _with_display_ids(frame, naming):
    frame = frame.copy()
    names = frame["original_id"].map(lambda value: naming("candidate", value))
    if "display_id" in frame:
        assert (frame.pop("display_id") == names).all(), "Fig. 4 display names disagree with the naming map"
    frame.insert(frame.columns.get_loc("original_id"), "additive_id", names)
    return frame


def _concentration_points(points, conditions, labels, letter, metric, columns, naming):
    keys = ["original_id", "concentration_wt_pct"]
    points = points.loc[points["panel"].eq(f"F4{letter}")].drop(columns="panel").rename(
        columns={"source_id": "original_id"}
    )
    assert len(points) == 27 and points["metric"].eq(metric).all()
    assert not points.duplicated(keys).any()
    reference = conditions.loc[[("BE", 0)], columns].reset_index()
    selected = points.merge(
        conditions[columns].reset_index(), on=keys, how="left", validate="one_to_one"
    )
    np.testing.assert_array_equal(selected.pop("value"), selected[metric])
    selected = selected.drop(columns="metric").merge(
        labels[["group", "color_hex"]], left_on="original_id", right_index=True, validate="many_to_one"
    )
    assert len(selected) == 27
    reference["group"] = "Reference"
    reference["is_BE_reference"] = True
    selected["is_BE_reference"] = False
    data = pd.concat([selected, reference], ignore_index=True)
    # Validate the actual plot's display labels before adding the unmapped BE reference.
    data["display_id"] = data["display_id"].fillna("BE")
    data = _with_display_ids(data, naming)
    return data[["additive_id", "original_id", "group", "concentration_wt_pct",
                 *columns, "is_BE_reference", "color_hex"]]


def _cycling_points(plot, raw, labels, naming):
    plot = plot.rename(columns={"source_id": "original_id"})
    keys = ["original_id", "concentration_wt_pct", "cycle"]
    # Original discharge-specific-capacity label in the instrument export.
    capacity = raw.loc[raw["unit"].eq("\u653e\u7535\u6bd4\u5bb9\u91cf(mAh/g)")].rename(
        columns={"candidate": "original_id", "concentration": "concentration_wt_pct", "value": "raw_capacity"}
    )
    series = capacity["original_id"].isin(labels.index) & capacity["concentration_wt_pct"].eq(3)
    reference = capacity["original_id"].eq("BE") & capacity["concentration_wt_pct"].eq(0)
    selected = capacity.loc[(series | reference) & capacity["cycle"].between(1, 150)]
    assert len(plot) == 1522 and len(selected) == 1372
    assert not plot.duplicated(["phase", *keys]).any()
    assert len(plot.drop_duplicates(keys)) == len(selected)
    assert set(plot["phase"]) == {"Pilot", "Feedback"}
    assert plot.loc[plot["original_id"].eq("BE")].groupby("phase").size().to_dict() == {
        "Pilot": 150, "Feedback": 150,
    }
    data = plot.merge(selected[[*keys, "raw_capacity", "source_sheet", "source_row"]],
                      on=keys, how="left", validate="many_to_one")
    np.testing.assert_array_equal(data["capacity_mAh_g"], data.pop("raw_capacity"))
    additives = data["original_id"].ne("BE")
    assert data.loc[additives, "phase"].eq(data.loc[additives, "original_id"].map(labels["group"])).all()
    data["source_worksheet_id"] = "worksheet_" + data["source_sheet"].str.split("_", n=1).str[0]
    data["is_BE_reference"] = ~additives
    data = _with_display_ids(data, naming)
    return data[["phase", "additive_id", "original_id", "concentration_wt_pct", "cycle",
                 "capacity_mAh_g", "is_BE_reference", "source_worksheet_id", "source_row"]]


def _composite_data(observations, conditions, endpoints, scores, step, phases, labels, naming):
    metrics = list(ENDPOINTS)
    medians = conditions[metrics].groupby("original_id").median()
    lows, highs = medians.min(), medians.max()
    spans = highs - lows
    assert spans.gt(0).all()
    normalised_medians = (medians - lows) / spans
    reversed_metrics = [metric for metric, (_, _, direction) in ENDPOINTS.items() if direction < 0]
    normalised_medians[reversed_metrics] = (
        highs[reversed_metrics] - medians[reversed_metrics]
    ) / spans[reversed_metrics]
    scores = scores.set_index("candidate", verify_integrity=True).reindex(medians.index)
    np.testing.assert_allclose(scores[metrics], medians, rtol=0, atol=1e-12)
    np.testing.assert_allclose(scores["score"], normalised_medians.mean(axis=1), rtol=0, atol=1e-12)
    assert scores["dimensions"].eq(4).all()

    step = step.loc[step["step"].eq(4) & step["selected"]].set_index(
        ["candidate", "concentration_wt_percent"], verify_integrity=True
    ).reindex(conditions.index)
    assert step["current_density_mA_cm2"].eq(0.4).all()
    assert step["start_h"].eq(28.5).all() and step["end_h_exclusive"].eq(30.0).all()
    np.testing.assert_array_equal(step["median_abs_voltage_mV"], conditions["polar05_mV"])

    data = observations.rename(columns={
        "candidate": "original_id", "concentration_wt_percent": "concentration_wt_pct",
        "endpoint_csv_line": "source_endpoint_csv_line",
    }).copy()
    keys = ["original_id", "concentration_wt_pct", "metric"]
    expected = {(candidate, conc, metric) for candidate in labels.index
                for conc in CONCENTRATIONS for metric in metrics}
    assert len(data) == 108 and set(data[keys].itertuples(index=False, name=None)) == expected
    assert data["included"].all()
    source_rows = endpoints.iloc[data["source_endpoint_csv_line"] - 2]
    assert source_rows.index.equals(pd.MultiIndex.from_frame(data[keys]))
    raw = conditions[metrics].stack().reindex(pd.MultiIndex.from_frame(data[keys]))
    np.testing.assert_array_equal(data["endpoint_value"], raw)
    np.testing.assert_array_equal(data["endpoint_value"], source_rows["value"])
    minimum = data["metric"].map(lows)
    maximum = data["metric"].map(highs)
    direction = data["metric"].map({metric: vals[2] for metric, vals in ENDPOINTS.items()})
    scaled = np.where(direction.eq(1), data["endpoint_value"] - minimum, maximum - data["endpoint_value"])
    np.testing.assert_array_equal(data["better_direction"], direction)
    np.testing.assert_array_equal(data["normalization_minimum"], minimum)
    np.testing.assert_array_equal(data["normalization_maximum"], maximum)
    np.testing.assert_allclose(data["normalized_value"], scaled / (maximum - minimum), rtol=0, atol=1e-12)
    below = data["normalized_value"].lt(0)
    above = data["normalized_value"].gt(1)
    assert (below.sum(), above.sum()) == (10, 3)
    assert data["outside_median_anchors"].eq(below | above).all()

    data["group"] = data["original_id"].map(labels["group"])
    data = _with_display_ids(data, naming)
    data["unit"] = data["metric"].map({metric: vals[1] for metric, vals in ENDPOINTS.items()})
    data["metric"] = data["metric"].map({metric: vals[0] for metric, vals in ENDPOINTS.items()})
    data = data.rename(columns={"metric": "endpoint", "normalized_value": "normalised_value"})
    points = data[["additive_id", "original_id", "group", "concentration_wt_pct", "endpoint",
                   "unit", "endpoint_value", "normalised_value", "outside_median_anchors",
                   "source_endpoint_csv_line"]]

    anchors = pd.DataFrame([
        {"endpoint": public, "unit": unit, "minimum_concentration_median": lows[metric],
         "maximum_concentration_median": highs[metric], "better_direction": "higher" if direction > 0 else "lower",
         "BE_value": medians.loc["BE", metric], "normalised_BE_value": normalised_medians.loc["BE", metric]}
        for metric, (public, unit, direction) in ENDPOINTS.items()
    ])
    score_rows = []
    group_rows = []
    for group, members in labels.groupby("group", sort=False):
        phase = phases[group]
        plotted = phase["scores"]
        assert len(members) == phase["n"] and set(members["display_id"]) == set(plotted)
        np.testing.assert_allclose(members["display_id"].map(plotted), scores.loc[members.index, "score"],
                                   rtol=0, atol=1e-12)
        np.testing.assert_allclose(phase["median"], np.median(list(plotted.values())), rtol=0, atol=1e-12)
        group_rows.append({"group": group, "additive_count": phase["n"],
                           "median_equal_weight_score": phase["median"]})
        for original, member in members.iterrows():
            values = normalised_medians.loc[original]
            score_rows.append({
                "additive_id": member["display_id"], "original_id": original, "group": group,
                "normalised_delta_ce": values["delta_ce_pp"], "normalised_R80": values["retention80_pct"],
                "normalised_floating_current": values["float49_uA"],
                "normalised_polarisation_step4": values["polar05_mV"],
                "equal_weight_score": plotted[member["display_id"]],
            })
    assert len(score_rows) == 9 and len(group_rows) == 2
    return points, anchors, pd.DataFrame(score_rows), pd.DataFrame(group_rows)


def prepare_figure4(fig, canon, manuscript, base, panel, section, read, naming):
    """Export the accepted schematic, concentration points, cycling and endpoint scores."""
    fd = fig / "work/F4/data"
    proposal = fig / "work/F4/proposal_20261128"
    results = manuscript / "sections/3_Results.tex"
    methods = manuscript / "sections/2_Method.tex"
    accepted_pdf = manuscript / "figures/main/Figure4.pdf"
    identities_path = fd / "identities.json"
    labels_path = proposal / "F4_label_mapping.csv"
    labels = read(labels_path).rename(columns={"source_id": "original_id", "molecule_color": "color_hex"})
    _with_display_ids(labels, naming)
    labels = labels.sort_values("order").set_index("original_id", verify_integrity=True)
    assert labels.groupby("group").size().to_dict() == {"Feedback": 6, "Pilot": 3}
    identities = pd.DataFrame(json.loads(identities_path.read_text(encoding="utf-8")))
    identities = identities.rename(columns={
        "candidate": "original_id", "project_id": "candidate_id", "smiles": "SMILES", "name": "chemical_name",
    }).set_index("original_id", verify_integrity=True)
    identities.loc["R2-027", "chemical_name"] = "Tetrafluorosuccinic anhydride"
    identities = labels.join(identities[["candidate_id", "SMILES", "chemical_name"]], validate="one_to_one")
    assert identities[["candidate_id", "SMILES", "chemical_name"]].notna().all().all()
    identities = _with_display_ids(identities.reset_index(), naming)
    assays = pd.DataFrame({
        "assay": ["Li‖Cu", "Li‖NCM811", "Stepped voltage", "Li‖Li"],
        "measurement": ["Coulombic efficiency", "Capacity retention", "Floating current", "Polarisation"],
        "curve_type": "Schematic",
    })
    panel(4, "a", "Additives and electrochemical assays", [
        section("F4_a_identities", identities, [labels_path, identities_path, results]),
        section("F4_a_schematic", assays, [accepted_pdf, results], "The four curves illustrate the assays."),
    ])

    condition_path = fd / "conditions.csv"
    plot_path = proposal / "F4_bd_points.csv"
    endpoints_path = fd / "endpoints.csv"
    conditions = read(condition_path).rename(columns={
        "candidate": "original_id", "concentration": "concentration_wt_pct",
    }).set_index(["original_id", "concentration_wt_pct"], verify_integrity=True)
    expected = {(candidate, conc) for candidate in labels.index for conc in CONCENTRATIONS} | {("BE", 0)}
    assert set(conditions.index) == expected
    concentration_plot = read(plot_path)
    endpoints = read(endpoints_path).set_index(["candidate", "concentration", "metric"], verify_integrity=True)
    for metric in ["ce_pct", *ENDPOINTS]:
        np.testing.assert_array_equal(conditions[metric], endpoints.xs(metric, level="metric")["value"].reindex(conditions.index))
    ce = _concentration_points(concentration_plot, conditions, labels, "b", "delta_ce_pp",
                               ["ce_pct", "delta_ce_pp"], naming)
    be_ce = conditions.loc[("BE", 0), "ce_pct"]
    assert be_ce == 85.16
    np.testing.assert_allclose(ce["delta_ce_pp"], ce["ce_pct"] - be_ce, rtol=0, atol=1e-12)
    panel(4, "b", "Change in Li‖Cu Coulombic efficiency", [
        section("F4_b_CE", ce, [plot_path, condition_path, endpoints_path],
                "The common BE has 85.16% CE. ΔCE is in percentage points. Each line spans its three concentration values."),
    ])

    cycling_plot_path = proposal / "F4_c_points.csv"
    cycling_path = fd / "cycling.csv"
    cycling = _cycling_points(read(cycling_plot_path), read(cycling_path), labels, naming)
    panel(4, "c", "Li‖NCM811 discharge capacity over 150 cycles", [
        section("F4_c_cycling", cycling, [cycling_plot_path, cycling_path, results, methods],
                "Every row is a plotted point. The same BE trace appears in the Pilot and Feedback facets, "
                "giving 1,522 plotted points from 1,372 unique measurements. Additive traces use 3 wt%. "
                "Cycling was at 28 °C between 3.0 and 4.7 V, with formation at 0.2C in cycle 1 and 1C thereafter."),
    ])

    r80 = _concentration_points(concentration_plot, conditions, labels, "d", "retention80_pct",
                                ["retention80_pct"], naming)
    assert round(conditions.loc[("BE", 0), "retention80_pct"], 1) == 11.3
    panel(4, "d", "Capacity retention at cycle 80", [
        section("F4_d_R80", r80, [plot_path, condition_path, endpoints_path, methods],
                "R80 is 100 times the median discharge capacity over available cycles 78–82 divided by cycle 3. "
                "The record must reach cycle 80. The dashed BE reference is displayed as 11.3%."),
    ])

    observations_path = proposal / "f4e_data/observations.csv"
    score_path = fd / "scores.csv"
    step_path = fd / "polarization_steps.csv"
    phase_path = proposal / "phase_revision/validation.json"
    density_path = proposal / "f4e_data/f4e_panel.py"
    phases = json.loads(phase_path.read_text(encoding="utf-8"))["phases"]
    points, anchors, scores, groups = _composite_data(
        read(observations_path), conditions, endpoints, read(score_path), read(step_path),
        phases, labels, naming,
    )
    panel(4, "e", "Concentration endpoints and equal-weight scores", [
        section("F4_e_observations", points, [observations_path, condition_path, endpoints_path, step_path, density_path],
                "Each point is scaled with its endpoint's median anchors. Values outside 0–1 are retained. "
                "The Gaussian density uses a common bandwidth of 0.205 and spans the observed range for each additive."),
        section("F4_e_anchors", anchors, [observations_path, condition_path, step_path, methods],
                "The anchors are the range of concentration medians for nine additives and BE. "
                "Floating current is measured at 4.9 V. Li‖Li polarisation uses step 4 at 0.4 mA cm⁻² "
                "over [28.5, 30.0) h. Lower-is-better endpoints use (maximum − value) / (maximum − minimum)."),
        section("F4_e_scores", scores, [condition_path, score_path, phase_path],
                "The four endpoint columns are normalised concentration medians. "
                "The plotted dash is their equal-weight mean for each additive."),
        section("F4_e_group_medians", groups, [score_path, labels_path, phase_path],
                "Medians of the three Pilot and six Feedback additive scores are displayed to two decimals."),
    ])
