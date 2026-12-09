"""CellScope: Zell- und Alterungsanalyse für beliebige Akkus."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, ISSUE_CONSPICUOUS_CELL, STORAGE_VERSION
from .coordinator import CellScopeConfigEntry, CellScopeCoordinator
from .panel import async_register_panel, async_register_static, async_remove_panel
from .websocket import async_register_commands

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Meldet WebSocket-Befehle und die Dateien der Seite einmalig an."""
    async_register_commands(hass)
    await async_register_static(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: CellScopeConfigEntry) -> bool:
    """Richtet einen Akku ein. Jeder Akku hat seinen eigenen Coordinator."""
    coordinator = CellScopeCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_register_panel(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CellScopeConfigEntry) -> bool:
    """Entlädt einen Akku. Mit dem letzten Akku verschwindet auch die Seite."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and not any(
        e.state is ConfigEntryState.LOADED
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.entry_id != entry.entry_id
    ):
        async_remove_panel(hass)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: CellScopeConfigEntry) -> None:
    """Löscht den Ereignisspeicher, wenn ein Akku entfernt wird."""
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
    ir.async_delete_issue(hass, DOMAIN, f"{ISSUE_CONSPICUOUS_CELL}_{entry.entry_id}")
