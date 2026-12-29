# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Bind calculator diagnostic inputs and serialize explicit rule evidence."""

from argparse import Namespace
from collections import Counter
from collections.abc import Mapping
from fractions import Fraction
from typing import Literal, TextIO, cast

from ._cli_batch import _BatchError, _BindRow, _ReadSource, _ReadTable
from ._plot_sampling import _ClosedPlotGrid
from .configuration import MamdaniBinding, ModelConfiguration
from .exceptions import InvalidDomainError, InvalidParameterError, InvalidParameterTypeError
from .membership import MembershipScalar
from .rule_audits import AuditRules, InputSensitivity, RuleAudit, _Direction
from .rule_diagnostics import InspectRules, RuleDiagnostic


class _DiagnosticUsageError(Exception):
    """The supplied sampling plan cannot bind to the selected model."""


def _ReadDataset(
    source: str, formatName: Literal["json", "csv"], stdin: TextIO, names: Mapping[str, str], maxEvaluations: int,
) -> tuple[tuple[str | int, Mapping[str, MembershipScalar]], ...]:
    """Read the calculator table format, binding every non-fixed input once."""

    wireColumns, wireRows = _ReadTable(_ReadSource(source, stdin), formatName)
    hasId = bool(wireColumns) and wireColumns[0] == "$id"
    columns = tuple(column for column in wireColumns[int(hasId):] if isinstance(column, str))

    if len(columns) + int(hasId) != len(wireColumns) or len(columns) != len(names) or set(columns) != names.keys():
        raise _DiagnosticUsageError(f"Dataset columns must contain each non-fixed input ID once: {list(names)!r}.")

    if not 1 <= len(wireRows) <= maxEvaluations:
        raise _DiagnosticUsageError(f"Dataset requires between 1 and {maxEvaluations} observations.")

    internalNames = tuple(names[column] for column in columns)
    rows = []

    for index, row in enumerate(wireRows):
        bound = _BindRow(index, row, columns, hasId, formatName)

        if isinstance(bound.coordinates, _BatchError):
            bound.coordinates.row = bound.identity

            raise bound.coordinates

        sourceId = cast(str, bound.identity["id"]) if hasId else index
        rows.append((sourceId, dict(zip(internalNames, bound.coordinates, strict=True))))

    return tuple(rows)


def _Coordinates(inputs: tuple[tuple[str, MembershipScalar], ...], inputIds: Mapping[str, str]) -> dict[str, float]:
    """Serialize stable wire IDs and scalar coordinates with calculator numeric conventions."""

    return {inputIds[name]: float(value) for name, value in inputs}


def _ExactNumber(value: Fraction | None) -> str | None:
    """Keep exact sampled differences even when they exceed binary64 range."""

    return None if value is None else str(value)


def _DirectionResult(axis: InputSensitivity, inputIds: Mapping[str, str]) -> dict[str, object]:
    """Serialize the directional evidence for one exact wire input ID."""

    witness = axis.witness
    pair = None if witness is None else {
        "leftSampleId": witness.leftSampleId, "rightSampleId": witness.rightSampleId,
        "leftCoordinate": float(witness.leftCoordinate), "rightCoordinate": float(witness.rightCoordinate),
        "leftOutput": float(witness.leftOutput), "rightOutput": float(witness.rightOutput),
        "fixedInputs": _Coordinates(witness.fixedInputs, inputIds),
        "wrongWayStep": _ExactNumber(witness.wrongWayStep), "allowedStep": _ExactNumber(witness.allowedStep),
    }

    return {
        "input": inputIds[axis.inputName], "direction": axis.direction, "status": axis.status,
        "eligiblePairCount": axis.eligiblePairCount, "violatingPairCount": axis.violatingPairCount,
        "maxAbsoluteStep": _ExactNumber(axis.maxAbsoluteStep), "largestWrongWayStep": _ExactNumber(axis.largestWrongWayStep),
        "repeatedCoordinateCount": axis.repeatedCoordinateCount, "incomparableSampleCount": axis.incomparableSampleCount,
        "insufficientSliceCount": axis.insufficientSliceCount, "witness": pair,
    }


def _SampleCounts(report: RuleAudit) -> dict[str, int]:
    """Keep every sample outcome category visible even when its count is zero."""

    counts: Counter[str] = Counter(sample.status for sample in report.samples)

    return {status: counts[status] for status in ("ok", "no-firing", "invalid", "undefined", "numerical")}


