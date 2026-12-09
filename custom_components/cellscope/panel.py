"""Seitenleisten-Seite „CellScope“.

Die Seite ist ein Web Component ohne Build-Schritt. Sie wird einmal für alle
Akkus angemeldet, sobald der erste Akku eingerichtet ist, und wieder
entfernt, wenn der letzte entladen wird.
"""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import DOMAIN, PANEL_COMPONENT, PANEL_ICON, PANEL_URL_PATH, STATIC_URL

FRONTEND_DIR = Path(__file__).parent / "frontend"
PANEL_FILE = "cellscope-panel.js"


async def async_register_static(hass: HomeAssistant) -> None:
    """Stellt die Dateien der Seite bereit. Darf pro Start nur einmal laufen."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), cache_headers=False)]
    )


async def async_register_panel(hass: HomeAssistant) -> None:
    """Meldet die Seite in der Seitenleiste an, falls noch nicht geschehen."""
    if PANEL_URL_PATH in hass.data.get(frontend.DATA_PANELS, {}):
        return
    integration = await async_get_integration(hass, DOMAIN)
    config: ConfigType = {"version": str(integration.version)}
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title="CellScope",
        sidebar_icon=PANEL_ICON,
        # Versionsnummer in der URL, damit der Browser nach einem Update neu lädt
        module_url=f"{STATIC_URL}/{PANEL_FILE}?v={integration.version}",
        config=config,
        require_admin=False,
    )


def async_remove_panel(hass: HomeAssistant) -> None:
    """Entfernt die Seite aus der Seitenleiste."""
    frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)
