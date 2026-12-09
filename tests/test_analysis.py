"""Tests für Zellranking und Ursachentrennung."""

from __future__ import annotations

import pytest

from custom_components.cellscope.analysis import CellCause, CellStatus, analyze


def _event(kind: str, deviations: list[float]) -> dict:
    reverse = kind == "upper_knee"
    order = sorted(range(len(deviations)), key=lambda i: deviations[i], reverse=reverse)
    return {
        "type": kind,
        "ranking": [i + 1 for i in order],
        "peak_deviation_mv": deviations,
    }


def _dev(cells: int, **cell_mv: float) -> list[float]:
    values = [0.0] * cells
    for key, mv in cell_mv.items():
        values[int(key[1:]) - 1] = mv
    return values


def test_no_events() -> None:
    """Ohne Ereignisse gibt es keine Aussage."""
    result = analyze([], 16, 5, 15)
    assert result.problem is None
    assert result.most_conspicuous is None
    assert all(c.status is None for c in result.cells)


@pytest.mark.parametrize("cells", [4, 16, 24])
def test_capacity_when_cell_leads_both_edges(cells: int) -> None:
    """Oben voraus und unten zuerst weg: Kapazität schwach."""
    events = [
        _event("upper_knee", _dev(cells, c2=40)),
        _event("lower_knee", _dev(cells, c2=-35)),
        _event("upper_knee", _dev(cells, c2=30)),
    ]
    result = analyze(events, cells, 5, 15)
    cell2 = result.cells[1]
    assert cell2.cause is CellCause.CAPACITY
    assert cell2.status is CellStatus.CONSPICUOUS
    assert cell2.rank_top == 1.0
    assert cell2.rank_bottom == 1.0
    assert cell2.lead_top_mv == 35.0
    assert result.most_conspicuous.cell == 2
    assert result.problem is True
    assert result.conspicuous_cells == [2]
    assert result.cells[0].cause is CellCause.NONE


def test_imbalance_when_cell_leads_top_only() -> None:
    """Oben voraus, unten im Mittelfeld oder sogar höher: nur Ladestand verschoben."""
    events = [
        _event("upper_knee", _dev(16, c7=20)),
        _event("lower_knee", _dev(16, c7=10, c3=-5)),
    ]
    cell7 = analyze(events, 16, 5, 15).cells[6]
    assert cell7.cause is CellCause.IMBALANCE
    assert cell7.status is CellStatus.WATCH


def test_imbalance_when_cell_lags_bottom_only() -> None:
    """Unten zuerst weg, oben unauffällig: Ladestand zu niedrig."""
    events = [_event("upper_knee", _dev(8)), _event("lower_knee", _dev(8, c5=-50))]
    cell5 = analyze(events, 8, 5, 15).cells[4]
    assert cell5.cause is CellCause.IMBALANCE
    assert cell5.status is CellStatus.CONSPICUOUS


def test_undetermined_without_other_edge() -> None:
    """Nur Ladeereignisse: Ursache noch unklar."""
    result = analyze([_event("upper_knee", _dev(16, c7=20))], 16, 5, 15)
    assert result.cells[6].cause is CellCause.UNDETERMINED
    assert result.cells[6].rank_bottom is None
    result = analyze([_event("lower_knee", _dev(16, c1=-20))], 16, 5, 15)
    assert result.cells[0].cause is CellCause.UNDETERMINED


def test_window_uses_latest_events_only() -> None:
    """Nur die letzten Ereignisse zählen, ältere Auffälligkeiten verschwinden."""
    events = [_event("upper_knee", _dev(4, c1=60))] + [
        _event("upper_knee", _dev(4)) for _ in range(3)
    ]
    assert analyze(events, 4, 3, 15).cells[0].status is CellStatus.OK
    assert analyze(events, 4, 4, 15).cells[0].status is CellStatus.WATCH


def test_events_with_other_cell_count_ignored() -> None:
    """Ereignisse aus einer früheren Zellanzahl werden übergangen."""
    events = [_event("upper_knee", _dev(8, c1=60))]
    result = analyze(events, 16, 5, 15)
    assert result.upper_events_used == 0
    assert result.problem is None
