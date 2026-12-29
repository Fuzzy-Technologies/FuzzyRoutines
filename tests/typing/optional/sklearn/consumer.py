# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check one-column estimator construction, training and output typing."""

from typing import assert_type as AssertType

import numpy as np
from numpy.typing import NDArray

from fuzzyroutines.sklearn_integration import FuzzyTransformer


def Encode() -> NDArray[np.float64]:
    """Verify the public return contracts from the optional wheel."""

    estimator = FuzzyTransformer(labels=("low", "high"), quantiles=(0.0, 1.0), bounds=(0, 10))
    metrics = [[0.0], [8.0]]
    AssertType(estimator.fit(metrics), FuzzyTransformer)
    AssertType(estimator.get_feature_names_out(("load",)), NDArray[np.object_])

    return estimator.transform([[4.0]])
