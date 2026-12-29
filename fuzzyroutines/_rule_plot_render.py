# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Draw scalar rule evidence on the shared optional plotting canvas."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from fractions import Fraction
from textwrap import fill
from typing import TYPE_CHECKING, Any

from ._defuzzifiers import _MamdaniOutput
from ._plot_render import PlotSeries, _PALETTE, _RenderFigure
from .exceptions import InvalidDomainError, NumericalError
from .inference import MamdaniModel, MamdaniRuleTrace, SugenoModel, SugenoResult, SugenoRuleTrace
from .numeric import _ExactRealRatio

if TYPE_CHECKING:
    from ._plot_export import _PlotFormat
    from .membership import MembershipScalar
    from .rule_plots import _MamdaniPanel, _Window


def RenderMamdani(
    panels: tuple[_MamdaniPanel, ...],
    aggregate: PlotSeries,
    result: _MamdaniOutput,
    model: MamdaniModel,
    window: _Window,
    inputs: str,
    outputFormat: _PlotFormat,
    title: str,
    background: str | None,
    transparent: bool,
    svgTextAsPaths: bool,
    mobile: bool,
) -> bytes:
    """Draw actual consequents, activated traces and the aggregate together."""
    activation = {"logic": "Minimum clipping", "algebraic": "Product scaling"}.get(
        model.activation.family, f"{model.activation.family.capitalize()} activation",
    )
    coordinates = _OutputCoordinates(window)
    headers = tuple(_RuleHeader(panel.ruleId, panel.trace.name, panel.consequent, panel.trace) for panel in panels)
    aggregateTitle = f"Aggregate ({model.aggregation.family})"
    method = result.method if result.method not in ("fuzzy-set", "adaptive-simpson") else "centroid"
    label = method.upper() if method in ("som", "mom", "lom") else method.capitalize()
    selectionTitle = "Centroid: not requested"

    if result.value is not None:
        selectionTitle = f"{label}: {_Number(result.value)}"

        if method == "centroid":
            selectionTitle += f" • {result.method}"

    if mobile:
        headers = tuple(_MobileText(header) for header in headers)

    headerSize = 11 if mobile else 10
    legendSize = 10 if mobile else 8
    aggregateHeading = f"{aggregateTitle}\n{selectionTitle}" if mobile else f"{aggregateTitle}  |  {selectionTitle}"
    inputHeading = _MobileText(inputs) if mobile else fill(inputs, width=82)
    height = 2.2 + 1.75 * (len(panels) + 1)

    if mobile:
        height += 0.21 * (inputHeading.count("\n") + sum(header.count("\n") for header in headers) + 1)

    def Draw(figure: Any) -> None:
        """Make each implication visible even when other rules overlap it."""
        figure.set_layout_engine("constrained")
        figure.suptitle(f"{title}\nMamdani • {activation}\n{inputHeading}", fontsize=13, fontweight="bold")
        axes = figure.subplots(len(panels) + 1, 1, sharex=True, squeeze=False)[:, 0]

        for index, (axis, panel, header) in enumerate(zip(axes[:-1], panels, headers, strict=True)):
            axis.set_title(header, loc="left", fontsize=headerSize)
            _DrawCurve(axis, panel.original, coordinates, _PALETTE[0], f"rule-{index}-consequent", "--", "Consequent")
            _DrawCurve(axis, panel.activated, coordinates, _PALETTE[1], f"rule-{index}-activated", "-", "Activated")
            if index == 0:
                axis.legend(loc="upper right", fontsize=legendSize, frameon=False)

        summary = axes[-1]
        summary.set_title(aggregateHeading, loc="left", fontsize=headerSize)
        _DrawCurve(summary, aggregate, coordinates, _PALETTE[1], "aggregate", "-", "Aggregate")

        if result.integrationDomain is not None and result.value is not None:
            left = max(0.0, _Position(result.integrationDomain.left, coordinates))
            right = min(1.0, _Position(result.integrationDomain.right, coordinates))
            if left < right:
                intervalLabel = "Integration interval" if method == "centroid" else "Output interval"
                summary.axvspan(left, right, color=_PALETTE[0], alpha=0.15, label=intervalLabel, gid="integration-interval")

            position = _Position(result.value, coordinates)
            if 0 <= position <= 1:
                summary.axvline(position, color=_PALETTE[2], linestyle=":", label=label, gid=method)

            else:
                summary.text(0.02, 0.88, f"{label} outside display window", transform=summary.transAxes, fontsize=legendSize)

            if left < right or 0 <= position <= 1:
                summary.legend(loc="upper right", fontsize=legendSize, frameon=False)

        for axis in axes:
            axis.set(xlim=(0, 1), ylim=(-0.035, 1.05), ylabel="Grade", yticks=(0, 0.5, 1))
            axis.grid(alpha=0.18)

        tickPositions, tickLabels = _OutputTicks(coordinates)
        summary.set_xticks(tickPositions, tickLabels)
        summary.set_xlabel(_MobileText(model.output.name) if mobile else model.output.name)

    return _RenderFigure(
        Draw, outputFormat, title=title,
        labels=(inputs, model.output.name, *headers, aggregateTitle, selectionTitle),
        figureSize=(5.0 if mobile else 8.8, height),
        description=f"Mamdani rule activations, aggregate and {method} from scalar inference.",
        background=background, transparent=transparent, svgTextAsPaths=svgTextAsPaths,
    )


