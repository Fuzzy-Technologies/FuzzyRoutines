# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent inclusion and normalization oracles for named capacities."""

from dataclasses import FrozenInstanceError
from fractions import Fraction
from itertools import combinations, product
from numbers import Real

import pytest

from fuzzyroutines.capacities import ExplicitCapacity, TwoAdditiveCapacity
from fuzzyroutines.exceptions import InvalidParameterError, InvalidParameterTypeError

CRITERIA = ("air", "heat", "flow")
TWO = CRITERIA[:2]


def _Subsets(criteria):
    """List subsets by size for exhaustive small-case tests."""

    return tuple(subset for size in range(len(criteria) + 1) for subset in combinations(criteria, size))


def _IndependentValues(criteria, singles, interactions):
    """Evaluate every subset by the defining sum without using capacity code."""

    terms = tuple(((name,), value) for name, value in zip(criteria, singles, strict=True)) + interactions

    return {
        subset: sum((value for ids, value in terms if set(ids) <= set(subset)), Fraction())
        for subset in _Subsets(criteria)
    }


@pytest.mark.parametrize("singles, pair, expected", [
    ((Fraction(2, 5), Fraction(3, 5)), 0, (0, Fraction(2, 5), Fraction(3, 5), 1)),
    ((Fraction(2, 5), Fraction(3, 10)), Fraction(3, 10), (0, Fraction(2, 5), Fraction(3, 10), 1)),
    ((Fraction(3, 5), Fraction(7, 10)), Fraction(-3, 10), (0, Fraction(3, 5), Fraction(7, 10), 1)),
])
def test_ExplicitAndSparseMatchAdditiveAndSignedInteractionFixtures(singles, pair, expected):
    """Verify additive, complementary and redundant cases on every subset."""

    values = dict(zip(_Subsets(TWO), expected, strict=True))
    explicit = ExplicitCapacity(TWO, values)
    sparse = TwoAdditiveCapacity(TWO, dict(zip(TWO, singles, strict=True)), ((TWO[1], TWO[0], pair),))

    for subset, value in values.items():
        assert explicit.Value(subset) == sparse.Value(subset) == value
        assert isinstance(sparse.Value(subset), Fraction)
        assert explicit.Value(tuple(reversed(subset))) == value

    assert sparse.ToExplicit() == explicit
    expectedPairs = ((TWO[0], TWO[1], pair),) if pair else ()
    assert sparse.pairs == expectedPairs
    assert sparse.singletons == tuple(zip(TWO, singles, strict=True))


def test_SparseMinimumMarginalCheckMatchesEveryInclusionOnSmallInputs():
    """Compare the linear-time check with all inclusions for a signed coefficient grid."""

    pairIds = tuple(combinations(CRITERIA, 2))
    subsets = _Subsets(CRITERIA)
    inclusions = tuple((left, right) for left in subsets for right in subsets if set(left) < set(right))
    accepted = 0
    rejected = 0

    for singletonInputs in product(range(3), repeat=len(CRITERIA)):
        for pairInputs in product((-1, 0, 1), repeat=len(pairIds)):
            total = sum(singletonInputs) + sum(pairInputs)

            if total <= 0:
                continue

            singles = tuple(Fraction(value, total) for value in singletonInputs)
            interactions = tuple((ids, Fraction(value, total)) for ids, value in zip(pairIds, pairInputs, strict=True))
            oracle = _IndependentValues(CRITERIA, singles, interactions)
            pairRows = tuple((ids[0], ids[1], value) for ids, value in interactions)
            weights = dict(zip(CRITERIA, singles, strict=True))

            if all(oracle[left] <= oracle[right] for left, right in inclusions):
                sparse = TwoAdditiveCapacity(CRITERIA, weights, pairRows)
                explicit = ExplicitCapacity(CRITERIA, oracle)
                assert all(sparse.Value(subset) == expected for subset, expected in oracle.items())
                assert all(explicit.Value(subset) == expected for subset, expected in oracle.items())
                assert sparse.ToExplicit() == explicit
                accepted += 1

            else:
                with pytest.raises(InvalidParameterError, match="negative minimum marginal"):
                    TwoAdditiveCapacity(CRITERIA, weights, pairRows)

                with pytest.raises(InvalidParameterError):
                    ExplicitCapacity(CRITERIA, oracle)

                rejected += 1

    assert accepted > 100 and rejected > 100


