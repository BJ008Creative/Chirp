import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from chirp import storage, refine, ai
import os


class NoteVersions(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,GROQ_API_KEY="test"))
        self.enterContext(patch.dict(ai.cooldowns,clear=True))
        self.enterContext(patch.object(ai,"preferences",return_value=ai.Settings()))

    def response(self,groq,choice):
        create = groq.return_value.__enter__.return_value.chat.completions.create
        choice.delta = choice.message
        create.return_value.__enter__.return_value = [SimpleNamespace(choices=[choice])]
        return create

    def test_independent_edits_and_cleanup(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(storage, VAULT_PATH=root,
                          TRANSCRIPT_PATH=root / "Transcripts", DB_PATH=root / "test.db"))
        uid = storage.save_transcript("speech", "timestamped").stem
        self.assertEqual(storage.get_transcripts()[0]["versions"], {})
        storage.save_version(uid, "magic", "first")
        storage.save_version(uid, "refined", "clean")
        storage.save_version(uid, "magic", "edited")
        row = storage.search_transcripts("speech")[0]
        self.assertEqual(row["versions"], {"magic": "edited", "refined": "clean"})
        self.assertEqual((row["raw_text"], row["refined_text"]), ("speech", "timestamped"))
        storage.delete_transcript(uid)
        with self.assertRaises(KeyError):
            storage.save_version(uid, "magic", "late")
        with storage.closing(storage.sqlite3.connect(storage.DB_PATH)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM note_versions").fetchone()[0], 0)

    @patch("chirp.refine.Groq")
    def test_models(self, groq):
        create = groq.return_value.chat.completions.create
        choice = SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="result"))
        create = self.response(groq,choice)
        for kind, model in [("magic", "120b"), ("refined", "20b")]:
            self.assertEqual(refine.generate_text("words", kind), "result")
            self.assertEqual(create.call_args.kwargs["model"], "openai/gpt-oss-" + model)

    @patch("chirp.refine.Groq")
    def test_no_partial_versions(self, groq):
        create = groq.return_value.chat.completions.create
        for finish, text in [("length", "unfinished"), ("stop", " ")]:
            ai.cooldowns.clear()
            self.response(groq,SimpleNamespace(finish_reason=finish, message=SimpleNamespace(content=text)))
            with patch("chirp.local_llm.discover",return_value={"running":False}), self.assertRaises(ai.Problem):
                refine.generate_text("words", "magic")

    def test_old_system_offsets_hidden_without_rewriting_files(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(storage, VAULT_PATH=root,
                          TRANSCRIPT_PATH=root / "Transcripts", DB_PATH=root / "test.db"))
        path = storage.save_transcript("Welcome", "[00:00:00] Welcome", "system_audio")
        original = path.read_bytes()
        storage.save_version(path.stem, "magic", "Meet at 10:30 [00:01:12]")
        note = storage.get_transcripts()[0]
        self.assertEqual(note["title"], "Welcome")
        self.assertEqual(note["refined_text"], "Welcome")
        self.assertEqual(note["versions"]["magic"], "Meet at 10:30")
        self.assertEqual(path.read_bytes(), original)

    def test_automatic_refinement_and_fallback(self):
        from importlib import import_module
        main = import_module("chirp.main")
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        save = self.enterContext(patch.object(main, "save_transcript"))
        copy = self.enterContext(patch.object(main.pyperclip, "copy"))
        self.enterContext(patch.object(main, "transcribe_audio", return_value="hi"))
        self.enterContext(patch.object(main, "transcribe_long_audio", return_value={"text": "hi"}))
        clean = self.enterContext(patch.object(main, "refine_text", return_value="Hi."))
        main.pipeline(root / "mic.wav")
        copy.assert_called_once_with("Hi.")
        save.assert_called_once_with("hi", "Hi.", source="microphone")
        main.pipeline(root / "system.wav", "system_audio", "transcription")
        save.assert_called_with("hi", "Hi.", source="system_audio")
        self.assertEqual(clean.call_count, 2)
        clean.side_effect = RuntimeError("offline")
        main.pipeline(root / "offline.wav")
        save.assert_called_with("hi", "hi", source="microphone")

    @patch("chirp.refine.Groq")
    def test_clean_prose_but_keep_markdown_blocks(self, groq):
        create = groq.return_value.chat.completions.create
        text = "A thought.\r\nMore detail.\n \nA new topic."
        choice = SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=text))
        create = self.response(groq,choice)
        self.assertEqual(refine.refine_text("one\ntwo"), "A thought. More detail.\n\nA new topic.")
        self.assertEqual(create.call_args.kwargs["messages"][1]["content"], "one two")
        choice.message.content = "# Topic\n\n## Details\n\nFirst.\nSecond."
        self.assertEqual(refine.generate_text("one", "magic"), choice.message.content)

    def test_legacy_segment_spacing(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(storage, VAULT_PATH=root,
                          TRANSCRIPT_PATH=root / "Transcripts", DB_PATH=root / "test.db"))
        storage.save_transcript("One two", "[00:00:00] One\n\n[00:00:05] two", "system_audio")
        self.assertEqual(storage.get_transcripts()[0]["refined_text"], "One two")
