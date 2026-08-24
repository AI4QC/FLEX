"""
Literature design-knowledge graph.

Two layers, kept apart because the source data supports them very differently.

The target-descriptor layer is a real graph: both vocabularies have a usable head
(the top twenty targets cover 46% of mentions) and edges carry document counts.
The structure-property layer is not - 97% of its 12,270 extracted feature strings
appear exactly once - so it is served as searchable evidence rather than nodes.

Public, like the other reads.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from ..db import get_session
from ..models import (
    Concept,
    ConceptPropertyEdge,
    GraphTerm,
    InsightDocument,
    StructureInsight,
    TermLink,
)
from ..schemas import (
    ConceptGraphSummary,
    ConceptLinkOut,
    ConceptOut,
    GraphLinkOut,
    GraphSummary,
    GraphTermOut,
    StructureInsightOut,
)

router = APIRouter(prefix="/api/graph", tags=["graph"])

# Mirrors the ingest thresholds so the UI can state why terms are missing.
MIN_TERM_DOCUMENTS = 3
MIN_LINK_DOCUMENTS = 2
# Measured in the source records; reported so the page can be honest about what
# the thresholds removed rather than presenting the head as the whole vocabulary.
RAW_TARGET_TERMS = 4413
RAW_DESCRIPTOR_TERMS = 3883


@router.get("/summary", response_model=GraphSummary)
def graph_summary(session: Session = Depends(get_session)) -> GraphSummary:
    counts = {
        kind: session.scalar(
            select(func.count(GraphTerm.id)).where(GraphTerm.kind == kind)
        )
        or 0
        for kind in ("target", "descriptor")
    }
    return GraphSummary(
        n_documents=session.scalar(select(func.count(InsightDocument.id))) or 0,
        n_targets=counts["target"],
        n_descriptors=counts["descriptor"],
        n_links=session.scalar(select(func.count(TermLink.id))) or 0,
        n_structure_insights=session.scalar(select(func.count(StructureInsight.id))) or 0,
        min_term_documents=MIN_TERM_DOCUMENTS,
        min_link_documents=MIN_LINK_DOCUMENTS,
        dropped_target_terms=max(0, RAW_TARGET_TERMS - counts["target"]),
        dropped_descriptor_terms=max(0, RAW_DESCRIPTOR_TERMS - counts["descriptor"]),
    )


@router.get("/terms", response_model=list[GraphTermOut])
def graph_terms(
    session: Session = Depends(get_session),
    kind: str = Query(default="target", pattern="^(target|descriptor)$"),
    limit: int = Query(default=25, ge=1, le=200),
) -> list[GraphTerm]:
    return list(
        session.scalars(
            select(GraphTerm)
            .where(GraphTerm.kind == kind)
            .order_by(GraphTerm.n_documents.desc(), GraphTerm.name)
            .limit(limit)
        )
    )


@router.get("/links", response_model=list[GraphLinkOut])
def graph_links(
    session: Session = Depends(get_session),
    target: str | None = Query(default=None, description="restrict to one target term"),
    descriptor: str | None = Query(default=None, description="restrict to one descriptor"),
    limit: int = Query(default=60, ge=1, le=400),
) -> list[GraphLinkOut]:
    target_term = aliased(GraphTerm)
    descriptor_term = aliased(GraphTerm)
    stmt = (
        select(target_term.name, descriptor_term.name, TermLink.n_documents)
        .join(target_term, target_term.id == TermLink.target_id)
        .join(descriptor_term, descriptor_term.id == TermLink.descriptor_id)
    )
    if target:
        stmt = stmt.where(target_term.name == target)
    if descriptor:
        stmt = stmt.where(descriptor_term.name == descriptor)
    stmt = stmt.order_by(TermLink.n_documents.desc()).limit(limit)
    return [
        GraphLinkOut(target=t, descriptor=d, n_documents=n) for t, d, n in session.execute(stmt)
    ]


@router.get("/insights", response_model=list[StructureInsightOut])
def structure_insights(
    session: Session = Depends(get_session),
    q: str | None = Query(default=None, description="substring match on the structural feature"),
    doi: str | None = Query(default=None, description="all statements from one paper"),
    limit: int = Query(default=40, ge=1, le=200),
) -> list[StructureInsightOut]:
    stmt = select(StructureInsight, InsightDocument).join(
        InsightDocument, InsightDocument.id == StructureInsight.document_id
    )
    if q:
        stmt = stmt.where(StructureInsight.structural_feature.contains(q))
    if doi:
        stmt = stmt.where(InsightDocument.doi == doi)
    stmt = stmt.order_by(StructureInsight.id).limit(limit)
    return [
        StructureInsightOut(
            structural_feature=insight.structural_feature,
            effect_on_property=insight.effect_on_property,
            evidence=insight.evidence,
            doi=document.doi,
            application=document.application,
            electrolyte_type=document.electrolyte_type,
        )
        for insight, document in session.execute(stmt)
    ]


@router.get("/concepts/summary", response_model=ConceptGraphSummary)
def concept_summary(session: Session = Depends(get_session)) -> ConceptGraphSummary:
    counts = dict(
        session.execute(
            select(ConceptPropertyEdge.direction, func.count(ConceptPropertyEdge.id)).group_by(
                ConceptPropertyEdge.direction
            )
        ).all()
    )
    return ConceptGraphSummary(
        n_concepts=session.scalar(select(func.count(Concept.id))) or 0,
        n_edges=sum(counts.values()),
        n_raises=int(counts.get("raises", 0)),
        n_lowers=int(counts.get("lowers", 0)),
        n_unclear=int(counts.get("unclear", 0)),
    )


@router.get("/concepts", response_model=list[ConceptOut])
def list_concepts(
    session: Session = Depends(get_session),
    limit: int = Query(default=30, ge=1, le=200),
) -> list[Concept]:
    return list(
        session.scalars(
            select(Concept).order_by(Concept.n_papers.desc(), Concept.name).limit(limit)
        )
    )


@router.get("/concepts/links", response_model=list[ConceptLinkOut])
def concept_links(
    session: Session = Depends(get_session),
    concept: str | None = Query(default=None),
    property_term: str | None = Query(default=None, alias="property"),
    limit: int = Query(default=40, ge=1, le=300),
) -> list[ConceptLinkOut]:
    """Edges for one concept, or for one property in the reverse direction."""
    stmt = select(Concept.name, ConceptPropertyEdge).join(
        Concept, Concept.id == ConceptPropertyEdge.concept_id
    )
    if concept:
        stmt = stmt.where(Concept.name == concept)
    if property_term:
        stmt = stmt.where(ConceptPropertyEdge.property_term == property_term)
    stmt = stmt.order_by(ConceptPropertyEdge.n_papers.desc()).limit(limit)
    return [
        ConceptLinkOut(
            concept=name,
            property=edge.property_term,
            n_papers=edge.n_papers,
            direction=edge.direction,
            raises=edge.raises,
            lowers=edge.lowers,
        )
        for name, edge in session.execute(stmt)
    ]
