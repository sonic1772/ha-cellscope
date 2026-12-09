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
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfTime,
)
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
    exists_fn: Callable[[CellScopeCoordinator], bool] = lambda _: True


def _has_soc(coordinator: CellScopeCoordinator) -> bool:
    return coordinator.soc_entity is not None


def _has_temperature(coordinator: CellScopeCoordinator) -> bool:
    return bool(coordinator.temperature_entities)


def _last_capacity(snapshot: AkkuSnapshot) -> float | None:
    if snapshot.capacity and snapshot.capacity.measurements:
        return snapshot.capacity.measurements[-1]["capacity_ah"]
    return None


def _has_balancer(coordinator: CellScopeCoordinator) -> bool:
    return coordinator.balancer_entity is not None


def _last_resistance_time(snapshot: AkkuSnapshot) -> datetime | None:
    last = snapshot.last_resistance
    return dt_util.parse_datetime(last["time"]) if last else None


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
    AkkuSensorDescription(
        key="pack_resistance",
        translation_key="pack_resistance",
        native_unit_of_measurement="mΩ",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda s: s.pack_resistance_mohm,
    ),
    AkkuSensorDescription(
        key="last_resistance_measurement",
        translation_key="last_resistance_measurement",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_last_resistance_time,
    ),
    AkkuSensorDescription(
        key="resistance_measurements",
        translation_key="resistance_measurements",
        state_class=SensorStateClass.TOTAL,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.resistance_count,
    ),
    AkkuSensorDescription(
        key="rest_phases",
        translation_key="rest_phases",
        state_class=SensorStateClass.TOTAL,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.rest_phase_count,
    ),
    AkkuSensorDescription(
        key="balancing_need",
        translation_key="balancing_need",
        device_class=SensorDeviceClass.ENUM,
        options=["none", "recommended", "urgent"],
        value_fn=lambda s: s.balancing_need,
    ),
    AkkuSensorDescription(
        key="balancing_time",
        translation_key="balancing_time",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        exists_fn=_has_balancer,
        value_fn=lambda s: round(s.balancing.total_seconds) if s.balancing else None,
    ),
    AkkuSensorDescription(
        key="balancing_activations",
        translation_key="balancing_activations",
        state_class=SensorStateClass.TOTAL_INCREASING,
        exists_fn=_has_balancer,
        value_fn=lambda s: s.balancing.activations if s.balancing else None,
    ),
    AkkuSensorDescription(
        key="balancing_effect",
        translation_key="balancing_effect",
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        exists_fn=_has_balancer,
        value_fn=lambda s: s.balancing.last_effect_mv if s.balancing else None,
    ),
    AkkuSensorDescription(
        key="soh",
        translation_key="soh",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda s: s.capacity.soh_percent() if s.capacity else None,
    ),
    AkkuSensorDescription(
        key="measured_capacity",
        translation_key="measured_capacity",
        native_unit_of_measurement="Ah",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_last_capacity,
    ),
    AkkuSensorDescription(
        key="soh_80_forecast",
        translation_key="soh_80_forecast",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda s: s.soh_forecast,
    ),
    AkkuSensorDescription(
        key="soc_error",
        translation_key="soc_error",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        exists_fn=_has_soc,
        value_fn=lambda s: s.soc_error_pct,
    ),
    AkkuSensorDescription(
        key="charged_ah",
        translation_key="charged_ah",
        native_unit_of_measurement="Ah",
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: round(s.capacity.charged_ah, 2) if s.capacity else None,
    ),
    AkkuSensorDescription(
        key="discharged_ah",
        translation_key="discharged_ah",
        native_unit_of_measurement="Ah",
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: round(s.capacity.discharged_ah, 2) if s.capacity else None,
    ),
    AkkuSensorDescription(
        key="standby_current_suggestion",
        translation_key="standby_current_suggestion",
        native_unit_of_measurement="A",
        device_class=SensorDeviceClass.CURRENT,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.capacity.standby_suggestion() if s.capacity else None,
    ),
    AkkuSensorDescription(
        key="equivalent_full_cycles",
        translation_key="equivalent_full_cycles",
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        value_fn=lambda s: (
            s.capacity.equivalent_full_cycles(s.rated_ah) if s.capacity and s.rated_ah else None
        ),
    ),
    AkkuSensorDescription(
        key="high_soc_time",
        translation_key="high_soc_time",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        exists_fn=_has_soc,
        value_fn=lambda s: round(s.capacity.high_soc_seconds) if s.capacity else None,
    ),
    AkkuSensorDescription(
        key="cold_charge_time",
        translation_key="cold_charge_time",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        exists_fn=_has_temperature,
        value_fn=lambda s: round(s.capacity.cold_charge_seconds) if s.capacity else None,
    ),
    AkkuSensorDescription(
        key="capacity_test",
        translation_key="capacity_test",
        device_class=SensorDeviceClass.ENUM,
        options=["idle", "armed"],
        value_fn=lambda s: "armed" if s.test_armed else "idle",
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


@dataclass(frozen=True, kw_only=True)
class CellMeasurementDescription(SensorEntityDescription):
    """Messwert pro Zelle aus der Liste im Snapshot."""

    value_fn: Callable[[AkkuSnapshot, int], float | None]


def _cell_value(values: list[float | None], cell: int) -> float | None:
    return values[cell - 1] if len(values) >= cell else None


CELL_MEASUREMENT_SENSORS: tuple[CellMeasurementDescription, ...] = (
    CellMeasurementDescription(
        key="resistance",
        translation_key="cell_resistance",
        native_unit_of_measurement="mΩ",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda s, cell: _cell_value(s.resistance_mohm, cell),
    ),
    CellMeasurementDescription(
        key="self_discharge",
        translation_key="cell_self_discharge",
        native_unit_of_measurement="mV/d",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda s, cell: _cell_value(s.self_discharge_mv_day, cell),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CellScopeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Legt die Sensoren eines Akkus an."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        AkkuSensor(coordinator, d) for d in AKKU_SENSORS if d.exists_fn(coordinator)
    ]
    entities.append(AnomalySensor(coordinator))
    if coordinator.ai_entity:
        entities.append(AiDiagnosisSensor(coordinator))
    cell_count = int(entry.data[CONF_CELL_COUNT])
    entities.extend(CellDeviationSensor(coordinator, cell) for cell in range(1, cell_count + 1))
    entities.extend(
        CellMeasurementSensor(coordinator, cell, description)
        for cell in range(1, cell_count + 1)
        for description in CELL_MEASUREMENT_SENSORS
    )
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


class AnomalySensor(CellScopeEntity, SensorEntity):
    """Lernstand und Ergebnis der lokalen Anomalie-Erkennung."""

    _attr_translation_key = "anomaly_detection"
    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, coordinator: CellScopeCoordinator) -> None:
        """Initialisiert den Sensor."""
        super().__init__(coordinator, "anomaly_detection")
        self._attr_options = ["learning", "normal", "anomaly"]

    @property
    def native_value(self) -> str | None:
        """learning, normal oder anomaly."""
        result = self.coordinator.data.anomaly
        return result.state if result else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Lernfortschritt, betroffene Zellen und Einzelbefunde."""
        result = self.coordinator.data.anomaly
        if result is None:
            return {}
        return {
            "progress_percent": result.progress_percent,
            "observations": result.observations,
            "anomalous_cells": result.cells,
            "anomalies": [a.as_dict() for a in result.anomalies],
        }


class AiDiagnosisSensor(CellScopeEntity, SensorEntity):
    """Letzte KI-Diagnose: Zustand ist die Kurzfassung, der volle Text steht im Attribut."""

    _attr_translation_key = "ai_diagnosis"

    def __init__(self, coordinator: CellScopeCoordinator) -> None:
        """Initialisiert den Sensor."""
        super().__init__(coordinator, "ai_diagnosis")

    @property
    def native_value(self) -> str | None:
        """Kurzfassung der letzten Diagnose."""
        diagnosis = self.coordinator.diagnosis
        return diagnosis["summary"] if diagnosis else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Volltext, Empfehlung, Befund, Zeitpunkt und verwendete Entität."""
        diagnosis = self.coordinator.diagnosis or {}
        return {
            "diagnosis": diagnosis.get("diagnosis"),
            "recommendation": diagnosis.get("recommendation"),
            "finding": diagnosis.get("finding"),
            "severity": diagnosis.get("severity"),
            "created": diagnosis.get("created"),
            "ai_task_entity": self.coordinator.ai_entity,
            "running": self.coordinator.ai_running,
            "last_error": self.coordinator.ai_last_error,
        }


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


class CellMeasurementSensor(CellScopeEntity, SensorEntity):
    """Innenwiderstand oder Selbstentladung einer Zelle (Median der letzten Messungen)."""

    entity_description: CellMeasurementDescription

    def __init__(
        self,
        coordinator: CellScopeCoordinator,
        cell: int,
        description: CellMeasurementDescription,
    ) -> None:
        """Initialisiert den Sensor für Zelle `cell` (ab 1)."""
        super().__init__(coordinator, f"cell_{cell}_{description.key}")
        self.entity_description = description
        self._cell = cell
        self._attr_translation_placeholders = {"cell": str(cell)}

    @property
    def native_value(self) -> float | None:
        """Aktueller Median."""
        return self.entity_description.value_fn(self.coordinator.data, self._cell)
