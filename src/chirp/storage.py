from pathlib import Path
from datetime import datetime
from uuid import uuid4
import sqlite3


VAULT_PATH = Path.home() / "Documents" / "Chirp Vault"
TRANSCRIPT_PATH = VAULT_PATH / "Transcripts"
DB_PATH = VAULT_PATH / ".chirp" / "index.db"


def initialize_storage():
    TRANSCRIPT_PATH.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS transcripts (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source TEXT NOT NULL,
                raw_text TEXT,
                refined_text TEXT,
                created_at TEXT,
                file_path TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS transcript_search
            USING fts5(id UNINDEXED, title, raw_text, refined_text)
        """)


def save_transcript(raw_text, refined_text, source="microphone"):
    initialize_storage()

    transcript_id = uuid4().hex
    created_at = datetime.now().astimezone().isoformat()

    title = " ".join(refined_text.split()[:6])
    title = title or "Untitled transcript"

    file_path = TRANSCRIPT_PATH / f"{transcript_id}.md"

    content = (
        f"# {title}\n\n"
        f"ID: {transcript_id}\n\n"
        f"Created: {created_at}\n\n"
        f"Source: {source}\n\n"
        f"## Refined transcript\n\n"
        f"{refined_text}\n\n"
        f"## Raw transcript\n\n"
        f"{raw_text}\n"
    )

    file_path.write_text(content, encoding="utf-8")

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT INTO transcripts
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            transcript_id,
            title,
            source,
            raw_text,
            refined_text,
            created_at,
            str(file_path.relative_to(VAULT_PATH))
        ))

        conn.execute("""
            INSERT INTO transcript_search
            VALUES (?, ?, ?, ?)
        """, (
            transcript_id,
            title,
            raw_text,
            refined_text
        ))

    return file_path


def get_transcripts():
    initialize_storage()

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT * FROM transcripts
            ORDER BY created_at DESC
        """).fetchall()

        return [dict(row) for row in rows]


def search_transcripts(query):
    initialize_storage()

    if not query.strip():
        return get_transcripts()

    safe_query = '"' + query.replace('"', '""') + '"'

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT transcripts.*
            FROM transcript_search
            JOIN transcripts
            ON transcript_search.id = transcripts.id
            WHERE transcript_search MATCH ?
            ORDER BY rank
        """, (safe_query,)).fetchall()

        return [dict(row) for row in rows]
