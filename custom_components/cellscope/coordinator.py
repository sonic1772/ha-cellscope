"""Coordinator: liest die Quell-Entitäten eines Akkus und erkennt Ereignisse."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import fmean
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import ai
from .analysis import AnalysisResult, analyze
from .anomaly import AnomalyResult, detect_anomalies
from .capacity import (
    CapacityTracker,
    TestConditions,
    check_test_conditions,
    forecast_soh_date,
    soc_jump,
)
from .const import (
    AI_AUTO_DELAY_SECONDS,
    AI_AUTO_MIN_INTERVAL_MINUTES,
    CAPACITY_TEST_ARM_HOURS,
    CAPACITY_TEST_MIN_TEMP_C,
    CONF_AI_AUTO,
    CONF_AI_TASK_ENTITY,
    CONF_ANALYSIS_WINDOW,
    CONF_BALANCER_ENTITY,
    CONF_CAPACITY_AH,
    CONF_CELL_COUNT,
    CONF_CELL_ENTITIES,
    CONF_CURRENT_ENTITY,
    CONF_DEVIATION_THRESHOLD_MV,
    CONF_FULL_CHARGE_INTERVAL_DAYS,
    CONF_INVERT_CURRENT,
    CONF_LOWER_KNEE_V,
    CONF_MIN_LOAD_STEP_C,
    CONF_REST_CURRENT_A,
    CONF_SOC_ENTITY,
    CONF_STANDBY_CURRENT_A,
    CONF_TEMPERATURE_ENTITIES,
    CONF_TEST_SEASON_END,
    CONF_TEST_SEASON_START,
    CONF_UPPER_KNEE_V,
    DEFAULT_ANALYSIS_WINDOW,
    DEFAULT_DEVIATION_THRESHOLD_MV,
    DEFAULT_FULL_CHARGE_INTERVAL_DAYS,
    DEFAULT_MIN_LOAD_STEP_C,
    DEFAULT_STANDBY_CURRENT_A,
    DEFAULT_TEST_SEASON_END,
    DEFAULT_TEST_SEASON_START,
    DOMAIN,
    EVENT_AI_DIAGNOSIS,
    EVENT_ANOMALY,
    EVENT_CAPACITY_MEASURED,
    EVENT_RECORDED,
    ISSUE_CONSPICUOUS_CELL,
    LOGGER,
    MAX_STORED_EVENTS,
    MAX_STORED_MEASUREMENTS,
    MEASUREMENT_WINDOW,
    STORAGE_VERSION,
    DetectorState,
    EventType,
)
from .detector import DetectorConfig, KneeDetector, Sample
from .measurements import (
    BalancingStats,
    ResistanceDetector,
    RestTracker,
    median_per_cell,
    trend_per_cell,
)
from .payload import battery_payload
from .recommendation import FullChargeRecommendation, recommend_full_charge
from .spike import SpikeFilter

type CellScopeConfigEntry = ConfigEntry[CellScopeCoordinator]

_UNIT_FACTORS = {"V": 1.0, "mV": 0.001, "A": 1.0, "mA": 0.001}


@dataclass(slots=True)
class AkkuSnapshot:
    """Aktueller Zustand eines Akkus, wie ihn die Entitäten anzeigen."""

    cells_v: list[float | None]
    current_a: float | None
    detector_state: DetectorState
    events: list[dict[str, Any]] = field(default_factory=list)
    analysis: AnalysisResult = field(default_factory=AnalysisResult)
    resistance_mohm: list[float | None] = field(default_factory=list)
    resistance_count: int = 0
    last_resistance: dict[str, Any] | None = None
    self_discharge_mv_day: list[float | None] = field(default_factory=list)
    rest_phase_count: int = 0
    balancer_active: bool | None = None
    balancing: BalancingStats | None = None
    balancing_need: str | None = None
    capacity: CapacityTracker | None = None
    rated_ah: float | None = None
    soh_forecast: datetime | None = None
    soc_error_pct: float | None = None
    test_conditions: TestConditions | None = None
    test_armed: bool = False
    full_charge: FullChargeRecommendation | None = None
    resistance_trend: list[str | None] = field(default_factory=list)
    anomaly: AnomalyResult | None = None

    @property
    def pack_resistance_mohm(self) -> float | None:
        """Summe der Zellwiderstände, nur wenn alle Zellen einen Wert haben."""
        if not self.resistance_mohm or any(r is None for r in self.resistance_mohm):
            return None
        return round(sum(r for r in self.resistance_mohm if r is not None), 2)

    @property
    def valid_cells(self) -> list[float]:
        """Alle Zellspannungen mit gültigem Wert."""
        return [v for v in self.cells_v if v is not None]

    @property
    def complete(self) -> bool:
        """True, wenn alle Zellen einen Wert haben."""
        return bool(self.cells_v) and all(v is not None for v in self.cells_v)

    @property
    def average_v(self) -> float | None:
        """Mittlere Zellspannung."""
        return fmean(self.valid_cells) if self.complete else None

    @property
    def spread_mv(self) -> float | None:
        """Abweichung höchste minus niedrigste Zelle in mV."""
        if not self.complete:
            return None
        return round((max(self.valid_cells) - min(self.valid_cells)) * 1000, 1)

    @property
    def highest_cell(self) -> int | None:
        """Nummer der höchsten Zelle (ab 1)."""
        if not self.complete:
            return None
        return self.valid_cells.index(max(self.valid_cells)) + 1

    @property
    def lowest_cell(self) -> int | None:
        """Nummer der niedrigsten Zelle (ab 1)."""
        if not self.complete:
            return None
        return self.valid_cells.index(min(self.valid_cells)) + 1

    def deviation_mv(self, cell: int) -> float | None:
        """Abweichung einer Zelle (ab 1) vom Mittelwert in mV."""
        avg = self.average_v
        value = self.cells_v[cell - 1]
        if avg is None or value is None:
            return None
        return round((value - avg) * 1000, 1)

    def last_event(self, event_type: EventType) -> dict[str, Any] | None:
        """Jüngstes gespeichertes Ereignis eines Typs."""
        for event in reversed(self.events):
            if event["type"] == event_type.value:
                return event
        return None


def _read_number(state: State | None) -> float | None:
    """Liest einen Zahlenwert und rechnet mV/mA in V/A um."""
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    unit = state.attributes.get("unit_of_measurement")
    return value * _UNIT_FACTORS.get(unit, 1.0)


class CellScopeCoordinator(DataUpdateCoordinator[AkkuSnapshot]):
    """Hört auf die Quell-Entitäten eines Akkus, ohne sie abzufragen."""

    config_entry: CellScopeConfigEntry

    def __init__(self, hass: HomeAssistant, entry: CellScopeConfigEntry) -> None:
        """Initialisiert den Coordinator für genau einen Akku."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            # Zusätzlich zu Zustandsänderungen alle 30 s, damit ruhige Abschnitte
            # ohne neue Werte (Laststufen, Ruhephasen) genug Messpunkte haben
            update_interval=timedelta(seconds=30),
            request_refresh_debouncer=Debouncer(hass, LOGGER, cooldown=2.0, immediate=False),
            always_update=True,
        )
        data = entry.data
        options = entry.options
        self.cell_entities: list[str] = list(data[CONF_CELL_ENTITIES])
        self.current_entity: str = data[CONF_CURRENT_ENTITY]
        self.invert_current: bool = options.get(CONF_INVERT_CURRENT, False)
        self.detector = KneeDetector(
            DetectorConfig(
                cell_count=int(data[CONF_CELL_COUNT]),
                upper_knee_v=float(options[CONF_UPPER_KNEE_V]),
                lower_knee_v=float(options[CONF_LOWER_KNEE_V]),
                rest_current_a=float(options[CONF_REST_CURRENT_A]),
            )
        )
        # Eigener Speicher pro Akku, unabhängig vom Recorder
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._events: list[dict[str, Any]] = []
        self.cell_count = int(data[CONF_CELL_COUNT])
        self.analysis_window = int(options.get(CONF_ANALYSIS_WINDOW, DEFAULT_ANALYSIS_WINDOW))
        self.threshold_mv = float(
            options.get(CONF_DEVIATION_THRESHOLD_MV, DEFAULT_DEVIATION_THRESHOLD_MV)
        )
        self._analysis = AnalysisResult()
        self._anomaly: AnomalyResult | None = None
        self._sources_available = True

        capacity = float(data[CONF_CAPACITY_AH])
        min_step = capacity * float(options.get(CONF_MIN_LOAD_STEP_C, DEFAULT_MIN_LOAD_STEP_C))
        rest_current = float(options[CONF_REST_CURRENT_A])
        self.balancer_entity: str | None = data.get(CONF_BALANCER_ENTITY) or None
        self.resistance_detector = ResistanceDetector(
            min_step_a=min_step, stability_a=max(1.0, min_step * 0.1)
        )
        self.rest_tracker = RestTracker(rest_current)
        self.spike_filter = SpikeFilter()
        self.balancing = BalancingStats()
        self._resistance: list[dict[str, Any]] = []
        self._rest_phases: list[dict[str, Any]] = []

        self.rated_ah = capacity
        self.soc_entity: str | None = data.get(CONF_SOC_ENTITY) or None
        self.temperature_entities: list[str] = list(data.get(CONF_TEMPERATURE_ENTITIES) or [])
        self.season = (
            int(options.get(CONF_TEST_SEASON_START, DEFAULT_TEST_SEASON_START)),
            int(options.get(CONF_TEST_SEASON_END, DEFAULT_TEST_SEASON_END)),
        )
        self.capacity = CapacityTracker()
        self.test_armed_until: datetime | None = None
        self._soc_readings: list[float] = []
        self._last_routine_save: datetime | None = None
        self.ai_entity: str | None = options.get(CONF_AI_TASK_ENTITY) or None
        self.ai_auto: bool = bool(options.get(CONF_AI_AUTO, True))
        self.diagnosis: dict[str, Any] | None = None
        self.ai_running = False
        self.ai_last_error: str | None = None
        self._last_auto_diagnosis: datetime | None = None
        self._ai_scheduled: CALLBACK_TYPE | None = None
        self.standby_current_a = float(
            options.get(CONF_STANDBY_CURRENT_A, DEFAULT_STANDBY_CURRENT_A)
        )
        self.full_charge_interval_days = int(
            options.get(CONF_FULL_CHARGE_INTERVAL_DAYS, DEFAULT_FULL_CHARGE_INTERVAL_DAYS)
        )

    async def _async_setup(self) -> None:
        """Lädt gespeicherte Ereignisse und abonniert die Quell-Entitäten."""
        stored = await self._store.async_load()
        if stored:
            self._events = stored.get("events", [])
            self._resistance = stored.get("resistance", [])
            self._rest_phases = stored.get("rest_phases", [])
            self.balancing = BalancingStats.from_dict(stored.get("balancing"))
            self.capacity = CapacityTracker.from_dict(stored.get("capacity"))
            self.diagnosis = stored.get("ai_diagnosis")
            if armed := stored.get("capacity_test_armed_until"):
                self.test_armed_until = dt_util.parse_datetime(armed)
        self._reanalyze(notify=False)
        tracked = [*self.cell_entities, self.current_entity]
        if self.balancer_entity:
            tracked.append(self.balancer_entity)
        self.config_entry.async_on_unload(
            async_track_state_change_event(
                self.hass,
                tracked,
                self._async_source_changed,
            )
        )

    @callback
    def _async_source_changed(self, event: Event[EventStateChangedData]) -> None:
        """Bündelt Zustandsänderungen über den Debouncer."""
        self.hass.async_create_task(self.async_request_refresh(), eager_start=True)

    def _read_snapshot(self, now: datetime) -> tuple[list[float | None], float | None]:
        cells = self.spike_filter.filter(
            now, [_read_number(self.hass.states.get(e)) for e in self.cell_entities]
        )
        current = _read_number(self.hass.states.get(self.current_entity))
        if current is not None and self.invert_current:
            current = -current
        return cells, current

    async def _async_update_data(self) -> AkkuSnapshot:
        """Liest den aktuellen Stand und füttert die Ereigniserkennung."""
        now = dt_util.utcnow()
        cells, current = self._read_snapshot(now)
        soc = _read_number(self.hass.states.get(self.soc_entity)) if self.soc_entity else None
        min_temp = self._min_temperature()
        self.capacity.integrate(now, current, soc, min_temp, self.standby_current_a)
        if self.test_armed_until is not None and now > self.test_armed_until:
            self.test_armed_until = None

        if all(v is not None for v in cells):
            sample = Sample(now, current, tuple(v for v in cells if v is not None))
            state_before = self.detector.state
            finished = self.detector.add(sample)
            if (
                self.detector.state is DetectorState.UPPER_KNEE
                and soc is not None
                and (not self._soc_readings or self._soc_readings[-1] != soc)
            ):
                self._soc_readings.append(soc)
            if finished is not None:
                if finished["type"] == EventType.UPPER_KNEE.value:
                    finished["soc_jump_pct"] = soc_jump(self._soc_readings)
                    self._soc_readings = []
                    self.capacity.mark_full(now, self.rated_ah)
                self._add_event(finished)
            if (
                self.detector.state is DetectorState.LOWER_KNEE
                and state_before is not DetectorState.LOWER_KNEE
            ):
                self._lower_knee_reached(now)
            if (measurement := self.resistance_detector.add(sample)) is not None:
                self._add_record(self._resistance, measurement)
            if (rest := self.rest_tracker.add(sample)) is not None:
                self._add_record(self._rest_phases, rest)
        else:
            self.detector.state = DetectorState.NO_DATA
        self._log_availability(all(v is not None for v in cells) and current is not None)

        balancer_active = self._read_balancer()
        balancing_need = self._balancing_need()
        soc_error = self._last_soc_error()
        snapshot = AkkuSnapshot(
            cells_v=cells,
            current_a=current,
            detector_state=self.detector.state,
            events=self._events,
            analysis=self._analysis,
            resistance_mohm=median_per_cell(
                self._resistance, "r_mohm", self.cell_count, MEASUREMENT_WINDOW
            ),
            resistance_count=len(self._resistance),
            last_resistance=self._resistance[-1] if self._resistance else None,
            self_discharge_mv_day=median_per_cell(
                self._rest_phases, "drift_mv_per_day", self.cell_count, MEASUREMENT_WINDOW
            ),
            rest_phase_count=len(self._rest_phases),
            balancer_active=balancer_active,
            balancing=self.balancing if self.balancer_entity else None,
            balancing_need=balancing_need,
            capacity=self.capacity,
            rated_ah=self.rated_ah,
            soh_forecast=forecast_soh_date(self.capacity.measurements),
            soc_error_pct=soc_error,
            test_conditions=self.test_conditions(min_temp),
            test_armed=self.test_armed_until is not None,
            full_charge=recommend_full_charge(
                now,
                self._last_full(),
                self.full_charge_interval_days,
                balancing_need,
                soc_error,
                min_temp,
            ),
            anomaly=self._anomaly,
            resistance_trend=trend_per_cell(self._resistance, "r_mohm", self.cell_count, now),
        )
        # Laufende Zähler (Ah, Zeiten) höchstens alle 5 Minuten schreiben,
        # um die Speicherkarte zu schonen; Ereignisse werden sofort gespeichert
        if self._last_routine_save is None or now - self._last_routine_save >= timedelta(minutes=5):
            self._last_routine_save = now
            self._schedule_save()
        if self.balancer_entity:
            self.balancing.update(now, balancer_active, snapshot.spread_mv)
        return snapshot

    @property
    def events(self) -> list[dict[str, Any]]:
        """Gespeicherte Lade- und Entladeereignisse, älteste zuerst."""
        return self._events

    @property
    def resistance_records(self) -> list[dict[str, Any]]:
        """Gespeicherte Innenwiderstandsmessungen, älteste zuerst."""
        return self._resistance

    def _min_temperature(self) -> float | None:
        temps = [_read_number(self.hass.states.get(e)) for e in self.temperature_entities]
        valid = [t for t in temps if t is not None]
        return min(valid) if valid else None

    def _last_soc_error(self) -> float | None:
        for event in reversed(self._events):
            if event["type"] == EventType.UPPER_KNEE.value and "soc_jump_pct" in event:
                return event["soc_jump_pct"]
        return None

    def _last_full(self) -> datetime | None:
        for event in reversed(self._events):
            if event["type"] == EventType.UPPER_KNEE.value:
                return dt_util.parse_datetime(event["end"])
        return None

    def test_conditions(self, min_temp: float | None = None) -> TestConditions:
        """Prüft Jahreszeit, Temperatur und letzte Vollladung für den Kapazitätstest."""
        if min_temp is None:
            min_temp = self._min_temperature()
        return check_test_conditions(
            dt_util.now(),
            self.season[0],
            self.season[1],
            min_temp,
            CAPACITY_TEST_MIN_TEMP_C,
            self._last_full(),
        )

    def arm_capacity_test(self) -> None:
        """Merkt sich, dass die nächste Entladung bis zum unteren Knie ein Test ist."""
        self.test_armed_until = dt_util.utcnow() + timedelta(hours=CAPACITY_TEST_ARM_HOURS)
        self._schedule_save()

    def cancel_capacity_test(self) -> None:
        """Bricht einen gestarteten Test ab."""
        self.test_armed_until = None
        self._schedule_save()

    def _lower_knee_reached(self, now: datetime) -> None:
        test = self.test_armed_until is not None
        result = self.capacity.mark_empty(now, self.rated_ah, test=test)
        if result is None:
            return
        self.test_armed_until = None
        self.hass.bus.async_fire(
            EVENT_CAPACITY_MEASURED,
            {
                "config_entry_id": self.config_entry.entry_id,
                "name": self.config_entry.title,
                **result,
            },
        )

    def _balancing_need(self) -> str | None:
        """Bewertet die Zellabweichung am oberen Knie der letzten Vollladung."""
        for event in reversed(self._events):
            if event["type"] == EventType.UPPER_KNEE.value:
                spread = float(event["peak_spread_mv"])
                if spread >= 4 * self.threshold_mv:
                    return "urgent"
                if spread >= 2 * self.threshold_mv:
                    return "recommended"
                return "none"
        return None

    def _read_balancer(self) -> bool | None:
        """Liest den Balancer-Zustand: an/aus oder ein Balancestrom über 0."""
        if not self.balancer_entity:
            return None
        state = self.hass.states.get(self.balancer_entity)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        if state.state == STATE_ON:
            return True
        try:
            return abs(float(state.state)) > 0
        except ValueError:
            return False

    def _add_record(self, records: list[dict[str, Any]], record: dict[str, Any]) -> None:
        records.append(record)
        del records[:-MAX_STORED_MEASUREMENTS]
        self._schedule_save()
        self._update_anomalies()

    def _log_availability(self, available: bool) -> None:
        """Meldet einmal, wenn Quellwerte fehlen, und einmal, wenn sie zurück sind."""
        if available == self._sources_available:
            return
        self._sources_available = available
        if available:
            LOGGER.info("Quellwerte für %s sind wieder vollständig", self.config_entry.title)
        else:
            LOGGER.info(
                "Quellwerte für %s fehlen (Zellspannungen oder Strom unbekannt)",
                self.config_entry.title,
            )

    def _update_anomalies(self, notify: bool = True) -> None:
        """Bewertet die Anomalien neu und meldet neu hinzugekommene."""
        before = {(a.cell, a.feature) for a in self._anomaly.anomalies} if self._anomaly else set()
        self._anomaly = detect_anomalies(
            self._events, self._resistance, self._rest_phases, self.cell_count
        )
        new = [a for a in self._anomaly.anomalies if (a.cell, a.feature) not in before]
        if notify and new:
            self.hass.bus.async_fire(
                EVENT_ANOMALY,
                {
                    "config_entry_id": self.config_entry.entry_id,
                    "name": self.config_entry.title,
                    "anomalies": [a.as_dict() for a in new],
                    "cells": sorted({a.cell for a in new}),
                },
            )

    def _data_to_store(self) -> dict[str, Any]:
        return {
            "events": self._events,
            "resistance": self._resistance,
            "rest_phases": self._rest_phases,
            "balancing": self.balancing.as_dict(),
            "capacity": self.capacity.as_dict(),
            "ai_diagnosis": self.diagnosis,
            "capacity_test_armed_until": (
                self.test_armed_until.isoformat() if self.test_armed_until else None
            ),
        }

    def _schedule_save(self) -> None:
        self._store.async_delay_save(self._data_to_store, 10)

    def _add_event(self, event: dict[str, Any]) -> None:
        LOGGER.debug("Neues Ereignis %s, erste Zelle %s", event["type"], event["first_cell"])
        self._events.append(event)
        del self._events[:-MAX_STORED_EVENTS]
        self._schedule_save()
        self._reanalyze()
        self.hass.bus.async_fire(EVENT_RECORDED, self._event_summary(event))
        self._schedule_auto_diagnosis()

    def _schedule_auto_diagnosis(self) -> None:
        """Plant nach einem Ereignis eine KI-Diagnose, höchstens einmal pro Stunde."""
        if not self.ai_entity or not self.ai_auto or self._ai_scheduled is not None:
            return
        now = dt_util.utcnow()
        if self._last_auto_diagnosis is not None and now - self._last_auto_diagnosis < timedelta(
            minutes=AI_AUTO_MIN_INTERVAL_MINUTES
        ):
            return
        self._last_auto_diagnosis = now
        # Kurz warten, damit die Kennzahlen das neue Ereignis schon enthalten
        self._ai_scheduled = async_call_later(
            self.hass, AI_AUTO_DELAY_SECONDS, self._async_auto_diagnosis
        )

    async def _async_auto_diagnosis(self, _now: datetime) -> None:
        self._ai_scheduled = None
        try:
            await self.async_create_diagnosis()
        except HomeAssistantError as err:
            LOGGER.warning("KI-Diagnose für %s fehlgeschlagen: %s", self.config_entry.title, err)

    async def async_create_diagnosis(self) -> dict[str, Any]:
        """Lässt die gewählte AI-Task-Entität eine Diagnose aus den Kennzahlen schreiben."""
        if not self.ai_entity:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="ai_not_configured")
        if "ai_task" not in self.hass.config.components:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="ai_unavailable")
        if self.ai_running:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="ai_running")

        data = ai.build_input(battery_payload(self.config_entry))
        self.ai_running = True
        self.async_update_listeners()
        try:
            answer = await ai.async_generate(
                self.hass,
                task_name=f"CellScope {self.config_entry.title}",
                entity_id=self.ai_entity,
                instructions=ai.build_instructions(self.hass.config.language, data),
            )
            parsed = ai.parse_result(answer)
        except (HomeAssistantError, TypeError) as err:
            self.ai_last_error = str(err)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="ai_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        finally:
            self.ai_running = False
            self.async_update_listeners()
        self.ai_last_error = None
        self.diagnosis = {
            **parsed,
            "created": dt_util.utcnow().isoformat(),
            "ai_task_entity": self.ai_entity,
            "basis": {
                "upper_events": data["key_figures"]["upper_events_used"],
                "lower_events": data["key_figures"]["lower_events_used"],
                "resistance_measurements": data["key_figures"]["resistance_measurements"],
                "capacity_measurements": data["key_figures"]["capacity_measurements"],
            },
        }
        self._schedule_save()
        self.hass.bus.async_fire(
            EVENT_AI_DIAGNOSIS,
            {
                "config_entry_id": self.config_entry.entry_id,
                "name": self.config_entry.title,
                **parsed,
            },
        )
        self.async_update_listeners()
        return self.diagnosis

    def _event_summary(self, event: dict[str, Any]) -> dict[str, Any]:
        """Kurzfassung für den Event-Bus, z. B. für eine Push-Meldung."""
        worst = self._analysis.most_conspicuous
        return {
            "config_entry_id": self.config_entry.entry_id,
            "name": self.config_entry.title,
            "type": event["type"],
            "start": event["start"],
            "end": event["end"],
            "first_cell": event["first_cell"],
            "ranking": event["ranking"][:3],
            "peak_spread_mv": event["peak_spread_mv"],
            "most_conspicuous_cell": worst.cell if worst else None,
            "most_conspicuous_cause": worst.cause.value if worst and worst.cause else None,
            "conspicuous_cells": self._analysis.conspicuous_cells,
        }

    def _reanalyze(self, notify: bool = True) -> None:
        """Wertet die Ereignisse neu aus und pflegt den Reparatur-Eintrag."""
        self._update_anomalies(notify)
        self._analysis = analyze(
            self._events, self.cell_count, self.analysis_window, self.threshold_mv
        )
        issue_id = f"{ISSUE_CONSPICUOUS_CELL}_{self.config_entry.entry_id}"
        cells = self._analysis.conspicuous_cells
        if cells:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_CONSPICUOUS_CELL,
                translation_placeholders={
                    "name": self.config_entry.title,
                    "cells": ", ".join(str(c) for c in cells),
                },
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    async def async_shutdown(self) -> None:
        """Schreibt den Speicher beim Entladen sofort."""
        if self._ai_scheduled is not None:
            self._ai_scheduled()
            self._ai_scheduled = None
        await super().async_shutdown()
        await self._store.async_save(self._data_to_store())
