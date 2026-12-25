# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exact binding of readable rule drafts to one validated inference context."""

from collections.abc import Mapping
from dataclasses import dataclass

from ._config_export import _EncodeAntecedent, _EncodeSugenoConsequent, _Object, _Wire
from ._config_inference import _InputBinding
from ._config_json import ConfigPath, ConfigPointer, ConfigurationError
from ._config_mamdani_model import _ValidateTermGeometry
from ._rule_formatter import _FormatRule, _RuleFormatError
from ._rule_parser import (
    _AntecedentDraft,
    _ConstantDraft,
    _LocatedValue,
    _NegationDraft,
    _ParseRule,
    _PredicateDraft,
    _RuleDraft,
    _RuleParseError,
    _TermDraft,
)
from .configuration import MamdaniBinding, ModelConfiguration, ScaleDefinition, SugenoBinding
from .domain import ContinuousUniverse
from .exceptions import InvalidParameterError, InvalidParameterTypeError
from .inference import (
    AffineConsequent,
    AllOf,
    Antecedent,
    AnyOf,
    ConstantConsequent,
    MamdaniRule,
    NotCondition,
    SugenoRule,
    TermCondition,
)


@dataclass(frozen=True, slots=True)
class _BoundRule:
    """One scalar rule and its separately owned v1 rule object."""

    rule: MamdaniRule | SugenoRule
    wire: _Object


@dataclass(frozen=True, slots=True)
class _RuleContext:
    """Exact inference-local scopes and the selected consequent kind."""

    inputIds: Mapping[str, str]
    termsByInput: Mapping[str, dict[str, str]]
    output: Mapping[str, str] | ContinuousUniverse


class _ProjectRuleDecodeError(ConfigurationError):
    """Rejected readable rule with a wire pointer and source-local byte offset."""

    def __init__(self, path: ConfigPath, error: _RuleParseError) -> None:
        """Preserve the grammar diagnostic at the project rule's path."""

        super().__init__(str(error), category=error.category, pointer=ConfigPointer(path))
        self.offset = error.offset


def _TermIds(scale: ScaleDefinition) -> dict[str, str]:
    """Index exact term names by the IDs from their own declared scale."""

    return {term.name: termId for term, termId in zip(scale.scale.terms, scale.termIds, strict=True)}


def _InputMaps(
    binding: MamdaniBinding | SugenoBinding, scales: Mapping[str, ScaleDefinition],
) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """Index configured names and IDs without evaluating the model."""

    inputIds = {}
    termsByInput = {}
    termsByScale = {}

    for variable, (inputId, scaleId) in zip(binding.model.inputs, binding.inputs, strict=True):
        if scaleId not in termsByScale:
            termsByScale[scaleId] = _TermIds(scales[scaleId])

        inputIds[variable.name] = inputId
        termsByInput[variable.name] = termsByScale[scaleId]

    return inputIds, termsByInput


def _ProjectRuleContext(
    bindings: Mapping[str, _InputBinding], output: Mapping[str, str] | ContinuousUniverse,
) -> _RuleContext:
    """Index runtime names in an unfinished project model before binding any rule."""

    inputIds = {binding.variable.name: inputId for inputId, binding in bindings.items()}
    termsByInput = {}
    termsByScale: dict[str, dict[str, str]] = {}

    for binding in bindings.values():
        if binding.scaleId not in termsByScale:
            termsByScale[binding.scaleId] = {name: termId for termId, name in binding.termNamesById.items()}

        termsByInput[binding.variable.name] = termsByScale[binding.scaleId]

    return _RuleContext(inputIds, termsByInput, output)


def _RequireReference(name: _LocatedValue[str], names: Mapping[str, object], namespace: str) -> str:
    """Resolve an exact runtime spelling or report its source token."""

    if name.value not in names:
        raise _RuleParseError("unresolved-binding", name.start, f"Unknown {namespace} name {name.value!r}.")

    return name.value


def _BindAntecedent(
    draft: _AntecedentDraft, termsByInput: Mapping[str, dict[str, str]],
) -> Antecedent:
    """Resolve terms in their own scope and preserve ordered connectives."""

    if isinstance(draft, _PredicateDraft):
        inputName = _RequireReference(draft.inputName, termsByInput, "input")
        termName = _RequireReference(draft.termName, termsByInput[inputName], f"term for input {inputName!r}")

        return TermCondition(inputName, termName)

    if isinstance(draft, _NegationDraft):
        return NotCondition(_BindAntecedent(draft.operand, termsByInput))

    operands = tuple(_BindAntecedent(child, termsByInput) for child in draft.operands)

    return AllOf(operands) if draft.operator == "AND" else AnyOf(operands)


