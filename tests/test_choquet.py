# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent exact Choquet controls, trace invariants and sparse limits."""

from collections.abc import Mapping
from fractions import Fraction
from itertools import combinations, permutations, product
from pathlib import Path
from xml.etree import ElementTree

import pytest

from fuzzyroutines.capacities import ExplicitCapacity, TwoAdditiveCapacity
from fuzzyroutines.choquet import EvaluateChoquet, EvaluateTwoAdditiveChoquet
from fuzzyroutines.exceptions import InvalidParameterError, InvalidParameterTypeError
from research import choquet_interaction_figure
from research.choquet_interaction_figure import ComputePoints, RenderFigure

CRITERIA = ("a", "b")
POSITIVE = TwoAdditiveCapacity(CRITERIA, {"a": Fraction(2, 5), "b": Fraction(3, 10)}, (("a", "b", Fraction(3, 10)),))


def ReferenceValue(capacity, grades):
    """Use grade times a prefix capacity marginal, with a different tie order."""

    ordered = sorted(grades, key=lambda criterion: (-grades[criterion], criterion))
    marginalTerms = []

    for index, criterion in enumerate(ordered):
        before = frozenset(ordered[:index])
        marginalTerms.append(grades[criterion] * (capacity[before | {criterion}] - capacity[before]))

    return sum(marginalTerms, Fraction())


def test_TwoCriterionReferenceReconcilesLevelsAndPairMinimum():
    """Recover 0.44 through 0.24 + 0.20 and through 0.38 + 0.06."""

    grades = {"a": Fraction(4, 5), "b": Fraction(1, 5)}
    explicit = ExplicitCapacity(CRITERIA, {
        (): 0, ("a",): Fraction(2, 5), ("b",): Fraction(3, 10), ("a", "b"): 1,
    })
    levels = EvaluateChoquet(explicit, grades)
    direct = EvaluateTwoAdditiveChoquet(POSITIVE, grades)

    assert levels.value == direct.value == Fraction(11, 25)
    assert EvaluateChoquet(POSITIVE, grades) == levels
    assert tuple(level.addedCriteria for level in levels.levels) == (("a",), ("b",))
    assert tuple(level.capacityValue for level in levels.levels) == (Fraction(2, 5), 1)
    assert tuple(level.width for level in levels.levels) == (Fraction(3, 5), Fraction(1, 5))
    assert tuple(level.contribution for level in levels.levels) == (Fraction(6, 25), Fraction(1, 5))
    assert (direct.singletonTotal, direct.interactionTotal) == (Fraction(19, 50), Fraction(3, 50))
    pair = direct.interactions[0]
    assert (pair.first, pair.second, pair.minimumGrade, pair.coefficient) == ("a", "b", Fraction(1, 5), Fraction(3, 10))


def test_NegativeInteractionAndTieTraceRemainStableUnderInputPermutations():
    """Keep coefficient sign, exact ties and capacity IDs visible in the evidence."""

    criteria = ("z", "a", "q")
    capacity = TwoAdditiveCapacity(criteria, {"z": Fraction(7, 10), "a": Fraction(3, 5), "q": 0}, (
        ("a", "z", -Fraction(3, 10)),
    ))
    original = (("a", Fraction(1, 2)), ("z", Fraction(1, 2)), ("q", Fraction(0)))
    expected = EvaluateChoquet(capacity, dict(original))

    for items in permutations(original):
        grades = dict(items)
        levels = EvaluateChoquet(capacity, grades)
        pairs = EvaluateTwoAdditiveChoquet(capacity, grades)

        assert levels == expected
        assert levels.value == pairs.value == Fraction(1, 2)
        assert levels.levels[0].addedCriteria == ("z", "a")
        assert levels.levels[1].addedCriteria == ("q",) and levels.levels[1].width == 0
        assert pairs.interactionTotal == -Fraction(3, 20)
        assert pairs.interactions[0].coefficient == -Fraction(3, 10)

    nonuniform = {"z": Fraction(4, 5), "a": Fraction(1, 5), "q": 0}
    assert EvaluateChoquet(capacity, nonuniform).value == Fraction(31, 50)


