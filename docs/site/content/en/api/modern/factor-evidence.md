<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Measure observed factor coverage

A cooling controller has a measured flow grade, a missing load reading and
an estimated ambient grade. Its spare sensor is offline. The original weights
of the three applicable factors sum to six. Only the flow sensor contributes
to observed coverage, even when the estimate enters the mean.

Choose `observed` for the mean of observations, `supplied` to include
assumptions and overrides, or `abstain` to require complete observed weight.
All policies exclude inapplicable factors. A missing grade is `None`. A
measured zero still counts towards coverage. Zero weight contributes no mass.
When applicable weight is zero, coverage is undefined. Without selected
weight the mean is undefined. Both cases retain an explicit reason.

```python
from fractions import Fraction

from fuzzyroutines.factor_evidence import (
    FactorContribution, FactorEvidence, FactorSummary, SummarizeFactors,
)

sensors = (
    FactorEvidence("flow", Fraction(3, 4), 2, "observed"),
    FactorEvidence("load", None, 2, "missing"),
    FactorEvidence("ambient", Fraction(1, 4), 2, "assumed"),
    FactorEvidence("spare", 1, 5, "observed", applicable=False),
)
observed: FactorSummary = SummarizeFactors(sensors, policy="observed")
supplied = SummarizeFactors(sensors, policy="supplied")
estimate: FactorContribution = supplied.contributions[2]
assert observed.coverage == supplied.coverage == Fraction(1, 3), "Only flow is measured"
assert observed.value == Fraction(3, 4) and supplied.value == Fraction(1, 2), "Each policy uses its own denominator"
assert estimate.contribution == Fraction(1, 8), "Divide the weighted grade by the selected weight"
assert SummarizeFactors(sensors, policy="abstain").value is None, "A gap prevents full coverage"
```

::: fuzzyroutines.factor_evidence
    options:
      members:
        - FactorContribution
        - FactorEvidence
        - FactorSummary
        - SummarizeFactors
