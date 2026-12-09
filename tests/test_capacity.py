"""Tests für Ah-Zählung, SoH, Prognose und Testbedingungen."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.cellscope.capacity import (
    CapacityTracker,
    check_test_conditions,
    forecast_soh_date,
    soc_jump,
)

T0 = datetime(2026, 7, 1, 8, 0, tzinfo=UTC)


def _run(tracker: CapacityTracker, start: datetime, minutes: int, current: float, **kw) -> datetime:
    t = start
    for _ in range(minutes):
        tracker.integrate(t, current, **kw)
        t += timedelta(minutes=1)
    tracker.integrate(t, current, **kw)
    return t


@pytest.mark.parametrize("rated", [50.0, 105.0, 280.0])
def test_capacity_between_full_and_empty(rated: float) -> None:
    """Entladung mit 0,5 C über 1,8 h ergibt 90 % SoH, für jede Akkugröße."""
    tracker = CapacityTracker()
    tracker.mark_full(T0)
    end = _run(tracker, T0, 108, -rated / 2)
    result = tracker.mark_empty(end, rated)
    assert result is not None
    assert result["capacity_ah"] == pytest.approx(rated * 0.9, rel=0.01)
    assert result["soh_percent"] == pytest.approx(90.0, abs=0.5)
    assert tracker.soh_percent() == pytest.approx(90.0, abs=0.5)
    assert tracker.discharged_ah == pytest.approx(rated * 0.9, rel=0.01)
    assert tracker.equivalent_full_cycles(rated) == pytest.approx(0.9, abs=0.01)


def test_charge_in_between_is_netted() -> None:
    """Zwischenladung wird abgezogen und protokolliert."""
    tracker = CapacityTracker()
    tracker.mark_full(T0)
    t = _run(tracker, T0, 60, -50.0)
    t = _run(tracker, t, 30, 20.0)
    t = _run(tracker, t, 60, -50.0)
    result = tracker.mark_empty(t, 105.0, test=True)
    assert result["capacity_ah"] == pytest.approx(90.0, abs=0.5)
    assert result["charged_between_ah"] == pytest.approx(10.0, abs=0.5)
    assert result["test"] is True


def test_invalid_segments() -> None:
    """Ohne Vollpunkt, zu lang oder ohne Entladung gibt es keine Messung."""
    tracker = CapacityTracker()
    assert tracker.mark_empty(T0, 105) is None
    tracker.mark_full(T0)
    assert tracker.mark_empty(T0 + timedelta(days=8), 105) is None
    tracker.mark_full(T0)
    assert tracker.mark_empty(T0 + timedelta(hours=1), 105) is None


def test_gaps_are_not_integrated() -> None:
    """Lücken über 5 Minuten (z. B. Neustart) zählen nicht."""
    tracker = CapacityTracker()
    tracker.integrate(T0, -50.0)
    tracker.integrate(T0 + timedelta(hours=2), -50.0)
    assert tracker.discharged_ah == 0


def test_high_soc_and_cold_charge_time() -> None:
    """Zeit bei hohem Ladestand und Laden unter 5 °C werden gezählt."""
    tracker = CapacityTracker()
    _run(tracker, T0, 60, 10.0, soc=95.0, min_temp_c=2.0)
    assert tracker.high_soc_seconds == 3600
    assert tracker.cold_charge_seconds == 3600
    restored = CapacityTracker.from_dict(tracker.as_dict())
    assert restored.cold_charge_seconds == 3600
    assert CapacityTracker.from_dict(None).charged_ah == 0


def test_persistence_keeps_open_segment() -> None:
    """Ein offenes Segment übersteht einen Neustart."""
    tracker = CapacityTracker()
    tracker.mark_full(T0)
    restored = CapacityTracker.from_dict(tracker.as_dict())
    assert restored.segment_start == T0


def test_forecast() -> None:
    """Fällt der SoH um 1 % pro 30 Tage, liegt 80 % in 300 Tagen ab 90 %."""
    measurements = [
        {"end": (T0 + timedelta(days=30 * i)).isoformat(), "soh_percent": 100 - i}
        for i in range(11)
    ]
    forecast = forecast_soh_date(measurements)
    assert forecast is not None
    assert abs((forecast - (T0 + timedelta(days=600))).days) <= 1


def test_forecast_needs_trend_and_time() -> None:
    """Zu wenig Zeit, zu wenig Messungen oder steigender SoH: keine Prognose."""
    one = [{"end": T0.isoformat(), "soh_percent": 95}]
    assert forecast_soh_date(one) is None
    short = [*one, {"end": (T0 + timedelta(days=10)).isoformat(), "soh_percent": 94}]
    assert forecast_soh_date(short) is None
    rising = [*one, {"end": (T0 + timedelta(days=60)).isoformat(), "soh_percent": 96}]
    assert forecast_soh_date(rising) is None
    flat = [*one, {"end": (T0 + timedelta(days=60)).isoformat(), "soh_percent": 94.9999}]
    assert forecast_soh_date(flat) is None


def test_soc_jump() -> None:
    """Der größte Sprung nach oben ist der SoC-Fehler."""
    assert soc_jump([93.0, 94.0, 100.0]) == 6.0
    assert soc_jump([100.0]) is None
    assert soc_jump([]) is None


def test_test_conditions() -> None:
    """Jahreszeit, Temperatur und Vollladung werden geprüft."""
    summer = datetime(2026, 7, 1, 12, tzinfo=UTC)
    ok = check_test_conditions(summer, 4, 9, 20.0, 15.0, summer - timedelta(hours=3))
    assert ok.possible
    assert ok.reasons == []

    winter = datetime(2026, 12, 9, 12, tzinfo=UTC)
    bad = check_test_conditions(winter, 4, 9, 8.0, 15.0, None)
    assert not bad.possible
    assert bad.reasons == ["season", "temperature", "not_full"]

    # Ohne Temperaturfühler wird die Temperatur nicht geprüft
    no_temp = check_test_conditions(summer, 4, 9, None, 15.0, summer)
    assert no_temp.possible
    # Zeitraum über den Jahreswechsel
    assert check_test_conditions(winter, 10, 3, None, 15.0, winter).season_ok
    assert not check_test_conditions(summer, 10, 3, None, 15.0, summer).season_ok


def test_standby_counted_only_at_exactly_zero() -> None:
    """Der Ruhestrom wird nur verbucht, wenn der Sensor genau 0 A meldet."""
    tracker = CapacityTracker()
    tracker.mark_full(T0)
    t = _run(tracker, T0, 600, 0.0, standby_a=0.5)
    assert tracker.discharged_ah == pytest.approx(5.0)
    assert tracker.segment_net_ah == pytest.approx(5.0)
    _run(tracker, t, 60, -0.0, standby_a=0.5)
    assert tracker.discharged_ah == pytest.approx(5.5)
    # gemessener Strom bleibt unverändert
    _run(tracker, t + timedelta(hours=2), 60, -2.0, standby_a=0.5)
    assert tracker.discharged_ah == pytest.approx(7.5)
    # ohne Ruhestrom zählt 0 A nichts
    off = CapacityTracker()
    _run(off, T0, 600, 0.0)
    assert off.discharged_ah == 0.0


def test_standby_estimate_from_balance_between_full_charges() -> None:
    """Fehlende Ah zwischen zwei Vollladungen geteilt durch die Zeit bei 0 A."""
    tracker = CapacityTracker()
    tracker.mark_full(T0, 105.0)
    assert tracker.standby_suggestion() is None
    # 12 h nachts 0 A, dabei real 0,4 A Verbrauch = 4,8 Ah
    t = _run(tracker, T0, 720, 0.0)
    # tagsüber 10 Ah entladen, danach 15 Ah geladen (wieder voll)
    t = _run(tracker, t, 60, -10.0)
    t = _run(tracker, t, 60, 15.0 / 0.99 * (14.8 / 15.0))
    tracker.mark_full(t, 105.0)
    assert tracker.standby_suggestion() == pytest.approx(0.4, abs=0.01)
    assert tracker.standby_estimates[0]["zero_hours"] == 12.0
    # Bilanz beginnt neu
    assert tracker.cycle_zero_seconds == 0.0
    restored = CapacityTracker.from_dict(tracker.as_dict())
    assert restored.standby_suggestion() == tracker.standby_suggestion()
    assert restored.cycle_start == t


def test_standby_estimate_rejected_when_implausible() -> None:
    """Zu wenig Zeit bei 0 A, zu langer Zyklus oder unplausible Werte zählen nicht."""
    tracker = CapacityTracker()
    tracker.mark_full(T0, 105.0)
    t = _run(tracker, T0, 120, 0.0)
    tracker.mark_full(t, 105.0)  # nur 2 h bei 0 A
    t = _run(tracker, t, 720, 0.0)
    t = _run(tracker, t, 60, 10.0)  # plausibel, aber der Zyklus wird zu lang
    tracker.mark_full(t + timedelta(days=8), 105.0)  # Zyklus zu lang
    t = t + timedelta(days=8)
    t = _run(tracker, t, 720, 0.0)
    t = _run(tracker, t, 60, -5.0)  # mehr entladen als geladen: negativ
    tracker.mark_full(t, 105.0)
    t = _run(tracker, t, 720, 0.0)
    t = _run(tracker, t, 60, 100.0)  # 100 Ah / 12 h = 8,3 A > 0,05 C
    tracker.mark_full(t, 105.0)
    assert tracker.standby_estimates == []


def test_standby_keeps_last_estimates() -> None:
    """Nur die letzten fünf Schätzungen bleiben, Vorschlag ist ihr Median."""
    tracker = CapacityTracker()
    tracker.mark_full(T0)
    t = T0
    for amps in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7):
        t = _run(tracker, t, 600, 0.0)
        t = _run(tracker, t, 60, amps * 10 / 0.99)
        tracker.mark_full(t)
    assert len(tracker.standby_estimates) == 5
    assert tracker.standby_suggestion() == pytest.approx(0.5, abs=0.01)
