from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List

from .expansion_config import ExpansionConfig


logger = logging.getLogger(__name__)


try:
    import pubchempy as pcp  # type: ignore[import]

    HAS_PUBCHEMPY = True
except Exception as exc:  # pragma: no cover - environment specific
    HAS_PUBCHEMPY = False
    logger.warning("pubchempy is not available: %s", exc)


CAS_REGEX = re.compile(r"^\d{2,7}-\d{2}-\d$")


def _load_cache(path: Path) -> Dict[str, Dict]:
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:  # pragma: no cover
        logger.warning("Failed to load PubChem cache from %s: %s", path, exc)
        return {}


def _save_cache(cache: Dict[str, Dict], path: Path) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as exc:  # pragma: no cover
        logger.warning("Failed to save PubChem cache to %s: %s", path, exc)


def _extract_cas_number(compound) -> str | None:
    """
    Try to extract a CAS number from PubChem synonyms.
    """
    try:
        for syn in compound.synonyms or []:
            if CAS_REGEX.match(str(syn)):
                return str(syn)
    except Exception:
        return None
    return None


def query_pubchem_single(smiles: str, config: ExpansionConfig) -> Dict:
    """
    Query PubChem for a single canonical SMILES.
    """
    if not HAS_PUBCHEMPY:
        return {
            "has_pubchem": False,
            "cas_number": None,
            "has_vendor_info": False,
            "is_commercial": False,
        }

    for attempt in range(config.pubchem_max_retries):
        try:
            compounds = pcp.get_compounds(smiles, "smiles")
            if not compounds:
                return {
                    "has_pubchem": False,
                    "cas_number": None,
                    "has_vendor_info": False,
                    "is_commercial": False,
                }
            comp = compounds[0]
            cas_number = _extract_cas_number(comp)
            # We do not have a robust vendor flag here; keep it simple.
            has_vendor_info = cas_number is not None
            is_commercial = bool(cas_number)
            return {
                "has_pubchem": True,
                "cas_number": cas_number,
                "has_vendor_info": has_vendor_info,
                "is_commercial": is_commercial,
            }
        except Exception as exc:  # pragma: no cover - network specific
            logger.warning(
                "PubChem query failed for %s (attempt %d/%d): %s",
                smiles,
                attempt + 1,
                config.pubchem_max_retries,
                exc,
            )

    # Fallback if all retries failed
    return {
        "has_pubchem": False,
        "cas_number": None,
        "has_vendor_info": False,
        "is_commercial": False,
    }


def check_commercial_availability(
    smiles_list: List[str], config: ExpansionConfig
) -> Dict[str, Dict]:
    """
    Check commercial availability for a list of canonical SMILES.

    Returns a mapping from SMILES to a small information dictionary.
    """
    cache = _load_cache(config.pubchem_cache_json)
    results: Dict[str, Dict] = {}

    to_query: List[str] = []
    for smi in smiles_list:
        if smi in cache:
            results[smi] = cache[smi]
        else:
            to_query.append(smi)

    if not to_query:
        return results

    logger.info(
        "Querying PubChem for %d molecules (cache hit for %d).",
        len(to_query),
        len(results),
    )

    if not HAS_PUBCHEMPY:
        # All queried molecules will be non-commercial in this mode.
        for smi in to_query:
            res = query_pubchem_single(smi, config)
            cache[smi] = res
            results[smi] = res
        _save_cache(cache, config.pubchem_cache_json)
        return results

    with ThreadPoolExecutor(max_workers=config.max_pubchem_workers) as executor:
        future_to_smiles = {
            executor.submit(query_pubchem_single, smi, config): smi
            for smi in to_query
        }
        iterator = as_completed(future_to_smiles)
        # Optional progress bar over PubChem queries.
        try:
            from tqdm import tqdm  # type: ignore[import]

            iterator = tqdm(iterator, total=len(to_query), desc="PubChem queries")
        except Exception:
            pass

        for future in iterator:
            smi = future_to_smiles[future]
            try:
                res = future.result()
            except Exception as exc:  # pragma: no cover
                logger.warning("PubChem query crashed for %s: %s", smi, exc)
                res = {
                    "has_pubchem": False,
                    "cas_number": None,
                    "has_vendor_info": False,
                    "is_commercial": False,
                }
            cache[smi] = res
            results[smi] = res

    _save_cache(cache, config.pubchem_cache_json)
    return results

