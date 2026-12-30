# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Dispatch installed calculator commands through the v1 codecs and scalar API."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from importlib.metadata import PackageNotFoundError, version
from io import UnsupportedOperation
from pathlib import Path
from typing import TYPE_CHECKING, Literal, NoReturn, TextIO, cast

from ._defuzzifiers import _EvaluateMamdani
from ._cli_batch import EvaluateBatch, _BatchError
from ._cli_diagnostics import _DiagnosticResult, _DiagnosticUsageError
from ._cli_plot import _PlotOutputFormat, _PlotResult, _PlotUsageError
from ._config_composition import _DecodeComposition, _EncodeComposition
from ._config_json import _MAX_BYTES, _NUMBER, DecodeConfigJson, JsonNumber
from ._model_composition import _FailureCategory
from .composition import CompositionEvaluationError, OutputFailure
from .configuration import (
    ConfigurationError,
    MamdaniBinding,
    ModelConfiguration,
    ScaleDefinition,
    SugenoBinding,
    _DecodeModelData,
)
from .encoding import LinguisticCodec
from .exceptions import FuzzyRoutinesError, InvalidParameterError, InvalidParameterTypeError, NumericalError
from .inference import MamdaniResult, MamdaniRuleTrace, SugenoResult, SugenoRuleTrace
from .linguistic import FuzzificationPolicy
from .yaml_configuration import _RequireYaml

if TYPE_CHECKING:
    from .project_configuration import ProjectEvaluation, ProjectSnapshot

type _ErrorCategory = Literal["usage", "configuration", "evaluation", "io", "capability"]

_EXIT_CODES: dict[_ErrorCategory, int] = {
    "usage": 2, "configuration": 3, "evaluation": 4, "io": 5, "capability": 6,
}


class _CommandError(Exception):
    """Command failure classified by the calculator contract."""

    def __init__(self, category: _ErrorCategory, message: str, *, details: dict[str, object] | None = None) -> None:
        """Retain the exit category, diagnostic wording and optional location."""

        super().__init__(message)
        self.category = category
        self.details = {} if details is None else details


class _ArgumentParser(argparse.ArgumentParser):
    """Report syntax failures through the machine diagnostic stream."""

    def _Error(self, message: str) -> NoReturn:
        """Raise the syntax error for canonical stderr formatting."""

        raise _CommandError("usage", message)

    # Preserve the hook name imposed by argparse.
    error = _Error


def _Write(stream: TextIO, record: dict[str, object]) -> None:
    """Write one sorted, finite JSON object and LF."""

    payload = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    buffer = getattr(stream, "buffer", None)

    if buffer is None:
        stream.write(payload)

    else:
        buffer.write(payload.encode("utf-8"))


def _WriteResults(stream: TextIO, command: str, records: list[dict[str, object]] | str) -> None:
    """Write bounded records without leaving failed bytes in the interpreter's stdout buffer."""

    if not records:
        return

    destination: AbstractContextManager[TextIO]

    try:
        try:
            target = open(stream.fileno(), "w", encoding="utf-8", newline="\n", closefd=False)

        except UnsupportedOperation:
            destination = nullcontext(stream)

        else:
            destination = target

        with destination as output:
            if isinstance(records, str):
                output.write(records)

            else:
                for record in records:
                    _Write(output, {"resultVersion": 1, "command": command, **record})

            output.flush()

    except OSError as error:
        if command == "infer-batch":
            raise _BatchError("io", "output-write", str(error)) from error

        raise _CommandError("io", str(error)) from error


def _ParseNumber(token: str) -> float:
    """Decode one JSON number using the wire codec's binary64 checks."""

    try:
        number = DecodeConfigJson(token.encode("ascii"))

    except (ConfigurationError, UnicodeEncodeError) as error:
        raise _CommandError("usage", f"Invalid JSON number: {token!r}.") from error

    if not isinstance(number, JsonNumber) or number.token != token:
        raise _CommandError("usage", f"Invalid JSON number: {token!r}.")

    return number.binary64


def _InputOptions(
    numberOptions: Sequence[str], termOptions: Sequence[str],
) -> dict[str, float | str]:
    """Parse explicit bindings and reject duplicates across both option types."""

    values: dict[str, float | str] = {}

    for options, operand in ((numberOptions, "NUMBER"), (termOptions, "TERM")):
        for option in options:
            name, separator, token = option.partition("=")

            if not separator or not name or not token or name in values:
                raise _CommandError("usage", f"Expected a unique ID={operand} input: {option!r}.")

            values[name] = _ParseNumber(token) if operand == "NUMBER" else token

    return values


