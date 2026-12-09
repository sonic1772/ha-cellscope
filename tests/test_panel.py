"""Tests für die Seitenleisten-Seite und ihre WebSocket-Befehle."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components import frontend
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.typing import (
    ClientSessionGenerator,
    WebSocketGenerator,
)

from custom_components.cellscope.const import PANEL_URL_PATH, STATIC_URL

from .conftest import make_entry, set_cells


async def _setup(hass: HomeAssistant, prefix: str = "akku1", cells: int = 4):
    set_cells(hass, prefix, [3.30, 3.31, 3.30, 3.29][:cells], -5.0)
    entry = make_entry(prefix, cells)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_panel_registered_once_and_removed_with_last_entry(hass: HomeAssistant) -> None:
    """Eine Seite für alle Akkus; sie verschwindet mit dem letzten Akku."""
    first = await _setup(hass, "akku1")
    second = await _setup(hass, "akku2")
    panels = hass.data[frontend.DATA_PANELS]
    assert panels[PANEL_URL_PATH].config["_panel_custom"]["name"] == "cellscope-panel"
    assert "module_url" in panels[PANEL_URL_PATH].config["_panel_custom"]

    await hass.config_entries.async_unload(first.entry_id)
    assert PANEL_URL_PATH in hass.data[frontend.DATA_PANELS]
    await hass.config_entries.async_unload(second.entry_id)
    assert PANEL_URL_PATH not in hass.data[frontend.DATA_PANELS]

    # Neu laden meldet die Seite wieder an
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    assert PANEL_URL_PATH in hass.data[frontend.DATA_PANELS]


async def test_static_file_served(hass: HomeAssistant, hass_client: ClientSessionGenerator) -> None:
    """Die Seite wird als JavaScript-Modul ausgeliefert."""
    await _setup(hass)
    client = await hass_client()
    response = await client.get(f"{STATIC_URL}/cellscope-panel.js")
    assert response.status == 200
    assert "customElements.define" in await response.text()


async def test_ws_batteries_and_battery(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """Liste aller Akkus und Daten eines Akkus mit Ereignissen und Verläufen."""
    entry = await _setup(hass, "akku1", 4)
    coordinator = entry.runtime_data
    now = dt_util.utcnow()
    full = now - timedelta(days=2)
    coordinator.events.extend(
        [
            {
                "type": "upper_knee",
                "start": (full - timedelta(hours=1)).isoformat(),
                "end": full.isoformat(),
                "first_cell": 2,
                "ranking": [2, 1, 3, 4],
                "peak_spread_mv": 40.0,
                "peak_deviation_mv": [5.0, 30.0, -10.0, -25.0],
                "soc_jump_pct": 6.0,
            },
            {
                "type": "lower_knee",
                "start": now.isoformat(),
                "end": now.isoformat(),
                "first_cell": 4,
                "ranking": [4, 3, 1, 2],
                "peak_spread_mv": 30.0,
                "peak_deviation_mv": [0.0, 5.0, -5.0, -20.0],
            },
        ]
    )
    coordinator.resistance_records.extend(
        [
            {
                "time": (now - timedelta(days=40)).isoformat(),
                "delta_i": -20.0,
                "r_mohm": [0.5, 0.5, 0.5, 0.5],
            },
            {
                "time": (now - timedelta(days=1)).isoformat(),
                "delta_i": 25.0,
                "r_mohm": [0.6, 0.5, 0.5, None],
            },
        ]
    )
    coordinator.capacity.measurements.append(
        {
            "start": full.isoformat(),
            "end": now.isoformat(),
            "capacity_ah": 100.0,
            "soh_percent": 95.2,
            "charged_between_ah": 0.0,
            "test": True,
        }
    )
    coordinator._reanalyze()
    await coordinator.async_refresh()

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "cellscope/batteries"})
    result = (await client.receive_json())["result"]
    assert result["batteries"] == [
        {
            "entry_id": entry.entry_id,
            "title": "akku1",
            "cell_count": 4,
            "capacity_ah": 105.0,
            "chemistry": "lifepo4",
            "source": None,
        }
    ]

    await client.send_json_auto_id({"type": "cellscope/battery", "entry_id": entry.entry_id})
    data = (await client.receive_json())["result"]
    assert data["cell_count"] == 4
    assert data["now"]["spread_mv"] == 20.0
    assert data["kpi"]["soh_percent"] == 95.2
    assert data["kpi"]["balancing_need"] == "recommended"
    assert data["kpi"]["last_upper_spread_mv"] == 40.0
    assert data["full_charge"]["recommended"] is True
    assert data["full_charge"]["reasons"] == ["balancing"]
    cell1 = data["cells"][0]
    assert cell1["resistance_trend"] == "up"
    assert data["cells"][1]["status"] in ("watch", "conspicuous")
    assert data["heatmap"] == [
        {"time": full.isoformat(), "deviation_mv": [5.0, 30.0, -10.0, -25.0]}
    ]
    # Nur die vollständige Messung ergibt einen Packwert
    assert data["history"]["resistance"] == [
        {"time": (now - timedelta(days=40)).isoformat(), "pack_mohm": 2.0}
    ]
    assert [e["type"] for e in data["events"]] == [
        "lower_knee",
        "capacity",
        "load_step",
        "upper_knee",
        "load_step",
    ]


async def test_ws_battery_not_found(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """Unbekannter Akku ergibt einen Fehler."""
    await _setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "cellscope/battery", "entry_id": "nope"})
    response = await client.receive_json()
    assert not response["success"]
    assert response["error"]["code"] == "not_found"
