"""
Load the literature design-knowledge layer into the application database.

Reads the cleaned insight-mining records and writes four things: the papers, a
normalized vocabulary of performance targets and computed descriptors, the
target-descriptor co-occurrences within a paper, and the structure-property
statements.

Two deliberate limits, both measured from the source data rather than assumed:

1. Normalization is conservative - lowercase, collapse whitespace, strip trailing
   punctuation. No synonym merging. `cosolvent` and `co-solvent` stay distinct
   because deciding they are the same is a chemistry judgement, not a string
   operation, and silently merging would alter extracted data.

2. Structure-property statements are NOT graph nodes. 97% of the 12,270 extracted
   feature strings appear exactly once and the top twenty cover 3% of mentions, so
   a node-link view over them would be almost entirely singletons - a picture that
   looks like knowledge and carries none. They load as searchable evidence
   instead. Normalizing that vocabulary is the prerequisite for graphing it.

Usage (from repository root):

    python Webapp/backend/scripts/ingest_insights.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from Webapp.backend.flex_api.db import Base, SessionLocal, engine  # noqa: E402
from Webapp.backend.flex_api.models import (  # noqa: E402
    GraphTerm,
    InsightDocument,
    StructureInsight,
    TermLink,
)

DEFAULT_RECORDS = (
    ROOT
    / "Literature_Mining"
    / "insight_mining"
    / "results"
    / "electrolyte"
    / "processed"
    / "electrolyte_insight_records_cleaned.jsonl"
)
# Terms mentioned in only one paper cannot support a co-occurrence edge and would
# bury the usable head under thousands of singletons.
MIN_TERM_DOCUMENTS = 3
MIN_LINK_DOCUMENTS = 2
MAX_FEATURE_CHARS = 400


def normalize(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = re.sub(r"\s+", " ", value.strip().lower()).strip(" .;:,")
    return cleaned[:160] or None


def field_terms(record: dict, field: str, key: str) -> set[str]:
    out: set[str] = set()
    for entry in record.get(field) or []:
        raw = entry.get(key) if isinstance(entry, dict) else entry
        term = normalize(raw)
        if term:
            out.add(term)
    return out


def load_records(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        records = [json.loads(line) for line in handle if line.strip()]
    relevant = [r for r in records if r.get("is_electrolyte_relevant") and r.get("doc_id")]
    if not relevant:
        raise RuntimeError(f"no electrolyte-relevant records in {path}")
    return relevant


def ingest(session: Session, path: Path) -> dict[str, int]:
    records = load_records(path)

    # Rebuild rather than merge: the vocabulary and its counts are derived, so a
    # partial update would leave stale weights behind.
    for table in (TermLink, StructureInsight, GraphTerm, InsightDocument):
        session.execute(delete(table))
    session.commit()

    target_docs: Counter[str] = Counter()
    descriptor_docs: Counter[str] = Counter()
    pair_docs: Counter[tuple[str, str]] = Counter()
    per_record: list[tuple[dict, set[str], set[str]]] = []

    for record in records:
        targets = field_terms(record, "performance_targets", "property")
        descriptors = field_terms(record, "computational_descriptors", "descriptor")
        per_record.append((record, targets, descriptors))
        target_docs.update(targets)
        descriptor_docs.update(descriptors)
        for target in targets:
            for descriptor in descriptors:
                pair_docs[(target, descriptor)] += 1

    kept_targets = {t for t, n in target_docs.items() if n >= MIN_TERM_DOCUMENTS}
    kept_descriptors = {d for d, n in descriptor_docs.items() if n >= MIN_TERM_DOCUMENTS}

    term_rows: dict[tuple[str, str], GraphTerm] = {}
    for kind, counts, kept in (
        ("target", target_docs, kept_targets),
        ("descriptor", descriptor_docs, kept_descriptors),
    ):
        for name in sorted(kept):
            row = GraphTerm(kind=kind, name=name, n_documents=counts[name])
            session.add(row)
            term_rows[(kind, name)] = row
    session.flush()

    links = 0
    for (target, descriptor), count in pair_docs.items():
        if count < MIN_LINK_DOCUMENTS:
            continue
        if target not in kept_targets or descriptor not in kept_descriptors:
            continue
        session.add(
            TermLink(
                target_id=term_rows[("target", target)].id,
                descriptor_id=term_rows[("descriptor", descriptor)].id,
                n_documents=count,
            )
        )
        links += 1

    insights = 0
    for record, _, _ in per_record:
        doc_id = record["doc_id"]
        document = InsightDocument(
            doc_id=doc_id,
            # The underscore stands in for the DOI's single slash, not for a dot -
            # 10.1002_adfm.201001863 is 10.1002/adfm.201001863. Replacing dots
            # instead produced zero matches against the seed library; replacing
            # only the first underscore matches 648 of its 980 DOIs.
            doi=doc_id.replace("_", "/", 1),
            electrolyte_type=record.get("electrolyte_type"),
            application=record.get("application"),
            confidence=record.get("confidence"),
        )
        session.add(document)
        session.flush()
        for entry in record.get("structure_property_insights") or []:
            if not isinstance(entry, dict):
                continue
            feature = entry.get("structural_feature")
            if not isinstance(feature, str) or not feature.strip():
                continue
            session.add(
                StructureInsight(
                    document_id=document.id,
                    structural_feature=feature.strip()[:MAX_FEATURE_CHARS],
                    effect_on_property=(entry.get("effect_on_property") or None),
                    evidence=(entry.get("evidence") or None),
                )
            )
            insights += 1

    session.commit()
    return {
        "documents": len(records),
        "target_terms_kept": len(kept_targets),
        "target_terms_dropped": len(target_docs) - len(kept_targets),
        "descriptor_terms_kept": len(kept_descriptors),
        "descriptor_terms_dropped": len(descriptor_docs) - len(kept_descriptors),
        "links": links,
        "structure_insights": insights,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=Path, default=DEFAULT_RECORDS)
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        stats = ingest(session, args.records)
        print(f"ingested {args.records.relative_to(ROOT)}")
        for key, value in stats.items():
            print(f"  {key}: {value}")
        print(
            f"  thresholds: term kept at >= {MIN_TERM_DOCUMENTS} documents, "
            f"edge kept at >= {MIN_LINK_DOCUMENTS}"
        )
    finally:
        session.close()


if __name__ == "__main__":
    main()
