"""Shared primitives: deterministic RNG, ID minting, dates, sqlite helpers, envelopes.

Stdlib only. Every RNG is keyed by an explicit seed plus a string path so tables that join
to one another derive from one root (a claim's audit derives from the claim, etc.).
Python's salted hash() never appears in a seed derivation.
"""

from __future__ import annotations

import json
import random
import sqlite3
from datetime import date, datetime, timedelta
from hashlib import blake2b
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------- randomness
def stable_hash(key: str) -> int:
    return int.from_bytes(blake2b(key.encode(), digest_size=4).digest(), "big")


def rng_for(seed: int, *parts: str) -> random.Random:
    return random.Random((seed + stable_hash("|".join(parts))) & 0xFFFFFFFF)


def weighted_choice(rng: random.Random, options: Sequence[Tuple[Any, float]]) -> Any:
    total = sum(w for _, w in options)
    x = rng.random() * total
    for value, w in options:
        x -= w
        if x <= 0:
            return value
    return options[-1][0]


def lognormal_days(rng: random.Random, median: float, sigma: float, lo: int = 1, hi: int = 400) -> int:
    import math
    v = int(round(math.exp(math.log(median) + sigma * rng.gauss(0, 1))))
    return max(lo, min(hi, v))


# ---------------------------------------------------------------- ids
def mint(prefix: str, n: int, width: int) -> str:
    return f"{prefix}-{n:0{width}d}"


# ---------------------------------------------------------------- dates
def d(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def iso(x: date) -> str:
    return x.strftime("%Y-%m-%d")


def add_days(x: date, n: int) -> date:
    return x + timedelta(days=n)


def rand_date(rng: random.Random, start: date, end: date) -> date:
    span = (end - start).days
    return start + timedelta(days=rng.randint(0, max(0, span)))


# ---------------------------------------------------------------- sqlite
def connect(path: str, readonly: bool = False) -> sqlite3.Connection:
    if readonly:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def rows(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> List[Dict[str, Any]]:
    return [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]


def scalar(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> Any:
    r = conn.execute(sql, tuple(params)).fetchone()
    return None if r is None else r[0]


def insert_many(conn: sqlite3.Connection, table: str, records: List[Dict[str, Any]]) -> int:
    """Insert dicts; column order is taken from the first record. Returns rows written."""
    if not records:
        return 0
    cols = list(records[0].keys())
    placeholders = ",".join("?" for _ in cols)
    sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})"
    conn.executemany(sql, [tuple(r[c] for c in cols) for r in records])
    return len(records)


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return scalar(conn, "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name=?", (table,)) == 1


# ---------------------------------------------------------------- envelopes (back-end skill)
def envelope(success: bool, data: Any = None, **meta: Any) -> Dict[str, Any]:
    """Every generator step reports what it read and wrote. A failed lookup raises; it never
    returns an empty default, so 'not found' and 'nothing to do' are never the same branch."""
    return {"success": success, "data": data, "meta": meta}


class GenerationError(RuntimeError):
    """Raised when a prerequisite is missing. Never swallowed into an empty result."""


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise GenerationError(msg)


def dumps(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))
