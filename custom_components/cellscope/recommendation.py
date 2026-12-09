"""Empfehlung „Vollladung sinnvoll“.

Reiner Python-Code ohne Home-Assistant-Abhängigkeit. CellScope steuert
nichts: Die Empfehlung ist ein Hinweis, auf den eine eigene Automation
reagieren kann. Jede Empfehlung nennt ihre Gründe.

Gründe (in dieser Reihenfolge der Wichtigkeit):
- ``never_full``: Es wurde noch keine Vollladung aufgezeichnet.
- ``balancing``: Die Zellabweichung am oberen Knie der letzten Vollladung
  war groß, eine weitere Vollladung gibt dem Balancer Zeit.
- ``interval``: Die letzte Vollladung liegt länger als das eingestellte
  Intervall zurück, Messwerte und SoC-Anzeige veralten.
- ``soc_drift``: Bei der letzten Vollladung lag die SoC-Anzeige deutlich
  daneben und die Hälfte des Intervalls ist schon vorbei.

Gesperrt (``blocked_by``) ist die Empfehlung bei Kälte, weil LiFePO4 unter
etwa 5 °C nicht voll geladen werden sollte.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

SOC_DRIFT_RECOMMEND_PCT = 5.0
COLD_BLOCK_C = 5.0


@dataclass(frozen=True, slots=True)
class FullChargeRecommendation:
    """Ergebnis der Bewertung."""

    recommended: bool
    reasons: list[str] = field(default_factory=list)
    blocked_by: list[str] = field(default_factory=list)
    last_full: datetime | None = None
    due: datetime | None = None

    def days_since_full(self, now: datetime) -> float | None:
        """Tage seit der letzten Vollladung."""
        if self.last_full is None:
            return None
        return round((now - self.last_full).total_seconds() / 86400, 1)


def recommend_full_charge(
    now: datetime,
    last_full: datetime | None,
    interval_days: int,
    balancing_need: str | None,
    soc_error_pct: float | None,
    min_temp_c: float | None,
) -> FullChargeRecommendation:
    """Bewertet, ob die nächste Vollladung für Messung und Balancing nützt."""
    reasons: list[str] = []
    due = last_full + timedelta(days=interval_days) if last_full else None
    if last_full is None:
        reasons.append("never_full")
    if balancing_need in ("recommended", "urgent"):
        reasons.append("balancing")
    if due is not None and now >= due:
        reasons.append("interval")
    if (
        last_full is not None
        and soc_error_pct is not None
        and soc_error_pct >= SOC_DRIFT_RECOMMEND_PCT
        and now >= last_full + timedelta(days=interval_days / 2)
        and "interval" not in reasons
    ):
        reasons.append("soc_drift")
    blocked = ["temperature"] if min_temp_c is not None and min_temp_c < COLD_BLOCK_C else []
    return FullChargeRecommendation(
        recommended=bool(reasons) and not blocked,
        reasons=reasons,
        blocked_by=blocked,
        last_full=last_full,
        due=due,
    )
