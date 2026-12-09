"""Filter für einzelne unplausible Zellspannungen.

Manche BMS liefern gelegentlich einen einzelnen falschen Messwert für eine
Zelle, z. B. 2,87 V, während alle anderen Zellen bei 3,33 V liegen und kein
Strom fließt. Solche Ausreißer würden Minimalwerte, Ereignisse und die
Innenwiderstandsmessung verfälschen.

Regel: Springt eine Zelle gegenüber ihrem letzten übernommenen Wert um mehr
als ``jump_v``, während sich der Median aller Zellen kaum bewegt, wird der
neue Wert zunächst zurückgehalten und der letzte Wert weiterverwendet. Bleibt
der Sprung länger als ``confirm`` bestehen, gilt er als echt und wird
übernommen. Sprünge, die alle Zellen gemeinsam machen (Laststufen), und
langsame Abfälle einzelner Zellen am unteren Knie gehen ungefiltert durch.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from statistics import median

SPIKE_JUMP_V = 0.15
SPIKE_MEDIAN_STABLE_V = 0.05
SPIKE_CONFIRM = timedelta(seconds=90)


class SpikeFilter:
    """Hält einzelne Zellsprünge zurück, bis sie sich bestätigen."""

    def __init__(
        self,
        jump_v: float = SPIKE_JUMP_V,
        median_stable_v: float = SPIKE_MEDIAN_STABLE_V,
        confirm: timedelta = SPIKE_CONFIRM,
    ) -> None:
        """Legt die Schwellen fest."""
        self.jump_v = jump_v
        self.median_stable_v = median_stable_v
        self.confirm = confirm
        self.filtered_count = 0
        self.last_filtered: dict[str, object] | None = None
        self._accepted: list[float] | None = None
        self._accepted_median: float | None = None
        self._pending_since: dict[int, datetime] = {}

    def filter(self, now: datetime, cells: Sequence[float | None]) -> list[float | None]:
        """Gibt die Zellwerte mit zurückgehaltenen Ausreißern zurück."""
        if any(v is None for v in cells):
            return list(cells)
        values = [v for v in cells if v is not None]
        if self._accepted is None or len(self._accepted) != len(values):
            self._accept(values)
            return list(values)

        mid = median(values)
        assert self._accepted_median is not None
        median_stable = abs(mid - self._accepted_median) <= self.median_stable_v
        result = list(values)
        for index, value in enumerate(values):
            previous = self._accepted[index]
            if not median_stable or abs(value - previous) <= self.jump_v:
                self._pending_since.pop(index, None)
                continue
            since = self._pending_since.setdefault(index, now)
            if now - since >= self.confirm:
                self._pending_since.pop(index, None)
                continue
            if since == now:
                self.filtered_count += 1
                self.last_filtered = {
                    "time": now.isoformat(),
                    "cell": index + 1,
                    "value_v": value,
                    "kept_v": previous,
                }
            result[index] = previous
        self._accept(result)
        return result

    def _accept(self, values: list[float]) -> None:
        self._accepted = list(values)
        self._accepted_median = median(values)
