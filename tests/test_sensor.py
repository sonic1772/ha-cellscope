"""Tests für Setup, Sensoren, Speicher und Diagnose."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from .conftest import make_entry, set_cells


async def _setup(hass: HomeAssistant, prefix: str, cells: int):
    entry = make_entry(prefix, cells)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _update(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, prefix: str, volts, current
) -> None:
    set_cells(hass, prefix, volts, current)
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_entities_scale_with_cell_count(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """Pro Akku entstehen so viele Zell-Sensoren wie konfiguriert."""
    set_cells(hass, "big", [3.3] * 16, 0)
    set_cells(hass, "small", [3.3] * 4, 0)
    big = await _setup(hass, "big", 16)
    small = await _setup(hass, "small", 4)

    def cell_sensors(entry_id: str) -> int:
        return sum(
            1
            for e in er.async_entries_for_config_entry(entity_registry, entry_id)
            if e.unique_id.endswith("_deviation")
        )

    assert cell_sensors(big.entry_id) == 16
    assert cell_sensors(small.entry_id) == 4
    assert hass.states.get("sensor.small_cell_4_deviation") is not None
    assert hass.states.get("sensor.small_cell_5_deviation") is None


async def test_live_values_and_event(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hass_client: ClientSessionGenerator
) -> None:
    """Live-Werte, ein Ladeereignis und die Diagnose für einen 4S-Akku."""
    set_cells(hass, "camper", [3.30, 3.32, 3.31, 3.29], 0)
    entry = await _setup(hass, "camper", 4)
    recorded = async_capture_events(hass, "cellscope_event_recorded")
    assert hass.states.get("binary_sensor.camper_cell_problem").state == "unknown"
    assert hass.states.get("sensor.camper_cell_2_status").state == "unknown"

    assert hass.states.get("sensor.camper_cell_spread").state == "30.0"
    assert hass.states.get("sensor.camper_highest_cell").state == "2"
    assert hass.states.get("sensor.camper_lowest_cell").state == "4"
    assert hass.states.get("sensor.camper_detection_state").state == "idle"

    await _update(hass, freezer, "camper", [3.35, 3.46, 3.36, 3.34], 20)
    assert hass.states.get("sensor.camper_detection_state").state == "upper_knee"
    await _update(hass, freezer, "camper", [3.33, 3.34, 3.33, 3.33], -3)

    assert hass.states.get("sensor.camper_detection_state").state == "idle"
    assert hass.states.get("sensor.camper_stored_events").state == "1"
    assert hass.states.get("sensor.camper_leading_cell_at_top").state == "2"
    assert hass.states.get("sensor.camper_last_charge_event").state not in ("unknown", None)

    # Zellranking: Zelle 2 lag 82,5 mV über dem Mittel, Gegenstück unten fehlt noch
    assert hass.states.get("sensor.camper_cell_2_status").state == "conspicuous"
    assert hass.states.get("sensor.camper_cell_2_cause").state == "undetermined"
    assert hass.states.get("sensor.camper_cell_1_status").state == "ok"
    assert hass.states.get("sensor.camper_most_conspicuous_cell").state == "2"
    # 120 mV Abweichung am oberen Knie, Schwelle 15 mV: dringend
    assert hass.states.get("sensor.camper_balancing_need").state == "urgent"
    problem = hass.states.get("binary_sensor.camper_cell_problem")
    assert problem.state == "on"
    assert problem.attributes["conspicuous_cells"] == [2]
    issue_id = f"conspicuous_cell_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue("cellscope", issue_id) is not None

    assert len(recorded) == 1
    assert recorded[0].data["type"] == "upper_knee"
    assert recorded[0].data["first_cell"] == 2
    assert recorded[0].data["most_conspicuous_cell"] == 2
    assert recorded[0].data["name"] == "camper"

    diag = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert diag["snapshot"]["event_count"] == 1
    assert "samples" not in diag["last_events"][0]

    # Ereignisse überleben ein Neuladen
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.camper_stored_events").state == "1"
    assert hass.states.get("binary_sensor.camper_cell_problem").state == "on"

    # Akku entfernen räumt den Reparatur-Eintrag auf
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue("cellscope", issue_id) is None


async def test_rank_sensors_disabled_by_default(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """Detail-Sensoren pro Zelle sind standardmäßig deaktiviert."""
    set_cells(hass, "akku1", [3.3] * 16, 0)
    await _setup(hass, "akku1", 16)
    entry = entity_registry.async_get("sensor.akku1_cell_3_rank_top")
    assert entry is not None
    assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert hass.states.get("sensor.akku1_cell_3_status") is not None


async def test_unavailable_source(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Fehlt eine Zelle, werden Akku-Werte unbekannt statt falsch."""
    set_cells(hass, "akku1", [3.3] * 16, 0)
    await _setup(hass, "akku1", 16)
    hass.states.async_set("sensor.akku1_cell_3", "unavailable")
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.akku1_cell_spread").state == "unknown"
    assert hass.states.get("sensor.akku1_detection_state").state == "no_data"


