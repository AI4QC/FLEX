"""
Multi-word property terms, and matching them inside free text.

Property terms used to be performance targets that are a single word, for the
reason the build recorded at the time: a multi-word target cannot be matched
reliably inside free text without a phrase matcher. The cost of that gate was
larger than it looked. The graph answered what changes viscosity, named by 486
papers, and could not answer what changes ionic conductivity, named by 2,419 - the
corpus's most common performance target. 11 single-word terms clear the 20-paper
floor; 87 multi-word terms clear it too and were never looked at.

This module is that phrase matcher. It also decides which surface phrases denote
one property, because the corpus spells several of them more than one way.

## Why matching needs to be longest-first

`electrochemical stability` occurs inside `electrochemical stability window`, and
the two are *not* the same property here - a window is a voltage range, plain
stability is not. Substring matching fires both on every mention of the window,
so one statement becomes two edges and the shorter term inherits the longer one's
evidence. Matches are therefore taken longest-first over a masked string: once a
span is claimed, nothing shorter may claim it again.

## Which spellings are folded, and which are only reported

Folding follows the rule the vocabulary already used - pure notation folds,
chemistry judgements do not and are reported instead. Two merges here came from a
domain reviewer, and the third is spelling:

- the window family, because a window and a stability window are one quantity;
- the oxidation family, because `anodic` is the oxidation side and `oxidative` is
  the same word;
- lithium spelled four ways in the transference number, which is notation.

`sodium` is not folded into that last one. Same quantity, different ion, and that
is chemistry.

Negation folds with its sign inverted, which is the existing single-word policy
applied to phrases: `non-flammability` normalizes to `non flammability` and is
the negation of `flammability` by definition, so keeping them apart would put one
finding under two nodes with opposite signs.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .vocabulary import normalize

MIN_PROPERTY_DOCUMENTS = 20

# Surface spellings a domain reviewer ruled denote one property. Written out rather
# than derived: no string metric separates "electrochemical stability window" from
# "electrochemical stability", which stays a property of its own on the same call.
PROPERTY_FAMILIES: Mapping[str, tuple[str, ...]] = {
    "electrochemical window": (
        "electrochemical stability window",
        "electrochemical window",
        "electrochemical window stability",
        "esw",
    ),
    "oxidation stability": (
        "oxidation stability",
        "oxidative stability",
        "anodic stability",
        "electrochemical oxidation stability",
        "electrochemical oxidative stability",
        "electrolyte oxidation stability",
        "solvent oxidation stability",
    ),
    "li transference number": (
        "li transference number",
        "lithium transference number",
        "li ion transference number",
        "lithium ion transference number",
    ),
}

# Same-family candidates that need a chemistry call before they can be folded, and
# what folding each would gain. Reported by the build, never applied, so the
# decision stays with a reviewer instead of being smuggled in as a string rule.
#
# The first is the mirror of the approved oxidation merge - cathodic is the
# reduction side exactly as anodic is the oxidation side - and is held out only
# because the reviewer ruled on oxidation and not on this.
UNRESOLVED_FAMILIES: Mapping[str, tuple[str, ...]] = {
    "reduction side": (
        "reduction stability",
        "reductive stability",
        "cathodic stability",
    ),
    "cycling": ("cycling stability", "cycle stability", "cycling performance"),
    "coulombic efficiency": ("coulombic efficiency", "initial coulombic efficiency"),
    "conductivity locus": (
        "ionic conductivity",
        "li ion conductivity",
        "sei ionic conductivity",
    ),
    "rate": ("rate capability", "rate performance"),
    "interfacial resistance": (
        "interfacial resistance",
        "interfacial impedance",
        "charge transfer resistance",
    ),
}

# "non flammability" after normalize(); the hyphen is gone by then.
NEGATION_PREFIX = re.compile(r"^non\s+")


@dataclass(frozen=True)
class Surface:
    """One spelling of a property, and whether reading it inverts the direction."""

    text: str
    canonical: str
    inverts: bool

    @property
    def n_words(self) -> int:
        return self.text.count(" ") + 1


@dataclass(frozen=True)
class PropertyVocabulary:
    """The property nodes, and every spelling that reaches each of them."""

    canonical: tuple[str, ...]
    surfaces: tuple[Surface, ...]
    documents: Mapping[str, int]
    unresolved: Mapping[str, tuple[tuple[str, int], ...]]

    def surfaces_of(self, canonical: str) -> tuple[Surface, ...]:
        return tuple(s for s in self.surfaces if s.canonical == canonical)

    def head_noun(self, canonical: str) -> str:
        """Last word of the canonical term - what a negation actually negates.

        `graph._flip_if_negated` tests negation against the first six characters
        of the property, which works for one-word terms and fails silently for
        phrases: the stem of "ionic conductivity" comes out as "ionic ", so no
        negation is ever detected for the corpus's most common target.
        """
        return canonical.rsplit(" ", 1)[-1]


def _fold(phrase: str) -> tuple[str, bool]:
    """Canonical term for a surface phrase, and whether it inverts direction."""
    inverts = bool(NEGATION_PREFIX.match(phrase))
    base = NEGATION_PREFIX.sub("", phrase)
    for canonical, family in PROPERTY_FAMILIES.items():
        if base in family:
            return canonical, inverts
    return base, inverts


def select_properties(
    target_documents: Mapping[str, set[str]],
    *,
    min_documents: int = MIN_PROPERTY_DOCUMENTS,
) -> PropertyVocabulary:
    """Property nodes from performance targets, phrases included.

    `target_documents` maps a normalized target phrase to the doc ids naming it.
    Document sets are unioned across a family before the floor is applied, so a
    property spelled three ways is not cut for having each spelling appear rarely.
    """
    folded: dict[str, set[str]] = {}
    surfaces: dict[str, Surface] = {}
    for phrase, docs in target_documents.items():
        if not phrase:
            continue
        canonical, inverts = _fold(phrase)
        if not canonical:
            continue
        folded.setdefault(canonical, set()).update(docs)
        # A phrase that folds is still the spelling to look for in running text.
        surfaces[phrase] = Surface(phrase, canonical, inverts)
        # The canonical term may itself never appear as a target phrase; it still
        # has to be matchable, and it never inverts.
        surfaces.setdefault(canonical, Surface(canonical, canonical, False))

    kept = {c for c, docs in folded.items() if len(docs) >= min_documents}
    ordered = tuple(
        sorted(
            (s for s in surfaces.values() if s.canonical in kept),
            key=lambda s: (-s.n_words, -len(s.text), s.text),
        )
    )
    unresolved = {
        label: tuple(
            (member, len(target_documents.get(member, ())))
            for member in members
            if member in kept
        )
        for label, members in UNRESOLVED_FAMILIES.items()
    }
    return PropertyVocabulary(
        canonical=tuple(sorted(kept)),
        surfaces=ordered,
        documents={c: len(docs) for c, docs in folded.items() if c in kept},
        unresolved={k: v for k, v in unresolved.items() if len(v) > 1},
    )


_WORD_EDGE = r"(?:^|(?<=[^a-z0-9]))%s(?:$|(?=[^a-z0-9]))"


def find_properties(text: str, vocabulary: PropertyVocabulary) -> set[str]:
    """Canonical properties named in already-normalized text, longest match first.

    Returns names only. Whether a mention inverts direction depends on the clause
    it sits in, so that question belongs to the direction reader, not here.
    """
    return {surface.canonical for surface, _ in _matches(text, vocabulary)}


def _matches(
    text: str, vocabulary: PropertyVocabulary
) -> list[tuple[Surface, tuple[int, int]]]:
    """Non-overlapping (surface, span) matches, longest surface winning a span."""
    found: list[tuple[Surface, tuple[int, int]]] = []
    claimed = [False] * len(text)
    for surface in vocabulary.surfaces:  # already ordered longest-first
        pattern = re.compile(_WORD_EDGE % re.escape(surface.text))
        for match in pattern.finditer(text):
            start, end = match.span()
            if any(claimed[start:end]):
                continue
            for index in range(start, end):
                claimed[index] = True
            found.append((surface, (start, end)))
    return found


def names_property(text: str, canonical: str, vocabulary: PropertyVocabulary) -> bool:
    """True when normalized `text` names `canonical` under longest-match rules."""
    return any(
        surface.canonical == canonical for surface, _ in _matches(text, vocabulary)
    )


def inverting_surfaces(
    text: str, canonical: str, vocabulary: PropertyVocabulary
) -> bool:
    """True when the spelling used for `canonical` here is a negated one."""
    return any(
        surface.canonical == canonical and surface.inverts
        for surface, _ in _matches(text, vocabulary)
    )


def concept_is_inside(concept: str, canonical: str) -> bool:
    """True when the concept is just a word of the property it would point at.

    `ionic` is a concept and `ionic conductivity` is a property, so an edge between
    them asserts nothing - it says a paper that wrote "ionic conductivity" wrote
    "ionic". `graph.build_edges` only guards the single-word case where the two are
    equal, which is all that could arise while properties were one word each.
    """
    return concept == canonical or concept in canonical.split(" ")


def target_documents(
    records: Iterable[tuple[str, Iterable[str]]],
) -> dict[str, set[str]]:
    """Map normalized target phrase -> doc ids, from (doc_id, raw phrases) pairs."""
    documents: dict[str, set[str]] = {}
    for doc_id, phrases in records:
        for raw in phrases:
            phrase = normalize(raw)
            if phrase:
                documents.setdefault(phrase, set()).add(doc_id)
    return documents