def test_CumulativeNegativePairsDefeatBoundedNormalizedTable():
    """Reject simultaneous negative incident terms even when each one alone is permitted."""

    criteria = ("a", "b", "c", "d")
    fifth = Fraction(1, 5)
    singles = (fifth, fifth, fifth, Fraction(1, 2))
    interactions = ((('a', 'b'), -fifth), (('a', 'c'), -fifth), (('a', 'd'), Fraction(3, 10)))
    values = _IndependentValues(criteria, singles, interactions)

    assert all(0 <= value <= 1 for value in values.values())
    assert values[()] == 0 and values[criteria] == 1
    assert values[('a', 'b')] == values[('b',)] and values[('a', 'c')] == values[('c',)]
    assert values[('a', 'b', 'c')] == fifth < values[('b', 'c')]

    with pytest.raises(InvalidParameterError, match="negative minimum marginal for 'a'"):
        TwoAdditiveCapacity(criteria, dict(zip(criteria, singles, strict=True)), tuple((ids[0], ids[1], value) for ids, value in interactions))

    with pytest.raises(InvalidParameterError, match="decreases on a cover adding 'a'"):
        ExplicitCapacity(criteria, values)


def test_NormalizationToleranceRescalesExactlyAtItsBoundary():
    """Keep exact endpoints after an explicit absolute mass allowance."""

    weights = {"air": Fraction(2, 5), "heat": Fraction(1, 2)}
    interaction = (("air", "heat", Fraction(9, 100)),)

    with pytest.raises(InvalidParameterError, match="mass"):
        TwoAdditiveCapacity(TWO, weights, interaction)

    with pytest.raises(InvalidParameterError, match="mass"):
        TwoAdditiveCapacity(TWO, weights, interaction, normalizationTolerance=Fraction(9, 1000))

    sparse = TwoAdditiveCapacity(TWO, weights, interaction, normalizationTolerance=Fraction(1, 100))

    assert sparse.singletons == (("air", Fraction(40, 99)), ("heat", Fraction(50, 99)))
    assert sparse.pairs == (("air", "heat", Fraction(1, 11)),)
    assert sparse.Value(()) == 0 and sparse.Value(TWO) == 1
    assert sparse.ToExplicit().Value(("heat",)) == Fraction(50, 99)


def test_ToleranceDoesNotRelaxMonotonicityOrEnableZeroMass():
    """Reject negative marginals and a tolerance at or above one."""

    tiny = Fraction(1, 10**120)

    with pytest.raises(InvalidParameterError, match="negative minimum marginal"):
        TwoAdditiveCapacity(TWO, {"air": -tiny, "heat": 1}, normalizationTolerance=Fraction(1, 2))

    with pytest.raises(InvalidParameterError, match="normalizationTolerance"):
        TwoAdditiveCapacity(TWO, {"air": 0, "heat": 0}, normalizationTolerance=1)

    with pytest.raises(InvalidParameterError, match="mass"):
        TwoAdditiveCapacity(TWO, {"air": 0, "heat": 0}, normalizationTolerance=Fraction(99, 100))


def test_ExactFloatRatiosFollowTheExplicitTolerancePolicy():
    """Require opt-in for mass error hidden by binary floating-point addition."""

    weights = {"air": 0.1, "heat": 0.9}
    exactMass = Fraction.from_float(0.1) + Fraction.from_float(0.9)
    error = exactMass - 1

    assert error > 0

    with pytest.raises(InvalidParameterError, match="mass"):
        TwoAdditiveCapacity(TWO, weights)

    capacity = TwoAdditiveCapacity(TWO, weights, normalizationTolerance=error)

    assert capacity.Value(TWO) == 1
    assert capacity.Value(("air",)) == Fraction.from_float(0.1) / exactMass


