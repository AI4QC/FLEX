"""
Load the concept-property graph into the application database.

Reads the artifact that `Knowledge_Graph/scripts/build_graph.py` produces. That
file is gitignored, so build it first:

    python Knowledge_Graph/scripts/build_graph.py
    python Webapp/backend/scripts/ingest_concepts.py

Rebuilds rather than merges: the vocabulary and the weights are derived, so a
partial update would leave stale edges behind.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import delete  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from Webapp.backend.flex_api.db import Base, SessionLocal, engine  # noqa: E402
from Webapp.backend.flex_api.models import Concept, ConceptPropertyEdge  # noqa: E402

DEFAULT_GRAPH = ROOT / "Knowledge_Graph" / "outputs" / "concept_property_graph.json"


def ingest(session: Session, path: Path) -> dict[str, int]:
    if not path.exists():
        raise SystemExit(
            f"{path.relative_to(ROOT)} is missing. It is a build artifact, not a "
            "committed file - run Knowledge_Graph/scripts/build_graph.py first."
        )
    payload = json.loads(path.read_text(encoding="utf-8"))
    edges = payload.get("edges") or []
    if not edges:
        raise SystemExit(f"{path.relative_to(ROOT)} has no edges")

    session.execute(delete(ConceptPropertyEdge))
    session.execute(delete(Concept))
    session.commit()

    degree: Counter[str] = Counter(edge["concept"] for edge in edges)
    weight: Counter[str] = Counter()
    for edge in edges:
        weight[edge["concept"]] += int(edge["n_papers"])
    rows = {
        name: Concept(name=name, n_edges=count, n_papers=weight[name])
        for name, count in degree.items()
    }
    session.add_all(rows.values())
    session.flush()

    for edge in edges:
        session.add(
            ConceptPropertyEdge(
                concept_id=rows[edge["concept"]].id,
                property_term=edge["property"],
                n_papers=int(edge["n_papers"]),
                direction=edge["direction"],
                raises=int(edge.get("raises", 0)),
                lowers=int(edge.get("lowers", 0)),
            )
        )
    session.commit()

    directions = Counter(edge["direction"] for edge in edges)
    return {
        "concepts": len(rows),
        "edges": len(edges),
        **{f"direction_{k}": v for k, v in sorted(directions.items())},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", type=Path, default=DEFAULT_GRAPH)
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        stats = ingest(session, args.graph)
        print(f"ingested {args.graph.relative_to(ROOT)}")
        for key, value in stats.items():
            print(f"  {key}: {value}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
