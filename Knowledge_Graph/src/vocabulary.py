"""
Build a controlled concept vocabulary from free-text structure-property statements.

Why concepts rather than normalized strings. The extracted `structural_feature`
values are phrases, not terms - "thiophene units in anchoring ligand" - so 12,270
distinct strings collapse to only 11,257 under lowercasing, punctuation stripping,
and whitespace folding, and 95% of those still appear exactly once. Normalizing
the strings does not produce a vocabulary; there is nothing to merge.

The words inside them are a different matter. 180 candidate concepts drawn from
frequent unigrams and bigrams match 96% of the phrases, so the tractable move is
to recognize concepts inside phrases and let a phrase carry several.

Selection is by document frequency, which separates the two failure modes without
anyone hand-listing terms:

- Too common carries no information. "structure" appears in 10.9% of statements
  and "electrolyte" in 7.3%; as graph nodes they would connect to everything.
- Too rare cannot support an edge. A word in three statements says nothing about
  which properties it relates to.

The default band keeps words between 0.5% and 4% of statements, which is where
fec, fluorination, sei, solvation, carbonate, and ether live.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

# Grammar, not chemistry. Words that shape a sentence rather than name a thing.
STOPWORDS = frozenset(
    """
    the a an of in on and or with for to by at from is are as be been was were
    its their this that these those it they which what when where while
    high low more less increase decrease increased decreased increases decreases
    improve improved improves reduce reduced reduces enhance enhanced enhances
    effect effects due can may also than then such very much most least
    based between non free type dual number absence cross sites state
    addition formation
    """.split()
)
# The last two lines are the ones the frequency band cannot reach: "based" sits at
# the same document frequency as "diluent", so no threshold separates them - the
# distinction is grammatical. Vague heads that still name a design variable
# ("content", "ratio", "degree", "size") are deliberately absent: their meaning
# lives in the modifier, so the fix there is bigrams, not deletion.

# Real variables that mean nothing unqualified. "content" is fluorine content,
# "ratio" is salt-to-solvent ratio, "length" is alkyl-chain length - the term names
# something measurable, but the measurement lives in the modifier, so a bare node
# says only that the paper mentioned a quantity. Held out of the vocabulary on a
# domain reviewer's call rather than kept as placeholders for a phrase pass: a node
# would invite readers to interpret it without its qualifying term.
#
# The phrase pass that earns them back should produce, in the reviewer's terms:
#   content -> fluorine content            ratio     -> salt-to-solvent ratio
#   degree  -> degree of fluorination      length    -> alkyl-chain length
#   size    -> particle size, pore size    thickness -> SEI/CEI thickness
#   matrix  -> polymer matrix              network   -> polymer network
#   surface -> electrode surface           bond      -> hydrogen bond
#   contact -> interfacial contact         boundary  -> grain boundary
#   pair    -> ion pair
UNQUALIFIED = frozenset(
    """
    content ratio degree size length thickness composition
    liquid linear solid layer matrix network surface phase
    carbon charge density bond contact interaction
    area boundary atom molecular organic functional
    distribution pair incorporation
    """.split()
)

# Terms the frequency band cuts that the chemistry says are central. "salt" appears
# in 557 of 13,067 statements against a ceiling of 522, and that frequency reflects
# how central salt is to an electrolyte, not that the word fails to discriminate.
# Whitelisted by name rather than by raising the ceiling, which would also let back
# in "structure" at 1,447 and "group" at 855.
#
# "solvent", "anion" and "concentration" are equally central and stay out on the same
# reviewer's call: they belong in a graph as entity classes or qualified phrases, not
# as ordinary unigram nodes.
ALWAYS_KEEP = frozenset({"salt"})

# Abbreviation expansions that are pure notation, not a chemistry judgement: the
# two spellings denote the same quantity by definition. Anything requiring an
# opinion about whether two terms mean the same thing stays out of this map and
# is reported instead.
SYNONYMS = {
    "radial_distribution_function": "rdf",
    "radial distribution function": "rdf",
    "electrostatic_potential": "esp",
    "electrostatic potential": "esp",
    "solid_electrolyte_interphase": "sei",
    "solid electrolyte interphase": "sei",
    "cathode_electrolyte_interphase": "cei",
    "cathode electrolyte interphase": "cei",
    "fluoroethylene carbonate": "fec",
    "ethylene carbonate": "ec",
    "highest occupied molecular orbital": "homo",
    "lowest unoccupied molecular orbital": "lumo",
}

MIN_WORD_LENGTH = 3


@dataclass(frozen=True)
class VocabularyReport:
    """What the band kept and what it dropped, so the cut is auditable."""

    concepts: tuple[str, ...]
    n_statements: int
    n_distinct_words: int
    dropped_too_common: tuple[tuple[str, int], ...]
    dropped_too_rare: int
    folds: Mapping[str, str]
    lower_bound: int
    upper_bound: int


def normalize(text: str) -> str:
    """Fold to comparable words. Parentheticals go: they are asides, not terms."""
    lowered = re.sub(r"\([^)]*\)", " ", text.lower())
    for phrase, canonical in SYNONYMS.items():
        lowered = lowered.replace(phrase, canonical)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", lowered)).strip()


def words_of(text: str, folds: Mapping[str, str] | None = None) -> list[str]:
    words = [
        SYNONYMS.get(word, word)
        for word in normalize(text).split()
        if len(word) >= MIN_WORD_LENGTH and word not in STOPWORDS
    ]
    return [folds.get(word, word) for word in words] if folds else words


def plural_folds(document_frequency: Mapping[str, int]) -> dict[str, str]:
    """Plurals to fold onto their singular, decided by evidence rather than by rule.

    "chain" and "chains" are one concept split in two, and so are "nanoparticle" and
    "nanoparticles" - left apart they show up as duplicate nodes with the weight
    divided between them. But stripping a trailing s by rule is how you get "ga"
    from "gas" and "analysi" from "analysis", and a mangled stem that clears the
    frequency band becomes a concept nobody can recognize. So a plural is folded
    only when its singular already occurs in the corpus on its own.
    """
    folds: dict[str, str] = {}
    for word in document_frequency:
        if not word.endswith("s"):
            continue
        stem = word[:-3] + "y" if word.endswith("ies") and len(word) > 4 else word[:-1]
        if len(stem) >= MIN_WORD_LENGTH and stem != word and stem in document_frequency:
            folds[word] = stem
    return folds


def build_vocabulary(
    statements: list[str],
    *,
    min_fraction: float = 0.005,
    max_fraction: float = 0.04,
) -> VocabularyReport:
    # Two passes: the first only to learn which singulars the corpus actually uses,
    # the second to count with the plurals folded onto them.
    raw: Counter[str] = Counter()
    for statement in statements:
        raw.update(set(words_of(statement)))
    folds = plural_folds(raw)

    document_frequency: Counter[str] = Counter()
    for statement in statements:
        document_frequency.update(set(words_of(statement, folds)))

    total = len(statements)
    lower = max(2, int(total * min_fraction))
    upper = int(total * max_fraction)

    concepts = sorted(
        word
        for word, count in document_frequency.items()
        if word not in UNQUALIFIED and (lower <= count <= upper or word in ALWAYS_KEEP)
    )
    too_common = tuple(
        sorted(
            ((w, c) for w, c in document_frequency.items() if c > upper),
            key=lambda item: -item[1],
        )
    )
    too_rare = sum(1 for count in document_frequency.values() if count < lower)

    return VocabularyReport(
        concepts=tuple(concepts),
        n_statements=total,
        n_distinct_words=len(document_frequency),
        dropped_too_common=too_common,
        dropped_too_rare=too_rare,
        folds=folds,
        lower_bound=lower,
        upper_bound=upper,
    )


def concepts_in(
    text: str, concepts: frozenset[str], folds: Mapping[str, str] | None = None
) -> list[str]:
    """Concepts a statement mentions. A phrase may carry several; that is the point."""
    return sorted(set(words_of(text, folds)) & concepts)
