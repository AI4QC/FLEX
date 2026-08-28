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
from dataclasses import dataclass, field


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
