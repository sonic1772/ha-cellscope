"""Constants for the CellScope integration."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

DOMAIN: Final = "cellscope"
LOGGER = logging.getLogger(__package__)

# Basisdaten des Akkus (Config-Flow, Schritt "user")
CONF_CHEMISTRY: Final = "chemistry"
CONF_CELL_COUNT: Final = "cell_count"
CONF_CAPACITY_AH: Final = "capacity_ah"

# Zuordnung der Quell-Entitäten (Config-Flow, Schritt "entities")
CONF_CELL_ENTITIES: Final = "cell_entities"
CONF_CURRENT_ENTITY: Final = "current_entity"
CONF_SOC_ENTITY: Final = "soc_entity"
CONF_TEMPERATURE_ENTITIES: Final = "temperature_entities"
CONF_BALANCER_ENTITY: Final = "balancer_entity"

# Einstellbare Schwellen (Options-Flow)
CONF_UPPER_KNEE_V: Final = "upper_knee_v"
CONF_LOWER_KNEE_V: Final = "lower_knee_v"
CONF_REST_CURRENT_A: Final = "rest_current_a"
CONF_MIN_LOAD_STEP_C: Final = "min_load_step_c"
CONF_INVERT_CURRENT: Final = "invert_current"
CONF_ANALYSIS_WINDOW: Final = "analysis_window"
CONF_DEVIATION_THRESHOLD_MV: Final = "deviation_threshold_mv"
CONF_TEST_SEASON_START: Final = "test_season_start_month"
CONF_TEST_SEASON_END: Final = "test_season_end_month"
CONF_FULL_CHARGE_INTERVAL_DAYS: Final = "full_charge_interval_days"
CONF_STANDBY_CURRENT_A: Final = "standby_current_a"
CONF_AI_TASK_ENTITY: Final = "ai_task_entity"
CONF_AI_AUTO: Final = "ai_auto"

MIN_CELLS: Final = 4
MAX_CELLS: Final = 32
MIN_CAPACITY_AH: Final = 1.0
MAX_CAPACITY_AH: Final = 10000.0

# Hysterese, damit ein Ereignis nicht bei jedem Zittern der Spannung endet
KNEE_HYSTERESIS_V: Final = 0.02
# Vorlauf aus dem Ringpuffer, der jedem Ereignis vorangestellt wird
PRE_BUFFER_SECONDS: Final = 600
# Obergrenzen für den eigenen Speicher
MAX_STORED_EVENTS: Final = 500
MAX_SAMPLES_PER_EVENT: Final = 360
MAX_STORED_MEASUREMENTS: Final = 500
# Innenwiderstand und Selbstentladung: Median über so viele letzte Messungen
MEASUREMENT_WINDOW: Final = 10

STORAGE_VERSION: Final = 1


class Chemistry(StrEnum):
    """Unterstützte Zellchemien."""

    LIFEPO4 = "lifepo4"
    NMC = "nmc"
    LTO = "lto"


@dataclass(frozen=True, slots=True)
class ChemistryDefaults:
    """Vorgabewerte je Zellchemie, im Options-Flow überschreibbar."""

    upper_knee_v: float
    lower_knee_v: float
    min_cell_v: float
    max_cell_v: float


CHEMISTRY_DEFAULTS: Final[dict[Chemistry, ChemistryDefaults]] = {
    Chemistry.LIFEPO4: ChemistryDefaults(3.40, 3.10, 2.50, 3.65),
    Chemistry.NMC: ChemistryDefaults(4.05, 3.40, 2.80, 4.25),
    Chemistry.LTO: ChemistryDefaults(2.60, 2.10, 1.50, 2.85),
}

DEFAULT_REST_CURRENT_A: Final = 0.5
# Mindest-Laststufe für die Innenwiderstandsmessung als C-Rate,
# damit sie automatisch zur Akkugröße passt (105 Ah * 0,15 C ≈ 15 A)
DEFAULT_MIN_LOAD_STEP_C: Final = 0.15
# Zellranking: so viele Ereignisse je Rand werden gemittelt
DEFAULT_ANALYSIS_WINDOW: Final = 5
# Ab dieser mittleren Abweichung vom Zellmittel gilt eine Zelle als "beobachten",
# ab dem Doppelten als "auffällig"
DEFAULT_DEVIATION_THRESHOLD_MV: Final = 15.0

# Begleiteter Kapazitätstest: Vorgabe April bis September, Akku mindestens 15 °C
DEFAULT_TEST_SEASON_START: Final = 4
DEFAULT_TEST_SEASON_END: Final = 9
CAPACITY_TEST_MIN_TEMP_C: Final = 15.0
# Ein gestarteter Test verfällt, wenn das untere Knie nicht erreicht wird
CAPACITY_TEST_ARM_HOURS: Final = 36
# Empfehlung "Vollladung sinnvoll": spätestens nach so vielen Tagen
DEFAULT_FULL_CHARGE_INTERVAL_DAYS: Final = 14
# 0 = aus: Ruhestrom wird nur eingerechnet, wenn das BMS exakt 0 A meldet
DEFAULT_STANDBY_CURRENT_A: Final = 0.0

# KI-Diagnose: automatisch kurz nach einem Ereignis, höchstens einmal pro Stunde
AI_AUTO_DELAY_SECONDS: Final = 10
AI_AUTO_MIN_INTERVAL_MINUTES: Final = 60
EVENT_AI_DIAGNOSIS: Final = f"{DOMAIN}_ai_diagnosis"

# Wird ausgelöst, wenn die Anomalie-Erkennung eine neue Auffälligkeit findet
EVENT_ANOMALY: Final = f"{DOMAIN}_anomaly_detected"

# Seitenleisten-Seite
PANEL_URL_PATH: Final = DOMAIN
PANEL_COMPONENT: Final = "cellscope-panel"
PANEL_ICON: Final = "mdi:battery-heart-variant"
STATIC_URL: Final = f"/{DOMAIN}_static"

EVENT_CAPACITY_MEASURED: Final = f"{DOMAIN}_capacity_measured"

# Wird nach jedem gespeicherten Ereignis auf den Event-Bus gelegt,
# z. B. für eine Push-Zusammenfassung nach der Vollladung
EVENT_RECORDED: Final = f"{DOMAIN}_event_recorded"
ISSUE_CONSPICUOUS_CELL: Final = "conspicuous_cell"


class EventType(StrEnum):
    """Arten gespeicherter Messereignisse."""

    UPPER_KNEE = "upper_knee"
    LOWER_KNEE = "lower_knee"


class DetectorState(StrEnum):
    """Zustand der Ereigniserkennung."""

    IDLE = "idle"
    UPPER_KNEE = "upper_knee"
    LOWER_KNEE = "lower_knee"
    NO_DATA = "no_data"
