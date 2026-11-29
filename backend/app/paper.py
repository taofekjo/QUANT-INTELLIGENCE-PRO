from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = os.getenv("PAPER_DB_PATH", "/tmp/quant_intelligence_paper.sqlite3")
PAPER_FEE_BPS = max(0.0, float(os.getenv("PAPER_FEE_BPS", "6")))
PAPER_SLIPPAGE_BPS = max(0.0, float(os.getenv("PAPER_SLIPPAGE_BPS", "3")))

def _connect() -> sqlite3.Connection:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    return db

def initialize_paper_store() -> None:
    with _connect() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS paper_positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL CHECK(side IN ('LONG','SHORT')),
            quantity REAL NOT NULL CHECK(quantity > 0),
            entry_price REAL NOT NULL CHECK(entry_price > 0),
            opened_at TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('OPEN','CLOSED')),
            exit_price REAL,
            closed_at TEXT,
            realized_pnl REAL,
            gross_pnl REAL,
            fees_paid REAL NOT NULL DEFAULT 0,
            slippage_cost REAL NOT NULL DEFAULT 0
        )
        """)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(paper_positions)").fetchall()}
        for name, declaration in (("gross_pnl", "REAL"), ("fees_paid", "REAL NOT NULL DEFAULT 0"),
                                  ("slippage_cost", "REAL NOT NULL DEFAULT 0")):
            if name not in columns:
                db.execute(f"ALTER TABLE paper_positions ADD COLUMN {name} {declaration}")
        db.execute("CREATE INDEX IF NOT EXISTS idx_paper_status ON paper_positions(status)")

def _row(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)

def list_positions(status: str | None = None) -> list[dict[str, Any]]:
    with _connect() as db:
        if status:
            rows = db.execute("SELECT * FROM paper_positions WHERE status=? ORDER BY id DESC", (status,)).fetchall()
        else:
            rows = db.execute("SELECT * FROM paper_positions ORDER BY id DESC").fetchall()
        return [_row(x) for x in rows]

def open_position(symbol: str, side: str, quantity: float, entry_price: float) -> dict[str, Any]:
    symbol = symbol.strip().upper()
    side = side.upper()
    if not symbol or not (symbol.endswith("USDT") or symbol.endswith("-USDT")):
        raise ValueError("الرمز يجب أن يكون زوج USDT صالحاً")
    if side not in ("LONG", "SHORT"):
        raise ValueError("الاتجاه يجب أن يكون LONG أو SHORT")
    if quantity <= 0 or entry_price <= 0:
        raise ValueError("الكمية وسعر الدخول يجب أن يكونا أكبر من صفر")
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as db:
        cur = db.execute(
            "INSERT INTO paper_positions(symbol,side,quantity,entry_price,opened_at,status) VALUES(?,?,?,?,?,'OPEN')",
            (symbol, side, quantity, entry_price, now),
        )
        row = db.execute("SELECT * FROM paper_positions WHERE id=?", (cur.lastrowid,)).fetchone()
        return _row(row)

def close_position(position_id: int, exit_price: float) -> dict[str, Any]:
    if exit_price <= 0:
        raise ValueError("سعر الإغلاق يجب أن يكون أكبر من صفر")
    with _connect() as db:
        row = db.execute("SELECT * FROM paper_positions WHERE id=?", (position_id,)).fetchone()
        if row is None:
            raise LookupError("المركز غير موجود")
        if row["status"] != "OPEN":
            raise ValueError("المركز مغلق بالفعل")
        direction = 1 if row["side"] == "LONG" else -1
        gross_pnl = (exit_price - row["entry_price"]) * row["quantity"] * direction
        entry_notional = row["entry_price"] * row["quantity"]
        exit_notional = exit_price * row["quantity"]
        fees = (entry_notional + exit_notional) * PAPER_FEE_BPS / 10000.0
        slippage = (entry_notional + exit_notional) * PAPER_SLIPPAGE_BPS / 10000.0
        net_pnl = gross_pnl - fees - slippage
        now = datetime.now(timezone.utc).isoformat()
        cur = db.execute(
            "UPDATE paper_positions SET status='CLOSED',exit_price=?,closed_at=?,realized_pnl=?,gross_pnl=?,fees_paid=?,slippage_cost=? WHERE id=? AND status='OPEN'",
            (exit_price, now, net_pnl, gross_pnl, fees, slippage, position_id),
        )
        if cur.rowcount != 1:
            raise ValueError("المركز أُغلق بالفعل أو جرى إغلاقه بطلب متزامن")
        return _row(db.execute("SELECT * FROM paper_positions WHERE id=?", (position_id,)).fetchone())

def paper_summary() -> dict[str, Any]:
    with _connect() as db:
        row = db.execute("""
            SELECT
              SUM(CASE WHEN status='OPEN' THEN 1 ELSE 0 END) AS open_count,
              SUM(CASE WHEN status='CLOSED' THEN 1 ELSE 0 END) AS closed_count,
              COALESCE(SUM(CASE WHEN status='CLOSED' THEN realized_pnl ELSE 0 END),0) AS realized_pnl,
              COALESCE(SUM(CASE WHEN status='CLOSED' THEN gross_pnl ELSE 0 END),0) AS gross_pnl,
              COALESCE(SUM(CASE WHEN status='CLOSED' THEN fees_paid ELSE 0 END),0) AS fees_paid,
              COALESCE(SUM(CASE WHEN status='CLOSED' THEN slippage_cost ELSE 0 END),0) AS slippage_cost
            FROM paper_positions
        """).fetchone()
        return dict(row)
