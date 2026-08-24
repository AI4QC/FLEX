"""Tests for concept extraction and edge direction."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Knowledge_Graph.src.graph import Edge, build_edges, direction_of  # noqa: E402
from Knowledge_Graph.src.vocabulary import (  # noqa: E402
    build_vocabulary,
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
    assert direction_of("increases conductivity but reduces stability", "conductivity") is None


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
