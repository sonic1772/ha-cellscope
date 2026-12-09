"""Ereigniserkennung am oberen und unteren Knie.

Reiner Python-Code ohne Home-Assistant-Abhängigkeit, damit er sich
isoliert testen lässt. Alle akkuspezifischen Werte kommen aus
DetectorConfig; nichts ist auf eine Zellanzahl oder Kapazität festgelegt.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from statistics import fmean
from typing import Any

from .const import (
    KNEE_HYSTERESIS_V,
    MAX_SAMPLES_PER_EVENT,
    PRE_BUFFER_SECONDS,
    DetectorState,
    EventType,
)


@dataclass(frozen=True, slots=True)
class DetectorConfig:
    """Schwellen für die Erkennung, alle aus der Konfiguration des Akkus."""

    cell_count: int
    upper_knee_v: float
    lower_knee_v: float
    rest_current_a: float


@dataclass(frozen=True, slots=True)
class Sample:
    """Ein Messpunkt aller Zellen zu einem Zeitpunkt."""

    time: datetime
    current_a: float | None
    cells_v: tuple[float, ...]

    @property
    def max_v(self) -> float:
        """Höchste Zellspannung."""
        return max(self.cells_v)

    @property
    def min_v(self) -> float:
        """Niedrigste Zellspannung."""
        return min(self.cells_v)

    @property
    def spread_v(self) -> float:
        """Abweichung zwischen höchster und niedrigster Zelle."""
        return self.max_v - self.min_v


@dataclass(slots=True)
class _OpenEvent:
    type: EventType
    start: datetime
    first_cell: int
    samples: list[Sample] = field(default_factory=list)


def _downsample(samples: list[Sample], limit: int) -> list[Sample]:
    """Dünnt eine Messreihe gleichmäßig aus, erster und letzter Punkt bleiben."""
    if len(samples) <= limit:
        return samples
    step = (len(samples) - 1) / (limit - 1)
    return [samples[round(i * step)] for i in range(limit)]


def summarize_event(
    event_type: EventType, first_cell: int, samples: list[Sample]
) -> dict[str, Any]:
    """Verdichtet ein abgeschlossenes Ereignis zu speicherbaren Kennzahlen."""
    # Spitzenwert: oben die höchste, unten die niedrigste Zellspannung
    if event_type is EventType.UPPER_KNEE:
        peak = max(samples, key=lambda s: s.max_v)
        order = sorted(range(len(peak.cells_v)), key=lambda i: peak.cells_v[i], reverse=True)
    else:
        peak = min(samples, key=lambda s: s.min_v)
        order = sorted(range(len(peak.cells_v)), key=lambda i: peak.cells_v[i])
    mean_v = fmean(peak.cells_v)
    kept = _downsample(samples, MAX_SAMPLES_PER_EVENT)
    return {
        "type": event_type.value,
        "start": samples[0].time.isoformat(),
        "end": samples[-1].time.isoformat(),
        "first_cell": first_cell,
        "ranking": [i + 1 for i in order],
        "peak_time": peak.time.isoformat(),
        "peak_spread_mv": round(peak.spread_v * 1000, 1),
        "peak_deviation_mv": [round((v - mean_v) * 1000, 1) for v in peak.cells_v],
        "samples": [
            {"t": s.time.isoformat(), "i": s.current_a, "v": list(s.cells_v)} for s in kept
        ],
    }


class KneeDetector:
    """Zustandsautomat, der Lade- und Entladeereignisse ausschneidet."""

    def __init__(self, config: DetectorConfig) -> None:
        """Initialisiert den Automaten."""
        self.config = config
        self.state = DetectorState.NO_DATA
        self._buffer: deque[Sample] = deque()
        self._open: _OpenEvent | None = None

    def _trim_buffer(self, now: datetime) -> None:
        while self._buffer and (now - self._buffer[0].time).total_seconds() > PRE_BUFFER_SECONDS:
            self._buffer.popleft()

    def _charging(self, sample: Sample) -> bool:
        return sample.current_a is not None and sample.current_a > self.config.rest_current_a

    def _discharging(self, sample: Sample) -> bool:
        return sample.current_a is not None and sample.current_a < -self.config.rest_current_a

    def add(self, sample: Sample) -> dict[str, Any] | None:
        """Verarbeitet einen Messpunkt. Gibt ein abgeschlossenes Ereignis zurück."""
        if len(sample.cells_v) != self.config.cell_count:
            self.state = DetectorState.NO_DATA
            return None

        cfg = self.config
        finished: dict[str, Any] | None = None

        if self._open is None:
            if sample.max_v >= cfg.upper_knee_v and self._charging(sample):
                above = [i for i, v in enumerate(sample.cells_v) if v >= cfg.upper_knee_v]
                first = max(above, key=lambda i: sample.cells_v[i])
                self._open = _OpenEvent(
                    EventType.UPPER_KNEE, sample.time, first + 1, list(self._buffer)
                )
            elif sample.min_v <= cfg.lower_knee_v and self._discharging(sample):
                below = [i for i, v in enumerate(sample.cells_v) if v <= cfg.lower_knee_v]
                first = min(below, key=lambda i: sample.cells_v[i])
                self._open = _OpenEvent(
                    EventType.LOWER_KNEE, sample.time, first + 1, list(self._buffer)
                )
        else:
            ended = (
                (sample.max_v < cfg.upper_knee_v - KNEE_HYSTERESIS_V or self._discharging(sample))
                if self._open.type is EventType.UPPER_KNEE
                else (sample.min_v > cfg.lower_knee_v + KNEE_HYSTERESIS_V or self._charging(sample))
            )
            if ended:
                self._open.samples.append(sample)
                finished = summarize_event(
                    self._open.type, self._open.first_cell, self._open.samples
                )
                self._open = None
                self._buffer.clear()

        if self._open is not None:
            self._open.samples.append(sample)
            self.state = (
                DetectorState.UPPER_KNEE
                if self._open.type is EventType.UPPER_KNEE
                else DetectorState.LOWER_KNEE
            )
        else:
            self._buffer.append(sample)
            self._trim_buffer(sample.time)
            self.state = DetectorState.IDLE
        return finished
