"""SQLite tables for plant-health cases. Reuses the connection helper from store.py."""
import json

import store
from doctor_models import CaseOut

SCHEMA = """
CREATE TABLE IF NOT EXISTS plant_cases (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id),
  parcel_id TEXT,
  crop TEXT NOT NULL,
  district TEXT,
  sector TEXT,
  disease_key TEXT,
  confidence REAL,
  status TEXT NOT NULL,
  priority TEXT NOT NULL DEFAULT 'normal',
  escalation_reasons TEXT NOT NULL DEFAULT '[]',
  outcome TEXT,
  outcome_actions TEXT NOT NULL DEFAULT '[]',
  image_path TEXT,
  created_at TEXT NOT NULL,
  data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cases_user ON plant_cases(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_cases_peer ON plant_cases(disease_key, district, created_at);
CREATE INDEX IF NOT EXISTS idx_cases_queue ON plant_cases(status, priority, created_at);
"""

_JOIN = "SELECT c.*, u.phone FROM plant_cases c JOIN users u ON u.id = c.user_id"


def init_doctor_tables() -> None:
    with store.connect() as conn:
        conn.executescript(SCHEMA)


def insert_case(case: CaseOut, user_id: str, image_path: str | None) -> None:
    d = case.diagnosis
    disease_key = d.disease_key if d and d.disease_key != "healthy" else None
    loc = case.location
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO plant_cases (id, user_id, parcel_id, crop, district, sector, disease_key,"
            " confidence, status, priority, escalation_reasons, outcome, outcome_actions,"
            " image_path, created_at, data)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL,'[]',?,?,?)",
            (
                case.id, user_id, case.parcel_id, case.crop,
                loc.district if loc else None, loc.sector if loc else None,
                disease_key, d.confidence if d else None, case.status,
                case.escalation.priority,
                json.dumps([r.code for r in case.escalation.reasons]),
                image_path, case.created_at.isoformat(), case.model_dump_json(),
            ),
        )


def get_case(case_id: str) -> dict | None:
    with store.connect() as conn:
        row = conn.execute(f"{_JOIN} WHERE c.id = ?", (case_id,)).fetchone()
        return dict(row) if row else None


def list_user_cases(user_id: str, limit: int = 50) -> list[dict]:
    with store.connect() as conn:
        rows = conn.execute(
            f"{_JOIN} WHERE c.user_id = ? ORDER BY c.created_at DESC LIMIT ?", (user_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]


def list_queue(statuses: tuple[str, ...], district: str | None, limit: int = 100) -> list[dict]:
    marks = ",".join("?" for _ in statuses)
    sql = f"{_JOIN} WHERE c.status IN ({marks})"
    params: list = list(statuses)
    if district:
        sql += " AND c.district = ?"
        params.append(district)
    sql += " ORDER BY CASE c.priority WHEN 'high' THEN 0 ELSE 1 END, c.created_at ASC LIMIT ?"
    params.append(limit)
    with store.connect() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def save_case(case_id: str, data_json: str, status: str, priority: str, reasons: list[str]) -> None:
    with store.connect() as conn:
        conn.execute(
            "UPDATE plant_cases SET data = ?, status = ?, priority = ?, escalation_reasons = ?"
            " WHERE id = ?",
            (data_json, status, priority, json.dumps(reasons), case_id),
        )


def set_outcome(case_id: str, outcome: str, actions_json: str) -> None:
    with store.connect() as conn:
        conn.execute(
            "UPDATE plant_cases SET outcome = ?, outcome_actions = ? WHERE id = ?",
            (outcome, actions_json, case_id),
        )


def count_recent(user_id: str, since_iso: str) -> int:
    with store.connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM plant_cases WHERE user_id = ? AND created_at >= ?",
            (user_id, since_iso),
        ).fetchone()
        return int(row["n"])


def peer_stats(
    disease_key: str, district: str, sector: str | None, exclude_user: str, since_iso: str
) -> dict:
    where = "disease_key = ? AND district = ? AND user_id != ? AND created_at >= ?"
    params: list = [disease_key, district, exclude_user, since_iso]
    if sector:
        where += " AND sector = ?"
        params.append(sector)
    with store.connect() as conn:
        row = conn.execute(
            "SELECT COUNT(DISTINCT user_id) AS farmers,"
            " COUNT(DISTINCT CASE WHEN outcome IN ('resolved','improved') THEN user_id END) AS improved"
            f" FROM plant_cases WHERE {where}",
            params,
        ).fetchone()
        acts = conn.execute(
            f"SELECT outcome_actions FROM plant_cases WHERE {where}"
            " AND outcome IN ('resolved','improved') LIMIT 500",
            params,
        ).fetchall()
    return {
        "farmers": int(row["farmers"]),
        "improved": int(row["improved"]),
        "actions": [r["outcome_actions"] for r in acts],
    }


def purge_images(answered_cutoff_iso: str, all_cutoff_iso: str) -> list[str]:
    """Forget old photos (privacy). Returns file names the caller should delete from disk."""
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT id, image_path FROM plant_cases WHERE image_path IS NOT NULL AND"
            " ((status = 'answered' AND created_at < ?) OR created_at < ?)",
            (answered_cutoff_iso, all_cutoff_iso),
        ).fetchall()
        for r in rows:
            conn.execute("UPDATE plant_cases SET image_path = NULL WHERE id = ?", (r["id"],))
        return [r["image_path"] for r in rows]