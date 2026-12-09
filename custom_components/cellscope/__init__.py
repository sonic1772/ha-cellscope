"""CellScope: Zell- und Alterungsanalyse für beliebige Akkus."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .const import DOMAIN, ISSUE_CONSPICUOUS_CELL, STORAGE_VERSION
from .coordinator import CellScopeConfigEntry, CellScopeCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: CellScopeConfigEntry) -> bool:
    """Richtet einen Akku ein. Jeder Akku hat seinen eigenen Coordinator."""
    coordinator = CellScopeCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CellScopeConfigEntry) -> bool:
    """Entlädt einen Akku."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: CellScopeConfigEntry) -> None:
    """Löscht den Ereignisspeicher, wenn ein Akku entfernt wird."""
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
    ir.async_delete_issue(hass, DOMAIN, f"{ISSUE_CONSPICUOUS_CELL}_{entry.entry_id}")
