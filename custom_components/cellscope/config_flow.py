"""Einrichtungsdialog für CellScope.

Jeder Akku ist ein eigener Config Entry. Zellanzahl, Kapazität, Chemie und
Schwellen werden pro Akku eingetragen; nichts ist im Code festgelegt.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .autodetect import suggest_entities
from .const import (
    CHEMISTRY_DEFAULTS,
    CONF_AI_AUTO,
    CONF_AI_TASK_ENTITY,
    CONF_ANALYSIS_WINDOW,
    CONF_BALANCER_ENTITY,
    CONF_CAPACITY_AH,
    CONF_CELL_COUNT,
    CONF_CELL_ENTITIES,
    CONF_CHEMISTRY,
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
    DEFAULT_REST_CURRENT_A,
    DEFAULT_STANDBY_CURRENT_A,
    DEFAULT_TEST_SEASON_END,
    DEFAULT_TEST_SEASON_START,
    DOMAIN,
    MAX_CAPACITY_AH,
    MAX_CELLS,
    MIN_CAPACITY_AH,
    MIN_CELLS,
    Chemistry,
)
from .coordinator import CellScopeConfigEntry

_ENTITY_KEYS = (
    CONF_CELL_ENTITIES,
    CONF_CURRENT_ENTITY,
    CONF_SOC_ENTITY,
    CONF_TEMPERATURE_ENTITIES,
    CONF_BALANCER_ENTITY,
)


def _size_fields(defaults: dict[str, Any]) -> dict[vol.Marker, Any]:
    return {
        vol.Required(
            CONF_CELL_COUNT, default=defaults.get(CONF_CELL_COUNT, 16)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=MIN_CELLS, max=MAX_CELLS, step=1, mode=selector.NumberSelectorMode.BOX
            )
        ),
        vol.Required(
            CONF_CAPACITY_AH, default=defaults.get(CONF_CAPACITY_AH, 100)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=MIN_CAPACITY_AH,
                max=MAX_CAPACITY_AH,
                step=0.1,
                unit_of_measurement="Ah",
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
    }


def _entity_fields(defaults: dict[str, Any]) -> dict[vol.Marker, Any]:
    def opt(key: str) -> vol.Optional:
        value = defaults.get(key)
        return vol.Optional(key, description={"suggested_value": value} if value else None)

    return {
        vol.Required(
            CONF_CELL_ENTITIES, default=defaults.get(CONF_CELL_ENTITIES, [])
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(
                domain="sensor", device_class=SensorDeviceClass.VOLTAGE, multiple=True
            )
        ),
        vol.Required(
            CONF_CURRENT_ENTITY, default=defaults.get(CONF_CURRENT_ENTITY, vol.UNDEFINED)
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.CURRENT)
        ),
        opt(CONF_SOC_ENTITY): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.BATTERY)
        ),
        opt(CONF_TEMPERATURE_ENTITIES): selector.EntitySelector(
            selector.EntitySelectorConfig(
                domain="sensor", device_class=SensorDeviceClass.TEMPERATURE, multiple=True
            )
        ),
        opt(CONF_BALANCER_ENTITY): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["binary_sensor", "switch", "sensor"])
        ),
    }


def _month_selector() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(min=1, max=12, step=1, mode=selector.NumberSelectorMode.BOX)
    )


class CellScopeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config Flow: ein Durchlauf richtet genau einen Akku ein."""

    VERSION = 1
    MINOR_VERSION = 1

    def __init__(self) -> None:
        """Initialisiert den Flow."""
        self._basics: dict[str, Any] = {}

    def _validate_entities(self, user_input: dict[str, Any], cell_count: int) -> dict[str, str]:
        """Prüft die Zuordnung, bevor der Akku angelegt wird."""
        errors: dict[str, str] = {}
        cells: list[str] = user_input.get(CONF_CELL_ENTITIES, [])
        if len(cells) != cell_count:
            errors[CONF_CELL_ENTITIES] = "cell_count_mismatch"
        elif len(set(cells)) != len(cells):
            errors[CONF_CELL_ENTITIES] = "duplicate_cells"
        else:
            for key in _ENTITY_KEYS:
                value = user_input.get(key)
                ids = value if isinstance(value, list) else [value] if value else []
                if any(self.hass.states.get(e) is None for e in ids):
                    errors[key] = "entity_not_found"
        return errors

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Schritt 1: Name, Chemie, Zellanzahl und Kapazität."""
        if user_input is not None:
            self._basics = {
                **user_input,
                CONF_CELL_COUNT: int(user_input[CONF_CELL_COUNT]),
                CONF_CAPACITY_AH: float(user_input[CONF_CAPACITY_AH]),
            }
            return await self.async_step_entities()

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(CONF_CHEMISTRY, default=Chemistry.LIFEPO4): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[c.value for c in Chemistry],
                        translation_key=CONF_CHEMISTRY,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                **_size_fields({}),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_entities(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Schritt 2: Quell-Entitäten zuordnen."""
        cell_count = self._basics[CONF_CELL_COUNT]
        errors: dict[str, str] = {}
        if user_input is not None:
            self._async_abort_entries_match({CONF_CURRENT_ENTITY: user_input[CONF_CURRENT_ENTITY]})
            errors = self._validate_entities(user_input, cell_count)
            if not errors:
                defaults = CHEMISTRY_DEFAULTS[Chemistry(self._basics[CONF_CHEMISTRY])]
                return self.async_create_entry(
                    title=self._basics[CONF_NAME],
                    data={**self._basics, **user_input},
                    options={
                        CONF_UPPER_KNEE_V: defaults.upper_knee_v,
                        CONF_LOWER_KNEE_V: defaults.lower_knee_v,
                        CONF_REST_CURRENT_A: DEFAULT_REST_CURRENT_A,
                        CONF_MIN_LOAD_STEP_C: DEFAULT_MIN_LOAD_STEP_C,
                        CONF_INVERT_CURRENT: False,
                        CONF_ANALYSIS_WINDOW: DEFAULT_ANALYSIS_WINDOW,
                        CONF_DEVIATION_THRESHOLD_MV: DEFAULT_DEVIATION_THRESHOLD_MV,
                        CONF_TEST_SEASON_START: DEFAULT_TEST_SEASON_START,
                        CONF_TEST_SEASON_END: DEFAULT_TEST_SEASON_END,
                    },
                )

        return self.async_show_form(
            step_id="entities",
            data_schema=vol.Schema(
                _entity_fields(user_input or suggest_entities(self.hass, cell_count))
            ),
            errors=errors,
            description_placeholders={"cell_count": str(cell_count)},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Akkugröße und Zuordnung nachträglich ändern."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            cell_count = int(user_input[CONF_CELL_COUNT])
            errors = self._validate_entities(user_input, cell_count)
            if not errors:
                data = {k: v for k, v in entry.data.items() if k not in _ENTITY_KEYS}
                data.update(user_input)
                data[CONF_CELL_COUNT] = cell_count
                data[CONF_CAPACITY_AH] = float(user_input[CONF_CAPACITY_AH])
                return self.async_update_reload_and_abort(entry, data=data)

        defaults = user_input or dict(entry.data)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema({**_size_fields(defaults), **_entity_fields(defaults)}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: CellScopeConfigEntry) -> OptionsFlow:
        """Options Flow für die Schwellen."""
        return CellScopeOptionsFlow()


class CellScopeOptionsFlow(OptionsFlowWithReload):
    """Schwellen der Ereigniserkennung pro Akku."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Schwellen bearbeiten."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_LOWER_KNEE_V] >= user_input[CONF_UPPER_KNEE_V]:
                errors["base"] = "knee_order"
            else:
                for key in (
                    CONF_ANALYSIS_WINDOW,
                    CONF_TEST_SEASON_START,
                    CONF_TEST_SEASON_END,
                    CONF_FULL_CHARGE_INTERVAL_DAYS,
                ):
                    user_input[key] = int(user_input[key])
                return self.async_create_entry(data=user_input)

        def volt(key: str) -> tuple[vol.Required, selector.NumberSelector]:
            return vol.Required(key), selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1.0,
                    max=5.0,
                    step=0.005,
                    unit_of_measurement="V",
                    mode=selector.NumberSelectorMode.BOX,
                )
            )

        upper = volt(CONF_UPPER_KNEE_V)
        lower = volt(CONF_LOWER_KNEE_V)
        schema = vol.Schema(
            {
                upper[0]: upper[1],
                lower[0]: lower[1],
                vol.Required(CONF_REST_CURRENT_A): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.0,
                        max=50.0,
                        step=0.1,
                        unit_of_measurement="A",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(CONF_STANDBY_CURRENT_A): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.0,
                        max=20.0,
                        step=0.01,
                        unit_of_measurement="A",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(CONF_MIN_LOAD_STEP_C): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.01,
                        max=2.0,
                        step=0.01,
                        unit_of_measurement="C",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(CONF_INVERT_CURRENT): selector.BooleanSelector(),
                vol.Required(CONF_ANALYSIS_WINDOW): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1, max=50, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(CONF_TEST_SEASON_START): _month_selector(),
                vol.Required(CONF_TEST_SEASON_END): _month_selector(),
                vol.Required(CONF_DEVIATION_THRESHOLD_MV): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1,
                        max=500,
                        step=1,
                        unit_of_measurement="mV",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Optional(CONF_AI_TASK_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="ai_task")
                ),
                vol.Required(CONF_AI_AUTO): selector.BooleanSelector(),
                vol.Required(CONF_FULL_CHARGE_INTERVAL_DAYS): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1,
                        max=365,
                        step=1,
                        unit_of_measurement="d",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema,
                user_input
                or {
                    CONF_ANALYSIS_WINDOW: DEFAULT_ANALYSIS_WINDOW,
                    CONF_DEVIATION_THRESHOLD_MV: DEFAULT_DEVIATION_THRESHOLD_MV,
                    CONF_TEST_SEASON_START: DEFAULT_TEST_SEASON_START,
                    CONF_TEST_SEASON_END: DEFAULT_TEST_SEASON_END,
                    CONF_FULL_CHARGE_INTERVAL_DAYS: DEFAULT_FULL_CHARGE_INTERVAL_DAYS,
                    CONF_STANDBY_CURRENT_A: DEFAULT_STANDBY_CURRENT_A,
                    CONF_AI_AUTO: True,
                    **self.config_entry.options,
                },
            ),
            errors=errors,
            description_placeholders={"standby_suggestion": self._standby_suggestion()},
        )

    def _standby_suggestion(self) -> str:
        """Ruhestrom-Vorschlag aus den Messungen, sonst ein Strich."""
        coordinator = getattr(self.config_entry, "runtime_data", None)
        capacity = getattr(coordinator, "capacity", None)
        value = capacity.standby_suggestion() if capacity else None
        return f"{value:.2f} A" if value is not None else "–"
