from __future__ import annotations

import json
import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

logger = logging.getLogger(__name__)

PDF_MAX_SIZE_MB = 50
PDF_MAX_PAGES = 100


def discover_files(input_dir: Path, patterns: List[str], recursive: bool) -> List[Path]:
    files: List[Path] = []
    for pattern in patterns:
        hits = input_dir.rglob(pattern) if recursive else input_dir.glob(pattern)
        files.extend(list(hits))
    # De-duplicate while preserving stable order.
    uniq = sorted(set(files))
    return [p for p in uniq if p.is_file()]


def read_text_from_file(path: Path) -> Tuple[str, Dict]:
    ext = path.suffix.lower()
    meta = {"path": str(path), "ext": ext}
    try:
        if ext == ".xml":
            return _read_xml(path), meta
        if ext == ".pdf":
            return _read_pdf(path), meta
        if ext in {".md", ".txt"}:
            return path.read_text(encoding="utf-8", errors="ignore"), meta
        if ext == ".json":
            return _read_json(path), meta
        return "", {**meta, "warning": "unsupported extension"}
    except Exception as exc:
        logger.debug("read_text_from_file error for %s: %s", path, exc)
        return "", {**meta, "error": str(exc)}


def _read_xml(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    try:
        root = ET.fromstring(raw)
        text = " ".join(root.itertext())
        return _normalize_ws(text)
    except ET.ParseError:
        stripped = re.sub(r"<[^>]+>", " ", raw)
        return _normalize_ws(stripped)


def _read_pdf(path: Path) -> str:
    try:
        with open(path, "rb") as f:
            header = f.read(8)
        if b"%PDF" not in header:
            logger.debug("Skipping non-PDF file: %s", path.name)
            return ""
    except Exception:
        return ""

    file_size_mb = path.stat().st_size / (1024 * 1024)
    if file_size_mb > PDF_MAX_SIZE_MB:
        logger.debug("Skipping oversized PDF (%.1f MB): %s", file_size_mb, path.name)
        return ""

    text = _read_pdf_fitz(path)
    if text is not None:
        return text
    return _read_pdf_pypdf(path)


def _read_pdf_fitz(path: Path) -> str | None:
    """Extract PDF text with PyMuPDF. It is usually faster than pypdf."""
    try:
        import pymupdf
    except ImportError:
        return None

    try:
        doc = pymupdf.open(str(path))
        pages = []
        num_pages = min(len(doc), PDF_MAX_PAGES)
        for i in range(num_pages):
            pages.append(doc[i].get_text())
        doc.close()
        return _normalize_ws("\n".join(pages))
    except Exception as exc:
        logger.debug("PyMuPDF extraction failed for %s: %s", path.name, exc)
        return ""


def _read_pdf_pypdf(path: Path) -> str:
    """Extract PDF text with pypdf as a slower fallback."""
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        logger.warning(
            "Neither pypdf nor PyMuPDF is installed; cannot process PDFs. "
            "Run: pip install PyMuPDF"
        )
        return ""

    try:
        logging.getLogger("pypdf").setLevel(logging.CRITICAL)
        reader = PdfReader(str(path))
        pages = []
        num_pages = min(len(reader.pages), PDF_MAX_PAGES)
        for i in range(num_pages):
            try:
                pages.append(reader.pages[i].extract_text() or "")
            except Exception:
                continue
        return _normalize_ws("\n".join(pages))
    except Exception:
        return ""


def _read_json(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    data = json.loads(raw)
    if isinstance(data, dict):
        chunks: List[str] = []
        for key in ("title", "article title", "abstract", "body", "content"):
            if key in data:
                chunks.append(_json_to_text(data[key]))
        if chunks:
            return _normalize_ws("\n".join(chunks))
    return _normalize_ws(_json_to_text(data))


def _json_to_text(obj) -> str:
    if obj is None:
        return ""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, (int, float, bool)):
        return str(obj)
    if isinstance(obj, list):
        return " ".join(_json_to_text(x) for x in obj)
    if isinstance(obj, dict):
        return " ".join(_json_to_text(v) for v in obj.values())
    return str(obj)


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def contains_prefilter_keyword(text: str, keywords: Iterable[str]) -> bool:
    t = text.lower()
    return any(k.lower() in t for k in keywords)
