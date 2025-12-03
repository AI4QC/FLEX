import logging
from typing import Any, Dict, Iterable, List

from .llm_siliconflow import call_qwen_vl_for_text, safe_parse_json_array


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


def build_text_user_prompt(chunk_text: str, chunk_metadata: Dict[str, Any]) -> str:
    """
    Build the user prompt for a single text chunk.
    """
    meta_str = f"metadata: {chunk_metadata}"
    instructions = (
        "From the following text, identify all entities that correspond to fluorinated "
        "electrolyte molecules (including fluorinated carbonate/ether solvents, co-solvents and additives). "
        "Do NOT treat lithium/sodium salts (e.g. LiPF6, LiFSI, NaPF6) as molecules to extract. "
        "For each such molecule, extract the following fields and return them as a JSON array:\n"
        "- molecule_name_raw: name as written in the paper (may contain abbreviations)\n"
        "- molecule_name_full: full chemical name of the molecule in English; "
        "  if the text only gives an abbreviation (e.g. FEC), expand it using domain knowledge when you are confident\n"
        "- smiles: SMILES string for this molecule when you are confident; otherwise null\n"
        "- role: role in the electrolyte system (solvent/additive/co-solvent/other)\n"
        "- is_fluorinated: whether this is a fluorinated molecule (true/false)\n"
        "- fluorination_sites: natural language description of fluorination sites if available\n"
        "- homo_eV, lumo_eV, band_gap_eV: if energy levels are given, otherwise null\n"
        "- esp_description: one-sentence summary of ESP information if present, else null\n"
        "- melting_point_C, boiling_point_C, flash_point_C: values with units/conditions if given\n"
        "- viscosity_cP, conductivity_mS_cm, dielectric_constant, density_g_cm3: values with units/conditions if given\n"
        "- evidence_text: key sentences from this text that support the extraction\n"
        "- context_type: one of text/table/figure; here use \"text\"\n"
        "- section: section name if it can be inferred (e.g. Introduction/Results), else null\n"
        "- llm_confidence: subjective confidence between 0 and 1\n"
        "Return a pure JSON array, e.g. [{...}, {...}], without any extra commentary.\n"
    )
    return f"{instructions}\n{meta_str}\n\nText fragment:\n{text_wrap(chunk_text)}"


def extract_molecules_from_chunks(
    client,
    model: str,
    chunks: Iterable[Dict[str, Any]],
    max_chunks: int = 50,
) -> List[Dict[str, Any]]:
    """
    Call the LLM on a sequence of chunks and collect extracted molecule records.
    """
    results: List[Dict[str, Any]] = []
    for i, ch in enumerate(chunks):
        if i >= max_chunks:
            break
        user_prompt = build_text_user_prompt(ch["text"], ch.get("metadata", {}))
        try:
            content = call_qwen_vl_for_text(
                client=client,
                model=model,
                system_prompt=TEXT_SYSTEM_PROMPT,
                user_prompt=user_prompt,
            )
            parsed = safe_parse_json_array(content)
            for rec in parsed:
                rec["paper_doi"] = ch.get("doi")
                rec["chunk_id"] = ch.get("chunk_id")
                rec.setdefault(
                    "context_type", ch.get("metadata", {}).get("context_type", "text")
                )
                results.append(rec)
        except Exception as exc:
            logger.warning("LLM extraction failed for chunk %s: %s", ch.get("chunk_id"), exc)
            continue
    return results
