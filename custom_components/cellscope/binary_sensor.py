"""Binärsensor: zeigt an, ob eine Zelle eines Akkus auffällig ist."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import CellScopeConfigEntry, CellScopeCoordinator
from .entity import CellScopeEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CellScopeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Legt den Problem-Sensor eines Akkus an."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            CellProblemSensor(coordinator),
            CapacityTestPossibleSensor(coordinator),
            FullChargeRecommendedSensor(coordinator),
            AnomalyBinarySensor(coordinator),
        ]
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


class FullChargeRecommendedSensor(CellScopeEntity, BinarySensorEntity):
    """An, wenn die nächste Vollladung für Messung und Balancing nützt.

    Eine eigene Automation kann darauf reagieren; CellScope selbst lädt nicht.
    """

    _attr_translation_key = "full_charge_recommended"

    def __init__(self, coordinator: CellScopeCoordinator) -> None:
        """Initialisiert den Sensor."""
        super().__init__(coordinator, "full_charge_recommended")

    @property
    def is_on(self) -> bool | None:
        """True, wenn mindestens ein Grund vorliegt und nichts dagegen spricht."""
        recommendation = self.coordinator.data.full_charge
        return recommendation.recommended if recommendation else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Gründe, Sperren, Tage seit der letzten Vollladung und Fälligkeit."""
        recommendation = self.coordinator.data.full_charge
        if recommendation is None:
            return {}
        return {
            "reasons": recommendation.reasons,
            "blocked_by": recommendation.blocked_by,
            "days_since_full": recommendation.days_since_full(dt_util.utcnow()),
            "due": recommendation.due.isoformat() if recommendation.due else None,
        }


class AnomalyBinarySensor(CellScopeEntity, BinarySensorEntity):
    """An, wenn eine Zelle sich anders verhält als bisher. Unbekannt, solange gelernt wird."""

    _attr_translation_key = "anomaly"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: CellScopeCoordinator) -> None:
        """Initialisiert den Sensor."""
        super().__init__(coordinator, "anomaly")

    @property
    def is_on(self) -> bool | None:
        """True bei Anomalie, None während der Lernphase."""
        result = self.coordinator.data.anomaly
        if result is None or result.learning:
            return None
        return bool(result.anomalies)

    @property
    def extra_state_attributes(self) -> dict[str, list[int]]:
        """Zellen mit Anomalie."""
        result = self.coordinator.data.anomaly
        return {"anomalous_cells": result.cells if result else []}
