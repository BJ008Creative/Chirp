import itertools
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from chirp import ai, local_transcribe as speech, local_llm, refine, storage, model_manager
from chirp.ai_api import Task,run


class Hybrid(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(ai,"PREFS",self.root/"ai.json"))
        if self._testMethodName != "test_real_local":
            self.enterContext(patch.object(speech,"HOME",self.root))
        self.enterContext(patch.dict(ai.cooldowns,clear=True))
        self.enterContext(patch.dict(os.environ,GROQ_API_KEY="fake"))
        self.enterContext(patch.multiple(storage,VAULT_PATH=self.root,TRANSCRIPT_PATH=self.root/"Notes",DB_PATH=self.root/"db"))
        self.addCleanup(speech.release)

    def test_eight_routes(self):
        for local in itertools.product([False,True],repeat=3):
            config = ai.Settings()
            ops = ["transcription","refinement","magify"]
            for i,k in enumerate(ops):
                if local[i]:
                    getattr(config,k).provider="local" if i==0 else "ollama"
            ai.save(config)
            job = ai.Job()
            ai.save(ai.Settings())
            for i,k in enumerate(ops):
                cloud,device = Mock(),Mock()
                ai.route(job,k,cloud,device)
                choice = getattr(config,k)
                (device if local[i] else cloud).assert_called_once_with(choice.local_model if local[i] else choice.groq_model)
                (cloud if local[i] else device).assert_not_called()

    def test_migration(self):
        ai.PREFS.write_text('{"magify":{"provider":"ollama","local_model":"llama3:latest"}}')
        cfg=ai.preferences()
        self.assertEqual(cfg.magify.local_model,"llama3:latest")
        self.assertEqual(cfg.refinement.provider,"groq")
        self.assertTrue(cfg.magify.allow_local_fallback)

    def test_fallback_and_cooldown(self):
        for status in [429,401,503,None]:
            ai.cooldowns.clear()
            exc=TimeoutError()
            exc.status_code=status
            cloud=Mock(side_effect=exc)
            local=Mock(return_value="ok")
            job=ai.Job()
            job.text="draft"
            self.assertEqual(ai.route(job,"magify",cloud,local),"ok")
            self.assertEqual(job.drafts,["draft"])
            self.assertFalse(job.text)
            ai.route(job,"magify",cloud,local)
            self.assertEqual(cloud.call_count,1)
            self.assertEqual(ai.route(job,"refinement",lambda m:"clean",local),"clean")

    def test_no_key_and_no_reverse_fallback(self):
        os.environ.pop("GROQ_API_KEY")
        job=ai.Job()
        job.settings.refinement.allow_local_fallback=False
        cloud,local=Mock(),Mock(side_effect=ai.Problem("missing"))
        with self.assertRaises(ai.Problem):
            ai.route(job,"refinement",cloud,local)
        local.assert_not_called()
        job.settings.magify.provider="ollama"
        with self.assertRaises(ai.Problem):
            ai.route(job,"magify",cloud,local)
        cloud.assert_not_called()

    def test_whisper_paths_and_cancel(self):
        self.assertFalse(speech.installed("tiny"))
        with self.assertRaises(ai.Problem):
            speech.path("../other")
        with self.assertRaises(ai.Problem):
            speech.load(ai.Job(),"tiny")
        job=ai.Job()
        job.cancel.set()
        with self.assertRaises(ai.Cancelled):
            model_manager.manage(job,"download","speech","tiny")

    def test_progress_offset_and_interruption(self):
        job=ai.Job()
        job.offset=300
        def decoded():
            yield SimpleNamespace(text="Hello",start=.3,end=1)
            self.assertEqual(job.raw,"Hello")
            job.cancel.set()
            yield SimpleNamespace(text="World",start=2,end=3)
        with patch.object(speech,"load") as load,patch("scipy.io.wavfile.read") as read:
            import numpy as np
            read.return_value=(16000,np.zeros(16000))
            load.return_value.transcribe.return_value=(decoded(),None)
            with self.assertRaises(ai.Cancelled):
                speech.decode(job,"base","sample")
        self.assertEqual(job.segments,[dict(text="Hello",start=300.3,end=301)])

    def test_lazy_load(self):
        with patch.object(speech,"installed",return_value=True),patch("faster_whisper.WhisperModel") as ctor:
            job=ai.Job()
            ctor.assert_not_called()
            speech.load(job,"tiny")
            speech.load(job,"tiny")
            ctor.assert_called_once()
            speech.release()
            ctor.side_effect=RuntimeError()
            with self.assertRaises(ai.Problem):
                speech.load(job,"tiny")

    def test_hide_reasoning(self):
        parts = ["<thi","nk>hidden", " words</th","ink>Notes"]
        self.assertEqual("".join(refine.visible(parts)), "Notes")

    def test_desktop_only(self):
        from chirp.api import app
        from fastapi.testclient import TestClient
        client=TestClient(app,base_url="http://127.0.0.1:8765")
        self.assertEqual(client.get("/ai/models").status_code,403)
        with patch.object(model_manager,"inventory",return_value={"key":False}):
            self.assertEqual(client.get("/ai/models",headers={"X-Chirp-Desktop":"1"}).json(),{"key":False})

    def test_discover(self):
        with patch.object(local_llm,"client") as client:
            c=client.return_value.__enter__.return_value
            c.get.return_value.raise_for_status.return_value.json.return_value={"models":[dict(name=n,size=1) for n in ("llama","embed","test-cloud")]}
            c.post.return_value.json.side_effect=[{"capabilities":["completion"]},{"capabilities":["embedding"]}]
            self.assertEqual(list(local_llm.models()),["llama"])
            client.side_effect=ConnectionError()
            self.assertFalse(local_llm.discover()["running"])

    def test_stream_and_version_metadata(self):
        uid=storage.save_transcript("raw","clean").stem
        for kind in ("magic","refined"):
            job=ai.Job()
            job.settings.magify.provider=job.settings.refinement.provider="ollama"
            def chunks(*args):
                yield "First "
                self.assertEqual(job.text,"First ")
                yield "second"
            with patch.object(refine,"stream",chunks),patch.object(refine,"Groq",side_effect=AssertionError):
                run(job,Task(id=uid,action=kind,content="clean"))
            self.assertFalse(job.error)
            note=storage.get_transcripts()[0]
            self.assertEqual(note["versions"][kind],"First second")
            self.assertIn("Ollama",note["metadata"][kind])
            self.assertEqual(note["raw_text"],"raw")

    def test_cancelled_generation_never_replaces_note(self):
        uid=storage.save_transcript("raw","clean").stem
        storage.save_version(uid,"magic","original")
        job=ai.Job()
        job.settings.magify.provider="ollama"
        def stop(*args):
            yield "incomplete"
            job.cancel.set()
            yield "late"
        with patch.object(refine,"stream",stop):
            run(job,Task(id=uid,action="magic",content="clean"))
        self.assertEqual(job.text,"incomplete")
        self.assertEqual(storage.get_transcripts()[0]["versions"]["magic"],"original")

    @unittest.skipUnless(os.getenv("CHIRP_TEST_LOCAL")=="1","opt-in inference")
    def test_real_local(self):
        job=ai.Job()
        job.settings.magify.provider="ollama"
        job.settings.magify.local_model="llama3:latest"
        token=ai.current.set(job)
        try:
            self.assertTrue(refine.generate_text("A test note about a blue pen.","magic"))
            audio=next((ai.ROOT/"models").glob("sherpa*/test_wavs/0.wav"))
            self.assertTrue(speech.decode(job,"tiny",audio)["text"])
        finally:
            ai.current.reset(token)

    def test_reject_remote_and_traversal(self):
        for name in ("qwen:cloud","../qwen","https://host/model","qwen;cmd"):
            with self.assertRaises(ValueError):
                ai.Settings(magify={"provider":"ollama","local_model":name,"groq_model":ai.TEXT[0]})

    def test_ollama_message_stream(self):
        job=ai.Job()
        job.settings.refinement.provider="ollama"
        token=ai.current.set(job)
        self.addCleanup(ai.current.reset,token)
        caps={"running":True,"models":{"llama3:latest":{"thinking":True}}}
        with patch.object(local_llm,"discover",return_value=caps),patch.object(local_llm,"client") as client:
            send=client.return_value.__enter__.return_value.stream
            send.return_value.__enter__.return_value.iter_lines.return_value=[
                '{"message":{"thinking":"private","content":"First "}}',
                '{"message":{"content":"sentence."},"done":true,"eval_count":2}'
            ]
            self.assertEqual(refine.refine_text("draft"),"First sentence.")
            self.assertFalse(send.call_args.kwargs["json"]["think"])
            self.assertEqual(job.tokens,2)

    def test_missing_ollama_and_missing_tag(self):
        for state in (False,True):
            with patch.object(local_llm,"discover",return_value={"running":state,"models":{}}):
                with self.assertRaises(ai.Problem):
                    list(local_llm.stream(ai.Job(),"unavailable",[]))

    def test_cloud_partial_fallback(self):
        job=ai.Job()
        job.raw="original"
        token=ai.current.set(job)
        self.addCleanup(ai.current.reset,token)
        def fail(*args):
            yield "Old"
            raise TimeoutError()
        with patch.object(refine,"groq_stream",fail),patch.object(refine,"stream",return_value=iter(["New"])):
            self.assertEqual(refine.refine_text(job.raw),"New")
            self.assertEqual(job.raw,"original")
            self.assertEqual(job.drafts,["Old"])
            self.assertIn("Ollama",job.models["refinement"])

    def test_corrupt_or_missing_model_no_download(self):
        path=speech.path("tiny")
        path.mkdir()
        (path/"config.json").write_text("{}")
        self.assertFalse(speech.installed("tiny"))
        with self.assertRaises(ai.Problem):
            speech.load(ai.Job(),"tiny")

    def test_chunking_preserves_input(self):
        for s in ("hello. next. "*900,"हिन्दी "*900,"a"*5000):
            chunks=list(refine.chunks(s,900))
            self.assertEqual("".join(chunks),s)
            self.assertTrue(all(len(c.encode())<=900 for c in chunks))
