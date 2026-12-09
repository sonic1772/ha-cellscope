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
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .const import CONF_CAPACITY_AH, CONF_CHEMISTRY, DOMAIN
from .coordinator import CellScopeConfigEntry, CellScopeCoordinator
from .payload import battery_payload


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Meldet die Befehle einmalig an."""
    websocket_api.async_register_command(hass, ws_batteries)
    websocket_api.async_register_command(hass, ws_battery)
    websocket_api.async_register_command(hass, ws_diagnose)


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
    if (entry := _get_entry(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], battery_payload(entry))


def _get_entry(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> CellScopeConfigEntry | None:
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Battery not found")
        return None
    return entry


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/diagnose", vol.Required("entry_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_diagnose(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Erstellt sofort eine KI-Diagnose. Nur für Admins, weil sie Kosten verursachen kann."""
    if (entry := _get_entry(hass, connection, msg)) is None:
        return
    try:
        diagnosis = await entry.runtime_data.async_create_diagnosis()
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "diagnosis_failed", str(err))
        return
    connection.send_result(msg["id"], diagnosis)
