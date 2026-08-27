"""Tests for phrase-level property matching and the direction reading over it.

`test_vocabulary_and_graph.py` guards the two traps that came with reading a
direction at all - negated properties invert the verb, and a verb binds to its
clause. These guard the three that only appear once a property can be a phrase:
shorter terms firing inside longer ones, negation looking at the wrong word, and a
concept pointing at a property it is a word of.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Knowledge_Graph.src.consensus import build_edges, direction_of  # noqa: E402
from Knowledge_Graph.src.properties import (  # noqa: E402  # noqa: E402
    concept_is_inside,
    find_properties,
    select_properties,
)


def vocab(**phrases: int):
    """A vocabulary from phrase -> paper count, with a floor of one paper."""
    documents = {
        phrase.replace("_", " "): {f"doc{i}" for i in range(count)}
        for phrase, count in phrases.items()
    }
    return select_properties(documents, min_documents=1)


class TestLongestMatchWins:
    def test_window_does_not_also_count_as_plain_stability(self):
        """The two are different properties, and one contains the other.

        Substring matching turns every mention of the window into evidence for
        plain stability as well, which is how a property inherits another's papers.
        """
        v = vocab(electrochemical_stability_window=5, electrochemical_stability=5)
        found = find_properties(
            "fluorination widens the electrochemical stability window", v
        )
        assert found == {"electrochemical window"}

    def test_plain_stability_still_matches_on_its_own(self):
        v = vocab(electrochemical_stability_window=5, electrochemical_stability=5)
        found = find_properties("the additive improves electrochemical stability", v)
        assert found == {"electrochemical stability"}

    def test_word_edges_are_respected(self):
        """`cost` must not be found inside `costly`."""
        v = vocab(cost=5)
        assert find_properties("a costly synthesis route", v) == set()
        assert find_properties("this lowers cost", v) == {"cost"}

    def test_sei_conductivity_beats_bare_conductivity(self):
        v = vocab(sei_ionic_conductivity=3, ionic_conductivity=9)
        found = find_properties("raises the sei ionic conductivity", v)
        assert found == {"sei ionic conductivity"}


class TestFamilyFolding:
    def test_anodic_and_oxidation_fold_onto_oxidative(self):
        v = vocab(oxidation_stability=5, anodic_stability=3, oxidative_stability=2)
        assert v.canonical == ("oxidative stability",)
        assert find_properties("improves anodic stability", v) == {
            "oxidative stability"
        }

    def test_family_pools_papers_before_the_floor(self):
        """Three spellings of one property must not each be cut for being rare."""
        documents = {
            "oxidation stability": {"a", "b"},
            "anodic stability": {"c"},
            "oxidative stability": {"d"},
        }
        assert select_properties(documents, min_documents=4).canonical == (
            "oxidative stability",
        )
        assert select_properties(documents, min_documents=5).canonical == ()

    def test_reduction_side_folds_onto_reductive_stability(self):
        v = vocab(reduction_stability=5, reductive_stability=3, cathodic_stability=2)
        assert v.canonical == ("reductive stability",)
        assert find_properties("improves cathodic stability", v) == {
            "reductive stability"
        }

    def test_cycle_stability_folds_but_cycling_performance_stays_broad(self):
        v = vocab(cycling_stability=5, cycle_stability=3, cycling_performance=2)
        assert set(v.canonical) == {"cycling stability", "cycling performance"}

    def test_initial_and_general_coulombic_efficiency_stay_distinct(self):
        v = vocab(coulombic_efficiency=5, initial_coulombic_efficiency=3)
        assert set(v.canonical) == {
            "coulombic efficiency",
            "initial coulombic efficiency",
        }

    def test_conductivity_loci_stay_distinct_while_li_spelling_folds(self):
        v = vocab(
            ionic_conductivity=5,
            li_ion_conductivity=3,
            lithium_ionic_conductivity=2,
            sei_ionic_conductivity=4,
        )
        assert set(v.canonical) == {
            "ionic conductivity",
            "li ion conductivity",
            "sei ionic conductivity",
        }
        assert find_properties("raises lithium ionic conductivity", v) == {
            "li ion conductivity"
        }

    def test_rate_performance_folds_onto_rate_capability(self):
        v = vocab(rate_capability=5, rate_performance=3)
        assert v.canonical == ("rate capability",)

    def test_impedance_resistance_and_rct_stay_distinct(self):
        v = vocab(
            interfacial_impedance=5,
            interfacial_resistance=4,
            charge_transfer_resistance=3,
        )
        assert set(v.canonical) == {
            "interfacial impedance",
            "interfacial resistance",
            "charge transfer resistance",
        }

    def test_sodium_transference_is_not_folded_into_lithium(self):
        """Same quantity, different ion. That is chemistry, not spelling."""
        v = vocab(li_transference_number=5, na_transference_number=5)
        assert set(v.canonical) == {"li transference number", "na transference number"}

    def test_head_noun_is_the_last_word(self):
        v = vocab(ionic_conductivity=5)
        assert v.head_noun("ionic conductivity") == "conductivity"


class TestNegation:
    def test_negated_spelling_inverts(self):
        """`non flammability` is a target phrase in its own right in 75 papers."""
        v = vocab(flammability=5, non_flammability=5)
        assert v.canonical == ("flammability",)
        assert direction_of("increases non-flammability", "flammability", v) == "lowers"

    def test_plain_spelling_does_not_invert(self):
        v = vocab(flammability=5, non_flammability=5)
        assert direction_of("increases flammability", "flammability", v) == "raises"

    def test_negation_reads_the_head_noun_of_a_phrase(self):
        """FLEX's six-character stem of `ionic conductivity` is `ionic `.

        Testing the negation against that never fires, so a phrase property could
        never be seen as negated at all.
        """
        v = vocab(ionic_conductivity=5)
        assert (
            direction_of(
                "the coating raises non-conductive interphase content, "
                "increasing ionic conductivity",
                "ionic conductivity",
                v,
            )
            is not None
        )


class TestClauseScopingSurvives:
    """FLEX's second trap, re-guarded on the phrase path."""

    def test_a_verb_does_not_reach_across_a_clause(self):
        v = vocab(ionic_conductivity=5, viscosity=5)
        effect = "reduces viscosity, raises ionic conductivity"
        assert direction_of(effect, "viscosity", v) == "lowers"
        assert direction_of(effect, "ionic conductivity", v) == "raises"

    def test_a_verbless_clause_inherits_forward(self):
        v = vocab(thermal_stability=5, oxidation_stability=5)
        effect = "increases thermal stability and oxidation stability"
        assert direction_of(effect, "oxidative stability", v) == "raises"

    def test_steady_state_verbs_yield_no_direction(self):
        v = vocab(ionic_conductivity=5, viscosity=5)
        effect = "reduces viscosity while maintaining ionic conductivity"
        assert direction_of(effect, "ionic conductivity", v) is None


