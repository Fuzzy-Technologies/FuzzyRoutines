# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Inspect typed scalar rule drafts without evaluating membership or inference."""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from fuzzyroutines.exceptions import InvalidParameterError, InvalidParameterTypeError
from fuzzyroutines.inference import (
    AffineConsequent,
    Antecedent,
    ConstantConsequent,
    FuzzyVariable,
    MamdaniRule,
    SugenoRule,
    _References,
)
from fuzzyroutines.numeric import _ExactRealRatio

__all__ = ["InspectRules", "RuleDiagnostic"]

type _Rule = MamdaniRule | SugenoRule
type _Coefficient = tuple[str, Fraction]
type _ConsequentRecord = str | Fraction | tuple[Fraction, tuple[_Coefficient, ...]]
type _Output = str | tuple[Fraction, frozenset[_Coefficient]]
type _Code = Literal[
    "unknown_input",
    "unknown_input_term",
    "unknown_output_term",
    "unknown_affine_input",
    "duplicate_name",
    "zero_weight",
    "duplicate_rule",
    "potential_conflict",
]


@dataclass(frozen=True, slots=True)
class RuleDiagnostic:
    """One structural finding, with an earlier rule index for paired findings.

    Attributes:
        code: Stable machine-readable finding identifier.
        severity: Error for unresolved references or repeated names; otherwise
            warning.
        ruleIndex: Zero-based index of the rule that produced the finding.
        message: Human-readable explanation, including the unresolved name
            where applicable.
        relatedRuleIndex: First matching earlier rule index, if applicable.
    """

    code: _Code
    severity: Literal["error", "warning"]
    ruleIndex: int
    message: str
    relatedRuleIndex: int | None = None


def _ReferenceErrors(
    rule: _Rule,
    index: int,
    inputs: dict[str, set[str]],
    outputTerms: set[str],
) -> tuple[RuleDiagnostic, ...]:
    """Find each distinct unresolved reference in traversal order."""

    diagnostics: dict[tuple[_Code, str, str | None], RuleDiagnostic] = {}
    key: tuple[_Code, str, str | None]

    for leaf in _References(rule.antecedent):
        if leaf.variable not in inputs:
            key = ("unknown_input", leaf.variable, None)
            diagnostics[key] = RuleDiagnostic(key[0], "error", index, f"Unknown input {leaf.variable!r}")

        elif leaf.term not in inputs[leaf.variable]:
            key = ("unknown_input_term", leaf.variable, leaf.term)
            diagnostics[key] = RuleDiagnostic(
                key[0], "error", index, f"Unknown term {leaf.term!r} for input {leaf.variable!r}"
            )

    if isinstance(rule, MamdaniRule) and rule.consequent not in outputTerms:
        key = ("unknown_output_term", rule.consequent, None)
        diagnostics[key] = RuleDiagnostic(key[0], "error", index, f"Unknown output term {rule.consequent!r}")

    if isinstance(rule, SugenoRule) and isinstance(rule.consequent, AffineConsequent):
        for name, _ in rule.consequent.coefficients:
            if name not in inputs:
                key = ("unknown_affine_input", name, None)
                diagnostics[key] = RuleDiagnostic(key[0], "error", index, f"Unknown affine input {name!r}")

    return tuple(diagnostics.values())


def _RecordSignature(
    consequent: str | ConstantConsequent | AffineConsequent,
) -> _ConsequentRecord:
    """Preserve the declared consequent kind, order and exact scalar values."""

    if isinstance(consequent, str):
        return consequent

    if isinstance(consequent, ConstantConsequent):
        return _ExactRealRatio(consequent.value)

    coefficients = tuple((name, _ExactRealRatio(value)) for name, value in consequent.coefficients)

    return _ExactRealRatio(consequent.intercept), coefficients


def _OutputSignature(record: _ConsequentRecord) -> _Output:
    """Compare outputs independently of coefficient order and explicit zeros."""

    if isinstance(record, str):
        return record

    if isinstance(record, Fraction):
        return record, frozenset()

    intercept, coefficients = record

    return intercept, frozenset((name, value) for name, value in coefficients if value != 0)


