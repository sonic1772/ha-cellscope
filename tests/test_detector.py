"""Tests der Ereigniserkennung ohne Home Assistant."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.cellscope.const import DetectorState
from custom_components.cellscope.detector import DetectorConfig, KneeDetector, Sample

T0 = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)


def _cfg(cells: int) -> DetectorConfig:
    return DetectorConfig(
        cell_count=cells, upper_knee_v=3.40, lower_knee_v=3.10, rest_current_a=0.5
    )


@pytest.mark.parametrize("cells", [4, 8, 16, 24])
def test_upper_knee_event_any_cell_count(cells: int) -> None:
    """Ein Ladeereignis wird für jede Zellanzahl erkannt, Zelle 2 führt."""
    det = KneeDetector(_cfg(cells))
    base = [3.33] * cells
    assert det.add(Sample(T0, 20.0, tuple(base))) is None
    assert det.state is DetectorState.IDLE

    rising = base.copy()
    rising[1] = 3.45
    assert det.add(Sample(T0 + timedelta(minutes=1), 20.0, tuple(rising))) is None
    assert det.state is DetectorState.UPPER_KNEE

    peak = rising.copy()
    peak[1] = 3.55
    det.add(Sample(T0 + timedelta(minutes=2), 10.0, tuple(peak)))

    event = det.add(Sample(T0 + timedelta(minutes=3), -5.0, tuple(base)))
    assert event is not None
    assert event["type"] == "upper_knee"
    assert event["first_cell"] == 2
    assert event["ranking"][0] == 2
    assert len(event["peak_deviation_mv"]) == cells
    assert event["peak_spread_mv"] == pytest.approx(220.0)
    # Vorlauf aus dem Ringpuffer ist enthalten
    assert len(event["samples"]) == 4
    assert det.state is DetectorState.IDLE


def test_lower_knee_event() -> None:
    """Beim Entladen führt die Zelle, die zuerst unter das Knie fällt."""
    det = KneeDetector(_cfg(16))
    cells = [3.20] * 16
    det.add(Sample(T0, -30.0, tuple(cells)))
    cells[6] = 3.05
    det.add(Sample(T0 + timedelta(minutes=1), -30.0, tuple(cells)))
    assert det.state is DetectorState.LOWER_KNEE
    event = det.add(Sample(T0 + timedelta(minutes=2), 0.0, tuple([3.20] * 16)))
    # Strom 0 A beendet noch nicht, erst die Erholung über das Knie + Hysterese
    assert event is not None
    assert event["type"] == "lower_knee"
    assert event["first_cell"] == 7


def test_no_event_without_current() -> None:
    """Hohe Zellspannung ohne Ladestrom ist kein Ladeereignis."""
    det = KneeDetector(_cfg(4))
    det.add(Sample(T0, 0.0, (3.45, 3.40, 3.41, 3.42)))
    assert det.state is DetectorState.IDLE


def test_wrong_cell_count_ignored() -> None:
    """Messpunkte mit falscher Zellanzahl werden verworfen."""
    det = KneeDetector(_cfg(16))
    assert det.add(Sample(T0, 10.0, (3.5,) * 8)) is None
    assert det.state is DetectorState.NO_DATA


def test_pre_buffer_is_trimmed() -> None:
    """Der Ringpuffer hält nur die letzten Minuten."""
    det = KneeDetector(_cfg(4))
    for minute in range(30):
        det.add(Sample(T0 + timedelta(minutes=minute), 5.0, (3.30,) * 4))
    det.add(Sample(T0 + timedelta(minutes=30), 5.0, (3.45, 3.3, 3.3, 3.3)))
    event = det.add(Sample(T0 + timedelta(minutes=31), -5.0, (3.3,) * 4))
    assert event is not None
    # 10 Minuten Vorlauf (11 Punkte inkl. Rand) + Start + Ende
    assert len(event["samples"]) <= 13
