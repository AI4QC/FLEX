from __future__ import annotations

from typing import Dict


SYSTEM_PROMPT_ML = """You are an expert in computational chemistry, battery electrolytes, and ML-for-materials.
Given a paper text, determine if it is genuinely about machine-learning methods for electrolyte/material/property prediction.
Return ONLY valid JSON. No markdown.
"""

SYSTEM_PROMPT_ELECTROLYTE = """You are an expert in battery electrolyte chemistry and materials science.
Given a paper text about electrolytes, extract key insights about:
1. What properties are important for electrolyte performance
2. What design principles or screening criteria are discussed
3. What DFT/MD computational targets are used
4. What structure-property relationships are identified

Return ONLY valid JSON. No markdown.
"""


def build_user_prompt_ml(doc_id: str, text: str) -> str:
    """Prompt for ML method extraction"""
    schema = {
        "doc_id": "string",
        "is_ml_relevant": "boolean",
        "relevance_score": "number (0-1)",
        "reason": "short string",
        "evidence_spans": ["list of short direct spans from text"],
        "task_type": "regression|classification|generation|optimization|unknown",
        "featurization": ["list, e.g., ECFP4, Mordred, Graph, SMILES-embedding"],
        "algorithms": ["list, e.g., RandomForest, XGBoost, GPR, GNN"],
        "targets": ["list, e.g., HOMO, LUMO, conductivity, oxidation potential"],
        "metrics": {
            "R2": "number or null",
            "MAE": "number or null",
            "RMSE": "number or null",
            "AUC": "number or null"
        },
        "dataset_size": "integer or null",
        "confidence": "high|medium|low"
    }
    return (
        "Analyze the paper excerpt and output JSON following this schema exactly:\n"
        f"{schema}\n\n"
        f"doc_id: {doc_id}\n"
        "Paper text:\n"
        f"{text}"
    )


def build_user_prompt_electrolyte(doc_id: str, text: str) -> str:
    """Prompt for electrolyte performance insight extraction"""
    schema = {
        "doc_id": "string",
        "is_electrolyte_relevant": "boolean",
        "electrolyte_type": "solvent|additive|salt|polymer|ionic_liquid|mixed|unknown",
        "application": "LIB|SIB|ASSB|Li-S|Li-air|supercapacitor|other|unknown",
        "performance_targets": [
            {
                "property": "string (e.g., ionic conductivity, oxidation stability, SEI formation)",
                "desired_direction": "high|low|stable|specific_range",
                "typical_threshold": "string or null (e.g., >4.5V, >1 mS/cm)",
            }
        ],
        "screening_criteria": [
            {
                "criterion": "string (e.g., HOMO < -7 eV for oxidation stability)",
                "reasoning": "string",
                "confidence": "high|medium|low",
            }
        ],
        "computational_descriptors": [
            "list of DFT/MD descriptors used (e.g., HOMO, LUMO, ESP, binding_energy, solvation_energy, viscosity, density)"
        ],
        "structure_property_insights": [
            {
                "structural_feature": "string (e.g., fluorination degree, chain length)",
                "effect_on_property": "string (e.g., increases oxidation stability)",
                "evidence": "string (short quote from text)",
            }
        ],
        "key_findings": ["list of 1-3 key takeaways from the paper"],
        "confidence": "high|medium|low",
    }
    return (
        "Analyze the paper excerpt about electrolytes. "
        "Extract insights about performance requirements, screening criteria, "
        "and structure-property relationships.\n"
        "Output JSON following this schema exactly:\n"
        f"{schema}\n\n"
        f"doc_id: {doc_id}\n"
        "Paper text:\n"
        f"{text}"
    )


def empty_result_ml(doc_id: str, reason: str) -> Dict:
    return {
        "doc_id": doc_id,
        "is_ml_relevant": False,
        "relevance_score": 0.0,
        "reason": reason,
        "evidence_spans": [],
        "task_type": "unknown",
        "featurization": [],
        "algorithms": [],
        "targets": [],
        "metrics": {"R2": None, "MAE": None, "RMSE": None, "AUC": None},
        "dataset_size": None,
        "confidence": "low",
    }


def empty_result_electrolyte(doc_id: str, reason: str) -> Dict:
    return {
        "doc_id": doc_id,
        "is_electrolyte_relevant": False,
        "electrolyte_type": "unknown",
        "application": "unknown",
        "performance_targets": [],
        "screening_criteria": [],
        "computational_descriptors": [],
        "structure_property_insights": [],
        "key_findings": [],
        "confidence": "low",
        "reason": reason,
    }


# Backward compatibility
SYSTEM_PROMPT = SYSTEM_PROMPT_ML
build_user_prompt = build_user_prompt_ml
empty_result = empty_result_ml
