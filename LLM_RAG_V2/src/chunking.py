from typing import Any, Dict, Iterable, List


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

    # figure captions as separate chunks
    for fig in parsed_doc.get("figures", []):
        caption = fig.get("caption", "")
        if len(caption) < 40:
            continue
        chunk_index += 1
        chunk_id = f"{doi}_figure_{chunk_index}"
        chunks.append(
            {
                "chunk_id": chunk_id,
                "doi": doi,
                "source": source,
                "text": caption,
                "metadata": {
                    "context_type": "figure",
                    "figure_id": fig.get("id"),
                },
            }
        )

    return chunks

