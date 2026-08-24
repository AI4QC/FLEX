"""
Concept-property edges from structure-property statements.

Each statement pairs a free-text `structural_feature` with an `effect_on_property`.
Concepts are recognized in the feature side, target properties on the effect side,
and an edge is one paper asserting that this concept bears on that property.

The direction of the effect is recorded when the wording is unambiguous - a
statement saying "increases" is different evidence from one saying "suppresses" -
and left unknown otherwise rather than guessed. Edge weight is a count of
distinct papers, so a single paper repeating itself does not inflate one.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from .vocabulary import concepts_in, normalize

# Only wordings whose direction is not in doubt. Hedged phrasing ("may affect",
# "is related to") stays unknown; inferring a direction from it would manufacture
# a claim the paper did not make.
RAISES = re.compile(
    r"\b(increas\w*|improv\w*|enhanc\w*|rais\w*|higher|promot\w*|strengthen\w*|boost\w*)\b"
)
LOWERS = re.compile(
    r"\b(decreas\w*|reduc\w*|lower\w*|suppress\w*|inhibit\w*|mitigat\w*|weaken\w*|prevent\w*)\b"
)


# Negated properties invert the reading. "increases non-flammability" means the
# electrolyte burns less, not more - the literature is full of non-flammability,
# non-solvating, and non-aqueous, and reading the verb alone got fluorination ->
# flammability exactly backwards across 40 papers. A property that appears negated
# in a clause has its direction flipped for that clause.
NEGATED_PROPERTY = re.compile(r"\bnon[ -]?(\w+)")


@dataclass
class Edge:
    concept: str
    property_term: str
    papers: set[str] = field(default_factory=set)
    raises: int = 0
    lowers: int = 0

    @property
    def n_papers(self) -> int:
        return len(self.papers)

    @property
    def direction(self) -> str:
        """Reported only when the evidence leans clearly one way."""
        if self.raises and self.raises >= 3 * max(1, self.lowers):
            return "raises"
        if self.lowers and self.lowers >= 3 * max(1, self.raises):
            return "lowers"
        return "unclear"


def direction_of(effect_text: str, property_term: str | None = None) -> str | None:
    """Direction the clause asserts, or None when it is not stated plainly.

    `property_term` matters because the same verb means opposite things depending
    on whether the property is negated in the text.
    """
    text = normalize(effect_text)
    up, down = bool(RAISES.search(text)), bool(LOWERS.search(text))
    if up == down:  # neither stated, or both - not a usable direction
        return None
    direction = "raises" if up else "lowers"

    if property_term:
        negated = {match.group(1) for match in NEGATED_PROPERTY.finditer(text)}
        # "non-flammability" negates "flammability"; also catch the adjective form
        # a property noun is built from, e.g. flammable -> flammability.
        stem = property_term.rstrip("y").rstrip("i")
        if any(term.startswith(stem[:6]) for term in negated if len(stem) >= 6):
            direction = "lowers" if direction == "raises" else "raises"
    return direction


def build_edges(
    statements: list[tuple[str, str, str]],
    concepts: frozenset[str],
    properties: frozenset[str],
    *,
    min_papers: int = 3,
) -> list[Edge]:
    """statements: (doc_id, structural_feature, effect_on_property)."""
    edges: dict[tuple[str, str], Edge] = {}
    for doc_id, feature, effect in statements:
        found = concepts_in(feature, concepts)
        if not found:
            continue
        # The property may be named in either half; the effect clause usually
        # carries it, but plenty of features embed it too.
        mentioned = {p for p in properties if p in normalize(f"{feature} {effect}")}
        if not mentioned:
            continue
        for concept in found:
            for prop in mentioned:
                if concept == prop:
                    continue  # a concept explaining itself is not an edge
                # Resolved per property: one clause can raise one and lower another.
                direction = direction_of(effect, prop)
                edge = edges.setdefault((concept, prop), Edge(concept, prop))
                edge.papers.add(doc_id)
                if direction == "raises":
                    edge.raises += 1
                elif direction == "lowers":
                    edge.lowers += 1

    kept = [e for e in edges.values() if e.n_papers >= min_papers]
    kept.sort(key=lambda e: (-e.n_papers, e.concept, e.property_term))
    return kept


def neighbours(edges: list[Edge]) -> dict[str, list[Edge]]:
    index: dict[str, list[Edge]] = defaultdict(list)
    for edge in edges:
        index[edge.concept].append(edge)
        index[edge.property_term].append(edge)
    return dict(index)
