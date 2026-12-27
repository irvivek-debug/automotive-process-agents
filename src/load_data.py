"""Job task: run the simulator in a temporary folder and save its tables to Unity Catalog."""
from __future__ import annotations

import argparse
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

NAME = re.compile(r"[A-Za-z0-9_-]+")


def simulate(root: Path, work: Path) -> Path:
    """The simulator deletes and rewrites its databases, so it only ever runs on a copy."""
    for folder in ("scripts", "data"):
        shutil.copytree(root / folder, work / folder, ignore=shutil.ignore_patterns("*.db", "__pycache__"))
    data = work / "data"
    subprocess.run([sys.executable, "../scripts/generate_automotive_data.py"], cwd=data, check=True)
    subprocess.run([sys.executable, "scripts/generate_engineering_layer.py"], cwd=work, check=True)
    return data


def read_tables(data: Path) -> dict:
    from save_tables import typed
    out = {}
    for db in sorted(data.glob("*.db")):
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall():
            rows = [dict(r) for r in con.execute(f'SELECT * FROM "{name}"')]
            if name in out:
                raise ValueError(f"two databases hold a table called {name}")
            if rows:
                out[name] = typed(rows)
        con.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    for a in ("--catalog", "--schema", "--root"):
        ap.add_argument(a, required=True)
    a = ap.parse_args()
    if not (NAME.fullmatch(a.catalog) and NAME.fullmatch(a.schema)):
        raise SystemExit("catalog or schema name has characters that are not allowed")
    root = Path(a.root)
    sys.path.insert(0, str(root / "src"))
    from pyspark.sql import SparkSession
    from save_tables import save
    spark = SparkSession.builder.getOrCreate()
    spark.sql(f"USE CATALOG `{a.catalog}`")
    spark.sql(f"USE SCHEMA `{a.schema}`")
    with tempfile.TemporaryDirectory() as tmp:
        save(spark, read_tables(simulate(root, Path(tmp))))


if __name__ == "__main__":
    main()
