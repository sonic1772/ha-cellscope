"""CellScope: Zell- und Alterungsanalyse für beliebige Akkus."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN, STORAGE_VERSION
from .coordinator import CellScopeConfigEntry, CellScopeCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]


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
