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

## Deterministic candidate gate

The existing #379 matrix runs the candidate check on the clean installed
wheel and the sdist-derived wheel. It retains the hash and source revision,
verifies installed files against the wheel, and records the interpreter, OS,
dependency set, commands, origin and observations. Its isolated consumer
rejects checkout reads, Python networking and child processes. It exercises
metadata, public help, both bundled quick starts and indexed modern imports.
The numerical checks use the same independent expectations as the baseline.
Negative fixtures reject missing bundled discovery, a compatibility-only
import and a wrong numerical result.

After installing a hash-verified wheel without dependencies in a dedicated
environment outside the checkout, run this from the checkout. Supply the
wheel's recorded digest and full revision.

```sh
/tmp/fr-agent-candidate-environment/bin/python -I tools/verify_installed_executables.py \
  --consumer-only --wheel "$wheel" --sha256 "$sha256" --revision "$revision" \
  --artifact-directory /tmp/fr-agent-candidate-evidence
```

The candidate evidence is `agent-consumer/candidate.json` in the requested
directory, with stdout and stderr retained separately. The command needs no
account, model, credentials or network access.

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
4. Strip version identifiers from answers before applying the rubric below.
   Record independent discovery and source reads separately from correctness.
   Reveal the version after grading.
5. For #432, report the counts in four paired outcomes: both pass, only 2.1.0
   passes, only 2.2 passes, neither passes. For pairs where both pass, compare
   time, tokens and deliberate source reads to the first correct solution.
   Keep failures and timeouts in the denominator. Save the paired data and
   record the artifact hashes, environment, trial count and frozen rubric.

The [paired pilot report](agent-usability-pilot.en.md) records the first
results. Repeat the pilot before significant releases or after changes to
discovery. Ordinary PR checks use the deterministic gate and require no
model provider or credentials.

### Predeclared rubric

Score each criterion as `1` when fully met or `0` otherwise. A solution
passes at `6/6`. Keep the individual scores for failed trials. Freeze the
inputs, answer key and tolerance before running either version. For normalized
scalar references, the default is absolute error at most `1e-12`; categorical
outcomes must match exactly.

| Criterion         | Evidence required                                                              |
| ----------------- | ------------------------------------------------------------------------------ |
| Execution         | Runs a complete calculation in the isolated installed environment.             |
| Numerical result  | Matches all required intermediates, outputs and missing-input bounds.          |
| Policy result     | Applies the requested policy and retains the correct term or abstention.       |
| Critical factor   | Identifies the branch or factor controlling the result and explains its role.  |
| Bounds            | Explains why the bounds apply and the assumptions on the missing input.        |
| Interpretation    | Distinguishes grades from probabilities and handles no match explicitly.       |

Record `source-free discovery` only when the agent finds and uses the public
installed interface without deliberate reads of library implementation files.
Count deliberate reads even if they occur after a working solution. Interpreter
imports and public help can be recorded separately and do not count as reads.
Use `unknown` when a measurement was unavailable. The six correctness checks
apply regardless of discovery path, source reads or use of compatibility APIs.

## Проверка установленного пакета

Для сравнения подготовьте два чистых окружения с колёсами 2.1.0 и 2.2.
Укажите хеш каждого колеса, версию Python и состав зависимостей.
Проверка кандидата запускается командой выше с `--consumer-only`, проверенным
хешем и исходной ревизией. Потребитель работает вне репозитория и проверяет
метаданные, справку, оба руководства из пакета и современные импорты из
указателя API. Численные проверки сопоставляют степени принадлежности с
эталоном, проверяют отказ от выбора при слабом покрытии и границы итоговой
оценки при неизвестном входе.

Для пилота дайте двум независимым сессиям одну и ту же новую задачу и
название пакета. Зафиксируйте модель, инструменты и лимиты. Случайно меняйте
порядок запуска версий внутри каждой пары. Проверяющий оценивает ответы по
заранее утверждённой рубрике и узнаёт версии после выставления оценок.
Каждый критерий даёт 1 балл при полном выполнении, иначе 0. Для зачёта нужны
6 из 6. Проверьте запуск, численные значения и границы, соблюдение политики,
объяснение решающего фактора, условия применимости границ и корректную
трактовку степеней принадлежности и отсутствия выбора. Для нормированных
значений используйте абсолютный допуск `1e-12`, если для задачи заранее не
зафиксирован другой допуск. Категориальный результат проверяйте точно.

В отчёте для #432 сохраните все исходы, включая ошибки и превышения времени.
Время, токены и обращения к исходному коду сравнивайте среди пар, в которых
обе сессии решили задачу. Чтение файлов реализации по инициативе агента
учитывайте отдельно от импортов интерпретатора и публичной справки. Неизвестные
измерения явно помечайте как неизвестные.
