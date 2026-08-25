from __future__ import annotations

import json
import http.client
import logging
import ssl
import time
import threading
from dataclasses import dataclass
from typing import Any, Dict, List
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen

from .config import GenerationConfig
from .io_utils import append_jsonl, path_exists, read_jsonl


PUBCHEM_BASE_URL = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound"
TRANSIENT_HTTP_CODES = {408, 409, 429, 500, 502, 503, 504}
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PubChemValidationResult:
    status: str
    cids: List[int]
    error: str = ""
    query_smiles: str = ""
    checked: bool = False


def pubchem_validation_enabled(config: GenerationConfig) -> bool:
    mode = str(getattr(config, "pubchem_validation", "auto")).lower()
    if mode == "on":
        return True
    if mode == "off":
        return False
    return str(config.generator_backend).lower() == "llm"


def _cache_path(config: GenerationConfig):
    return config.output_dir / "pubchem" / "pubchem_cache.jsonl"


def _pending_log_path(config: GenerationConfig):
    return config.output_dir / "pubchem" / "pubchem_pending.jsonl"


def _load_cache(config: GenerationConfig) -> Dict[str, PubChemValidationResult]:
    cache: Dict[str, PubChemValidationResult] = {}
    for row in read_jsonl(_cache_path(config)):
        smiles = str(row.get("query_smiles", "")).strip()
        status = str(row.get("status", "")).strip()
        if smiles and status in {"found", "not_found"}:
            cache[smiles] = PubChemValidationResult(
                status=status,
                cids=[int(cid) for cid in row.get("cids", []) if str(cid).isdigit()],
                error=str(row.get("error", "")),
                query_smiles=smiles,
                checked=True,
            )
    return cache


def _write_cache_result(config: GenerationConfig, result: PubChemValidationResult) -> None:
    if result.status not in {"found", "not_found"}:
        return
    append_jsonl(
        {
            "query_smiles": result.query_smiles,
            "status": result.status,
            "cids": result.cids,
            "error": result.error,
        },
        _cache_path(config),
    )


def _write_pending_result(config: GenerationConfig, result: PubChemValidationResult) -> None:
    append_jsonl(
        {
            "query_smiles": result.query_smiles,
            "status": result.status,
            "cids": result.cids,
            "error": result.error,
        },
        _pending_log_path(config),
    )


def _parse_cids(payload: Dict[str, Any]) -> List[int]:
    identifier_list = payload.get("IdentifierList", {})
    cids = identifier_list.get("CID", [])
    parsed: List[int] = []
    for cid in cids:
        try:
            parsed.append(int(cid))
        except (TypeError, ValueError):
            continue
    return parsed


