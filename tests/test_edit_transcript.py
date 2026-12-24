import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chirp import storage


class NoteEditing(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(storage, VAULT_PATH=root,
                          TRANSCRIPT_PATH=root / "Transcripts", DB_PATH=root / "test.db"))
        self.file = storage.save_transcript("original words", "one two three four five six obsolete")
        self.uid = self.file.stem

    def test_edit_without_duplicate(self):
        before = storage.get_transcripts()[0]
        for value in ["updated", "meeting notes\n\n- café 🐥"]:
            storage.edit_transcript(self.uid, value)
            self.assertEqual(storage.get_transcripts(), [{**before, "refined_text": value}])
            self.assertIn(value + "\n\n## Raw transcript\n\noriginal words", self.file.read_text(encoding="utf8"))
        self.assertFalse(storage.search_transcripts("obsolete"))
        self.assertEqual(storage.search_transcripts("meeting")[0]["id"], self.uid)
        self.assertEqual(storage.search_transcripts("original")[0]["id"], self.uid)

    def test_changed_file(self):
        self.file.write_text("independent changes", encoding="utf8")
        with self.assertRaises(OSError):
            storage.edit_transcript(self.uid, "new text")
        self.assertEqual(self.file.read_text(), "independent changes")
        self.assertTrue(storage.search_transcripts("obsolete"))

    def test_file_error_rolls_back(self):
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                storage.edit_transcript(self.uid, "new text")
        self.assertTrue(storage.search_transcripts("obsolete"))
        self.assertFalse(storage.search_transcripts("new"))

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            storage.edit_transcript(self.uid, "   ")
        with self.assertRaises(KeyError):
            storage.edit_transcript("a" * 32, "new text")
