"""Apply the approved missing-score policy to teacher CSV/HTML exports."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path


SCORE_COLUMNS = ["structure", "additive", "interface", "safety", "synthesis", "overall"]
VALID_DECISIONS = {"keep", "uncertain", "reject"}


def normalize_csv(path: Path) -> tuple[list[dict[str, str]], int, int]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"empty score export: {path}")

    filled_scores = 0
    filled_decisions = 0
    for row in rows:
        for column in SCORE_COLUMNS:
            value = str(row.get(column, "")).strip()
            if not value:
                row[column] = "1"
                filled_scores += 1
            elif not value.isdigit() or not 1 <= int(value) <= 5:
                raise ValueError(f"invalid nonblank score {path.name} {row['blind_id']} {column}: {value!r}")
        decision = str(row.get("decision", "")).strip().lower()
        if not decision:
            row["decision"] = "uncertain"
            filled_decisions += 1
        elif decision not in VALID_DECISIONS:
            raise ValueError(f"invalid nonblank decision {path.name} {row['blind_id']}: {decision!r}")
        else:
            row["decision"] = decision

    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows, filled_scores, filled_decisions


def update_html(path: Path, rows: list[dict[str, str]], reviewer: str) -> None:
    html = path.read_text(encoding="utf-8")
    by_id = {row["blind_id"]: row for row in rows}

    def update_card(match: re.Match[str]) -> str:
        blind_id, body = match.group(1), match.group(2)
        row = by_id[blind_id]
        for column in SCORE_COLUMNS:
            pattern = rf'(<input id="{re.escape(blind_id)}_{column}"[^>]*\bvalue=")[^"]*(")'
            body, count = re.subn(pattern, rf'\g<1>{row[column]}\2', body, count=1)
            if count != 1:
                raise ValueError(f"missing HTML score input {path.name} {blind_id} {column}")

        def update_select(select_match: re.Match[str]) -> str:
            options = re.sub(r' selected="selected"', "", select_match.group(2))
            options, count = re.subn(
                rf'(<option value="{row["decision"]}")>',
                r'\1 selected="selected">',
                options,
                count=1,
            )
            if count != 1:
                raise ValueError(f"missing HTML decision option {path.name} {blind_id}")
            return select_match.group(1) + options + select_match.group(3)

        body, count = re.subn(
            r'(<select data-field="decision"[^>]*>)(.*?)(</select>)',
            update_select,
            body,
            count=1,
            flags=re.S,
        )
        if count != 1:
            raise ValueError(f"missing HTML decision select {path.name} {blind_id}")
        return f'<section class="card" data-blind-id="{blind_id}">' + body + "</section>"

    html, card_count = re.subn(
        r'<section class="card" data-blind-id="(B\d{3})">(.*?)</section>',
        update_card,
        html,
        flags=re.S,
    )
    if card_count != len(rows):
        raise ValueError(f"HTML card count mismatch for {path}: {card_count} != {len(rows)}")

    state = {
        row["blind_id"]: {column: str(row.get(column, "")) for column in [*SCORE_COLUMNS, "decision", "comments"]}
        for row in rows
    }
    html, state_count = re.subn(
        r'(<script id="embeddedReviewState" type="application/json">).*?(</script>)',
        lambda match: match.group(1) + json.dumps(state, ensure_ascii=False, separators=(",", ":")) + match.group(2),
        html,
        count=1,
        flags=re.S,
    )
    if state_count != 1:
        raise ValueError(f"embedded state not found in {path}")
    html = re.sub(
        r'const storageKey = "blind_review_scores::([^";]+)";',
        rf'const storageKey = "blind_review_scores::\1::{reviewer}";',
        html,
        count=1,
    )
    path.write_text(html, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("score_dir", type=Path)
    args = parser.parse_args()
    score_dir = args.score_dir.resolve()
    total_scores = total_decisions = 0
    for csv_path in sorted(score_dir.glob("li_v6_weighted_review_r1_scores-*.csv")):
        reviewer = csv_path.stem.rsplit("-", 1)[-1]
        rows, scores, decisions = normalize_csv(csv_path)
        html_path = score_dir / f"li_v6_weighted_review_r1_filled-{reviewer}.html"
        if not html_path.exists():
            raise FileNotFoundError(html_path)
        update_html(html_path, rows, reviewer)
        total_scores += scores
        total_decisions += decisions
        print(f"{reviewer}: filled_scores={scores}, filled_decisions={decisions}")
    print(f"total: filled_scores={total_scores}, filled_decisions={total_decisions}")


if __name__ == "__main__":
    main()
