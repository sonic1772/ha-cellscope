"""Tests für den Ausreißer-Filter der Zellspannungen."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.cellscope.spike import SpikeFilter

T0 = datetime(2026, 12, 7, 19, 59, tzinfo=UTC)
NORMAL = [3.33] * 16


def _with(cell: int, value: float, base: list[float] = NORMAL) -> list[float]:
    cells = list(base)
    cells[cell - 1] = value
    return cells


def test_single_spike_is_held_back() -> None:
    """Ein einzelner Einbruch einer Zelle wird durch den letzten Wert ersetzt."""
    f = SpikeFilter()
    assert f.filter(T0, NORMAL) == NORMAL
    out = f.filter(T0 + timedelta(seconds=30), _with(7, 2.868))
    assert out[6] == 3.33
    assert f.filtered_count == 1
    assert f.last_filtered is not None
    assert f.last_filtered["cell"] == 7
    assert f.last_filtered["value_v"] == 2.868
    # Wert normalisiert sich, nichts bleibt hängen
    assert f.filter(T0 + timedelta(seconds=60), NORMAL) == NORMAL
    assert f.filtered_count == 1


def test_repeated_reads_of_same_spike_count_once() -> None:
    """Liest der Coordinator denselben Ausreißer mehrfach, zählt er einmal."""
    f = SpikeFilter()
    f.filter(T0, NORMAL)
    f.filter(T0 + timedelta(seconds=5), _with(7, 2.868))
    out = f.filter(T0 + timedelta(seconds=30), _with(7, 2.868))
    assert out[6] == 3.33
    assert f.filtered_count == 1


def test_persistent_jump_is_accepted() -> None:
    """Ein Sprung, der länger als die Bestätigungszeit bleibt, ist echt."""
    f = SpikeFilter()
    f.filter(T0, NORMAL)
    f.filter(T0 + timedelta(seconds=30), _with(3, 3.0))
    f.filter(T0 + timedelta(seconds=60), _with(3, 3.0))
    out = f.filter(T0 + timedelta(seconds=120), _with(3, 3.0))
    assert out[2] == 3.0
    assert f.filter(T0 + timedelta(seconds=150), _with(3, 3.0))[2] == 3.0


def test_load_step_of_all_cells_passes() -> None:
    """Fallen alle Zellen gemeinsam (Laststufe), wird nichts gefiltert."""
    f = SpikeFilter()
    f.filter(T0, NORMAL)
    loaded = [3.10] * 16
    assert f.filter(T0 + timedelta(seconds=5), loaded) == loaded
    assert f.filtered_count == 0


def test_gradual_knee_dive_passes() -> None:
    """Eine Zelle, die am unteren Knie schrittweise abfällt, geht durch."""
    f = SpikeFilter()
    base = [3.10] * 16
    f.filter(T0, base)
    value = 3.10
    for step in range(1, 8):
        value -= 0.05
        out = f.filter(T0 + timedelta(seconds=30 * step), _with(5, value, base))
        assert out[4] == value
    assert f.filtered_count == 0


def test_missing_values_and_cell_count_change() -> None:
    """Fehlende Werte gehen unverändert durch, neue Zellanzahl setzt zurück."""
    f = SpikeFilter()
    with_none: list[float | None] = [None, *NORMAL[1:]]
    assert f.filter(T0, with_none) == with_none
    assert f.filter(T0, NORMAL) == NORMAL
    eight = [3.0] * 8
    assert f.filter(T0 + timedelta(seconds=5), eight) == eight
