"""
Build the concept-property graph from the insight-mining records.

Writes a JSON artifact plus an audit of what the thresholds removed, so the cut is
inspectable rather than implicit.

Usage (from repository root):

    python Knowledge_Graph/scripts/build_graph.py
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Knowledge_Graph.src.graph import build_edges  # noqa: E402
from Knowledge_Graph.src.vocabulary import build_vocabulary, normalize  # noqa: E402

DEFAULT_RECORDS = (
    ROOT
    / "Literature_Mining"
    / "insight_mining"
    / "results"
    / "electrolyte"
    / "processed"
    / "electrolyte_insight_records_cleaned.jsonl"
)
DEFAULT_OUT = ROOT / "Knowledge_Graph" / "outputs" / "concept_property_graph.json"
MIN_PROPERTY_DOCUMENTS = 20


def load(path: Path) -> tuple[list[tuple[str, str, str]], frozenset[str], int, int]:
    """Statements and property terms from the electrolyte-relevant records.

    The relevance flag is the mining stage's own judgement and the Webapp insight
    ingest already honours it, so reading past it here would have built the graph
    over a third of the corpus that stage had ruled out of scope.
    """
    statements: list[tuple[str, str, str]] = []
    property_counts: Counter[str] = Counter()
    n_records = 0
    n_relevant = 0
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            n_records += 1
            if record.get("is_electrolyte_relevant") is not True:
                continue
            n_relevant += 1
            doc_id = record.get("doc_id")
            if not doc_id:
                continue
            for entry in record.get("structure_property_insights") or []:
                if isinstance(entry, dict) and isinstance(entry.get("structural_feature"), str):
                    statements.append(
                        (
                            doc_id,
                            entry["structural_feature"],
                            entry.get("effect_on_property") or "",
                        )
                    )
            for entry in record.get("performance_targets") or []:
                raw = entry.get("property") if isinstance(entry, dict) else entry
                if isinstance(raw, str):
                    term = normalize(raw)
                    # Single words only: a multi-word target cannot be matched
                    # reliably inside free text without a phrase matcher.
                    if term and " " not in term:
                        property_counts[term] += 1
    properties = frozenset(
        term for term, count in property_counts.items() if count >= MIN_PROPERTY_DOCUMENTS
    )
    return statements, properties, n_records, n_relevant


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=Path, default=DEFAULT_RECORDS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--min-papers", type=int, default=3)
    args = parser.parse_args()

    statements, properties, n_records, n_relevant = load(args.records)
    report = build_vocabulary([feature for _, feature, _ in statements])
    edges = build_edges(
        statements,
        frozenset(report.concepts),
        properties,
        min_papers=args.min_papers,
        folds=report.folds,
    )

    payload = {
        "source": str(args.records.relative_to(ROOT)),
        "n_records": n_records,
        "n_electrolyte_relevant": n_relevant,
        "n_statements": report.n_statements,
        "n_distinct_words": report.n_distinct_words,
        "concepts": list(report.concepts),
        "properties": sorted(properties),
        "thresholds": {
            "concept_document_range": [report.lower_bound, report.upper_bound],
            "min_property_documents": MIN_PROPERTY_DOCUMENTS,
            "min_papers_per_edge": args.min_papers,
        },
        "dropped": {
            "too_common": [{"word": w, "documents": c} for w, c in report.dropped_too_common],
            "too_rare_count": report.dropped_too_rare,
        },
        "edges": [
            {
                "concept": edge.concept,
                "property": edge.property_term,
                "n_papers": edge.n_papers,
                "direction": edge.direction,
                "raises": edge.raises,
                "lowers": edge.lowers,
            }
            for edge in edges
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"wrote {args.out.relative_to(ROOT)}")
    print(f"  records: {n_relevant} electrolyte-relevant of {n_records}")
    print(f"  statements: {report.n_statements}")
    print(f"  concepts kept: {len(report.concepts)} (of {report.n_distinct_words} words)")
    print(f"  dropped too common: {len(report.dropped_too_common)}")
    print(f"  dropped too rare: {report.dropped_too_rare}")
    print(f"  plurals folded onto their singular: {len(report.folds)}")
    print(f"  properties: {len(properties)}")
    print(f"  edges: {len(edges)}")
    directions = Counter(edge.direction for edge in edges)
    print(f"  directions: {dict(directions)}")


if __name__ == "__main__":
    main()