def _PlotAxes(
    options: Sequence[str], *, forPlot: bool = True, maxEvaluations: int = 10000,
) -> dict[str, tuple[float, float, int]]:
    """Parse ordered, inclusive axes before allocating a response or audit grid."""

    axes: dict[str, tuple[float, float, int]] = {}
    size = 1

    for option in options:
        name, separator, window = option.partition("=")
        fields = window.split(":")

        if not name or not separator or name in axes or len(fields) != 3 or (forPlot and len(axes) == 2):
            quantity = "one or two " if forPlot else ""

            raise _CommandError("usage", f"Use {quantity}unique --axis ID=LEFT:RIGHT:COUNT arguments.")

        left, right = map(_ParseNumber, fields[:2])
        count = fields[2]

        if not left < right or not re.fullmatch(r"[1-9][0-9]{0,4}", count) or int(count) < 2:
            raise _CommandError("usage", "An axis needs increasing bounds and an integer count of at least two.")

        size *= int(count)

        if size > maxEvaluations:
            subject = "Response plots" if forPlot else "Sampled audits"

            raise _CommandError("usage", f"{subject} allow at most {maxEvaluations} evaluations.")

        axes[name] = (left, right, int(count))

    return axes


def _Arguments(arguments: Sequence[str]) -> argparse.Namespace:
    """Parse supported calculator commands and their syntax-level values."""

    ruleHelp = "Labels alone cannot define a Sugeno model. Declare rules and numeric consequents in the model file."
    parser = _ArgumentParser(
        prog="fuzzyroutines", allow_abbrev=False,
        description="Validate a model or project, inspect memberships and evaluate rules. " + ruleHelp,
    )
    parser.add_argument("--version", action="store_true", help="show the installed package version")
    commands = parser.add_subparsers(dest="command")
    fisCommands = commands.add_parser("fis", allow_abbrev=False).add_subparsers(dest="fisAction", required=True)
    fisValidate = fisCommands.add_parser("validate", allow_abbrev=False, help="check the admitted text FIS profile")
    fisValidate.add_argument("--input", type=Path, required=True, metavar="PATH")
    fisValidate.add_argument("--no-firing", dest="noFiring", choices=("raise",), required=True)
    fisConvert = fisCommands.add_parser("convert", allow_abbrev=False, help="convert FIS and admitted JSON/YAML v1")
    fisConvert.add_argument("--input", type=Path, required=True, metavar="PATH")
    fisConvert.add_argument("--output", type=Path, required=True, metavar="PATH")
    fisConvert.add_argument("--no-firing", dest="noFiring", choices=("raise",))
    fisConvert.add_argument("--model", metavar="ID", help="select one model from a v1 project")
    fisConvert.add_argument("--name", metavar="NAME", help="declare the FIS system name for a v1 input")
    fisConvert.add_argument("--output-name", dest="outputName", metavar="NAME", help="declare the scalar Sugeno output name")
    fisConvert.add_argument(
        "--rule-order", dest="ruleOrder", action="append", default=[], metavar="RULE_NAME",
        help="repeat once per shared rule in the original order when exporting a composition",
    )
    fisConvert.add_argument("--discard-metadata", action="store_true", required=True)
    fisConvert.add_argument("--overwrite", action="store_true")

    for name in ("validate", "membership", "fuzzify", "infer", "infer-batch", "diagnose", "compose", "plot"):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--project", required=True, type=Path)

        if name not in ("validate", "compose"):
            command.add_argument("--model")

        if name in ("membership", "fuzzify"):
            command.add_argument("--scale", required=True)
            command.add_argument("--x", required=True)

        if name == "membership":
            command.add_argument("--term", required=True)

        if name == "infer":
            command.description = (
                ruleHelp + " Use --project with a model file, or select a model from a project with --model."
                " Pass numeric values with --input ID=NUMBER. To supply an exact term ID, use"
                " --term-input ID=TERM with --encoding representative-centroid. The input scale"
                " must declare representative windows and a centroid policy for term encoding."
            )
            command.add_argument("--evaluation")
            command.add_argument("--input", action="append", default=[])
            command.add_argument("--term-input", dest="termInput", action="append", default=[])
            command.add_argument("--encoding", choices=("representative-centroid",))
            command.add_argument("--explain", action="store_true")

        if name == "infer-batch":
            command.add_argument("--input", required=True, metavar="PATH", help="batch file or - for stdin")
            command.add_argument("--format", required=True, choices=("json", "csv"))
            command.add_argument("--on-error", dest="onError", choices=("fail-fast", "row"), default="fail-fast")
            command.add_argument("--backend", choices=("scalar", "numpy"), default="scalar")

        if name == "diagnose":
            source = command.add_mutually_exclusive_group()
            source.add_argument("--axis", action="append", default=[], metavar="ID=LEFT:RIGHT:COUNT")
            source.add_argument("--dataset", metavar="PATH", help="ordered dataset file or - for stdin")
            command.add_argument("--dataset-format", dest="datasetFormat", choices=("json", "csv"))
            command.add_argument("--input", action="append", default=[], metavar="ID=NUMBER")
            command.add_argument("--direction", action="append", default=[], metavar="ID=DIRECTION")
            command.add_argument("--absolute-tolerance", dest="absoluteTolerance", metavar="NUMBER")
            command.add_argument("--relative-tolerance", dest="relativeTolerance", metavar="NUMBER")
            command.add_argument("--max-evaluations", dest="maxEvaluations", type=int)
            command.add_argument("--format", choices=("json", "text"), default="json")

        if name == "compose":
            action = command.add_mutually_exclusive_group()
            action.add_argument("--export", action="store_true", help="print canonical composition JSON without evaluating")
            action.add_argument("--plot-output", dest="plotOutput", metavar="ID", help="plot the selected output component")
            command.add_argument("--input", action="append", default=[], metavar="ID=NUMBER")
            command.add_argument("--output", metavar="PATH")
            command.add_argument("--background", metavar="COLOR")
            command.add_argument("--overwrite", action="store_true")

        if name == "plot":
            target = command.add_mutually_exclusive_group()
            target.add_argument("--plot", metavar="ID")
            target.add_argument("--scale", metavar="ID")
            target.add_argument("--rules", action="store_true", help="plot one inference trace")
            target.add_argument("--response", action="store_true", help="plot a response curve or heatmap")
            command.add_argument("--input", action="append", default=[], metavar="ID=NUMBER")
            command.add_argument("--evaluation", metavar="ID", help="stored inputs for --rules")
            command.add_argument("--axis", action="append", default=[], metavar="ID=LEFT:RIGHT:COUNT")
            command.add_argument("--mobile", action="store_true", help="use a narrow rule or response figure")
            command.add_argument("--output", required=True, metavar="PATH")
            command.add_argument("--background", metavar="COLOR")
            command.add_argument("--overwrite", action="store_true")

    # argparse treats a negative exponent token as an option. Bind any valid
    # negative JSON number to --x before dispatching to the shared decoder.
    normalized = list(arguments)

    for index in range(len(normalized) - 1):
        token = normalized[index + 1]

        if normalized[index] == "--x" and token.startswith("-") and _NUMBER.fullmatch(token):
            normalized[index:index + 2] = [f"--x={token}"]
            break

    parsed = parser.parse_args(normalized)

    if parsed.version == (parsed.command is not None):
        raise _CommandError("usage", "Choose a command or --version.")

    if parsed.command in ("membership", "fuzzify"):
        parsed.x = _ParseNumber(parsed.x)

    if parsed.command == "infer":
        if bool(parsed.termInput) != (parsed.encoding is not None):
            raise _CommandError("usage", "--term-input and --encoding representative-centroid require each other.")

        parsed.input = _InputOptions(parsed.input, parsed.termInput)

    if parsed.command == "diagnose":
        if parsed.datasetFormat is not None and parsed.dataset is None:
            raise _CommandError("usage", "--dataset-format requires --dataset.")

        if not (parsed.axis or parsed.dataset is not None) and (
            parsed.input or parsed.direction or any(
                setting is not None for setting in (parsed.absoluteTolerance, parsed.relativeTolerance, parsed.maxEvaluations)
            )
        ):
            raise _CommandError("usage", "Sampling settings require --axis or --dataset.")

        parsed.maxEvaluations = 10_000 if parsed.maxEvaluations is None else parsed.maxEvaluations

        if not 1 <= parsed.maxEvaluations <= 10_000:
            raise _CommandError("usage", "--max-evaluations must be between 1 and 10000.")

        parsed.axis = _PlotAxes(parsed.axis, forPlot=False, maxEvaluations=parsed.maxEvaluations)
        parsed.input = cast(dict[str, float], _InputOptions(parsed.input, ()))
        parsed.direction = _InputOptions((), parsed.direction)
        parsed.absoluteTolerance = 0 if parsed.absoluteTolerance is None else _ParseNumber(parsed.absoluteTolerance)
        parsed.relativeTolerance = 0 if parsed.relativeTolerance is None else _ParseNumber(parsed.relativeTolerance)

        if min(parsed.absoluteTolerance, parsed.relativeTolerance) < 0:
            raise _CommandError("usage", "Audit tolerances must be non-negative.")

    if parsed.command == "compose":
        if (parsed.plotOutput is None) != (parsed.output is None):
            raise _CommandError("usage", "--plot-output and --output require each other.")

        if parsed.plotOutput == "":
            raise _CommandError("usage", "--plot-output requires a non-empty ID.")

        if (parsed.background is not None or parsed.overwrite) and parsed.plotOutput is None:
            raise _CommandError("usage", "Figure settings require --plot-output.")

        if parsed.export and parsed.input:
            raise _CommandError("usage", "--export takes no observation inputs.")

        parsed.input = _InputOptions(parsed.input, ())

        if parsed.plotOutput:
            parsed.plotFormat = _PlotOutputFormat(parsed.output, parsed.background)

    if parsed.command == "plot":
        if parsed.evaluation is not None and not parsed.rules:
            raise _CommandError("usage", "--evaluation requires --rules.")

        if parsed.response != bool(parsed.axis):
            raise _CommandError("usage", "--response requires one or two --axis arguments and vice versa.")

        if parsed.input and not (parsed.rules or parsed.response):
            raise _CommandError("usage", "Plot inputs require --rules or --response.")

        if parsed.mobile and not (parsed.rules or parsed.response):
            raise _CommandError("usage", "--mobile requires --rules or --response.")

        parsed.axis = _PlotAxes(parsed.axis)
        parsed.input = _InputOptions(parsed.input, ())
        parsed.plotFormat = _PlotOutputFormat(parsed.output, parsed.background)

    return parsed


