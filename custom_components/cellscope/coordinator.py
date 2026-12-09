"""Coordinator: liest die Quell-Entitäten eines Akkus und erkennt Ereignisse."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from statistics import fmean
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .analysis import AnalysisResult, analyze
from .const import (
    CONF_ANALYSIS_WINDOW,
    CONF_CELL_COUNT,
    CONF_CELL_ENTITIES,
    CONF_CURRENT_ENTITY,
    CONF_DEVIATION_THRESHOLD_MV,
    CONF_INVERT_CURRENT,
    CONF_LOWER_KNEE_V,
    CONF_REST_CURRENT_A,
    CONF_UPPER_KNEE_V,
    DEFAULT_ANALYSIS_WINDOW,
    DEFAULT_DEVIATION_THRESHOLD_MV,
    DOMAIN,
    EVENT_RECORDED,
    ISSUE_CONSPICUOUS_CELL,
    LOGGER,
    MAX_STORED_EVENTS,
    STORAGE_VERSION,
    DetectorState,
    EventType,
)
from .detector import DetectorConfig, KneeDetector, Sample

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
    """Hört auf die Quell-Entitäten eines Akkus, ohne zu pollen."""

    config_entry: CellScopeConfigEntry

    def __init__(self, hass: HomeAssistant, entry: CellScopeConfigEntry) -> None:
        """Initialisiert den Coordinator für genau einen Akku."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=None,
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

    async def _async_setup(self) -> None:
        """Lädt gespeicherte Ereignisse und abonniert die Quell-Entitäten."""
        stored = await self._store.async_load()
        if stored:
            self._events = stored.get("events", [])
        self._reanalyze()
        self.config_entry.async_on_unload(
            async_track_state_change_event(
                self.hass,
                [*self.cell_entities, self.current_entity],
                self._async_source_changed,
            )
        )

    @callback
    def _async_source_changed(self, event: Event[EventStateChangedData]) -> None:
        """Bündelt Zustandsänderungen über den Debouncer."""
        self.hass.async_create_task(self.async_request_refresh(), eager_start=True)

    def _read_snapshot(self, now: datetime) -> tuple[list[float | None], float | None]:
        cells = [_read_number(self.hass.states.get(e)) for e in self.cell_entities]
        current = _read_number(self.hass.states.get(self.current_entity))
        if current is not None and self.invert_current:
            current = -current
        return cells, current

    async def _async_update_data(self) -> AkkuSnapshot:
        """Liest den aktuellen Stand und füttert die Ereigniserkennung."""
        now = dt_util.utcnow()
        cells, current = self._read_snapshot(now)
        if all(v is not None for v in cells):
            finished = self.detector.add(
                Sample(now, current, tuple(v for v in cells if v is not None))
            )
            if finished is not None:
                self._add_event(finished)
        else:
            self.detector.state = DetectorState.NO_DATA
        return AkkuSnapshot(
            cells_v=cells,
            current_a=current,
            detector_state=self.detector.state,
            events=self._events,
            analysis=self._analysis,
        )

    def _add_event(self, event: dict[str, Any]) -> None:
        LOGGER.debug("Neues Ereignis %s, erste Zelle %s", event["type"], event["first_cell"])
        self._events.append(event)
        del self._events[:-MAX_STORED_EVENTS]
        self._store.async_delay_save(lambda: {"events": self._events}, 10)
        self._reanalyze()
        self.hass.bus.async_fire(EVENT_RECORDED, self._event_summary(event))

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

    def _reanalyze(self) -> None:
        """Wertet die Ereignisse neu aus und pflegt den Reparatur-Eintrag."""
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
        await super().async_shutdown()
        await self._store.async_save({"events": self._events})
