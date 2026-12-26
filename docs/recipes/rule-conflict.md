<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Check whether two rules disagree on a grid

[Русский](rule-conflict.ru.md)

Run the [scalar Sugeno example](../../examples/rule_conflict.py) from a
checkout that matches the installed FuzzyRoutines version. No extras are needed.

```bash
python -m examples.rule_conflict
```

The synthetic input `load` is a fraction $x$ in $[0,1]$. The rules have
unit weight. Both `steady` and `load-adjusted` use the term `mid` and
propose $1/2$ and $3/8 + x/2$, respectively. The `upper-band` rule uses
the term `upper` and proposes $7/8$.

1. Call `InspectRules` before constructing the model. The
   `potential_conflict` warning identifies `steady` and `load-adjusted`
   by rule indices. They have the same antecedent and different consequent
   declarations. The example resolves the indices to rule IDs.
2. Call `AuditRules` with `grid={"load": (0, 0.25, 0.75)}` and
   `maxEvaluations=3`. Preserve the sample IDs, inputs, firing strengths
   and scalar outcomes, including the uncovered row.
3. For each `ok` sample, call `model.Evaluate(dict(sample.inputs))` and
   read `firingStrength` and `consequentValue` from its named rule traces.
   Record a disagreement when both members of the structural pair fire
   with positive strength and their evaluated values differ.

The ordered strengths below belong to `steady`, `load-adjusted` and
`upper-band`. A dash indicates that the row has no evaluated output.

| Sample ID | `load` | Firing strengths | Values of the structural pair | Sugeno output | Observation               |
| --------- | ------ | ---------------- | ----------------------------- | ------------- | ------------------------- |
| 0         | 0      | $0,0,0$          | —                             | —             | No firing                 |
| 1         | $1/4$  | $1/2,1/2,0$      | $1/2,1/2$                     | $1/2$         | The active pair agrees    |
| 2         | $3/4$  | $1/2,1/2,1$      | $1/2,3/4$                     | $3/4$         | The active pair disagrees |

At sample 2 both terms have positive membership. Ordinary overlap is
expected in this model and is never an error by itself. The third rule
contributes its $7/8$ to the weighted average. The example uses exact
equality for dyadic values. Its comparison covers only the structural
pairs reported by `InspectRules` at the supplied grid coordinates.
The warning and an observed disagreement are both evidence to review
against the intended blend. An uncovered sample supplies no comparison.