def _SampledResult(report: RuleAudit, inputIds: Mapping[str, str], ruleIds: tuple[str, ...]) -> dict[str, object]:
    """Serialize the bounded sampled report in schema v1."""

    negation = report.policy.negation
    centroid = report.centroidPolicy
    domain = report.integrationDomain

    return {
        "sampleKind": report.sampleKind,
        "inputOrder": [inputIds[name] for name in report.inputNames],
        "ruleOrder": list(ruleIds),
        "grid": None if report.grid is None else {inputIds[name]: [float(value) for value in axis] for name, axis in report.grid},
        "fixedInputs": _Coordinates(report.fixedInputs, inputIds),
        "maxEvaluations": report.maxEvaluations,
        "absoluteTolerance": _ExactNumber(report.absoluteTolerance),
        "relativeTolerance": _ExactNumber(report.relativeTolerance),
        "operators": {
            "conjunction": report.policy.conjunction.family,
            "disjunction": report.policy.disjunction.family,
            "negation": {"family": negation.family, "alpha": None if negation.alpha is None else float(negation.alpha)},
            "activation": None if report.activation is None else report.activation.family,
            "aggregation": None if report.aggregation is None else report.aggregation.family,
        },
        "outputMethod": report.outputMethod,
        "integrationDomain": None if domain is None else {"left": float(domain.left), "right": float(domain.right)},
        "centroidPolicy": None if centroid is None else {
            "absoluteTolerance": float(centroid.absoluteTolerance),
            "relativeTolerance": float(centroid.relativeTolerance),
            "maximumDepth": centroid.maximumDepth,
        },
        "sampleCounts": _SampleCounts(report),
        "samples": [
            {
                "id": sample.sampleId, "inputs": _Coordinates(sample.inputs, inputIds), "status": sample.status,
                "output": None if sample.output is None else float(sample.output),
                "firingStrengths": None if sample.firingStrengths is None else [float(strength) for strength in sample.firingStrengths],
                "message": sample.message,
            }
            for sample in report.samples
        ],
        "ruleCoverage": [
            {
                "rule": ruleId, "evaluatedSampleCount": item.evaluatedSampleCount, "firedSampleCount": item.firedSampleCount,
                "maximumFiringStrength": None if item.maximumFiringStrength is None else float(item.maximumFiringStrength),
            }
            for ruleId, item in zip(ruleIds, report.ruleCoverage, strict=True)
        ],
        "inputSensitivity": [_DirectionResult(axis, inputIds) for axis in report.inputSensitivity],
    }


def _StructuralResult(finding: RuleDiagnostic, ruleIds: tuple[str, ...]) -> dict[str, object]:
    """Use wire rule IDs in machine diagnostics and keep human messages readable."""

    related = finding.relatedRuleIndex

    return {
        "code": finding.code, "severity": finding.severity, "rule": ruleIds[finding.ruleIndex],
        "relatedRule": None if related is None else ruleIds[related], "message": finding.message,
    }


def _TextReport(
    kind: str, findings: tuple[RuleDiagnostic, ...], report: RuleAudit | None,
    inputIds: Mapping[str, str], ruleIds: tuple[str, ...],
) -> str:
    """Render findings, sampled counts and reproducible witness coordinates for people."""

    lines = [f"{kind} rule diagnostics", f"Structural findings: {len(findings)}"]

    for item in findings:
        rule = ruleIds[item.ruleIndex]
        related = "" if item.relatedRuleIndex is None else f" (related rule: {ruleIds[item.relatedRuleIndex]})"
        lines.append(f"  {item.severity} {item.code} [{rule}]{related}: {item.message}")

    if report is not None:
        counts = ", ".join(f"{status}={count}" for status, count in _SampleCounts(report).items())
        lines.append(f"Sampled {len(report.samples)} ({report.sampleKind}): {counts}")
        lines.append(f"Output method: {report.outputMethod}; conjunction: {report.policy.conjunction.family}")
        lines.append(f"Tolerances: absolute={report.absoluteTolerance:.6g}, relative={report.relativeTolerance:.6g}")

        for sample in report.samples:
            if sample.status != "ok":
                coordinates = ", ".join(f"{key}={value!r}" for key, value in _Coordinates(sample.inputs, inputIds).items())
                lines.append(f"  sample {sample.sampleId!r} ({coordinates}): {sample.status}")

        for ruleId, coverage in zip(ruleIds, report.ruleCoverage, strict=True):
            lines.append(f"  rule {ruleId}: fired in {coverage.firedSampleCount}/{coverage.evaluatedSampleCount} known samples")

        for axis in report.inputSensitivity:
            witness = axis.witness
            step = "unavailable" if axis.maxAbsoluteStep is None else f"{axis.maxAbsoluteStep:.6g}"
            lines.append(f"  {inputIds[axis.inputName]} ({axis.direction}): {axis.status}, "
                         f"{axis.violatingPairCount}/{axis.eligiblePairCount} violating pairs, max absolute step {step}")

            if axis.incomparableSampleCount:
                lines.append(f"    incomparable rows: {axis.incomparableSampleCount}; repeated positions: "
                             f"{axis.repeatedCoordinateCount}; slices without pairs: {axis.insufficientSliceCount}")

            if witness is not None:
                left = f"{witness.leftSampleId!r} ({float(witness.leftCoordinate)!r} -> {float(witness.leftOutput)!r})"
                right = f"{witness.rightSampleId!r} ({float(witness.rightCoordinate)!r} -> {float(witness.rightOutput)!r})"
                fixed = ", ".join(f"{key}={value!r}" for key, value in _Coordinates(witness.fixedInputs, inputIds).items())
                lines.append(f"    witness: {left} to {right}; fixed inputs: {fixed or 'none'}")

        lines.append("Directional findings describe this sample only.")

    return "\n".join(lines) + "\n"


