"""Month arithmetic for scan windows. Months are ``YYYY-MM`` strings."""

from __future__ import annotations

import calendar
import datetime
from collections.abc import Iterator


def this_month() -> str:
    return datetime.date.today().strftime("%Y-%m")


def shift(month: str, n: int) -> str:
    """``month`` moved by ``n`` months (negative goes back)."""
    y, m = map(int, month.split("-"))
    k = y * 12 + (m - 1) + n
    return f"{k // 12}-{k % 12 + 1:02d}"


def months_ago(n: int) -> str:
    return shift(this_month(), -n)


def months(start: str, end: str) -> Iterator[str]:
    """Every month from ``start`` to ``end``, both included."""
    m = start
    while m <= end:
        yield m
        m = shift(m, 1)


def arxiv_range(start: str, end: str) -> tuple[str, str]:
    """arXiv ``submittedDate`` bounds covering whole months ``start`` to ``end``."""
    y, m = map(int, end.split("-"))
    last = calendar.monthrange(y, m)[1]
    return start.replace("-", "") + "010000", end.replace("-", "") + f"{last:02d}2359"


def windows(start: str, end: str, size: int = 6) -> list[tuple[str, str, str]]:
    """Consecutive ``size``-month windows from ``start`` to ``end`` as ``(label, first, last)``.

    The last window is cut at ``end``, so it may be shorter than the others.
    """
    out = []
    a = start
    while a <= end:
        b = min(shift(a, size - 1), end)
        out.append((f"{a} to {b}", a, b))
        a = shift(b, 1)
    return out
