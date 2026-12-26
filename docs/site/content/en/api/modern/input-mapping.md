<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Affine input mapping

Use `AffineInputMapping` to map a physical observation onto a finite, closed
continuous scale universe. Declare the closed physical bounds and both unit
labels when constructing the mapping. Use `1` for dimensionless coordinates
and supply the declared unit on each call.
Convert any other unit explicitly before calling the mapping.

| Observation     | Physical range  | Scale domain | Coordinate |
| --------------- | --------------- | ------------ | ---------- |
| 30 °C           | 10–50 °C        | $[0, 1]$     | 0.5        |
| 60 kN           | 0–80 kN         | $[-1, 1]$    | 0.5        |
| 400 risk points | 200–1000 points | $[0, 1]$     | 0.25       |

The inverse returns the exact observation in each example. Endpoints
map exactly. Interior results round to binary64, which can limit inverse
round-trip accuracy. Missing observations raise `MissingObservationError`.
Out-of-range values raise `InvalidDomainError`.

```python
from fuzzyroutines.domain import ContinuousUniverse
from fuzzyroutines.exceptions import InvalidDomainError
from fuzzyroutines.input_mapping import AffineInputMapping, MissingObservationError
from fuzzyroutines.presets import CreateUniversalFuzzyScale, UniversalFuzzyScalePolicy

historical = CreateUniversalFuzzyScale()
unitInterval = historical.terms[0].fuzzySet.universe
assert isinstance(unitInterval, ContinuousUniverse)
loadDomain = ContinuousUniverse(-1, 1, leftClosed=True, rightClosed=True)

temperature = AffineInputMapping(10, 50, unitInterval, "°C", "1")
load = AffineInputMapping(0, 80, loadDomain, "kN", "1")
risk = AffineInputMapping(200, 1000, unitInterval, "points", "1")
for mapping, observation, expected in ((temperature, 30, 0.5), (load, 60, 0.5), (risk, 400, 0.25)):
    coordinate = mapping.Forward(observation, unit=mapping.sourceUnit)
    assert coordinate == expected
    assert mapping.Inverse(coordinate, unit=mapping.targetUnit) == observation

coordinate = temperature.Forward(30, unit="°C")
result = historical.Fuzzify(coordinate, UniversalFuzzyScalePolicy())
assert tuple(term.name for term in result.selectedTerms) == ("Med",)

rejections = []
for observation, expectedError in ((None, MissingObservationError), (51, InvalidDomainError)):
    try:
        temperature.Forward(observation, unit="°C")
    except expectedError as error:
        rejections.append(error)

    else:
        raise AssertionError("Expected the observation to be rejected.")
```

For a v1 project, normalize observations before storing scenario inputs.
See the executable example in [portable project configuration](yaml.md).

::: fuzzyroutines.input_mapping
