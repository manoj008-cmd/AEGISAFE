"""SQLite persistence for AegisSafe incidents and alert validation settings."""

from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
import threading
from typing import Optional
import uuid

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = BACKEND_ROOT / "aegissafe.db"

DEFAULT_ALERT_SETTINGS = {
    "alerts_enabled": True,
    "violence_enabled": True,
    "fall_enabled": True,
    "cooldown_seconds": 20.0,
    "violence_confidence_threshold": 0.70,
    "fall_confidence_threshold": 0.50,
    "min_consecutive_hits": 3,
    "require_person_presence": True,
}

DEFAULT_NOTIFICATION_SETTINGS = {
    "email_enabled": False,
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "smtp_username": "",
    "smtp_password": "",
    "email_from": "",
    "email_recipients": "",
    "use_tls": True,
    "sms_enabled": False,
    "textbee_api_key": "",
    "textbee_device_id": "",
    "sms_recipients": "",
}


class IncidentStore:
    """Thread-safe SQLite repository for incidents and alert configuration."""

    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_code TEXT UNIQUE NOT NULL,
                    incident_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    people_count INTEGER NOT NULL,
                    source TEXT,
                    source_type TEXT,
                    description TEXT NOT NULL,
                    validation_json TEXT NOT NULL,
                    snapshot_filename TEXT,
                    video_filename TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    acknowledged_at TEXT,
                    resolved_at TEXT,
                    resolution_note TEXT
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alert_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    alerts_enabled INTEGER NOT NULL,
                    violence_enabled INTEGER NOT NULL,
                    fall_enabled INTEGER NOT NULL,
                    cooldown_seconds REAL NOT NULL,
                    violence_confidence_threshold REAL NOT NULL,
                    fall_confidence_threshold REAL NOT NULL,
                    min_consecutive_hits INTEGER NOT NULL,
                    require_person_presence INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notification_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    email_enabled INTEGER NOT NULL,
                    smtp_host TEXT NOT NULL,
                    smtp_port INTEGER NOT NULL,
                    smtp_username TEXT NOT NULL,
                    smtp_password TEXT NOT NULL,
                    email_from TEXT NOT NULL,
                    email_recipients TEXT NOT NULL,
                    use_tls INTEGER NOT NULL,
                    sms_enabled INTEGER NOT NULL,
                    textbee_api_key TEXT NOT NULL,
                    textbee_device_id TEXT NOT NULL,
                    sms_recipients TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notification_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id INTEGER,
                    channel TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    status TEXT NOT NULL,
                    detail TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            now = datetime.now().isoformat()
            self._conn.execute(
                """
                INSERT OR IGNORE INTO alert_settings (
                    id, alerts_enabled, violence_enabled, fall_enabled,
                    cooldown_seconds, violence_confidence_threshold,
                    fall_confidence_threshold, min_consecutive_hits,
                    require_person_presence, updated_at
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(DEFAULT_ALERT_SETTINGS["alerts_enabled"]),
                    int(DEFAULT_ALERT_SETTINGS["violence_enabled"]),
                    int(DEFAULT_ALERT_SETTINGS["fall_enabled"]),
                    DEFAULT_ALERT_SETTINGS["cooldown_seconds"],
                    DEFAULT_ALERT_SETTINGS["violence_confidence_threshold"],
                    DEFAULT_ALERT_SETTINGS["fall_confidence_threshold"],
                    DEFAULT_ALERT_SETTINGS["min_consecutive_hits"],
                    int(DEFAULT_ALERT_SETTINGS["require_person_presence"]),
                    now,
                ),
            )
            self._conn.execute(
                """
                INSERT OR IGNORE INTO notification_settings (
                    id, email_enabled, smtp_host, smtp_port, smtp_username,
                    smtp_password, email_from, email_recipients, use_tls,
                    sms_enabled, textbee_api_key, textbee_device_id,
                    sms_recipients, updated_at
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(DEFAULT_NOTIFICATION_SETTINGS["email_enabled"]),
                    DEFAULT_NOTIFICATION_SETTINGS["smtp_host"],
                    int(DEFAULT_NOTIFICATION_SETTINGS["smtp_port"]),
                    DEFAULT_NOTIFICATION_SETTINGS["smtp_username"],
                    DEFAULT_NOTIFICATION_SETTINGS["smtp_password"],
                    DEFAULT_NOTIFICATION_SETTINGS["email_from"],
                    DEFAULT_NOTIFICATION_SETTINGS["email_recipients"],
                    int(DEFAULT_NOTIFICATION_SETTINGS["use_tls"]),
                    int(DEFAULT_NOTIFICATION_SETTINGS["sms_enabled"]),
                    DEFAULT_NOTIFICATION_SETTINGS["textbee_api_key"],
                    DEFAULT_NOTIFICATION_SETTINGS["textbee_device_id"],
                    DEFAULT_NOTIFICATION_SETTINGS["sms_recipients"],
                    now,
                ),
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @staticmethod
    def _row_to_incident(row: sqlite3.Row) -> dict:
        data = dict(row)
        try:
            data["validation"] = json.loads(data.pop("validation_json") or "{}")
        except json.JSONDecodeError:
            data["validation"] = {}
        data["confidence_pct"] = round(float(data["confidence"]) * 100.0, 1)
        data["snapshot_url"] = (
            f"/api/evidence/images/{data['snapshot_filename']}"
            if data.get("snapshot_filename")
            else None
        )
        data["video_url"] = (
            f"/api/evidence/videos/{data['video_filename']}"
            if data.get("video_filename")
            else None
        )
        return data

    def get_settings(self) -> dict:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM alert_settings WHERE id = 1"
            ).fetchone()
            assert row is not None
            return {
                "alerts_enabled": bool(row["alerts_enabled"]),
                "violence_enabled": bool(row["violence_enabled"]),
                "fall_enabled": bool(row["fall_enabled"]),
                "cooldown_seconds": float(row["cooldown_seconds"]),
                "violence_confidence_threshold": float(
                    row["violence_confidence_threshold"]
                ),
                "fall_confidence_threshold": float(row["fall_confidence_threshold"]),
                "min_consecutive_hits": int(row["min_consecutive_hits"]),
                "require_person_presence": bool(row["require_person_presence"]),
                "updated_at": row["updated_at"],
            }

    def update_settings(self, updates: dict) -> dict:
        current = self.get_settings()
        merged = {**current, **{k: v for k, v in updates.items() if v is not None}}
        now = datetime.now().isoformat()
        with self._lock:
            self._conn.execute(
                """
                UPDATE alert_settings SET
                    alerts_enabled = ?,
                    violence_enabled = ?,
                    fall_enabled = ?,
                    cooldown_seconds = ?,
                    violence_confidence_threshold = ?,
                    fall_confidence_threshold = ?,
                    min_consecutive_hits = ?,
                    require_person_presence = ?,
                    updated_at = ?
                WHERE id = 1
                """,
                (
                    int(bool(merged["alerts_enabled"])),
                    int(bool(merged["violence_enabled"])),
                    int(bool(merged["fall_enabled"])),
                    float(merged["cooldown_seconds"]),
                    float(merged["violence_confidence_threshold"]),
                    float(merged["fall_confidence_threshold"]),
                    int(merged["min_consecutive_hits"]),
                    int(bool(merged["require_person_presence"])),
                    now,
                ),
            )
            self._conn.commit()
        return self.get_settings()

    def create_incident(
        self,
        incident_type: str,
        title: str,
        severity: str,
        confidence: float,
        people_count: int,
        source: Optional[str],
        source_type: Optional[str],
        description: str,
        validation: dict,
        snapshot_filename: Optional[str] = None,
        video_filename: Optional[str] = None,
    ) -> dict:
        now_dt = datetime.now()
        now_iso = now_dt.isoformat()
        code = f"INC-{now_dt.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"

        with self._lock:
            cursor = self._conn.execute(
                """
                INSERT INTO incidents (
                    incident_code, incident_type, title, severity, status,
                    confidence, people_count, source, source_type, description,
                    validation_json, snapshot_filename, video_filename,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'NEW', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code,
                    incident_type,
                    title,
                    severity,
                    float(confidence),
                    int(people_count),
                    source,
                    source_type,
                    description,
                    json.dumps(validation),
                    snapshot_filename,
                    video_filename,
                    now_iso,
                    now_iso,
                ),
            )
            self._conn.commit()
            incident_id = cursor.lastrowid
        created = self.get_incident(int(incident_id))
        assert created is not None
        return created

    def get_incident(self, incident_id: int) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
            return self._row_to_incident(row) if row else None

    def list_incidents(
        self,
        status: Optional[str] = None,
        incident_type: Optional[str] = None,
        limit: int = 100,
    ) -> dict:
        clauses: list[str] = []
        params: list = []
        if status and status.upper() != "ALL":
            clauses.append("status = ?")
            params.append(status.upper())
        if incident_type and incident_type.lower() != "all":
            clauses.append("incident_type = ?")
            params.append(incident_type.lower())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM incidents {where_sql} ORDER BY id DESC LIMIT ?",
                (*params, max(1, min(limit, 500))),
            ).fetchall()

            counts_rows = self._conn.execute(
                "SELECT status, COUNT(*) as cnt FROM incidents GROUP BY status"
            ).fetchall()

        counts = {row["status"]: int(row["cnt"]) for row in counts_rows}
        new_count = counts.get("NEW", 0)
        ack_count = counts.get("ACKNOWLEDGED", 0)
        res_count = counts.get("RESOLVED", 0)
        total = new_count + ack_count + res_count

        return {
            "total": total,
            "active_count": new_count + ack_count,
            "new_count": new_count,
            "acknowledged_count": ack_count,
            "resolved_count": res_count,
            "incidents": [self._row_to_incident(r) for r in rows],
        }

    def acknowledge_incident(self, incident_id: int) -> Optional[dict]:
        with self._lock:
            current = self.get_incident(incident_id)
            if current is None:
                return None
            if current["status"] == "RESOLVED":
                raise ValueError("Resolved incidents cannot be moved back to ACKNOWLEDGED")
            now_iso = datetime.now().isoformat()
            ack_at = current["acknowledged_at"] or now_iso
            self._conn.execute(
                """
                UPDATE incidents
                SET status = 'ACKNOWLEDGED', acknowledged_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (ack_at, now_iso, incident_id),
            )
            self._conn.commit()
        return self.get_incident(incident_id)

    def resolve_incident(
        self, incident_id: int, note: Optional[str] = None
    ) -> Optional[dict]:
        with self._lock:
            current = self.get_incident(incident_id)
            if current is None:
                return None
            now_iso = datetime.now().isoformat()
            ack_at = current["acknowledged_at"] or now_iso
            resolved_at = current["resolved_at"] or now_iso
            clean_note = note.strip() if note else current.get("resolution_note")
            self._conn.execute(
                """
                UPDATE incidents
                SET status = 'RESOLVED',
                    acknowledged_at = ?,
                    resolved_at = ?,
                    resolution_note = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (ack_at, resolved_at, clean_note, now_iso, incident_id),
            )
            self._conn.commit()
        return self.get_incident(incident_id)

    def delete_incident(self, incident_id: int) -> Optional[dict]:
        with self._lock:
            current = self.get_incident(incident_id)
            if current is None:
                return None
            self._conn.execute("DELETE FROM incidents WHERE id = ?", (incident_id,))
            self._conn.commit()
            return current

    def get_notification_settings(self, include_secrets: bool = False) -> dict:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM notification_settings WHERE id = 1"
            ).fetchone()
            assert row is not None
            smtp_pw = str(row["smtp_password"] or "")
            tb_key = str(row["textbee_api_key"] or "")
            data = {
                "email_enabled": bool(row["email_enabled"]),
                "smtp_host": row["smtp_host"],
                "smtp_port": int(row["smtp_port"]),
                "smtp_username": row["smtp_username"],
                "smtp_password": smtp_pw if include_secrets else ("********" if smtp_pw else ""),
                "smtp_password_set": bool(smtp_pw),
                "email_from": row["email_from"],
                "email_recipients": row["email_recipients"],
                "use_tls": bool(row["use_tls"]),
                "sms_enabled": bool(row["sms_enabled"]),
                "textbee_api_key": tb_key if include_secrets else ("********" if tb_key else ""),
                "textbee_api_key_set": bool(tb_key),
                "textbee_device_id": row["textbee_device_id"],
                "sms_recipients": row["sms_recipients"],
                "updated_at": row["updated_at"],
            }
            return data

    def update_notification_settings(self, updates: dict) -> dict:
        current = self.get_notification_settings(include_secrets=True)
        merged = dict(current)
        for key, value in updates.items():
            if value is None:
                continue
            if key in {"smtp_password", "textbee_api_key"} and value == "********":
                continue
            merged[key] = value

        now = datetime.now().isoformat()
        with self._lock:
            self._conn.execute(
                """
                UPDATE notification_settings SET
                    email_enabled = ?,
                    smtp_host = ?,
                    smtp_port = ?,
                    smtp_username = ?,
                    smtp_password = ?,
                    email_from = ?,
                    email_recipients = ?,
                    use_tls = ?,
                    sms_enabled = ?,
                    textbee_api_key = ?,
                    textbee_device_id = ?,
                    sms_recipients = ?,
                    updated_at = ?
                WHERE id = 1
                """,
                (
                    int(bool(merged["email_enabled"])),
                    str(merged["smtp_host"]).strip(),
                    int(merged["smtp_port"]),
                    str(merged["smtp_username"]).strip(),
                    str(merged["smtp_password"]),
                    str(merged["email_from"]).strip(),
                    str(merged["email_recipients"]).strip(),
                    int(bool(merged["use_tls"])),
                    int(bool(merged["sms_enabled"])),
                    str(merged["textbee_api_key"]).strip(),
                    str(merged["textbee_device_id"]).strip(),
                    str(merged["sms_recipients"]).strip(),
                    now,
                ),
            )
            self._conn.commit()
        return self.get_notification_settings(include_secrets=False)

    def add_notification_log(
        self,
        channel: str,
        recipient: str,
        status: str,
        detail: str = "",
        incident_id: Optional[int] = None,
    ) -> dict:
        now = datetime.now().isoformat()
        with self._lock:
            cursor = self._conn.execute(
                """
                INSERT INTO notification_logs (
                    incident_id, channel, recipient, status, detail, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (incident_id, channel, recipient, status, detail, now),
            )
            self._conn.commit()
            log_id = cursor.lastrowid
            row = self._conn.execute(
                "SELECT * FROM notification_logs WHERE id = ?", (log_id,)
            ).fetchone()
            assert row is not None
            return dict(row)

    def list_notification_logs(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM notification_logs ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_analytics_summary(self, days: int = 7) -> dict:
        """Compute SQLite incident counts, type/severity breakdowns, and daily trends."""
        days = max(1, min(days, 30))
        today = datetime.now().date()
        date_keys = [
            (today - timedelta(days=offset)).isoformat()
            for offset in range(days - 1, -1, -1)
        ]
        trend_map = {
            d: {"date": d, "violence": 0, "fall": 0, "total": 0} for d in date_keys
        }

        with self._lock:
            all_rows = self._conn.execute(
                "SELECT incident_type, severity, status, created_at FROM incidents"
            ).fetchall()
            notif_rows = self._conn.execute(
                "SELECT status, COUNT(*) as cnt FROM notification_logs GROUP BY status"
            ).fetchall()

        by_type = {"violence": 0, "fall": 0}
        by_severity = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0}
        by_status = {"NEW": 0, "ACKNOWLEDGED": 0, "RESOLVED": 0}

        for row in all_rows:
            itype = str(row["incident_type"] or "").lower()
            sev = str(row["severity"] or "").upper()
            st = str(row["status"] or "").upper()
            day = str(row["created_at"] or "")[:10]

            if itype in by_type:
                by_type[itype] += 1
            if sev in by_severity:
                by_severity[sev] += 1
            if st in by_status:
                by_status[st] += 1
            if day in trend_map:
                if itype == "violence":
                    trend_map[day]["violence"] += 1
                elif itype == "fall":
                    trend_map[day]["fall"] += 1
                trend_map[day]["total"] += 1

        notif_counts = {str(r["status"]): int(r["cnt"]) for r in notif_rows}
        total = len(all_rows)
        active = by_status["NEW"] + by_status["ACKNOWLEDGED"]

        return {
            "total_incidents": total,
            "active_incidents": active,
            "by_type": by_type,
            "by_severity": by_severity,
            "by_status": by_status,
            "daily_trend": [trend_map[d] for d in date_keys],
            "notifications": {
                "sent": notif_counts.get("SENT", 0),
                "failed": notif_counts.get("FAILED", 0),
            },
        }


incident_store = IncidentStore()
