"""Gemeinsame Fixtures."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cellscope.const import (
    CONF_CAPACITY_AH,
    CONF_CELL_COUNT,
    CONF_CELL_ENTITIES,
    CONF_CHEMISTRY,
    CONF_CURRENT_ENTITY,
    CONF_INVERT_CURRENT,
    CONF_LOWER_KNEE_V,
    CONF_MIN_LOAD_STEP_C,
    CONF_REST_CURRENT_A,
    CONF_UPPER_KNEE_V,
    DOMAIN,
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Aktiviert Custom Integrations in allen Tests."""


def cell_ids(prefix: str, count: int) -> list[str]:
    """Entitäts-IDs für `count` Zellen."""
    return [f"sensor.{prefix}_cell_{i}" for i in range(1, count + 1)]


def set_cells(hass: HomeAssistant, prefix: str, volts: list[float], current: float) -> None:
    """Setzt Zellspannungen und Strom eines Testakkus."""
    for entity_id, value in zip(cell_ids(prefix, len(volts)), volts, strict=True):
        hass.states.async_set(
            entity_id, str(value), {"unit_of_measurement": "V", "device_class": "voltage"}
        )
    hass.states.async_set(
        f"sensor.{prefix}_current",
        str(current),
        {"unit_of_measurement": "A", "device_class": "current"},
    )


def make_entry(
    prefix: str = "akku1",
    cells: int = 16,
    capacity: float = 105.0,
    balancer: str | None = None,
    **extra: object,
) -> MockConfigEntry:
    """Config Entry für einen Testakku beliebiger Größe."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=prefix,
        data={
            "name": prefix,
            CONF_CHEMISTRY: "lifepo4",
            CONF_CELL_COUNT: cells,
            CONF_CAPACITY_AH: capacity,
            CONF_CELL_ENTITIES: cell_ids(prefix, cells),
            CONF_CURRENT_ENTITY: f"sensor.{prefix}_current",
            **({"balancer_entity": balancer} if balancer else {}),
            **extra,
        },
        options={
            CONF_UPPER_KNEE_V: 3.40,
            CONF_LOWER_KNEE_V: 3.10,
            CONF_REST_CURRENT_A: 0.5,
            CONF_MIN_LOAD_STEP_C: 0.15,
            CONF_INVERT_CURRENT: False,
        },
    )
