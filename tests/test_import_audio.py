import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from scipy.io.wavfile import write
from fastapi.testclient import TestClient

from chirp import storage, ai, api
from chirp.controller import ChirpController
from chirp.main import pipeline


class ImportTest(unittest.TestCase):
    def test_import_and_saved_audio(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(storage, VAULT_PATH=root, DB_PATH=root/"notes.db",
                                       TRANSCRIPT_PATH=root/"notes"))
        self.enterContext(patch.object(tempfile, "tempdir", str(root)))
        controller = ChirpController()
        self.enterContext(patch.object(api,"controller",controller))
        self.enterContext(patch.object(ai,"preferences",return_value=ai.Settings()))
        self.enterContext(patch("chirp.controller.pipeline",pipeline))
        self.enterContext(patch.dict(pipeline.__globals__,transcribe_long_audio=lambda p: {"text":"raw"},
                                     refine_text=lambda text:"clean"))
        client = TestClient(api.app,base_url="http://127.0.0.1:8765",headers={"X-Chirp-Desktop":"1"})
        original = root/"external.wav"
        write(original,44100,np.ones((44100,2),dtype=np.int16))
        data = original.read_bytes()
        uid = storage.save_recording(original,"microphone")
        before = storage.get_recordings()
        for route,args in [("import",dict(content=data)),("saved-audio",dict(json={"id":uid})),
                           ("import",dict(content=b"invalid"))]:
            response = client.post("/ai/"+route,**args)
            self.assertEqual(response.status_code,200)
            for _ in range(500):
                if controller.state=="idle":
                    break
                time.sleep(.02)
            self.assertEqual(controller.state,"idle")
            self.assertEqual(storage.get_recordings(),before)
            self.assertEqual(original.read_bytes(),data)
            self.assertEqual(storage.recording_path(uid).read_bytes(),data)
            self.assertEqual(list(root.glob("chirp_*")),[])
        notes=storage.get_transcripts()
        self.assertEqual({n["source"] for n in notes},{"import","saved_recording"})
        self.assertEqual([n["refined_text"] for n in notes],["clean","clean"])
        self.assertTrue(controller.error)
