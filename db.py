import sqlite3
import json


conn = sqlite3.connect("baza.db", check_same_thread=False)
cursor = conn.cursor()
cursor.execute("PRAGMA journal_mode=WAL;")

def create_table():
    cursor.execute(
        """CREATE TABLE IF NOT EXISTS events (
        id TEXT PRIMARY KEY,
        idempotency_key TEXT UNIQUE,
        event_type TEXT,
        payload TEXT,
        processed BOOLEAN DEFAULT 0,
        in_progress BOOLEAN DEFAULT 0,
        processing_date TEXT
    );"""
    )

    conn.commit()

def insert_db(webhook: dict, uuid: str) -> bool:
    try:
        cursor.execute(
            "INSERT INTO events (id, idempotency_key, event_type, payload) VALUES (?, ?, ?, ?)",
            (
                uuid,
                webhook["idempotency_key"],
                webhook["event_type"],
                json.dumps(webhook["payload"], ensure_ascii=False),
            ),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        # Ten idempotency_key już istnieje – webhook nie będzie przetworzony drugi raz
        return False

def get_webhook(webhook_id: str) -> dict | None:
    cursor.execute(
        """SELECT id, idempotency_key, processed, in_progress, processing_date
        FROM events
        WHERE id = ?;""",
        (webhook_id,),
    )
    row = cursor.fetchone()
    if row is None:
        return None

    return {
        "id": row[0],
        "idempotency_key": row[1],
        "processed": bool(row[2]),
        "in_progress": bool(row[3]),
        "processing_date": row[4],
    }

def gest_webhook_status() -> dict:
    cursor.execute(
        """SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN in_progress = 1 AND processed = 0 THEN 1 ELSE 0 END) AS in_progress,
            SUM(CASE WHEN processed = 1 THEN 1 ELSE 0 END) AS processed
        FROM events;"""
    )
    row = cursor.fetchone() or (0, 0, 0)
    return {
        "total": int(row[0] or 0),
        "in_progress": int(row[1] or 0),
        "processed": int(row[2] or 0),
    }