"""Reassemble public summaries and S32/S35 plot inputs without remote services.

Only published, frozen CSV inputs are read. No Gaussian/GROMACS/LLM run,
descriptor recalculation, score imputation, or experimental reanalysis occurs.
The S32/S35 assembly follows the accepted closeout_si.py numerical mapping;
the original source hash and excluded native dependencies are in docs/curation.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

ORDER = ["B031", "R2-012", "B034", "R2-027", "R2-026", "R2-034", "B016", "R2-062", "R2-064"]
MEMBERS = ["member_A", "member_B", "member_C", "member_D", "member_E"]
CLEAVAGE = {"C-F", "C-O", "S-C", "S-O"}


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write(path, rows):
    if not rows:
        raise ValueError(f"Empty output: {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def truth(value):
    if value not in ("True", "False", "true", "false"):
        raise ValueError(f"Invalid boolean: {value!r}")
    return value.lower() == "true"


def keyed(rows, key):
    result = {row[key]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError(f"Duplicate key: {key}")
    return result


def verify_inputs(root):
    manifest = json.loads((root / "data/validation/curation_manifest.json").read_text(encoding="utf-8"))
    count = 0
    repo = root.parent
    for record in manifest["records"]:
        path = (repo / record["path"]).resolve()
        if not path.is_relative_to(repo.resolve()):
            raise ValueError("Manifest path escapes repository")
        if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError(f"Published input hash mismatch: {record['path']}")
        count += 1
    return count


def assemble(root):
    third = root / "results/third_round"
    validation = root / "data/validation"
    evidence = keyed(read(third / "F6_evidence_pairs.csv"), "molecule")
    if set(evidence) != set(ORDER):
        raise ValueError("Expected exactly nine tested molecules")
    scores = read(third / "tested_scores.csv")
    if len(scores) != 45 or len({(r["feedback_record_id"], r["model"]) for r in scores}) != 45:
        raise ValueError("Expected nine tested molecules by five members")
    ranks = read(third / "rankings/rankings.csv")
    prospective = read(validation / "dft_summary_prospective.csv")
    if len(prospective) != 14 or len({r["candidate_id"] for r in prospective}) != 13:
        raise ValueError("Expected fourteen ABC memberships and thirteen identities")
    if {r["candidate_id"] for r in prospective} & {r["candidate_id"] for r in evidence.values()}:
        raise ValueError("Prospective identities overlap tested identities")
    support = defaultdict(set)
    for row in ranks:
        key = (row["version"], row["ranking"], row["candidate_id"])
        if row["model"] in support[key]:
            raise ValueError("Duplicate candidate/member within a ranking")
        support[key].add(row["model"])
    model_support = [dict(version=v, ranking=r, candidate_id=c, model_count=len(m),
                          members=";".join(sorted(m)))
                     for (v, r, c), m in sorted(support.items())]
    s32, heatmap = [], []
    for molecule in ORDER:
        group = [r for r in scores if r["feedback_record_id"] == molecule]
        if {r["model"] for r in group} != set(MEMBERS):
            raise ValueError("Incomplete tested score member coverage")
        row = dict(molecule=molecule, candidate_id=evidence[molecule]["candidate_id"],
                   CE_class=evidence[molecule]["CE_class"])
        for version in ("P4", "P5"):
            selecting = support.get((version, "primary_S_Top20", row["candidate_id"]), set())
            explicit = {r["model"] for r in group if r[f"{version}_primary_top20"] == "True"}
            if explicit != selecting:
                raise ValueError("Ranking and tested score support disagree")
            # Count observed ranking membership; blank score/flag slots remain
            # blank in the paired-score export and are never assigned a score.
            row[version] = len(selecting)
        s32.append(row)
        for member in MEMBERS:
            score = next(r for r in group if r["model"] == member)
            a, b, delta = (score[k] for k in ["P4_score", "P5_score", "delta_P5_minus_P4"])
            if a and b:
                if not delta or not math.isclose(float(b)-float(a), float(delta), abs_tol=1e-12, rel_tol=0):
                    raise ValueError("Paired score delta disagrees")
            elif delta:
                raise ValueError("Delta supplied despite a missing paired score")
            heatmap.append(dict(molecule=molecule, model=member, **{k: score[k] for k in
                ["P4_score", "P5_score", "delta_P5_minus_P4", "P4_primary_top20", "P5_primary_top20"]}))
    s35 = []
    for molecule in ORDER:
        row = evidence[molecule]
        x, y = row["delta_E_red_V"], row["delta_E_ox_V"]
        s35.append(dict(label=molecule, candidate_id=row["candidate_id"], population="Tested", group="",
                        delta_E_red_V=x, delta_E_ox_V=y,
                        reduction_cleavage_types=row["first_electron_cleavage"],
                        cleavage_ring=row["first_electron_cleavage"] in CLEAVAGE,
                        in_window=float(x)>=1.5 and float(y)>=-.2, CE_class=row["CE_class"]))
    groups = defaultdict(list)
    for row in prospective:
        if not truth(row["stages_complete"]):
            raise ValueError("Incomplete prospective stage")
        x, y = float(row["delta_Ered_Li_vs_EC_V"]), float(row["delta_Eox_vs_EC_V"])
        if not math.isfinite(x) or not math.isfinite(y) or (x>=1.5 and y>=-.2) != truth(row["window_pass"]):
            raise ValueError("Prospective display window disagrees")
        groups[row["candidate_id"]].append(row)
    counts = {}
    for group in "ABC":
        members = [r for r in prospective if r["group"] == group]
        counts[group] = {"inside": sum(truth(r["window_pass"]) for r in members), "total": len(members)}
    for candidate, members in groups.items():
        row = members[0]
        if any(any(m[k] != row[k] for k in ["delta_Ered_Li_vs_EC_V", "delta_Eox_vs_EC_V", "reduction_cleavage_types"]) for m in members[1:]):
            raise ValueError("Shared ABC identity has inconsistent coordinates")
        cleavage = json.loads(row["reduction_cleavage_types"])
        s35.append(dict(label=candidate, candidate_id=candidate, population="Untested",
                        group=";".join(m["group"] for m in members),
                        delta_E_red_V=row["delta_Ered_Li_vs_EC_V"], delta_E_ox_V=row["delta_Eox_vs_EC_V"],
                        reduction_cleavage_types=";".join(cleavage) or "none", cleavage_ring=bool(set(cleavage)&CLEAVAGE),
                        in_window=truth(row["window_pass"]), CE_class=""))
    orbitals = {(r["label"], r["state"]): r for r in read(validation/"dft/orbitals.csv")}
    cp = keyed(read(validation/"dft/cp_binding.csv"), "label")
    net = keyed(read(validation/"dft/net_defluorination.csv"), "label")
    tested = []
    for molecule in ORDER:
        row = evidence[molecule]
        neutral = orbitals[(molecule, "neutral")]
        tested.append(dict(molecule=molecule, candidate_id=row["candidate_id"], SMILES=row["SMILES"],
            neutral_HOMO_eV=neutral["HOMO_eV"], neutral_LUMO_eV=neutral["LUMO_eV"],
            delta_E_red_V=row["delta_E_red_V"], delta_E_ox_V=row["delta_E_ox_V"],
            net_defluorination_V=row["net_defluorination_V"],
            CP_gas_association_kJ_mol=cp[molecule]["association_kJ_mol"],
            CP_relative_EC_kJ_mol=cp[molecule]["relative_EC_kJ_mol"],
            first_electron_cleavage=row["first_electron_cleavage"],
            net_source_status=net[molecule]["status"],
            redox_source="results/third_round/F6_evidence_pairs.csv",
            orbital_source="data/validation/dft/orbitals.csv",
            CP_source="data/validation/dft/cp_binding.csv"))
    systems = read(validation/"md/systems.csv")
    enrichment = keyed(read(validation/"md/enrichment.csv"), "system")
    shell = keyed(read(validation/"md/first_shell.csv"), "system")
    md = []
    for row in systems:
        name = row["system"]
        en = enrichment.get(name)
        # BE has no additive enrichment; leave these fields empty.
        md.append(dict(system=name, label=row["label"], target_additive_wt_percent=row["target_additive_wt_percent"],
            actual_additive_wt_percent=row["actual_additive_wt_percent"],
            production_duration_ns=row["production_duration_ns"], analysis_begin_ns=row["analysis_begin_ns"],
            analysis_end_ns=row["analysis_end_ns"], replica=row["replica"],
            mean_enrichment=en["mean_enrichment"] if en else "",
            bulk_neutral_mole_fraction=en["bulk_neutral_mole_fraction"] if en else "",
            additive_molecule_CN=shell[name]["additive_molecule_CN"],
            additive_shell_fraction=shell[name]["additive_shell_fraction"],
            limitation=en["limitation"] if en else "No additive; enrichment is not applicable.",
            source_sha256=row["source_sha256"]))
    return {"model_support.csv":model_support,"dft_summary_tested.csv":tested,"md_summary.csv":md,
            "S32_source.csv":s32,"S35_source.csv":s35,"S35_membership_source.csv":[{k:v for k,v in r.items() if k!="source_citations"} for r in prospective],
            "score_heatmap_source.csv":heatmap}, counts


def compare(reference, rows):
    expected = read(reference)
    if len(expected) != len(rows) or set(expected[0]) != set(rows[0]):
        raise ValueError(f"Reference shape mismatch: {reference.name}")
    for a,b in zip(expected,rows):
        for key in a:
            x,y = a[key],str(b[key])
            if x == y:
                continue
            try:
                if math.isclose(float(x),float(y),rel_tol=0,abs_tol=1e-12):
                    continue
            except ValueError:
                pass
            raise ValueError(f"Reference value mismatch: {reference.name}, {key}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out",type=Path,required=True,help="Directory for rebuilt tables, separate from published inputs")
    args=parser.parse_args()
    root=args.root.resolve();out=args.out.resolve()
    protected=[root/"data",root/"results",root/"prompts",root/"configs"]
    if any(out.is_relative_to(p) or p.is_relative_to(out) for p in protected):
        parser.error("Output must be separate from published input directories")
    verified=verify_inputs(root)
    outputs,counts=assemble(root)
    for name in ["S32_source.csv","S35_source.csv","S35_membership_source.csv","score_heatmap_source.csv"]:
        compare(root/"data/validation/paper_source"/name,outputs[name])
    for name,rows in outputs.items():
        write(out/name,rows)
    report={"verified_input_bindings":verified,"row_counts":{k:len(v) for k,v in outputs.items()},
            "ABC_display_window":counts,"frozen_plot_inputs_match":True,
            "missing_values":"Preserved as empty cells; no score or enrichment imputation."}
    (out/"rebuild_report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