class TestConceptInsideProperty:
    def test_a_concept_that_is_a_word_of_the_property_is_not_an_edge(self):
        assert concept_is_inside("ionic", "ionic conductivity")
        assert concept_is_inside("viscosity", "viscosity")
        assert not concept_is_inside("salt", "ionic conductivity")

    def test_the_builder_drops_such_an_edge(self):
        v = vocab(ionic_conductivity=5)
        statements = [
            (f"doc{i}", "ionic liquid backbone", "raises ionic conductivity")
            for i in range(5)
        ]
        edges = build_edges(
            statements, frozenset({"ionic", "backbone"}), v, min_papers=3
        )
        assert {e.concept for e in edges} == {"backbone"}


class TestPaperCounting:
    def test_weight_counts_papers_not_statements(self):
        v = vocab(ionic_conductivity=5)
        statements = [
            ("doc1", "fluorinated ether chain", "raises ionic conductivity"),
            ("doc1", "fluorinated ether chain", "raises ionic conductivity"),
            ("doc2", "fluorinated ether chain", "raises ionic conductivity"),
            ("doc3", "fluorinated ether chain", "raises ionic conductivity"),
        ]
        edges = build_edges(statements, frozenset({"ether"}), v, min_papers=3)
        assert [(e.concept, e.n_papers, e.raises) for e in edges] == [("ether", 3, 4)]
