"""Tests für Innenwiderstand, Selbstentladung und Balancing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.cellscope.detector import Sample
from custom_components.cellscope.measurements import (
    BalancingStats,
    ResistanceDetector,
    RestTracker,
    median_per_cell,
)

T0 = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)


def _feed_step(
    det: ResistanceDetector, cells: int, i_before: float, i_after: float, r_mohm: list[float]
):
    """60 s vor, 45 s Einschwingen, 60 s nach der Stufe, alle 5 s ein Messpunkt."""
    base = 3.30
    result = None
    for sec in range(0, 175, 5):
        current = i_before if sec < 70 else i_after
        volts = tuple(base + current * r / 1000 for r in r_mohm[:cells])
        out = det.add(Sample(T0 + timedelta(seconds=sec), current, volts))
        result = result or out
    return result


@pytest.mark.parametrize("cells", [4, 16])
def test_resistance_from_load_step(cells: int) -> None:
    """Ein Sprung von 1 A auf -30 A ergibt den Widerstand jeder Zelle."""
    r = [0.5 + 0.1 * i for i in range(cells)]
    det = ResistanceDetector(min_step_a=15, stability_a=1.5)
    result = _feed_step(det, cells, 1.0, -30.0, r)
    assert result is not None
    assert result["delta_i"] == pytest.approx(-31.0)
    assert result["r_mohm"] == pytest.approx(r, abs=0.01)


def test_small_step_ignored() -> None:
    """Sprünge unter der Mindest-Laststufe zählen nicht."""
    det = ResistanceDetector(min_step_a=15, stability_a=1.5)
    assert _feed_step(det, 4, 1.0, -10.0, [0.5] * 4) is None


def test_unstable_current_ignored() -> None:
    """Schwankt der Strom nach der Stufe, wird nicht gemessen."""
    det = ResistanceDetector(min_step_a=15, stability_a=1.5)
    result = None
    for sec in range(0, 175, 5):
        current = 0.0 if sec < 70 else -30.0 - (sec % 10)
        result = result or det.add(Sample(T0 + timedelta(seconds=sec), current, (3.3,) * 4))
    assert result is None


def test_implausible_resistance_is_none() -> None:
    """Negative Werte (Spannung geht falsch herum) werden verworfen."""
    det = ResistanceDetector(min_step_a=15, stability_a=1.5)
    result = _feed_step(det, 2, 1.0, -30.0, [0.5, -0.5])
    assert result["r_mohm"][0] == pytest.approx(0.5, abs=0.01)
    assert result["r_mohm"][1] is None


def test_missing_current_ignored() -> None:
    """Ohne Stromwert gibt es keine Messung."""
    det = ResistanceDetector(min_step_a=15, stability_a=1.5)
    assert det.add(Sample(T0, None, (3.3,) * 4)) is None


def test_rest_phase_drift() -> None:
    """Zelle 3 sinkt in 8 h Ruhe um 4 mV gegenüber den anderen ab."""
    tracker = RestTracker(rest_current_a=0.5)
    minutes = 8 * 60
    for m in range(0, minutes + 1, 1):
        drop = 0.004 * m / minutes
        cells = (3.35, 3.35, 3.35 - drop, 3.35)
        assert tracker.add(Sample(T0 + timedelta(minutes=m), 0.1, cells)) is None
    result = tracker.add(Sample(T0 + timedelta(minutes=minutes + 1), 10.0, (3.4,) * 4))
    assert result is not None
    assert result["hours"] == 8.0
    drift = result["drift_mv_per_day"]
    assert drift[2] < -7  # etwa -11 mV pro Tag minus Anteil am Mittel
    assert drift[0] == pytest.approx(drift[1])
    assert sum(drift) == pytest.approx(0, abs=0.05)


def test_short_rest_phase_ignored() -> None:
    """Ruhephasen unter 6 h werden nicht ausgewertet."""
    tracker = RestTracker(rest_current_a=0.5)
    for m in range(120):
        tracker.add(Sample(T0 + timedelta(minutes=m), 0.0, (3.3,) * 4))
    assert tracker.add(Sample(T0 + timedelta(minutes=121), 5.0, (3.3,) * 4)) is None
    assert tracker.add(Sample(T0 + timedelta(minutes=122), 5.0, (3.3,) * 4)) is None


def test_balancing_stats() -> None:
    """Laufzeit, Phasen und Wirkung des Balancers werden verbucht."""
    stats = BalancingStats()
    stats.update(T0, False, 40)
    stats.update(T0 + timedelta(minutes=1), True, 40)
    stats.update(T0 + timedelta(minutes=31), True, 25)
    stats.update(T0 + timedelta(minutes=61), False, 12)
    assert stats.activations == 1
    assert stats.total_seconds == 3600
    assert stats.last_effect_mv == 28.0
    restored = BalancingStats.from_dict(stats.as_dict())
    assert restored.total_seconds == 3600
    assert BalancingStats.from_dict(None).activations == 0


def test_median_per_cell() -> None:
    """Median je Zelle über die letzten Messungen, falsche Zellanzahl wird übergangen."""
    records = [
        {"r_mohm": [1.0, None]},
        {"r_mohm": [2.0, 3.0]},
        {"r_mohm": [9.0, 9.0, 9.0]},
        {"r_mohm": [3.0, 5.0]},
    ]
    assert median_per_cell(records, "r_mohm", 2, 10) == [2.0, 4.0]
    assert median_per_cell(records, "r_mohm", 2, 1) == [3.0, 5.0]
    assert median_per_cell([], "r_mohm", 2, 10) == [None, None]
