import base64
import logging
import mimetypes
from typing import Any, Dict, Iterable, List

from .llm_siliconflow import (
    call_siliconflow_image,
    call_siliconflow_text,
    safe_parse_json_array,
)


logger = logging.getLogger(__name__)


TEXT_SYSTEM_PROMPT = (
    "You are an expert assistant in electrolyte chemistry and organofluorine compounds. "
    "Your task is to read text fragments from electrolyte-related papers, identify "
    "fluorinated electrolyte molecules (solvents, co-solvents, additives, etc.; do not treat lithium or sodium salts as molecules to extract), "
    "and extract their names, SMILES and reported properties. "
    "If there is no relevant molecule, return an empty JSON array. "
    "All output must be strict JSON (UTF-8, no comments)."
)


def text_wrap(text: str, max_len: int = 4000) -> str:
    """
    Truncate long text to keep prompts reasonably sized.
    """
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[:max_len] + "\n...[truncated]..."


def build_text_user_prompt(
    chunk_text: str,
    chunk_metadata: Dict[str, Any],
    context_type: str = "text",
) -> str:
    """
    Build the user prompt for a single text chunk.
    """
    meta_str = f"metadata: {chunk_metadata}"

    # Base extraction instructions (shared across text/table/figure)
    instructions = (
        "You are an expert in electrochemistry and materials science information extraction. "
        "Your task is to analyze the provided content and extract structured data for Fluorinated Electrolyte Molecules "
        "(including fluorinated solvents, co-solvents, and additives).\n\n"
        "**Strict Filtering Rules:**\n"
        "1. Extract ONLY molecules that contain Fluorine atoms in their structure.\n"
        "2. EXCLUDE inorganic salts (e.g., LiPF6, LiFSI, NaPF6, LiDFOB).\n"
        "3. EXCLUDE non-fluorinated standard solvents (e.g., EC, DMC, EMC) unless they are fluorinated or explicitly modified.\n\n"
        "For each identified fluorinated molecule, return a JSON object with the following fields. "
        "Use null if specific information is not found. Do not guess values.\n\n"
        "### 1. Identity & Structure\n"
        "- molecule_name_raw: String. Name/abbreviation exactly as written in the paper.\n"
        "- molecule_name_full: String. Full chemical name in English. Expand abbreviations (e.g., 'FEC') only if standard or defined in the text or figure labels.\n"
        "- smiles: String. The SMILES string. CAUTION: Only output if explicitly mentioned or if you are 100% confident in the common abbreviation. If uncertain, return null.\n"
        "- role: String. Inferred role: 'solvent', 'co-solvent', 'additive', or 'other'.\n"
        "- fluorination_sites: String. Description of where the fluorine is attached (e.g., 'fluorinated on the beta-carbon'). Return null if not described.\n\n"
        "### 2. Electronic Properties\n"
        "- homo_eV: Number. Highest Occupied Molecular Orbital energy (value only).\n"
        "- lumo_eV: Number. Lowest Unoccupied Molecular Orbital energy (value only).\n"
        "- band_gap_eV: Number. Energy gap value.\n"
        "- esp_description: String. One-sentence summary of Electrostatic Potential (ESP) analysis if present.\n\n"
        "### 3. Physical Properties (extract value, unit, and condition separately)\n"
        "// Use the object format: {\"value\": Number, \"unit\": String, \"condition\": String (e.g., '25 deg C')}\n"
        "- melting_point: Object. e.g., {\"value\": -10, \"unit\": \"C\", \"condition\": null}.\n"
        "- boiling_point: Object.\n"
        "- flash_point: Object.\n"
        "- viscosity: Object. Often in cP or mPa.s.\n"
        "- conductivity: Object. Often in mS/cm.\n"
        "- dielectric_constant: Object. Value only; unit is usually null.\n"
        "- density: Object. Often in g/cm3.\n\n"
        "### 4. Meta Data\n"
        "- evidence_text: String. Key sentence(s) supporting the extraction.\n"
        "- section_inferred: String. e.g., 'Introduction', 'Results', 'Table 1'.\n"
        f"- context_type: String. Fixed value: \"{context_type}\".\n"
        "- llm_confidence: Number. 0.0 to 1.0. Subjective confidence in the molecule identification.\n\n"
    )

    # Context-specific preamble: tell the model how to use the content.
    if context_type == "figure":
        instructions += (
            "The following content corresponds to a FIGURE from a scientific paper that may contain chemical structures. "
            "You MUST treat this as a multimodal OCR + chemical structure task:\n"
            "1. READ ALL TEXT LABELS visible in the figure (inside or near the structures), such as 'FEC', 'DFEC', 'TFPC', or full English names.\n"
            "2. Associate each text label with the corresponding chemical structure in the figure.\n"
            "3. Extract fluorinated electrolyte molecules based on these labels, even if they are not mentioned in the caption text.\n"
            "4. Ignore generic panel markers like '(a)', '(b)', unless they are part of a molecule name.\n\n"
        )
    elif context_type == "table":
        instructions += (
            "The following content corresponds to a TABLE from a scientific paper. "
            "Read it row by row and extract fluorinated electrolyte molecules and their properties from the table cells.\n\n"
        )
    else:
        instructions += (
            "The following content is continuous TEXT from a scientific paper (paragraphs).\n\n"
        )

    instructions += (
        "Output Format: Return ONLY a valid JSON array containing these objects. "
        "No Markdown formatting, no code fences, and no explanatory commentary.\n"
    )
    return f"{instructions}\n{meta_str}\n\nText fragment:\n{text_wrap(chunk_text)}"


