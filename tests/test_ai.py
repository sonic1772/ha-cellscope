"""Tests für die KI-Diagnose über ai_task."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.cellscope.ai import (
    STRUCTURE,
    async_generate,
    build_instructions,
    parse_result,
)
from custom_components.cellscope.const import (
    CONF_AI_AUTO,
    CONF_AI_TASK_ENTITY,
    EVENT_AI_DIAGNOSIS,
)

from .conftest import make_entry, set_cells

GENERATE = "custom_components.cellscope.ai.async_generate"
ANSWER = {
    "summary": "Zelle 2 läuft oben vor, Ladestand verschoben.",
    "diagnosis": "Zelle 2 führt oben, fällt unten nicht zuerst ab.",
    "recommendation": "Balancing-Zeit verlängern.",
    "finding": True,
    "severity": "warning",
}


async def _setup(hass: HomeAssistant, ai: bool = True, auto: bool = True, loaded: bool = True):
    set_cells(hass, "akku1", [3.30, 3.31, 3.30, 3.29], -5.0)
    base = make_entry("akku1", 4)
    options = dict(base.options)
    if ai:
        options[CONF_AI_TASK_ENTITY] = "ai_task.test"
        options[CONF_AI_AUTO] = auto
    entry = MockConfigEntry(
        domain=base.domain, title=base.title, data=dict(base.data), options=options
    )
    entry.add_to_hass(hass)
    if loaded:
        hass.config.components.add("ai_task")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _upper_event(cell_count: int = 4) -> dict:
    now = dt_util.utcnow().isoformat()
    return {
        "type": "upper_knee",
        "start": now,
        "end": now,
        "first_cell": 2,
        "ranking": [2, 1, 3, 4][:cell_count],
        "peak_spread_mv": 40.0,
        "peak_deviation_mv": [5.0, 30.0, -10.0, -25.0][:cell_count],
    }


def test_parse_result_variants() -> None:
    """Strukturierte Antwort, reiner Text und unbrauchbare Antwort."""
    assert parse_result(ANSWER)["severity"] == "warning"
    loose = parse_result({"diagnosis": "x" * 300, "finding": "yes", "severity": "bad"})
    assert len(loose["summary"]) == 255
    assert loose["finding"] is None
    assert loose["severity"] is None
    assert loose["recommendation"] is None
    text = parse_result("Alles gut.\nKeine Auffälligkeiten.")
    assert text["summary"] == "Alles gut."
    assert text["diagnosis"] == "Alles gut.\nKeine Auffälligkeiten."
    with pytest.raises(TypeError):
        parse_result(42)


def test_instructions_follow_language() -> None:
    """Deutsch für deutsche Installationen, sonst Englisch, Daten als JSON."""
    assert build_instructions("de-DE", {"a": "ä"}).startswith("Du bist")
    assert build_instructions("fr", {"a": 1}).startswith("You are")
    assert build_instructions("de", {"a": "ä"}).endswith('{"a":"ä"}')
    assert set(STRUCTURE.schema) == {
        "summary",
        "diagnosis",
        "recommendation",
        "finding",
        "severity",
    }


async def test_off_without_entity(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """Ohne gewählte Entität gibt es weder Knopf noch Sensor, die Seite zeigt 'aus'."""
    entry = await _setup(hass, ai=False)
    ids = {e.unique_id for e in er.async_entries_for_config_entry(entity_registry, entry.entry_id)}
    assert not any(u.endswith("ai_diagnosis") for u in ids)
    with pytest.raises(HomeAssistantError) as err:
        await entry.runtime_data.async_create_diagnosis()
    assert err.value.translation_key == "ai_not_configured"
    # Ein Ereignis plant nichts
    entry.runtime_data._add_event(_upper_event())
    assert entry.runtime_data._ai_scheduled is None

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "cellscope/battery", "entry_id": entry.entry_id})
    data = (await client.receive_json())["result"]
    assert data["ai"]["configured"] is False


async def test_ai_task_not_loaded(hass: HomeAssistant) -> None:
    """Gewählte Entität, aber keine KI-Integration: verständlicher Fehler."""
    entry = await _setup(hass, loaded=False)
    with pytest.raises(HomeAssistantError) as err:
        await entry.runtime_data.async_create_diagnosis()
    assert err.value.translation_key == "ai_unavailable"


async def test_button_creates_diagnosis(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """Der Knopf erstellt eine Diagnose, Sensor und Seite zeigen sie, ein Ereignis folgt."""
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_AI_DIAGNOSIS)
    with patch(GENERATE, AsyncMock(return_value=ANSWER)) as gen:
        await hass.services.async_call(
            "button", "press", {"entity_id": "button.akku1_create_ai_diagnosis"}, blocking=True
        )
    kwargs = gen.call_args.kwargs
    assert kwargs["entity_id"] == "ai_task.test"
    assert '"cells_in_series":4' in kwargs["instructions"]
    await hass.async_block_till_done()

    state = hass.states.get("sensor.akku1_ai_diagnosis")
    assert state.state == ANSWER["summary"]
    assert state.attributes["recommendation"] == ANSWER["recommendation"]
    assert state.attributes["finding"] is True
    assert len(events) == 1
    assert events[0].data["severity"] == "warning"

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "cellscope/battery", "entry_id": entry.entry_id})
    ai = (await client.receive_json())["result"]["ai"]
    assert ai["configured"] is True
    assert ai["diagnosis"]["summary"] == ANSWER["summary"]
    assert ai["diagnosis"]["basis"]["upper_events"] == 0


async def test_failure_is_reported(hass: HomeAssistant, hass_ws_client: WebSocketGenerator) -> None:
    """Fehler des Modells landen als Fehler beim Aufrufer und im Sensor."""
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    with patch(GENERATE, AsyncMock(side_effect=HomeAssistantError("timeout"))):
        await client.send_json_auto_id({"type": "cellscope/diagnose", "entry_id": entry.entry_id})
        response = await client.receive_json()
    assert not response["success"]
    assert response["error"]["code"] == "diagnosis_failed"
    assert entry.runtime_data.ai_last_error == "timeout"
    assert entry.runtime_data.ai_running is False

    with patch(GENERATE, AsyncMock(return_value=ANSWER)):
        await client.send_json_auto_id({"type": "cellscope/diagnose", "entry_id": entry.entry_id})
        response = await client.receive_json()
    assert response["success"]
    assert entry.runtime_data.ai_last_error is None

    await client.send_json_auto_id({"type": "cellscope/diagnose", "entry_id": "nope"})
    assert (await client.receive_json())["error"]["code"] == "not_found"


async def test_running_blocks_second_call(hass: HomeAssistant) -> None:
    """Zwei Diagnosen gleichzeitig werden abgelehnt."""
    entry = await _setup(hass)
    entry.runtime_data.ai_running = True
    with pytest.raises(HomeAssistantError) as err:
        await entry.runtime_data.async_create_diagnosis()
    assert err.value.translation_key == "ai_running"


async def test_auto_diagnosis_after_event(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Nach einem Ereignis folgt eine Diagnose, höchstens einmal pro Stunde."""
    entry = await _setup(hass)
    coordinator = entry.runtime_data
    gen = AsyncMock(return_value=ANSWER)
    with patch(GENERATE, gen):
        coordinator._add_event(_upper_event())
        freezer.tick(timedelta(seconds=11))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert gen.call_count == 1

        # Zweites Ereignis innerhalb der Stunde: keine neue Diagnose
        coordinator._add_event(_upper_event())
        freezer.tick(timedelta(seconds=11))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert gen.call_count == 1

        # Nach einer Stunde wieder
        freezer.tick(timedelta(minutes=61))
        coordinator._add_event(_upper_event())
        freezer.tick(timedelta(seconds=11))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert gen.call_count == 2

    # Fehler bei der automatischen Diagnose werden nur protokolliert
    freezer.tick(timedelta(minutes=61))
    with patch(GENERATE, AsyncMock(side_effect=HomeAssistantError("down"))):
        coordinator._add_event(_upper_event())
        freezer.tick(timedelta(seconds=11))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert coordinator.ai_last_error == "down"


