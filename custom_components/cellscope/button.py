"""Knöpfe zum Starten und Abbrechen des begleiteten Kapazitätstests.

CellScope steuert nichts am Wechselrichter. Der Knopf merkt nur vor, dass die
nächste Entladung bis zum unteren Knie als Test ausgewertet wird. Die
Entladung selbst startet ein eigenes Skript oder eine Automation.
"""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import CellScopeConfigEntry, CellScopeCoordinator
from .entity import CellScopeEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CellScopeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Legt die Knöpfe eines Akkus an."""
    coordinator = entry.runtime_data
    entities: list[ButtonEntity] = [
        StartCapacityTestButton(coordinator),
        CancelCapacityTestButton(coordinator),
    ]
    # Nur mit gewählter AI-Task-Entität, sonst bleibt die KI-Diagnose aus
    if coordinator.ai_entity:
        entities.append(CreateDiagnosisButton(coordinator))
    async_add_entities(entities)


class StartCapacityTestButton(CellScopeEntity, ButtonEntity):
    """Startet den Kapazitätstest, wenn die Bedingungen erfüllt sind."""

    _attr_translation_key = "start_capacity_test"

    def __init__(self, coordinator: CellScopeCoordinator) -> None:
        """Initialisiert den Knopf."""
        super().__init__(coordinator, "start_capacity_test")

    async def async_press(self) -> None:
        """Prüft die Bedingungen und merkt den Test vor."""
        conditions = self.coordinator.test_conditions()
        if not conditions.possible:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="capacity_test_not_possible",
                translation_placeholders={"reasons": ", ".join(conditions.reasons)},
            )
        self.coordinator.arm_capacity_test()
        await self.coordinator.async_refresh()


class CancelCapacityTestButton(CellScopeEntity, ButtonEntity):
    """Bricht einen vorgemerkten Kapazitätstest ab."""

    _attr_translation_key = "cancel_capacity_test"

    def __init__(self, coordinator: CellScopeCoordinator) -> None:
        """Initialisiert den Knopf."""
        super().__init__(coordinator, "cancel_capacity_test")

    async def async_press(self) -> None:
        """Setzt den Test zurück."""
        self.coordinator.cancel_capacity_test()
        await self.coordinator.async_refresh()


class CreateDiagnosisButton(CellScopeEntity, ButtonEntity):
    """Lässt die gewählte AI-Task-Entität sofort eine Diagnose schreiben."""

    _attr_translation_key = "create_ai_diagnosis"

    def __init__(self, coordinator: CellScopeCoordinator) -> None:
        """Initialisiert den Knopf."""
        super().__init__(coordinator, "create_ai_diagnosis")

    async def async_press(self) -> None:
        """Erstellt die Diagnose; Fehler meldet der Coordinator mit Übersetzung."""
        await self.coordinator.async_create_diagnosis()