async def test_millivolt_units(hass: HomeAssistant) -> None:
    """Zellspannungen in mV werden umgerechnet."""
    for i in range(1, 5):
        hass.states.async_set(
            f"sensor.mv_cell_{i}", "3300" if i != 1 else "3350", {"unit_of_measurement": "mV"}
        )
    hass.states.async_set("sensor.mv_current", "0", {"unit_of_measurement": "A"})
    await _setup(hass, "mv", 4)
    assert hass.states.get("sensor.mv_cell_spread").state == "50.0"


async def test_unload(hass: HomeAssistant) -> None:
    """Entladen funktioniert."""
    set_cells(hass, "akku1", [3.3] * 16, 0)
    entry = await _setup(hass, "akku1", 16)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_remove_deletes_store(hass: HomeAssistant, hass_storage: dict) -> None:
    """Beim Löschen eines Akkus verschwindet sein Speicher."""
    set_cells(hass, "akku1", [3.3] * 16, 0)
    entry = await _setup(hass, "akku1", 16)
    key = f"cellscope.{entry.entry_id}"
    hass_storage[key] = {"version": 1, "data": {"events": []}}
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage


async def test_resistance_balancing_and_persistence(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Laststufe ergibt Innenwiderstand, Balancer-Zeit wird verbucht, beides bleibt gespeichert."""
    r = [0.4, 0.6, 0.8, 1.0]
    hass.states.async_set("binary_sensor.bal", "off")
    set_cells(hass, "ir", [3.3] * 4, 1.0)
    # 105 Ah * 0,15 C = 15,75 A Mindest-Laststufe
    entry = make_entry("ir", 4, balancer="binary_sensor.bal")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.ir_cell_1_internal_resistance").state == "unknown"
    assert hass.states.get("sensor.ir_balancing_need").state == "unknown"

    for sec in range(5, 200, 5):
        current = 1.0 if sec < 75 else -30.0
        set_cells(hass, "ir", [3.3 + current * x / 1000 for x in r], current)
        hass.states.async_set("binary_sensor.bal", "on" if 30 <= sec < 150 else "off")
        freezer.tick(timedelta(seconds=5))
        # Direkt auffrischen, damit jeder Schritt genau einen Messpunkt ergibt
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    assert float(hass.states.get("sensor.ir_cell_1_internal_resistance").state) == pytest.approx(
        0.4, abs=0.02
    )
    assert float(hass.states.get("sensor.ir_cell_4_internal_resistance").state) == pytest.approx(
        1.0, abs=0.02
    )
    assert float(hass.states.get("sensor.ir_pack_internal_resistance").state) == pytest.approx(
        2.8, abs=0.05
    )
    assert hass.states.get("sensor.ir_internal_resistance_measurements").state == "1"
    assert hass.states.get("sensor.ir_balancing_phases").state == "1"
    assert float(hass.states.get("sensor.ir_balancing_time").state) > 0

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.ir_internal_resistance_measurements").state == "1"
    assert hass.states.get("sensor.ir_balancing_phases").state == "1"


async def test_balancer_sensors_only_with_balancer(hass: HomeAssistant) -> None:
    """Ohne Balancer-Entität gibt es keine Balancing-Zeit, wohl aber den Bedarf."""
    set_cells(hass, "akku1", [3.3] * 16, 0)
    await _setup(hass, "akku1", 16)
    assert hass.states.get("sensor.akku1_balancing_time") is None
    assert hass.states.get("sensor.akku1_balancing_need") is not None