def _ReadConfiguration(path: Path) -> bytes:
    """Read at most the configured document budget plus one byte."""

    try:
        with path.open("rb") as source:
            return source.read(_MAX_BYTES + 1)

    except OSError as error:
        raise _CommandError("io", str(error)) from error


def _Load(path: Path, *, encoded: bytes | None = None) -> ModelConfiguration | ProjectSnapshot:
    """Load one bounded v1 envelope with lazy codec validation."""

    suffix = path.suffix.lower()

    if suffix not in (".json", ".yaml", ".yml"):
        raise _CommandError("configuration", f"Unsupported configuration suffix: {suffix!r}.")

    if encoded is None:
        encoded = _ReadConfiguration(path)

    try:
        if suffix == ".json":
            wire = DecodeConfigJson(encoded)

            if not isinstance(wire, dict) or wire.get("kind") != "project":
                return _DecodeModelData(wire)

            formatName: Literal["json", "yaml"] = "json"

        else:
            _RequireYaml()
            from ._config_yaml import DecodeConfigYaml

            wire = DecodeConfigYaml(encoded)

            if not isinstance(wire, dict) or wire.get("kind") != "project":
                return _DecodeModelData(wire)

            formatName = "yaml"

        from .project_configuration import LoadProject

        return LoadProject(encoded, formatName=formatName)

    except ImportError as error:
        raise _CommandError("capability", str(error)) from error


