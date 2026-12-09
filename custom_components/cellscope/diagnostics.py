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
        "analysis": {
            "upper_events_used": data.analysis.upper_events_used,
            "lower_events_used": data.analysis.lower_events_used,
            "cells": [
                {
                    "cell": c.cell,
                    "status": c.status,
                    "cause": c.cause,
                    "rank_top": c.rank_top,
                    "rank_bottom": c.rank_bottom,
                    "lead_top_mv": c.lead_top_mv,
                    "lag_bottom_mv": c.lag_bottom_mv,
                }
                for c in data.analysis.cells
            ],
        },
        # Ohne Messreihen, damit die Datei klein bleibt
        "last_events": [
            {k: v for k, v in event.items() if k != "samples"} for event in data.events[-10:]
        ],
    }
