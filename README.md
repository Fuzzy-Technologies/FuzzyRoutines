<!--
SPDX-FileCopyrightText: 2019-2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

<p align="center">
  <img src="https://raw.githubusercontent.com/Fuzzy-Technologies/FuzzyRoutines/master/docs/assets/promo/FTech-card-FuzzyRoutines-4.gif" alt="FuzzyRoutines laboratory with a Sugeno response surface" width="800">
</p>

# FuzzyRoutines

Turn measurements into interpretable linguistic grades with explicit fuzzy mathematics.

Classify measurements, combine fuzzy criteria, inspect sets and explain results.
**CPython 3.13–3.14 · no mandatory runtime dependencies · Apache-2.0**

[Project website](https://fuzzy-technologies.github.io/FuzzyRoutines/) ·
[Latest English documentation](https://fuzzy-technologies.github.io/FuzzyRoutines/api/latest/en/) ·
[Актуальная документация](https://fuzzy-technologies.github.io/FuzzyRoutines/api/latest/ru/)

FuzzyRoutines 2.2.339 supports CPython 3.13 and 3.14. CPython 3.15 remains experimental.

## Find the guide for your installation

For artifacts with bundled documentation, `help(fuzzyroutines)` shows how to
open `fuzzyroutines/offline/quick-start.en.md` or `quick-start.ru.md` with
`importlib.resources`. These guides, API lookup and runnable scalar examples
match the installed version, including candidates. The hosted `/latest/`
documentation can change. The PyPI instructions below reproduce the published
2.2.339 release.

## Try it: is 24 °C comfortable or warm?

Install [FuzzyRoutines 2.2.339 from PyPI](https://pypi.org/project/fuzzyroutines/2.2.339/)
to reproduce this example:

```console
python -m pip install fuzzyroutines==2.2.339
```

```python
from fuzzyroutines import (
    ContinuousUniverse, LinguisticScale, LinguisticTerm,
    ScalarFuzzySet, SShoulder, Triangle,
)

universe = ContinuousUniverse(0, 40, leftClosed=True, rightClosed=True)
scale = LinguisticScale((
    LinguisticTerm("Comfort", ScalarFuzzySet(universe, Triangle(16, 22, 28))),
    LinguisticTerm("Warm", ScalarFuzzySet(universe, SShoulder(22, 30))),
))
result = scale.Fuzzify(24)
print({item.term.name: round(item.grade, 3) for item in result.memberships})
print(result.selectedTerms[0].name)
```

```text
{'Comfort': 0.667, 'Warm': 0.125}
Comfort
```

These illustrative thresholds define the model. Membership grades describe how
well the measurement fits each concept; they are not probabilities and need not
sum to one. The two terms do not cover every temperature.

![Comfort and Warm at 24 °C](https://raw.githubusercontent.com/Fuzzy-Technologies/FuzzyRoutines/v2.2.339/docs/site/content/en/assets/figures/temperature.svg)

## Use with your AI assistant

Copy this request:

> Use FuzzyRoutines 2.2.339 and its modern Python API to classify a 24 °C
> measurement. Verify Python, install exactly 2.2.339 from PyPI, and check the
> installed package version. Run the example and check Comfort = 2/3, Warm = 0.125,
> selected label = Comfort. Return the code and observed values. Explain the
> chosen thresholds and distinguish membership grades from probabilities.
> If Python execution is unavailable, label the output as expected.

[Current Agent Quick Start](https://fuzzy-technologies.github.io/FuzzyRoutines/api/latest/en/agent-quickstart/) · [Example for 2.2.339](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/examples/agent_recipe.py)

[Current quick start](https://fuzzy-technologies.github.io/FuzzyRoutines/api/latest/en/quick-start/) ·
[Current agent guide and capability map](https://fuzzy-technologies.github.io/FuzzyRoutines/api/latest/en/agent-quickstart/)

## Explore a useful scenario

These guides and the compatibility notes come from the `v2.2.339` tag.

| Goal                              | Start here                                                                                                                                 |
|-----------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------|
| Classify a measurement            | [Temperature example](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/docs/site/content/en/guides/temperature.md)        |
| Choose membership curves          | [Membership gallery](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/docs/site/content/en/guides/membership-families.md) |
| Combine criteria, inspect results | [Worked examples](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/docs/site/content/en/guides/index.md)                  |
| Maintain existing 1.x software    | [Compatibility and migration](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/docs/COMPATIBILITY.md)                     |

## Explore 2.2 workflows

Save a model and its inputs in JSON or YAML, run an inference from the
command line and plot the rules that contributed to the result. Inspect rule
coverage, compare named outputs or evaluate supported Sugeno models in
NumPy batches. The scalar core has no mandatory runtime dependencies.

Try the [fan controller](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/examples/workflows.yaml)
with the [step-by-step guide](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/master/docs/release-notes-2.2.0.md).
See the [2.2.339 release](https://github.com/Fuzzy-Technologies/FuzzyRoutines/releases/tag/v2.2.339)
for the verified distributions and checksums.

## Learn more

- [Latest API reference](https://fuzzy-technologies.github.io/FuzzyRoutines/api/latest/en/api/)
- [2.2.339 mathematical contracts](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/docs/MATHEMATICAL_MODEL.md)
- [2.1.0 benchmarks and their limits](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.1.0/docs/performance/installed-batch-results.md)
- [Changelog](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/master/CHANGELOG.md)
- [Project artwork in PNG, GIF and MP4](https://github.com/Fuzzy-Technologies/FuzzyRoutines/tree/master/docs/assets/promo)

The hosted `/latest/` reference follows the approved default branch and can
change. Use the [documentation version guide](https://fuzzy-technologies.github.io/FuzzyRoutines/api/versions/)
and match the source tag to the installed version when reproducing a result.

## Contribute

For work on the development branch, follow the
[development and evidence rules](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/docs/development-evidence-protocol.md).

## License

[Apache-2.0](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/LICENSE). Preserve the license and [NOTICE](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/NOTICE).
