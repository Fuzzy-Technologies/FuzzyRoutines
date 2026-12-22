<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Agent acceptance

## Deterministic 2.1.0 baseline

Use the rebuilt wheel from tag `v2.1.0`, or record a different verified
2.1.0 build and its digest. Run from the repository root. Keep the consumer
directory outside the checkout.

```sh
wheel=/absolute/path/fuzzyroutines-2.1.0-py3-none-any.whl
sha256=d378c1c12ba8e66b1c881a0791d5b7c7c6641eab1ea283dc3532fa1375ebaa07
revision=bbc47529cf1e0baa17d74b0f008d26f5b36ef68b
uv venv --offline --python 3.13 /tmp/fr-agent-baseline-environment
uv pip install --offline --no-index --no-deps \
  --python /tmp/fr-agent-baseline-environment/bin/python "$wheel"
/tmp/fr-agent-baseline-environment/bin/python -m tools.verify_agent_baseline \
  --wheel "$wheel" --sha256 "$sha256" --revision "$revision" \
  --artifact-directory /tmp/fr-agent-baseline-evidence
```

The evaluator validates the wheel hash and installed files. Its isolated
consumer process uses package metadata, root help text and public imports.
The process audit hook rejects checkout file reads, networking and subprocess
creation. The evaluator retains the independent expectations and verifies
weak coverage, exact-threshold abstention, true ties, zero-coverage and invalid
inputs, both multifactor score branches and 101 samples across the missing-input
interval [0.50, 0.80]. The numeric absolute tolerance is `1e-14`.
The JSON evidence records the supplied source revision, wheel hash, interpreter,
OS, dependencies, installed origin and observations.

The recorded wheel was rebuilt locally from the tag. On Linux x86-64 with
CPython 3.13.5, the clean installation had no optional backend dependencies.
Metadata's long description exposed the online agent guide. There was no
agent Project-URL, bundled discovery guide or root help pointer. The weak
classification selected `Min` with confidence about 0.0018154 and a top-two
margin about 0.0007805. With a threshold of 0.1 or a threshold equal to the
maximum grade, the policy abstained and retained the same grades.

This gate is the deterministic baseline. Candidate discovery checks depend
on #466 and #467. Integrate the corresponding candidate checks into the
existing installed wheel and sdist-derived wheel matrix under #379 when both
resources are available.

The [weak-winner comparison](../site/content/en/guides/scale-design.md#weak-winner)
shows how the same input changes under each scale. Run the
[standalone explanation](../../examples/scale_design.py) with the installed
candidate and compare the preserved grades and policy decisions.

## Paired independent pilot

1. Before testing, freeze unseen variants, independent answer keys, tolerances
   and rubric. Use shared capabilities for the paired comparison. Record
   exercises that require 2.2 separately. Keep prompts, expected answers and
   grader materials separate.
2. For each variant, start two fresh, isolated sessions, one per wheel. Use the
   same inputs and requirements, agent model/version, Python, tools, budgets
   and timeout. Randomize which version runs first using a recorded seed.
   Pass each session just the distribution name and problem. Leave installed
   metadata and public help accessible. Keep URLs, repository, implementation
   instructions, prior chat and expected answers outside the session.
3. Ask for executed code, checks and an explanation. Preserve attempts,
   failures and timeouts. Count deliberate source reads separately from
   interpreter imports and public help. Record the discovery path and time,
   failed imports, attempts to first correct result, invented methods,
   compatibility-only API use, context consumed or its labelled estimate,
   numeric errors and the explanation score. Record unavailable values as
   unknown.
4. Strip version identifiers from answers before scoring. A solution passes
   when it executes, matches the frozen numeric bounds and policy outcome,
   identifies the factor controlling the score, explains assumptions behind
   bounds, distinguishes grades from probabilities and handles no match.
   Record independent discovery and source-read counts separately from
   correctness. Reveal the version after grading.
5. For #432, report the counts in four paired outcomes: both pass, only 2.1.0
   passes, only 2.2 passes, neither passes. For pairs where both pass, compare
   time, tokens and deliberate source reads to the first correct solution.
   Keep failures and timeouts in the denominator. Save the paired data and
   record the artifact hashes, environment, trial count and frozen rubric.

The pilot remains pending. Run it before 2.2 qualification, then before
significant releases or after changes to discovery. Ordinary PR checks use
the deterministic gate and require no model provider or credentials.

## Проверка установленного пакета

Для сравнения подготовьте два чистых окружения с колёсами 2.1.0 и 2.2.
Укажите хеш каждого колеса, версию Python и состав зависимостей.
Детерминированная проверка запускается вне репозитория. Она сопоставляет оценки
принадлежности с эталоном, проверяет отказ от выбора при слабом покрытии и
границы итоговой оценки при неизвестном входе.

Для пилота дайте двум независимым сессиям одну и ту же новую задачу и
название пакета. Зафиксируйте модель, инструменты и лимиты. Случайно меняйте
порядок запуска версий внутри каждой пары. Проверяющий оценивает ответы по
заранее утверждённой рубрике и узнаёт версии после выставления оценок.
В отчёте для #432 сохраните все исходы, включая ошибки и превышения времени.
Время, токены и обращения к исходному коду сравнивайте среди пар, в которых
обе сессии решили задачу. Отсутствующие измерения помечайте как неизвестные.
