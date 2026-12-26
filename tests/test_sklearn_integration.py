# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exercise the optional estimator through scikit-learn and scalar witnesses."""

import pickle
from types import SimpleNamespace

import pytest

from fuzzyroutines.exceptions import InvalidDomainError
from fuzzyroutines.linguistic import FuzzificationPolicy
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.scale_builders import BuildLinearScale

pytest.importorskip("sklearn")

import numpy as np
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.exceptions import NotFittedError
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import KFold
from sklearn.model_selection import cross_validate as CrossValidate
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_is_fitted as CheckIsFitted

from fuzzyroutines.sklearn_integration import FuzzyTransformer

LABELS = ("low", "high")


class NamedColumn:
    """A minimal dataframe-protocol input supplying one named numeric column."""

    def __init__(self, featureName: str) -> None:
        """Set the input name to expose through scikit-learn's dataframe protocol."""

        self.featureName = featureName

    def __array__(self, dtype=None, copy=None):
        """Provide the same two fitting samples as a dense NumPy matrix."""

        return np.array([[0], [8]], dtype=dtype, copy=copy)

    def __dataframe__(self):
        """Return the dataframe protocol object with the input column name."""

        return SimpleNamespace(column_names=lambda: (self.featureName,))


def _Learner(**options) -> FuzzyTransformer:
    """Construct an endpoint-quantile estimator with a predeclared universe."""

    return FuzzyTransformer(labels=LABELS, quantiles=(0, 1), bounds=(0, 20), **options)


def test_UsesPredefinedScaleBeforeFittingAndPreservesAllGrades() -> None:
    """Check immediate use, full vectors, binary64 output and exact feature order."""

    scale = BuildLinearScale((("low", 0), ("high", 8)), 0, 20)
    transformer = FuzzyTransformer(scale)
    CheckIsFitted(transformer)
    actual = transformer.transform([[0], [2], [4], [8], [12]])
    expected = ((1, 0), (0.75, 0.25), (0.5, 0.5), (0, 1), (0, 1))
    assert np.array_equal(actual, expected), "Every grade must agree with the manual ramps and shoulders."
    assert actual.dtype == np.float64 and actual.shape == (5, 2), "Dense binary64 output must preserve rows and term order."
    assert tuple(transformer.get_feature_names_out()) == ("x0__low", "x0__high"), "Unnamed input uses scikit-learn's x0 prefix."
    assert tuple(transformer.get_feature_names_out(["load"])) == ("load__low", "load__high"), "An explicit input prefix must be retained."


def test_SelectionEncodingMakesTiesAndAbstentionExplicit() -> None:
    """Verify selection indicators without affecting the full membership encoding."""

    scale = BuildLinearScale((("low", 0), ("high", 8)), 0, 20)
    selected = FuzzyTransformer(scale, encoding="selection", selectionPolicy=FuzzificationPolicy(tiePolicy="all"))
    assert np.array_equal(selected.transform([[4], [8]]), ((1, 1), (0, 1))), "Select all exact ties when explicitly requested."
    policy = FuzzificationPolicy(minimumConfidence=0.5)
    selected.set_params(selectionPolicy=policy)
    assert np.array_equal(selected.transform([[4], [8]]), ((0, 0), (0, 1))), "An equal-threshold maximum must abstain."
    assert np.array_equal(FuzzyTransformer(scale, selectionPolicy=policy).transform([[4]]), ((0.5, 0.5),)), (
        "Selection policy must never erase the default full grade vector."
    )


def test_CloneAndSetParamsKeepTrainingSeparateFromConstructorParameters() -> None:
    """Use scikit-learn cloning and clear learned values after parameter changes."""

    estimator = _Learner()
    params = estimator.get_params()
    assert params["labels"] is LABELS and params["scale"] is None, "Clone-visible parameters contain only original settings."
    estimator.fit([[0], [8]])
    candidate = clone(estimator)
    assert candidate.get_params() == params, "A clone must preserve the recipe with no learned scale."

    with pytest.raises(NotFittedError, match="training data"):
        candidate.transform([[4]])

    assert estimator.set_params(quantiles=(0.25, 0.75)) is estimator, "Parameter search expects in-place fluent updates."

    with pytest.raises(NotFittedError, match="training data"):
        estimator.transform([[4]])

    estimator.fit([[0], [8]])
    assert np.array_equal(estimator.transform([[2], [6]]), ((1, 0), (0, 1))), "Refit must apply the revised quantiles."


def test_NamedInputsUseRecordedMetadataAndRejectMismatches() -> None:
    """Preserve fitted names and refuse reordered or mismatched input metadata."""

    estimator = _Learner().fit(NamedColumn("load"))
    assert estimator.n_features_in_ == 1, "A one-column fit must record its input width."
    assert tuple(estimator.feature_names_in_) == ("load",), "Fit must consume scikit-learn's dataframe name protocol."
    assert tuple(estimator.get_feature_names_out(["load"])) == ("load__low", "load__high"), "Explicit names must match fitted metadata."
    assert np.array_equal(estimator.transform(NamedColumn("load")), ((1, 0), (0, 1))), "Same-name inputs must transform normally."

    with pytest.raises(ValueError, match="feature_names_in_"):
        estimator.get_feature_names_out(["other"])

    with pytest.raises(ValueError, match="feature names"):
        estimator.transform(NamedColumn("other"))

    estimator.fit([[0], [8]])
    assert tuple(estimator.get_feature_names_out()) == ("x0__low", "x0__high"), "Refitting unnamed data must drop stale names."


