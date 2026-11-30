"""
Response and request shapes.

`BlindReviewItem` carries the visible chemical structure and descriptors needed
for expert scoring, but no internal molecule id, screening origin, model support,
or nomination reason. `UnblindedReviewItem` adds that internal mapping separately
and is admin-only.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MoleculeSummary(ORMModel):
    analysis_id: str
    smiles_canonical: str
    origin: str
    electrolyte_family: str | None = None
    mw: float | None = None
    n_fluorine: int | None = None


class MoleculeDetail(MoleculeSummary):
    name: str | None = None
    formula: str | None = None
    n_atoms: int | None = None
    n_heavy_atoms: int | None = None
    n_oxygen: int | None = None
    n_nitrogen: int | None = None
    n_sulfur: int | None = None
    formal_charge: int | None = None
    verified_by: str | None = None
    roles: str | None = None
    doi_count: int | None = None
    dois: str | None = None


class ProjectionPoint(BaseModel):
    """Deliberately compact - the scatter endpoint returns tens of thousands."""

    analysis_id: str
    x: float
    y: float
    cluster_label: int
    # Carried here so the scatter can colour by family without fetching 24,327
    # molecule records one page at a time.
    electrolyte_family: str | None = None


class SpaceSummary(BaseModel):
    """Space-level aggregates for the landing page."""

    name: str
    method: str
    n_molecules: int | None = None
    n_clusters: int | None = None
    n_noise: int
    noise_fraction: float
    n_seed: int
    n_generated: int


class FamilyCount(BaseModel):
    electrolyte_family: str | None = None
    count: int


class SpaceVersionOut(ORMModel):
    name: str
    method: str
    n_molecules: int | None = None
    n_clusters: int | None = None
    source_sha256: str | None = None


class DftLabelOut(ORMModel):
    dft_status: str | None = None
    homo_ev: float | None = None
    lumo_ev: float | None = None
    gap_ev: float | None = None
    dipole_debye: float | None = None
    esp_min_kcal_mol: float | None = None
    esp_max_kcal_mol: float | None = None
    esp_variance: float | None = None
    volume_ang3: float | None = None
    source_export: str | None = None


class GraphTermOut(ORMModel):
    kind: str
    name: str
    n_documents: int


class GraphLinkOut(BaseModel):
    """A target-descriptor co-occurrence. The weight is a document count, so it
    says which descriptors papers pursuing a target actually computed - a
    literature-usage association, not a physical or causal claim."""

    target: str
    descriptor: str
    n_documents: int


class GraphSummary(BaseModel):
    n_documents: int
    n_targets: int
    n_descriptors: int
    n_links: int
    n_structure_insights: int
    min_term_documents: int
    min_link_documents: int
    dropped_target_terms: int
    dropped_descriptor_terms: int


class ConceptLinkOut(BaseModel):
    """A concept bearing on a property.

    `direction` is raises, lowers, or unclear. Unclear is the majority: hedged
    prose does not assert a direction, and the counts are carried so a reader can
    see how split the evidence was rather than trusting a label.
    """

    concept: str
    property: str
    n_papers: int
    direction: str
    raises: int
    lowers: int


class ConceptNodeOut(BaseModel):
    name: str
    kind: str  # concept | property
    n_papers: int
    n_edges: int


class ConceptGraphOut(BaseModel):
    """The whole graph in one response, so the client can lay it out as a cloud.

    It is 106 nodes and 250 edges - small enough that paging it would cost more in
    round trips than it saves, and a partial graph lays out differently every time
    a slice changes.
    """

    nodes: list[ConceptNodeOut]
    edges: list[ConceptLinkOut]


class StructureInsightOut(BaseModel):
    structural_feature: str
    effect_on_property: str | None = None
    evidence: str | None = None
    doi: str | None = None
    application: str | None = None
    electrolyte_type: str | None = None


class RegisterRequest(BaseModel):
    """A request for an account, not an account."""

    handle: str = Field(min_length=2, max_length=32, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    display_name: str | None = Field(default=None, max_length=96)
    # Long rather than ornate: length is what resists guessing, and a rule demanding
    # punctuation mostly produces one predictable substitution per word.
    password: str = Field(min_length=12, max_length=256)
    invite_code: str = Field(min_length=1, max_length=128)

    @field_validator("handle", mode="before")
    @classmethod
    def normalize_handle(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class AccountOut(ORMModel):
    handle: str
    display_name: str | None
    role: str
    status: str
    created_at: datetime
    decided_at: datetime | None
    decided_by: str | None


class LoginRequest(BaseModel):
    handle: str
    password: str

    @field_validator("handle", mode="before")
    @classmethod
    def normalize_handle(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class LoginResponse(BaseModel):
    token: str
    expires_at: datetime
    handle: str
    role: str


class ReviewerOut(ORMModel):
    handle: str
    display_name: str | None = None
    role: str


class ReviewRoundOut(ORMModel):
    name: str
    target_id: str | None = None
    blinded: bool
    is_open: bool


class PublishedReviewRoundOut(ReviewRoundOut):
    published_name: str


class BlindReviewItem(BaseModel):
    """What a reviewer sees while the round is blinded.

    Carries the structure, withholds the provenance. The protocol blinds origin,
    role labels, analysis ID, and sampling reason - not the molecule itself, which
    a chemist needs in order to score it at all. Public registry identifiers may
    accompany that visible structure; there is deliberately no field for
    `analysis_id`, `origin`, `roles`, or `nominated_by`.
    """

    blind_label: str
    smiles_canonical: str
    cas: str | None = None
    pubchem_cid: str | None = None
    pubchem_match_scope: str | None = None
    electrolyte_family: str | None = None
    mw: float | None = None
    formula: str | None = None
    n_heavy_atoms: int | None = None
    n_fluorine: int | None = None
    n_oxygen: int | None = None
    n_nitrogen: int | None = None
    n_sulfur: int | None = None
    dft: DftLabelOut | None = None


class UnblindedReviewItem(BlindReviewItem):
    """Admin-only, and only after the round is unblinded.

    The base class already carries the structure, so unblinding adds the identity:
    which molecule in the space this label was, and who nominated it.
    """

    analysis_id: str
    nominated_by: str | None = None


class ScoreSubmission(BaseModel):
    blind_label: str
    plausibility: int | None = Field(default=None, ge=1, le=5)
    oxidative_stability: int | None = Field(default=None, ge=1, le=5)
    interphase_forming: int | None = Field(default=None, ge=1, le=5)
    synthetic_accessibility: int | None = Field(default=None, ge=1, le=5)
    safety_concern: int | None = Field(default=None, ge=1, le=5)
    overall_priority: int | None = Field(default=None, ge=1, le=5)
    decision: str = "uncertain"
    notes: str | None = None


class ItemAggregate(BaseModel):
    """Aggregated verdicts for one blinded item. No reviewer attribution."""

    blind_label: str
    # Populated only once the round is unblinded. While blinded, exposing it here
    # would publish the blind map, which is the one thing the label exists to hide.
    analysis_id: str | None = None
    n_reviewers: int
    mean_plausibility: float | None = None
    mean_oxidative_stability: float | None = None
    mean_interphase_forming: float | None = None
    mean_synthetic_accessibility: float | None = None
    mean_safety_concern: float | None = None
    mean_overall_priority: float | None = None
    accept: int = 0
    reject: int = 0
    uncertain: int = 0
    # True when the round is still blinded and too few reviewers have submitted
    # for an average to hide any individual's score. Every mean is null then.
    withheld: bool = False


class PublishedItemAggregate(ItemAggregate):
    published_name: str


class ReviewerScoreCell(BaseModel):
    """One reviewer's verdict on one item, with attribution. Admin only."""

    reviewer: str
    plausibility: int | None = None
    oxidative_stability: int | None = None
    interphase_forming: int | None = None
    synthetic_accessibility: int | None = None
    safety_concern: int | None = None
    overall_priority: int | None = None
    decision: str
    notes: str | None = None


class ItemByReviewer(BaseModel):
    blind_label: str
    scores: list[ReviewerScoreCell]


class ReviewerSummary(BaseModel):
    """How one reviewer scored overall - surfaces a harsh or lenient panellist."""

    reviewer: str
    n_scored: int
    mean_overall_priority: float | None = None
    accept: int = 0
    reject: int = 0
    uncertain: int = 0


class ReviewByReviewer(BaseModel):
    round: str
    reviewers: list[ReviewerSummary]
    items: list[ItemByReviewer]


class ReviewResults(BaseModel):
    round: str
    blinded: bool
    is_open: bool
    n_items: int
    n_reviewers_submitted: int
    min_reviewers_for_release: int
    items: list[PublishedItemAggregate | ItemAggregate]


class ScoreOut(BaseModel):
    blind_label: str
    decision: str
    plausibility: int | None = None
    oxidative_stability: int | None = None
    interphase_forming: int | None = None
    synthetic_accessibility: int | None = None
    safety_concern: int | None = None
    overall_priority: int | None = None
    notes: str | None = None
    submitted_at: datetime
