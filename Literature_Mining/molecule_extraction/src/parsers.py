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
    Extracts figure IDs (e.g., 'gr1') for subsequent image downloading.
    """
    text = _read_file(xml_path)
    soup = BeautifulSoup(text, "xml")

    sections: List[Dict[str, Any]] = []
    tables: List[Dict[str, Any]] = []
    figures: List[Dict[str, Any]] = []

    # --- 1. Extract Text Sections ---
    body = soup.find("body")
    if body:
        current_section_name = "Body"
        current_paragraphs: List[Dict[str, Any]] = []
        para_id = 0

        for elem in body.descendants:
            name = getattr(elem, "name", None)
            if name in ("sec", "section"):
                # Flush previous paragraphs if any
                if current_paragraphs:
                    sections.append(
                        {"name": current_section_name, "paragraphs": current_paragraphs}
                    )
                    current_paragraphs = []
                # Update section title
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

    # --- 2. Extract Tables ---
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

    # --- 3. Extract Figures & Image References ---
    for idx, fig in enumerate(soup.find_all("fig"), start=1):
        fig_id = fig.get("id", f"fig{idx}")

        # Extract Caption
        caption_tag = fig.find("caption")
        caption = caption_tag.get_text(" ", strip=True) if caption_tag else ""

        # Extract Image Reference (gr1, gr2, etc.)
        # Structure is usually: <graphic xlink:href="gr1"/>
        graphic_node = fig.find("graphic")
        image_ref = None
        if graphic_node:
            # Try xlink:href first (namespaced), then href fallback
            image_ref = graphic_node.get("xlink:href") or graphic_node.get("href")

        figures.append(
            {
                "id": fig_id,
                "caption": caption,
                "image_ref": image_ref,  # This ID is needed for Elsevier API
                "source_type": "elsevier_xml",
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
    Extracts image URLs or file references.
    """
    text = _read_file(xml_path)
    soup = BeautifulSoup(text, "xml")

    sections: List[Dict[str, Any]] = []
    tables: List[Dict[str, Any]] = []
    figures: List[Dict[str, Any]] = []

    # --- 1. Extract Text Sections ---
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

    # --- 2. Extract Tables ---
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

    # --- 3. Extract Figures & Image URLs ---
    # Springer tags are typically PascalCase: Figure, MediaObject, ImageObject
    for idx, fig in enumerate(soup.find_all("Figure"), start=1):
        fig_id = fig.get("ID", f"fig{idx}")

        # Extract Caption
        caption_tag = fig.find("Caption") or fig.find("caption")
        caption = caption_tag.get_text(" ", strip=True) if caption_tag else ""

        # Extract Image URL/Path
        # Structure: <MediaObject> -> <ImageObject> -> FileRef="..."
        image_url = None
        media_obj = fig.find("MediaObject")
        if media_obj:
            img_obj = media_obj.find("ImageObject")
            if img_obj:
                image_url = img_obj.get("FileRef") or img_obj.get("xlink:href")

        figures.append(
            {
                "id": fig_id,
                "caption": caption,
                "image_url": image_url,  # Springer often provides full URL or relative path
                "source_type": "springer_xml",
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
    Parse a Wiley (or generic) PDF file into a text-based document structure.

    In addition to paragraphs, this parser also tries to detect figure captions
    on each page (lines starting with 'Fig.' or 'Figure'), so that downstream
    components can decide whether to run image-based analysis on the
    corresponding pages.
    """
    doc = fitz.open(pdf_path)

    full_text_parts: List[str] = []
    figures: List[Dict[str, Any]] = []

    for page_index, page in enumerate(doc):
        text = page.get_text()
        full_text_parts.append(text)

        # Heuristic: detect figure captions as lines starting with 'Fig.' or 'Figure'.
        lines = [ln.strip() for ln in text.splitlines()]
        for line in lines:
            if not line or len(line) < 20:
                continue
            lower = line.lower()
            if lower.startswith("fig.") or lower.startswith("figure "):
                figures.append(
                    {
                        "id": f"fig{len(figures)+1}",
                        "caption": line,
                        "page": page_index,
                    }
                )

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
        "figures": figures,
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
