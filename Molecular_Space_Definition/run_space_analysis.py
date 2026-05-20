import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


from Molecular_Space_Definition.scripts.analysis.space_analysis import main


if __name__ == "__main__":
    main()
