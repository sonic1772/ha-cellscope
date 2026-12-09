"""KI-Diagnose über die AI-Task-Funktion von Home Assistant.

CellScope legt sich auf kein Modell fest. In den Optionen wählt man eine
beliebige AI-Task-Entität, lokal (z. B. Ollama) oder in der Cloud (z. B.
OpenAI, Google Gemini, Anthropic). Ohne gewählte Entität bleibt die Funktion
aus und die Integration arbeitet allein mit ihren Regeln.

Das Sprachmodell bekommt nur verdichtete Kennzahlen, keine Rohdaten. Es
entscheidet nichts und schaltet nichts; es schreibt eine Diagnose in Worten.
"""

from __future__ import annotations

import json
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.helpers import selector

SEVERITIES = ["none", "info", "warning", "critical"]
MAX_SUMMARY = 255
RECENT_EVENTS = 10
RESISTANCE_POINTS = 12

_CELL_KEYS = (
    "n",
    "status",
    "cause",
    "rank_top",
    "rank_bottom",
    "lead_top_mv",
    "lag_bottom_mv",
    "resistance_mohm",
    "resistance_trend",
    "self_discharge_mv_day",
)

_INSTRUCTIONS = {
    "de": """Du bist Fachmann für Lithium-Akkus. Unten stehen verdichtete Kennzahlen eines \
Akkus aus der Home-Assistant-Integration CellScope als JSON. Bewerte den Zustand und \
schreibe eine kurze Diagnose auf Deutsch.

Regeln:
- Nutze nur die gelieferten Zahlen und erfinde nichts. Fehlen Daten, sag das.
- Läuft eine Zelle oben vor UND fällt unten zuerst ab, hat sie weniger Kapazität. Tut \
sie nur eins von beiden, ist nur der Ladestand verschoben und Balancing hilft.
- Der Innenwiderstand ist ein Vergleichswert zwischen den Zellen und über die Zeit, kein \
Datenblattwert.
- "finding" ist nur dann true, wenn ein echter Befund Aufmerksamkeit braucht.
- "summary": ein Satz, höchstens 200 Zeichen. "diagnosis": zwei bis fünf Sätze mit \
Begründung. "recommendation": eine konkrete Empfehlung an den Menschen oder \
"Keine Maßnahme nötig".
- "severity": none, info, warning oder critical.

Daten:
""",
    "en": """You are an expert on lithium batteries. Below are condensed figures of one \
battery from the Home Assistant integration CellScope as JSON. Assess its condition and \
write a short diagnosis in English.

Rules:
- Use only the figures given and invent nothing. If data is missing, say so.
- A cell that leads at the top AND drops first at the bottom has less capacity. If it \
does only one of the two, only its state of charge is shifted and balancing helps.
- Internal resistance is a value for comparing cells and tracking change over time, not \
a datasheet value.
- "finding" is true only if a real finding needs attention.
- "summary": one sentence, at most 200 characters. "diagnosis": two to five sentences \
with reasoning. "recommendation": one concrete recommendation for the person or \
"No action needed".
- "severity": none, info, warning or critical.

Data:
""",
}

STRUCTURE = vol.Schema(
    {
        vol.Required(
            "summary", description="One sentence, at most 200 characters"
        ): selector.TextSelector(),
        vol.Required(
            "diagnosis", description="Two to five sentences with reasoning"
        ): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
        vol.Required(
            "recommendation", description="One concrete recommendation"
        ): selector.TextSelector(),
        vol.Required(
            "finding", description="True only if a real finding needs attention"
        ): selector.BooleanSelector(),
        vol.Required(
            "severity", description="none, info, warning or critical"
        ): selector.SelectSelector(selector.SelectSelectorConfig(options=SEVERITIES)),
    }
)


def build_input(payload: dict[str, Any]) -> dict[str, Any]:
    """Verdichtet die Daten der Seite zu den Kennzahlen für das Sprachmodell."""
    cells = [{k: c[k] for k in _CELL_KEYS if c.get(k) is not None} for c in payload["cells"]]
    return {
        "battery": {
            "name": payload["title"],
            "cells_in_series": payload["cell_count"],
            "rated_capacity_ah": payload["capacity_ah"],
            "chemistry": payload["chemistry"],
            "deviation_threshold_mv": payload["threshold_mv"],
        },
        "now": payload["now"],
        "key_figures": payload["kpi"],
        "full_charge_recommendation": payload["full_charge"],
        "cells": cells,
        "recent_events": payload["events"][:RECENT_EVENTS],
        "pack_resistance_history": payload["history"]["resistance"][-RESISTANCE_POINTS:],
        "soh_history": payload["history"]["soh"],
        "upper_knee_spread_history": payload["history"]["spread"][-RECENT_EVENTS:],
        "anomaly_detection": payload.get("anomaly"),
        "explanation": {
            "rank_top": "average rank when charging past the upper knee, 1 = first",
            "rank_bottom": "average rank when discharging below the lower knee, 1 = first",
            "lead_top_mv": "average lead over the cell mean at the upper knee",
            "lag_bottom_mv": "average offset from the cell mean at the lower knee, negative = lower",
            "status": "ok, watch or conspicuous by the rules of CellScope",
            "cause": "none, imbalance, capacity or undetermined by the rules of CellScope",
            "anomaly_detection": "local robust z-scores per cell against its own history; "
            "learning = not enough data yet; features: lead_top and lag_bottom in mV, "
            "resistance relative to the median cell, self_discharge in mV/day",
        },
    }


def build_instructions(language: str, data: dict[str, Any]) -> str:
    """Anweisung in der Sprache der HA-Installation plus Kennzahlen als JSON."""
    text = _INSTRUCTIONS["de" if language.lower().startswith("de") else "en"]
    return text + json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def parse_result(data: Any) -> dict[str, Any]:
    """Prüft die Antwort. Modelle ohne strukturierte Ausgabe liefern nur Text."""
    if isinstance(data, str):
        text = data.strip()
        return {
            "summary": text.split("\n", 1)[0][:MAX_SUMMARY],
            "diagnosis": text,
            "recommendation": None,
            "finding": None,
            "severity": None,
        }
    if not isinstance(data, dict):
        raise TypeError("Unexpected AI response")
    severity = data.get("severity")
    finding = data.get("finding")
    return {
        "summary": str(data.get("summary") or data.get("diagnosis") or "")[:MAX_SUMMARY],
        "diagnosis": str(data.get("diagnosis") or ""),
        "recommendation": str(data["recommendation"]) if data.get("recommendation") else None,
        "finding": finding if isinstance(finding, bool) else None,
        "severity": severity if severity in SEVERITIES else None,
    }


async def async_generate(
    hass: HomeAssistant, *, task_name: str, entity_id: str, instructions: str
) -> Any:
    """Ruft ai_task auf und gibt die erzeugten Daten zurück.

    ai_task wird erst hier importiert, damit CellScope ohne eingerichtete
    KI-Integration nichts davon lädt.
    """
    from homeassistant.components import ai_task

    result = await ai_task.async_generate_data(
        hass,
        task_name=task_name,
        entity_id=entity_id,
        instructions=instructions,
        structure=STRUCTURE,
    )
    return result.data
