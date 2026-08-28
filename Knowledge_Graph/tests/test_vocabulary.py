"""Tests for concept extraction and edge direction."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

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
