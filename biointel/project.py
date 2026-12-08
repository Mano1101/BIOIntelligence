"""BIOINTELLIGENCE — project and analysis-history store.

One SQLite file per project. Every analysis is recorded with its module,
parameters, database versions and timestamp, so a result can be traced back
to what produced it (spec sections 23 and 24).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS sequences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    description TEXT,
    sequence TEXT NOT NULL,
    source TEXT,
    added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    title TEXT NOT NULL,
    subject TEXT,
    params_json TEXT,
    result_json TEXT,
    provenance TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER,
    path TEXT NOT NULL,
    kind TEXT,
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


class Project:
    """An open project file. Call close() when done."""

    def __init__(self, path: str, name: str = ""):
        self.path = os.path.abspath(path)
        new = not os.path.exists(self.path)
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        if new:
            self.set_meta("name", name or os.path.splitext(os.path.basename(self.path))[0])
            self.set_meta("created_at", _now())
            self.set_meta("schema_version", str(SCHEMA_VERSION))
        self.set_meta("opened_at", _now())
        self.db.commit()

    # ---------------------------------------------------------------- meta
    @property
    def name(self) -> str:
        return self.get_meta("name") or os.path.basename(self.path)

    @property
    def results_dir(self) -> str:
        d = os.path.join(os.path.dirname(self.path),
                         os.path.splitext(os.path.basename(self.path))[0] + "_results")
        os.makedirs(d, exist_ok=True)
        return d

    def get_meta(self, key: str, default: str = "") -> str:
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        self.db.execute("INSERT INTO meta(key,value) VALUES(?,?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
        self.db.commit()

    # ----------------------------------------------------------- sequences
    def add_sequence(self, name: str, kind: str, sequence: str,
                     description: str = "", source: str = "") -> int:
        cur = self.db.execute(
            "INSERT INTO sequences(name,kind,description,sequence,source,added_at) "
            "VALUES(?,?,?,?,?,?)", (name, kind, description, sequence, source, _now()))
        self.db.commit()
        return cur.lastrowid

    def sequences(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM sequences ORDER BY id DESC").fetchall()

    def get_sequence(self, seq_id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM sequences WHERE id=?", (seq_id,)).fetchone()

    def delete_sequence(self, seq_id: int) -> None:
        self.db.execute("DELETE FROM sequences WHERE id=?", (seq_id,))
        self.db.commit()

    # ------------------------------------------------------------ analyses
    def log_analysis(self, module: str, title: str, subject: str = "",
                     params: dict | None = None, result: dict | None = None,
                     provenance: str = "") -> int:
        cur = self.db.execute(
            "INSERT INTO analyses(module,title,subject,params_json,result_json,provenance,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (module, title, subject, json.dumps(params or {}, default=str),
             json.dumps(result or {}, default=str), provenance, _now()))
        self.db.commit()
        return cur.lastrowid

    def analyses(self, limit: int = 500) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM analyses ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    def get_analysis(self, analysis_id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM analyses WHERE id=?", (analysis_id,)).fetchone()

    # --------------------------------------------------------------- files
    def add_file(self, path: str, kind: str = "", analysis_id: int | None = None) -> int:
        cur = self.db.execute("INSERT INTO files(analysis_id,path,kind,created_at) VALUES(?,?,?,?)",
                              (analysis_id, path, kind, _now()))
        self.db.commit()
        return cur.lastrowid

    def files(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM files ORDER BY id DESC").fetchall()

    def counts(self) -> dict:
        def one(q):
            return self.db.execute(q).fetchone()[0]
        return {
            "sequences": one("SELECT COUNT(*) FROM sequences"),
            "analyses": one("SELECT COUNT(*) FROM analyses"),
            "files": one("SELECT COUNT(*) FROM files"),
        }

    def close(self) -> None:
        try:
            self.db.commit()
            self.db.close()
        except Exception:
            pass


def default_projects_dir() -> str:
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    base = docs if os.path.isdir(docs) else os.path.expanduser("~")
    d = os.path.join(base, "BIOINTELLIGENCE Projects")
    os.makedirs(d, exist_ok=True)
    return d
