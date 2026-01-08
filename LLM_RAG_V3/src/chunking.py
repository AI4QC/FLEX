import os
from typing import Any, Dict, Iterable, List

import fitz  # PyMuPDF


def _iter_paragraphs_from_sections(
    sections: List[Dict[str, Any]],
) -> Iterable[Dict[str, Any]]:
    """
    Iterate over all paragraphs in a list of section dicts.
    """
    for sec in sections:
        sec_name = sec.get("name", "Section")
        for p in sec.get("paragraphs", []):
            yield {
                "section": sec_name,
                "id": p.get("id"),
                "text": p.get("text", ""),
            }


def _render_page_image(pdf_path: str, page_index: int, out_dir: str, prefix: str) -> str:
    """
    Render a single PDF page to a PNG image and return the image path.
    """
    doc = fitz.open(pdf_path)
    try:
        page = doc.load_page(page_index)
        pix = page.get_pixmap(dpi=150)
        os.makedirs(out_dir, exist_ok=True)
        img_path = os.path.join(out_dir, f"{prefix}_page{page_index+1}.png")
        pix.save(img_path)
        return img_path
    finally:
        doc.close()


def build_text_chunks(
    parsed_doc: Dict[str, Any],
    min_chars: int = 300,
    max_chars: int = 1500,
) -> List[Dict[str, Any]]:
    """
    Slice a parsed document (sections/tables/figures) into text chunks.

    Chunks are intended for RAG and LLM extraction, with target length
    controlled in the range [min_chars, max_chars].
    """
    doi = parsed_doc.get("doi") or parsed_doc.get("id") or parsed_doc.get("path", "")
    source = parsed_doc.get("source", "unknown")
    pdf_path = parsed_doc.get("path", "")

    paragraphs = list(_iter_paragraphs_from_sections(parsed_doc.get("sections", [])))

    chunks: List[Dict[str, Any]] = []
    buffer_text = ""
    buffer_meta: List[Dict[str, Any]] = []
    chunk_index = 0

    def flush_buffer():
        nonlocal buffer_text, buffer_meta, chunk_index
        if not buffer_text.strip():
            return
        chunk_index += 1
        chunk_id = f"{doi}_chunk_{chunk_index}"
        chunks.append(
            {
                "chunk_id": chunk_id,
                "doi": doi,
                "source": source,
                "text": buffer_text.strip(),
                "metadata": {
                    "paragraphs": buffer_meta,
                    "context_type": "text",
                },
            }
        )
        buffer_text = ""
        buffer_meta = []

    for para in paragraphs:
        text = para["text"]
        if not text:
            continue
        if len(buffer_text) + len(text) > max_chars and buffer_text:
            flush_buffer()
        buffer_text += (text + "\n")
        buffer_meta.append(
            {
                "section": para["section"],
                "paragraph_id": para["id"],
            }
        )
        if len(buffer_text) >= min_chars:
            flush_buffer()

    flush_buffer()

    # tables as separate chunks
    for tbl in parsed_doc.get("tables", []):
        content = tbl.get("content_text", "")
        if len(content) < 40:
            continue
        chunk_index += 1
        chunk_id = f"{doi}_table_{chunk_index}"
        chunks.append(
            {
                "chunk_id": chunk_id,
                "doi": doi,
                "source": source,
                "text": content,
                "metadata": {
                    "context_type": "table",
                    "table_id": tbl.get("id"),
                    "caption": tbl.get("caption"),
                },
            }
        )

    # figure captions as separate chunks; when a PDF path is available,
    # attach a rendered page image for potential multimodal analysis.
    page_image_cache: Dict[int, str] = {}
    has_pdf = isinstance(pdf_path, str) and pdf_path.lower().endswith(".pdf") and os.path.exists(
        pdf_path
    )

    for fig in parsed_doc.get("figures", []):
        caption = fig.get("caption", "")
        if len(caption) < 40:
            continue
        chunk_index += 1
        chunk_id = f"{doi}_figure_{chunk_index}"

        metadata: Dict[str, Any] = {
            "context_type": "figure",
            "figure_id": fig.get("id"),
        }

        # If image download for XML has already produced a local image_path,
        # propagate it so the extractor can call the multimodal model.
        if fig.get("image_path"):
            metadata["image_path"] = fig["image_path"]

        # If the parser discovered a direct image URL (e.g. from publisher
        # XML such as Springer), propagate it as a secondary hint.
        image_url = fig.get("image_url")
        if image_url:
            metadata["image_url"] = image_url

        page_index = fig.get("page")
        image_path = metadata.get("image_path")
        if has_pdf and isinstance(page_index, int):
            if page_index not in page_image_cache:
                out_dir = os.path.join(os.path.dirname(pdf_path), "figures")
                # use a filesystem-safe prefix
                prefix = str(doi).replace("/", "_").replace(":", "_")
                page_image_cache[page_index] = _render_page_image(
                    pdf_path, page_index, out_dir, prefix
                )
            image_path = image_path or page_image_cache[page_index]

        if image_path:
            metadata["image_path"] = image_path
            metadata["page_index"] = page_index

        chunks.append(
            {
                "chunk_id": chunk_id,
                "doi": doi,
                "source": source,
                "text": caption,
                "metadata": metadata,
            }
        )

    return chunks