def query_pubchem_cids(smiles: str, config: GenerationConfig) -> PubChemValidationResult:
    encoded_smiles = quote(smiles.strip(), safe="")
    url = (
        f"{PUBCHEM_BASE_URL}/fastidentity/smiles/{encoded_smiles}/cids/JSON"
        "?identity_type=same_connectivity&MaxRecords=5"
    )
    max_attempts = max(1, int(config.pubchem_max_retries) + 1)
    timeout = max(1.0, float(config.pubchem_timeout_sec))
    last_error = ""

    for attempt in range(1, max_attempts + 1):
        try:
            with urlopen(url, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            cids = _parse_cids(payload)
            if cids:
                return PubChemValidationResult(
                    status="found",
                    cids=cids,
                    query_smiles=smiles,
                    checked=True,
                )
            return PubChemValidationResult(
                status="not_found",
                cids=[],
                query_smiles=smiles,
                checked=True,
            )
        except HTTPError as exc:
            if exc.code == 404:
                return PubChemValidationResult(
                    status="not_found",
                    cids=[],
                    error=f"HTTP {exc.code}",
                    query_smiles=smiles,
                    checked=True,
                )
            last_error = f"HTTP {exc.code}"
            if exc.code not in TRANSIENT_HTTP_CODES:
                return PubChemValidationResult(
                    status="pending",
                    cids=[],
                    error=last_error,
                    query_smiles=smiles,
                    checked=True,
                )
        except (
            URLError,
            TimeoutError,
            json.JSONDecodeError,
            http.client.HTTPException,
            ssl.SSLError,
            OSError,
        ) as exc:
            last_error = str(exc)

        if attempt < max_attempts:
            time.sleep(max(0.0, float(config.pubchem_rate_limit_sec)) * attempt)

    return PubChemValidationResult(
        status="pending",
        cids=[],
        error=last_error or "PubChem request failed",
        query_smiles=smiles,
        checked=True,
    )


class PubChemValidator:
    def __init__(self, config: GenerationConfig):
        self.config = config
        self.enabled = pubchem_validation_enabled(config)
        self.cache = _load_cache(config) if path_exists(_cache_path(config)) else {}
        self._new_cache: Dict[str, PubChemValidationResult] = {}
        self._transient_error_streak = 0
        self._circuit_open_until = 0.0
        self._lock = threading.Lock()
        self._rate_lock = threading.Lock()
        self._next_query_at = 0.0

    def circuit_is_open(self) -> bool:
        return time.time() < self._circuit_open_until

    def _pending_due_to_circuit(self, query_smiles: str) -> PubChemValidationResult:
        remaining = max(0, int(self._circuit_open_until - time.time()))
        return PubChemValidationResult(
            status="pending",
            cids=[],
            error=f"pubchem_circuit_open_retry_after_{remaining}s",
            query_smiles=query_smiles,
            checked=True,
        )

    def _record_network_result(self, result: PubChemValidationResult) -> None:
        if result.status in {"found", "not_found"}:
            self._transient_error_streak = 0
            return
        if result.status != "pending":
            return
        error_text = str(result.error)
        transient_markers = ("HTTP 408", "HTTP 409", "HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504")
        if not any(marker in error_text for marker in transient_markers):
            return
        self._transient_error_streak += 1
        threshold = int(getattr(self.config, "pubchem_circuit_breaker_errors", 0))
        if threshold > 0 and self._transient_error_streak >= threshold:
            cooldown = max(0.0, float(getattr(self.config, "pubchem_circuit_breaker_cooldown_sec", 0.0)))
            self._circuit_open_until = time.time() + cooldown
            self._transient_error_streak = 0
            logger.warning(
                "PubChem circuit breaker opened for %.1f seconds after %d consecutive transient errors.",
                cooldown,
                threshold,
            )

    def validate(self, smiles: str, local_rule_pass: bool) -> PubChemValidationResult:
        query_smiles = smiles.strip()
        if not self.enabled:
            return PubChemValidationResult(
                status="skipped_disabled",
                cids=[],
                query_smiles=query_smiles,
                checked=False,
            )
        if not local_rule_pass or not query_smiles:
            return PubChemValidationResult(
                status="skipped_local_fail",
                cids=[],
                query_smiles=query_smiles,
                checked=False,
            )
        with self._lock:
            if query_smiles in self._new_cache:
                return self._new_cache[query_smiles]
            if query_smiles in self.cache:
                return self.cache[query_smiles]
        if self.circuit_is_open():
            result = self._pending_due_to_circuit(query_smiles)
            with self._lock:
                _write_pending_result(self.config, result)
            return result

        self._wait_for_rate_limit()
        result = query_pubchem_cids(query_smiles, self.config)
        with self._lock:
            self._record_network_result(result)
            if result.status in {"found", "not_found"}:
                self.cache[query_smiles] = result
                self._new_cache[query_smiles] = result
                _write_cache_result(self.config, result)
            elif result.status == "pending":
                _write_pending_result(self.config, result)
        return result

    def _wait_for_rate_limit(self) -> None:
        interval = max(0.0, float(getattr(self.config, "pubchem_rate_limit_sec", 0.0)))
        if interval <= 0:
            return
        with self._rate_lock:
            now = time.monotonic()
            wait = self._next_query_at - now
            if wait > 0:
                time.sleep(wait)
                now = time.monotonic()
            self._next_query_at = now + interval
