<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# A Quantitative Method for Evaluating Software Library Usability for AI Coding Agents

*Research article draft for editorial review.* [Русская версия](agent-usability-pilot.ru.md)

Can an agent discover an installed library and solve and explain a mathematical
problem with less time, fewer tokens and fewer source-file reads after its
discovery and documentation improve? A paired blind comparison makes that
question testable while keeping numerical correctness and explanation quality
in the definition of success.

## What the pilot found

All four sessions completed a verified numerical calculation. An independent
replay of the unrounded results passed 49 comparisons with maximum absolute
error below `8e-17`. Every solution explained the active branch, bounds and
abstention. Each scored **5/6**. The prompt asked what the grade meant, and no
answer explicitly distinguished membership from probability.

| Paired outcome | Both passed | Baseline only | Candidate only | Neither passed |
| -------------- | ----------: | ------------: | -------------: | -------------: |
| Pairs          |           0 |             0 |              0 |              2 |

There were no qualifying pairs for comparing speed or token use at full
success. Every session tried one solution and reported zero deliberate
implementation-file reads, invented calls and compatibility-only paths.
All used installed metadata and public help. One candidate session also read
the bundled guidance and failed to import an operator-family constant from
one namespace. No timeout was reported.

| Pair | Wheel     | Order | Discovery (s) | Verified calculation (s) | Failed imports | Tool output tokens | Attempts | Reported source reads | Score |
| ---- | --------- | ----: | ------------: | -----------------------: | -------------: | -----------------: | -------: | --------------------: | ----: |
| A    | Candidate |     1 |         18.00 |                    49.20 |              0 |               4328 |        1 |                     0 |   5/6 |
| A    | Baseline  |     2 |          9.33 |                    40.37 |              0 |               6132 |        1 |                     0 |   5/6 |
| B    | Baseline  |     1 |         16.08 |                    49.23 |              0 |               4786 |        1 |                     0 |   5/6 |
| B    | Candidate |     2 |         23.02 |                    59.55 |              1 |               9043 |        1 |                     0 |   5/6 |

![Paired time to verified calculation for both wheels. All four sessions scored 5 out of 6.](agent-usability-pilot.svg)

Times are self-reported from the first probe. The token column counts tool
output only. Total model tokens and time to a 6/6 solution are unknown.
[Sanitized pilot report](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/469#issuecomment-8095353848) ·
[Reusable data](agent-usability-pilot-data.json).

Regenerate the figure with the standard library.

```sh
python docs/api-evaluation/render_agent_usability_pilot.py > /tmp/agent-usability-pilot.svg
```

## How to run the comparison

Use problem variants solvable with both wheels. Give the same unseen problem
and library name to two fresh sessions, one per wheel. Keep the inputs and
requirements identical within a pair. Withhold the repository, URLs, prior
chat, implementation hints and answer key. Allow installed metadata, bundled
resources and public help. Keep one-version-only exercises in a separate
analysis. A reviewer grades the code, logs and explanation after version
identifiers are stripped. Reveal wheel identities after grading.

The pilot used two variants and four `gpt-6.2-sol` sessions at `xhigh`, on
CPython 3.13.5 and Linux x86-64, with no extras or network use. The command
runner was `exec_command`, whose version is unreported. The budget was ten
shell commands and five minutes per session. The first pair's order came
from `random.Random(469472).sample(['base', 'new'], 2)`. The second used the
reverse order to balance position. The tested baseline came from the 2.1.0
tag, and the 2.2.0 candidate was a different build whose installed metadata
still said 2.1.0. Use the source revision and digest to identify each
installation. [Revisions, hashes and rebuild commands](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/432#issuecomment-8095354118) ·
[Paired protocol](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/469#issuecomment-7717578817).

Freeze the task-specific reference values and tolerances before the sessions.
Award one point for each complete criterion. Full success requires 6/6.

| Criterion       | Required evidence                                                              |
| --------------- | ------------------------------------------------------------------------------ |
| Execution       | Runs a complete calculation in the isolated installed environment.             |
| Numeric result  | Matches the intermediate values, outputs and missing-input bounds.             |
| Policy result   | Applies the requested policy and produces the correct selection or abstention. |
| Critical factor | Identifies the controlling factor or branch and explains its role.             |
| Bounds          | Explains why the bounds apply and the assumptions about the missing input.     |
| Interpretation  | Distinguishes grades from probabilities and handles no match.                  |

Keep all pairs in the success denominator, including failed or timed-out
sessions. Define the clock start, discovery checkpoint and first correct
solution before running the trial. For pairs where both pass, compare the
timings, failed imports, attempts, token use and deliberate implementation
reads. Record ordinary interpreter imports and public help separately from
source reads. Label estimates and mark unavailable telemetry as unknown.

## Public worked example

A new ceramic glaze example classifies a gloss reading of $18$. The matte
term descends from grade one at $10$ to zero at $26$. The satin term rises
from zero at $12$ to one at $30$. Hand interpolation gives matte
$(26-18)/(26-10)=1/2$ and satin $(18-12)/(30-12)=1/3$. Matte wins by default.
At a minimum confidence of $1/2$, the policy requires a strictly greater
grade and abstains while retaining both memberships. At gloss zero both
memberships are zero, so there is no match. Gloss grades express how well
the reading fits each term. Probabilities would need separate calibration.

This script checks the exact fractions and policy decisions using the modern
API. [Executable example](agent_usability_example.py).

```sh
python -I docs/api-evaluation/agent_usability_example.py
```

## What maintainers can conclude

This pilot establishes no improvement. Two variants and one run per wheel
and variant leave sensitivity to model variability, order and task wording
unmeasured. The omissions could reflect how interpretation was prompted.
The wheels also differ beyond documentation, so the comparison cannot
isolate its causal effect. Knowledge of the version could still leak through
artifact behavior after explicit identifiers are removed. A larger run with
repeated fresh sessions and more precise telemetry would help distinguish
these possibilities. Deterministic wheel verification is a separate release
check. [Agent acceptance protocol](agent-acceptance.md).

### Adapt the method to another library

- Pin two wheel hashes and a clean runtime. Validate the installed origins.
- Freeze shared tasks, answer keys, pass criteria and tolerances. Balance order and fix tools and budgets.
- Blind the grader. Record all sessions and keep correctness separate from discovery effort.
- Publish paired counts, uncertainty and sanitized measurements. Keep held-out materials private for retests.