def test_IndependentMarginalSumMonotonicityAndBoundsOnAnExactGrid():
    """Compare three evaluators on a capacity containing both pair signs."""

    criteria = ("c", "a", "b")
    singles = {"a": Fraction(1, 5), "b": Fraction(1, 5), "c": Fraction(2, 5)}
    positive = Fraction(3, 10)
    negative = -Fraction(1, 10)
    sparse = TwoAdditiveCapacity(criteria, singles, (("a", "b", positive), ("b", "c", negative)))
    expectedCapacity = {
        frozenset(subset): sum((singles[name] for name in subset), Fraction())
        + positive * ({"a", "b"} <= set(subset)) + negative * ({"b", "c"} <= set(subset))
        for size in range(4) for subset in combinations(criteria, size)
    }
    explicit = ExplicitCapacity(criteria, {tuple(sorted(names)): grade for names, grade in expectedCapacity.items()})
    grid = (Fraction(0), Fraction(1, 5), Fraction(1, 2), Fraction(4, 5), Fraction(1))
    values = {}

    for point in product(grid, repeat=3):
        grades = dict(zip(criteria, point, strict=True))
        expected = ReferenceValue(expectedCapacity, grades)
        value = EvaluateChoquet(sparse, grades).value

        assert value == EvaluateChoquet(explicit, grades).value == EvaluateTwoAdditiveChoquet(sparse, grades).value == expected
        assert min(point) <= value <= max(point)
        values[point] = value

    for point, value in values.items():
        for index, grade in enumerate(point):
            for higher in grid[grid.index(grade) + 1:]:
                assert value <= values[(*point[:index], higher, *point[index + 1:])]


def test_SymmetricCapacityMatchesIndependentRankWeightSum():
    """Recover OWA from capacity differences by coalition cardinality."""

    criteria = ("peak", "low1", "low2", "low3")
    rankWeights = (Fraction(3, 5), Fraction(1, 4), Fraction(1, 10), Fraction(1, 20))
    table = {subset: sum(rankWeights[:size], Fraction()) for size in range(5) for subset in combinations(criteria, size)}
    capacity = ExplicitCapacity(criteria, table)
    grades = dict(zip(criteria, (Fraction(19, 20), *([Fraction(1, 10)] * 3)), strict=True))
    expected = sum((grade * weight for grade, weight in zip(sorted(grades.values(), reverse=True), rankWeights, strict=True)), Fraction())

    assert EvaluateChoquet(capacity, grades).value == expected == Fraction(61, 100)


def test_AdditiveCapacityRecoversWeightedMeanAndIndependentIntervalExtrema():
    """Check the weighted-mean special case on all completions of a small box."""

    weights = {"a": Fraction(3, 4), "b": Fraction(1, 4)}
    capacity = TwoAdditiveCapacity(CRITERIA, weights)
    values = []

    for step in range(1, 10):
        grade = {"a": Fraction(3, 5), "b": Fraction(step, 10)}
        expected = sum((weight * grade[name] for name, weight in weights.items()), Fraction())
        value = EvaluateChoquet(capacity, grade).value

        assert value == expected == EvaluateTwoAdditiveChoquet(capacity, grade).value
        values.append(value)

    assert (min(values), max(values)) == (Fraction(19, 40), Fraction(27, 40))


@pytest.mark.parametrize("grade", [0, Fraction(1, 3), 1, Fraction(1, 10 ** 400)])
def test_CommonGradesAndEndpointsRemainExactlyIdempotent(grade):
    """Recover the common grade at both endpoints and sub-binary64 values."""

    levels = EvaluateChoquet(POSITIVE, {"a": grade, "b": grade})
    pairs = EvaluateTwoAdditiveChoquet(POSITIVE, {"a": grade, "b": grade})

    assert levels.value == pairs.value == grade
    assert len(levels.levels) == 1 and levels.levels[0].capacityValue == 1
    assert levels.levels[0].addedCriteria == CRITERIA and levels.levels[0].width == grade


def test_LargeSparseTraceAvoidsTablesSubsetLookupsAndRepeatedMembership(monkeypatch):
    """Trace every sparse criterion once and activate declared terms once."""

    def UnexpectedExpansion(*arguments):
        """Fail if either sparse path enumerates or evaluates named subsets."""

        pytest.fail(f"Unexpected sparse expansion with {len(arguments)} arguments")

    monkeypatch.setattr(TwoAdditiveCapacity, "ToExplicit", UnexpectedExpansion)
    monkeypatch.setattr(TwoAdditiveCapacity, "Value", UnexpectedExpansion)
    criteria = tuple(f"sensor-{index}" for index in range(10000))
    weight = Fraction(1, len(criteria))
    capacity = TwoAdditiveCapacity(criteria, dict.fromkeys(criteria, weight))
    grades = {name: index * weight for index, name in enumerate(criteria)}
    level = EvaluateChoquet(capacity, grades)
    direct = EvaluateTwoAdditiveChoquet(capacity, grades)

    assert level.value == direct.value == Fraction(9999, 20000)
    assert len(level.levels) == sum(len(row.addedCriteria) for row in level.levels) == len(criteria)
    assert len(direct.singletons) == len(criteria) and not direct.interactions


