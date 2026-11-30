"""Build English reviewer CSVs and one Webapp compatibility table."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
from pathlib import Path


SCORE_COLUMNS = ["structure", "additive", "interface", "safety", "synthesis", "overall"]
VALID_DECISIONS = {"keep", "uncertain", "reject"}
PUBLIC_REVIEWERS = [f"reviewer{i}" for i in range(1, 6)]
CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
TRANSLATION_COLUMNS = ["reviewer", "blind_id", "comments_en"]


def read_csv(content: bytes) -> tuple[list[str], list[dict[str, str]]]:
    with io.StringIO(content.decode("utf-8-sig"), newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def write_csv(
    path: Path, columns: list[str], rows: list[dict[str, str]], *, mode: str = "w"
) -> None:
    with path.open(mode, encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load_translations(path: Path) -> dict[tuple[str, str], str]:
    columns, rows = read_csv(path.read_bytes())
    if columns != TRANSLATION_COLUMNS:
        raise ValueError(f"{path} must have columns {', '.join(TRANSLATION_COLUMNS)}")
    translations = {}
    for row in rows:
        reviewer = row["reviewer"]
        blind_id = row["blind_id"]
        comment = row["comments_en"]
        key = reviewer, blind_id
        if (
            None in row or reviewer not in PUBLIC_REVIEWERS or not blind_id
            or key in translations or not comment or not comment.strip()
            or CJK.search(blind_id) or CJK.search(comment)
        ):
            raise ValueError(f"invalid or duplicate English comment translation for {key}")
        translations[key] = comment
    return translations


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
    parser.add_argument("--reviewers", nargs="+", default=PUBLIC_REVIEWERS)
    parser.add_argument(
        "--source-map", type=Path,
        help="local-only JSON object mapping public reviewer IDs to source filenames; "
        "keep this file in ignored storage, never in the published results",
    )
    parser.add_argument(
        "--comment-translations", type=Path,
        help="English comment translations by reviewer and blind ID. Defaults to "
        "comment_translations.csv in the output directory when present.",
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
        reviewer in PUBLIC_REVIEWERS for reviewer in args.reviewers
    ):
        raise ValueError("reviewers must be unique public IDs reviewer1 through reviewer5")

    score_output = args.output_dir / "scores"
    webapp_output = args.output_dir / "webapp"
    translation_output = args.output_dir / "comment_translations.csv"
    translation_input = args.comment_translations or translation_output
    translations = {}
    if args.comment_translations or translation_input.is_file():
        translations = load_translations(translation_input)

    records = []
    webapp_rows = []
    score_tables = []
    translated_rows = []
    for reviewer in args.reviewers:
        input_path = args.source_dir / source_map.get(
            reviewer, f"li_v6_weighted_review_r1_scores_{reviewer}.csv"
        )
        if not input_path.exists():
            raise FileNotFoundError(input_path)
        score_path = score_output / f"{reviewer}.csv"
        if score_path.exists():
            raise FileExistsError(f"refusing to overwrite reviewer {reviewer}")
        original = input_path.read_bytes()
        columns, rows = read_csv(original)
        required_columns = {"blind_id", "decision", "comments", *SCORE_COLUMNS}
        if (
            not required_columns.issubset(columns) or len(set(columns)) != len(columns)
            or any(map(CJK.search, columns))
        ):
            raise ValueError(f"unexpected reviewer score columns for {reviewer}")
        if len(rows) != 75 or len({row["blind_id"] for row in rows}) != 75:
            raise ValueError(f"{input_path} must contain 75 unique blind IDs")
        changed = False
        for row in rows:
            if None in row or not row["blind_id"]:
                raise ValueError(f"invalid reviewer score row for {reviewer}")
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
            key = reviewer, row["blind_id"]
            comment = row["comments"] or ""
            translation = translations.get(key)
            if CJK.search(comment):
                if translation is None:
                    raise ValueError(f"missing English comment translation for {reviewer} {row['blind_id']}")
                row["comments"] = translation
                changed = True
            elif translation is not None and translation != comment:
                raise ValueError(f"English translation differs from the source comment for {reviewer} {row['blind_id']}")
            if any(CJK.search(value) for value in row.values() if value):
                raise ValueError(f"unexpected non-English reviewer data for {reviewer}")
            if translation is not None:
                translated_rows.append({"reviewer": reviewer, "blind_id": row["blind_id"], "comments_en": translation})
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
                    "decision": "accept" if decision == "keep" else decision,
                    "notes": row["comments"],
                }
            )
        score_tables.append((reviewer, original, score_path, columns, rows, changed))

    score_output.mkdir(parents=True, exist_ok=True)
    webapp_output.mkdir(parents=True, exist_ok=True)
    for reviewer, original, score_path, columns, rows, changed in score_tables:
        if changed:
            write_csv(score_path, columns, rows, mode="x")
        else:
            with score_path.open("xb") as handle:
                handle.write(original)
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
    write_csv(webapp_path, list(webapp_rows[0]), webapp_rows)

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

    if translated_rows:
        write_csv(translation_output, TRANSLATION_COLUMNS, translated_rows)
        manifest["comment_translations"] = {
            "path": "comment_translations.csv",
            "sha256": sha256(translation_output),
        }
    (args.output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8", newline="\n",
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
