"""Zellranking und Ursachentrennung aus gespeicherten Ereignissen.

Reiner Python-Code ohne Home-Assistant-Abhängigkeit. Der Kern der Auswertung:
Erst beide Ränder zusammen trennen eine schwache Zelle von einem bloßen
Ladestands-Ungleichgewicht.

- Eine Zelle läuft oben vor UND fällt unten zuerst ab: weniger Kapazität.
- Sie läuft nur oben vor oder fällt nur unten ab: Ladestand verschoben,
  Balancing hilft.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from statistics import fmean
from typing import Any

from .const import EventType


class CellCause(StrEnum):
    """Ursache einer Auffälligkeit."""

    NONE = "none"
    IMBALANCE = "imbalance"
    CAPACITY = "capacity"
    UNDETERMINED = "undetermined"


class CellStatus(StrEnum):
    """Dreistufiger Zellstatus."""

    OK = "ok"
    WATCH = "watch"
    CONSPICUOUS = "conspicuous"


@dataclass(frozen=True, slots=True)
class CellAnalysis:
    """Ergebnis für eine Zelle."""

    cell: int
    rank_top: float | None
    rank_bottom: float | None
    lead_top_mv: float | None
    lag_bottom_mv: float | None
    cause: CellCause | None
    status: CellStatus | None
    magnitude_mv: float | None


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """Ergebnis für den ganzen Akku."""

    cells: list[CellAnalysis] = field(default_factory=list)
    upper_events_used: int = 0
    lower_events_used: int = 0

    @property
    def most_conspicuous(self) -> CellAnalysis | None:
        """Zelle mit der größten Abweichung, sofern sie mindestens 'beobachten' ist."""
        flagged = [
            c
            for c in self.cells
            if c.status in (CellStatus.WATCH, CellStatus.CONSPICUOUS) and c.magnitude_mv is not None
        ]
        if not flagged:
            return None
        return max(
            flagged,
            key=lambda c: (c.status is CellStatus.CONSPICUOUS, c.magnitude_mv or 0.0),
        )

    @property
    def problem(self) -> bool | None:
        """True, wenn mindestens eine Zelle auffällig ist."""
        if not self.upper_events_used and not self.lower_events_used:
            return None
        return any(c.status is CellStatus.CONSPICUOUS for c in self.cells)

    @property
    def conspicuous_cells(self) -> list[int]:
        """Nummern aller auffälligen Zellen."""
        return [c.cell for c in self.cells if c.status is CellStatus.CONSPICUOUS]


def _last(events: Sequence[dict[str, Any]], kind: EventType, cell_count: int, window: int):
    matching = [
        e
        for e in events
        if e.get("type") == kind.value and len(e.get("peak_deviation_mv", [])) == cell_count
    ]
    return matching[-window:]


def _rank(event: dict[str, Any], cell: int) -> int | None:
    ranking: list[int] = event.get("ranking", [])
    return ranking.index(cell) + 1 if cell in ranking else None


def _mean(values: list[float]) -> float | None:
    return round(fmean(values), 1) if values else None


def analyze(
    events: Sequence[dict[str, Any]],
    cell_count: int,
    window: int,
    threshold_mv: float,
) -> AnalysisResult:
    """Wertet die letzten `window` Ereignisse je Rand aus."""
    upper = _last(events, EventType.UPPER_KNEE, cell_count, window)
    lower = _last(events, EventType.LOWER_KNEE, cell_count, window)
    cells: list[CellAnalysis] = []

    for cell in range(1, cell_count + 1):
        ranks_top = [r for e in upper if (r := _rank(e, cell)) is not None]
        ranks_bottom = [r for e in lower if (r := _rank(e, cell)) is not None]
        lead_top = _mean([e["peak_deviation_mv"][cell - 1] for e in upper])
        lag_bottom = _mean([e["peak_deviation_mv"][cell - 1] for e in lower])

        if lead_top is None and lag_bottom is None:
            cells.append(CellAnalysis(cell, None, None, None, None, None, None, None))
            continue

        high_top = lead_top is not None and lead_top >= threshold_mv
        low_bottom = lag_bottom is not None and lag_bottom <= -threshold_mv

        if high_top and low_bottom:
            cause = CellCause.CAPACITY
        elif high_top:
            cause = CellCause.IMBALANCE if lag_bottom is not None else CellCause.UNDETERMINED
        elif low_bottom:
            cause = CellCause.IMBALANCE if lead_top is not None else CellCause.UNDETERMINED
        else:
            cause = CellCause.NONE

        magnitude = max(lead_top or 0.0, -(lag_bottom or 0.0), 0.0)
        if cause is CellCause.CAPACITY or magnitude >= 2 * threshold_mv:
            status = CellStatus.CONSPICUOUS
        elif magnitude >= threshold_mv:
            status = CellStatus.WATCH
        else:
            status = CellStatus.OK

        cells.append(
            CellAnalysis(
                cell=cell,
                rank_top=_mean([float(r) for r in ranks_top]),
                rank_bottom=_mean([float(r) for r in ranks_bottom]),
                lead_top_mv=lead_top,
                lag_bottom_mv=lag_bottom,
                cause=cause,
                status=status,
                magnitude_mv=round(magnitude, 1),
            )
        )

    return AnalysisResult(cells=cells, upper_events_used=len(upper), lower_events_used=len(lower))