async def test_auto_off_and_pending_cancelled_on_unload(hass: HomeAssistant) -> None:
    """Mit 'automatisch' aus wird nichts geplant; Geplantes endet beim Entladen."""
    entry = await _setup(hass, auto=False)
    entry.runtime_data._add_event(_upper_event())
    assert entry.runtime_data._ai_scheduled is None

    coordinator = entry.runtime_data
    coordinator.ai_auto = True
    coordinator._add_event(_upper_event())
    assert coordinator._ai_scheduled is not None
    await hass.config_entries.async_unload(entry.entry_id)
    assert coordinator._ai_scheduled is None


async def test_diagnosis_survives_restart(hass: HomeAssistant) -> None:
    """Die letzte Diagnose liegt im eigenen Speicher."""
    entry = await _setup(hass)
    with patch(GENERATE, AsyncMock(return_value=ANSWER)):
        await entry.runtime_data.async_create_diagnosis()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.diagnosis["summary"] == ANSWER["summary"]


async def test_async_generate_calls_ai_task(hass: HomeAssistant) -> None:
    """Der Aufruf geht mit Struktur an ai_task und gibt nur die Daten zurück."""
    fake = SimpleNamespace(async_generate_data=AsyncMock(return_value=SimpleNamespace(data=ANSWER)))
    with patch.dict("sys.modules", {"homeassistant.components.ai_task": fake}):
        result = await async_generate(hass, task_name="t", entity_id="ai_task.x", instructions="i")
    assert result == ANSWER
    assert fake.async_generate_data.call_args.kwargs["structure"] is STRUCTURE
