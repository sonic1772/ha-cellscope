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
