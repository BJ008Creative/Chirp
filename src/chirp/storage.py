from pathlib import Path
from datetime import datetime
from uuid import uuid4
from contextlib import closing
import re
import json
import sqlite3
import shutil


VAULT_PATH = Path.home() / "Documents" / "Chirp Vault"
TRANSCRIPT_PATH = VAULT_PATH / "Transcripts"
DB_PATH = VAULT_PATH / ".chirp" / "index.db"


def initialize_storage():
    TRANSCRIPT_PATH.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS recordings (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, source TEXT NOT NULL,
                keyword TEXT NOT NULL, created_at TEXT NOT NULL
            )
        """)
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
            CREATE TABLE IF NOT EXISTS note_versions (
                version INTEGER PRIMARY KEY, transcript_id TEXT NOT NULL,
                kind TEXT NOT NULL, content TEXT NOT NULL
            )
        """)
        conn.execute("""CREATE TABLE IF NOT EXISTS ai_metadata (
            transcript_id TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL,
            PRIMARY KEY(transcript_id,kind))""")
        conn.execute("CREATE INDEX IF NOT EXISTS note_lookup ON note_versions(transcript_id, kind, version)")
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

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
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

        from .ai import current
        job = current.get()
        if job:
            conn.execute("INSERT INTO ai_metadata VALUES (?,?,?)",(
                transcript_id,"source",json.dumps(dict(models=job.models,segments=job.segments,
                                                         notice=job.notice,drafts=job.drafts))))
    return file_path


def recording_path(recording_id):
    if len(recording_id) != 32 or any(c not in "0123456789abcdef" for c in recording_id):
        raise ValueError("Invalid recording ID")
    return VAULT_PATH / "Recordings" / f"{recording_id}.wav"


def save_recording(audio_path, source, keyword=""):
    initialize_storage()
    uid = uuid4().hex
    path = recording_path(uid)
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now().astimezone()
    label = "Microphone" if source == "microphone" else "System audio"
    try:
        shutil.copyfile(audio_path, path)
        with closing(sqlite3.connect(DB_PATH)) as conn, conn:
            conn.execute("INSERT INTO recordings VALUES (?, ?, ?, ?, ?)", (
                uid, f"{label} {now:%H:%M:%S}", source, keyword.strip(), now.isoformat()
            ))
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return uid


def get_recordings():
    initialize_storage()
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute("""
            SELECT id, title, keyword, source, created_at
            FROM recordings
            ORDER BY created_at DESC
        """)]


def delete_recording(uid):
    path = recording_path(uid)
    initialize_storage()
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        if not conn.execute("DELETE FROM recordings WHERE id=?", (uid,)).rowcount:
            raise KeyError(uid)
        if path.is_symlink():
            raise OSError("Unexpected recording link")
        # If Windows has locked the WAV, the database transaction rolls back.
        path.unlink(missing_ok=True)


