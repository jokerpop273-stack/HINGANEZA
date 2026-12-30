"""SQLite storage. Uses only the standard library.

Each call opens a short-lived connection, which is simple and safe for a pilot.
Move to PostgreSQL/PostGIS when you outgrow it.
"""
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.getenv("DB_PATH", str(Path(__file__).parent / "agri.db")))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  phone TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS otps (
  phone TEXT PRIMARY KEY,
  code_hash TEXT NOT NULL,
  expires_at REAL NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS otp_requests (
  phone TEXT NOT NULL,
  requested_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_otp_requests ON otp_requests(phone, requested_at);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id),
  expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS parcels (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id),
  upi TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL,
  data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_parcels_user ON parcels(user_id);
CREATE TABLE IF NOT EXISTS alerts (
  id TEXT PRIMARY KEY,
  parcel_id TEXT NOT NULL REFERENCES parcels(id),
  created_at TEXT NOT NULL,
  data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_alerts_parcel ON alerts(parcel_id);
CREATE TABLE IF NOT EXISTS agronomists (
  phone TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alert_levels (
  key TEXT PRIMARY KEY,
  parcel_id TEXT NOT NULL,
  level TEXT NOT NULL
);
"""


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---- users -----------------------------------------------------------------
def get_or_create_user(phone: str) -> dict:
    with connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (id, phone, created_at) VALUES (?, ?, ?)",
            (str(uuid.uuid4()), phone, _now_iso()),
        )
        row = conn.execute(
            "SELECT id, phone, created_at FROM users WHERE phone = ?", (phone,)
        ).fetchone()
        return dict(row)


# ---- agronomists -------------------------------------------------------------
def add_agronomist(phone: str, name: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO agronomists (phone, name, added_at) VALUES (?, ?, ?)",
            (phone, name, _now_iso()),
        )


def remove_agronomist(phone: str) -> bool:
    with connect() as conn:
        return conn.execute("DELETE FROM agronomists WHERE phone = ?", (phone,)).rowcount > 0


def list_agronomists() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT phone, name, added_at FROM agronomists ORDER BY name")
        return [dict(r) for r in rows.fetchall()]


def is_agronomist_phone(phone: str) -> bool:
    with connect() as conn:
        row = conn.execute("SELECT 1 FROM agronomists WHERE phone = ?", (phone,)).fetchone()
        return row is not None


# ---- one-time codes ----------------------------------------------------------
def count_recent_otp_requests(phone: str, since: float) -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM otp_requests WHERE phone = ? AND requested_at >= ?",
            (phone, since),
        ).fetchone()
        return int(row["n"])


def save_otp(phone: str, code_hash: str, expires_at: float, now: float) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO otps (phone, code_hash, expires_at, attempts) VALUES (?, ?, ?, 0)",
            (phone, code_hash, expires_at),
        )
        conn.execute("INSERT INTO otp_requests (phone, requested_at) VALUES (?, ?)", (phone, now))
        conn.execute("DELETE FROM otp_requests WHERE requested_at < ?", (now - 86400,))


def consume_otp_attempt(phone: str) -> dict | None:
    """Count one guess and return the stored code record (None if there is none)."""
    with connect() as conn:
        conn.execute("UPDATE otps SET attempts = attempts + 1 WHERE phone = ?", (phone,))
        row = conn.execute(
            "SELECT code_hash, expires_at, attempts FROM otps WHERE phone = ?", (phone,)
        ).fetchone()
        return dict(row) if row else None


def delete_otp(phone: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM otps WHERE phone = ?", (phone,))


# ---- sessions ------------------------------------------------------------------
def create_session(token_hash: str, user_id: str, expires_at: float, now: float) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (token_hash, user_id, expires_at),
        )


def get_session_user(token_hash: str, now: float) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            """SELECT u.id, u.phone FROM sessions s
               JOIN users u ON u.id = s.user_id
               WHERE s.token_hash = ? AND s.expires_at > ?""",
            (token_hash, now),
        ).fetchone()
        return dict(row) if row else None


def delete_session(token_hash: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))


# ---- parcels -------------------------------------------------------------------
def insert_parcel(parcel_id: str, user_id: str, upi: str, created_at: str, data: str) -> bool:
    """Return False if the UPI is already registered."""
    try:
        with connect() as conn:
            conn.execute(
                "INSERT INTO parcels (id, user_id, upi, created_at, data) VALUES (?, ?, ?, ?, ?)",
                (parcel_id, user_id, upi, created_at, data),
            )
        return True
    except sqlite3.IntegrityError as exc:
        if "parcels.upi" in str(exc):
            return False
        raise


def list_parcels(user_id: str | None = None) -> list[dict]:
    sql = (
        "SELECT p.id, p.user_id, p.data, u.phone FROM parcels p "
        "JOIN users u ON u.id = p.user_id"
    )
    params: tuple = ()
    if user_id:
        sql += " WHERE p.user_id = ?"
        params = (user_id,)
    sql += " ORDER BY p.created_at DESC"
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def get_parcel(parcel_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT p.id, p.user_id, p.data, u.phone FROM parcels p "
            "JOIN users u ON u.id = p.user_id WHERE p.id = ?",
            (parcel_id,),
        ).fetchone()
        return dict(row) if row else None


# ---- alerts --------------------------------------------------------------------
def insert_alert(alert_id: str, parcel_id: str, created_at: str, data: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO alerts (id, parcel_id, created_at, data) VALUES (?, ?, ?, ?)",
            (alert_id, parcel_id, created_at, data),
        )


def update_alert(alert_id: str, data: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE alerts SET data = ? WHERE id = ?", (data, alert_id))


def list_alerts(user_id: str, parcel_id: str | None = None) -> list[str]:
    sql = (
        "SELECT a.data FROM alerts a JOIN parcels p ON p.id = a.parcel_id "
        "WHERE p.user_id = ?"
    )
    params: list = [user_id]
    if parcel_id:
        sql += " AND a.parcel_id = ?"
        params.append(parcel_id)
    sql += " ORDER BY a.created_at DESC LIMIT 200"
    with connect() as conn:
        return [r["data"] for r in conn.execute(sql, params).fetchall()]


def get_alert(alert_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT a.id, a.data, p.user_id FROM alerts a "
            "JOIN parcels p ON p.id = a.parcel_id WHERE a.id = ?",
            (alert_id,),
        ).fetchone()
        return dict(row) if row else None


# ---- alert de-duplication levels -----------------------------------------------
def get_level(key: str) -> str | None:
    with connect() as conn:
        row = conn.execute("SELECT level FROM alert_levels WHERE key = ?", (key,)).fetchone()
        return row["level"] if row else None


def set_level(key: str, parcel_id: str, level: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO alert_levels (key, parcel_id, level) VALUES (?, ?, ?)",
            (key, parcel_id, level),
        )


def clear_simulated_levels(parcel_id: str) -> None:
    with connect() as conn:
        conn.execute(
            "DELETE FROM alert_levels WHERE parcel_id = ? AND key LIKE '%|1'", (parcel_id,)
        )