"""Selection and measurement logic shared by the generator AND the tests.

One tested function per definition, so the generator that produces a claim rate and the test
that measures it cannot disagree about what a vehicle-month is (the mining estate shipped a
cascade that was silently empty because two hand-rolled copies of one selection differed).
"""

from __future__ import annotations

from datetime import date
from typing import Dict, Iterable, List, Tuple

from .common import add_days, d


def exposure_window(production_date: date, window: Tuple[date, date], lag_days: int = 30) -> Tuple[date, date]:
    """A vehicle is exposed to a field failure from lag_days after build until window end."""
    start = max(add_days(production_date, lag_days), window[0])
    end = window[1]
    return start, end


def exposure_months(production_date: date, window: Tuple[date, date], lag_days: int = 30) -> int:
    """The number of month-starts the vehicle is exposed for — literally the list the generator draws
    claims over, so the tests' denominator and the generator's draws cannot drift apart (a
    month-difference formula undercounted by one whenever exposure began exactly on the 1st)."""
    return len(month_starts(production_date, window, lag_days))


def month_starts(production_date: date, window: Tuple[date, date], lag_days: int = 30) -> List[date]:
    start, end = exposure_window(production_date, window, lag_days)
    out: List[date] = []
    y, m = start.year, start.month
    cur = date(y, m, 1)
    if cur < start:
        m += 1
        if m == 13:
            y, m = y + 1, 1
        cur = date(y, m, 1)
    while cur < end:
        out.append(cur)
        m += 1
        if m == 13:
            y, m = y + 1, 1
        cur = date(y, m, 1)
    return out


def split_before_after(vehicles: Iterable[Dict], cut_in: date) -> Tuple[List[Dict], List[Dict]]:
    before, after = [], []
    for v in vehicles:
        (after if d(v["production_date"]) >= cut_in else before).append(v)
    return before, after


def claim_rate(n_claims: int, vehicles: List[Dict], window: Tuple[date, date]) -> float:
    """Claims per vehicle-month. Zero exposure raises rather than dividing to a fake zero."""
    exposure = sum(exposure_months(d(v["production_date"]), window) for v in vehicles)
    if exposure == 0:
        raise ZeroDivisionError("no vehicle-months of exposure; rate is undefined, not zero")
    return n_claims / exposure


def poisson_z(observed: int, expected: float) -> float:
    """Standard deviations between an observed count and its Poisson expectation. A zero
    expectation raises: 'no exposure' is undefined, never zero."""
    import math
    if expected <= 0:
        raise ZeroDivisionError("expected count is zero; z is undefined")
    return (observed - expected) / math.sqrt(expected)