@pytest.mark.parametrize("values, message", [
    ({(): 0, ("air",): 1, TWO: 1}, "exactly 4"),
    ({(): 0, ("air",): 1, ("heat",): 0, ("alien",): 1}, "unknown criterion"),
    ({(): 0, ("air",): 1, ("heat",): 0, ("air", "air"): 1}, "repeated"),
    ({(): 0, ("air",): 1, TWO: 1, tuple(reversed(TWO)): 1}, "repeats a subset"),
    ({(): Fraction(1, 9), ("air",): 1, ("heat",): 0, TWO: 1}, "empty value 0"),
    ({(): 0, ("air",): 0, ("heat",): 0, TWO: Fraction(9, 10)}, "full value 1"),
    ({(): 0, ("air",): 1, ("heat",): -1, TWO: 1}, "lie in"),
])
def test_MalformedExplicitTablesFailClosed(values, message):
    """Reject gaps, duplicate subset identities, alien criteria and bad values."""

    with pytest.raises(InvalidParameterError, match=message):
        ExplicitCapacity(TWO, values)


@pytest.mark.parametrize("pairs, message", [
    ((("air", "heat", 0), ("air", "heat", 0)), "repeats an unordered pair"),
    ((("air", "heat", 0), ("heat", "air", 0)), "repeats an unordered pair"),
    ((("air", "air", 0),), "repeated"),
    ((("air", "alien", 0),), "unknown criterion"),
    ((("air", "heat", float("inf")),), "finite"),
])
def test_MalformedSparsePairsFailClosed(pairs, message):
    """Reject invalid interaction identities even when their weight is zero."""

    with pytest.raises(InvalidParameterError, match=message):
        TwoAdditiveCapacity(TWO, {"air": 1, "heat": 0}, pairs)


def test_CriteriaCoefficientsAndQueriesValidateTheirPublicTypes():
    """Protect named identity and finite real input boundaries."""

    for criteria in ((), ("air", "air"), ("",), ("  ",)):
        with pytest.raises(InvalidParameterError):
            ExplicitCapacity(criteria, {})

        with pytest.raises(InvalidParameterError):
            TwoAdditiveCapacity(criteria, {})

    with pytest.raises(InvalidParameterTypeError, match="tuple of strings"):
        ExplicitCapacity(["air"], {})

    with pytest.raises(InvalidParameterError, match="match the declared criteria"):
        TwoAdditiveCapacity(TWO, {"air": 1, "alien": 0})

    with pytest.raises(InvalidParameterTypeError, match="real number"):
        TwoAdditiveCapacity(TWO, {"air": True, "heat": 0})

    with pytest.raises(InvalidParameterError, match="finite"):
        TwoAdditiveCapacity(TWO, {"air": 10**1000, "heat": 0})

    sparse = TwoAdditiveCapacity(TWO, {"air": 1, "heat": 0})

    for capacity in (sparse, sparse.ToExplicit()):
        with pytest.raises(InvalidParameterError, match="repeated or unknown"):
            capacity.Value(("air", "air"))

        with pytest.raises(InvalidParameterError, match="repeated or unknown"):
            capacity.Value(("unknown",))

        with pytest.raises(InvalidParameterTypeError, match="tuple"):
            capacity.Value({"air"})