def _ScaleResult(command: argparse.Namespace, model: ModelConfiguration) -> dict[str, object]:
    """Return membership or ordered fuzzification evidence using wire IDs."""

    definition = model.scales.get(command.scale)

    if definition is None:
        raise _CommandError("usage", f"Unknown scale ID: {command.scale!r}.")

    terms = dict(zip(definition.termIds, definition.scale.terms, strict=True))
    result: dict[str, object] = {"scale": command.scale, "coordinate": command.x}

    if command.command == "membership":
        term = terms.get(command.term)

        if term is None:
            raise _CommandError("usage", f"Unknown term ID: {command.term!r}.")

        result.update(term=command.term, grade=float(term.fuzzySet.Membership(command.x)))

        return result

    fuzzified = definition.scale.Fuzzify(command.x, definition.fuzzification)
    idsByName = {term.name: termId for termId, term in terms.items()}
    result.update(
        memberships=[
            {"term": idsByName[item.term.name], "grade": float(item.grade)} for item in fuzzified.memberships
        ],
        confidence=float(fuzzified.confidence),
        tiedTerms=[idsByName[term.name] for term in fuzzified.tiedTerms],
        selectedTerms=[idsByName[term.name] for term in fuzzified.selectedTerms],
        match=fuzzified.isMatch,
    )

    return result