def RenderSugeno(
    result: SugenoResult,
    ruleIds: tuple[str, ...],
    model: SugenoModel,
    inputs: str,
    outputFormat: _PlotFormat,
    title: str,
    background: str | None,
    transparent: bool,
    svgTextAsPaths: bool,
    mobile: bool,
) -> bytes:
    """Draw signed consequences and contributions using the recorded values."""
    labels = tuple(
        _RuleHeader(ruleId, trace.name, type(rule.consequent).__name__.removesuffix("Consequent").lower(), trace)
        for ruleId, trace, rule in zip(ruleIds, result.rules, model.rules, strict=True)
    )
    strengths = tuple(trace.firingStrength for trace in result.rules)
    normalized = tuple(trace.normalizedStrength for trace in result.rules)
    consequences = tuple(trace.consequentValue for trace in result.rules)
    contributions = tuple(trace.contribution for trace in result.rules)
    summary = f"Weighted average: {_Number(result.value)}"
    barLabels = tuple(str(index) for index in range(1, len(labels) + 1)) if mobile else labels
    inputHeading = _MobileText(inputs) if mobile else fill(inputs, width=82)
    detail = "\n\n".join(_MobileText(f"{index}. {label}") for index, label in enumerate(labels, 1)) if mobile else ""
    detailHeight = 0.20 * len(detail.splitlines())
    height = 3.8 + 1.1 * len(labels)

    if mobile:
        height += detailHeight + 0.25 * inputHeading.count("\n")

    def Draw(figure: Any) -> None:
        """Keep strengths, consequences and contributions on separate axes."""
        figure.set_layout_engine("constrained")
        figure.suptitle(f"{title}\nSugeno • {summary}\n{inputHeading}", fontsize=13, fontweight="bold")

        if mobile:
            panelHeight = (height - detailHeight - 0.95) / 3
            axes = figure.subplots(4, 1, height_ratios=(panelHeight, panelHeight, panelHeight, detailHeight))
            axes[3].set_axis_off()
            axes[3].text(0, 1, detail, transform=axes[3].transAxes, va="top", fontsize=11)

        else:
            axes = figure.subplots(3, 1)

        _DrawBars(axes[0], barLabels, "Firing and normalized strength", "firing", strengths, normalized, mobile=mobile)
        _DrawBars(axes[1], barLabels, "Evaluated consequences", "consequent", consequences, mobile=mobile)
        _DrawBars(axes[2], barLabels, "Weighted contributions", "contribution", contributions, mobile=mobile)

    return _RenderFigure(
        Draw, outputFormat, title=title, labels=(inputs, *labels, summary),
        figureSize=(5.0 if mobile else 8.8, height),
        description="Sugeno rule strengths, evaluated consequences and weighted contributions from scalar inference.",
        background=background, transparent=transparent, svgTextAsPaths=svgTextAsPaths,
    )


