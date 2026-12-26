# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Optional scikit-learn transformer for scalar linguistic features."""

from collections.abc import Sequence
from typing import Literal, Self, cast

try:
    import numpy as np
    from numpy.typing import NDArray
    from sklearn.base import BaseEstimator, TransformerMixin  # type: ignore[import-untyped]
    from sklearn.exceptions import NotFittedError  # type: ignore[import-untyped]
    from sklearn.utils.validation import check_array as CheckArray  # type: ignore[import-untyped]
    from sklearn.utils.validation import validate_data as ValidateData

except ImportError as error:
    raise ImportError("FuzzyTransformer requires the fuzzyroutines[sklearn] extra") from error

from fuzzyroutines.linguistic import FuzzificationPolicy, LinguisticScale
from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.scale_fitting import FitQuantileScale

__all__ = ["FuzzyTransformer"]

type _MembershipArray = NDArray[np.float64]


class FuzzyTransformer(TransformerMixin, BaseEstimator):  # type: ignore[misc]
    """Encode one numeric input column as ordered linguistic features.

    Supply `scale` for an immediately usable fixed transform. Alternatively
    supply `labels`, `quantiles` and `bounds` and call `fit` on training data
    only. Use independent instances in a scikit-learn `ColumnTransformer`
    if different columns need different scales. Output is dense binary64.

    Args:
        scale: Predefined linguistic scale, or `None` for quantile fitting.
        labels: Ordered names for a learned scale.
        quantiles: One quantile in $[0, 1]$ per learned term.
        bounds: Closed finite `(lower, upper)` universe for a learned scale.
        minimumSupport: Minimum retained training count for quantile fitting.
        outlierPolicy: Fitter policy for out-of-universe training readings.
        encoding: `"memberships"` returns all grades in term order.
            `"selection"` writes one for selected terms and zero elsewhere.
        selectionPolicy: Tie and abstention policy. The default uses the
            first term for exact ties and abstains at zero coverage.

    Attributes:
        scale_: Frozen scale after a successful `fit`.
        n_features_in_: The one validated input column after `fit`.
        feature_names_in_: Input column name when fitted on named input.
    """

    def __init__(
        self,
        scale: LinguisticScale | None = None,
        *,
        labels: tuple[str, ...] | None = None,
        quantiles: tuple[MembershipScalar, ...] | None = None,
        bounds: tuple[MembershipScalar, MembershipScalar] | None = None,
        minimumSupport: int = 2,
        outlierPolicy: Literal["error", "discard"] = "error",
        encoding: Literal["memberships", "selection"] = "memberships",
        selectionPolicy: FuzzificationPolicy | None = None,
    ) -> None:
        """Store constructor parameters unchanged for cloning and parameter search."""

        self.scale = scale
        self.labels = labels
        self.quantiles = quantiles
        self.bounds = bounds
        self.minimumSupport = minimumSupport
        self.outlierPolicy = outlierPolicy
        self.encoding = encoding
        self.selectionPolicy = selectionPolicy

    def _ValidateOptions(self) -> None:
        """Reject incompatible scale construction and selection options."""

        if self.encoding not in ("memberships", "selection"):
            raise ValueError("encoding must be 'memberships' or 'selection'")

        if self.selectionPolicy is not None and not isinstance(self.selectionPolicy, FuzzificationPolicy):
            raise TypeError("selectionPolicy must be a FuzzificationPolicy")

        if self.scale is not None:
            if not isinstance(self.scale, LinguisticScale):
                raise TypeError("scale must be a LinguisticScale")

            if self.labels is not None or self.quantiles is not None or self.bounds is not None:
                raise ValueError("A predefined scale cannot be combined with labels, quantiles or bounds")

        elif self.labels is None or self.quantiles is None or not isinstance(self.bounds, tuple) or len(self.bounds) != 2:
            raise ValueError("Quantile fitting requires labels, quantiles and a (lower, upper) tuple")

    def _ActiveScale(self) -> LinguisticScale:
        """Resolve the predefined scale or the frozen result of training."""

        self._ValidateOptions()

        if self.scale is not None:
            return self.scale

        if not hasattr(self, "scale_"):
            raise NotFittedError("Call fit on training data before transforming with a learned scale")

        return self.scale_

    def __sklearn_is_fitted__(self) -> bool:
        """Report availability of fixed or learned scale geometry."""

        return self.scale is not None or hasattr(self, "scale_")

    def set_params(self, **params: object) -> Self:
        """Set constructor parameters and clear any previously fitted state."""

        if params:
            unknown = set(params).difference(self.get_params(deep=False))

            if unknown:
                raise ValueError(f"Invalid parameter {min(unknown)!r} for FuzzyTransformer")

            for attribute in ("scale_", "n_features_in_", "feature_names_in_"):
                if hasattr(self, attribute):
                    delattr(self, attribute)

        super().set_params(**params)

        return self

    def fit(self, X: object, y: object = None) -> Self:
        """Record input metadata and fit the quantile scale on these rows only.

        Args:
            X: Finite two-dimensional numeric input with exactly one column.
            y: Ignored target data, accepted for pipeline compatibility.

        Returns:
            The same estimator, ready to transform new rows.
        """

        self._ValidateOptions()
        metadata = BaseEstimator()
        samples = _SingleColumn(ValidateData(metadata, X, dtype=np.float64))
        scale = self.scale

        if scale is None:
            labels, quantiles, bounds = self.labels, self.quantiles, self.bounds
            assert labels is not None and quantiles is not None and bounds is not None, "Learning options must already be validated."
            scale = FitQuantileScale(
                samples[:, 0], labels, quantiles, *bounds, minimumSupport=self.minimumSupport, outlierPolicy=self.outlierPolicy,
            )

        self.scale_ = scale
        self.n_features_in_ = 1

        if hasattr(metadata, "feature_names_in_"):
            self.feature_names_in_ = metadata.feature_names_in_

        elif hasattr(self, "feature_names_in_"):
            delattr(self, "feature_names_in_")

        return self

    def transform(self, X: object) -> _MembershipArray:
        """Evaluate each row with the frozen scale and retain term order.

        Args:
            X: Finite two-dimensional numeric input with one column. Each
                coordinate must belong to all term universes.

        Returns:
            Dense matrix of grades or selection indicators, depending on
            `encoding`. An abstention has all-zero selection indicators.
        """

        scale = self._ActiveScale()
        samples = _SingleColumn(
            ValidateData(self, X, reset=False, dtype=np.float64)
            if hasattr(self, "n_features_in_") else CheckArray(X, dtype=np.float64),
        )
        encoded = np.empty((len(samples), len(scale.terms)), dtype=np.float64)

        for index, row in enumerate(samples):
            result = scale.Fuzzify(float(row[0]), self.selectionPolicy)

            if self.encoding == "memberships":
                encoded[index] = tuple(float(item.grade) for item in result.memberships)

            else:
                selected = {term.name for term in result.selectedTerms}
                encoded[index] = tuple(term.name in selected for term in scale.terms)

        return encoded

    def get_feature_names_out(self, input_features: Sequence[str] | NDArray[np.object_] | None = None) -> NDArray[np.object_]:
        """Return `<input>__<term>` names in the same order as the output.

        Args:
            input_features: Optional single input name matching the recorded
                feature name when fitted on named input. The default is the
                recorded name or `x0` for unnamed input.

        Returns:
            One feature name per scale term in declaration order.
        """

        scale = self._ActiveScale()
        recorded = getattr(self, "feature_names_in_", None)

        if input_features is None:
            prefix = "x0" if recorded is None else recorded[0]

        else:
            if isinstance(input_features, str) or len(input_features) != 1 or not isinstance(input_features[0], str):
                raise ValueError("input_features must contain exactly one string name")

            prefix = input_features[0]

            if recorded is not None and prefix != recorded[0]:
                raise ValueError("input_features must match feature_names_in_")

        return np.asarray([f"{prefix}__{term.name}" for term in scale.terms], dtype=object)


def _SingleColumn(value: object) -> _MembershipArray:
    """Require the one-column shape after scikit-learn validates numeric input."""

    samples = cast(_MembershipArray, value)

    if samples.shape[1] != 1:
        raise ValueError("FuzzyTransformer requires exactly one input column")

    return samples
