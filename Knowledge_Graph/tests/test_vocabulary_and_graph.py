"""Tests for concept extraction and edge direction."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Knowledge_Graph.src.graph import NEGATED_SYNONYMS, Edge, build_edges, direction_of  # noqa: E402
from collections import Counter  # noqa: E402

from Knowledge_Graph.src.vocabulary import (  # noqa: E402
    build_vocabulary,
    plural_folds,
    words_of,
    concepts_in,
    normalize,
)


def test_synonyms_fold_notation_not_meaning() -> None:
    # Pure abbreviation expansions: the two spellings denote the same quantity.
    assert "rdf" in normalize("radial distribution function")
    assert "sei" in normalize("solid electrolyte interphase")
    # cosolvent vs co-solvent is a chemistry judgement, not notation, so the
    # normalizer must not decide it. Punctuation folding makes them differ.
    assert normalize("co-solvent") != "cosolvent"


def test_vocabulary_drops_both_extremes() -> None:
    # "structure" is in every statement; "thiophene" in one.
    statements = [f"structure with fluorination {i}" for i in range(100)]
    statements += [f"structure with carbonate {i}" for i in range(100)]
    statements.append("structure with thiophene")
    report = build_vocabulary(statements, min_fraction=0.05, max_fraction=0.9)

    assert "fluorination" in report.concepts and "carbonate" in report.concepts
    assert "structure" not in report.concepts, "a word in every statement carries nothing"
    assert "thiophene" not in report.concepts, "a word in one statement cannot support an edge"


def test_a_phrase_can_carry_several_concepts() -> None:
    concepts = frozenset({"fluorination", "ether", "viscosity"})
    assert concepts_in("fluorinated ether with high fluorination", concepts) == [
        "ether",
        "fluorination",
    ]


def test_negated_property_inverts_the_direction() -> None:
    """The bug this guards: "increases non-flammability" means it burns less.

    Reading the verb alone put fluorination -> flammability as "raises" across 40
    papers, which is the opposite of what fluorination is used for.
    """
    assert direction_of("increases thermal stability and non-flammability", "flammability") == (
        "lowers"
    )
    assert direction_of("reduces flammability", "flammability") == "lowers"
    # Same clause, a property that is not negated: the verb stands.
    assert direction_of("increases thermal stability", "stability") == "raises"


def test_hedged_wording_has_no_direction() -> None:
    assert direction_of("may affect the interface", "viscosity") is None
    # Both directions in one clause is not a usable claim either.
    # Both directions inside one clause is not a usable claim either.
    assert direction_of("improves the reduced viscosity", "viscosity") is None


def test_edges_count_papers_not_statements() -> None:
    statements = [
        ("doi/1", "fluorination degree", "reduces viscosity"),
        ("doi/1", "high fluorination", "reduces viscosity"),  # same paper again
        ("doi/2", "fluorination of solvent", "reduces viscosity"),
        ("doi/3", "fluorination", "reduces viscosity"),
    ]
    edges = build_edges(
        statements, frozenset({"fluorination"}), frozenset({"viscosity"}), min_papers=1
    )
    assert len(edges) == 1
    assert edges[0].n_papers == 3, "one paper repeating itself must not inflate the weight"
    assert edges[0].direction == "lowers"


def test_a_concept_is_not_an_edge_to_itself() -> None:
    statements = [("doi/1", "viscosity of the blend", "reduces viscosity")]
    edges = build_edges(
        statements, frozenset({"viscosity"}), frozenset({"viscosity"}), min_papers=1
    )
    assert edges == []


def test_direction_is_unclear_when_evidence_is_split() -> None:
    edge = Edge("x", "y")
    edge.raises, edge.lowers = 5, 4
    assert edge.direction == "unclear"
    edge.raises, edge.lowers = 9, 1
    assert edge.direction == "raises"


def test_function_words_are_dropped_by_hand() -> None:
    """The frequency band alone lets "based" through next to "diluent".

    Both sit at ordinary document frequency, so no threshold separates them - the
    distinction is grammatical, and the list of grammar words has to be written out.
    """
    statements = [
        f"fluorinated ether based design lowers viscosity {i}" for i in range(40)
    ] + [f"salt content raises conductivity {i}" for i in range(40)]
    report = build_vocabulary(statements, min_fraction=0.01, max_fraction=0.9)
    assert "based" not in report.concepts
    assert "ether" in report.concepts


def test_a_verb_does_not_reach_across_a_clause_boundary() -> None:
    """The bug this guards: diluents came out *raising* flammability in 4 papers.

    "enables nonflammability, reduces ESP/polarity" has "reduces" governing polarity.
    Read whole-sentence it became flammability's verb, and the negation flip turned
    that into the opposite of what every one of those papers says.
    """
    assert direction_of("enables nonflammability, reduces ESP/polarity", "flammability") is None
    # The same sentence still reports plainly on the property the verb does govern.
    assert direction_of("reduces viscosity while maintaining nonflammability", "viscosity") == (
        "lowers"
    )
    # An explicit no-change verb is a claim that it held steady, not a missing verb
    # to fill in from next door.
    assert direction_of("reduces viscosity while maintaining nonflammability", "flammability") is (
        None
    )
    # A conjunction shares its verb, so a verbless clause still inherits forward.
    assert direction_of("increases oxidation stability and non-flammability", "flammability") == (
        "lowers"
    )
    # And a clause-splitting read recovers what whole-sentence reading threw away:
    # this asserts a raise and a drop, about two different properties.
    assert direction_of(
        "increases oxidation stability, reduces flammability", "flammability"
    ) == "lowers"


def test_a_negated_property_is_not_a_second_node() -> None:
    """non-flammability is flammability with the sign flipped, not its own property."""
    assert NEGATED_SYNONYMS["nonflammability"] == "flammability"


def test_plurals_fold_only_when_the_singular_is_attested() -> None:
    """The bug this guards: "chain" and "chains" were two nodes for one concept.

    Stripping the s by rule would also turn "gas" into "ga" and "analysis" into
    "analysi", and a mangled stem that clears the frequency band becomes a concept
    nobody can recognize - so the corpus has to vouch for the singular first.
    """
    corpus = [
        "polymer chain length raises viscosity",
        "polymer chains raise viscosity",
        "gas evolution raises pressure",
        "analysis of the interface",
    ]
    folds = plural_folds(Counter(w for line in corpus for w in set(words_of(line))))
    assert folds.get("chains") == "chain"
    assert "gas" not in folds
    assert "analysis" not in folds

    report = build_vocabulary(corpus, min_fraction=0.01, max_fraction=0.9)
    assert "chains" not in report.concepts
    assert "chain" in report.concepts


def test_unqualified_variables_are_held_out_and_salt_is_kept() -> None:
    """Two domain calls the frequency band cannot make on its own.

    "content" sits at an ordinary frequency and looks like a concept, but a bare
    node says only that a quantity was mentioned - the meaning is in "fluorine
    content". "salt" is the opposite: it crosses the too-common ceiling precisely
    because it is central to an electrolyte, so it is whitelisted by name rather
    than by loosening the ceiling for everything.
    """
    statements = (
        ["fluorine content raises stability"] * 30
        + ["salt lowers viscosity"] * 300
        + ["diluent lowers viscosity"] * 20
    )
    report = build_vocabulary(statements, min_fraction=0.01, max_fraction=0.1)
    assert "content" not in report.concepts
    assert "diluent" in report.concepts
    # Over the ceiling - kept only because it is whitelisted.
    assert report.upper_bound < 300
    assert "salt" in report.concepts
