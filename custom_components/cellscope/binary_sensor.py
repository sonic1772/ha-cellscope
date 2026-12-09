"""Binärsensor: zeigt an, ob eine Zelle eines Akkus auffällig ist."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CellScopeConfigEntry, CellScopeCoordinator
from .entity import CellScopeEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CellScopeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Legt den Problem-Sensor eines Akkus an."""
    async_add_entities(
        [CellProblemSensor(entry.runtime_data), CapacityTestPossibleSensor(entry.runtime_data)]
    )


class CellProblemSensor(CellScopeEntity, BinarySensorEntity):
    """An, solange mindestens eine Zelle auffällig ist."""

    _attr_translation_key = "cell_problem"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: CellScopeCoordinator) -> None:
        """Initialisiert den Sensor."""
        super().__init__(coordinator, "cell_problem")

    @property
    def is_on(self) -> bool | None:
        """True bei auffälliger Zelle, None solange es keine Ereignisse gibt."""
        return self.coordinator.data.analysis.problem

    @property
    def extra_state_attributes(self) -> dict[str, list[int]]:
        """Nummern der auffälligen Zellen."""
        return {"conspicuous_cells": self.coordinator.data.analysis.conspicuous_cells}


class CapacityTestPossibleSensor(CellScopeEntity, BinarySensorEntity):
    """An, wenn Jahreszeit, Temperatur und letzte Vollladung einen Kapazitätstest erlauben."""

    _attr_translation_key = "capacity_test_possible"

    def __init__(self, coordinator: CellScopeCoordinator) -> None:
        """Initialisiert den Sensor."""
        super().__init__(coordinator, "capacity_test_possible")

    @property
    def is_on(self) -> bool | None:
        """True, wenn alle Bedingungen erfüllt sind."""
        conditions = self.coordinator.data.test_conditions
        return conditions.possible if conditions else None

    @property
    def extra_state_attributes(self) -> dict[str, list[str]]:
        """Nicht erfüllte Bedingungen: season, temperature, not_full."""
        conditions = self.coordinator.data.test_conditions
        return {"blocked_by": conditions.reasons if conditions else []}
