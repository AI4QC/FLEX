"""
Phrase-aware concept-property edges.

This is the builder `scripts/build_graph.py` calls. `graph.py` keeps the pieces
that were never about single words - the directional verbs, the clause splitter,
and the steady-state verbs that must not leak a direction into a neighbouring
clause - and this module reuses them.

`graph.build_edges` and `graph.direction_of` stay as they are, no longer on the
CLI path. They are what `tests/test_vocabulary_and_graph.py` exercises, and that
suite is the regression guard for the two traps direction reading cost us in the
first place. Rewriting them in place would have merged those guards into the new
ones and made a later failure ambiguous about which reading broke.

Three things change once a property can be a phrase.

**Matching gets word edges and longest-first precedence.** The single-word builder
asks `p in text`, which is right for a fixed list of single words and wrong for
phrases: `cost` matches `costly`, and `electrochemical stability` matches inside
`electrochemical stability window`. `properties.find_properties` claims spans
longest-first, so a statement about the window is not also counted as a statement
about plain stability.

**Negation reads the head noun.** The single-word builder tests the negation
against the property's first six characters, which is the whole word when the
property is one word and the *first* word when it is a phrase - the stem of
`ionic conductivity` comes out
`ionic `, so no negation is ever detected for the corpus's most common target.
Negation applies to what is being negated: the head noun.

**A concept may not point at a property it is part of.** `ionic` is a concept and
`ionic conductivity` is a property, and an edge between them says only that a
paper writing "ionic conductivity" wrote "ionic". The single-word builder guards
`concept == prop`, which covered every case that could arise while properties were
single words.
"""

from __future__ import annotations

from collections.abc import Mapping

from .graph import (
    CLAUSE_SPLIT,
    NEGATED_PROPERTY,
    UNCHANGED,
    Edge,
    _verb,
)
from .properties import (
    PropertyVocabulary,
    concept_is_inside,
    find_properties,
    inverting_surfaces,
    names_property,
)
from .vocabulary import concepts_in, normalize


def _flip_if_negated(
    direction: str, clause: str, canonical: str, vocabulary: PropertyVocabulary
) -> str:
    """Invert when the clause negates the property, by head noun or by spelling.

    There are two detectors and they see the same fact, so they are alternatives
    rather than terms to compose. Composing them was a live bug: `increases
    non-flammability` has the negated spelling in the surface list *and* matches
    the `non-(word)` regex, so each flipped once and the sentence came back as
    raising flammability - the exact reading the negation handling exists to
    prevent, arrived at from the opposite direction.

    The surface signal is preferred because it knows the property's own spelling.
    The regex is the fallback for a negation the vocabulary never saw as a target
    phrase, where the property still matches plainly inside the negated form.
    """
    if inverting_surfaces(clause, canonical, vocabulary):
        flip = True
    else:
        stem = vocabulary.head_noun(canonical).rstrip("y").rstrip("i")
        negated = {match.group(1) for match in NEGATED_PROPERTY.finditer(clause)}
        # The prefix match also catches the adjective the noun is built from,
        # e.g. flammable -> flammability, conductive -> conductivity.
        flip = len(stem) >= 6 and any(t.startswith(stem[:6]) for t in negated)

    if flip:
        return "lowers" if direction == "raises" else "raises"
    return direction


def direction_of(
    effect_text: str, canonical: str, vocabulary: PropertyVocabulary
) -> str | None:
    """Direction asserted about `canonical`, or None when the wording is not plain.

    Clause-scoped, as in `graph.direction_of`, and for the same two reasons: a
    sentence can raise one property while lowering another, and a verbless clause
    inherits its verb from the clause before it because a conjunction shares one.
    Inheritance runs forward only and stops at a clause with a verb of its own,
    `maintain`/`enable` included - those assert the property held steady, which is
    not a direction.
    """
    verdicts: set[str] = set()
    carried: str | None = None
    # Split before normalizing: normalize() strips the punctuation the clause
    # boundaries are made of.
    for raw_clause in CLAUSE_SPLIT.split(effect_text):
        clause = normalize(raw_clause)
        own = _verb(clause)
        if names_property(clause, canonical, vocabulary):
            if own is not None:
                verdicts.add(_flip_if_negated(own, clause, canonical, vocabulary))
            elif UNCHANGED.search(clause):
                pass
            elif carried is not None:
                verdicts.add(_flip_if_negated(carried, clause, canonical, vocabulary))
        if own is not None:
            carried = own
        elif UNCHANGED.search(clause):
            carried = None
    return verdicts.pop() if len(verdicts) == 1 else None


def build_edges(
    statements: list[tuple[str, str, str]],
    concepts: frozenset[str],
    vocabulary: PropertyVocabulary,
    *,
    min_papers: int = 3,
    folds: Mapping[str, str] | None = None,
) -> list[Edge]:
    """statements: (doc_id, structural_feature, effect_on_property).

    Edge weight counts distinct papers, so one paper repeating itself does not
    inflate an edge; the raise and lower tallies count statements, because that is
    what a direction is read from.
    """
    edges: dict[tuple[str, str], Edge] = {}
    for doc_id, feature, effect in statements:
        found = concepts_in(feature, concepts, folds)
        if not found:
            continue
        # The property may be named on either side; the effect clause usually
        # carries it, but plenty of features embed it too.
        mentioned = find_properties(normalize(f"{feature} {effect}"), vocabulary)
        if not mentioned:
            continue
        for concept in found:
            for canonical in mentioned:
                if concept_is_inside(concept, canonical):
                    continue
                direction = direction_of(effect, canonical, vocabulary)
                edge = edges.setdefault(
                    (concept, canonical), Edge(concept, canonical)
                )
                edge.papers.add(doc_id)
                if direction == "raises":
                    edge.raises += 1
                elif direction == "lowers":
                    edge.lowers += 1

    kept = [e for e in edges.values() if e.n_papers >= min_papers]
    kept.sort(key=lambda e: (-e.n_papers, e.concept, e.property_term))
    return kept
