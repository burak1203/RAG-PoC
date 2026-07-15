"""SQLite yapısal katman (v2). Şema pgvector/PostgreSQL'e birebir taşınır."""
import logging
import sqlite3
from datetime import datetime, timezone
from typing import List, Optional

from bom import BomItem
from config import SQLITE_PATH

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id      TEXT PRIMARY KEY,      -- ikn::dosyaadı-slug
    ikn         TEXT NOT NULL,
    kind        TEXT,                  -- sartname | cetvel | genel
    source_path TEXT,
    ingested_at TEXT
);
CREATE TABLE IF NOT EXISTS bom_items (
    id             TEXT PRIMARY KEY,   -- ikn::slug
    ikn            TEXT NOT NULL,
    sira_no        INTEGER,
    name           TEXT NOT NULL,
    slug           TEXT NOT NULL,
    unit           TEXT,
    quantity       INTEGER,
    source         TEXT NOT NULL,      -- cetvel | virtual_table | virtual_llm
    spec_available INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_bom_ikn_slug ON bom_items(ikn, slug);
"""


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def upsert_document(conn, doc_id: str, ikn: str, kind: str, path: str) -> None:
    conn.execute(
        """INSERT INTO documents VALUES(?,?,?,?,?)
           ON CONFLICT(doc_id) DO UPDATE SET kind=excluded.kind,
             source_path=excluded.source_path, ingested_at=excluded.ingested_at""",
        (doc_id, ikn, kind, path, datetime.now(timezone.utc).isoformat()))
    conn.commit()


def upsert_bom(conn, ikn: str, items: List[BomItem]) -> int:
    rows = [(f"{ikn}::{it.slug}", ikn, it.sira_no, it.name, it.slug,
             it.unit, it.quantity, it.source) for it in items]
    conn.executemany(
        """INSERT INTO bom_items(id, ikn, sira_no, name, slug, unit, quantity, source)
           VALUES(?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET name=excluded.name, unit=excluded.unit,
             quantity=excluded.quantity, source=excluded.source,
             sira_no=excluded.sira_no""", rows)
    conn.commit()
    return len(rows)


def mark_spec_available(conn, ikn: str, slugs: List[str]) -> int:
    if not slugs:
        return 0
    q = ",".join("?" * len(slugs))
    cur = conn.execute(
        f"UPDATE bom_items SET spec_available=1 WHERE ikn=? AND slug IN ({q})",
        [ikn, *slugs])
    conn.commit()
    return cur.rowcount


def get_item(conn, ikn: str, slug: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM bom_items WHERE ikn=? AND slug=?",
                        (ikn, slug)).fetchone()


def all_items(conn, ikn: str) -> List[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM bom_items WHERE ikn=? ORDER BY sira_no", (ikn,)).fetchall()

def reset_spec_available(conn, ikn: str) -> None:
    conn.execute("UPDATE bom_items SET spec_available=0 WHERE ikn=?", (ikn,))
    conn.commit()