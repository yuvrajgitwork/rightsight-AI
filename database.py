"""
RightSight AI - Database Layer
SQLite schema creation and CRUD operations.
"""
import sqlite3
import json
from pathlib import Path
from contextlib import contextmanager
from config import DATABASE_PATH


def get_connection() -> sqlite3.Connection:
    """Get a database connection with row factory."""
    conn = sqlite3.connect(str(DATABASE_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db():
    """Context manager for database connections."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Create all tables if they don't exist."""
    with get_db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS source_videos (
            id              TEXT PRIMARY KEY,
            url             TEXT NOT NULL,
            title           TEXT,
            channel_name    TEXT,
            channel_id      TEXT,
            description     TEXT,
            duration_sec    INTEGER,
            upload_date     TEXT,
            view_count      INTEGER,
            tags            TEXT,
            category        TEXT,
            thumbnail_url   TEXT,
            audio_path      TEXT,
            video_path      TEXT,
            transcript      TEXT,
            created_at      TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS segments (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id        TEXT,
            segment_type    TEXT NOT NULL,
            start_sec       REAL,
            end_sec         REAL,
            file_path       TEXT,
            content         TEXT,
            created_at      TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS fingerprints (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            segment_id      INTEGER,
            video_id        TEXT,
            fingerprint_type TEXT NOT NULL,
            fingerprint_data BLOB,
            fingerprint_hex  TEXT,
            timestamp_sec    REAL,
            created_at       TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS scans (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            source_video_id TEXT,
            status          TEXT DEFAULT 'pending',
            started_at      TEXT,
            completed_at    TEXT,
            candidate_count INTEGER DEFAULT 0,
            match_count     INTEGER DEFAULT 0,
            error_message   TEXT,
            progress_pct    INTEGER DEFAULT 0,
            progress_msg    TEXT DEFAULT '',
            created_at      TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS candidates (
            id              TEXT,
            scan_id         INTEGER,
            url             TEXT NOT NULL,
            title           TEXT,
            channel_name    TEXT,
            channel_id      TEXT,
            description     TEXT,
            duration_sec    INTEGER,
            upload_date     TEXT,
            view_count      INTEGER,
            thumbnail_url   TEXT,
            audio_path      TEXT,
            video_path      TEXT,
            transcript      TEXT,
            search_query    TEXT,
            status          TEXT DEFAULT 'pending',
            created_at      TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (id, scan_id)
        );

        CREATE TABLE IF NOT EXISTS matches (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id         INTEGER,
            candidate_id    TEXT,
            source_video_id TEXT,
            audio_score     REAL DEFAULT 0,
            audio_offset_sec REAL,
            audio_matched_duration_sec REAL,
            visual_score    REAL DEFAULT 0,
            visual_matched_frames INTEGER DEFAULT 0,
            visual_total_frames INTEGER DEFAULT 0,
            text_score      REAL DEFAULT 0,
            text_matched_chunks INTEGER DEFAULT 0,
            text_total_chunks INTEGER DEFAULT 0,
            confidence      REAL NOT NULL,
            infringement_likelihood TEXT,
            matched_regions TEXT,
            estimated_views      INTEGER,
            estimated_cpm_low    REAL,
            estimated_cpm_high   REAL,
            estimated_revenue_low  REAL,
            estimated_revenue_high REAL,
            recommended_action   TEXT,
            created_at      TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS reports (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id         INTEGER,
            report_json     TEXT,
            report_html     TEXT,
            dmca_draft      TEXT,
            created_at      TEXT DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_segments_video ON segments(video_id);
        CREATE INDEX IF NOT EXISTS idx_fingerprints_video ON fingerprints(video_id);
        CREATE INDEX IF NOT EXISTS idx_fingerprints_type ON fingerprints(fingerprint_type);
        CREATE INDEX IF NOT EXISTS idx_candidates_scan ON candidates(scan_id);
        CREATE INDEX IF NOT EXISTS idx_matches_scan ON matches(scan_id);
        CREATE INDEX IF NOT EXISTS idx_matches_confidence ON matches(confidence DESC);
        """)


# --- CRUD Helpers ---

def insert_source_video(video_data: dict) -> str:
    """Insert or update a source video. Returns video ID."""
    with get_db() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO source_videos 
            (id, url, title, channel_name, channel_id, description,
             duration_sec, upload_date, view_count, tags, category,
             thumbnail_url, audio_path, video_path, transcript)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            video_data['id'], video_data['url'], video_data.get('title'),
            video_data.get('channel_name'), video_data.get('channel_id'),
            video_data.get('description'), video_data.get('duration_sec'),
            video_data.get('upload_date'), video_data.get('view_count'),
            json.dumps(video_data.get('tags', [])),
            video_data.get('category'), video_data.get('thumbnail_url'),
            video_data.get('audio_path'), video_data.get('video_path'),
            video_data.get('transcript')
        ))
    return video_data['id']


def create_scan(source_video_id: str) -> int:
    """Create a new scan record. Returns scan ID."""
    with get_db() as conn:
        cursor = conn.execute("""
            INSERT INTO scans (source_video_id, status, started_at)
            VALUES (?, 'pending', datetime('now'))
        """, (source_video_id,))
        return cursor.lastrowid


def update_scan(scan_id: int, **kwargs):
    """Update scan fields."""
    allowed = {'status', 'completed_at', 'candidate_count', 'match_count',
               'error_message', 'progress_pct', 'progress_msg'}
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [scan_id]
    with get_db() as conn:
        conn.execute(f"UPDATE scans SET {set_clause} WHERE id = ?", values)


def get_scan(scan_id: int) -> dict:
    """Get scan by ID."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
        return dict(row) if row else None


def get_all_scans() -> list:
    """Get all scans ordered by newest first."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT s.*, sv.title as video_title, sv.url as video_url "
            "FROM scans s LEFT JOIN source_videos sv ON s.source_video_id = sv.id "
            "ORDER BY s.created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_source_video(video_id: str) -> dict:
    """Get source video by ID."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM source_videos WHERE id = ?", (video_id,)).fetchone()
        return dict(row) if row else None


def insert_segment(segment_data: dict) -> int:
    """Insert a segment. Returns segment ID."""
    with get_db() as conn:
        cursor = conn.execute("""
            INSERT INTO segments (video_id, segment_type, start_sec, end_sec, file_path, content)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            segment_data['video_id'], segment_data['segment_type'],
            segment_data.get('start_sec'), segment_data.get('end_sec'),
            segment_data.get('file_path'), segment_data.get('content')
        ))
        return cursor.lastrowid


def insert_fingerprint(fp_data: dict) -> int:
    """Insert a fingerprint. Returns fingerprint ID."""
    with get_db() as conn:
        cursor = conn.execute("""
            INSERT INTO fingerprints 
            (segment_id, video_id, fingerprint_type, fingerprint_data, 
             fingerprint_hex, timestamp_sec)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            fp_data.get('segment_id'), fp_data['video_id'],
            fp_data['fingerprint_type'], fp_data.get('fingerprint_data'),
            fp_data.get('fingerprint_hex'), fp_data.get('timestamp_sec')
        ))
        return cursor.lastrowid


def get_fingerprints(video_id: str, fp_type: str) -> list:
    """Get all fingerprints for a video of a given type."""
    with get_db() as conn:
        rows = conn.execute("""
            SELECT * FROM fingerprints 
            WHERE video_id = ? AND fingerprint_type = ?
            ORDER BY timestamp_sec
        """, (video_id, fp_type)).fetchall()
        return [dict(r) for r in rows]


def insert_candidate(candidate_data: dict):
    """Insert a candidate video."""
    with get_db() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO candidates
            (id, scan_id, url, title, channel_name, channel_id, description,
             duration_sec, upload_date, view_count, thumbnail_url,
             audio_path, video_path, transcript, search_query, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            candidate_data['id'], candidate_data['scan_id'],
            candidate_data['url'], candidate_data.get('title'),
            candidate_data.get('channel_name'), candidate_data.get('channel_id'),
            candidate_data.get('description'), candidate_data.get('duration_sec'),
            candidate_data.get('upload_date'), candidate_data.get('view_count'),
            candidate_data.get('thumbnail_url'), candidate_data.get('audio_path'),
            candidate_data.get('video_path'), candidate_data.get('transcript'),
            candidate_data.get('search_query'), candidate_data.get('status', 'pending')
        ))


def get_candidates(scan_id: int) -> list:
    """Get all candidates for a scan."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM candidates WHERE scan_id = ? ORDER BY view_count DESC",
            (scan_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def update_candidate(candidate_id: str, scan_id: int, **kwargs):
    """Update candidate fields."""
    allowed = {'status', 'audio_path', 'video_path', 'transcript'}
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [candidate_id, scan_id]
    with get_db() as conn:
        conn.execute(
            f"UPDATE candidates SET {set_clause} WHERE id = ? AND scan_id = ?", values
        )


def insert_match(match_data: dict) -> int:
    """Insert a match result. Returns match ID."""
    with get_db() as conn:
        cursor = conn.execute("""
            INSERT INTO matches
            (scan_id, candidate_id, source_video_id,
             audio_score, audio_offset_sec, audio_matched_duration_sec,
             visual_score, visual_matched_frames, visual_total_frames,
             text_score, text_matched_chunks, text_total_chunks,
             confidence, infringement_likelihood, matched_regions,
             estimated_views, estimated_cpm_low, estimated_cpm_high,
             estimated_revenue_low, estimated_revenue_high, recommended_action)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            match_data['scan_id'], match_data['candidate_id'],
            match_data['source_video_id'],
            match_data.get('audio_score', 0),
            match_data.get('audio_offset_sec'),
            match_data.get('audio_matched_duration_sec'),
            match_data.get('visual_score', 0),
            match_data.get('visual_matched_frames', 0),
            match_data.get('visual_total_frames', 0),
            match_data.get('text_score', 0),
            match_data.get('text_matched_chunks', 0),
            match_data.get('text_total_chunks', 0),
            match_data['confidence'],
            match_data.get('infringement_likelihood', 'none'),
            json.dumps(match_data.get('matched_regions', [])),
            match_data.get('estimated_views'),
            match_data.get('estimated_cpm_low'),
            match_data.get('estimated_cpm_high'),
            match_data.get('estimated_revenue_low'),
            match_data.get('estimated_revenue_high'),
            match_data.get('recommended_action', 'ignore')
        ))
        return cursor.lastrowid


def get_matches(scan_id: int) -> list:
    """Get all matches for a scan, joined with candidate info."""
    with get_db() as conn:
        rows = conn.execute("""
            SELECT m.*, c.title as candidate_title, c.url as candidate_url,
                   c.channel_name as candidate_channel, c.upload_date as candidate_upload_date,
                   c.view_count as candidate_views, c.thumbnail_url as candidate_thumbnail,
                   c.duration_sec as candidate_duration
            FROM matches m
            JOIN candidates c ON m.candidate_id = c.id AND m.scan_id = c.scan_id
            WHERE m.scan_id = ?
            ORDER BY m.confidence DESC
        """, (scan_id,)).fetchall()
        return [dict(r) for r in rows]


def insert_report(scan_id: int, report_json: str, report_html: str, dmca_draft: str) -> int:
    """Insert a report. Returns report ID."""
    with get_db() as conn:
        cursor = conn.execute("""
            INSERT INTO reports (scan_id, report_json, report_html, dmca_draft)
            VALUES (?, ?, ?, ?)
        """, (scan_id, report_json, report_html, dmca_draft))
        return cursor.lastrowid


def get_report(scan_id: int) -> dict:
    """Get report for a scan."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM reports WHERE scan_id = ? ORDER BY id DESC LIMIT 1",
            (scan_id,)
        ).fetchone()
        return dict(row) if row else None


# Initialize the database on import
init_db()