def InspectRules(
    inputs: tuple[FuzzyVariable, ...],
    rules: tuple[_Rule, ...],
    *,
    output: FuzzyVariable | None = None,
) -> tuple[RuleDiagnostic, ...]:
    """Report unresolved bindings and exact structural patterns in an ordered draft.

    Pass the output variable for Mamdani rules and omit it for Sugeno rules.
    All references are checked, including those in rules with zero weight.
    Comparisons use the ordered antecedent AST and consider only active rules
    with resolvable references. Different antecedents can overlap without a
    structural warning. Different declared outputs with identical antecedents
    may blend intentionally; inspect such warnings in the model's context.

    Args:
        inputs: Declared input variables with unique names.
        rules: Ordered rules of the selected model kind. An empty draft is
            accepted.
        output: Mamdani output variable. For Sugeno, structural inspection
            needs only the input bindings.

    Returns:
        Diagnostics in rule order. In a paired finding, the later rule
        points to the first earlier matching rule.

    Raises:
        InvalidParameterTypeError: A declaration has the wrong type.
        InvalidParameterError: Two input declarations have the same name.
    """

    if not isinstance(inputs, tuple) or not all(isinstance(variable, FuzzyVariable) for variable in inputs):
        raise InvalidParameterTypeError("inputs must be a tuple of fuzzy variables")

    if output is not None and not isinstance(output, FuzzyVariable):
        raise InvalidParameterTypeError("output must be a fuzzy variable or None")

    ruleType = MamdaniRule if output is not None else SugenoRule

    if not isinstance(rules, tuple) or not all(isinstance(rule, ruleType) for rule in rules):
        raise InvalidParameterTypeError(f"rules must be a tuple of {ruleType.__name__} objects")

    bindings = {variable.name: {term.name for term in variable.terms} for variable in inputs}

    if len(bindings) != len(inputs):
        raise InvalidParameterError("input names must be unique")

    outputTerms = {term.name for term in output.terms} if output is not None else set()
    diagnostics: list[RuleDiagnostic] = []
    firstByName: dict[str, int] = {}
    firstByPattern: dict[tuple[Antecedent, _ConsequentRecord, Fraction], int] = {}
    outputsByAntecedent: dict[Antecedent, dict[_Output, int]] = {}

    for index, rule in enumerate(rules):
        earlierName = firstByName.setdefault(rule.name, index)

        if earlierName != index:
            diagnostics.append(
                RuleDiagnostic("duplicate_name", "error", index, f"Repeated rule name {rule.name!r}", earlierName)
            )

        errors = _ReferenceErrors(rule, index, bindings, outputTerms)
        diagnostics.extend(errors)

        if rule.weight == 0:
            diagnostics.append(RuleDiagnostic("zero_weight", "warning", index, "A zero-weight rule cannot fire"))
            continue

        if errors:
            continue

        record = _RecordSignature(rule.consequent)
        pattern = (rule.antecedent, record, _ExactRealRatio(rule.weight))
        earlierDuplicate = firstByPattern.setdefault(pattern, index)
        outputSignature = _OutputSignature(record)
        earlierOutputs = outputsByAntecedent.setdefault(rule.antecedent, {})
        earlierConflict = next(
            (peerIndex for peerOutput, peerIndex in earlierOutputs.items() if outputSignature != peerOutput),
            None,
        )
        earlierOutputs.setdefault(outputSignature, index)

        if earlierDuplicate != index:
            diagnostics.append(
                RuleDiagnostic("duplicate_rule", "warning", index, "Repeated active rule", earlierDuplicate)
            )

        if earlierConflict is not None:
            diagnostics.append(
                RuleDiagnostic(
                    "potential_conflict", "warning", index,
                    "Identical antecedent has a different declared output", earlierConflict,
                )
            )

    return tuple(diagnostics)
