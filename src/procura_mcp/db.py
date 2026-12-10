from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS rfqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    min_power_value REAL NOT NULL DEFAULT 1200.0,
    min_power_unit TEXT NOT NULL DEFAULT 'kW COP',
    eur_to_usd_rate REAL NOT NULL DEFAULT 1.10,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rfq_id INTEGER NOT NULL,
    supplier_code TEXT,
    power_value REAL,
    power_unit TEXT,
    price_amount REAL,
    currency TEXT,
    delivery_days INTEGER,
    warranty_months INTEGER,
    raw_text TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    source_file TEXT NOT NULL,
    source_excerpt TEXT NOT NULL,
    parsed_ok INTEGER NOT NULL DEFAULT 1,
    ingest_notes TEXT,
    created_at TEXT NOT NULL,
    price_usd REAL,
    status TEXT NOT NULL DEFAULT 'INGESTED',
    status_reason TEXT,
    duplicate_of_quote_id INTEGER,
    missing_fields TEXT,
    evaluated_at TEXT,
    FOREIGN KEY (rfq_id) REFERENCES rfqs(id)
);

CREATE TABLE IF NOT EXISTS rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rfq_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    field TEXT NOT NULL,
    operator TEXT NOT NULL,
    value TEXT NOT NULL,
    outcome TEXT NOT NULL,
    reason_template TEXT NOT NULL,
    is_builtin INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    FOREIGN KEY (rfq_id) REFERENCES rfqs(id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rfq_id INTEGER,
    quote_id INTEGER,
    rule_id INTEGER,
    event_type TEXT NOT NULL,
    outcome TEXT,
    details TEXT,
    source_reference TEXT,
    actor TEXT NOT NULL DEFAULT 'system',
    created_at TEXT NOT NULL,
    FOREIGN KEY (rfq_id) REFERENCES rfqs(id)
);

CREATE TRIGGER IF NOT EXISTS prevent_quote_delete
BEFORE DELETE ON quotes
BEGIN
    SELECT RAISE(ABORT, 'quotes table is append-only; deletions are prohibited');
END;

CREATE TRIGGER IF NOT EXISTS prevent_audit_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is immutable; deletions are prohibited');
END;

CREATE TRIGGER IF NOT EXISTS prevent_audit_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is immutable; updates are prohibited');
END;
"""


class Database:
    def __init__(self, db_path: str | Path = "procura.db") -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def fetch_one(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(query, params).fetchone()
            return dict(row) if row is not None else None

    def fetch_all(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]

    def execute_insert(self, query: str, params: tuple[Any, ...] = ()) -> int:
        with self.connect() as conn:
            cursor = conn.execute(query, params)
            conn.commit()
            if cursor.lastrowid is None:
                raise RuntimeError("Insert did not return a row id")
            return int(cursor.lastrowid)

    def execute_update(self, query: str, params: tuple[Any, ...] = ()) -> None:
        with self.connect() as conn:
            conn.execute(query, params)
            conn.commit()

    def log_event(
        self,
        event_type: str,
        rfq_id: int | None = None,
        quote_id: int | None = None,
        rule_id: int | None = None,
        outcome: str | None = None,
        details: str | None = None,
        source_reference: str | None = None,
        actor: str = "system",
    ) -> int:
        return self.execute_insert(
            """
            INSERT INTO audit_log (
                rfq_id, quote_id, rule_id, event_type, outcome, details, source_reference, actor, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rfq_id,
                quote_id,
                rule_id,
                event_type,
                outcome,
                details,
                source_reference,
                actor,
                utc_now_iso(),
            ),
        )

    def get_rfq(self, rfq_id: int) -> dict[str, Any]:
        rfq = self.fetch_one("SELECT * FROM rfqs WHERE id = ?", (rfq_id,))
        if rfq is None:
            raise ValueError(f"RFQ {rfq_id} not found")
        return rfq

    def get_quotes(self, rfq_id: int) -> list[dict[str, Any]]:
        return self.fetch_all(
            "SELECT * FROM quotes WHERE rfq_id = ? ORDER BY id ASC",
            (rfq_id,),
        )

    def get_rules(self, rfq_id: int, active_only: bool = True) -> list[dict[str, Any]]:
        if active_only:
            return self.fetch_all(
                "SELECT * FROM rules WHERE rfq_id = ? AND active = 1 ORDER BY is_builtin DESC, id ASC",
                (rfq_id,),
            )
        return self.fetch_all(
            "SELECT * FROM rules WHERE rfq_id = ? ORDER BY is_builtin DESC, id ASC",
            (rfq_id,),
        )

    def get_audit_trail(self, rfq_id: int) -> list[dict[str, Any]]:
        return self.fetch_all(
            "SELECT * FROM audit_log WHERE rfq_id = ? ORDER BY id ASC",
            (rfq_id,),
        )
