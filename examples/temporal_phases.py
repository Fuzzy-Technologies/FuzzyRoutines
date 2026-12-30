# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Replay synthetic stress and sensor cycles and optionally render bilingual timing diagrams."""

import argparse
import json
from fractions import Fraction
from pathlib import Path

from fuzzyroutines.persistence import MatchPhases, MeasurePersistence, Phase
from fuzzyroutines.temporal import (
    EvaluateRelativeQuantifier,
    GradeObservation,
    RelativeQuantifier,
)

PHASES = ("calm", "rising stress", "decline", "consolidation", "recovery")
SENSOR = ("idle", "load rising", "flow falling", "flow steady", "flow returning")
MOST = RelativeQuantifier(((0, 0), (Fraction(1, 2), 0), (1, 1)))
CUTOFF = Fraction(3, 4)


def Readings(fixture, name):
    """Decode the versioned eighths fixture without treating nulls as zeros."""

    case = fixture["cases"][name]
    masked = case.get("masked", [])
    rows = []

    for key, minute, stress, motion in zip(fixture["ids"], fixture["minutes"], case["stress8"], case["motion8"], strict=True):
        if (stress is None) != (motion is None):
            raise ValueError("the fixture loses both channels together")

        if stress is not None and not (type(stress) is type(motion) is int and 0 <= stress <= 8 and -8 <= motion <= 8):
            raise ValueError("expected stress and signed motion in integer eighths")

        rows.append((key, minute, None if stress is None else Fraction(stress, 8),
                     None if motion is None else Fraction(motion, 8), key not in masked))

    return tuple(rows)


def Channels(rows):
    """Compute each channel causally, resetting the first difference at a gap."""

    channels = tuple([] for _ in PHASES)
    previous = None

    for key, minute, stress, motion, eligible in rows:
        rise = None

        if stress is not None and previous is not None and minute - previous[0] == 1:
            rise = min(1, max(0, 4 * (stress - previous[1])))

        grades = (None,) * 5 if stress is None else (1 - stress, rise, max(0, -motion), 1 - abs(motion), max(0, motion))

        for channel, grade in zip(channels, grades, strict=True):
            channel.append(GradeObservation(key, grade, eligible))

        previous = (minute, stress) if eligible and stress is not None else None

    return tuple(tuple(channel) for channel in channels)


def Window(observations):
    """Keep the observed share but withhold the score without three quarters coverage."""

    result = EvaluateRelativeQuantifier(observations, MOST)
    adequate = result.sampleCoverage is not None and result.sampleCoverage >= CUTOFF

    return {
        "ids": [row.sampleId for row in observations],
        "grades": [row.grade if row.eligible else None for row in observations],
        "masked": result.maskedCount, "missing": result.missingCount, "support": result.eligibleCount,
        "coverage": result.sampleCoverage, "share": result.share,
        "score": result.satisfaction if adequate else None,
    }


def Analyze(rows, names=PHASES):
    """Return all complete matches and the five fixed windows of the first cycle."""

    times = tuple(row[1] for row in rows)
    stress = tuple(GradeObservation(key, grade, valid) for key, _, grade, _, valid in rows)
    persistence = MeasurePersistence(stress, timestamps=times, threshold=CUTOFF, maxGap=1)
    phases = tuple(
        Phase(name, channel, CUTOFF, 2, minDuration=1)
        for name, channel in zip(names, Channels(rows), strict=True)
    )
    windows = {
        phase.name: Window(phase.observations[start:start+2])
        for start, phase in zip(range(0, 10, 2), phases, strict=True) if start+2 <= len(rows)
    }
    matches = [
        {"start": match.start, "end": match.end, "minutes": match.duration,
         "ids": [row.sampleId for _, span in match.phases for row in span.observations]}
        for match in MatchPhases(phases, timestamps=times, maxGap=1)
    ]
    status = "match" if matches and matches[0]["start"] == times[0] else "no-match"

    if len(windows) < 5 or any(item["score"] is None for item in windows.values()):
        status = "insufficient"

    return {
        "minutes": times, "stress": Window(stress), "longestRun": persistence.longestRun,
        "runs": [{"ids": [item.sampleId for item in span.observations], "minutes": span.duration} for span in persistence.runs],
        "windows": windows, "matches": matches, "status": status,
    }


def Replay():
    """Evaluate every case, checking the published hand calculations before export."""

    fixture = json.loads(Path(__file__).with_suffix(".json").read_bytes())

    if fixture["schemaVersion"] != 1 or fixture["unit"] != "minute":
        raise ValueError("expected version 1 timestamps in minutes")

    reports = {}

    for name, case in fixture["cases"].items():
        result = Analyze(Readings(fixture, name))
        actual = {
            "share": result["stress"]["share"], "run": result["longestRun"], "status": result["status"],
            "scores": [window["score"] for window in result["windows"].values()],
        }

        if json.loads(json.dumps(actual, default=str)) != case["expected"]:
            raise ArithmeticError(f"unexpected temporal result for {name}")

        reports[name] = result

    reports["sensor"] = Analyze(Readings(fixture, "positive"), SENSOR)

    return reports


