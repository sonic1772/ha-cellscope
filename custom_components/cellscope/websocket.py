"""WebSocket-Befehle für die Seitenleisten-Seite.

Die Seite liest nur. Sie bekommt alle Werte eines Akkus in einer Antwort,
damit sie keine einzelnen Entitäten zusammensuchen muss.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import CONF_CAPACITY_AH, CONF_CHEMISTRY, DOMAIN, EventType
from .coordinator import CellScopeConfigEntry, CellScopeCoordinator

HEATMAP_EVENTS = 10
MAX_EVENTS = 50
MAX_HISTORY = 200


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Meldet die Befehle einmalig an."""
    websocket_api.async_register_command(hass, ws_batteries)
    websocket_api.async_register_command(hass, ws_battery)


def _loaded_entries(hass: HomeAssistant) -> list[CellScopeConfigEntry]:
    return [
        e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED
    ]


def _source(hass: HomeAssistant, coordinator: CellScopeCoordinator) -> str | None:
    """Integration, aus der die Zellspannungen kommen, z. B. mqtt oder esphome."""
    entry = er.async_get(hass).async_get(coordinator.cell_entities[0])
    return entry.platform if entry else None


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/batteries"})
@callback
def ws_batteries(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Liste aller eingerichteten Akkus für die Auswahl oben auf der Seite."""
    connection.send_result(
        msg["id"],
        {
            "batteries": [
                {
                    "entry_id": entry.entry_id,
                    "title": entry.title,
                    "cell_count": entry.runtime_data.cell_count,
                    "capacity_ah": entry.data[CONF_CAPACITY_AH],
                    "chemistry": entry.data.get(CONF_CHEMISTRY),
                    "source": _source(hass, entry.runtime_data),
                }
                for entry in _loaded_entries(hass)
            ]
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/battery", vol.Required("entry_id"): str}
)
@callback
def ws_battery(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Alle Werte eines Akkus für die Seite."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Battery not found")
        return
    connection.send_result(msg["id"], battery_payload(entry))


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def battery_payload(entry: CellScopeConfigEntry) -> dict[str, Any]:
    """Baut die Antwort für einen Akku aus dem aktuellen Stand des Coordinators."""
    coordinator = entry.runtime_data
    data = coordinator.data
    now = dt_util.utcnow()
    analysis = {c.cell: c for c in data.analysis.cells}
    upper = [e for e in coordinator.events if e["type"] == EventType.UPPER_KNEE.value]
    capacity = data.capacity
    measurements = capacity.measurements if capacity else []
    worst = data.analysis.most_conspicuous
    full = data.full_charge

    cells = []
    for n in range(1, coordinator.cell_count + 1):
        result = analysis.get(n)
        cells.append(
            {
                "n": n,
                "v": data.cells_v[n - 1] if len(data.cells_v) >= n else None,
                "deviation_mv": data.deviation_mv(n) if len(data.cells_v) >= n else None,
                "status": result.status if result and result.status else None,
                "cause": result.cause if result and result.cause else None,
                "rank_top": result.rank_top if result else None,
                "rank_bottom": result.rank_bottom if result else None,
                "lead_top_mv": result.lead_top_mv if result else None,
                "lag_bottom_mv": result.lag_bottom_mv if result else None,
                "resistance_mohm": _at(data.resistance_mohm, n),
                "resistance_trend": _at(data.resistance_trend, n),
                "self_discharge_mv_day": _at(data.self_discharge_mv_day, n),
            }
        )

    return {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "cell_count": coordinator.cell_count,
        "capacity_ah": coordinator.rated_ah,
        "chemistry": entry.data.get(CONF_CHEMISTRY),
        "threshold_mv": coordinator.threshold_mv,
        "updated": now.isoformat(),
        "now": {
            "current_a": data.current_a,
            "spread_mv": data.spread_mv,
            "min_v": min(data.valid_cells) if data.complete else None,
            "max_v": max(data.valid_cells) if data.complete else None,
            "detector_state": data.detector_state,
        },
        "kpi": {
            "soh_percent": capacity.soh_percent() if capacity else None,
            "soh_time": measurements[-1]["end"] if measurements else None,
            "capacity_measurements": len(measurements),
            "pack_resistance_mohm": data.pack_resistance_mohm,
            "resistance_measurements": data.resistance_count,
            "balancing_need": data.balancing_need,
            "last_upper_spread_mv": upper[-1]["peak_spread_mv"] if upper else None,
            "most_conspicuous_cell": worst.cell if worst else None,
            "most_conspicuous_cause": worst.cause if worst and worst.cause else None,
            "soh_80_forecast": _iso(data.soh_forecast),
            "soc_error_pct": data.soc_error_pct,
            "upper_events_used": data.analysis.upper_events_used,
            "lower_events_used": data.analysis.lower_events_used,
        },
        "full_charge": {
            "recommended": full.recommended,
            "reasons": full.reasons,
            "blocked_by": full.blocked_by,
            "last_full": _iso(full.last_full),
            "due": _iso(full.due),
            "days_since_full": full.days_since_full(now),
        }
        if full
        else None,
        "cells": cells,
        "heatmap": [
            {"time": e["end"], "deviation_mv": e["peak_deviation_mv"]}
            for e in reversed(upper[-HEATMAP_EVENTS:])
            if len(e.get("peak_deviation_mv", [])) == coordinator.cell_count
        ],
        "history": {
            "resistance": [
                {"time": r["time"], "pack_mohm": round(sum(r["r_mohm"]), 2)}
                for r in coordinator.resistance_records[-MAX_HISTORY:]
                if r.get("r_mohm") and all(v is not None for v in r["r_mohm"])
            ],
            "soh": [{"time": m["end"], "soh_percent": m["soh_percent"]} for m in measurements],
            "spread": [
                {"time": e["end"], "spread_mv": e["peak_spread_mv"]} for e in upper[-MAX_HISTORY:]
            ],
        },
        "events": _events(coordinator, measurements),
    }


def _at(values: list[Any], n: int) -> Any:
    return values[n - 1] if len(values) >= n else None


def _events(
    coordinator: CellScopeCoordinator, measurements: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Lade-/Entladeereignisse, Laststufen und Kapazitätsmessungen, neueste zuerst."""
    items: list[dict[str, Any]] = [
        {
            "time": e["end"],
            "type": e["type"],
            "first_cell": e.get("first_cell"),
            "spread_mv": e.get("peak_spread_mv"),
            "soc_jump_pct": e.get("soc_jump_pct"),
        }
        for e in coordinator.events[-MAX_EVENTS:]
    ]
    items += [
        {"time": r["time"], "type": "load_step", "delta_i": r.get("delta_i")}
        for r in coordinator.resistance_records[-MAX_EVENTS:]
    ]
    items += [
        {
            "time": m["end"],
            "type": "capacity",
            "capacity_ah": m["capacity_ah"],
            "soh_percent": m["soh_percent"],
            "test": m.get("test", False),
        }
        for m in measurements[-MAX_EVENTS:]
    ]
    items.sort(key=lambda i: i["time"], reverse=True)
    return items[:MAX_EVENTS]
