# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Native Mamdani mapping for the admitted type-1 text FIS profile.

The shared reader supplies source order and locations. This adapter adds no
inference engine or optional dependency. It preserves scalar output geometry
and uses the declared output interval for the native continuous centroid.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, Never

from .composition import ModelComposition, OutputBinding, OutputRecord
from .domain import ContinuousUniverse, IntegrationDomain
from .fis import (
    BuildFisAntecedent,
    BuildFisMembership,
    BuildFisPolicy,
    FisDocument,
    FisError,
    FisLocation,
    FisVariable,
    ParseFis,
    _RequireParsedFis,
)
from .fuzzysets import ScalarFuzzySet
from .inference import FuzzyVariable, MamdaniModel, MamdaniResult, MamdaniRule
from .linguistic import LinguisticTerm
from .membership import MembershipScalar
from .operators import SNormPolicy, TNormPolicy

__all__ = ["BuildMamdaniFis", "LoadMamdaniFis", "MamdaniFisImport"]


@dataclass(frozen=True, slots=True)
class MamdaniFisImport:
    """Source evidence and its native scalar or named-output Mamdani model.

    Attributes:
        document: Parsed FIS records including the display names and rule slots.
        model: Scalar model for one output or fail-fast composition for several.
        integrationDomain: Declared scalar output interval, or `None` if
            component intervals are attached to the composition bindings.
    """

    document: FisDocument
    model: MamdaniModel | ModelComposition
    integrationDomain: IntegrationDomain | None

    def Evaluate(self, inputs: Mapping[str, MembershipScalar]) -> MamdaniResult | tuple[OutputRecord, ...]:
        """Evaluate the admitted model with its configured centroid intervals.

        Args:
            inputs: Original input names for a scalar model, or one-based
                `input1`, `input2`, and subsequent external IDs for a composition.

        Returns:
            Original native result, or the ordered native output records.

        Raises:
            UndefinedResultError: A scalar output has no firing or zero area.
            CompositionEvaluationError: A component failed, with its native
                exception preserved as the cause.
        """

        if isinstance(self.model, MamdaniModel):
            return self.model.Evaluate(inputs, self.integrationDomain)

        return self.model.Evaluate(inputs)


def _Reject(location: FisLocation, category: str, message: str) -> Never:
    """Report mapping failures at the offending source location."""

    raise FisError(message, category=category, path=location.path, line=location.line)


def _Variable(source: FisVariable) -> FuzzyVariable:
    """Build ordered native membership functions on the original closed range."""

    domain = source.range.value
    universe = ContinuousUniverse(*domain, leftClosed=True, rightClosed=True)
    terms = tuple(
        LinguisticTerm(item.name, ScalarFuzzySet(universe, BuildFisMembership(item, domain)))
        for item in source.memberships
    )
    return FuzzyVariable(source.name.value, terms)


def BuildMamdaniFis(document: FisDocument, *, noFiring: Literal["raise"]) -> MamdaniFisImport:
    """Map a parsed type-1 Mamdani document with explicit undefined behavior.

    Args:
        document: A validated text FIS document with one centroid method and
            a declared closed range for each output.
        noFiring: Select native undefined-result errors using `"raise"`.

    Returns:
        Native scalar model or ordered composition and the original source.
        A zero consequence index omits the rule only from that component.

    Raises:
        FisError: Incorrect model kind, unsupported operator or fallback, or a
            component without a rule. The document must be the original
            validated parser result. Membership errors retain their source location.
    """

    _RequireParsedFis(document)
    system = document.system
    if system.kind.value != "mamdani":
        _Reject(system.kind.location, "unsupported_semantics", "expected a type-1 Mamdani FIS")

    if type(noFiring) is not str or noFiring != "raise":
        _Reject(
            FisLocation("System.NoFiring", None), "unsupported_semantics",
            "native no-firing behavior requires noFiring='raise'",
        )

    if system.defuzzMethod.value != "centroid":
        _Reject(system.defuzzMethod.location, "unsupported_operator", "Mamdani FIS requires centroid defuzzification")

    if system.impMethod.value not in ("min", "prod"):
        _Reject(system.impMethod.location, "unsupported_operator", "Mamdani implication requires min or prod")

    if system.aggMethod.value not in ("max", "probor"):
        _Reject(system.aggMethod.location, "unsupported_operator", "Mamdani aggregation requires max or probor")

    inputs = tuple(_Variable(source) for source in document.inputs)
    policy = BuildFisPolicy(system)
    activation = TNormPolicy("logic" if system.impMethod.value == "min" else "algebraic")
    aggregation = SNormPolicy("logic" if system.aggMethod.value == "max" else "algebraic")
    antecedents = tuple(BuildFisAntecedent(rule, inputs) for rule in document.rules)
    components = []

    for outputIndex, source in enumerate(document.outputs):
        variable = _Variable(source)
        rules = tuple(
            MamdaniRule(f"rule{position}", premise, variable.terms[index - 1].name, row.weight)
            for position, (row, premise) in enumerate(zip(document.rules, antecedents, strict=True), 1)
            if (index := row.consequents[outputIndex]) != 0
        )

        if not rules:
            _Reject(source.location, "unsupported_semantics", "Mamdani output has no rules")

        model = MamdaniModel(inputs, variable, rules, policy, activation, aggregation)
        domain = IntegrationDomain(*source.range.value)
        components.append((model, domain))

    if len(components) == 1:
        model, domain = components[0]
        return MamdaniFisImport(document, model, domain)

    routes = tuple((variable.name, f"input{index}") for index, variable in enumerate(inputs, 1))
    bindings = tuple(
        OutputBinding(f"output{index}", model, routes, domain)
        for index, (model, domain) in enumerate(components, 1)
    )
    return MamdaniFisImport(document, ModelComposition(bindings, "fail-fast"), None)


def LoadMamdaniFis(encoded: bytes, *, noFiring: Literal["raise"]) -> MamdaniFisImport:
    """Read and map one complete Mamdani text FIS from UTF-8 bytes.

    Args:
        encoded: The bounded source document with declared output intervals.
        noFiring: Select native undefined-result errors using `"raise"`.

    Returns:
        Original source and configured native model with per-output centroids.

    Raises:
        FisError: The source or its native mapping is invalid or unsupported.
    """

    return BuildMamdaniFis(ParseFis(encoded), noFiring=noFiring)
