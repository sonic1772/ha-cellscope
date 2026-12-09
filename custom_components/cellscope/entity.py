"""Basisklasse für Entitäten von CellScope."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CellScopeCoordinator


class CellScopeEntity(CoordinatorEntity[CellScopeCoordinator]):
    """Eine Entität gehört immer zu genau einem Akku (Gerät)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: CellScopeCoordinator, key: str) -> None:
        """Initialisiert die Entität."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="CellScope",
            model="Zell- und Alterungsanalyse",
            entry_type=DeviceEntryType.SERVICE,
        )
