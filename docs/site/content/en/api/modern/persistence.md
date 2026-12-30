<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Measure persistence and ordered phases

A high reading need not be rising. A change from 0.1 to 0.2 is a rise even
when both observations are below the cutoff. The binary windows `11110000`
and `10101010` each have [prevalence](temporal.md) $1/2$. At a threshold
of $0.5$ their longest runs have four and one observations respectively.

Use strictly increasing times in one unit. The functions reject ties and
reversed times and preserve input order. Repeated IDs are distinguished by
position. A missing or masked grade or a time step greater than `maxGap`
breaks a run. Equal steps at the limit are allowed. The first and last
observed points both count. Elapsed time is $t_{end}-t_{start}$, so a
singleton lasts zero units. No future duration is assigned to the last row.

The sensor below first leaves the cool phase and then stays hot for two
readings. A missing reading separates the last high from the earlier run.
The clock is in seconds.

```python
from fuzzyroutines.persistence import (
    GradeTransition, MatchPhases, MeasurePersistence, ObservationSpan,
    PersistenceResult, Phase, PhaseMatch,
)
from fuzzyroutines.temporal import GradeObservation

times = (0, 1, 3, 4, 8)
hot = tuple(GradeObservation(i, grade) for i, grade in enumerate((0.25, 0.75, 1, None, 1)))
cool = tuple(GradeObservation(i, grade) for i, grade in enumerate((0.75, 0.25, 0, None, 0)))
report: PersistenceResult = MeasurePersistence(hot, timestamps=times, threshold=0.5, maxGap=2)
first: ObservationSpan = report.runs[0]
entry: GradeTransition = report.transitions[0]
assert (first.start, first.end, first.duration) == (1, 3, 2), "Measure elapsed seconds"
assert report.longestRun == 2 and report.runs[1].duration == 0, "Keep the last point isolated"
assert entry.delta == 0.5 and entry.crossing == "enter", "Report change independently of level"
pattern = (Phase("cool", cool, 0.5, 1), Phase("hot", hot, 0.5, 2, minDuration=2))
matches = tuple(MatchPhases(pattern, timestamps=times, maxGap=2))
match: PhaseMatch = matches[0]
assert len(matches) == 1 and match.duration == 3, "Include the step between phases"
assert match.phases[1][1].observations == hot[1:3], "Keep the supporting sensor readings"
```

`MeasurePersistence` clips runs to the supplied window. The final run may
grow if more readings arrive. Reuse the same observation and time slices to
reproduce a closed window. `MatchPhases` checks consecutive fixed-size blocks
in the declared order. Only the required channel at each position is tested.
The gap limit also applies between phases. Complete matches may overlap and
remain unchanged when data are appended. Partial patterns yield no match.
The evidence covers the sampled points only.

::: fuzzyroutines.persistence
    options:
      members:
        - GradeTransition
        - MatchPhases
        - MeasurePersistence
        - ObservationSpan
        - PersistenceResult
        - Phase
        - PhaseMatch