def Figure(reports, locale):
    """Align the sampled stress, phase grades, coverage and runs on one minute clock."""

    if locale == "ru":
        title = "Пять фаз · нагрузка и отклик"
        phases = ("Покой", "Рост нагрузки", "Спад", "Консолидация", "Восстановление")
        sensors = ("Холостой ход", "Рост нагрузки", "Спад потока", "Стабилизация", "Рост потока")
        labels = ("Нагрузка", "Минута", "Степени", "Оценка Q", "С пропусками", "Группировка", "Чередование")
        description = "На минутах 4 и 5 нагрузка выше порога. Внизу две серии со средним 13/16 и длинами участков 5 и 1."

    else:
        title = "Five phases · load and response"
        phases = PHASES
        sensors = SENSOR
        labels = ("Load", "Minute", "Grades", "Score Q", "With gaps", "Clustered", "Alternating")
        description = "Load exceeds the cutoff at minutes 4 and 5. The bottom series average 13/16 with longest runs of 5 and 1."

    parts = []

    def Label(x, y, value, color="#193452", size=15):
        """Draw a centred text label with a stable numeric anchor."""

        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{value}</text>')

    Label(530, 28, title, size=21)
    report = reports["positive"]
    gaps = tuple(reports["incomplete"]["windows"].values())

    for k, window in enumerate(report["windows"].values()):
        center = 220 + 156*k
        fill = "#ebf2fa" if k % 2 == 0 else "#e2f5ef"
        parts.append(f'<rect x="{center-77}" y="42" width="154" height="321" rx="8" fill="{fill}"/>')
        Label(center, 64, phases[k], size=16)
        Label(center, 84, sensors[k], "#195d59", 14)
        Label(center, 326, window["score"])
        Label(center, 351, f'{gaps[k]["support"]}/2', "#813244")

        for offset, grade in zip((-39, 39), window["grades"], strict=True):
            Label(center + offset, 299, grade)

    for label, y in zip(labels, (100, 274, 299, 326, 351, 394, 430), strict=True):
        Label(71, y, label)

    for level in (1, CUTOFF, 0):
        y = 248 - int(128*level)
        color = "#933947" if level == CUTOFF else "#78899c"
        parts.append(f'<path d="M142 {y}h778" stroke="{color}" stroke-dasharray="5 5"/>')
        Label(112, y + 5, level, color if level == CUTOFF else "#193452")

    previous = None

    for i, grade in enumerate(report["stress"]["grades"]):
        x, y = 181 + 78*i, 248 - int(128*grade)
        Label(x, 109, report["stress"]["ids"][i])
        Label(x, 274, report["minutes"][i])

        if previous is not None:
            parts.append(f'<path d="M{previous}L{x} {y}" stroke="#175180" stroke-width="3"/>')

        previous = f"{x} {y}"
        parts.append(f'<circle cx="{x}" cy="{y}" r="5" fill="#175180"/>')

        for name, base in (("clustered", 373), ("alternating", 409)):
            value = reports[name]["stress"]["grades"][i]
            fill = "#175180" if value >= CUTOFF else "#ebf2fa"
            parts.append(f'<rect x="{x-37}" y="{base}" width="74" height="32" fill="{fill}" rx="4"/>')
            Label(x, base + 21, value, "white" if value >= CUTOFF else "#193452")

    body = "\n".join(parts)

    return f"""<!-- SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0 -->
<svg xmlns="http://www.w3.org/2000/svg" width="938" height="456" viewBox="0 0 938 456"
 role="img" aria-labelledby="title description" font-family="sans-serif" text-anchor="middle">
<title id="title">{title}</title><desc id="description">{description}</desc>
<rect width="938" height="456" fill="white"/>
{body}
</svg>
""".encode()


def Main(arguments=None):
    """Print verified JSON and optionally write or check the two timing diagrams."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figures", type=Path, help="directory for the bilingual SVGs")
    parser.add_argument("--check", action="store_true", help="compare existing SVGs without writing")
    options = parser.parse_args(arguments)

    if options.check and not options.figures:
        parser.error("--check requires --figures")

    reports = Replay()

    if options.figures:
        if not options.check:
            options.figures.mkdir(parents=True, exist_ok=True)

        for locale, suffix in (("en", ""), ("ru", "-ru")):
            path = options.figures / f"temporal-phases{suffix}.svg"
            data = Figure(reports, locale)

            if options.check:
                if not path.is_file() or path.read_bytes() != data:
                    parser.error(f"stale or missing diagram: {path}")

            else:
                path.write_bytes(data)

    print(json.dumps(reports, default=str))


if __name__ == "__main__":
    Main()