def _BindRule(source: bytes, configuration: ModelConfiguration) -> _BoundRule:
    """Parse and bind one rule without changing or evaluating its model.

    Args:
        source: One complete UTF-8 rule under the ADR-0027 limits.
        configuration: Validated v1 model with explicit inference IDs.

    Returns:
        A scalar rule ready for insertion and its independently owned v1
        rule object. Output fields use the configured IDs.

    Raises:
        _RuleParseError: Syntax, canonical limits, bindings or rule semantics
            prevent the rule from being inserted into the selected model.
    """

    return _BindRuleDraft(_ParseRule(source), configuration)


def _BindRuleDraft(draft: _RuleDraft, configuration: ModelConfiguration) -> _BoundRule:
    """Resolve a parsed draft against one validated inference model."""

    binding = configuration.inference

    if binding is None:
        raise _RuleParseError("invalid-rule-semantics", 0, "A rule requires an inference model.")

    inputIds, termsByInput = _InputMaps(binding, configuration.scales)
    output = (
        _TermIds(configuration.scales[binding.outputScaleId]) if isinstance(binding, MamdaniBinding)
        else binding.model.outputUniverse
    )
    context = _RuleContext(inputIds, termsByInput, output)
    rule = _ResolveDraft(draft, context, set(binding.ruleIds), {rule.name for rule in binding.model.rules})
    wireConsequent: _Wire

    if isinstance(rule, MamdaniRule):
        assert isinstance(output, Mapping) and isinstance(binding, MamdaniBinding)

        if binding.defuzzification is not None:
            term = next(term for term in binding.model.output.terms if term.name == rule.consequent)

            try:
                _ValidateTermGeometry(term.fuzzySet, binding.defuzzification.domain)

            except (InvalidParameterError, InvalidParameterTypeError) as error:
                assert isinstance(draft.consequent, _TermDraft)
                raise _RuleParseError("invalid-rule-semantics", draft.consequent.termName.start, str(error)) from error

        wireConsequent = output[rule.consequent]

    else:
        wireConsequent = _EncodeSugenoConsequent(rule.consequent, inputIds, ("consequent",))

    return _BoundRule(rule, {
        "id": draft.identifier.value,
        "name": rule.name,
        "weight": draft.weight.value,
        "antecedent": _EncodeAntecedent(rule.antecedent, inputIds, termsByInput, ("antecedent",)),
        "consequent": wireConsequent,
    })


def _BindProjectRule(
    source: str, context: _RuleContext, knownRuleIds: set[str], knownRuleNames: set[str], path: ConfigPath,
) -> tuple[_RuleDraft, MamdaniRule | SugenoRule]:
    """Load one authoring entry and retain diagnostics local to the decoded rule string."""

    try:
        draft = _ParseRule(source.encode("utf-8"))
        rule = _ResolveDraft(draft, context, knownRuleIds, knownRuleNames)

    except _RuleParseError as error:
        raise _ProjectRuleDecodeError(path, error) from error

    knownRuleIds.add(draft.identifier.value)
    knownRuleNames.add(rule.name)

    return draft, rule


def _ResolveDraft(
    draft: _RuleDraft, context: _RuleContext, knownRuleIds: set[str], knownRuleNames: set[str],
) -> MamdaniRule | SugenoRule:
    """Check canonical limits and lower a rule in a model-local namespace."""

    try:
        _FormatRule(draft)

    except _RuleFormatError as error:
        assert error.offset is not None, "Binding requires a draft with source offsets."
        raise _RuleParseError("exceeded-limit", error.offset, str(error)) from error

    if draft.identifier.value in knownRuleIds:
        raise _RuleParseError("invalid-rule-semantics", draft.identifier.start, "Repeated rule ID.")

    if draft.name.value in knownRuleNames:
        raise _RuleParseError("invalid-rule-semantics", draft.name.start, "Repeated rule name.")

    antecedent = _BindAntecedent(draft.antecedent, context.termsByInput)
    consequent = draft.consequent
    weight = draft.weight.value
    output = context.output

    if isinstance(output, Mapping):
        if not isinstance(consequent, _TermDraft):
            raise _RuleParseError("invalid-rule-semantics", consequent.start, "A Mamdani rule requires TERM.")

        outputTerm = _RequireReference(consequent.termName, output, "output term")

        return MamdaniRule(draft.name.value, antecedent, outputTerm, weight)

    if isinstance(consequent, _TermDraft):
        raise _RuleParseError("invalid-rule-semantics", consequent.start, "A Sugeno rule requires CONSTANT or AFFINE.")

    scalar: ConstantConsequent | AffineConsequent

    if isinstance(consequent, _ConstantDraft):
        value = consequent.output

        if not output.Contains(value.value):
            raise _RuleParseError("invalid-rule-semantics", value.start, "Constant lies outside the output universe.")

        scalar = ConstantConsequent(value.value)

    else:
        coefficients = tuple(
            (_RequireReference(name, context.inputIds, "affine input"), value.value)
            for name, value in consequent.coefficients
        )
        scalar = AffineConsequent(consequent.intercept.value, coefficients)

    return SugenoRule(draft.name.value, antecedent, scalar, weight)
