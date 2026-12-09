"""Innenwiderstand, Selbstentladung und Balancing.

Reiner Python-Code ohne Home-Assistant-Abhängigkeit. Alle Grenzen leiten sich
aus der Konfiguration des Akkus ab (Laststufe als C-Rate der Kapazität,
Ruhestrom-Grenze); nichts ist auf eine Akkugröße festgelegt.

Hinweis zur Messgüte: Viele BMS liefern Zellspannungen nur alle 10 bis 30 s
und nicht zeitgleich mit dem Strom. Deshalb vergleicht die
Innenwiderstandsmessung Mittelwerte über ruhige Abschnitte vor und nach einer
Laststufe und lässt dazwischen eine Einschwingzeit aus.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import fmean, median
from typing import Any

from .detector import Sample

# Innenwiderstand
IR_PRE_SECONDS = 60
IR_SETTLE_SECONDS = 45
IR_POST_SECONDS = 60
IR_MIN_SAMPLES = 2
IR_MAX_PLAUSIBLE_MOHM = 50.0
# Trend des Innenwiderstands: letzte 30 Tage gegen die Zeit davor, ab 5 % Änderung
TREND_DAYS = 30
TREND_MIN_CHANGE = 0.05
# Selbstentladung
REST_MIN_HOURS = 6.0
REST_SETTLE_MINUTES = 15
REST_AVERAGE_MINUTES = 10


def _mean_cells(samples: Sequence[Sample]) -> list[float]:
    return [fmean(s.cells_v[i] for s in samples) for i in range(len(samples[0].cells_v))]


class ResistanceDetector:
    """Erkennt Laststufen und berechnet daraus den Innenwiderstand je Zelle."""

    def __init__(self, min_step_a: float, stability_a: float) -> None:
        """`min_step_a`: Mindest-Stromsprung, `stability_a`: erlaubte Schwankung davor/danach."""
        self.min_step_a = min_step_a
        self.stability_a = stability_a
        self._buffer: deque[Sample] = deque()

    def add(self, sample: Sample) -> dict[str, Any] | None:
        """Verarbeitet einen Messpunkt. Gibt eine abgeschlossene Messung zurück."""
        if sample.current_a is None:
            return None
        self._buffer.append(sample)
        span = timedelta(seconds=IR_PRE_SECONDS + IR_SETTLE_SECONDS + IR_POST_SECONDS + 5)
        while self._buffer and sample.time - self._buffer[0].time > span:
            self._buffer.popleft()

        post_start = sample.time - timedelta(seconds=IR_POST_SECONDS)
        step_time = post_start - timedelta(seconds=IR_SETTLE_SECONDS)
        pre_start = step_time - timedelta(seconds=IR_PRE_SECONDS)
        pre = [s for s in self._buffer if pre_start <= s.time < step_time]
        post = [s for s in self._buffer if s.time >= post_start]
        if len(pre) < IR_MIN_SAMPLES or len(post) < IR_MIN_SAMPLES:
            return None
        # Der Vorlauf muss die volle Zeit abdecken, sonst ist der Puffer zu jung
        if pre[0].time - pre_start > timedelta(seconds=IR_PRE_SECONDS / 2):
            return None

        pre_i = [s.current_a for s in pre if s.current_a is not None]
        post_i = [s.current_a for s in post if s.current_a is not None]
        if (
            max(pre_i) - min(pre_i) > self.stability_a
            or max(post_i) - min(post_i) > self.stability_a
        ):
            return None
        delta_i = fmean(post_i) - fmean(pre_i)
        if abs(delta_i) < self.min_step_a:
            return None

        before = _mean_cells(pre)
        after = _mean_cells(post)
        resistances: list[float | None] = []
        for v_pre, v_post in zip(before, after, strict=True):
            r = (v_post - v_pre) / delta_i * 1000
            resistances.append(round(r, 3) if 0 < r <= IR_MAX_PLAUSIBLE_MOHM else None)
        # Nach einer Messung neu anfangen, damit dieselbe Stufe nicht doppelt zählt
        self._buffer.clear()
        return {
            "time": sample.time.isoformat(),
            "delta_i": round(delta_i, 2),
            "current_before": round(fmean(pre_i), 2),
            "r_mohm": resistances,
        }


class RestTracker:
    """Misst die Drift jeder Zelle gegenüber dem Mittel in langen Ruhephasen."""

    def __init__(self, rest_current_a: float) -> None:
        """`rest_current_a`: Ströme bis zu diesem Betrag gelten als Ruhe."""
        self.rest_current_a = rest_current_a
        self._samples: list[Sample] = []

    def add(self, sample: Sample) -> dict[str, Any] | None:
        """Verarbeitet einen Messpunkt. Gibt eine abgeschlossene Ruhephase zurück."""
        resting = sample.current_a is not None and abs(sample.current_a) <= self.rest_current_a
        if resting:
            self._samples.append(sample)
            return None
        result = self._finish()
        self._samples = []
        return result

    def _finish(self) -> dict[str, Any] | None:
        if not self._samples:
            return None
        start, end = self._samples[0].time, self._samples[-1].time
        hours = (end - start).total_seconds() / 3600
        if hours < REST_MIN_HOURS:
            return None
        settle_end = start + timedelta(minutes=REST_SETTLE_MINUTES)
        first = [
            s
            for s in self._samples
            if settle_end <= s.time < settle_end + timedelta(minutes=REST_AVERAGE_MINUTES)
        ]
        last = [s for s in self._samples if s.time > end - timedelta(minutes=REST_AVERAGE_MINUTES)]
        if not first or not last:
            return None
        a, b = _mean_cells(first), _mean_cells(last)
        mean_a, mean_b = fmean(a), fmean(b)
        days = (
            fmean(s.time.timestamp() for s in last) - fmean(s.time.timestamp() for s in first)
        ) / 86400
        drift = [
            round(((vb - mean_b) - (va - mean_a)) * 1000 / days, 2)
            for va, vb in zip(a, b, strict=True)
        ]
        return {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "hours": round(hours, 1),
            "mean_v": round(mean_b, 3),
            "drift_mv_per_day": drift,
        }


@dataclass(slots=True)
class BalancingStats:
    """Laufende Balancing-Statistik eines Akkus."""

    total_seconds: float = 0.0
    activations: int = 0
    last_effect_mv: float | None = None
    _active_since: datetime | None = None
    _spread_at_start: float | None = None
    _last_time: datetime | None = None

    def update(self, now: datetime, active: bool | None, spread_mv: float | None) -> None:
        """Verbucht die Zeit seit dem letzten Aufruf."""
        if self._active_since is not None and self._last_time is not None:
            self.total_seconds += (now - self._last_time).total_seconds()
        if active and self._active_since is None:
            self._active_since = now
            self._spread_at_start = spread_mv
            self.activations += 1
        elif not active and self._active_since is not None:
            if self._spread_at_start is not None and spread_mv is not None:
                # Positiv = Abweichung ist kleiner geworden
                self.last_effect_mv = round(self._spread_at_start - spread_mv, 1)
            self._active_since = None
            self._spread_at_start = None
        self._last_time = now

    def as_dict(self) -> dict[str, Any]:
        """Speicherbare Form."""
        return {
            "total_seconds": self.total_seconds,
            "activations": self.activations,
            "last_effect_mv": self.last_effect_mv,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> BalancingStats:
        """Lädt die gespeicherte Form."""
        data = data or {}
        return cls(
            total_seconds=float(data.get("total_seconds", 0.0)),
            activations=int(data.get("activations", 0)),
            last_effect_mv=data.get("last_effect_mv"),
        )


def median_per_cell(
    records: Sequence[dict[str, Any]], key: str, cell_count: int, window: int
) -> list[float | None]:
    """Median je Zelle über die letzten `window` Messungen mit passender Zellanzahl."""
    usable = [r[key] for r in records if len(r.get(key, [])) == cell_count][-window:]
    result: list[float | None] = []
    for i in range(cell_count):
        values = [v[i] for v in usable if v[i] is not None]
        result.append(round(median(values), 3) if values else None)
    return result


def trend_per_cell(
    records: Sequence[dict[str, Any]],
    key: str,
    cell_count: int,
    now: datetime,
    days: int = TREND_DAYS,
    min_change: float = TREND_MIN_CHANGE,
) -> list[str | None]:
    """Trend je Zelle: Median der letzten `days` Tage gegen den Median davor.

    Ergebnis je Zelle ``up``, ``down``, ``flat`` oder None, wenn eine der
    beiden Zeitspannen keine Messung hat. `min_change` ist die relative
    Änderung, ab der ein Trend zählt.
    """
    split = now - timedelta(days=days)
    recent: list[list[float | None]] = []
    older: list[list[float | None]] = []
    for record in records:
        values = record.get(key, [])
        if len(values) != cell_count or "time" not in record:
            continue
        (recent if datetime.fromisoformat(record["time"]) >= split else older).append(values)
    result: list[str | None] = []
    for i in range(cell_count):
        new = [v[i] for v in recent if v[i] is not None]
        old = [v[i] for v in older if v[i] is not None]
        if not new or not old or median(old) == 0:
            result.append(None)
            continue
        change = (median(new) - median(old)) / abs(median(old))
        if change >= min_change:
            result.append("up")
        elif change <= -min_change:
            result.append("down")
        else:
            result.append("flat")
    return result
