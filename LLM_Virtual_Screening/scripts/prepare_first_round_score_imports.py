"""Preserve original reviewer CSVs and build one Webapp compatibility table."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path


SCORE_COLUMNS = ["structure", "additive", "interface", "safety", "synthesis", "overall"]
VALID_DECISIONS = {"keep", "uncertain", "reject"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--reviewers", nargs="+", default=["reviewer1", "reviewer2", "reviewer3", "reviewer4", "reviewer5"])
    parser.add_argument(
        "--source-map", type=Path,
        help="local-only JSON object mapping public reviewer IDs to source filenames; "
        "keep this file in ignored storage, never in the published results",
    )
    args = parser.parse_args()

    source_map = {}
    if args.source_map:
        source_map = json.loads(args.source_map.read_text(encoding="utf-8-sig"))
        if not isinstance(source_map, dict) or set(source_map) != set(args.reviewers):
            raise ValueError("source map must contain exactly the requested reviewer IDs")
        if not all(isinstance(name, str) and name and Path(name).name == name for name in source_map.values()):
            raise ValueError("source map values must be source filenames without directories")
        if len(set(source_map.values())) != len(source_map):
            raise ValueError("source map must use one distinct source file per reviewer")
    if len(set(args.reviewers)) != len(args.reviewers) or not all(
        reviewer in {f"reviewer{i}" for i in range(1, 6)} for reviewer in args.reviewers
    ):
        raise ValueError("reviewers must be unique public IDs reviewer1 through reviewer5")

    score_output = args.output_dir / "scores"
    webapp_output = args.output_dir / "webapp"
    score_output.mkdir(parents=True, exist_ok=True)
    webapp_output.mkdir(parents=True, exist_ok=True)

    records = []
    webapp_rows = []
    for reviewer in args.reviewers:
        input_path = args.source_dir / source_map.get(
            reviewer, f"li_v6_weighted_review_r1_scores_{reviewer}.csv"
        )
        if not input_path.exists():
            raise FileNotFoundError(input_path)
        score_path = score_output / f"{reviewer}.csv"
        if score_path.exists():
            raise FileExistsError(f"refusing to overwrite reviewer {reviewer}")
        shutil.copy2(input_path, score_path)
        with score_path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        if len(rows) != 75 or len({row["blind_id"] for row in rows}) != 75:
            raise ValueError(f"{input_path} must contain 75 unique blind IDs")
        for row in rows:
            for column in SCORE_COLUMNS:
                value = str(row.get(column, "")).strip()
                if not value:
                    raise ValueError(f"missing score {reviewer} {row['blind_id']} {column}")
                if not value.isdigit() or not 1 <= int(value) <= 5:
                    raise ValueError(f"invalid score {reviewer} {row['blind_id']} {column}")
            decision = str(row.get("decision", "")).strip().lower()
            if not decision:
                raise ValueError(f"missing decision {reviewer} {row['blind_id']}")
            if decision not in VALID_DECISIONS:
                raise ValueError(f"invalid decision {reviewer} {row['blind_id']}")
            row["decision"] = decision
        for row in rows:
            webapp_rows.append(
                {
                    "reviewer": reviewer,
                    "blind_label": row["blind_id"],
                    "plausibility": row["structure"],
                    "oxidative_stability": row["additive"],
                    "interphase_forming": row["interface"],
                    "synthetic_accessibility": row["synthesis"],
                    "safety_concern": row["safety"],
                    "overall_priority": row["overall"],
                    "decision": "accept" if row["decision"] == "keep" else row["decision"],
                    "notes": row["comments"],
                }
            )
        records.append(
            {
                "reviewer": reviewer,
                "rows": len(rows),
                "file": {
                    "path": f"scores/{reviewer}.csv",
                    "sha256": sha256(score_path),
                },
            }
        )

    webapp_path = webapp_output / "first_round_scores.csv"
    with webapp_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=list(webapp_rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(webapp_rows)

    manifest = {
        "schema_version": "first_round_expert_scores_v1",
        "rows": sum(record["rows"] for record in records),
        "reviewers": records,
        "webapp": {
            "path": "webapp/first_round_scores.csv",
            "rows": len(webapp_rows),
            "sha256": sha256(webapp_path)
        },
    }

    # English glosses for the comments one reviewer wrote in Chinese. Hashed here
    # if present, never written: the reviewer CSVs are preserved byte for byte -
    # that is what this script is for - so a translation cannot live inside them.
    translations = args.output_dir / "comment_translations.csv"
    if translations.exists():
        manifest["comment_translations"] = {
            "path": "comment_translations.csv",
            "sha256": sha256(translations),
        }
    (args.output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "reviewers": len(records),
                "source_rows": sum(record["rows"] for record in records),
                "webapp_rows": len(webapp_rows),
            }
        )
    )


if __name__ == "__main__":
    main()
