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
from collections.abc import Mapping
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

# A verb binds to the clause it sits in, not to the whole sentence. "enables
# nonflammability, reduces ESP/polarity" has "reduces" governing polarity, but read
# whole-sentence it became the verb for flammability, and the negation flip then
# turned it into "diluents raise flammability" across four papers - the opposite of
# what all of them say. Reading whole-sentence also threw away plain statements:
# "increases oxidation stability, reduces flammability" asserts both a raise and a
# drop, so the sentence-level test saw a contradiction and returned nothing.
CLAUSE_SPLIT = re.compile(
    r"[,;.]|\bwhile\b|\band\b|\bwhereas\b|\bbut\b|\byet\b", re.IGNORECASE
)

# non-flammability is the negation of flammability by definition, not a separate
# property. Kept apart, the two nodes carry the same finding under opposite signs
# and a reader has to reconcile them by hand.
NEGATED_SYNONYMS = {"nonflammability": "flammability"}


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


# Verbs that assert the property did *not* move. They matter as much as the
# directional ones: "reduces viscosity while maintaining nonflammability" must not
# let "reduces" reach flammability, and without this the clause reads as verbless
# and inherits the wrong verb from next door.
UNCHANGED = re.compile(
    r"\b(maintain\w*|preserv\w*|retain\w*|keep\w*|kept|provid\w*|enabl\w*"
    r"|ensur\w*|offer\w*|impart\w*|confer\w*|achiev\w*|deliver\w*|allow\w*)\b"
)


def _verb(clause: str) -> str | None:
    """The clause's own directional verb, before any negation is applied."""
    up, down = bool(RAISES.search(clause)), bool(LOWERS.search(clause))
    if up == down:  # neither stated, or both in one clause - not usable
        return None
    return "raises" if up else "lowers"


def _flip_if_negated(direction: str, clause: str, property_term: str) -> str:
    negated = {match.group(1) for match in NEGATED_PROPERTY.finditer(clause)}
    # "non-flammability" negates "flammability"; the prefix match also catches the
    # adjective the property noun is built from, e.g. flammable -> flammability.
    stem = property_term.rstrip("y").rstrip("i")
    if any(term.startswith(stem[:6]) for term in negated if len(stem) >= 6):
        return "lowers" if direction == "raises" else "raises"
    return direction


def direction_of(effect_text: str, property_term: str | None = None) -> str | None:
    """Direction asserted about `property_term`, or None when it is not plain.

    Read clause by clause, and only from clauses that name the property. A sentence
    can raise one property and lower another; attributing its verbs to every
    property it mentions manufactures claims the paper did not make.

    A verbless clause inherits from the clause before it, because a conjunction
    shares its verb - "increases thermal stability and non-flammability" raises
    both. Inheritance runs forward only, and stops at a clause with a verb of its
    own, directional or unchanged.
    """
    if property_term is None:
        return _verb(normalize(effect_text))

    # Split before normalizing: normalize() strips the punctuation that separates
    # the clauses, so splitting after it silently yields one clause every time.
    verdicts: set[str] = set()
    carried: str | None = None
    for raw_clause in CLAUSE_SPLIT.split(effect_text):
        clause = normalize(raw_clause)
        own = _verb(clause)
        if _names(clause, property_term):
            if own is not None:
                verdicts.add(_flip_if_negated(own, clause, property_term))
            elif UNCHANGED.search(clause):
                pass  # the paper says it held steady, which is not a direction
            elif carried is not None:
                verdicts.add(_flip_if_negated(carried, clause, property_term))
        if own is not None:
            carried = own
        elif UNCHANGED.search(clause):
            carried = None
    return verdicts.pop() if len(verdicts) == 1 else None


def _names(clause: str, property_term: str) -> bool:
    """True when the clause mentions the property, negated form included."""
    if property_term in clause:
        return True
    return any(
        negated == property_term or NEGATED_SYNONYMS.get(negated) == property_term
        for negated in (m.group(1) for m in NEGATED_PROPERTY.finditer(clause))
    )


def build_edges(
    statements: list[tuple[str, str, str]],
    concepts: frozenset[str],
    properties: frozenset[str],
    *,
    min_papers: int = 3,
    folds: Mapping[str, str] | None = None,
) -> list[Edge]:
    """statements: (doc_id, structural_feature, effect_on_property)."""
    edges: dict[tuple[str, str], Edge] = {}
    for doc_id, feature, effect in statements:
        found = concepts_in(feature, concepts, folds)
        if not found:
            continue
        # The property may be named in either half; the effect clause usually
        # carries it, but plenty of features embed it too.
        text = normalize(f"{feature} {effect}")
        mentioned = {
            NEGATED_SYNONYMS.get(p, p) for p in properties if p in text
        }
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