def _DiagnosticResult(command: Namespace, model: ModelConfiguration, stdin: TextIO) -> dict[str, object] | str:
    """Combine structural inspection and optional sampled auditing without editing the model."""

    binding = model.inference

    if binding is None:
        raise _DiagnosticUsageError("The selected model has no inference rules.")

    scalarModel = binding.model
    mamdani = binding if isinstance(binding, MamdaniBinding) else None
    findings = InspectRules(scalarModel.inputs, scalarModel.rules, output=mamdani.model.output if mamdani is not None else None)
    names = {wireId: variable.name for (wireId, _), variable in zip(binding.inputs, scalarModel.inputs, strict=True)}
    inputIds = {name: wireId for wireId, name in names.items()}
    report = None

    if command.axis or command.dataset is not None:
        fixed: dict[str, float] = command.input
        axes: dict[str, tuple[float, float, int]] = command.axis
        directions: dict[str, _Direction] = command.direction

        if not (directions.keys() | fixed.keys()) <= names.keys():
            raise _DiagnosticUsageError("Use exact declared model input IDs for --direction and --input.")

        if any(value not in ("nondecreasing", "nonincreasing", "unchecked") for value in directions.values()):
            raise _DiagnosticUsageError("Expected --direction ID=nondecreasing, ID=nonincreasing or ID=unchecked.")

        varying = {wireId: name for wireId, name in names.items() if wireId not in fixed}

        if axes and axes.keys() != varying.keys():
            raise _DiagnosticUsageError("Bind each model input exactly once as a fixed value or an axis.")

        centroid = mamdani.centroid if mamdani is not None else None
        geometric = mamdani.defuzzification if mamdani is not None else None
        output = centroid or geometric

        if mamdani is not None and output is None:
            raise _DiagnosticUsageError("A sampled Mamdani audit needs a configured centroid or defuzzification domain.")

        try:
            grid = {names[wireId]: _ClosedPlotGrid(*axis) for wireId, axis in axes.items()} if axes else None
            dataset = None if command.dataset is None else _ReadDataset(
                command.dataset, command.datasetFormat or "json", stdin, varying, command.maxEvaluations,
            )
            report = AuditRules(
                scalarModel, grid=grid, dataset=dataset, fixedInputs={names[key]: value for key, value in fixed.items()},
                directions={names[key]: direction for key, direction in directions.items()},
                integrationDomain=None if output is None else output.domain,
                centroidPolicy=None if centroid is None else centroid.policy,
                defuzzificationMethod=None if geometric is None else geometric.method,
                absoluteTolerance=command.absoluteTolerance, relativeTolerance=command.relativeTolerance,
                maxEvaluations=command.maxEvaluations,
            )

        except (InvalidDomainError, InvalidParameterError, InvalidParameterTypeError) as error:
            raise _DiagnosticUsageError(str(error)) from error

    kind = "mamdani" if mamdani is not None else "sugeno"

    if command.format == "text":
        return _TextReport(kind, findings, report, inputIds, binding.ruleIds)

    return {
        "kind": kind,
        "structural": [_StructuralResult(item, binding.ruleIds) for item in findings],
        "sampled": None if report is None else _SampledResult(report, inputIds, binding.ruleIds),
    }
