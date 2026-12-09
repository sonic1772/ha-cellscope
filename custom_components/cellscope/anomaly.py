"""Lokale Anomalie-Erkennung.

Reiner Python-Code ohne Home-Assistant-Abhängigkeit und ohne Cloud. Statt
fester Schwellen lernt CellScope das normale Verhalten jeder einzelnen Zelle
dieses einen Akkus und meldet, wenn sie sich anders verhält als bisher, auch
wenn jede Einzelregel noch im grünen Bereich liegt.

Verfahren: robuste z-Werte je Zelle und Merkmal. Die letzten
``RECENT_COUNT`` Beobachtungen werden mit allen älteren verglichen:

    z = (Median(neu) - Median(alt)) / (1,4826 * MAD(alt))

Median und MAD (mittlere absolute Abweichung vom Median) sind unempfindlich
gegen einzelne Ausreißer. Damit eine sehr ruhige Zelle nicht schon bei 1 mV
anschlägt, hat jedes Merkmal eine Mindeststreuung.

Merkmale je Zelle:
- ``lead_top``: Abweichung vom Zellmittel am oberen Knie (mV)
- ``lag_bottom``: Abweichung vom Zellmittel am unteren Knie (mV)
- ``resistance``: Innenwiderstand relativ zum Median aller Zellen derselben
  Messung, damit Temperatur und Laststufe herausfallen
- ``self_discharge``: Drift in Ruhephasen (mV pro Tag)

Solange es zu wenige Beobachtungen gibt, lernt die Erkennung noch und meldet
nichts.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from statistics import median
from typing import Any

RECENT_COUNT = 3
MIN_BASELINE = 8
Z_ANOMALY = 3.5
MAD_TO_SIGMA = 1.4826

# Mindeststreuung je Merkmal, in der Einheit des Merkmals
MIN_SCALE: dict[str, float] = {
    "lead_top": 3.0,
    "lag_bottom": 3.0,
    "resistance": 0.03,
    "self_discharge": 0.3,
}
FEATURES = tuple(MIN_SCALE)
# Das obere Knie bestimmt den Lernstand, weil jede Vollladung eines liefert
LEARNING_FEATURE = "lead_top"


@dataclass(frozen=True, slots=True)
class Anomaly:
    """Eine Zelle verhält sich bei einem Merkmal anders als bisher."""

    cell: int
    feature: str
    z: float
    recent: float
    baseline: float

    @property
    def direction(self) -> str:
        """``up`` oder ``down`` gegenüber dem bisherigen Verhalten."""
        return "up" if self.z > 0 else "down"

    def as_dict(self) -> dict[str, Any]:
        """Speicher- und anzeigbare Form."""
        return {
            "cell": self.cell,
            "feature": self.feature,
            "z": self.z,
            "recent": self.recent,
            "baseline": self.baseline,
            "direction": self.direction,
        }


@dataclass(frozen=True, slots=True)
class AnomalyResult:
    """Ergebnis für einen Akku."""

    learning: bool
    observations: int
    anomalies: list[Anomaly] = field(default_factory=list)

    @property
    def progress_percent(self) -> int:
        """Lernfortschritt bis zur ersten Bewertung."""
        needed = MIN_BASELINE + RECENT_COUNT
        return min(100, round(self.observations / needed * 100))

    @property
    def state(self) -> str:
        """``learning``, ``normal`` oder ``anomaly``."""
        if self.learning:
            return "learning"
        return "anomaly" if self.anomalies else "normal"

    @property
    def cells(self) -> list[int]:
        """Nummern der Zellen mit Anomalie, aufsteigend."""
        return sorted({a.cell for a in self.anomalies})


def _series(
    events: Sequence[dict[str, Any]],
    resistance: Sequence[dict[str, Any]],
    rest_phases: Sequence[dict[str, Any]],
    cell_count: int,
) -> dict[str, list[list[float | None]]]:
    """Beobachtungen je Merkmal, älteste zuerst, je Eintrag ein Wert pro Zelle."""
    out: dict[str, list[list[float | None]]] = {f: [] for f in FEATURES}
    for event in events:
        values = event.get("peak_deviation_mv", [])
        if len(values) != cell_count:
            continue
        if event.get("type") == "upper_knee":
            out["lead_top"].append(list(values))
        elif event.get("type") == "lower_knee":
            out["lag_bottom"].append(list(values))
    for record in resistance:
        values = record.get("r_mohm", [])
        valid = [v for v in values if v is not None]
        if len(values) != cell_count or not valid or median(valid) <= 0:
            continue
        mid = median(valid)
        out["resistance"].append([None if v is None else v / mid for v in values])
    for record in rest_phases:
        values = record.get("drift_mv_per_day", [])
        if len(values) == cell_count:
            out["self_discharge"].append(list(values))
    return out


def _robust_z(values: list[float], min_scale: float) -> tuple[float, float, float] | None:
    """z-Wert der letzten Beobachtungen gegen die älteren, oder None bei zu wenig Daten."""
    if len(values) < MIN_BASELINE + RECENT_COUNT:
        return None
    baseline = values[:-RECENT_COUNT]
    recent = values[-RECENT_COUNT:]
    base_median = median(baseline)
    mad = median(abs(v - base_median) for v in baseline)
    scale = max(MAD_TO_SIGMA * mad, min_scale)
    recent_median = median(recent)
    return (recent_median - base_median) / scale, recent_median, base_median


def detect_anomalies(
    events: Sequence[dict[str, Any]],
    resistance: Sequence[dict[str, Any]],
    rest_phases: Sequence[dict[str, Any]],
    cell_count: int,
) -> AnomalyResult:
    """Bewertet alle Zellen und Merkmale."""
    series = _series(events, resistance, rest_phases, cell_count)
    observations = len(series[LEARNING_FEATURE])
    learning = observations < MIN_BASELINE + RECENT_COUNT
    anomalies: list[Anomaly] = []
    if not learning:
        for feature, rows in series.items():
            for i in range(cell_count):
                values = [row[i] for row in rows if row[i] is not None]
                result = _robust_z(values, MIN_SCALE[feature])
                if result is None:
                    continue
                z, recent, base = result
                if abs(z) >= Z_ANOMALY:
                    anomalies.append(
                        Anomaly(i + 1, feature, round(z, 1), round(recent, 3), round(base, 3))
                    )
    anomalies.sort(key=lambda a: -abs(a.z))
    return AnomalyResult(learning=learning, observations=observations, anomalies=anomalies)