def test_SnapshotsAndCanonicalIdentitiesAreImmutable():
    """Copy source data and normalize pair orientations and row ordering."""

    criteria = ("heat", "flow", "air")
    weights = dict.fromkeys(criteria, Fraction(1, 4))
    quarter = Fraction(1, 4)
    pairs = (("air", "heat", quarter), ("flow", "air", 0), ("heat", "flow", 0))
    sparse = TwoAdditiveCapacity(criteria, weights, pairs)
    reordered = TwoAdditiveCapacity(criteria, weights, (("flow", "heat", 0), ("heat", "air", quarter)))
    explicit = sparse.ToExplicit()
    suppliedTable = {subset: sparse.Value(subset) for subset in _Subsets(criteria)}
    fromTable = ExplicitCapacity(criteria, suppliedTable)
    weights["heat"] = 0
    suppliedTable[criteria] = 0

    assert sparse == reordered and hash(sparse) == hash(reordered)
    assert explicit == fromTable and hash(explicit) == hash(fromTable)
    assert sparse.pairs == (("heat", "air", quarter),)
    assert sparse.Value(("heat",)) == quarter and fromTable.Value(criteria) == 1

    with pytest.raises(FrozenInstanceError):
        sparse.criteria = ("new",)

    with pytest.raises(FrozenInstanceError):
        explicit.criteria = ("new",)


def test_SizeLimitsPrecedeExpansionAndLargeSparseFormStaysSparse(monkeypatch):
    """Evaluate a large sparse capacity and refuse dense expansion before lookup."""

    criteria = tuple(f"c{index}" for index in range(10000))
    weight = Fraction(1, len(criteria))
    sparse = TwoAdditiveCapacity(criteria, dict.fromkeys(criteria, weight), (
        (criteria[0], criteria[1], -weight), (criteria[1], criteria[2], weight),
    ))

    assert len(sparse.singletons) == 10000 and len(sparse.pairs) == 2
    assert sparse.Value(criteria) == 1
    assert sparse.Value(criteria[:2]) == weight

    def UnexpectedValue(self, subset):
        """Fail if the size guard allows the first subset lookup."""

        pytest.fail("expanded an oversized capacity")

    monkeypatch.setattr(TwoAdditiveCapacity, "Value", UnexpectedValue)

    with pytest.raises(InvalidParameterError, match="at most 12"):
        sparse.ToExplicit()

    with pytest.raises(InvalidParameterError, match="between 1 and 12"):
        ExplicitCapacity(criteria[:13], {})

    with pytest.raises(InvalidParameterError, match="between 1 and 10000"):
        TwoAdditiveCapacity(criteria + ("extra",), {})

    with pytest.raises(InvalidParameterError, match="100000 pair rows"):
        TwoAdditiveCapacity(TWO, {"air": 1, "heat": 0}, (("air", "heat", 0),) * 100001)


@Real.register
class _FloatOnlyReal:
    """Expose an exact magnitude through comparison but a rounded float conversion."""

    def __init__(self, magnitude: Fraction) -> None:
        """Retain the value before conversion."""

        self.magnitude = magnitude

    def __float__(self) -> float:
        """Round as required by the float protocol."""

        return float(self.magnitude)

    def __eq__(self, other: object) -> bool:
        """Compare the original magnitude with the converted number."""

        return self.magnitude == other


def test_LossyConversionCannotRepairNormalizationOrANegativeMarginal():
    """Preserve full-set endpoints and the sign of every marginal."""

    gap = Fraction(1, 2 ** 80)
    below = _FloatOnlyReal(1 - gap)
    assert ExplicitCapacity(("a",), {(): 0, ("a",): _FloatOnlyReal(1)}).Value(("a",)) == 1

    with pytest.raises(InvalidParameterError, match="exactly"):
        ExplicitCapacity(("a",), {(): 0, ("a",): below})

    with pytest.raises(InvalidParameterError, match="exactly"):
        TwoAdditiveCapacity(("a",), {"a": below})

    with pytest.raises(InvalidParameterError, match="exactly"):
        TwoAdditiveCapacity(
            TWO, {"air": _FloatOnlyReal(Fraction(1, 2) - gap), "heat": 1},
            (("air", "heat", -0.5),), normalizationTolerance=0.25,
        )