def rename_title(uid, title):
    initialize_storage()
    title = " ".join(title.split())
    if not title or len(title) > 200:
        raise ValueError("Use a title of 1 to 200 characters")
    path = recording_path(uid)  # validate before constructing vault paths
    document = TRANSCRIPT_PATH / path.with_suffix(".md").name
    original = None
    temporary = document.with_suffix(".md.tmp")
    try:
        with closing(sqlite3.connect(DB_PATH)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            note = conn.execute("UPDATE transcripts SET title=? WHERE id=?", (title, uid))
            audio = conn.execute("UPDATE recordings SET title=? WHERE id=?", (title, uid))
            if not note.rowcount and not audio.rowcount:
                raise KeyError(uid)
            if note.rowcount:
                conn.execute("UPDATE transcript_search SET title=? WHERE id=?", (title, uid))
                data = document.read_bytes()
                heading, _, body = data.partition(b"\n")
                if not heading.startswith(b"# "):
                    raise ValueError("Unexpected Markdown heading")
                newline = b"\r\n" if heading.endswith(b"\r") else b"\n"
                temporary.write_bytes(f"# {title}".encode() + newline + body)
                temporary.replace(document)
                original = data
    except Exception:
        if original is not None:
            document.write_bytes(original)
        raise
    return {"id": uid, "title": title}


def edit_transcript(uid, text):
    if not text.strip() or "\x00" in text:
        raise ValueError("Enter some note text")
    document = TRANSCRIPT_PATH / recording_path(uid).with_suffix(".md").name
    initialize_storage()
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT refined_text FROM transcripts WHERE id=?", (uid,)).fetchone()
        if row is None:
            raise KeyError(uid)
        if document.is_symlink():
            raise OSError("Unexpected transcript link")
        original = document.read_bytes()
        newline = b"\r\n" if b"\r\n" in original else b"\n"
        prefix, marker, body = original.partition(newline * 2 + b"## Refined transcript" + newline * 2)
        old = row[0].encode().replace(b"\n", newline)
        if not marker or not body.startswith(old + newline * 2 + b"## Raw transcript"):
            raise OSError("Transcript file was changed outside Chirp")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        content = prefix + marker + text.encode().replace(b"\n", newline) + body[len(old):]
        conn.execute("UPDATE transcripts SET refined_text=? WHERE id=?", (text, uid))
        conn.execute("UPDATE transcript_search SET refined_text=? WHERE id=?", (text, uid))
        temporary = document.with_suffix(f".{uuid4().hex}.tmp")
        try:
            temporary.write_bytes(content)
            temporary.replace(document)
            try:
                conn.commit()
            except sqlite3.Error:
                document.write_bytes(original)
                raise
        finally:
            temporary.unlink(missing_ok=True)
    return {"id": uid, "refined_text": text}


def save_version(uid, kind, content, model=None):
    initialize_storage()
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        result = conn.execute("""
            INSERT INTO note_versions(transcript_id, kind, content)
            SELECT id, ?, ? FROM transcripts WHERE id=?
        """, (kind, content, uid))
        if not result.rowcount:
            raise KeyError(uid)
        if model:
            conn.execute("INSERT OR REPLACE INTO ai_metadata VALUES (?,?,?)",(uid,kind,json.dumps(model)))
    return {"id": uid, "kind": kind, "content": content}


# Older system recordings embedded segment offsets in titles and note bodies.
_OFFSET = re.compile(r"\[\d{2,}:\d{2}:\d{2}\][ \t]*")


def _with_versions(conn, rows):
    notes = []
    for row in rows:
        versions = conn.execute("""
            SELECT kind, content FROM note_versions WHERE transcript_id=?
            AND version IN (SELECT max(version) FROM note_versions
                            WHERE transcript_id=? GROUP BY kind)
        """, (row["id"], row["id"]))
        note = {**dict(row), "versions": dict(versions)}
        note["metadata"] = {k:json.loads(v) for k,v in conn.execute(
            "SELECT kind,data FROM ai_metadata WHERE transcript_id=?",(row["id"],))}
        if note["source"] == "system_audio" and not note["metadata"].get("source"):
            # Undo paragraph breaks introduced by the old segment formatter.
            note["refined_text"] = re.sub(
                r"\s+(?=\[\d{2,}:\d{2}:\d{2}\])", " ", note["refined_text"]
            )
            for field in ("title", "raw_text", "refined_text"):
                note[field] = _OFFSET.sub("", note[field]).strip()
            note["versions"] = {k: _OFFSET.sub("", v).strip()
                                for k, v in note["versions"].items()}
        notes.append(note)
    return notes


def delete_transcript(uid):
    if len(uid) != 32 or any(c not in "0123456789abcdef" for c in uid):
        raise ValueError("Invalid transcript ID")
    initialize_storage()
    document = TRANSCRIPT_PATH / f"{uid}.md"
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        if not conn.execute("DELETE FROM transcripts WHERE id=?", (uid,)).rowcount:
            raise KeyError(uid)
        conn.execute("DELETE FROM transcript_search WHERE id=?", (uid,))
        conn.execute("DELETE FROM ai_metadata WHERE transcript_id=?", (uid,))
        conn.execute("DELETE FROM note_versions WHERE transcript_id=?", (uid,))
        if document.is_symlink():
            raise OSError("Unexpected transcript link")
        try:
            original = document.read_bytes()
        except FileNotFoundError:
            return  # Allow cleanup of a note already removed outside Chirp.
        document.unlink()
        try:
            conn.commit()
        except sqlite3.Error:
            with document.open("xb") as restored:
                restored.write(original)
            raise


def get_transcripts():
    initialize_storage()

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT * FROM transcripts
            ORDER BY created_at DESC
        """).fetchall()

        return _with_versions(conn, rows)


def search_transcripts(query):
    initialize_storage()

    if not query.strip():
        return get_transcripts()

    safe_query = '"' + query.replace('"', '""') + '"'

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT transcripts.*
            FROM transcript_search
            JOIN transcripts
            ON transcript_search.id = transcripts.id
            WHERE transcript_search MATCH ?
            ORDER BY rank
        """, (safe_query,)).fetchall()

        return _with_versions(conn, rows)