class OversizedGrades(Mapping):
    """A cardinality mismatch that must fail before traversing input keys."""

    def __len__(self):
        """Report a size exceeding either valid capacity representation."""

        return 10 ** 8

    def __iter__(self):
        """Fail if validation tries to materialize or iterate keys."""

        pytest.fail("Oversized grade input was traversed")

    def __getitem__(self, criterion):
        """Fail if validation reads any value before validating cardinality."""

        pytest.fail(f"Oversized grade input was accessed at {criterion}")


@pytest.mark.parametrize("grades,error", [
    (OversizedGrades(), InvalidParameterError), ({"a": 1}, InvalidParameterError),
    ({"a": 1, "alien": 0}, InvalidParameterError), ({"a": 1, "b": 0, "alien": 0}, InvalidParameterError),
    ((1, 0), InvalidParameterTypeError), ({"a": True, "b": 0}, InvalidParameterTypeError),
    ({"a": None, "b": 0}, InvalidParameterTypeError), ({"a": float("inf"), "b": 0}, InvalidParameterError),
    ({"a": float("nan"), "b": 0}, InvalidParameterError), ({"a": -1, "b": 0}, InvalidParameterError),
    ({"a": 1 + Fraction(1, 10 ** 400), "b": 0}, InvalidParameterError),
])
def test_IncompleteOrInvalidGradesAreRejectedByBothMethods(grades, error):
    """Validate complete grade support and refuse implicit imputation."""

    with pytest.raises(error):
        EvaluateChoquet(POSITIVE, grades)

    with pytest.raises(error):
        EvaluateTwoAdditiveChoquet(POSITIVE, grades)


def test_UnvalidatedCapacitiesAndWrongRepresentationAreRejected():
    """Accept only the validated concrete representations at the correct entry point."""

    with pytest.raises(InvalidParameterTypeError, match="capacity"):
        EvaluateChoquet(lambda _: 1, {"a": 1})

    with pytest.raises(InvalidParameterTypeError, match="TwoAdditiveCapacity"):
        EvaluateTwoAdditiveChoquet(POSITIVE.ToExplicit(), {"a": 1, "b": 0})


def test_InteractionFigureUsesVerifiedDataAndAccessibleMetadata():
    """Verify all five score points and the shared SVG referenced by both guides."""

    points = ComputePoints()

    assert tuple(score for _, score in points) == (
        Fraction(31, 50), Fraction(23, 40), Fraction(53, 100), Fraction(97, 200), Fraction(11, 25),
    )

    content = Path(__file__).resolve().parents[1] / "docs/site/content"
    figure = content / "en/assets/figures/choquet-interaction.svg"
    assert list(figure.parent.glob("choquet-interaction*.svg")) == [figure]
    assert figure.read_bytes() == RenderFigure(points).encode("utf-8")

    for locale in ("en", "ru"):
        guide = content / locale / "api/modern/choquet.md"
        link = guide.read_text(encoding="utf-8").split("![", 1)[1].split("](", 1)[1].split(")", 1)[0]
        assert (guide.parent / link).resolve() == figure

    svg = ElementTree.fromstring(figure.read_bytes())
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    assert svg.get("role") == "img" and svg.get("aria-labelledby") == "title description"
    assert svg.findtext("svg:title", namespaces=namespace) == "Choquet score as the pair coefficient changes"
    assert svg.findtext("svg:desc", namespaces=namespace)
    circles = svg.findall(".//svg:circle", namespace)
    assert [(int(node.get("cx")), int(node.get("cy"))) for node in circles] == [
        (100, 128), (240, 159), (380, 190), (520, 220), (660, 251),
    ]


def test_InteractionFigureCheckNeverWritesMissingOrStaleOutput(tmpPath, monkeypatch):
    """Require a current chart without modifying missing or stale output."""

    monkeypatch.setattr(choquet_interaction_figure, "_ROOT", tmpPath)
    figure = tmpPath / "docs/site/content/en/assets/figures/choquet-interaction.svg"
    main = choquet_interaction_figure.Main

    with pytest.raises(SystemExit) as missing:
        main(["--check"])

    assert missing.value.code == 1 and not figure.exists()
    assert main([]) == main(["--check"]) == 0
    figure.write_bytes(b"stale")

    with pytest.raises(SystemExit) as stale:
        main(["--check"])

    assert stale.value.code == 1 and figure.read_bytes() == b"stale"
