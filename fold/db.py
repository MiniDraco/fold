"""SQLite storage layer. Single-file DB with WAL for concurrent node access."""
from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Iterator

from . import config

_local = threading.local()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def conn() -> sqlite3.Connection:
    """One connection per thread (FastAPI worker / node loop)."""
    c = getattr(_local, "conn", None)
    if c is None:
        c = _local.conn = _connect()
    return c


@contextmanager
def tx() -> Iterator[sqlite3.Connection]:
    """Immediate-mode transaction; serializes writers across threads/processes."""
    c = conn()
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def now() -> float:
    return time.time()


SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    account_id   TEXT PRIMARY KEY,
    api_key      TEXT UNIQUE NOT NULL,
    gas_balance  INTEGER NOT NULL DEFAULT 0,
    created_at   REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS nodes (
    node_id      TEXT PRIMARY KEY,
    account_id   TEXT NOT NULL REFERENCES accounts(account_id),
    name         TEXT NOT NULL,
    model        TEXT NOT NULL,
    runner       TEXT NOT NULL,
    reputation   REAL NOT NULL,
    probes_done  INTEGER NOT NULL DEFAULT 0,
    jobs_done    INTEGER NOT NULL DEFAULT 0,
    last_seen    REAL NOT NULL,
    created_at   REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    job_id        TEXT PRIMARY KEY,
    account_id    TEXT REFERENCES accounts(account_id),  -- NULL => protocol/honeypot
    model         TEXT NOT NULL,
    prompt        TEXT NOT NULL,
    max_tokens    INTEGER NOT NULL,
    status        TEXT NOT NULL,
    is_probe      INTEGER NOT NULL DEFAULT 0,
    honeypot_id   TEXT,                 -- FK into honeypots when is_probe=1
    gas_cost      INTEGER NOT NULL DEFAULT 0,
    reward        INTEGER,
    output        TEXT,
    claimed_by    TEXT REFERENCES nodes(node_id),
    lease_expires REAL,
    created_at    REAL NOT NULL,
    completed_at  REAL
);
CREATE INDEX IF NOT EXISTS idx_jobs_pool ON jobs(status, model, created_at);

-- Honeypot probes: prompts with a deterministic, cheaply-checkable answer.
CREATE TABLE IF NOT EXISTS honeypots (
    honeypot_id TEXT PRIMARY KEY,
    prompt      TEXT NOT NULL,
    check_type  TEXT NOT NULL,   -- "exact" | "contains" | "regex"
    answer      TEXT NOT NULL,
    max_tokens  INTEGER NOT NULL DEFAULT 32
);

-- Append-only audit of every gas movement.
CREATE TABLE IF NOT EXISTS ledger (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT,
    job_id     TEXT,
    delta      INTEGER NOT NULL,
    reason     TEXT NOT NULL,
    at         REAL NOT NULL
);
"""


def init_db() -> None:
    c = conn()
    c.executescript(SCHEMA)
