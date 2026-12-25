"""SQLite persistence layer for Vega-Audit jobs and blackspots."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "storage" / "vega_audit.db"
DEFAULT_CENTER = [20.2961, 85.8245]


def get_db_path() -> Path:
    """Resolve the active SQLite database path, honoring VEGA_DB_PATH."""
    override = os.getenv("VEGA_DB_PATH")
    if override:
        return Path(override)
    return DEFAULT_DB_PATH


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection with WAL mode and foreign keys."""
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create the audits and blackspots tables if they do not exist."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audits (
                job_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                progress INTEGER NOT NULL DEFAULT 0,
                current_step TEXT NOT NULL DEFAULT 'Queued',
                error TEXT,
                video_path TEXT,
                gps_path TEXT,
                corridor_id TEXT,
                assumed_speed_kmh REAL NOT NULL DEFAULT 65.0,
                gps_source TEXT NOT NULL DEFAULT 'real',
                synthetic_gps_fallback INTEGER NOT NULL DEFAULT 0,
                is_wet_or_low_vis INTEGER NOT NULL DEFAULT 0,
                video_url TEXT,
                summary_json TEXT,
                timeline_json TEXT,
                segments_json TEXT,
                center_json TEXT,
                created_at TEXT NOT NULL
            );
            """
        )
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(audits);").fetchall()
        }
        if "is_wet_or_low_vis" not in cols:
            conn.execute(
                "ALTER TABLE audits ADD COLUMN is_wet_or_low_vis INTEGER NOT NULL DEFAULT 0;"
            )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS blackspots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                blackspot_id TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                start_sec INTEGER NOT NULL,
                end_sec INTEGER NOT NULL,
                peak_speed_excess_kmh REAL NOT NULL,
                primary_cause TEXT NOT NULL,
                severity TEXT NOT NULL,
                description TEXT NOT NULL,
                snapshot_url TEXT,
                FOREIGN KEY(job_id) REFERENCES audits(job_id) ON DELETE CASCADE
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_blackspots_job_start "
            "ON blackspots(job_id, start_sec);"
        )


def _replace_blackspots(
    conn: sqlite3.Connection,
    job_id: str,
    blackspots: list[dict[str, Any]],
) -> None:
    """Delete and re-insert all blackspot rows for a job within an active transaction."""
    conn.execute("DELETE FROM blackspots WHERE job_id = ?;", (job_id,))
    if not blackspots:
        return
    rows = [
        (
            job_id,
            bs["blackspot_id"],
            float(bs["lat"]),
            float(bs["lon"]),
            int(bs["start_sec"]),
            int(bs["end_sec"]),
            float(bs["peak_speed_excess_kmh"]),
            bs["primary_cause"],
            bs["severity"],
            bs["description"],
            bs.get("snapshot_url"),
        )
        for bs in blackspots
    ]
    conn.executemany(
        """
        INSERT INTO blackspots (
            job_id, blackspot_id, lat, lon, start_sec, end_sec,
            peak_speed_excess_kmh, primary_cause, severity, description, snapshot_url
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )


def create_audit(
    job_id: str,
    title: str,
    video_path: Optional[str] = None,
    gps_path: Optional[str] = None,
    corridor_id: Optional[str] = None,
    assumed_speed_kmh: float = 65.0,
) -> None:
    """Insert a newly queued audit job."""
    created_at = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO audits (
                job_id, title, status, progress, current_step,
                video_path, gps_path, corridor_id, assumed_speed_kmh, created_at
            ) VALUES (?, ?, 'queued', 0, 'Queued', ?, ?, ?, ?, ?);
            """,
            (
                job_id,
                title,
                video_path,
                gps_path,
                corridor_id,
                float(assumed_speed_kmh),
                created_at,
            ),
        )


def update_audit_status(
    job_id: str,
    status: str,
    progress: int,
    current_step: str,
    error: Optional[str] = None,
) -> None:
    """Update status, progress, current_step, and optional error for a job."""
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE audits
            SET status = ?, progress = ?, current_step = ?, error = ?
            WHERE job_id = ?;
            """,
            (status, int(progress), current_step, error, job_id),
        )