def _is_figure_caption_relevant(caption: str) -> bool:
    """
    Heuristic check: decide whether a figure caption likely contains
    molecular structures or molecular-level properties rather than
    pure spectroscopy/performance metrics.
    """
    c = (caption or "").lower()
    if not c:
        return False

    positive_keywords = [
        "molecular structure",
        "molecular structures",
        "chemical structure",
        "chemical structures",
        "structures of",
        "molecular design",
        "electrolyte molecule",
        "electrolyte molecules",
        "schematic illustration of the electrolyte",
        "homo",
        "lumo",
        "energy level diagram",
        "energy-level diagram",
        "energy levels",
        "frontier orbital",
        "electrostatic potential",
        "esp map",
        "esp surface",
    ]

    negative_keywords = [
        "cycle performance",
        "cycling performance",
        "rate performance",
        "rate capability",
        "charge-discharge",
        "charge/discharge",
        "galvanostatic",
        "gcd curve",
        "gcd profiles",
        "cv curve",
        "cyclic voltammetry",
        "eis spectrum",
        "nyquist plot",
        "impedance spectrum",
        "xrd pattern",
        "x-ray diffraction",
        "sem image",
        "sem images",
        "tem image",
        "tem images",
        "hrtem",
        "ftir spectrum",
        "raman spectrum",
        "tga curve",
        "dsc curve",
        "nmr spectrum",
    ]

    if any(k in c for k in negative_keywords):
        return False

    if any(k in c for k in positive_keywords):
        return True

    if "structure" in c and "molecule" in c:
        return True

    return False


def extract_molecules_from_chunks(
    client,
    model: str,
    chunks: Iterable[Dict[str, Any]],
    max_chunks: int = 50,
) -> List[Dict[str, Any]]:
    """
    Call the LLM on a sequence of chunks and collect extracted molecule records.

    The max_chunks limit applies only to main text/table chunks. Figure
    caption chunks are always processed when they pass the relevance
    filter so that important structure/ESP figures are not accidentally
    skipped in long review articles.
    """
    results: List[Dict[str, Any]] = []
    processed_main = 0

    for ch in chunks:

        metadata: Dict[str, Any] = ch.get("metadata", {}) or {}
        context_type = metadata.get("context_type", "text")

        # For figure captions, only keep those likely describing
        # molecular structures or molecular-level properties.
        if context_type == "figure":
            caption = ch.get("text", "")
            if not _is_figure_caption_relevant(caption):
                continue
        else:
            if processed_main >= max_chunks:
                continue

        user_prompt = build_text_user_prompt(ch["text"], metadata, context_type=context_type)
        try:
            # For figure chunks with an attached image, use a multimodal chat model.
            if context_type == "figure" and metadata.get("image_path"):
                image_path = metadata.get("image_path")
                logger.info(
                    "Using local image for chunk %s: %s", ch.get("chunk_id"), image_path
                )
                mime, _ = mimetypes.guess_type(image_path)
                if not mime:
                    mime = "image/png"
                with open(image_path, "rb") as f_img:
                    b64 = base64.b64encode(f_img.read()).decode("ascii")
                data_url = f"data:{mime};base64,{b64}"

                content = call_siliconflow_image(
                    client=client,
                    model=model,
                    system_prompt=TEXT_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    image_url=data_url,
                )
            elif context_type == "figure" and metadata.get("image_url"):
                # If the parser discovered a direct image URL in the XML
                # (e.g. Elsevier/Springer), call the multimodal model with
                # that URL. This avoids the need to download or render a
                # local PNG first.
                logger.info(
                    "Using remote image URL for chunk %s: %s",
                    ch.get("chunk_id"),
                    metadata["image_url"],
                )
                content = call_siliconflow_image(
                    client=client,
                    model=model,
                    system_prompt=TEXT_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    image_url=metadata["image_url"],
                )
            else:
                if context_type == "figure":
                    logger.info(
                        "Figure chunk %s has no attached image; using caption text only",
                        ch.get("chunk_id"),
                    )
                content = call_siliconflow_text(
                    client=client,
                    model=model,
                    system_prompt=TEXT_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                )
            parsed = safe_parse_json_array(content)
            for rec in parsed:
                rec["paper_doi"] = ch.get("doi")
                rec["chunk_id"] = ch.get("chunk_id")
                rec.setdefault("context_type", context_type)
                results.append(rec)

            if context_type != "figure":
                processed_main += 1
        except Exception as exc:
            logger.warning("LLM extraction failed for chunk %s: %s", ch.get("chunk_id"), exc)
            continue
    return results
