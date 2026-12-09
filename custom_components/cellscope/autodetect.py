"""Vorschläge für die Zuordnung der Entitäten im Einrichtungsdialog.

Sucht Gruppen von Zellspannungs-Sensoren, deren Entitäts-ID sich nur in der
Zellnummer unterscheidet, z. B. ``sensor.serialbattery_daly_spannung_zelle_7``
oder ``sensor.akku_cell_voltage_7``. Funktioniert damit für serialbattery,
ESPHome (JK, JBD, Daly), Seplos und andere, solange die Zellnummer in der ID
steht. serialbattery wird bevorzugt, wenn mehrere passende Gruppen existieren.
"""

from __future__ import annotations

import os
import re
from collections import defaultdict
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import ATTR_DEVICE_CLASS
from homeassistant.core import HomeAssistant

from .const import (
    CONF_CELL_ENTITIES,
    CONF_CURRENT_ENTITY,
    CONF_SOC_ENTITY,
    CONF_TEMPERATURE_ENTITIES,
)

_CELL_RE = re.compile(
    r"^(?P<pre>.*?(?:cell|zelle)\D*?)(?P<num>\d{1,2})(?P<post>(?:_\D.*)?)$", re.IGNORECASE
)
_PREFERRED = ("serialbattery",)
# Grenz- und Sammelwerte wie "maximal zulässiger Ladestrom" sind keine Messwerte
_AGGREGATE_RE = re.compile(
    r"max|min|zulassig|zulaessig|limit|allowed|average|durchschnitt", re.IGNORECASE
)


def _sensors(hass: HomeAssistant, device_class: SensorDeviceClass) -> list[str]:
    return [
        s.entity_id
        for s in hass.states.async_all("sensor")
        if s.attributes.get(ATTR_DEVICE_CLASS) == device_class
        and not _AGGREGATE_RE.search(s.entity_id)
    ]


def _closest(candidates: list[str], prefix: str) -> str | None:
    """Entität mit dem längsten gemeinsamen Anfang, mindestens bis zum ersten Unterstrich."""
    best: tuple[int, str] | None = None
    for entity_id in candidates:
        common = len(os.path.commonprefix([entity_id, prefix]))
        if "_" not in entity_id[len("sensor.") : common]:
            continue
        if best is None or common > best[0]:
            best = (common, entity_id)
    return best[1] if best else None


def suggest_entities(hass: HomeAssistant, cell_count: int) -> dict[str, Any]:
    """Liefert eine vorgeschlagene Zuordnung oder ein leeres Dict."""
    groups: dict[tuple[str, str], dict[int, str]] = defaultdict(dict)
    for entity_id in _sensors(hass, SensorDeviceClass.VOLTAGE):
        if match := _CELL_RE.match(entity_id):
            groups[(match["pre"], match["post"])][int(match["num"])] = entity_id

    complete = [
        (key, cells) for key, cells in groups.items() if set(cells) == set(range(1, cell_count + 1))
    ]
    if not complete:
        return {}
    complete.sort(key=lambda kc: (not any(p in kc[0][0] for p in _PREFERRED), kc[0][0]))
    (prefix, _), cells = complete[0]

    suggestion: dict[str, Any] = {CONF_CELL_ENTITIES: [cells[i] for i in range(1, cell_count + 1)]}
    if current := _closest(_sensors(hass, SensorDeviceClass.CURRENT), prefix):
        suggestion[CONF_CURRENT_ENTITY] = current
    if soc := _closest(_sensors(hass, SensorDeviceClass.BATTERY), prefix):
        suggestion[CONF_SOC_ENTITY] = soc
    device_prefix = prefix[: prefix.find("_", len("sensor.")) + 1]
    temps = sorted(
        e for e in _sensors(hass, SensorDeviceClass.TEMPERATURE) if e.startswith(device_prefix)
    )
    if temps:
        suggestion[CONF_TEMPERATURE_ENTITIES] = temps
    return suggestion
