"""Small formatting helpers."""

from __future__ import annotations


def pct(v: float, nd: int = 1) -> str:
    return f"{100 * v:.{nd}f}%"


def num(v: float, nd: int = 0) -> str:
    return f"{v:,.{nd}f}"