def _Representative(definition: ScaleDefinition, termName: str, inputId: str) -> float:
    """Encode an exact label using its declared scale windows and centroid policy."""

    representatives = definition.representatives

    if representatives is None:
        raise _CommandError("evaluation", f"Input {inputId!r} has no declared representative windows.")

    codec = LinguisticCodec(
        definition.scale, representatives.domains, definition.fuzzification or FuzzificationPolicy(),
        representatives.policy,
    )

    return float(codec.EncodeLabel(termName))


def _Infer(
    model: ModelConfiguration, values: dict[str, float | str], explain: bool,
) -> dict[str, object]:
    """Evaluate the selected rule model and render its optional wire-ID trace."""

    binding = model.inference

    if binding is None:
        raise _CommandError("usage", "The selected model has no inference rules.")

    inputIds = {inputId for inputId, _ in binding.inputs}

    if values.keys() != inputIds:
        missing = sorted(inputIds - values.keys())
        unknown = sorted(values.keys() - inputIds)

        raise _CommandError("usage", f"Input IDs must match the model. Missing: {missing}; unknown: {unknown}.")

    variables = tuple(zip(binding.inputs, binding.model.inputs, strict=True))
    inputs: dict[str, float] = {}
    termBindings: list[tuple[str, ScaleDefinition, str, str]] = []

    for (inputId, scaleId), variable in variables:
        value = values[inputId]

        if isinstance(value, str):
            definition = model.scales[scaleId]
            termNames = {termId: term.name for termId, term in zip(definition.termIds, definition.scale.terms, strict=True)}
            termName = termNames.get(value)

            if termName is None:
                raise _CommandError("usage", f"Unknown term ID {value!r} for input {inputId!r}.")

            termBindings.append((variable.name, definition, termName, inputId))

        else:
            inputs[variable.name] = value

    for variableName, definition, termName, inputId in termBindings:
        inputs[variableName] = _Representative(definition, termName, inputId)

    evaluated: MamdaniResult | SugenoResult

    if isinstance(binding, MamdaniBinding):
        choice = binding.centroid or binding.defuzzification
        selected = _EvaluateMamdani(
            binding.model, inputs, None if choice is None else choice.domain,
            None if binding.centroid is None else binding.centroid.policy,
            None if binding.defuzzification is None else binding.defuzzification.method,
        )
        evaluated = selected.trace
        method, output = selected.method, selected.value
        kind = "mamdani"

    else:
        evaluated = binding.model.Evaluate(inputs)
        method, output = evaluated.method, evaluated.value
        kind = "sugeno"

    result: dict[str, object] = {
        "kind": kind, "method": method, "value": None if output is None else float(output),
    }

    if explain:
        result["trace"] = _InferenceTrace(model, binding, evaluated)

    return result


def _InferenceTrace(
    model: ModelConfiguration, binding: MamdaniBinding | SugenoBinding, evaluated: MamdaniResult | SugenoResult,
) -> dict[str, object]:
    """Serialize a scalar trace using the component model's exact wire IDs."""

    variables = zip(binding.inputs, binding.model.inputs, strict=True)
    inputTerms = {
        (variable.name, term.name): (inputId, termId)
        for ((inputId, scaleId), variable) in variables
        for termId, term in zip(model.scales[scaleId].termIds, model.scales[scaleId].scale.terms, strict=True)
    }
    grades = []

    for item in evaluated.inputGrades:
        inputId, termId = inputTerms[(item.variable, item.term)]
        grades.append({"input": inputId, "term": termId, "grade": float(item.grade)})

    ruleTraces: Sequence[MamdaniRuleTrace | SugenoRuleTrace] = evaluated.rules
    rules = [
        {"rule": ruleId, "antecedentGrade": float(rule.antecedentGrade),
         "weight": float(rule.weight), "firingStrength": float(rule.firingStrength)}
        for ruleId, rule in zip(binding.ruleIds, ruleTraces, strict=True)
    ]

    if isinstance(evaluated, SugenoResult):
        for row, rule in zip(rules, evaluated.rules, strict=True):
            row.update(
                consequentValue=float(rule.consequentValue),
                normalizedStrength=float(rule.normalizedStrength),
                contribution=float(rule.contribution),
            )

    return {"inputGrades": grades, "rules": rules}


