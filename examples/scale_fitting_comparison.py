# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Compare three frozen scales on a synthetic motor-load sensor dataset."""

import argparse
import json
import sys
from io import BytesIO
from pathlib import Path
from statistics import fmean

from fuzzyroutines.configuration import AssembleModel, DumpModel, ScaleDefinition
from fuzzyroutines.domain import ContinuousUniverse
from fuzzyroutines.fuzzysets import ScalarFuzzySet
from fuzzyroutines.linguistic import (
    FuzzificationPolicy,
    LinguisticScale,
    LinguisticTerm,
)
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.project_configuration import DumpProject, LoadProject
from fuzzyroutines.scale_fitting import FitQuantileScale

LABELS = ("low", "normal", "high")
DOMAIN = (0, 100)
QUANTILES = (0.25, 0.5, 0.75)
MINIMUM_SUPPORT = 4
OUTLIER_POLICY = "error"
POLICY = FuzzificationPolicy(tiePolicy="first", tieTolerance=0, minimumConfidence=0.45)
SHIFT = 30
PERTURBATION = 2
TRAINING = {
    "T01": 12, "T02": 16, "T03": 18, "T04": 19, "T05": 20, "T06": 22,
    "T07": 24, "T08": 26, "T09": 28, "T10": 31, "T11": 35, "T12": 44,
}
HELD_OUT = {"H01": 17, "H02": 21, "H03": 25, "H04": 30, "H05": 39, "H06": 43, "H07": 47, "H08": 74}
EXPERT_KNOTS = (
    ((0, 1), (25, 1), (45, 0), (100, 0)),
    ((0, 0), (35, 0), (50, 1), (70, 1), (82, 0), (100, 0)),
    ((0, 0), (74, 0), (90, 1), (100, 1)),
)
UNIFORM_KNOTS = (
    ((0, 1), (50, 0), (100, 0)),
    ((0, 0), (50, 1), (100, 0)),
    ((0, 0), (50, 0), (100, 1)),
)
COLORS = {"low": "#3565A8", "normal": "#12816F", "high": "#B25728", "abstained": "#808080", "outside": "#40394A"}
OUTCOMES = (*LABELS, "abstained", "outside")
FIGURE_TEXT = {
    "en": {
        "fitted": "Fitted", "expert": "Expert", "uniform": "Uniform", "low": "low", "normal": "normal", "high": "high",
        "abstained": "abstained", "outside": "outside", "load": "Motor load", "unit": "% of rated load",
        "grade": "Membership grade", "readings": "Readings", "quartiles": "Training quartiles",
        "heldOut": "Held-out readings", "shifted": "+{shift} pp", "scaleTitle": "{name} load scale",
        "membershipTitle": "Frozen fitted, expert and uniform memberships",
        "shiftTitle": "Held-out motor loads and their shifted counterparts",
    },
    "ru": {
        "fitted": "По выборке", "expert": "Экспертная", "uniform": "Равномерная", "low": "низкая", "normal": "нормальная",
        "high": "высокая", "abstained": "без решения", "outside": "вне диапазона", "load": "Нагрузка двигателя",
        "unit": "% номинальной нагрузки", "grade": "Степень принадлежности", "readings": "Отсчёты",
        "quartiles": "Квартили обучающей выборки", "heldOut": "Отложенные отсчёты", "shifted": "+{shift} п. п.",
        "scaleTitle": "Шкала нагрузки: {name}", "membershipTitle": "Три зафиксированные шкалы нагрузки",
        "shiftTitle": "Отложенные отсчёты нагрузки до и после сдвига",
    },
}
SVG_LICENSE = (
    b"<!--\nSPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies\n"
    b"SPDX-License-Identifier: Apache-2.0\n-->\n"
)


def BuildBaseline(knots: tuple[tuple[tuple[int, int], ...], ...]) -> LinguisticScale:
    """Build a declared baseline as an ordinary piecewise-linear scale."""

    universe = ContinuousUniverse(*DOMAIN, leftClosed=True, rightClosed=True)

    return LinguisticScale(tuple(
        LinguisticTerm(label, ScalarFuzzySet(universe, PiecewiseLinearMembership(points)))
        for label, points in zip(LABELS, knots, strict=True)
    ))


def BuildScales() -> dict[str, LinguisticScale]:
    """Fit only the separate training readings and construct the two fixed alternatives."""

    return {
        "fitted": FitQuantileScale(
            TRAINING.values(), LABELS, QUANTILES, *DOMAIN, minimumSupport=MINIMUM_SUPPORT, outlierPolicy=OUTLIER_POLICY,
        ),
        "expert": BuildBaseline(EXPERT_KNOTS),
        "uniform": BuildBaseline(UNIFORM_KNOTS),
    }