def RenderFailure(
    inputs: Mapping[str, MembershipScalar],
    ruleIds: tuple[str, ...],
    ruleNames: tuple[str, ...],
    error: InvalidDomainError | NumericalError,
    zeroFiring: bool,
    outputFormat: _PlotFormat,
    title: str,
    background: str | None,
    transparent: bool,
    svgTextAsPaths: bool,
    mobile: bool,
) -> bytes:
    """Show the scalar failure and stable rule IDs without fabricating outputs."""
    delimitedInputs = ", ".join(f"{name}={_Number(value)}" for name, value in inputs.items())
    if zeroFiring:
        state = "Firing strength = 0"

    else:
        state = "Firing evidence unavailable"

    rows = tuple(
        fill(f"{_RuleName(ruleId, ruleName)} • {state}", width=42 if mobile else 81, subsequent_indent="    ")
        for ruleId, ruleName in zip(ruleIds, ruleNames, strict=True)
    )
    diagnosis = f"{type(error).__name__}: {error}"
    observation = fill(f"Inputs: {delimitedInputs}", width=42 if mobile else 82)
    body = "\n\n".join((fill(diagnosis, width=42 if mobile else 82), observation, "\n".join(rows)))
    height = 3.1 + 0.35 * sum(len(row.splitlines()) for row in rows)

    if mobile:
        height = 2.0 + 0.26 * len(body.splitlines())

    def Draw(figure: Any) -> None:
        """Publish a readable diagnostic with no fabricated plot artists."""
        figure.subplots_adjust(top=0.84)
        figure.suptitle(title, fontsize=15, fontweight="bold", y=0.97)
        axis = figure.add_subplot()
        axis.set_axis_off()
        axis.text(0, 1, "Evaluation failed", transform=axis.transAxes, va="top", fontsize=14, color=_PALETTE[3])
        axis.text(0, 0.85, body, transform=axis.transAxes, va="top", linespacing=1.45, fontsize=11 if mobile else 10)

    return _RenderFigure(
        Draw, outputFormat, title=title, labels=(diagnosis, observation, *rows),
        figureSize=(5.0 if mobile else 8.8, height),
        description="Scalar inference failure diagnostic.",
        background=background, transparent=transparent, svgTextAsPaths=svgTextAsPaths,
    )


def _MobileText(value: str) -> str:
    """Wrap captions without discarding their existing section breaks."""

    return "\n".join(fill(" ".join(line.split()), width=42) for line in value.splitlines())


def _RuleName(ruleId: str, traceName: str) -> str:
    """Retain both a project identifier and the model-provided name."""
    return ruleId if ruleId == traceName else f"{ruleId} ({traceName})"


def _RuleHeader(
    ruleId: str, traceName: str, consequent: str, trace: MamdaniRuleTrace | SugenoRuleTrace,
) -> str:
    """Label a rule with its declared consequence and actual firing evidence."""
    name = fill(f"{_RuleName(ruleId, traceName)} • {consequent}", width=56)
    details = (
        f"Antecedent {_Number(trace.antecedentGrade)}  |  weight {_Number(trace.weight)}"
        f"  |  firing {_Number(trace.firingStrength)}"
    )
    return f"{name}\n{details}"


def _Number(value: MembershipScalar) -> str:
    """Show small positive normalized strengths even below binary64 range."""
    binary = float(value)

    if binary == 0 and value and isinstance(value, Fraction):
        return f"{Decimal(value.numerator) / Decimal(value.denominator):.9g}"

    return f"{binary:.10g}"


def _OutputCoordinates(window: _Window) -> tuple[Fraction, Fraction]:
    """Use exact relative positions for narrow and large coordinates alike."""
    left, right = map(_ExactRealRatio, window)
    return left, right - left


def _Position(value: MembershipScalar, coordinates: tuple[Fraction, Fraction]) -> float:
    """Convert only normalized positions before passing them to the canvas."""
    origin, span = coordinates
    relative = (_ExactRealRatio(value) - origin) / span
    # Centroid and integration annotations may lie far outside the viewport.
    return float(min(Fraction(2), max(Fraction(-1), relative)))