def _ProjectSelection(
    command: argparse.Namespace, project: ProjectSnapshot,
) -> tuple[ModelConfiguration, ProjectEvaluation | None]:
    """Resolve an exact model ID and an optional scenario in contract order."""

    modelId = command.model
    evaluationId = getattr(command, "evaluation", None)
    evaluation = None

    if evaluationId is not None:
        evaluation = project.evaluations.get(evaluationId)

        if evaluation is None:
            raise _CommandError("usage", f"Unknown evaluation ID: {evaluationId!r}.")

        if modelId is not None and modelId != evaluation.modelId:
            raise _CommandError("usage", f"Evaluation {evaluationId!r} belongs to model {evaluation.modelId!r}.")

        modelId = evaluation.modelId

    try:
        model = project.SelectModel(modelId)

    except KeyError as error:
        message = "An explicit project model ID is required." if modelId is None else f"Unknown model ID: {modelId!r}."

        raise _CommandError("usage", message) from error

    defaults = project.defaults

    if (
        command.command == "infer" and evaluation is None and not command.input and defaults is not None
        and defaults.evaluationId is not None and model is project.models[defaults.modelId]
    ):
        evaluation = project.evaluations[defaults.evaluationId]

    return model, evaluation


def _RunPlot(render: Callable[[], dict[str, object]]) -> dict[str, object]:
    """Apply the calculator's standard categories to a figure request."""

    try:
        return render()

    except ImportError as error:
        message = str(error)

        if "fuzzyroutines[plot]" not in message:
            message = f"{message} Install fuzzyroutines[plot] for scientific plot rendering."

        raise _CommandError("capability", message) from error

    except OSError as error:
        raise _CommandError("io", str(error)) from error

    except (ArithmeticError, RuntimeError, TypeError, ValueError) as error:
        raise _CommandError("evaluation", str(error)) from error


def _Compose(command: argparse.Namespace) -> dict[str, object] | str:
    """Export, evaluate, or plot one explicitly selected composition envelope."""

    if command.project.suffix.lower() != ".json":
        raise _CommandError("configuration", "Composition v1 is supported as JSON only.")

    try:
        snapshot = _DecodeComposition(_ReadConfiguration(command.project))

        if command.export:
            return _EncodeComposition(snapshot).decode("utf-8")

    except ImportError as error:
        raise _CommandError("capability", str(error)) from error

    inputs: dict[str, float] = command.input
    composition = snapshot.composition

    if inputs.keys() != set(composition.inputIds):
        raise _CommandError("usage", f"Input IDs must match the composition: {list(composition.inputIds)!r}.")

    if command.plotOutput:
        from .rule_plots import ExportRulePlot

        def Render() -> dict[str, object]:
            """Render the designated component with its bound observation and provenance."""

            for source, output in zip(snapshot.sources, composition.outputs, strict=True):
                if source.outputId == command.plotOutput:
                    model = snapshot.project.models[source.modelId]
                    binding = cast(MamdaniBinding | SugenoBinding, model.inference)
                    ExportRulePlot(
                        output.model, {name: inputs[inputId] for name, inputId in output.inputs}, command.output,
                        title=f"Output {source.outputId} · model {source.modelId}", ruleIds=binding.ruleIds,
                        integrationDomain=output.integrationDomain, centroidPolicy=output.centroidPolicy,
                        formatName=command.plotFormat, background=command.background, overwrite=command.overwrite,
                    )

                    return {"id": source.outputId, "model": source.modelId, "output": command.output, "format": command.plotFormat}

            raise _CommandError("usage", f"Unknown composition output ID: {command.plotOutput!r}.")

        return _RunPlot(Render)

    results: list[dict[str, object]] = []

    for source, record in zip(snapshot.sources, composition.Evaluate(inputs), strict=True):
        model = snapshot.project.models[source.modelId]
        binding = cast(MamdaniBinding | SugenoBinding, model.inference)
        outcome = record.outcome
        result: dict[str, object] = {"id": record.outputId, "model": source.modelId, "inputBindings": dict(source.routes)}

        if isinstance(outcome, OutputFailure):
            result["error"] = {"category": outcome.category, "message": outcome.message}

        else:
            result.update(
                kind="mamdani" if isinstance(outcome, MamdaniResult) else "sugeno",
                method=outcome.method, value=None if outcome.value is None else float(outcome.value),
                trace=_InferenceTrace(model, binding, outcome),
            )

        results.append(result)

    return {"kind": "composition", "schemaVersion": 1, "inputOrder": composition.inputIds,
            "inputs": inputs, "failurePolicy": composition.failurePolicy, "outputs": results}


