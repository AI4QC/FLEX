import json
from pathlib import Path
from typing import List, Tuple
from urllib.parse import quote
from urllib.request import urlopen
from urllib.error import URLError, HTTPError

from config import logger


class PubChemSMILESFetcher:
    @staticmethod
    def _fetch_smiles_by_name(name: str, use_isomeric: bool, timeout: int = 20) -> str:
        property_name = "IsomericSMILES" if use_isomeric else "CanonicalSMILES"
        encoded_name = quote(name.strip())
        url = (
            "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
            f"{encoded_name}/property/{property_name}/JSON"
        )

        try:
            with urlopen(url, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
            return ""

        try:
            props = payload["PropertyTable"]["Properties"]
            if not props:
                return ""
            row = props[0]
            value = (
                row.get(property_name)
                or row.get("SMILES")
                or row.get("ConnectivitySMILES")
                or row.get("CanonicalSMILES")
                or row.get("IsomericSMILES")
            )
            return str(value).strip() if value else ""
        except Exception:
            return ""

    @staticmethod
    def read_names(names_file: Path) -> List[str]:
        names = []
        with open(names_file, "r", encoding="utf-8") as f:
            for line in f:
                text = line.strip()
                if not text or text.startswith("#"):
                    continue
                names.append(text)
        return names

    @classmethod
    def fetch_to_smi(
        cls,
        names_file: Path,
        output_smi: Path,
        use_isomeric: bool = True,
        overwrite: bool = False,
    ) -> Tuple[int, int]:
        if output_smi.exists() and not overwrite:
            raise FileExistsError(
                f"Output already exists: {output_smi}. Use overwrite=True to replace."
            )

        names = cls.read_names(names_file)
        output_smi.parent.mkdir(parents=True, exist_ok=True)

        ok, fail = 0, 0
        with open(output_smi, "w", encoding="utf-8") as out:
            for name in names:
                smiles = cls._fetch_smiles_by_name(name, use_isomeric=use_isomeric)
                if smiles:
                    out.write(f"{smiles} {name}\n")
                    ok += 1
                else:
                    fail += 1
                    logger.warning(f"[SMILES] Not found from PubChem: {name}")

        logger.info(
            f"[SMILES] Finished. success={ok}, failed={fail}, output={output_smi}"
        )
        return ok, fail
