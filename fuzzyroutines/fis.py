# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Bounded reading and native Sugeno mapping for the admitted text FIS profile.

The module takes inert UTF-8 bytes and keeps their source record locations.
Parsing and binding use the core package. The profile is qualified against
synthetic fixtures.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from math import isfinite
from sys import float_info as FloatInfo
from typing import Literal
from unicodedata import category as UnicodeCategory

from .composition import ModelComposition, OutputBinding
from .domain import ContinuousUniverse
from .fuzzysets import ScalarFuzzySet
from .inference import (
    AffineConsequent,
    AllOf,
    Antecedent,
    AnyOf,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    NotCondition,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from .linguistic import LinguisticTerm
from .membership import Gaussian, Logistic, MembershipFunction, Trapezoid, Triangle
from .operators import NegationPolicy, SNormPolicy, TNormPolicy

__all__ = [
    "BuildSugenoFis", "FisDocument", "FisError", "FisLocation", "FisMembership",
    "FisRule", "FisVariable", "LoadSugenoFis", "ParseFis", "SugenoFisImport",
]

_MAX_BYTES = 1_048_576
_MAX_LINES = 16_384
_MAX_LINE_LENGTH = 8_192
_MAX_NUMBER_LENGTH = 80
_MAX_NAME_LENGTH = 256
_MAX_INPUTS = 256
_MAX_OUTPUTS = 64
_MAX_BINDINGS = 4_096
_MAX_MEMBERSHIPS = 4_096
_MAX_MEMBERSHIPS_PER_VARIABLE = 256
_MAX_RULES = 4_096
_MAX_RULE_COMPONENTS = 16_384

_NUMBER = re.compile(r"[+\-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+\-]?[0-9]+)?")
_SECTION = re.compile(r"\[(System|Rules|(?:Input|Output)[1-9][0-9]{0,2})\]")
_MEMBER = re.compile(r"'([^']*)'[ \t]*:[ \t]*'([^']*)'[ \t]*,[ \t]*(\[[^\[\]]*\])")
_RULE = re.compile(r"([^,()]+),([^,()]+)\(([^()]*)\)[ \t]*:[ \t]*([0-9]+)")
_SYSTEM_FIELDS = frozenset({
    "Name", "Type", "Version", "NumInputs", "NumOutputs", "NumRules",
    "AndMethod", "OrMethod", "ImpMethod", "AggMethod", "DefuzzMethod",
})
_MEMBERSHIP_WIDTHS = {"trimf": 3, "trapmf": 4, "gaussmf": 2, "sigmf": 2}


class FisError(ValueError):
    """Text profile rejection with a stable location.

    Attributes:
        category: Machine-readable rejection reason.
        path: Source field path, empty for an unlocated document error.
        line: One-based source line when available.
    """

    def __init__(self, message: str, *, category: str, path: str, line: int | None = None) -> None:
        """Store a diagnostic without reformatting its source fields.

        Args:
            message: Human-readable rejection reason.
            category: Stable diagnostic identifier.
            path: Source field path.
            line: One-based input line, when known.
        """

        super().__init__(message)
        self.category = category
        self.path = path
        self.line = line


@dataclass(frozen=True, slots=True)
class FisLocation:
    """Source field path and one-based input line.

    Attributes:
        path: Field identifier, for example `Rules[1].Weight`.
        line: Input line when available, counted from one.
    """

    path: str
    line: int | None


@dataclass(frozen=True, slots=True)
class FisField[T]:
    """Parsed field with its source location."""

    value: T
    location: FisLocation


@dataclass(frozen=True, slots=True)
class FisSystem:
    """Declared system metadata, operators and cardinalities."""

    name: FisField[str]
    kind: FisField[Literal["mamdani", "sugeno"]]
    version: FisField[float]
    numInputs: FisField[int]
    numOutputs: FisField[int]
    numRules: FisField[int]
    andMethod: FisField[str]
    orMethod: FisField[str]
    impMethod: FisField[str]
    aggMethod: FisField[str]
    defuzzMethod: FisField[str]


@dataclass(frozen=True, slots=True)
class FisMembership:
    """Named membership or consequent with its source parameter order.

    Attributes:
        name: Exact term or consequent display name.
        family: FIS family identifier.
        parameters: Finite binary64 values in original FIS order.
        location: Membership field location.
    """

    name: str
    family: str
    parameters: tuple[float, ...]
    location: FisLocation


@dataclass(frozen=True, slots=True)
class FisVariable:
    """Declared display name, finite range and ordered terms.

    Attributes:
        name: Display name as written in the input.
        range: Strictly increasing closed bounds in input or output units.
        memberships: Terms or consequents in numbered order.
        location: Variable section header.
    """

    name: FisField[str]
    range: FisField[tuple[float, float]]
    memberships: tuple[FisMembership, ...]
    location: FisLocation


@dataclass(frozen=True, slots=True)
class FisRule:
    """One source rule with signed input and nonnegative output positions.

    Attributes:
        antecedents: One-based term references. Zero omits a literal and a
            negative reference applies standard complement.
        consequents: One-based term references. Zero skips the output.
        weight: Multiplicative rule weight in the closed unit interval.
        connector: Explicit 1 (AND) or 2 (OR).
        location: Rule path and input line.
    """

    antecedents: tuple[int, ...]
    consequents: tuple[int, ...]
    weight: float
    connector: int
    location: FisLocation


@dataclass(frozen=True, slots=True)
class FisDocument:
    """Validated, immutable source records from `ParseFis`.

    Attributes:
        system: System metadata, operators and cardinalities as located fields.
        inputs: Input variables in numbered order.
        outputs: Output variables in numbered order.
        rules: Rules in source order.
    """

    system: FisSystem
    inputs: tuple[FisVariable, ...]
    outputs: tuple[FisVariable, ...]
    rules: tuple[FisRule, ...]
    _parsed: tuple[object, ...] | None = field(default=None, init=False, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class SugenoFisImport:
    """Native model together with the original source names and rule positions.

    Attributes:
        document: Validated source records used for binding.
        model: Scalar Sugeno model or ordered fail-fast composition.
    """

    document: FisDocument
    model: SugenoModel | ModelComposition


type _SectionRows = list[tuple[int, str]]
type _Sections = dict[str, tuple[FisLocation, _SectionRows]]
type _Fields = dict[str, FisField[str]]


def _Error(location: FisLocation, category: str, message: str) -> FisError:
    """Attach a machine-readable category and the source location to a rejection."""

    return FisError(message, category=category, path=location.path, line=location.line)


def _WithoutComment(text: str) -> str:
    """Strip a trailing percent comment while preserving quoted text."""

    quoted = False

    for index, character in enumerate(text):
        if character == "'":
            quoted = not quoted

        elif character == "%" and not quoted:
            return text[:index].strip()

    return text.strip()


def _ReadSections(encoded: bytes) -> _Sections:
    """Bound the input and collect numbered lines under unique section names."""

    source = FisLocation("", None)

    if type(encoded) is not bytes:
        raise _Error(source, "malformed_document", "FIS input must be bytes")

    if len(encoded) > _MAX_BYTES:
        raise _Error(source, "limit_exceeded", "FIS input exceeds its byte limit")

    lineCount = encoded.count(b"\n") + bool(encoded and not encoded.endswith(b"\n"))

    if lineCount > _MAX_LINES:
        raise _Error(source, "limit_exceeded", "FIS input exceeds its byte or line limit")

    try:
        text = encoded.decode("utf-8").replace("\r\n", "\n")

    except UnicodeDecodeError as error:
        raise _Error(source, "invalid_encoding", "FIS input must be UTF-8") from error

    if text.startswith("\ufeff"):
        raise _Error(source, "invalid_encoding", "A UTF-8 byte-order mark is not admitted")

    sections: _Sections = {}
    current = ""

    for line, raw in enumerate(text.split("\n"), 1):
        location = FisLocation(current, line)

        if len(raw) > _MAX_LINE_LENGTH:
            raise _Error(location, "limit_exceeded", "FIS line is too long")

        if any(character != "\t" and UnicodeCategory(character) in ("Cc", "Cf", "Zl", "Zp") for character in raw):
            raise _Error(location, "invalid_encoding", "Control characters are not admitted")

        content = _WithoutComment(raw)

        if not content:
            continue

        if content.startswith("["):
            header = _SECTION.fullmatch(content)

            if header is None:
                unknown = FisLocation(content.strip("[]"), line)
                raise _Error(unknown, "unknown_field", f"Unknown section {content!r}")

            current = header[1]
            location = FisLocation(current, line)

            if current in sections:
                raise _Error(location, "duplicate_field", "Repeated FIS section")

            sections[current] = (location, [])

        elif not current:
            raise _Error(location, "malformed_document", "Data must be inside a FIS section")

        else:
            sections[current][1].append((line, content))

    return sections


def _ReadFields(section: FisLocation, rows: _SectionRows, allowed: frozenset[str], *, memberships: bool = False) -> _Fields:
    """Collect allowed assignments without losing their original line numbers."""

    fields: _Fields = {}

    for line, text in rows:
        key, equals, raw = text.partition("=")
        key = key.strip()
        location = FisLocation(f"{section.path}.{key}", line)

        if not equals or not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", key) or not raw.strip():
            raise _Error(location, "malformed_document", "Expected one FIS field assignment")

        if key in fields:
            raise _Error(location, "duplicate_field", "Repeated FIS field")

        if key not in allowed and not (memberships and re.fullmatch(r"MF[1-9][0-9]{0,2}", key)):
            if key.lower() in {"default", "defaultoutput", "nofiring", "nofire", "fallback"}:
                raise _Error(location, "unsupported_semantics", "A fallback output policy is not representable")

            raise _Error(location, "unknown_field", "Unexpected FIS field")

        fields[key] = FisField(raw.strip(), location)

    for name in sorted(allowed - fields.keys()):
        raise _Error(FisLocation(f"{section.path}.{name}", section.line), "malformed_document", "Expected field is missing")

    return fields


def _SectionFields(sections: _Sections, key: str) -> tuple[FisLocation, _SectionRows]:
    """Require a declared section and return its location and source rows."""

    if key not in sections:
        raise _Error(FisLocation(key, None), "malformed_document", "Expected section is missing")

    return sections[key]


def _Name(value: str, location: FisLocation) -> str:
    """Validate a nonblank label that can round-trip without escape conventions."""

    if len(value) > _MAX_NAME_LENGTH:
        raise _Error(location, "limit_exceeded", "FIS names exceed the profile limit")

    if not value.strip() or any(character in {'"', "'", "\t"} for character in value):
        raise _Error(location, "malformed_document", "Expected a nonblank unescaped name")

    return value


def _Text(field: FisField[str]) -> FisField[str]:
    """Unquote a single text field and retain its original location."""

    value = field.value

    if len(value) < 2 or not (value[0] == value[-1] == "'"):
        raise _Error(field.location, "malformed_document", "Expected a single-quoted field")

    return FisField(_Name(value[1:-1], field.location), field.location)


def _Decimal(token: str, location: FisLocation) -> Decimal:
    """Parse a bounded decimal for exact checks before binary rounding."""

    if len(token) > _MAX_NUMBER_LENGTH:
        raise _Error(location, "limit_exceeded", "Decimal token is too long")

    if _NUMBER.fullmatch(token) is None:
        raise _Error(location, "invalid_number", "Expected a finite decimal")

    try:
        return Decimal(token)

    except InvalidOperation as error:
        raise _Error(location, "invalid_number", "Invalid decimal exponent") from error


def _Real(token: str, location: FisLocation) -> float:
    """Reject overflow and nonzero decimals that would underflow to zero."""

    exact = _Decimal(token, location)
    number = float(exact)

    if not isfinite(number) or (number == 0 and exact != 0):
        raise _Error(location, "invalid_number", "Decimal is outside the representable scalar range")

    return number


def _Count(field: FisField[str], maximum: int) -> FisField[int]:
    """Read a positive record count and apply the corresponding resource limit."""

    if re.fullmatch(r"[0-9]+", field.value) is None:
        raise _Error(field.location, "invalid_number", "Expected a positive integer count")

    if len(field.value) > len(str(maximum)) or not 1 <= int(field.value) <= maximum:
        raise _Error(field.location, "limit_exceeded", f"Count must be between 1 and {maximum}")

    return FisField(int(field.value), field.location)


def _Vector(field: FisField[str]) -> tuple[float, ...]:
    """Parse a bracketed numeric parameter vector at one field location."""

    if not (field.value.startswith("[") and field.value.endswith("]")):
        raise _Error(field.location, "malformed_document", "Expected a bracketed numeric vector")

    parts = field.value[1:-1].split()

    if not 1 <= len(parts) <= _MAX_INPUTS + 1:
        raise _Error(field.location, "limit_exceeded", "Numeric vector has an unsupported length")

    return tuple(_Real(token, field.location) for token in parts)


def _Operator(field: FisField[str], supported: tuple[str, ...]) -> FisField[str]:
    """Check a named operator against the methods allowed for this family."""

    value = _Text(field)

    if value.value not in supported:
        raise _Error(field.location, "unsupported_operator", "Unsupported FIS operator")

    return value


def _ParseSystem(sections: _Sections) -> FisSystem:
    """Validate type, dimensions and operators before reading variable declarations."""

    section, rows = _SectionFields(sections, "System")
    fields = _ReadFields(section, rows, _SYSTEM_FIELDS)
    kind = _Text(fields["Type"])
    family: Literal["mamdani", "sugeno"]

    if kind.value == "mamdani":
        family = "mamdani"

    elif kind.value == "sugeno":
        family = "sugeno"

    else:
        raise _Error(kind.location, "unsupported_semantics", "Only type-1 Mamdani or Sugeno is admitted")

    version = fields["Version"]

    if _Decimal(version.value, version.location) != 2:
        raise _Error(version.location, "unsupported_semantics", "Only FIS version 2.0 is admitted")

    inputs = _Count(fields["NumInputs"], _MAX_INPUTS)
    outputs = _Count(fields["NumOutputs"], _MAX_OUTPUTS)

    if inputs.value * outputs.value > _MAX_BINDINGS:
        raise _Error(outputs.location, "limit_exceeded", "Model exceeds the input-to-output binding limit")

    mamdani = family == "mamdani"

    return FisSystem(
        _Text(fields["Name"]), FisField(family, kind.location), FisField(2.0, version.location),
        inputs, outputs, _Count(fields["NumRules"], _MAX_RULES),
        _Operator(fields["AndMethod"], ("min", "prod")), _Operator(fields["OrMethod"], ("max", "probor")),
        _Operator(fields["ImpMethod"], ("min", "prod") if mamdani else ("prod",)),
        _Operator(fields["AggMethod"], ("max", "probor") if mamdani else ("sum",)),
        _Operator(fields["DefuzzMethod"], ("centroid",) if mamdani else ("wtaver",)),
    )


def _MembershipWidth(member: FisMembership, inputCount: int, *, consequent: bool) -> None:
    """Check the number of parameters for the declared shape or consequent."""

    widths = {"constant": 1, "linear": inputCount + 1} if consequent else _MEMBERSHIP_WIDTHS
    width = widths.get(member.family)

    if width is None:
        raise _Error(member.location, "unsupported_membership", f"Unsupported FIS family {member.family!r}")

    if len(member.parameters) != width:
        raise _Error(member.location, "malformed_document", f"{member.family} requires {width} parameters")


def _ParseVariable(section: FisLocation, fields: _Fields, count: int, *, inputCount: int, consequent: bool) -> FisVariable:
    """Restore membership order from numbered fields and validate a variable."""

    name = _Text(fields["Name"])
    field = fields["Range"]
    points = _Vector(field)

    if len(points) != 2 or points[0] >= points[1]:
        raise _Error(field.location, "invalid_number", "Range requires two strictly increasing endpoints")

    domain = points[0], points[1]
    lower, upper = (_Decimal(token, field.location) for token in field.value[1:-1].split())
    declaredKeys = {f"MF{index}" for index in range(1, count + 1)}

    for key in fields:
        if key not in {"Name", "Range", "NumMFs"} and key not in declaredKeys:
            raise _Error(fields[key].location, "bad_reference", "Membership position exceeds NumMFs")

    memberships = []
    names: set[str] = set()

    for index in range(1, count + 1):
        key = f"MF{index}"

        if key not in fields:
            raise _Error(FisLocation(f"{section.path}.{key}", section.line), "malformed_document", "Membership is missing")

        member = fields[key]
        match = _MEMBER.fullmatch(member.value)

        if match is None:
            raise _Error(member.location, "malformed_document", "Expected a named membership with a numeric vector")

        label = _Name(match[1], member.location)

        if label in names:
            raise _Error(member.location, "duplicate_field", "Repeated membership name")

        names.add(label)
        record = FisMembership(label, _Name(match[2], member.location), _Vector(FisField(match[3], member.location)), member.location)
        _MembershipWidth(record, inputCount, consequent=consequent)

        if consequent:
            if record.family == "constant":
                exact = _Decimal(match[3][1:-1].strip(), record.location)

                if not lower <= exact <= upper:
                    raise _Error(record.location, "invalid_number", "Constant consequent lies outside the declared output range")

        else:
            _ValidateShape(record)

        memberships.append(record)

    return FisVariable(name, FisField(domain, field.location), tuple(memberships), section)


def _ValidateShape(member: FisMembership) -> None:
    """Check that the shape can be represented by the admitted scalar profile."""

    first, second, *rest = member.parameters

    if member.family == "trimf":
        valid = first < second < rest[0]

    elif member.family == "trapmf":
        valid = first < second <= rest[0] < rest[1]

    elif member.family == "gaussmf":
        valid = first > 0

    else:
        valid = first != 0

    if not valid:
        raise _Error(member.location, "unsupported_membership", f"Unsupported parameter geometry for {member.family}")


def _ParseVariables(sections: _Sections, system: FisSystem) -> tuple[tuple[FisVariable, ...], tuple[FisVariable, ...]]:
    """Build the ordered input and output records within the membership budget."""

    inputKeys = tuple(f"Input{i}" for i in range(1, system.numInputs.value + 1))
    outputKeys = tuple(f"Output{i}" for i in range(1, system.numOutputs.value + 1))
    expected = inputKeys + outputKeys

    for key, (location, _) in sections.items():
        if key not in ("System", "Rules") and key not in expected:
            raise _Error(location, "bad_reference", "Variable position exceeds its declared count")

    drafts = []
    total = 0

    for key in expected:
        section, rows = _SectionFields(sections, key)
        fields = _ReadFields(section, rows, frozenset({"Name", "Range", "NumMFs"}), memberships=True)
        memberCount = _Count(fields["NumMFs"], _MAX_MEMBERSHIPS_PER_VARIABLE)
        total += memberCount.value

        if total > _MAX_MEMBERSHIPS:
            raise _Error(memberCount.location, "limit_exceeded", "Model exceeds the total membership limit")

        drafts.append((section, fields, memberCount.value))

    variables = []
    names: set[str] = set()

    for section, fields, count in drafts:
        variable = _ParseVariable(
            section, fields, count, inputCount=system.numInputs.value,
            consequent=section.path.startswith("Output") and system.kind.value == "sugeno",
        )

        if variable.name.value in names:
            raise _Error(variable.name.location, "duplicate_field", "Repeated input or output name")

        names.add(variable.name.value)
        variables.append(variable)

    return tuple(variables[:system.numInputs.value]), tuple(variables[system.numInputs.value:])


def _RulePositions(
    text: str, variables: tuple[FisVariable, ...], location: FisLocation, *, output: bool,
) -> tuple[int, ...]:
    """Decode one side of a rule and validate signed or skipped term references."""

    tokens = text.split()

    if len(tokens) != len(variables):
        raise _Error(location, "bad_reference", "Rule width differs from the declared variable count")

    positions = []
    label = "Output" if output else "Input"

    for index, (token, variable) in enumerate(zip(tokens, variables, strict=True), 1):
        field = FisLocation(f"{location.path}.{label}[{index}]", location.line)

        if re.fullmatch(r"[+\-]?[0-9]{1,3}", token) is None:
            raise _Error(field, "bad_reference", "Membership reference must be an integer")

        value = int(token)

        if abs(value) > len(variable.memberships) or (output and value < 0):
            raise _Error(field, "bad_reference", "Membership reference exceeds the admitted positions")

        positions.append(value)

    if not any(positions):
        raise _Error(location, "unsupported_semantics", f"Rules require at least one active {label.lower()}")

    return tuple(positions)


def _ParseRules(
    section: FisLocation, rows: _SectionRows, system: FisSystem,
    inputs: tuple[FisVariable, ...], outputs: tuple[FisVariable, ...],
) -> tuple[FisRule, ...]:
    """Validate weights, connectors and active output slots in the original rule order."""

    if len(rows) != system.numRules.value:
        raise _Error(section, "bad_reference", "Rule row count differs from System.NumRules")

    rules = []
    activeComponents = 0

    for ordinal, (line, text) in enumerate(rows, 1):
        location = FisLocation(f"Rules[{ordinal}]", line)
        match = _RULE.fullmatch(text)

        if match is None:
            raise _Error(location, "malformed_document", "Expected input and output references, weight and connector")

        antecedents = _RulePositions(match[1], inputs, location, output=False)
        consequents = _RulePositions(match[2], outputs, location, output=True)
        activeComponents += sum(value != 0 for value in consequents)

        if activeComponents > _MAX_RULE_COMPONENTS:
            raise _Error(location, "limit_exceeded", "Model exceeds the scalar rule expansion limit")

        weightLocation = FisLocation(f"{location.path}.Weight", line)
        weightToken = match[3].strip()
        weight = _Real(weightToken, weightLocation)

        if not 0 <= _Decimal(weightToken, weightLocation) <= 1:
            raise _Error(weightLocation, "invalid_number", "Rule weight must lie in the closed unit interval")

        if match[4] not in ("1", "2"):
            raise _Error(FisLocation(f"{location.path}.Connector", line), "unsupported_operator", "Rule connector must be 1 or 2")

        rules.append(FisRule(antecedents, consequents, weight, int(match[4]), location))

    for index, output in enumerate(outputs):
        if not any(rule.consequents[index] for rule in rules):
            raise _Error(output.location, "unsupported_semantics", "Every output must have an active rule")

    return tuple(rules)


def ParseFis(encoded: bytes) -> FisDocument:
    """Validate one bounded text FIS document.

    Args:
        encoded: UTF-8 bytes containing one admitted FIS version 2.0 system.

    Returns:
        Validated records with stable source locations and declaration order.

    Raises:
        FisError: Encoding, syntax, a resource limit or model data violates
            the admitted profile.
    """

    sections = _ReadSections(encoded)
    system = _ParseSystem(sections)
    inputs, outputs = _ParseVariables(sections, system)
    section, rows = _SectionFields(sections, "Rules")
    rules = _ParseRules(section, rows, system, inputs, outputs)

    document = FisDocument(system, inputs, outputs, rules)
    object.__setattr__(document, "_parsed", (system, inputs, outputs, rules))

    return document


def _RequireParsedFis(document: FisDocument) -> None:
    """Require the original validated records at the native binding boundary."""

    if type(document) is FisDocument and document._parsed is not None:
        fields = document.system, document.inputs, document.outputs, document.rules

        if all(current is original for current, original in zip(fields, document._parsed, strict=True)):
            return

    raise _Error(FisLocation("", None), "malformed_document", "Expected unchanged source records from ParseFis")


def BuildFisMembership(membership: FisMembership, domain: tuple[float, float]) -> MembershipFunction:
    """Map admitted scalar membership parameters while preserving support.

    Args:
        membership: Membership record with its original parameter vector.
        domain: Declared closed variable domain.

    Returns:
        The equivalent native scalar membership.

    Raises:
        FisError: Membership family, domain or parameters violate the profile.
    """

    if type(domain) is not tuple or len(domain) != 2:
        raise _Error(membership.location, "invalid_number", "Membership domain requires exactly two endpoints")

    _MembershipWidth(membership, 0, consequent=False)
    parameters = membership.parameters

    finite = all(type(value) in (int, float) and -FloatInfo.max <= value <= FloatInfo.max for value in (*parameters, *domain))

    if not finite or domain[0] >= domain[1]:
        raise _Error(membership.location, "invalid_number", "Membership parameters and domain must be finite")

    _ValidateShape(membership)
    first, second, *rest = parameters

    if membership.family == "trimf":
        return Triangle(first, second, rest[0])

    if membership.family == "trapmf":
        return Trapezoid(first, second, *rest)

    if membership.family == "gaussmf":
        return Gaussian(second, first)

    return Logistic(first, second)


def BuildFisAntecedent(rule: FisRule, variables: tuple[FuzzyVariable, ...]) -> Antecedent:
    """Resolve nonzero positional literals under one flat connective.

    Args:
        rule: Source rule with one signed slot per input.
        variables: Native inputs in original FIS order.

    Returns:
        A literal or a flat conjunction or disjunction in input order.

    Raises:
        FisError: A connector or an input reference violates the profile.
    """

    if len(rule.antecedents) != len(variables):
        raise _Error(rule.location, "bad_reference", "Rule width differs from the declared input count")

    if type(rule.connector) is not int or rule.connector not in (1, 2):
        location = FisLocation(f"{rule.location.path}.Connector", rule.location.line)
        raise _Error(location, "unsupported_operator", "Rule connector must be 1 or 2")

    literals: list[Antecedent] = []

    for index, (reference, variable) in enumerate(zip(rule.antecedents, variables, strict=True), 1):
        if type(reference) is not int or abs(reference) > len(variable.terms):
            location = FisLocation(f"{rule.location.path}.Input[{index}]", rule.location.line)
            raise _Error(location, "bad_reference", "Membership reference must be an admitted integer position")

        if not reference:
            continue

        term = TermCondition(variable.name, variable.terms[abs(reference) - 1].name)
        literals.append(NotCondition(term) if reference < 0 else term)

    if not literals:
        raise _Error(rule.location, "unsupported_semantics", "Expected an active premise and one flat connector")

    if len(literals) == 1:
        return literals[0]

    return AllOf(tuple(literals)) if rule.connector == 1 else AnyOf(tuple(literals))


def BuildFisPolicy(system: FisSystem) -> InferencePolicy:
    """Map the admitted input operators and standard complement.

    Args:
        system: Parsed system including the declared AND and OR methods.

    Returns:
        Native antecedent policies.

    Raises:
        FisError: An antecedent operator is unsupported.
    """

    conjunction, disjunction = system.andMethod, system.orMethod

    if conjunction.value not in ("min", "prod"):
        raise _Error(conjunction.location, "unsupported_operator", "Unsupported conjunction")

    if disjunction.value not in ("max", "probor"):
        raise _Error(disjunction.location, "unsupported_operator", "Unsupported disjunction")

    return InferencePolicy(
        TNormPolicy("logic" if conjunction.value == "min" else "algebraic"),
        SNormPolicy("logic" if disjunction.value == "max" else "algebraic"), NegationPolicy("standard"),
    )


def _Inputs(document: FisDocument) -> tuple[FuzzyVariable, ...]:
    """Map each admitted input to its closed universe and ordered linguistic terms."""

    variables = []

    for variable in document.inputs:
        domain = variable.range.value
        universe = ContinuousUniverse(*domain, leftClosed=True, rightClosed=True)
        terms = tuple(
            LinguisticTerm(member.name, ScalarFuzzySet(universe, BuildFisMembership(member, domain)))
            for member in variable.memberships
        )
        variables.append(FuzzyVariable(variable.name.value, terms))

    return tuple(variables)


def _Consequent(member: FisMembership, inputs: tuple[FuzzyVariable, ...]) -> ConstantConsequent | AffineConsequent:
    """Map a constant or affine term with its intercept in the final position."""

    if member.family == "constant":
        return ConstantConsequent(member.parameters[0])

    return AffineConsequent(
        member.parameters[-1],
        tuple((variable.name, coefficient) for variable, coefficient in zip(inputs, member.parameters[:-1], strict=True)),
    )


def BuildSugenoFis(document: FisDocument, *, noFiring: Literal["raise"]) -> SugenoFisImport:
    """Bind the output of `ParseFis` to native Sugeno models.

    Args:
        document: Validated document returned by `ParseFis`.
        noFiring: Explicitly accept the native undefined-output exception.

    Returns:
        The source-mapped document and a scalar model or ordered fail-fast
        composition. Composition IDs encode declaration positions.

    Raises:
        FisError: The document was not parsed, comes from another model family or
            requests an incompatible output fallback.
    """

    _RequireParsedFis(document)

    if document.system.kind.value != "sugeno":
        raise _Error(document.system.kind.location, "unsupported_semantics", "Expected a Sugeno system")

    if type(noFiring) is not str or noFiring != "raise":
        raise _Error(FisLocation("System.NoFiring", None), "unsupported_semantics", "Only native undefined-output behavior is admitted")

    inputs = _Inputs(document)
    policy = BuildFisPolicy(document.system)
    premises = tuple(BuildFisAntecedent(rule, inputs) for rule in document.rules)
    routes = tuple((variable.name, f"input{index}") for index, variable in enumerate(inputs, 1))
    outputs = []

    for index, output in enumerate(document.outputs):
        domain = ContinuousUniverse(*output.range.value, leftClosed=True, rightClosed=True)
        consequents = tuple(_Consequent(member, inputs) for member in output.memberships)
        rules = tuple(
            SugenoRule(f"rule{position}", premise, consequents[rule.consequents[index] - 1], rule.weight)
            for position, (rule, premise) in enumerate(zip(document.rules, premises, strict=True), 1)
            if rule.consequents[index] != 0
        )
        outputs.append(SugenoModel(inputs, rules, policy, domain))

    if len(outputs) == 1:
        return SugenoFisImport(document, outputs[0])

    bindings = tuple(OutputBinding(f"output{index}", output, routes) for index, output in enumerate(outputs, 1))

    return SugenoFisImport(document, ModelComposition(bindings, failurePolicy="fail-fast"))


def LoadSugenoFis(encoded: bytes, *, noFiring: Literal["raise"]) -> SugenoFisImport:
    """Parse bounded FIS bytes and create the native Sugeno representation.

    Args:
        encoded: UTF-8 bytes containing one Sugeno FIS.
        noFiring: Explicitly accept the native undefined-output exception.

    Returns:
        Source records with an ordered native scalar model or composition.

    Raises:
        FisError: The document is outside the admitted Sugeno profile.
    """

    return BuildSugenoFis(ParseFis(encoded), noFiring=noFiring)
