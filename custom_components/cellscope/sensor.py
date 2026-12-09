"""Sensoren von CellScope.

Akku-Sensoren gibt es einmal pro Akku, Zell-Sensoren so oft, wie der Akku
laut Konfiguration Zellen hat.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfElectricPotential
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .analysis import CellAnalysis, CellCause, CellStatus
from .const import CONF_CELL_COUNT, DetectorState, EventType
from .coordinator import AkkuSnapshot, CellScopeConfigEntry, CellScopeCoordinator
from .entity import CellScopeEntity

# Entitäten werden nur vom Coordinator aktualisiert
PARALLEL_UPDATES = 0


def _event_time(snapshot: AkkuSnapshot, event_type: EventType) -> datetime | None:
    event = snapshot.last_event(event_type)
    return dt_util.parse_datetime(event["end"]) if event else None


def _event_first_cell(snapshot: AkkuSnapshot, event_type: EventType) -> int | None:
    event = snapshot.last_event(event_type)
    return event["first_cell"] if event else None


def _most_conspicuous(snapshot: AkkuSnapshot) -> int | None:
    worst = snapshot.analysis.most_conspicuous
    return worst.cell if worst else None


@dataclass(frozen=True, kw_only=True)
class AkkuSensorDescription(SensorEntityDescription):
    """Beschreibung eines Akku-Sensors."""

    value_fn: Callable[[AkkuSnapshot], Any]


AKKU_SENSORS: tuple[AkkuSensorDescription, ...] = (
    AkkuSensorDescription(
        key="cell_spread",
        translation_key="cell_spread",
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda s: s.spread_mv,
    ),
    AkkuSensorDescription(
        key="average_cell_voltage",
        translation_key="average_cell_voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        value_fn=lambda s: s.average_v,
    ),
    AkkuSensorDescription(
        key="highest_cell",
        translation_key="highest_cell",
        value_fn=lambda s: s.highest_cell,
    ),
    AkkuSensorDescription(
        key="lowest_cell",
        translation_key="lowest_cell",
        value_fn=lambda s: s.lowest_cell,
    ),
    AkkuSensorDescription(
        key="detector_state",
        translation_key="detector_state",
        device_class=SensorDeviceClass.ENUM,
        options=[s.value for s in DetectorState],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.detector_state.value,
    ),
    AkkuSensorDescription(
        key="event_count",
        translation_key="event_count",
        state_class=SensorStateClass.TOTAL,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: len(s.events),
    ),
    AkkuSensorDescription(
        key="last_upper_knee",
        translation_key="last_upper_knee",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda s: _event_time(s, EventType.UPPER_KNEE),
    ),
    AkkuSensorDescription(
        key="last_lower_knee",
        translation_key="last_lower_knee",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda s: _event_time(s, EventType.LOWER_KNEE),
    ),
    AkkuSensorDescription(
        key="last_upper_knee_first_cell",
        translation_key="last_upper_knee_first_cell",
        value_fn=lambda s: _event_first_cell(s, EventType.UPPER_KNEE),
    ),
    AkkuSensorDescription(
        key="last_lower_knee_first_cell",
        translation_key="last_lower_knee_first_cell",
        value_fn=lambda s: _event_first_cell(s, EventType.LOWER_KNEE),
    ),
    AkkuSensorDescription(
        key="most_conspicuous_cell",
        translation_key="most_conspicuous_cell",
        value_fn=_most_conspicuous,
    ),
)


@dataclass(frozen=True, kw_only=True)
class CellSensorDescription(SensorEntityDescription):
    """Beschreibung eines Sensors, der pro Zelle angelegt wird."""

    value_fn: Callable[[CellAnalysis], Any]


CELL_SENSORS: tuple[CellSensorDescription, ...] = (
    CellSensorDescription(
        key="status",
        translation_key="cell_status",
        device_class=SensorDeviceClass.ENUM,
        options=[s.value for s in CellStatus],
        value_fn=lambda c: c.status.value if c.status else None,
    ),
    CellSensorDescription(
        key="cause",
        translation_key="cell_cause",
        device_class=SensorDeviceClass.ENUM,
        options=[c.value for c in CellCause],
        value_fn=lambda c: c.cause.value if c.cause else None,
    ),
    CellSensorDescription(
        key="rank_top",
        translation_key="cell_rank_top",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda c: c.rank_top,
    ),
    CellSensorDescription(
        key="rank_bottom",
        translation_key="cell_rank_bottom",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda c: c.rank_bottom,
    ),
    CellSensorDescription(
        key="lead_top",
        translation_key="cell_lead_top",
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_registry_enabled_default=False,
        value_fn=lambda c: c.lead_top_mv,
    ),
    CellSensorDescription(
        key="lag_bottom",
        translation_key="cell_lag_bottom",
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_registry_enabled_default=False,
        value_fn=lambda c: c.lag_bottom_mv,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CellScopeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Legt die Sensoren eines Akkus an."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [AkkuSensor(coordinator, d) for d in AKKU_SENSORS]
    cell_count = int(entry.data[CONF_CELL_COUNT])
    entities.extend(CellDeviationSensor(coordinator, cell) for cell in range(1, cell_count + 1))
    entities.extend(
        CellAnalysisSensor(coordinator, cell, description)
        for cell in range(1, cell_count + 1)
        for description in CELL_SENSORS
    )
    async_add_entities(entities)


class AkkuSensor(CellScopeEntity, SensorEntity):
    """Sensor mit einem Wert für den ganzen Akku."""

    entity_description: AkkuSensorDescription

    def __init__(
        self, coordinator: CellScopeCoordinator, description: AkkuSensorDescription
    ) -> None:
        """Initialisiert den Sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Aktueller Wert."""
        return self.entity_description.value_fn(self.coordinator.data)


class CellDeviationSensor(CellScopeEntity, SensorEntity):
    """Abweichung einer Zelle vom Mittel aller Zellen."""

    _attr_translation_key = "cell_deviation"
    _attr_native_unit_of_measurement = UnitOfElectricPotential.MILLIVOLT
    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: CellScopeCoordinator, cell: int) -> None:
        """Initialisiert den Sensor für Zelle `cell` (ab 1)."""
        super().__init__(coordinator, f"cell_{cell}_deviation")
        self._cell = cell
        self._attr_translation_placeholders = {"cell": str(cell)}

    @property
    def native_value(self) -> float | None:
        """Abweichung in mV."""
        return self.coordinator.data.deviation_mv(self._cell)


class CellAnalysisSensor(CellScopeEntity, SensorEntity):
    """Ergebnis des Zellrankings für eine Zelle."""

    entity_description: CellSensorDescription

    def __init__(
        self,
        coordinator: CellScopeCoordinator,
        cell: int,
        description: CellSensorDescription,
    ) -> None:
        """Initialisiert den Sensor für Zelle `cell` (ab 1)."""
        super().__init__(coordinator, f"cell_{cell}_{description.key}")
        self.entity_description = description
        self._cell = cell
        self._attr_translation_placeholders = {"cell": str(cell)}

    @property
    def native_value(self) -> Any:
        """Aktueller Wert aus der letzten Auswertung."""
        cells = self.coordinator.data.analysis.cells
        if len(cells) < self._cell:
            return None
        return self.entity_description.value_fn(cells[self._cell - 1])
