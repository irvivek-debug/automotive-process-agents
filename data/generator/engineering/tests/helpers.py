"""Shared test helpers: read-only connections and the generator intent sidecar."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from typing import Any, Dict, List

_GEN_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _GEN_DIR not in sys.path:
    sys.path.insert(0, _GEN_DIR)

from engineering import config  # noqa: E402


def ro(path: str) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def q(conn: sqlite3.Connection, sql: str, params=()) -> List[Dict[str, Any]]:
    return [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]


def one(conn: sqlite3.Connection, sql: str, params=()):
    r = conn.execute(sql, tuple(params)).fetchone()
    return None if r is None else r[0]


def intent() -> Dict[str, Any]:
    with open(os.path.join(config.DATA_DIR, "engineering_gen_intent.json")) as f:
        return json.load(f)


def attach_all(conn: sqlite3.Connection) -> None:
    """Attach every estate DB to one connection so cross-DB joins read as plain SQL."""
    for alias, path in (("plm", config.PLANNING_DB), ("war", config.WARRANTY_DB), ("mes", config.MES_DB),
                        ("iot", config.IOT_DB), ("sup", config.SUPPLY_DB), ("eng", config.ENGINEERING_DB)):
        conn.execute(f"ATTACH DATABASE 'file:{path}?mode=ro' AS {alias}")


def estate() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:", uri=True)
    c.row_factory = sqlite3.Row
    attach_all(c)
    return c