def _FisCommand(command: argparse.Namespace) -> dict[str, object]:
    """Validate or publish an explicitly selected exchange format without inference."""

    from ._fis_conversion import _NativeProject, _ReadFisModel
    from .fis import FisError
    from .fis_writer import _PublishExchange

    formats = {".fis": "fis", ".json": "json", ".yaml": "yaml", ".yml": "yaml"}
    sourceFormat = formats.get(command.input.suffix.lower())

    try:
        if command.fisAction == "validate":
            if sourceFormat != "fis":
                raise _CommandError("usage", "Use a .fis input for FIS validation.")

            source = _ReadFisModel(_ReadConfiguration(command.input)).document
            return {
                "operation": "validate", "format": "fis", "name": source.system.name.value,
                "modelType": source.system.kind.value, "noFiring": "raise",
                "inputs": [item.name.value for item in source.inputs],
                "outputs": [item.name.value for item in source.outputs], "rules": len(source.rules),
            }

        targetFormat = formats.get(command.output.suffix.lower())

        if sourceFormat is None or targetFormat is None or (sourceFormat == "fis") == (targetFormat == "fis"):
            raise _CommandError("usage", "Choose .fis on one side and JSON or YAML v1 on the other.")

        if command.input.resolve() == command.output.resolve() or (
            command.input.exists() and command.output.exists() and command.input.samefile(command.output)
        ):
            raise _CommandError("usage", "Input and output must identify different files.")

        if sourceFormat == "fis":
            if command.noFiring != "raise" or command.ruleOrder or any(
                value is not None for value in (command.model, command.name, command.outputName)
            ):
                raise _CommandError("usage", "FIS input requires --no-firing raise and takes no export options.")

            imported = _ReadFisModel(_ReadConfiguration(command.input))
            target = _NativeProject(imported, cast(Literal["json", "yaml"], targetFormat))

        else:
            if command.name is None or command.noFiring is not None:
                raise _CommandError("usage", "FIS output requires --name and takes no --no-firing option.")

            target = _FisExport(command, sourceFormat)

        _PublishExchange(command.output, target, overwrite=command.overwrite)
        return {"operation": "convert", "sourceFormat": sourceFormat, "format": targetFormat, "output": str(command.output)}

    except FisError as error:
        raise _CommandError("configuration", str(error), details={
            "detailCategory": error.category, "path": error.path, "line": error.line,
        }) from error

    except ImportError as error:
        raise _CommandError("capability", str(error)) from error

    except OSError as error:
        raise _CommandError("io", str(error)) from error


def _FisExport(command: argparse.Namespace, sourceFormat: str) -> bytes:
    """Distinguish a validated scalar configuration from the JSON composition codec."""

    from ._fis_conversion import _CompositionToFis, _NativeToFis
    from .fis import FisError

    encoded = _ReadConfiguration(command.input)

    if sourceFormat == "json":
        wire = DecodeConfigJson(encoded, embeddedProject=True)

    else:
        _RequireYaml()
        from ._config_yaml import DecodeConfigYaml

        wire = DecodeConfigYaml(encoded)

    if isinstance(wire, dict) and wire.get("kind") == "composition":
        if sourceFormat != "json":
            raise FisError(
                "Only the existing JSON composition v1 format is supported.",
                category="unsupported_semantics", path="System.Type",
            )

        if command.model is not None or command.outputName is not None or not command.ruleOrder:
            raise _CommandError("usage", "A composition requires explicit --rule-order entries and takes no scalar selectors.")

        return _CompositionToFis(encoded, name=command.name, ruleOrder=tuple(command.ruleOrder))

    if command.ruleOrder:
        raise _CommandError("usage", "--rule-order is only for a JSON composition.")

    loaded = _Load(command.input, encoded=encoded)

    if isinstance(loaded, ModelConfiguration):
        if command.model is not None:
            raise _CommandError("usage", "Standalone models do not accept a model selector.")

        model = loaded

    else:
        model, _ = _ProjectSelection(command, loaded)
        modelId = command.model

        if modelId is None and loaded.defaults is not None:
            modelId = loaded.defaults.modelId

        if modelId is not None and loaded.units.get(modelId):
            raise FisError(
                "FIS cannot represent named project units.",
                category="unsupported_semantics", path="System.Units",
            )

    return _NativeToFis(model, name=command.name, outputName=command.outputName)


