"""
Data model for the FLEX web application.

Three groups of tables, deliberately separated:

1. Pipeline data - molecules, projections, DFT labels, screening runs. Derived
   from files already in this repository and reproducible by re-running ingest.
2. Accounts - reviewers and their sessions.
3. Review - rounds, items, and scores.

The sensitive part is `ReviewItem.molecule_id`. Paired with `blind_label` it *is*
the blind-review map that LLM_Virtual_Screening/README.md requires be kept out of
ordinary Git. It lives in its own table so it can be restricted, exported, or
dropped without touching anything else, and no reviewer-facing response is ever
allowed to serialize it while a round is blinded.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Molecule(Base):
    """One molecule in the final 24,327-row space."""

    __tablename__ = "molecule"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    analysis_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    smiles_canonical: Mapped[str] = mapped_column(Text, index=True)
    name: Mapped[str | None] = mapped_column(Text)
    formula: Mapped[str | None] = mapped_column(String(64))
    # "seed" for the 822 literature molecules, "generated" for the 23,505 others.
    origin: Mapped[str] = mapped_column(String(16), index=True)
    electrolyte_family: Mapped[str | None] = mapped_column(String(48), index=True)
    mw: Mapped[float | None] = mapped_column(Float)
    n_atoms: Mapped[int | None] = mapped_column(Integer)
    n_heavy_atoms: Mapped[int | None] = mapped_column(Integer)
    n_fluorine: Mapped[int | None] = mapped_column(Integer, index=True)
    n_oxygen: Mapped[int | None] = mapped_column(Integer)
    n_nitrogen: Mapped[int | None] = mapped_column(Integer)
    n_sulfur: Mapped[int | None] = mapped_column(Integer)
    formal_charge: Mapped[int | None] = mapped_column(Integer)
    verified_by: Mapped[str | None] = mapped_column(String(64))
    roles: Mapped[str | None] = mapped_column(Text)
    doi_count: Mapped[int | None] = mapped_column(Integer)
    # Semicolon-separated DOIs this molecule was extracted from. Seed molecules
    # only: generated molecules have no literature source by definition.
    dois: Mapped[str | None] = mapped_column(Text)
    smiles_raw: Mapped[str | None] = mapped_column(Text, index=True)

    projections: Mapped[list["Projection"]] = relationship(back_populates="molecule")
    dft_label: Mapped["DftLabel | None"] = relationship(back_populates="molecule")


class SpaceVersion(Base):
    """A named projection run, e.g. stage_10_expanded_24327 / smiles_transformer."""

    __tablename__ = "space_version"
    __table_args__ = (UniqueConstraint("name", "method", name="uq_space_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), index=True)
    method: Mapped[str] = mapped_column(String(32))
    n_molecules: Mapped[int | None] = mapped_column(Integer)
    n_clusters: Mapped[int | None] = mapped_column(Integer)
    source_path: Mapped[str | None] = mapped_column(Text)
    source_sha256: Mapped[str | None] = mapped_column(String(64))
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    projections: Mapped[list["Projection"]] = relationship(back_populates="space_version")


class Projection(Base):
    """Where one molecule sits in one space version."""

    __tablename__ = "projection"
    __table_args__ = (
        UniqueConstraint("space_version_id", "molecule_id", name="uq_projection"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    space_version_id: Mapped[int] = mapped_column(
        ForeignKey("space_version.id", ondelete="CASCADE"), index=True
    )
    molecule_id: Mapped[int] = mapped_column(
        ForeignKey("molecule.id", ondelete="CASCADE"), index=True
    )
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    # -1 is HDBSCAN noise, not a cluster.
    cluster_label: Mapped[int] = mapped_column(Integer, index=True)
    cluster_confidence: Mapped[float | None] = mapped_column(Float)
    cluster_assignment_stage: Mapped[str | None] = mapped_column(String(32))
    local_density_score: Mapped[float | None] = mapped_column(Float)

    molecule: Mapped[Molecule] = relationship(back_populates="projections")
    space_version: Mapped[SpaceVersion] = relationship(back_populates="projections")


class DftLabel(Base):
    """Electronic-structure descriptors imported from an external AutoDFT export.

    AutoDFT lives outside this repository, so every row records which export it
    came from. Never present these as measured performance - see
    docs/workflow_claim_boundaries.md.
    """

    __tablename__ = "dft_label"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    molecule_id: Mapped[int] = mapped_column(
        ForeignKey("molecule.id", ondelete="CASCADE"), unique=True, index=True
    )
    dft_status: Mapped[str | None] = mapped_column(String(32), index=True)
    homo_ev: Mapped[float | None] = mapped_column(Float)
    lumo_ev: Mapped[float | None] = mapped_column(Float)
    gap_ev: Mapped[float | None] = mapped_column(Float)
    dipole_debye: Mapped[float | None] = mapped_column(Float)
    esp_min_kcal_mol: Mapped[float | None] = mapped_column(Float)
    esp_max_kcal_mol: Mapped[float | None] = mapped_column(Float)
    esp_variance: Mapped[float | None] = mapped_column(Float)
    volume_ang3: Mapped[float | None] = mapped_column(Float)
    source_export: Mapped[str | None] = mapped_column(Text)
    source_sha256: Mapped[str | None] = mapped_column(String(64))

    molecule: Mapped[Molecule] = relationship(back_populates="dft_label")


PENDING = "pending"
ACTIVE = "active"
REJECTED = "rejected"
DISABLED = "disabled"
ACCOUNT_STATUSES = (PENDING, ACTIVE, REJECTED, DISABLED)


class Reviewer(Base):
    """An account. Reviewers score; admins manage rounds and can unblind."""

    __tablename__ = "reviewer"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    handle: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(96))
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(16), default="reviewer")
    # pending -> a request nobody has ruled on. active -> may sign in. rejected ->
    # ruled on and refused. disabled -> was active and had it taken away.
    #
    # A single boolean could not tell these apart, and the three that deny access
    # are not interchangeable: rejecting a request and suspending a colleague are
    # different acts, and a handle that was refused should not silently look like
    # one that was merely paused.
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[str | None] = mapped_column(String(32))

    scores: Mapped[list["ReviewScore"]] = relationship(back_populates="reviewer")

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def may_sign_in(self) -> bool:
        return self.status == ACTIVE


class SessionToken(Base):
    """Server-side session.

    Opaque random token, stored hashed, revocable by deleting the row. Chosen over
    a JWT on purpose: revocation is the property that matters when a reviewer's
    access must be cut mid-round.
    """

    __tablename__ = "session_token"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    reviewer_id: Mapped[int] = mapped_column(
        ForeignKey("reviewer.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    reviewer: Mapped[Reviewer] = relationship()


class ReviewRound(Base):
    """A batch of candidates put in front of reviewers.

    While `blinded` is true the API must not reveal molecule identity for items in
    this round, and must not show any reviewer another reviewer's scores.
    Unblinding is an explicit admin action, recorded in `unblinded_at`.
    """

    __tablename__ = "review_round"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(96), unique=True, index=True)
    target_id: Mapped[str | None] = mapped_column(String(64))
    blinded: Mapped[bool] = mapped_column(Boolean, default=True)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    unblinded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    items: Mapped[list["ReviewItem"]] = relationship(back_populates="round")


class ReviewItem(Base):
    """One blinded candidate inside a round.

    SENSITIVE: `molecule_id` paired with `blind_label` is the blind-review map.
    Serializing it to a reviewer while `ReviewRound.blinded` is true breaks the
    blind. `schemas.BlindReviewItem` exists precisely so that cannot happen by
    accident.
    """

    __tablename__ = "review_item"
    __table_args__ = (
        UniqueConstraint("round_id", "blind_label", name="uq_review_item_label"),
        UniqueConstraint("round_id", "molecule_id", name="uq_review_item_molecule"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    round_id: Mapped[int] = mapped_column(
        ForeignKey("review_round.id", ondelete="CASCADE"), index=True
    )
    molecule_id: Mapped[int] = mapped_column(
        ForeignKey("molecule.id", ondelete="CASCADE"), index=True
    )
    blind_label: Mapped[str] = mapped_column(String(16), index=True)
    # Which model runs nominated this candidate; safe to show, it carries no identity.
    nominated_by: Mapped[str | None] = mapped_column(String(96))

    round: Mapped[ReviewRound] = relationship(back_populates="items")
    molecule: Mapped[Molecule] = relationship()
    scores: Mapped[list["ReviewScore"]] = relationship(back_populates="item")


class ReviewScore(Base):
    """One reviewer's verdict on one item.

    Score fields mirror the first-round rubric: missing numeric scores normalize
    to 1 and missing decisions to "uncertain", so a partially filled form stays
    comparable with the historical CSV exports.
    """

    __tablename__ = "review_score"
    __table_args__ = (UniqueConstraint("item_id", "reviewer_id", name="uq_review_score"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("review_item.id", ondelete="CASCADE"), index=True
    )
    reviewer_id: Mapped[int] = mapped_column(
        ForeignKey("reviewer.id", ondelete="CASCADE"), index=True
    )
    plausibility: Mapped[int | None] = mapped_column(Integer)
    oxidative_stability: Mapped[int | None] = mapped_column(Integer)
    interphase_forming: Mapped[int | None] = mapped_column(Integer)
    synthetic_accessibility: Mapped[int | None] = mapped_column(Integer)
    safety_concern: Mapped[int | None] = mapped_column(Integer)
    overall_priority: Mapped[int | None] = mapped_column(Integer)
    decision: Mapped[str] = mapped_column(String(16), default="uncertain")
    notes: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    item: Mapped[ReviewItem] = relationship(back_populates="scores")
    reviewer: Mapped[Reviewer] = relationship(back_populates="scores")


class InsightDocument(Base):
    """One paper from insight mining. `doc_id` is a DOI with dots as underscores.

    Kept as its own table rather than joined onto Molecule: a paper describes
    design knowledge, and only some papers also yielded a seed molecule.
    """

    __tablename__ = "insight_document"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    doi: Mapped[str | None] = mapped_column(String(128), index=True)
    electrolyte_type: Mapped[str | None] = mapped_column(String(48), index=True)
    application: Mapped[str | None] = mapped_column(String(48), index=True)
    confidence: Mapped[str | None] = mapped_column(String(16))


class GraphTerm(Base):
    """A normalized vocabulary term: a performance target or a computed descriptor.

    `n_documents` is stored because the head of this vocabulary is what carries
    signal - the top twenty targets account for 46% of all mentions, while 76% of
    target strings appear exactly once.
    """

    __tablename__ = "graph_term"
    __table_args__ = (UniqueConstraint("kind", "name", name="uq_graph_term"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)  # target | descriptor
    name: Mapped[str] = mapped_column(String(160), index=True)
    n_documents: Mapped[int] = mapped_column(Integer, default=0, index=True)


class TermLink(Base):
    """Co-occurrence of a target and a descriptor within the same paper.

    The edge weight is a document count, so it says "papers pursuing this target
    tended to compute this descriptor" - a literature-usage association, not a
    causal or physical claim.
    """

    __tablename__ = "term_link"
    __table_args__ = (UniqueConstraint("target_id", "descriptor_id", name="uq_term_link"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_id: Mapped[int] = mapped_column(
        ForeignKey("graph_term.id", ondelete="CASCADE"), index=True
    )
    descriptor_id: Mapped[int] = mapped_column(
        ForeignKey("graph_term.id", ondelete="CASCADE"), index=True
    )
    n_documents: Mapped[int] = mapped_column(Integer, default=0, index=True)


class StructureInsight(Base):
    """A structure-property statement extracted from one paper.

    Deliberately NOT modelled as graph nodes. 97% of the 12,270 extracted
    structural-feature strings appear exactly once and the top twenty cover 3% of
    mentions, so this is free text, not a controlled vocabulary. Presented as
    searchable evidence with its source; turning it into a graph requires
    normalizing the vocabulary first.
    """

    __tablename__ = "structure_insight"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("insight_document.id", ondelete="CASCADE"), index=True
    )
    structural_feature: Mapped[str] = mapped_column(Text, index=True)
    effect_on_property: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str | None] = mapped_column(Text)

    document: Mapped[InsightDocument] = relationship()


class Concept(Base):
    """A term from the controlled vocabulary built by Knowledge_Graph.

    Distinct from GraphTerm: those are the raw target and descriptor strings the
    mining step emitted, counted by co-occurrence. These are concepts recognized
    *inside* free-text structure-property phrases, which is what makes those
    phrases graphable at all.
    """

    __tablename__ = "concept"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    n_edges: Mapped[int] = mapped_column(Integer, default=0)
    # Summed over its edges, so papers touching two of a concept's properties count
    # twice. It ranks how much the literature has to say about a concept, which is a
    # better default ordering than edge count - that puts vague broad heads first.
    n_papers: Mapped[int] = mapped_column(Integer, default=0, index=True)


class ConceptPropertyEdge(Base):
    """One concept bearing on one property, weighted by distinct papers.

    `direction` is raises, lowers, or unclear. Unclear is the majority and is not a
    gap to fill: hedged prose does not assert a direction, and inferring one would
    manufacture a claim the paper never made.
    """

    __tablename__ = "concept_property_edge"
    __table_args__ = (
        UniqueConstraint("concept_id", "property_term", name="uq_concept_property"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    concept_id: Mapped[int] = mapped_column(
        ForeignKey("concept.id", ondelete="CASCADE"), index=True
    )
    property_term: Mapped[str] = mapped_column(String(64), index=True)
    n_papers: Mapped[int] = mapped_column(Integer, index=True)
    direction: Mapped[str] = mapped_column(String(12))
    raises: Mapped[int] = mapped_column(Integer, default=0)
    lowers: Mapped[int] = mapped_column(Integer, default=0)

    concept: Mapped[Concept] = relationship()
