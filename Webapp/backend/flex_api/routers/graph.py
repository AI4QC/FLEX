"""
Literature design-knowledge graph.

Three layers, kept apart because the source data supports them very differently.

The target-descriptor layer counts co-occurrence: both vocabularies have a usable
head (the top twenty targets cover 46% of mentions) and edges carry document
counts, but an edge is an association, not a claim.

The concept-property layer is directed. It reads a controlled vocabulary out of
the structure-property statements and takes the verb with it, so an edge asserts
that fluorination lowers flammability. The raw feature strings could not be
graphed at all - 97% of the 12,270 appear exactly once - which is what the
vocabulary step exists to fix.

The statements themselves stay searchable, because both graphs are summaries and
the sentence is the evidence.

Public, like the other reads.
"""

from __future__ import annotations

from collections import Counter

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
    ConceptGraphOut,
    ConceptLinkOut,
    ConceptNodeOut,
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


@router.get("/concepts/graph", response_model=ConceptGraphOut)
def concept_graph(session: Session = Depends(get_session)) -> ConceptGraphOut:
    """Every concept, every property, every edge - the whole cloud at once."""
    rows = list(
        session.execute(
            select(Concept, ConceptPropertyEdge).join(
                ConceptPropertyEdge, Concept.id == ConceptPropertyEdge.concept_id
            )
        )
    )
    edges = [
        ConceptLinkOut(
            concept=concept.name,
            property=edge.property_term,
            n_papers=edge.n_papers,
            direction=edge.direction,
            raises=edge.raises,
            lowers=edge.lowers,
        )
        for concept, edge in rows
    ]

    # Property nodes are not stored as rows: a property is only ever the far end of
    # an edge, so its weight and degree are exactly what the edges say.
    property_papers: Counter[str] = Counter()
    property_degree: Counter[str] = Counter()
    for link in edges:
        property_papers[link.property] += link.n_papers
        property_degree[link.property] += 1

    seen: dict[str, ConceptNodeOut] = {}
    for concept, _ in rows:
        seen.setdefault(
            concept.name,
            ConceptNodeOut(
                name=concept.name,
                kind="concept",
                n_papers=concept.n_papers,
                n_edges=concept.n_edges,
            ),
        )
    nodes = sorted(seen.values(), key=lambda n: -n.n_papers)
    nodes += [
        ConceptNodeOut(
            name=name,
            kind="property",
            n_papers=count,
            n_edges=property_degree[name],
        )
        for name, count in property_papers.most_common()
    ]
    return ConceptGraphOut(nodes=nodes, edges=edges)
