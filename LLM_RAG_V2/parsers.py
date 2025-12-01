import json
import logging
import os
from typing import Any, Dict, List

import fitz  # PyMuPDF
from bs4 import BeautifulSoup


logger = logging.getLogger(__name__)


def _read_file(path: str, encoding: str = "utf-8") -> str:
    with open(path, "r", encoding=encoding, errors="ignore") as f:
        return f.read()


def parse_elsevier_xml(xml_path: str) -> Dict[str, Any]:
    """
    Parse an Elsevier XML file into a unified document structure.

    I follow a generic strategy based on <body>/<sec>/<p>, <table> and <fig> tags.
    The exact tag hierarchy varies by journal, so this is intentionally robust
    rather than highly specialized.
    """
    text = _read_file(xml_path)
    soup = BeautifulSoup(text, "xml")

    sections: List[Dict[str, Any]] = []
    tables: List[Dict[str, Any]] = []
    figures: List[Dict[str, Any]] = []

    body = soup.find("body")
    if body:
        current_section_name = "Body"
        current_paragraphs: List[Dict[str, Any]] = []
        para_id = 0

        for elem in body.descendants:
            name = getattr(elem, "name", None)
            if name in ("sec", "section"):
                if current_paragraphs:
                    sections.append(
                        {"name": current_section_name, "paragraphs": current_paragraphs}
                    )
                    current_paragraphs = []
                title_tag = elem.find("title")
                current_section_name = (
                    title_tag.get_text(strip=True) if title_tag else "Section"
                )
            elif name == "p":
                p_text = elem.get_text(" ", strip=True)
                if len(p_text) < 40:
                    continue
                para_id += 1
                current_paragraphs.append(
                    {"id": f"{current_section_name}_p{para_id}", "text": p_text}
                )

        if current_paragraphs:
            sections.append({"name": current_section_name, "paragraphs": current_paragraphs})

    for idx, tbl in enumerate(soup.find_all("table"), start=1):
        caption_tag = tbl.find("caption")
        caption = caption_tag.get_text(" ", strip=True) if caption_tag else ""
        tables.append(
            {
                "id": f"table{idx}",
                "caption": caption,
                "content_text": tbl.get_text(" ", strip=True),
            }
        )

    for idx, fig in enumerate(soup.find_all("fig"), start=1):
        caption_tag = fig.find("caption")
        caption = caption_tag.get_text(" ", strip=True) if caption_tag else ""
        figures.append(
            {
                "id": f"fig{idx}",
                "caption": caption,
                "has_graphical_abstract": "abstract-graphical" in fig.get("class", []),
            }
        )

    return {
        "source": "elsevier",
        "path": xml_path,
        "sections": sections,
        "tables": tables,
        "figures": figures,
    }


def parse_springer_xml(xml_path: str) -> Dict[str, Any]:
    """
    Parse a Springer XML/PAM file into the same unified structure.
    """
    text = _read_file(xml_path)
    soup = BeautifulSoup(text, "xml")

    sections: List[Dict[str, Any]] = []
    tables: List[Dict[str, Any]] = []
    figures: List[Dict[str, Any]] = []

    body = soup.find("Body") or soup.find("body")
    if body:
        current_section_name = "Body"
        current_paragraphs: List[Dict[str, Any]] = []
        para_id = 0

        for elem in body.descendants:
            name = getattr(elem, "name", None)
            if name in ("Sec", "sec", "Section", "section"):
                if current_paragraphs:
                    sections.append(
                        {"name": current_section_name, "paragraphs": current_paragraphs}
                    )
                    current_paragraphs = []
                title_tag = elem.find("Heading") or elem.find("title")
                current_section_name = (
                    title_tag.get_text(strip=True) if title_tag else "Section"
                )
            elif name in ("Para", "p"):
                p_text = elem.get_text(" ", strip=True)
                if len(p_text) < 40:
                    continue
                para_id += 1
                current_paragraphs.append(
                    {"id": f"{current_section_name}_p{para_id}", "text": p_text}
                )

        if current_paragraphs:
            sections.append({"name": current_section_name, "paragraphs": current_paragraphs})

    for idx, tbl in enumerate(soup.find_all("Table"), start=1):
        caption_tag = tbl.find("Caption") or tbl.find("caption")
        caption = caption_tag.get_text(" ", strip=True) if caption_tag else ""
        tables.append(
            {
                "id": f"table{idx}",
                "caption": caption,
                "content_text": tbl.get_text(" ", strip=True),
            }
        )

    for idx, fig in enumerate(soup.find_all("Figure"), start=1):
        caption_tag = fig.find("Caption") or fig.find("caption")
        caption = caption_tag.get_text(" ", strip=True) if caption_tag else ""
        figures.append(
            {
                "id": f"fig{idx}",
                "caption": caption,
                "has_graphical_abstract": False,
            }
        )

    return {
        "source": "springer",
        "path": xml_path,
        "sections": sections,
        "tables": tables,
        "figures": figures,
    }


def parse_wiley_pdf(pdf_path: str) -> Dict[str, Any]:
    """
    Parse a Wiley PDF file into a simple text-based document structure.

    I extract full text page by page via PyMuPDF and then split it into
    coarse paragraphs, which is sufficient for LLM-based extraction.
    """
    doc = fitz.open(pdf_path)
    full_text_parts: List[str] = []
    for page in doc:
        full_text_parts.append(page.get_text())
    full_text = "\n".join(full_text_parts)

    paragraphs = [p.strip() for p in full_text.split("\n\n") if len(p.strip()) > 60]

    sections = [
        {
            "name": "FullText",
            "paragraphs": [
                {"id": f"p{i+1}", "text": para} for i, para in enumerate(paragraphs)
            ],
        }
    ]
    return {
        "source": "wiley",
        "path": pdf_path,
        "sections": sections,
        "tables": [],
        "figures": [],
    }


def save_parsed_document(parsed: Dict[str, Any], out_path: str) -> None:
    """
    Save a parsed document dict to disk as JSON.
    """
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(parsed, f, ensure_ascii=False, indent=2)


def load_parsed_document(path: str) -> Dict[str, Any]:
    """
    Load a parsed document JSON file from disk.
    """
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