def save_audit_results(
    job_id: str,
    video_url: str,
    gps_source: str,
    synthetic_gps_fallback: bool,
    summary: dict[str, Any],
    timeline: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    center: list[float],
    blackspots: list[dict[str, Any]],
    is_wet_or_low_vis: bool = False,
) -> None:
    """Atomically save computed audit results and replace blackspots for a job."""
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE audits
            SET video_url = ?,
                gps_source = ?,
                synthetic_gps_fallback = ?,
                is_wet_or_low_vis = ?,
                summary_json = ?,
                timeline_json = ?,
                segments_json = ?,
                center_json = ?
            WHERE job_id = ?;
            """,
            (
                video_url,
                gps_source,
                int(bool(synthetic_gps_fallback)),
                int(bool(is_wet_or_low_vis)),
                json.dumps(summary),
                json.dumps(timeline),
                json.dumps(segments),
                json.dumps(center),
                job_id,
            ),
        )
        _replace_blackspots(conn, job_id, blackspots)


def get_audit(job_id: str) -> Optional[dict[str, Any]]:
    """Fetch an audit row by job_id with JSON fields parsed, or None if missing."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM audits WHERE job_id = ?;",
            (job_id,),
        ).fetchone()
    if row is None:
        return None

    data = dict(row)
    data["synthetic_gps_fallback"] = bool(data["synthetic_gps_fallback"])
    data["is_wet_or_low_vis"] = bool(data.get("is_wet_or_low_vis", 0))
    for json_col, target_key in (
        ("summary_json", "summary"),
        ("timeline_json", "timeline"),
        ("segments_json", "segments"),
        ("center_json", "center"),
    ):
        raw_val = data.pop(json_col, None)
        data[target_key] = json.loads(raw_val) if raw_val is not None else None
    return data


def get_blackspots(job_id: str) -> list[dict[str, Any]]:
    """Fetch all blackspots for a job ordered by start_sec ascending."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT blackspot_id, lat, lon, start_sec, end_sec,
                   peak_speed_excess_kmh, primary_cause, severity,
                   description, snapshot_url
            FROM blackspots
            WHERE job_id = ?
            ORDER BY start_sec ASC, id ASC;
            """,
            (job_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def upsert_preset_audit(preset_data: dict[str, Any]) -> None:
    """Idempotently insert or update a pre-computed preset audit and its blackspots."""
    job_id = preset_data["job_id"]
    title = preset_data["title"]
    video_url = preset_data["video_url"]
    gps_source = preset_data.get("gps_source", "real")
    summary = preset_data["summary"]
    synthetic_gps_fallback = bool(
        preset_data.get(
            "synthetic_gps_fallback",
            summary.get("synthetic_gps_fallback", False),
        )
    )
    timeline = preset_data.get("timeline", [])
    is_wet_or_low_vis = bool(
        preset_data.get(
            "is_wet_or_low_vis",
            any(bool(pt.get("is_wet_or_low_vis")) for pt in timeline)
            or preset_data.get("condition") == "rain_low_vis",
        )
    )
    segments = preset_data.get("segments", [])
    center = preset_data.get("center", list(DEFAULT_CENTER))
    blackspots = preset_data.get("blackspots", [])
    created_at = preset_data.get("created_at") or datetime.now(timezone.utc).isoformat()

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO audits (
                job_id, title, status, progress, current_step, error,
                gps_source, synthetic_gps_fallback, is_wet_or_low_vis, video_url,
                summary_json, timeline_json, segments_json, center_json, created_at
            ) VALUES (?, ?, 'completed', 100, 'Audit Complete', NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id) DO UPDATE SET
                title = excluded.title,
                status = 'completed',
                progress = 100,
                current_step = 'Audit Complete',
                error = NULL,
                gps_source = excluded.gps_source,
                synthetic_gps_fallback = excluded.synthetic_gps_fallback,
                is_wet_or_low_vis = excluded.is_wet_or_low_vis,
                video_url = excluded.video_url,
                summary_json = excluded.summary_json,
                timeline_json = excluded.timeline_json,
                segments_json = excluded.segments_json,
                center_json = excluded.center_json;
            """,
            (
                job_id,
                title,
                gps_source,
                int(synthetic_gps_fallback),
                int(is_wet_or_low_vis),
                video_url,
                json.dumps(summary),
                json.dumps(timeline),
                json.dumps(segments),
                json.dumps(center),
                created_at,
            ),
        )
        _replace_blackspots(conn, job_id, blackspots)