def _OutputTicks(coordinates: tuple[Fraction, Fraction]) -> tuple[tuple[float, ...], tuple[str, ...]]:
    """Keep labels in the real output units and disambiguate narrow endpoints."""
    origin, span = coordinates
    positions = (0.0, 0.25, 0.5, 0.75, 1.0)
    labels = tuple(f"{float(origin + span * Fraction(position)):.9g}" for position in positions)

    if len(set(labels)) == len(labels):
        return positions, labels

    return (0.0, 1.0), (f"{float(origin):.17g}", f"{float(origin + span):.17g}")


def _DrawCurve(
    axis: Any,
    series: PlotSeries,
    coordinates: tuple[Fraction, Fraction],
    color: str,
    gid: str,
    style: str,
    label: str,
) -> None:
    """Draw segments and marker sets without linking through jumps."""
    markers = list(series.markers)

    for pathIndex, path in enumerate(series.paths):
        if len(path) < 2:
            markers.extend(path)
            continue

        positions = [_Position(coordinate, coordinates) for coordinate, _ in path]
        grades = [float(grade) for _, grade in path]
        axis.plot(positions, grades, color=color, linestyle=style, label=label, gid=f"{gid}-path-{pathIndex}")
        label = "_nolegend_"

    if markers:
        axis.scatter(
            [_Position(coordinate, coordinates) for coordinate, _ in markers],
            [float(grade) for _, grade in markers],
            color=color, s=10, label=label, gid=f"{gid}-markers",
        )

    if series.openMarkers:
        axis.scatter(
            [_Position(coordinate, coordinates) for coordinate, _ in series.openMarkers],
            [float(grade) for _, grade in series.openMarkers],
            facecolors="none", edgecolors=color, s=14, gid=f"{gid}-open-markers",
        )


def _DrawBars(
    axis: Any,
    labels: tuple[str, ...],
    title: str,
    gid: str,
    values: tuple[MembershipScalar, ...],
    paired: tuple[MembershipScalar, ...] = (),
    *,
    mobile: bool = False,
) -> None:
    """Draw outcomes with a common zero line and a number for every rule."""
    unit = max(abs(float(value)) for value in (*values, *paired)) or 1
    if paired:
        unit = 1.0

    def AddBars(
        series: tuple[MembershipScalar, ...], offset: float, color: str, name: str, prefix: str,
    ) -> None:
        positions = [index + offset for index in range(len(labels))]
        widths = [float(value) / unit for value in series]
        bars = axis.barh(positions, widths, height=0.26 if paired else 0.46, color=color, label=name)

        for index, (bar, position, width, value) in enumerate(zip(bars, positions, widths, series, strict=True)):
            bar.set_gid(f"rule-{index}-{prefix}")
            axis.annotate(
                _Number(value), (width, position), xytext=(-3 if width < 0 else 3, 0), textcoords="offset points",
                va="center", ha="right" if width < 0 else "left", fontsize=11 if mobile else 8,
            )

    AddBars(values, -0.16 if paired else 0, _PALETTE[0], "Firing", gid)
    if paired:
        AddBars(paired, 0.16, _PALETTE[1], "Normalized", "normalized")
        legendOptions = {"loc": "lower right", "bbox_to_anchor": (1, 1.0), "ncols": 2} if mobile else {"loc": "upper right"}
        axis.legend(**legendOptions, fontsize=10 if mobile else 8, frameon=False)

    negative = any(value < 0 for value in values)
    positions = (-1, -0.5, 0, 0.5, 1) if negative else (0, 0.5, 1)
    axis.set_xticks(positions, tuple(_Number(position * unit) for position in positions))
    axis.set_xlim(-1.28 if negative else -0.05, 1.28)
    axis.set_yticks(range(len(labels)), labels, fontsize=11 if mobile else 8)
    axis.invert_yaxis()
    axis.set_title(title, loc="left", fontsize=11 if mobile else 10)
    axis.axvline(0, color=_PALETTE[4], linewidth=0.7)
    axis.grid(axis="x", alpha=0.18)
