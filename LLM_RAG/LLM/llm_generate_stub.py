from pathlib import Path
import json

SEEDS = [
    {
        "name": "fluoroethylene carbonate",
        "family": "fluorinated carbonate",
        "smiles": "O=C1OCC(F)O1",
        "fluorine_pattern": "F on ethylene (alpha to carbonate)",
        "rationale": "Known SEI-former; benchmark for Na/Li.",
        "source": "seed:fallback",
    },
    {
        "name": "difluoroethyl methyl carbonate",
        "family": "fluorinated carbonate",
        "smiles": "COC(=O)OCC(F)F",
        "fluorine_pattern": "CHF2 on beta to carbonate",
        "rationale": "Test CF2/CHF2 effect on LUMO and viscosity.",
        "source": "seed:fallback",
    },
    {
        "name": "1,1,2-trifluoroethyl ether (DME analogue)",
        "family": "fluorinated ether",
        "smiles": "FC(F)C(OCCOC)F",
        "fluorine_pattern": "CF3-like around alpha carbon adjacent to ether",
        "rationale": "Probe electron-withdrawing near ether oxygen; volatility trade-off.",
        "source": "seed:fallback",
    },
    {
        "name": "trifluoromethyl ethyl sulfone",
        "family": "sulfone",
        "smiles": "FC(F)(F)CCS(=O)(=O)C",
        "fluorine_pattern": "CF3 on alpha position",
        "rationale": "High polarity; safety/oxidative stability candidate.",
        "source": "seed:fallback",
    },
    {
        "name": "2,2,2-trifluoroethyl acetonitrile",
        "family": "nitrile",
        "smiles": "N#CCC(OCC(F)(F)F)",
        "fluorine_pattern": "CF3 separated by ether linkage",
        "rationale": "Check nitrile + CF3 effect on dielectric and viscosity.",
        "source": "seed:fallback",
    },
]


def main():
    out = Path("data/raw/candidates_llm.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for it in SEEDS:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    print(f"wrote {len(SEEDS)} seed candidates to {out}")


if __name__ == "__main__":
    main()

