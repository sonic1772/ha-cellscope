"""Tests für die lokale Anomalie-Erkennung."""

from __future__ import annotations

import logging

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_capture_events
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.cellscope.anomaly import (
    MIN_BASELINE,
    RECENT_COUNT,
    detect_anomalies,
)
from custom_components.cellscope.const import EVENT_ANOMALY

from .conftest import make_entry, set_cells

NEEDED = MIN_BASELINE + RECENT_COUNT


def _upper(values: list[float]) -> dict:
    return {"type": "upper_knee", "peak_deviation_mv": values}


def _normal_events(count: int) -> list[dict]:
    # Leichte Streuung, Zelle 2 liegt immer etwas vorn: das ist ihr Normalzustand
    return [_upper([1.0 + (i % 3), 12.0 + (i % 2), -3.0, -10.0]) for i in range(count)]


def test_learning_until_enough_full_charges() -> None:
    """Zu wenige Vollladungen: lernt noch, meldet nichts."""
    result = detect_anomalies(_normal_events(NEEDED - 1), [], [], 4)
    assert result.state == "learning"
    assert result.observations == NEEDED - 1
    assert 0 < result.progress_percent < 100
    assert result.anomalies == []


def test_normal_behaviour_is_not_an_anomaly() -> None:
    """Eine Zelle, die schon immer vorn liegt, ist für sich normal."""
    result = detect_anomalies(_normal_events(20), [], [], 4)
    assert result.state == "normal"
    assert result.progress_percent == 100
    assert result.cells == []


def test_change_in_lead_is_detected() -> None:
    """Zelle 1 läuft plötzlich deutlich vor, obwohl sie bisher unauffällig war."""
    events = _normal_events(12) + [_upper([20.0, 12.0, -3.0, -29.0])] * 3
    result = detect_anomalies(events, [], [], 4)
    assert result.state == "anomaly"
    found = {(a.cell, a.feature, a.direction) for a in result.anomalies}
    assert (1, "lead_top", "up") in found
    assert (4, "lead_top", "down") in found
    # sortiert nach Stärke
    assert abs(result.anomalies[0].z) >= abs(result.anomalies[-1].z)
    assert result.anomalies[0].as_dict()["direction"] in ("up", "down")


def test_resistance_relative_to_median_and_self_discharge() -> None:
    """Innenwiderstand zählt relativ zur Median-Zelle, Selbstentladung absolut."""
    resistance = [{"r_mohm": [0.5 * k, 0.5 * k, 0.5 * k, 0.5 * k]} for k in (1, 1.2, 0.9, 1.1) * 3]
    # Alle Zellen gemeinsam wärmer/kälter: keine Anomalie; danach Zelle 3 allein höher
    resistance += [{"r_mohm": [0.5, 0.5, 0.75, 0.5]}] * 3
    resistance += [{"r_mohm": [0.5, None, 0.5]}, {"r_mohm": [0, 0, 0, 0]}]  # ignoriert
    rest = [{"drift_mv_per_day": [0.0, 0.1, 0.0, -0.1]} for _ in range(10)]
    rest += [{"drift_mv_per_day": [0.0, 0.1, 0.0, -2.5]}] * 3
    result = detect_anomalies(_normal_events(NEEDED), resistance, rest, 4)
    found = {(a.cell, a.feature) for a in result.anomalies}
    assert found == {(3, "resistance"), (4, "self_discharge")}


def test_lower_knee_and_wrong_cell_count() -> None:
    """Unteres Knie wird eigens bewertet, Ereignisse mit falscher Zellanzahl zählen nicht."""
    lower = [{"type": "lower_knee", "peak_deviation_mv": [0.0, 0.0, -2.0, 2.0]}] * 9
    lower += [{"type": "lower_knee", "peak_deviation_mv": [0.0, 0.0, -30.0, 30.0]}] * 3
    events = [*_normal_events(NEEDED), *lower, _upper([1.0, 2.0])]
    result = detect_anomalies(events, [], [], 4)
    assert result.observations == NEEDED
    assert {(a.cell, a.feature) for a in result.anomalies} == {
        (3, "lag_bottom"),
        (4, "lag_bottom"),
    }


def _event(values: list[float]) -> dict:
    now = dt_util.utcnow().isoformat()
    ranking = sorted(range(1, 5), key=lambda c: -values[c - 1])
    return {
        "type": "upper_knee",
        "start": now,
        "end": now,
        "first_cell": ranking[0],
        "ranking": ranking,
        "peak_spread_mv": max(values) - min(values),
        "peak_deviation_mv": values,
    }


async def test_entities_event_and_payload(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """Sensoren zeigen Lernstand und Befund, neue Anomalien lösen ein Ereignis aus."""
    set_cells(hass, "akku1", [3.30, 3.31, 3.30, 3.29], -5.0)
    entry = make_entry("akku1", 4)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    captured = async_capture_events(hass, EVENT_ANOMALY)

    assert hass.states.get("sensor.akku1_anomaly_detection").state == "learning"
    assert hass.states.get("binary_sensor.akku1_anomaly").state == "unknown"

    for i in range(12):
        coordinator._add_event(_event([1.0 + (i % 3), 3.0, -2.0, -2.0 - (i % 3)]))
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.akku1_anomaly_detection").state == "normal"
    assert hass.states.get("binary_sensor.akku1_anomaly").state == "off"
    assert captured == []

    for _ in range(3):
        coordinator._add_event(_event([25.0, 3.0, -2.0, -26.0]))
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get("sensor.akku1_anomaly_detection")
    assert state.state == "anomaly"
    assert state.attributes["anomalous_cells"] == [1, 4]
    assert hass.states.get("binary_sensor.akku1_anomaly").state == "on"
    # Nur einmal pro neuer Anomalie gemeldet
    assert len(captured) >= 1
    assert sorted({c for e in captured for c in e.data["cells"]}) == [1, 4]
    count = len(captured)
    coordinator._add_event(_event([25.0, 3.0, -2.0, -26.0]))
    assert len(captured) == count

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "cellscope/battery", "entry_id": entry.entry_id})
    anomaly = (await client.receive_json())["result"]["anomaly"]
    assert anomaly["state"] == "anomaly"
    assert anomaly["needed"] == NEEDED
    assert {a["cell"] for a in anomaly["anomalies"]} == {1, 4}


async def test_logs_missing_sources_once(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """Fehlende Quellwerte werden einmal gemeldet, ihre Rückkehr ebenfalls."""
    set_cells(hass, "akku1", [3.30, 3.31, 3.30, 3.29], -5.0)
    entry = make_entry("akku1", 4)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    caplog.set_level(logging.INFO)

    hass.states.async_set("sensor.akku1_cell_2", "unavailable")
    await coordinator.async_refresh()
    await coordinator.async_refresh()
    assert caplog.text.count("fehlen") == 1

    set_cells(hass, "akku1", [3.30, 3.31, 3.30, 3.29], -5.0)
    await coordinator.async_refresh()
    await coordinator.async_refresh()
    assert caplog.text.count("wieder vollständig") == 1
