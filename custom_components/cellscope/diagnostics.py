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
            "filtered_spikes": entry.runtime_data.spike_filter.filtered_count,
            "last_filtered_spike": entry.runtime_data.spike_filter.last_filtered,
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
        "measurements": {
            "resistance_mohm": data.resistance_mohm,
            "resistance_count": data.resistance_count,
            "last_resistance": data.last_resistance,
            "self_discharge_mv_day": data.self_discharge_mv_day,
            "rest_phase_count": data.rest_phase_count,
            "balancing_need": data.balancing_need,
            "balancing": data.balancing.as_dict() if data.balancing else None,
        },
        "capacity": {
            "rated_ah": data.rated_ah,
            "soh_percent": data.capacity.soh_percent() if data.capacity else None,
            "tracker": data.capacity.as_dict() if data.capacity else None,
            "soc_error_pct": data.soc_error_pct,
            "soh_forecast": data.soh_forecast.isoformat() if data.soh_forecast else None,
            "test_armed": data.test_armed,
            "test_blocked_by": data.test_conditions.reasons if data.test_conditions else None,
        },
        "anomaly": {
            "state": data.anomaly.state if data.anomaly else None,
            "observations": data.anomaly.observations if data.anomaly else None,
            "anomalies": [a.as_dict() for a in data.anomaly.anomalies] if data.anomaly else [],
        },
        "ai": {
            "ai_task_entity": entry.runtime_data.ai_entity,
            "auto": entry.runtime_data.ai_auto,
            "last_error": entry.runtime_data.ai_last_error,
            "diagnosis": entry.runtime_data.diagnosis,
        },
        # Ohne Messreihen, damit die Datei klein bleibt
        "last_events": [
            {k: v for k, v in event.items() if k != "samples"} for event in data.events[-10:]
        ],
    }