def Memberships(scale: LinguisticScale) -> dict[str, PiecewiseLinearMembership]:
    """Read the exact portable geometry in declared term order."""

    memberships = {}

    for term in scale.terms:
        membership = term.fuzzySet.membershipFunction
        assert isinstance(membership, PiecewiseLinearMembership), "The recipe uses only v1 piecewise-linear memberships."
        memberships[term.name] = membership

    return memberships


def Classify(scale: LinguisticScale, load: int) -> tuple[str, tuple[float, ...] | None]:
    """Keep a reading outside the universe separate from in-domain abstention."""

    if not DOMAIN[0] <= load <= DOMAIN[1]:
        return "outside", None

    result = scale.Fuzzify(load, POLICY)
    outcome = result.selectedTerms[0].name if result.isMatch else "abstained"

    return outcome, tuple(float(item.grade) for item in result.memberships)


def CompareCohort(scale: LinguisticScale, readings: dict[str, int]) -> dict:
    """Record grades, threshold decisions and paired stability in one cohort."""

    counts = dict.fromkeys(OUTCOMES, 0)
    rows = []
    coverage = []
    compared = changed = 0

    for sampleId, load in readings.items():
        outcome, grades = Classify(scale, load)
        neighbor, _ = Classify(scale, load + PERTURBATION)
        counts[outcome] += 1

        if grades is not None:
            coverage.append(max(grades))

        if outcome != "outside" and neighbor != "outside":
            compared += 1
            changed += outcome != neighbor

        rows.append({"sampleId": sampleId, "load": load, "grades": grades, "outcome": outcome, "perturbedOutcome": neighbor})

    return {
        "outcomes": counts,
        "minimumMaximumGrade": min(coverage, default=None),
        "meanMaximumGrade": fmean(coverage) if coverage else None,
        "perturbationComparisons": compared,
        "perturbationChanges": changed,
        "rows": rows,
    }


def CompareScales(scales: dict[str, LinguisticScale]) -> dict:
    """Make the settings, split assignments, knots and held-out comparisons inspectable."""

    cohorts = {"heldOut": HELD_OUT, "shifted": {sampleId: load + SHIFT for sampleId, load in HELD_OUT.items()}}

    return {
        "settings": {
            "unit": "% of rated load", "universe": DOMAIN, "labels": LABELS, "quantiles": QUANTILES,
            "minimumSupport": MINIMUM_SUPPORT, "outlierPolicy": OUTLIER_POLICY, "shiftPoints": SHIFT,
            "perturbationPoints": PERTURBATION, "tiePolicy": POLICY.tiePolicy, "tieTolerance": POLICY.tieTolerance,
            "minimumConfidence": POLICY.minimumConfidence,
        },
        "readings": {"training": TRAINING, **cohorts},
        "scales": {
            name: {"knots": {label: membership.knots for label, membership in Memberships(scale).items()},
                   **{cohort: CompareCohort(scale, readings) for cohort, readings in cohorts.items()}}
            for name, scale in scales.items()
        },
    }


def BuildProject(scales: dict[str, LinguisticScale], locale: str = "en") -> bytes:
    """Serialize the three data-only models and plot settings for the v1 project CLI."""

    text = FIGURE_TEXT[locale]
    models = {}
    units = {}
    plots = {}

    for name, scale in scales.items():
        universe = scale.terms[0].fuzzySet.universe
        definition = ScaleDefinition(scale, "loadRange", LABELS, LABELS, POLICY)
        model = AssembleModel({"loadRange": universe}, Memberships(scale), {"load": definition})
        models[name] = json.loads(DumpModel(model))
        units[name] = {"loadRange": text["unit"]}
        plots[name] = {"model": name, "scale": "load", "title": text["scaleTitle"].format(name=text[name]), "xLabel": text["load"],
                       "termColors": {label: COLORS[label] for label in LABELS}}

    document = {"kind": "project", "schemaVersion": 1, "models": models, "presentation": {"units": units, "plots": plots}}

    return DumpProject(LoadProject(json.dumps(document).encode("utf-8")))


def _Svg(figure, title: str) -> bytes:
    """Encode reproducible SVG with readable text, stable IDs and project provenance."""

    from matplotlib import rc_context as RcContext

    stream = BytesIO()

    with RcContext({"svg.hashsalt": "fuzzyroutines-scale-comparison", "svg.fonttype": "none"}):
        figure.savefig(stream, format="svg", metadata={"Title": title, "Date": None})

    header, body = stream.getvalue().split(b"\n", 1)

    content = header + b"\n" + SVG_LICENSE + body

    return b"\n".join(line.rstrip() for line in content.split(b"\n"))


