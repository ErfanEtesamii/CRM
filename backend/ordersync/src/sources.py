"""Names of the enabled customer-order sources, without building any adapter."""
from __future__ import annotations

import os

from src.config import settings


def source_allowed(name: str) -> bool:
    """ORDERSYNC_SOURCES (comma list) limits which sources are polled; unset = all (original behaviour)."""
    raw = os.getenv("ORDERSYNC_SOURCES")
    return raw is None or name in {s.strip() for s in raw.split(",")}


def configured_source_names() -> list[str]:
    """Same names and order as main.build_engine() - kept equal by a test."""
    names = ["tapsishop", "digikala", "basalam", "farazhonar"]
    if settings.snappshop.enabled:
        names.append("snappshop")
    if settings.snappshop2.enabled:
        names.append("snappshop2")
    if settings.digikala2.enabled:
        names.append("digikala2")
    return [n for n in names if source_allowed(n)]
