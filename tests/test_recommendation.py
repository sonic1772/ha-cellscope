"""Tests für die Empfehlung „Vollladung sinnvoll“ und den Widerstandstrend."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.cellscope.measurements import trend_per_cell
from custom_components.cellscope.recommendation import recommend_full_charge

NOW = datetime(2026, 12, 9, 12, tzinfo=UTC)


def test_never_full() -> None:
    """Ohne aufgezeichnete Vollladung ist eine sinnvoll."""
    rec = recommend_full_charge(NOW, None, 14, None, None, 20.0)
    assert rec.recommended
    assert rec.reasons == ["never_full"]
    assert rec.due is None
    assert rec.days_since_full(NOW) is None


def test_recent_full_charge_is_enough() -> None:
    """Kurz nach einer unauffälligen Vollladung ist keine nötig."""
    last = NOW - timedelta(days=3)
    rec = recommend_full_charge(NOW, last, 14, "none", 1.0, 20.0)
    assert not rec.recommended
    assert rec.reasons == []
    assert rec.due == last + timedelta(days=14)
    assert rec.days_since_full(NOW) == 3.0


def test_interval_and_balancing() -> None:
    """Intervall abgelaufen und Balancing nötig ergeben zwei Gründe."""
    rec = recommend_full_charge(NOW, NOW - timedelta(days=20), 14, "urgent", 8.0, None)
    assert rec.recommended
    # soc_drift entfällt, weil das Intervall ohnehin erreicht ist
    assert rec.reasons == ["balancing", "interval"]


def test_soc_drift_after_half_interval() -> None:
    """Großer SoC-Fehler zählt erst nach der Hälfte des Intervalls."""
    early = recommend_full_charge(NOW, NOW - timedelta(days=5), 14, "none", 8.0, None)
    late = recommend_full_charge(NOW, NOW - timedelta(days=8), 14, "none", 8.0, None)
    assert not early.recommended
    assert late.reasons == ["soc_drift"]


def test_cold_blocks() -> None:
    """Unter 5 °C bleibt die Empfehlung aus, die Gründe bleiben sichtbar."""
    rec = recommend_full_charge(NOW, None, 14, "recommended", None, 2.0)
    assert not rec.recommended
    assert rec.reasons == ["never_full", "balancing"]
    assert rec.blocked_by == ["temperature"]


def _record(days_ago: float, values: list[float | None]) -> dict:
    return {"time": (NOW - timedelta(days=days_ago)).isoformat(), "r_mohm": values}


def test_trend_per_cell() -> None:
    """Letzte 30 Tage gegen davor, ab 5 % Änderung."""
    records = [
        _record(60, [1.0, 1.0, 1.0, None]),
        _record(45, [1.0, 1.0, 1.0, 1.0]),
        _record(10, [1.2, 0.9, 1.02, None]),
        {"time": NOW.isoformat(), "r_mohm": [1.0]},  # falsche Zellanzahl
        {"r_mohm": [1.0, 1.0, 1.0, 1.0]},  # ohne Zeit
    ]
    assert trend_per_cell(records, "r_mohm", 4, NOW) == ["up", "down", "flat", None]


def test_trend_needs_both_periods() -> None:
    """Nur neue Messungen ergeben noch keinen Trend."""
    assert trend_per_cell([_record(1, [1.0])], "r_mohm", 1, NOW) == [None]
