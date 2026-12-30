# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Checked projection of native scalar and named models onto type-1 FIS rows."""

from dataclasses import dataclass
from fractions import Fraction
from math import fsum, isfinite
from typing import cast

from .composition import ModelComposition
from .defuzzification import CentroidPolicy
from .domain import ContinuousUniverse, IntegrationDomain
from .fis import FisError, FisLocation, FisMembership, FisRule
from .fuzzysets import ScalarFuzzySet
from .inference import (
    AffineConsequent,
    AllOf,
    Antecedent,
    AnyOf,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    MamdaniModel,
    NotCondition,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from .linguistic import LinguisticTerm
from .membership import MembershipFunction
from .operators import NegationPolicy, SNormPolicy, TNormPolicy

type _Scalar = MamdaniModel | SugenoModel
type _Methods = tuple[str, str, str, str, str]
type _Range = tuple[float, float]
type _Variable = tuple[str, _Range, tuple[FisMembership, ...]]
type _Premise = tuple[tuple[int, ...], float, int]

_FAMILIES = {
    "triangle": ("trimf", ("left", "peak", "right")),
    "trapezoid": ("trapmf", ("left", "plateauStart", "plateauEnd", "right")),
    "gaussian": ("gaussmf", ("scale", "center")),
    "logistic": ("sigmf", ("slope", "midpoint")),
}


@dataclass(frozen=True, slots=True)
class _Component:
    """One native output with its declared external name and numerical domain."""

    model: _Scalar
    name: str
    domain: IntegrationDomain | None


def _Unsupported(path: str, reason: str) -> FisError:
    """Identify a projection for which the target has no equivalent semantics."""

    return FisError(reason, category="unsupported_semantics", path=path)


def _Bound(size: int, maximum: int, path: str) -> None:
    """Cap a collection before expanding its records or constructing lookups."""

    if not 1 <= size <= maximum:
        raise FisError(f"Expected 1 to {maximum} entries.", category="limit_exceeded", path=path)


def _Number(value: object, path: str) -> float:
    """Forbid implicit rounding of exact native integers and fractions."""

    if type(value) in (int, float, Fraction):
        try:
            number = float(cast(int | float | Fraction, value))

        except OverflowError:
            pass

        else:
            if isfinite(number) and number == value:
                return number

    raise FisError("Expected an exact finite binary64 value.", category="invalid_number", path=path)


def _RangeOf(universe: object, path: str) -> _Range:
    """Require a bounded closed nondegenerate interval at each port."""

    if type(universe) is ContinuousUniverse and universe.leftClosed and universe.rightClosed:
        left, right = _Number(universe.left, path), _Number(universe.right, path)

        if left < right:
            return left, right

    raise _Unsupported(path, "Declare a finite, closed, increasing range.")


def _Membership(term: LinguisticTerm, path: str) -> FisMembership:
    """Invert only the built-in analytical formula with the declared parameter order."""

    if type(term) is not LinguisticTerm or type(term.fuzzySet) is not ScalarFuzzySet:
        raise _Unsupported(path, "Expected a built-in term and fuzzy set.")

    source = term.fuzzySet.membershipFunction

    if type(source) is not MembershipFunction or source.family not in _FAMILIES:
        raise FisError("Expected a supported analytical family.", category="unsupported_membership", path=path)

    family, keys = _FAMILIES[source.family]
    parameters = tuple(_Number(source.parameters[key], path) for key in keys)

    if family == "trimf" and parameters[1] == parameters[2]:
        raise FisError("Repeated endpoints require qualification.", category="unsupported_membership", path=path)

    return FisMembership(term.name, family, parameters, FisLocation(path, None))


def _VariableOf(variable: FuzzyVariable, path: str) -> _Variable:
    """Retain the complete ordered term declaration, including unused terms."""

    if type(variable) is not FuzzyVariable:
        raise _Unsupported(path, "Expected a built-in variable.")

    _Bound(len(variable.terms), 256, path + ".NumMFs")
    interval = _RangeOf(variable.terms[0].fuzzySet.universe, path + ".Range")
    terms = tuple(_Membership(term, f"{path}.MF{i}") for i, term in enumerate(variable.terms, 1))

    return variable.name, interval, terms


def _MethodsOf(model: _Scalar, prefix: str) -> _Methods:
    """Require exact built-in policies, including standard complement."""

    policy = model.policy

    if (
        type(policy) is not InferencePolicy or type(policy.negation) is not NegationPolicy
        or policy.negation.family != "standard"
    ):
        raise FisError("Expected standard negation.", category="unsupported_operator", path=prefix + "Negation")

    def Convert(operator: TNormPolicy | SNormPolicy, path: str, *, conjunction: bool) -> str:
        """Map one allowed native operator into the corresponding FIS family."""

        if type(operator) is (TNormPolicy if conjunction else SNormPolicy):
            if operator.family == "logic":
                return "min" if conjunction else "max"

            if operator.family == "algebraic":
                return "prod" if conjunction else "probor"

        raise FisError("Unsupported operator policy.", category="unsupported_operator", path=prefix + path)

    andMethod = Convert(policy.conjunction, "AndMethod", conjunction=True)
    orMethod = Convert(policy.disjunction, "OrMethod", conjunction=False)

    if isinstance(model, SugenoModel):
        return andMethod, orMethod, "prod", "sum", "wtaver"

    implication = Convert(model.activation, "ImpMethod", conjunction=True)
    aggregation = Convert(model.aggregation, "AggMethod", conjunction=False)

    return andMethod, orMethod, implication, aggregation, "centroid"


def _SugenoTerm(rule: SugenoRule, inputs: tuple[FuzzyVariable, ...], path: str) -> FisMembership:
    """Write all linear coefficients in input order and put the bias last."""

    consequent = rule.consequent
    location = FisLocation(path, None)

    if type(consequent) is ConstantConsequent:
        return FisMembership(rule.name, "constant", (_Number(consequent.value, path),), location)

    if type(consequent) is not AffineConsequent:
        raise _Unsupported(path, "Expected a constant or affine consequent.")

    coefficients = dict(consequent.coefficients)
    vector = tuple(_Number(coefficients.get(variable.name, 0), path) for variable in inputs)

    bias = _Number(consequent.intercept, path)
    declared = tuple(variable.name for variable in inputs if variable.name in coefficients)

    if tuple(coefficients) != declared:
        # A finite signed sum can overflow in another order before terms cancel.
        # Bound every partial sum over the complete closed input ranges.
        magnitudes = [abs(bias)]

        for variable, coefficient in zip(inputs, vector, strict=True):
            left, right = _RangeOf(variable.terms[0].fuzzySet.universe, path)
            magnitudes.append(abs(coefficient) * max(abs(left), abs(right)))

        try:
            safe = isfinite(fsum(magnitudes))

        except OverflowError:
            safe = False

        if not safe:
            raise _Unsupported(path, "Cannot rule out overflow after reordering the affine coefficients.")

    return FisMembership(rule.name, "linear", (*vector, bias), location)


def _Output(component: _Component, path: str) -> _Variable:
    """Require native output bounds and preserve each output's own membership geometry."""

    model = component.model

    if isinstance(model, MamdaniModel):
        variable = _VariableOf(model.output, path)
        domain = component.domain

        if type(domain) is not IntegrationDomain or variable[1] != (domain.left, domain.right):
            raise _Unsupported(path + ".Range", "Declare a centroid domain matching the full output range.")

        return variable

    _Bound(len(model.rules), 256, path + ".NumMFs")
    interval = _RangeOf(model.outputUniverse, path + ".Range")
    terms = tuple(_SugenoTerm(rule, model.inputs, f"{path}.MF{i}") for i, rule in enumerate(model.rules, 1))

    return component.name, interval, terms


def _Indexes(condition: Antecedent, columns: dict[str, int], terms: dict[tuple[str, str], int], path: str) -> tuple[int, ...]:
    """Encode flat signed literals and leave an explicit zero for each omitted input."""

    operands = condition.operands if type(condition) is AllOf or type(condition) is AnyOf else (condition,)
    indexes = [0] * len(columns)
    previous = -1

    for operand in operands:
        leaf = operand.operand if type(operand) is NotCondition else operand

        if type(leaf) is not TermCondition:
            raise _Unsupported(path, "Use a flat connector with optional negation of individual terms.")

        column = columns[leaf.variable]

        if indexes[column]:
            raise _Unsupported(f"{path}.Input[{column + 1}]", "Use at most one literal per input.")

        # FIS fixes the reduction order. Reordering three algebraic factors
        # can turn a zero firing into a positive subnormal strength.
        if column < previous:
            raise _Unsupported(f"{path}.Input[{column + 1}]", "Keep literals in input declaration order.")

        previous = column
        index = terms[leaf.variable, leaf.term]
        indexes[column] = -index if type(operand) is NotCondition else index

    return tuple(indexes)


def _Rows(
    components: tuple[_Component, ...], order: tuple[str, ...], outputs: tuple[_Variable, ...],
) -> tuple[FisRule, ...]:
    """Align only explicitly identified rows without reordering any component."""

    _Bound(len(order), 4096, "System.NumRules")
    positions = {name: index for index, name in enumerate(order)}

    if len(positions) != len(order):
        raise _Unsupported("Rules", "Each row identity must be unique.")

    inputs = components[0].model.inputs
    columns = {variable.name: index for index, variable in enumerate(inputs)}
    terms = {
        (variable.name, term.name): index
        for variable in inputs for index, term in enumerate(variable.terms, 1)
    }
    premises: dict[int, _Premise] = {}
    consequents = [[0] * len(components) for _ in order]

    for column, component in enumerate(components):
        previous = -1
        indexes = {term.name: i for i, term in enumerate(outputs[column][2], 1)}

        for rule in component.model.rules:
            row = positions.get(rule.name, -1)

            if row <= previous:
                raise _Unsupported(f"Output{column + 1}.Rules", "Every component must be a subsequence of ruleOrder.")

            previous = row
            path = f"Rules[{row + 1}]"
            antecedents = _Indexes(rule.antecedent, columns, terms, path)
            premise = (antecedents, _Number(rule.weight, path + ".Weight"), 2 if type(rule.antecedent) is AnyOf else 1)

            if premises.setdefault(row, premise) != premise:
                raise _Unsupported(path, "Shared rows require identical premises, connectors and weights.")

            key = rule.name if isinstance(rule, SugenoRule) else rule.consequent
            consequents[row][column] = indexes[key]

    rows = []

    for row, slots in enumerate(consequents):
        path = f"Rules[{row + 1}]"

        if row not in premises:
            raise _Unsupported(path, "Every row must have an active output.")

        literals, weight, connector = premises[row]
        rows.append(FisRule(literals, tuple(slots), weight, connector, FisLocation(path, None)))

    return tuple(rows)


def _Components(
    model: _Scalar | ModelComposition,
    outputName: str | None,
    integrationDomain: IntegrationDomain | None,
    ruleOrder: tuple[str, ...] | None,
) -> tuple[tuple[_Component, ...], tuple[str, ...]]:
    """Validate route identity and distinguish a centroid from aggregate-only evaluation."""

    if type(model) is ModelComposition:
        if model.failurePolicy != "fail-fast":
            raise _Unsupported("System.FailurePolicy", "Named outputs require fail-fast evaluation.")

        if outputName is not None or integrationDomain is not None or type(ruleOrder) is not tuple:
            raise _Unsupported("Rules", "Supply ruleOrder alone for named outputs.")

        _Bound(len(ruleOrder), 4096, "System.NumRules")

        if any(type(name) is not str or not name.strip() for name in ruleOrder):
            raise _Unsupported("Rules", "Expected exact nonblank rule names.")

        routes = model.outputs[0].inputs

        if len({external for _, external in routes}) != len(routes):
            raise _Unsupported("Input", "Each input requires a distinct external ID.")

        components = []

        for i, binding in enumerate(model.outputs, 1):
            if binding.inputs != routes:
                raise _Unsupported(f"Output{i}.Input", "Declare the same ordered input bindings for every output.")

            if binding.centroidPolicy is not None and binding.centroidPolicy != CentroidPolicy():
                raise _Unsupported(f"Output{i}.Centroid", "Only the default centroid policy is supported.")

            components.append(_Component(binding.model, binding.outputId, binding.integrationDomain))

        return tuple(components), ruleOrder

    if ruleOrder is not None:
        raise _Unsupported("Rules", "Scalar models already declare the row order.")

    if type(model) is MamdaniModel and outputName is None:
        component = _Component(model, model.output.name, integrationDomain)

    elif type(model) is SugenoModel and outputName is not None and integrationDomain is None:
        component = _Component(model, outputName, None)

    else:
        raise _Unsupported("Output1", "Use a native model with a Mamdani centroid domain or Sugeno output name.")

    _Bound(len(model.rules), 4096, "System.NumRules")

    return (component,), tuple(rule.name for rule in model.rules)


@dataclass(frozen=True, slots=True)
class _Table:
    """Ordered type-1 fields shared by native export and canonical document export."""

    name: str
    kind: str
    methods: _Methods
    inputs: tuple[_Variable, ...]
    outputs: tuple[_Variable, ...]
    rows: tuple[FisRule, ...]


def _Project(
    model: _Scalar | ModelComposition,
    name: str,
    outputName: str | None,
    integrationDomain: IntegrationDomain | None,
    ruleOrder: tuple[str, ...] | None,
) -> _Table:
    """Check independent output declarations before projecting them onto shared rows."""

    components, order = _Components(model, outputName, integrationDomain, ruleOrder)
    first = components[0].model
    _Bound(len(first.inputs), 256, "System.NumInputs")
    _Bound(sum(len(part.model.rules) for part in components), 16384, "Rules")
    _Bound(sum(len(variable.terms) for variable in first.inputs), 4096, "Input")
    inputs = tuple(_VariableOf(variable, f"Input{i}") for i, variable in enumerate(first.inputs, 1))
    methods = _MethodsOf(first, "System.")
    outputs = []
    total = sum(len(variable.terms) for variable in first.inputs)

    for i, part in enumerate(components, 1):
        path = f"Output{i}"
        current = part.model

        if type(current) is not type(first) or _MethodsOf(current, path + ".") != methods:
            raise _Unsupported(path, "Use a single model family and shared operators.")

        if i > 1:
            for j, variable in enumerate(current.inputs, 1):
                if _VariableOf(variable, f"Input{j}") != inputs[j - 1]:
                    raise _Unsupported(f"{path}.Input{j}", "Expected identical input names, domains and terms.")

        total += len(current.rules) if isinstance(current, SugenoModel) else len(current.output.terms)
        _Bound(total, 4096, path + ".NumMFs")
        outputs.append(_Output(part, path))

    kind = "sugeno" if isinstance(first, SugenoModel) else "mamdani"

    return _Table(name, kind, methods, inputs, tuple(outputs), _Rows(components, order, tuple(outputs)))
