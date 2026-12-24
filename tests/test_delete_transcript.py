import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from chirp import storage


class TranscriptDeletion(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.enterContext(patch.multiple(storage, VAULT_PATH=root,
                          TRANSCRIPT_PATH=root / "Transcripts", DB_PATH=root / "test.db"))
        self.note = storage.save_transcript("sample", "Unique phrase")

    def test_only_target_removed(self):
        other = storage.save_transcript("second", "Keep me")
        audio = storage.recording_path(self.note.stem)
        audio.parent.mkdir()
        audio.write_bytes(b"test")
        storage.delete_transcript(self.note.stem)
        self.assertFalse(self.note.exists())
        self.assertTrue(other.exists())
        self.assertEqual(audio.read_bytes(), b"test")
        self.assertEqual([n["id"] for n in storage.get_transcripts()], [other.stem])
        with closing(sqlite3.connect(storage.DB_PATH)) as db:
            self.assertFalse(db.execute("SELECT id FROM transcript_search WHERE id=?",
                                        (self.note.stem,)).fetchall())
        with self.assertRaises(KeyError):
            storage.delete_transcript(self.note.stem)

    def test_locked_file_rolls_back(self):
        with patch.object(Path, "unlink", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                storage.delete_transcript(self.note.stem)
        self.assertTrue(self.note.exists())
        self.assertEqual(storage.search_transcripts("Unique")[0]["id"], self.note.stem)

    def test_missing_file_and_invalid_id(self):
        with self.assertRaises(ValueError):
            storage.delete_transcript("../test")
        self.note.unlink()
        storage.delete_transcript(self.note.stem)
        self.assertEqual(storage.get_transcripts(), [])