def test_SeparatesTrainingFoldsInANormalPipeline() -> None:
    """Cross-validation clones the estimator and learns only the rows of each fold."""

    samples = np.arange(0, 12, 2).reshape(-1, 1)
    targets = np.arange(len(samples))
    splits = KFold(3)
    pipeline = Pipeline([("fuzzy", _Learner()), ("regression", LinearRegression())])
    result = CrossValidate(pipeline, samples, targets, cv=splits, return_estimator=True, error_score="raise")
    peaks = []

    for fitted, (train, _) in zip(result["estimator"], splits.split(samples), strict=True):
        transformer = fitted.named_steps["fuzzy"]
        low = transformer.scale_.terms[0].fuzzySet.membershipFunction
        assert isinstance(low, PiecewiseLinearMembership), "A learned scale must expose its exact fitted knots."
        lowPeak, highPeak = low.knots[0][0], low.knots[1][0]
        expected = samples[train, 0]
        assert (lowPeak, highPeak) == (expected.min(), expected.max()), "Validation rows must not set either fitted peak."
        peaks.append((lowPeak, highPeak))

    assert peaks == [(4, 10), (0, 10), (0, 6)], "Each fold must be independently fitted from its own training rows."
    assert not hasattr(pipeline.named_steps["fuzzy"], "scale_"), "Cross-validation must not fit the original instance."


def test_ColumnTransformerAppliesDifferentScalesToDifferentInputColumns() -> None:
    """Use ordinary column selection to compose several one-column transformers."""

    fixed = FuzzyTransformer(BuildLinearScale((("low", 0), ("high", 4)), 0, 20))
    combined = ColumnTransformer([("load", _Learner(), [0]), ("cooling", fixed, [1])])
    combined.fit([[0, 0], [8, 8]])
    assert np.array_equal(combined.transform([[2, 2]]), ((0.75, 0.25, 0.5, 0.5),)), (
        "The two column transformers must retain their own input ranges and term orders."
    )
    assert tuple(combined.get_feature_names_out()) == ("load__x0__low", "load__x0__high", "cooling__x1__low", "cooling__x1__high"), (
        "scikit-learn must combine transformer names with the individual feature names."
    )


def test_TrustedFittedStateRoundTripDoesNotRequireTheTrainingSample() -> None:
    """Replay frozen knots and feature names after trusted pickle serialization."""

    estimator = _Learner().fit(NamedColumn("load"))
    encoded = pickle.dumps(estimator)
    restored = pickle.loads(encoded)
    assert np.array_equal(restored.transform(NamedColumn("load")), estimator.transform(NamedColumn("load"))), (
        "Reload must reproduce the numeric output using the stored scale."
    )
    assert restored.get_params() == estimator.get_params(), "Reload must keep the original fit settings."
    assert np.array_equal(restored.get_feature_names_out(), estimator.get_feature_names_out()), "Reload must retain feature names."
    assert restored.scale_.terms[0].fuzzySet.membershipFunction == estimator.scale_.terms[0].fuzzySet.membershipFunction, (
        "Reload must preserve exact knots and boundary behavior."
    )


@pytest.mark.parametrize("invalid", [8, [], [0, 1], [[0, 1]], [[float("nan")]], [[float("inf")]], [[1j]], [["bad"]]])
def test_InvalidInputsFailAtFitAndTransform(invalid) -> None:
    """Reject nonnumeric, nonfinite and incorrectly shaped matrices at either entry point."""

    fitted = _Learner().fit([[0], [8]])

    with pytest.raises((TypeError, ValueError)):
        fitted.fit(invalid)

    with pytest.raises((TypeError, ValueError)):
        fitted.transform(invalid)

    assert np.array_equal(fitted.transform([[4]]), ((0.5, 0.5),)), "A rejected refit must leave the last valid fit consistent."


def test_RequiresExplicitFitSettingsAndRespectsTheDeclaredDomain() -> None:
    """Apply training-only discard settings while preserving evaluation domain errors."""

    with pytest.raises(ValueError, match="requires labels"):
        FuzzyTransformer().fit([[0], [8]])

    with pytest.raises(ValueError, match="predefined scale"):
        FuzzyTransformer(BuildLinearScale((("low", 0),), 0, 20), labels=("low",)).transform([[4]])

    estimator = _Learner(outlierPolicy="discard").fit([[-2], [0], [8], [99]])
    assert np.array_equal(estimator.transform([[4]]), ((0.5, 0.5),)), "Discard applies only to fit observations outside bounds."

    with pytest.raises(InvalidDomainError):
        estimator.transform([[-2]])


def test_UnknownParameterLeavesTheFittedModelIntact() -> None:
    """A rejected key must preserve both parameters and previous fitted geometry."""

    estimator = _Learner().fit([[0], [5], [10]])
    original = estimator.get_params()
    prediction = estimator.transform([[5]])
    for invalid in ("unknown", "scale__unknown"):
        with pytest.raises(ValueError, match="Invalid parameter"):
            estimator.set_params(encoding="selection", **{invalid: 1})
        assert estimator.get_params() == original
        CheckIsFitted(estimator)
        assert np.array_equal(estimator.transform([[5]]), prediction)
