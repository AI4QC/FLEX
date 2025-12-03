import logging
import os
import time
from typing import Dict, Optional

import requests

from .config import USER_AGENT


logger = logging.getLogger(__name__)


class PublisherTDMDownloader:
    """
    Downloader for full-text content via publisher TDM APIs.

    I currently support three major publishers: Elsevier, Springer and Wiley.
    Endpoints and parameters may change over time, so I always double-check
    against my institutional TDM agreements and the official API docs.
    """

    def __init__(
        self,
        api_keys: Dict[str, str],
        request_interval: float = 2.0,
        timeout: float = 30.0,
    ) -> None:
        self.api_keys = api_keys
        self.request_interval = request_interval
        self.timeout = timeout

    @staticmethod
    def _ensure_dir(path: str) -> None:
        os.makedirs(path, exist_ok=True)

    @staticmethod
    def _sanitize_doi(doi: str) -> str:
        return doi.replace("/", "_").replace(":", "_")

    def _get(self, url: str, headers: Dict[str, str]) -> Optional[requests.Response]:
        """
        Thin wrapper around requests.get with logging and rate limiting.
        """
        try:
            resp = requests.get(url, headers=headers, timeout=self.timeout)
            if resp.status_code == 200:
                return resp
            logger.warning("GET %s failed: %s %s", url, resp.status_code, resp.text[:200])
            return None
        except Exception as exc:
            logger.error("Error requesting %s: %s", url, exc)
            return None
        finally:
            time.sleep(self.request_interval)

    def download_elsevier_xml(self, doi: str, out_dir: str = "raw/elsevier/xml") -> Optional[str]:
        """
        Download Elsevier full text as XML via the text-mining API.
        """
        api_key = self.api_keys.get("elsevier")
        if not api_key:
            logger.error("Elsevier API key not found in api_keys.")
            return None

        self._ensure_dir(out_dir)
        safe_doi = self._sanitize_doi(doi)
        out_path = os.path.join(out_dir, f"{safe_doi}.xml")
        if os.path.exists(out_path):
            logger.info("Elsevier XML already exists for %s -> %s", doi, out_path)
            return out_path

        url = f"https://api.elsevier.com/content/article/doi/{doi}"
        headers = {
            "User-Agent": USER_AGENT,
            "X-ELS-APIKey": api_key,
            "Accept": "text/xml",
        }
        resp = self._get(url, headers)
        if not resp:
            return None

        with open(out_path, "w", encoding="utf-8") as f:
            f.write(resp.text)
        logger.info("Saved Elsevier XML for %s -> %s", doi, out_path)
        return out_path

    def download_springer_xml(
        self, doi: str, out_dir: str = "raw/springer/xml"
    ) -> Optional[str]:
        """
        Download Springer XML or structured metadata for a DOI.
        """
        api_key = self.api_keys.get("spring nature") or self.api_keys.get("springer")
        if not api_key:
            logger.error("Springer API key not found in api_keys.")
            return None

        self._ensure_dir(out_dir)
        safe_doi = self._sanitize_doi(doi)
        out_path = os.path.join(out_dir, f"{safe_doi}.xml")
        if os.path.exists(out_path):
            logger.info("Springer XML already exists for %s -> %s", doi, out_path)
            return out_path

        url = (
            "https://api.springernature.com/meta/v2/pam?"
            f"q=doi:{doi}&api_key={api_key}"
        )
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/xml",
        }
        resp = self._get(url, headers)
        if not resp:
            return None

        with open(out_path, "w", encoding="utf-8") as f:
            f.write(resp.text)
        logger.info("Saved Springer XML/meta for %s -> %s", doi, out_path)
        return out_path

    def download_wiley_pdf(
        self, doi: str, out_dir: str = "raw/wiley/pdf"
    ) -> Optional[str]:
        """
        Download Wiley full text as PDF via their TDM interface.

        The reference implementation in WileyAPI.ipynb uses:
            http://api.wiley.com/onlinelibrary/tdm/v1/articles/{encoded_doi}
        with a header:
            Wiley-TDM-Client-Token: <token>

        Here I follow the same pattern and expect the Wiley token to be stored
        in api_keys under the key 'wiley'.
        """
        token = self.api_keys.get("wiley")
        if not token:
            logger.error("Wiley TDM token not found in api_keys (key 'wiley').")
            return None

        self._ensure_dir(out_dir)
        safe_name = self._sanitize_doi(doi)
        out_path = os.path.join(out_dir, f"{safe_name}.pdf")
        if os.path.exists(out_path):
            logger.info("Wiley PDF already exists for %s -> %s", doi, out_path)
            return out_path

        # Encode DOI for URL path component, matching the notebook implementation.
        import urllib.parse

        encoded_doi = urllib.parse.quote(doi, safe="")
        url = f"http://api.wiley.com/onlinelibrary/tdm/v1/articles/{encoded_doi}"
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/pdf",
            "Wiley-TDM-Client-Token": token,
        }
        resp = self._get(url, headers)
        if not resp:
            return None

        with open(out_path, "wb") as f:
            f.write(resp.content)
        logger.info("Saved Wiley PDF for %s -> %s", doi, out_path)
        return out_path
