"""Load the complete processed DFT export into the FLEX Webapp database."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Webapp.backend.flex_api.db import Base, SessionLocal, engine  # noqa: E402
from Webapp.backend.flex_api.dft_ingest import ingest_dft  # noqa: E402


DEFAULT_DFT = (
    ROOT
    / "LLM_Virtual_Screening"
    / "data"
    / "dft_labels"
    / "processed"
    / "dft_labels_24327_webapp.csv"
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dft", type=Path, default=DEFAULT_DFT)
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        stats = ingest_dft(session, args.dft)
        print(f"ingested {args.dft.relative_to(ROOT)}")
        for key, value in stats.items():
            print(f"  {key}: {value}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
