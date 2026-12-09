"""Tests für den Einrichtungsdialog."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.cellscope.const import (
    CONF_ANALYSIS_WINDOW,
    CONF_CAPACITY_AH,
    CONF_CELL_COUNT,
    CONF_CELL_ENTITIES,
    CONF_CHEMISTRY,
    CONF_CURRENT_ENTITY,
    CONF_DEVIATION_THRESHOLD_MV,
    CONF_INVERT_CURRENT,
    CONF_LOWER_KNEE_V,
    CONF_MIN_LOAD_STEP_C,
    CONF_REST_CURRENT_A,
    CONF_UPPER_KNEE_V,
    DOMAIN,
)

from .conftest import cell_ids, make_entry, set_cells


async def _start(
    hass: HomeAssistant, name: str, cells: int, capacity: float, chem: str = "lifepo4"
):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": name, CONF_CHEMISTRY: chem, CONF_CELL_COUNT: cells, CONF_CAPACITY_AH: capacity},
    )
    assert result["step_id"] == "entities"
    return result


async def test_full_flow_two_batteries_different_sizes(hass: HomeAssistant) -> None:
    """Zwei Akkus unterschiedlicher Größe lassen sich nebeneinander einrichten."""
    set_cells(hass, "big", [3.3] * 16, 0)
    set_cells(hass, "small", [3.3] * 4, 0)

    result = await _start(hass, "Garage", 16, 105)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CELL_ENTITIES: cell_ids("big", 16), CONF_CURRENT_ENTITY: "sensor.big_current"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_CELL_COUNT] == 16
    assert result["data"][CONF_CAPACITY_AH] == 105.0
    assert result["options"][CONF_UPPER_KNEE_V] == 3.40

    result = await _start(hass, "Camper", 4, 280, chem="nmc")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CELL_ENTITIES: cell_ids("small", 4), CONF_CURRENT_ENTITY: "sensor.small_current"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_UPPER_KNEE_V] == 4.05
    assert len(hass.config_entries.async_entries(DOMAIN)) == 2


async def test_cell_count_mismatch(hass: HomeAssistant) -> None:
    """Falsche Anzahl an Zellen wird abgelehnt, danach klappt es."""
    set_cells(hass, "big", [3.3] * 16, 0)
    result = await _start(hass, "Garage", 16, 105)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CELL_ENTITIES: cell_ids("big", 15), CONF_CURRENT_ENTITY: "sensor.big_current"},
    )
    assert result["errors"] == {CONF_CELL_ENTITIES: "cell_count_mismatch"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CELL_ENTITIES: cell_ids("big", 16), CONF_CURRENT_ENTITY: "sensor.big_current"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_duplicate_and_missing_entities(hass: HomeAssistant) -> None:
    """Doppelte Zellen und fehlende Entitäten werden gemeldet."""
    set_cells(hass, "big", [3.3] * 4, 0)
    result = await _start(hass, "A", 4, 50)
    ids = cell_ids("big", 4)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CELL_ENTITIES: [ids[0], *ids[:3]], CONF_CURRENT_ENTITY: "sensor.big_current"},
    )
    assert result["errors"] == {CONF_CELL_ENTITIES: "duplicate_cells"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CELL_ENTITIES: ids, CONF_CURRENT_ENTITY: "sensor.missing_current"},
    )
    assert result["errors"] == {CONF_CURRENT_ENTITY: "entity_not_found"}


async def test_same_battery_twice_aborts(hass: HomeAssistant) -> None:
    """Derselbe Akku (gleicher Stromsensor) wird nicht doppelt angelegt."""
    set_cells(hass, "akku1", [3.3] * 16, 0)
    make_entry().add_to_hass(hass)
    result = await _start(hass, "Nochmal", 16, 105)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CELL_ENTITIES: cell_ids("akku1", 16), CONF_CURRENT_ENTITY: "sensor.akku1_current"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow(hass: HomeAssistant) -> None:
    """Schwellen lassen sich ändern, unteres Knie muss unter dem oberen liegen."""
    set_cells(hass, "akku1", [3.3] * 16, 0)
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["description_placeholders"] == {"standby_suggestion": "–"}
    new = {
        CONF_UPPER_KNEE_V: 3.10,
        CONF_LOWER_KNEE_V: 3.20,
        CONF_REST_CURRENT_A: 1.0,
        CONF_MIN_LOAD_STEP_C: 0.2,
        CONF_INVERT_CURRENT: True,
        CONF_ANALYSIS_WINDOW: 8.0,
        CONF_DEVIATION_THRESHOLD_MV: 20,
        "test_season_start_month": 10.0,
        "test_season_end_month": 3,
        "full_charge_interval_days": 21.0,
        "ai_task_entity": "ai_task.ollama",
        "ai_auto": False,
        "standby_current_a": 0.35,
    }
    result = await hass.config_entries.options.async_configure(result["flow_id"], new)
    assert result["errors"] == {"base": "knee_order"}
    new[CONF_UPPER_KNEE_V] = 3.45
    result = await hass.config_entries.options.async_configure(result["flow_id"], new)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_UPPER_KNEE_V] == 3.45
    assert entry.runtime_data.invert_current is True
    assert entry.options[CONF_ANALYSIS_WINDOW] == 8
    assert entry.runtime_data.threshold_mv == 20.0
    assert entry.runtime_data.season == (10, 3)
    assert entry.runtime_data.full_charge_interval_days == 21
    assert entry.runtime_data.ai_entity == "ai_task.ollama"
    assert entry.runtime_data.ai_auto is False
    assert entry.runtime_data.standby_current_a == 0.35


async def test_reconfigure_changes_size(hass: HomeAssistant) -> None:
    """Zellanzahl und Kapazität lassen sich nachträglich ändern."""
    set_cells(hass, "akku1", [3.3] * 16, 0)
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_CELL_COUNT: 8,
            CONF_CAPACITY_AH: 200,
            CONF_CELL_ENTITIES: cell_ids("akku1", 8),
            CONF_CURRENT_ENTITY: "sensor.akku1_current",
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data[CONF_CELL_COUNT] == 8
    assert entry.data[CONF_CAPACITY_AH] == 200.0


async def test_entities_prefilled_from_serialbattery(hass: HomeAssistant) -> None:
    """Der Dialog schlägt serialbattery-Sensoren vor, auch wenn ESPHome-Sensoren existieren."""
    attrs_v = {"unit_of_measurement": "V", "device_class": "voltage"}
    for i in range(1, 17):
        hass.states.async_set(f"sensor.garage_akku_cell_voltage_{i}", "3.3", attrs_v)
        hass.states.async_set(f"sensor.serialbattery_daly_spannung_zelle_{i}", "3.3", attrs_v)
    attrs_a = {"unit_of_measurement": "A", "device_class": "current"}
    hass.states.async_set("sensor.serialbattery_daly_maximal_zulassiger_ladestrom", "40", attrs_a)
    hass.states.async_set("sensor.serialbattery_daly_dc_bus_stromstarke", "0", attrs_a)
    hass.states.async_set("sensor.garage_akku_current", "0", attrs_a)
    hass.states.async_set("sensor.serialbattery_daly_ladestand", "90", {"device_class": "battery"})
    hass.states.async_set(
        "sensor.serialbattery_daly_temperatur", "8", {"device_class": "temperature"}
    )

    result = await _start(hass, "Garage", 16, 105)
    defaults = {
        str(key): (key.default() if callable(key.default) else key.description)
        for key in result["data_schema"].schema
    }
    assert defaults[CONF_CELL_ENTITIES][0] == "sensor.serialbattery_daly_spannung_zelle_1"
    assert defaults[CONF_CELL_ENTITIES][15] == "sensor.serialbattery_daly_spannung_zelle_16"
    assert defaults[CONF_CURRENT_ENTITY] == "sensor.serialbattery_daly_dc_bus_stromstarke"
    assert defaults["soc_entity"] == {"suggested_value": "sensor.serialbattery_daly_ladestand"}
    assert defaults["temperature_entities"] == {
        "suggested_value": ["sensor.serialbattery_daly_temperatur"]
    }


async def test_no_prefill_when_cell_count_differs(hass: HomeAssistant) -> None:
    """Passt keine Gruppe zur Zellanzahl, bleibt das Formular leer."""
    set_cells(hass, "big", [3.3] * 16, 0)
    result = await _start(hass, "Klein", 8, 50)
    defaults = {
        str(key): key.default() for key in result["data_schema"].schema if callable(key.default)
    }
    assert defaults.get(CONF_CELL_ENTITIES) == []
