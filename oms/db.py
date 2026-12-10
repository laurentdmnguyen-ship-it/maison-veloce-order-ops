"""SQLite storage for the mock OMS: schema, connection and the simulated clock."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

# The whole simulation runs at a fixed point in time (peak season), so seeds, scenarios
# and evals are reproducible. Stored in the `meta` table and read back by the service.
DEFAULT_NOW = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE customers (
    id TEXT PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    language TEXT NOT NULL,
    country TEXT NOT NULL,
    tier TEXT NOT NULL CHECK (tier IN ('standard', 'vic'))
);

CREATE TABLE locations (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('warehouse', 'store')),
    region TEXT NOT NULL CHECK (region IN ('EU', 'US')),
    city TEXT NOT NULL,
    country TEXT NOT NULL,
    ships_to_customers INTEGER NOT NULL,
    ship_cost_eur REAL NOT NULL,
    lead_time_days INTEGER NOT NULL
);

CREATE TABLE products (
    sku TEXT PRIMARY KEY,
    model TEXT NOT NULL,
    colour TEXT NOT NULL,
    size TEXT NOT NULL,
    name TEXT NOT NULL,
    price_eur REAL NOT NULL
);

CREATE TABLE inventory_positions (
    sku TEXT NOT NULL REFERENCES products(sku),
    location_id TEXT NOT NULL REFERENCES locations(id),
    on_hand INTEGER NOT NULL CHECK (on_hand >= 0),
    reserved INTEGER NOT NULL DEFAULT 0 CHECK (reserved >= 0),
    PRIMARY KEY (sku, location_id),
    CHECK (reserved <= on_hand)
);

CREATE TABLE orders (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    channel TEXT NOT NULL CHECK (channel IN ('web', 'store', 'wholesale')),
    status TEXT NOT NULL,
    region TEXT NOT NULL,
    ship_city TEXT NOT NULL,
    ship_country TEXT NOT NULL,
    shipping_method TEXT NOT NULL CHECK (shipping_method IN ('standard', 'express')),
    promised_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE fulfilments (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    location_id TEXT NOT NULL REFERENCES locations(id),
    status TEXT NOT NULL,
    carrier TEXT,
    tracking_number TEXT,
    created_at TEXT NOT NULL,
    shipped_at TEXT,
    delivered_at TEXT
);

CREATE TABLE order_lines (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    line_no INTEGER NOT NULL,
    sku TEXT NOT NULL REFERENCES products(sku),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_eur REAL NOT NULL,
    personalised INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    fulfilment_id TEXT REFERENCES fulfilments(id),
    reserved_qty INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE returns (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    order_line_id TEXT NOT NULL REFERENCES order_lines(id),
    quantity INTEGER NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL,
    exchange_order_id TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE refunds (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    return_id TEXT REFERENCES returns(id),
    amount_eur REAL NOT NULL CHECK (amount_eur > 0),
    status TEXT NOT NULL CHECK (status IN ('issued', 'pending_approval', 'rejected')),
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE order_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL REFERENCES orders(id),
    author TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,
    tool TEXT NOT NULL,
    tool_call_id TEXT,
    entity TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    payload TEXT NOT NULL,
    outcome TEXT NOT NULL
);

CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_lines_order ON order_lines(order_id);
CREATE INDEX idx_fulfilments_order ON fulfilments(order_id);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), isolation_level=None)  # explicit transactions
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_schema(conn: sqlite3.Connection, now: datetime = DEFAULT_NOW) -> None:
    conn.executescript(SCHEMA)
    conn.execute("INSERT INTO meta VALUES ('now', ?)", (now.isoformat(),))


def copy_db(src: str | Path, dst: str | Path) -> Path:
    """Fresh copy of a seeded database (used by demos and each eval trial)."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    return dst