def _Dispatch(command: argparse.Namespace) -> dict[str, object] | list[dict[str, object]] | str:
    """Validate the entire envelope before resolving targets and running evaluation."""

    if command.command == "compose":
        return _Compose(command)

    if command.command == "fis":
        return _FisCommand(command)

    document = _Load(command.project)
    standalone = isinstance(document, ModelConfiguration)

    if command.command == "validate":
        return {"kind": "model" if standalone else "project", "schemaVersion": 1}

    if command.command == "plot":
        return _RunPlot(lambda: _PlotResult(command, document))

    if isinstance(document, ModelConfiguration):
        if command.model is not None or getattr(command, "evaluation", None) is not None:
            raise _CommandError("usage", "Standalone models do not accept model or evaluation selectors.")

        model, evaluation = document, None

    else:
        model, evaluation = _ProjectSelection(command, document)

    if command.command == "infer":
        values: dict[str, float | str] = {}

        if evaluation is not None:
            values.update(evaluation.inputs)

        values.update(command.input)
        explain = command.explain or (evaluation is not None and evaluation.trace)

        return _Infer(model, values, explain)

    if command.command == "infer-batch":
        return EvaluateBatch(
            model, command.input, command.format, command.onError, command.backend, sys.stdin,
            lambda values: _Infer(model, values, False),
        )

    if command.command == "diagnose":
        return _DiagnosticResult(command, model, sys.stdin)

    return _ScaleResult(command, model)


def Main(arguments: Sequence[str] | None = None) -> int:
    """Run the installed calculator and return its exit status."""

    try:
        command = _Arguments(sys.argv[1:] if arguments is None else arguments)

        if command.version:
            try:
                packageVersion = version("fuzzyroutines")

            except PackageNotFoundError:
                packageVersion = "(uninstalled)"

            print(f"fuzzyroutines {packageVersion}")

            return 0

        result = _Dispatch(command)

        records: list[dict[str, object]] | str = [{"result": result}] if isinstance(result, dict) else result
        _WriteResults(sys.stdout, command.command, records)

    except SystemExit as error:
        return int(error.code or 0)

    except _BatchError as error:
        diagnostic: dict[str, object] = {"resultVersion": 1, "error": error.Diagnostic()}

        if error.row is not None:
            diagnostic["row"] = error.row

        _Write(sys.stderr, diagnostic)

        return _EXIT_CODES[error.category]

    except (_CommandError, _PlotUsageError, _DiagnosticUsageError) as error:
        category = error.category if isinstance(error, _CommandError) else "usage"
        details = error.details if isinstance(error, _CommandError) else {}
        _Write(sys.stderr, {"resultVersion": 1, "error": {"category": category, "message": str(error), **details}})

        return _EXIT_CODES[category]

    except ConfigurationError as error:
        _Write(sys.stderr, {"resultVersion": 1, "error": {
            "category": "configuration", "message": str(error),
            "detailCategory": error.category, "pointer": error.pointer,
        }})

        return _EXIT_CODES["configuration"]

    except CompositionEvaluationError as error:
        cause = error.__cause__
        diagnostic = {"category": "evaluation", "output": error.outputId, "message": str(cause or error)}

        if isinstance(cause, (InvalidParameterError, InvalidParameterTypeError, NumericalError)):
            diagnostic["detailCategory"] = _FailureCategory(cause)

        _Write(sys.stderr, {"resultVersion": 1, "error": diagnostic})

        return _EXIT_CODES["evaluation"]

    except FuzzyRoutinesError as error:
        _Write(sys.stderr, {"resultVersion": 1, "error": {"category": "evaluation", "message": str(error)}})

        return _EXIT_CODES["evaluation"]

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
