import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from scipy.io import wavfile
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chirp import storage
from chirp.playback import playback_response


class SavedAudio(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(storage, VAULT_PATH=root,
            TRANSCRIPT_PATH=root/"Transcripts", DB_PATH=root/"index.db"))
        self.source = root / "source.wav"
        wavfile.write(self.source, 16000, np.tile(np.array([-60, 0, 60], dtype="int16"), 30000))
        self.uid = storage.save_recording(self.source, "microphone")
        self.path = storage.recording_path(self.uid)

    def test_gain_and_seeking(self):
        app = FastAPI()
        outputs = []

        @app.get("/")
        def playback():
            response = playback_response(self.path)
            outputs.append(response.path)
            return response

        client = TestClient(app)
        data = client.get("/").content
        rate, samples = wavfile.read(io.BytesIO(data))
        self.assertEqual(rate, 16000)
        self.assertEqual(len(samples), 90000)
        self.assertEqual(samples.max(), 24000)
        self.assertEqual(samples.min(), -24000)
        partial = client.get("/", headers={"Range": "bytes=100-199"})
        self.assertEqual(partial.status_code, 206)
        self.assertEqual(partial.content, data[100:200])
        self.assertTrue(all(not p.exists() for p in outputs))
        self.assertEqual(self.path.read_bytes(), self.source.read_bytes())

    def test_preserve_loud_and_silent(self):
        for sample in (0, -32768, 20000):
            wavfile.write(self.path, 16000, np.array([sample], dtype="int16"))
            self.assertEqual(playback_response(self.path).path, self.path)

    def test_rename_delete_recording_only(self):
        note = storage.save_transcript("raw", "refined")
        storage.rename_title(self.uid, "Lecture")
        self.assertEqual(storage.get_recordings()[0]["title"], "Lecture")
        storage.delete_recording(self.uid)
        self.assertFalse(self.path.exists())
        self.assertEqual(storage.get_recordings(), [])
        self.assertTrue(note.exists())
        self.assertEqual(len(storage.get_transcripts()), 1)

    def test_locked_wav(self):
        with patch.object(Path, "unlink", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                storage.delete_recording(self.uid)
        self.assertTrue(self.path.exists())
        self.assertEqual(storage.get_recordings()[0]["id"], self.uid)