def RenderMemberships(scales: dict[str, LinguisticScale], locale: str = "en") -> bytes:
    """Draw exact declared breakpoints and included endpoints on the same axes."""

    from matplotlib.figure import Figure

    text = FIGURE_TEXT[locale]
    figure = Figure(figsize=(9.5, 3.3), layout="constrained")
    axes = figure.subplots(1, len(scales), sharex=True, sharey=True)
    quartiles = tuple(next(point for point, grade in membership.knots if grade == 1) for membership in Memberships(scales["fitted"]).values())

    for axis, (name, scale) in zip(axes, scales.items(), strict=True):
        for term, membership in zip(scale.terms, Memberships(scale).values(), strict=True):
            points = sorted({*DOMAIN, *(point for point, _ in membership.knots)})
            axis.plot(points, [term.fuzzySet.Membership(point) for point in points], label=text[term.name], color=COLORS[term.name])

        axis.set(title=text[name], xlim=DOMAIN, ylim=(-0.03, 1.05), xticks=(0, 25, 50, 75, 100))
        axis.grid(alpha=0.2)

    for quartile in quartiles:
        axes[0].axvline(quartile, color="#40394A", linestyle=":", linewidth=0.8, alpha=0.6)

    axes[0].set_ylabel(text["grade"])
    axes[len(axes) // 2].set_xlabel(f'{text["load"]} ({text["unit"]})')
    figure.suptitle(f'{text["quartiles"]}: {" · ".join(f"{point:g}" for point in quartiles)}')
    handles, labels = axes[-1].get_legend_handles_labels()
    figure.legend(handles, labels, loc="outside lower center", ncols=3, fontsize="small")

    return _Svg(figure, text["membershipTitle"])


def RenderShift(report: dict, locale: str = "en") -> bytes:
    """Compare before and after panels with common load and outcome axes."""

    from matplotlib.figure import Figure

    text = FIGURE_TEXT[locale]
    figure = Figure(figsize=(9.5, 4.5), layout="constrained")
    samples, classifications = figure.subplots(2, 2, sharex="row", sharey="row", height_ratios=(1, 1.35))
    cohorts = ("heldOut", "shifted")
    names = tuple(report["scales"])
    positions = range(len(names))
    lower, upper = DOMAIN

    for readingsAxis, outcomesAxis, cohort in zip(samples, classifications, cohorts, strict=True):
        readings = report["readings"][cohort]
        loads = tuple(readings.values())
        readingsAxis.axvspan(upper, upper + 10, color="#eeebef")
        readingsAxis.axvline(upper, color=COLORS["outside"], linestyle="--", linewidth=1)
        readingsAxis.scatter(loads, [0] * len(loads), c=[COLORS["outside"] if load > upper else COLORS["low"] for load in loads])
        peakId, peakLoad = max(readings.items(), key=lambda reading: reading[1])
        readingsAxis.annotate(
            f"{peakId}: {peakLoad}", (peakLoad, 0), xytext=(0, 12), textcoords="offset points",
            ha="right" if peakLoad > upper else "center",
        )
        readingsAxis.set(
            title=text[cohort].format(shift=SHIFT), xlabel=f'{text["load"]} ({text["unit"]})',
            xlim=(lower, upper + 10), ylim=(-0.3, 0.7), xticks=(0, 25, 50, 75, 100), yticks=(),
        )
        totals = tuple(report["scales"][name][cohort]["outcomes"] for name in names)
        starts = [0] * len(names)

        for outcome in OUTCOMES:
            counts = [countsByOutcome[outcome] for countsByOutcome in totals]
            outcomesAxis.barh(positions, counts, left=starts, color=COLORS[outcome], label=text[outcome], height=0.66)
            starts = [start + count for start, count in zip(starts, counts, strict=True)]

        outcomesAxis.set(xlabel=text["readings"], xlim=(0, len(loads)), xticks=(0, 2, 4, 6, 8))
        outcomesAxis.set_yticks(positions, [text[name] for name in names])

    classifications[0].invert_yaxis()
    handles, labels = classifications[-1].get_legend_handles_labels()
    figure.legend(handles, labels, loc="outside lower center", ncols=5, fontsize="small")

    return _Svg(figure, text["shiftTitle"])


def Main(arguments: list[str] | None = None) -> int:
    """Print the comparison and optionally write a project, report and two figures."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, help="new directory for the v1 project, report and SVGs")
    parser.add_argument("--locale", choices=("en", "ru"), default="en", help="language of figure and project labels")
    options = parser.parse_args(arguments)
    directory = options.artifacts

    if directory is not None and directory.exists():
        parser.error("--artifacts must name a new directory")

    scales = BuildScales()
    report = CompareScales(scales)
    encoded = (json.dumps(report, indent=2, allow_nan=False) + "\n").encode("utf-8")

    if directory is not None:
        outputs = {
            "load-scales.json": BuildProject(scales, options.locale), "comparison.json": encoded,
            "memberships.svg": RenderMemberships(scales, options.locale), "distribution-shift.svg": RenderShift(report, options.locale),
        }
        directory.mkdir()

        for name, content in outputs.items():
            (directory / name).write_bytes(content)

    stream = getattr(sys.stdout, "buffer", None)

    if stream is None:
        sys.stdout.write(encoded.decode("utf-8"))

    else:
        stream.write(encoded)

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
