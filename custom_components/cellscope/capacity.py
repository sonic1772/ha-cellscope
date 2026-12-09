"""Kapazität, SoH, Belastung und Prognose.

Reiner Python-Code ohne Home-Assistant-Abhängigkeit. Alle Bezugswerte kommen
aus der Konfiguration des Akkus (Nennkapazität), nichts ist festgelegt.

Die Kapazität wird per Coulomb-Zählung zwischen zwei sicheren Punkten
gemessen: dem Ende einer Vollladung (oberes Knie) und dem Erreichen des
unteren Knies beim Entladen. Weil das untere Knie nicht exakt 0 % ist, liegt
der gemessene Wert etwas unter der wahren Kapazität. Für den Trend über Monate
ist das unerheblich, solange die Schwellen gleich bleiben.

Ruhestrom: Viele BMS (z. B. Daly) melden kleine Ströme als genau 0 A. Ist ein
Ruhestrom eingestellt, wird er nur dann als Entladung verbucht, wenn der
Sensor exakt 0 A meldet. Geschätzt wird er aus der Bilanz zwischen zwei
Vollladungen: Der Akku ist beide Male gleich voll, also muss die geladene
Menge (mal Coulomb-Wirkungsgrad) der entladenen entsprechen. Was fehlt, ist
über die Zeit mit 0 A verbraucht worden.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import pairwise
from statistics import median
from typing import Any

# Lücken zwischen zwei Messpunkten über dieser Zeit werden nicht integriert
MAX_INTEGRATION_GAP_S = 300
HIGH_SOC_PERCENT = 90.0
COLD_CHARGE_C = 5.0
# Ein Segment, das länger dauert, sammelt zu viel Stromsensor-Fehler
MAX_SEGMENT_DAYS = 7
SOH_MEDIAN_OF = 3
FORECAST_MIN_DAYS = 30
FORECAST_SOH_PERCENT = 80.0
# Ruhestrom-Schätzung zwischen zwei Vollladungen
COULOMB_EFFICIENCY = 0.99
STANDBY_MIN_ZERO_HOURS = 6.0
STANDBY_MAX_C = 0.05
STANDBY_ESTIMATES_KEPT = 5


@dataclass(slots=True)
class CapacityTracker:
    """Zählt Ah, misst Kapazität zwischen voll und unterem Knie."""

    charged_ah: float = 0.0
    discharged_ah: float = 0.0
    high_soc_seconds: float = 0.0
    cold_charge_seconds: float = 0.0
    segment_start: datetime | None = None
    segment_net_ah: float = 0.0
    segment_charged_ah: float = 0.0
    _last_time: datetime | None = None
    _last_current: float | None = None
    measurements: list[dict[str, Any]] = field(default_factory=list)
    # Rohbilanz seit der letzten Vollladung, ohne eingerechneten Ruhestrom
    cycle_start: datetime | None = None
    cycle_charged_ah: float = 0.0
    cycle_discharged_ah: float = 0.0
    cycle_zero_seconds: float = 0.0
    standby_estimates: list[dict[str, Any]] = field(default_factory=list)

    def integrate(
        self,
        now: datetime,
        current_a: float | None,
        soc: float | None = None,
        min_temp_c: float | None = None,
        standby_a: float = 0.0,
    ) -> None:
        """Verbucht die Zeit seit dem letzten Messpunkt mit dem vorigen Strom."""
        if self._last_time is not None and self._last_current is not None:
            dt = (now - self._last_time).total_seconds()
            if 0 < dt <= MAX_INTEGRATION_GAP_S:
                raw_ah = self._last_current * dt / 3600
                if self._last_current == 0:
                    self.cycle_zero_seconds += dt
                    current = -standby_a if standby_a > 0 else 0.0
                else:
                    current = self._last_current
                if raw_ah > 0:
                    self.cycle_charged_ah += raw_ah
                else:
                    self.cycle_discharged_ah -= raw_ah
                ah = current * dt / 3600
                if ah > 0:
                    self.charged_ah += ah
                    self.segment_charged_ah += ah if self.segment_start else 0.0
                    if min_temp_c is not None and min_temp_c < COLD_CHARGE_C:
                        self.cold_charge_seconds += dt
                else:
                    self.discharged_ah += -ah
                if self.segment_start is not None:
                    self.segment_net_ah -= ah
                if soc is not None and soc >= HIGH_SOC_PERCENT:
                    self.high_soc_seconds += dt
        self._last_time = now
        self._last_current = current_a

    def mark_full(self, now: datetime, rated_ah: float | None = None) -> None:
        """Akku ist voll: ein neues Messsegment beginnt."""
        self.segment_start = now
        self.segment_net_ah = 0.0
        self.segment_charged_ah = 0.0
        self._estimate_standby(now, rated_ah)
        self.cycle_start = now
        self.cycle_charged_ah = 0.0
        self.cycle_discharged_ah = 0.0
        self.cycle_zero_seconds = 0.0

    def _estimate_standby(self, now: datetime, rated_ah: float | None) -> None:
        """Schätzt den Ruhestrom aus der Bilanz seit der letzten Vollladung."""
        start = self.cycle_start
        if start is None or now - start > timedelta(days=MAX_SEGMENT_DAYS):
            return
        zero_hours = self.cycle_zero_seconds / 3600
        if zero_hours < STANDBY_MIN_ZERO_HOURS:
            return
        missing_ah = self.cycle_charged_ah * COULOMB_EFFICIENCY - self.cycle_discharged_ah
        estimate = missing_ah / zero_hours
        if estimate < 0 or (rated_ah and estimate > rated_ah * STANDBY_MAX_C):
            return
        self.standby_estimates.append(
            {
                "start": start.isoformat(),
                "end": now.isoformat(),
                "standby_a": round(estimate, 3),
                "zero_hours": round(zero_hours, 1),
                "charged_ah": round(self.cycle_charged_ah, 2),
                "discharged_ah": round(self.cycle_discharged_ah, 2),
            }
        )
        del self.standby_estimates[:-STANDBY_ESTIMATES_KEPT]

    def standby_suggestion(self) -> float | None:
        """Median der letzten Ruhestrom-Schätzungen."""
        values = [e["standby_a"] for e in self.standby_estimates]
        return round(median(values), 2) if values else None

    def mark_empty(
        self, now: datetime, rated_ah: float, test: bool = False
    ) -> dict[str, Any] | None:
        """Unteres Knie erreicht: schließt das Segment ab, wenn es gültig ist."""
        start = self.segment_start
        self.segment_start = None
        if start is None or now - start > timedelta(days=MAX_SEGMENT_DAYS):
            return None
        measured = round(self.segment_net_ah, 2)
        if measured <= 0:
            return None
        result = {
            "start": start.isoformat(),
            "end": now.isoformat(),
            "capacity_ah": measured,
            "soh_percent": round(measured / rated_ah * 100, 1),
            "charged_between_ah": round(self.segment_charged_ah, 2),
            "test": test,
        }
        self.measurements.append(result)
        return result

    def equivalent_full_cycles(self, rated_ah: float) -> float:
        """Entladene Ah geteilt durch die Nennkapazität."""
        return round(self.discharged_ah / rated_ah, 2)

    def soh_percent(self) -> float | None:
        """Median der letzten gemessenen SoH-Werte."""
        values = [m["soh_percent"] for m in self.measurements[-SOH_MEDIAN_OF:]]
        return round(median(values), 1) if values else None

    def as_dict(self) -> dict[str, Any]:
        """Speicherbare Form."""
        return {
            "charged_ah": self.charged_ah,
            "discharged_ah": self.discharged_ah,
            "high_soc_seconds": self.high_soc_seconds,
            "cold_charge_seconds": self.cold_charge_seconds,
            "segment_start": self.segment_start.isoformat() if self.segment_start else None,
            "segment_net_ah": self.segment_net_ah,
            "segment_charged_ah": self.segment_charged_ah,
            "measurements": self.measurements,
            "cycle_start": self.cycle_start.isoformat() if self.cycle_start else None,
            "cycle_charged_ah": self.cycle_charged_ah,
            "cycle_discharged_ah": self.cycle_discharged_ah,
            "cycle_zero_seconds": self.cycle_zero_seconds,
            "standby_estimates": self.standby_estimates,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CapacityTracker:
        """Lädt die gespeicherte Form."""
        data = data or {}
        start = data.get("segment_start")
        cycle_start = data.get("cycle_start")
        return cls(
            charged_ah=float(data.get("charged_ah", 0.0)),
            discharged_ah=float(data.get("discharged_ah", 0.0)),
            high_soc_seconds=float(data.get("high_soc_seconds", 0.0)),
            cold_charge_seconds=float(data.get("cold_charge_seconds", 0.0)),
            segment_start=datetime.fromisoformat(start) if start else None,
            segment_net_ah=float(data.get("segment_net_ah", 0.0)),
            segment_charged_ah=float(data.get("segment_charged_ah", 0.0)),
            measurements=list(data.get("measurements", [])),
            cycle_start=datetime.fromisoformat(cycle_start) if cycle_start else None,
            cycle_charged_ah=float(data.get("cycle_charged_ah", 0.0)),
            cycle_discharged_ah=float(data.get("cycle_discharged_ah", 0.0)),
            cycle_zero_seconds=float(data.get("cycle_zero_seconds", 0.0)),
            standby_estimates=list(data.get("standby_estimates", [])),
        )


def forecast_soh_date(measurements: list[dict[str, Any]]) -> datetime | None:
    """Lineare Prognose, wann der SoH 80 % erreicht.

    Braucht mindestens zwei Messungen über mindestens 30 Tage und einen
    fallenden Trend.
    """
    points = [(datetime.fromisoformat(m["end"]), float(m["soh_percent"])) for m in measurements]
    if len(points) < 2:
        return None
    t0 = points[0][0]
    xs = [(t - t0).total_seconds() / 86400 for t, _ in points]
    ys = [y for _, y in points]
    if xs[-1] - xs[0] < FORECAST_MIN_DAYS:
        return None
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    denom = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / denom
    if slope >= 0:
        return None
    intercept = my - slope * mx
    day = (FORECAST_SOH_PERCENT - intercept) / slope
    if day > 365 * 50:
        return None
    return t0 + timedelta(days=day)


def soc_jump(readings: list[float]) -> float | None:
    """Größter Sprung nach oben zwischen zwei aufeinanderfolgenden SoC-Werten.

    So weit lag die Ah-Zählung des BMS daneben, bevor es bei der Vollmeldung
    auf 100 % korrigiert hat.
    """
    jumps = [b - a for a, b in pairwise(readings) if b > a]
    return round(max(jumps), 1) if jumps else None


@dataclass(frozen=True, slots=True)
class TestConditions:
    """Prüfung, ob ein begleiteter Kapazitätstest jetzt sinnvoll ist."""

    season_ok: bool
    temperature_ok: bool | None
    recently_full: bool

    @property
    def possible(self) -> bool:
        """Alle Bedingungen erfüllt (Temperatur nur, wenn Fühler vorhanden)."""
        return self.season_ok and self.temperature_ok is not False and self.recently_full

    @property
    def reasons(self) -> list[str]:
        """Schlüssel der nicht erfüllten Bedingungen."""
        out = []
        if not self.season_ok:
            out.append("season")
        if self.temperature_ok is False:
            out.append("temperature")
        if not self.recently_full:
            out.append("not_full")
        return out


def check_test_conditions(
    now_local: datetime,
    season_start_month: int,
    season_end_month: int,
    min_temp_c: float | None,
    required_temp_c: float,
    last_full: datetime | None,
) -> TestConditions:
    """Bewertet Jahreszeit, Temperatur und letzte Vollladung."""
    month = now_local.month
    if season_start_month <= season_end_month:
        season_ok = season_start_month <= month <= season_end_month
    else:  # z. B. Südhalbkugel: Oktober bis März
        season_ok = month >= season_start_month or month <= season_end_month
    temperature_ok = None if min_temp_c is None else min_temp_c >= required_temp_c
    recently_full = last_full is not None and now_local - last_full <= timedelta(hours=24)
    return TestConditions(season_ok, temperature_ok, recently_full)
