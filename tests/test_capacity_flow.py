"""Ende-zu-Ende: Vollladung, begleiteter Kapazitätstest, SoH."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import async_capture_events

from .conftest import make_entry, set_cells


async def _step(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    entry,
    minutes: float,
    volts,
    current,
    soc=None,
):
    set_cells(hass, "cap", volts, current)
    if soc is not None:
        hass.states.async_set("sensor.cap_soc", str(soc), {"device_class": "battery"})
    freezer.tick(timedelta(minutes=minutes))
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


@pytest.mark.freeze_time("2026-07-01 08:00:00+00:00")
async def test_capacity_test_end_to_end(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Test im Sommer: Vollladung, Start per Knopf, Entladung bis zum Knie, SoH."""
    await hass.config.async_set_time_zone("UTC")
    hass.states.async_set(
        "sensor.cap_temp", "22", {"device_class": "temperature", "unit_of_measurement": "°C"}
    )
    hass.states.async_set("sensor.cap_soc", "90", {"device_class": "battery"})
    set_cells(hass, "cap", [3.33] * 4, 0)
    entry = make_entry(
        "cap",
        4,
        capacity=100.0,
        soc_entity="sensor.cap_soc",
        temperature_entities=["sensor.cap_temp"],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    measured = async_capture_events(hass, "cellscope_capacity_measured")

    # Ohne Vollladung lässt sich der Test nicht starten
    assert hass.states.get("binary_sensor.cap_capacity_test_possible").state == "off"
    assert hass.states.get("binary_sensor.cap_capacity_test_possible").attributes["blocked_by"] == [
        "not_full"
    ]
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            "button", "press", {"entity_id": "button.cap_start_capacity_test"}, blocking=True
        )
    assert err.value.translation_key == "capacity_test_not_possible"

    # Vollladung: oberes Knie, BMS springt von 94 auf 100 %
    await _step(hass, freezer, entry, 1, [3.45, 3.42, 3.41, 3.41], 20, soc=94)
    await _step(hass, freezer, entry, 1, [3.50, 3.44, 3.43, 3.42], 5, soc=100)
    await _step(hass, freezer, entry, 1, [3.36, 3.35, 3.35, 3.35], -1, soc=100)
    assert hass.states.get("sensor.cap_soc_error_at_full_charge").state == "6.0"
    assert hass.states.get("binary_sensor.cap_capacity_test_possible").state == "on"

    await hass.services.async_call(
        "button", "press", {"entity_id": "button.cap_start_capacity_test"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get("sensor.cap_capacity_test").state == "armed"

    # Entladung mit 50 A über 108 Minuten (90 Ah), dann unteres Knie
    for _ in range(108):
        await _step(hass, freezer, entry, 1, [3.25] * 4, -50, soc=60)
    await _step(hass, freezer, entry, 1, [3.15, 3.05, 3.12, 3.14], -50, soc=10)

    assert len(measured) == 1
    assert measured[0].data["test"] is True
    assert measured[0].data["capacity_ah"] == pytest.approx(90, abs=1)
    assert float(hass.states.get("sensor.cap_state_of_health").state) == pytest.approx(90, abs=1)
    assert float(hass.states.get("sensor.cap_measured_capacity").state) == pytest.approx(90, abs=1)
    assert hass.states.get("sensor.cap_capacity_test").state == "idle"
    assert float(hass.states.get("sensor.cap_equivalent_full_cycles").state) == pytest.approx(
        0.9, abs=0.05
    )
    assert hass.states.get("sensor.cap_forecast_80_soh").state == "unknown"

    # Ergebnis bleibt nach Neuladen erhalten
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.cap_state_of_health").state) == pytest.approx(90, abs=1)


async def test_cancel_and_optional_sensors(hass: HomeAssistant) -> None:
    """Abbrechen setzt zurück; ohne SoC/Temperatur fehlen die zugehörigen Sensoren."""
    set_cells(hass, "akku1", [3.3] * 16, 0)
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.akku1_soc_error_at_full_charge") is None
    assert hass.states.get("sensor.akku1_charging_in_the_cold") is None
    entry.runtime_data.arm_capacity_test()
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.akku1_cancel_capacity_test"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get("sensor.akku1_capacity_test").state == "idle"
