"""Diagnosedaten für CellScope."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import CellScopeConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: CellScopeConfigEntry
) -> dict[str, Any]:
    """Gibt Konfiguration, aktuellen Stand und die letzten Ereignisse aus."""
    data = entry.runtime_data.data
    return {
        "data": dict(entry.data),
        "options": dict(entry.options),
        "snapshot": {
            "cells_v": data.cells_v,
            "current_a": data.current_a,
            "detector_state": data.detector_state.value,
            "event_count": len(data.events),
        },
        # Ohne Messreihen, damit die Datei klein bleibt
        "last_events": [
            {k: v for k, v in event.items() if k != "samples"} for event in data.events[-10:]
        ],
    }
