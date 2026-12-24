"""No microphone, external services or user vault required."""
import sys
import unittest
from pathlib import Path
from threading import Barrier, Event, Thread
from unittest.mock import Mock, patch

import numpy as np

from chirp.keyword import Config, KeywordListener, SherpaDetector, encode_phrase
from chirp.recorder import AudioRecorder

# The dictation pipeline constructs network clients on import.
with patch.dict(sys.modules, {"chirp.main": Mock(), "chirp.system_audio": Mock()}):
    from chirp.controller import ChirpController


class KeywordTests(unittest.TestCase):
    def test_spelling(self):
        tokenizer = Mock()
        tokenizer.encode.return_value = ["▁STOP", "▁RE", "CORD"]
        vocab = set(tokenizer.encode.return_value)
        self.assertEqual(encode_phrase(" stop,  reCord! ", tokenizer, vocab), "▁STOP ▁RE CORD")
        tokenizer.encode.assert_called_once_with("STOP RECORD", out_type=str)
        for bad in ["", "!!!", "123"]:
            with self.assertRaises(ValueError):
                encode_phrase(bad, tokenizer, vocab)
        with self.assertRaises(ValueError):
            encode_phrase("stop", tokenizer, set())

    def test_settings(self):
        for options in ({"threshold": 2}, {"score": float("nan")}, {"blanks": -1}, {"confidence": -1}):
            with self.assertRaises(ValueError):
                Config(Path("."), **options)

    def test_audio_shared(self):
        mic = AudioRecorder()
        mic.listener = Mock()
        block = np.ones((320, 1), np.float32)
        mic.callback(block, len(block), None, None)
        block.fill(0)
        self.assertIs(mic.listener.feed.call_args.args[0], mic.chunks[0])
        self.assertTrue(mic.chunks[0].all())

    def test_one_match_and_fallback(self):
        callback = Mock()
        windows = Mock()
        windows.check.return_value = False
        windows.accept.return_value = True
        factory = Mock(side_effect=[FileNotFoundError(), windows])
        with self.assertLogs("chirp.keyword"):
            listener = KeywordListener("stop", callback, "auto", factory)
            for i in range(10):
                listener.feed(i)
            listener.worker.join(2)
        self.assertEqual([call.args[0] for call in factory.call_args_list], ["sherpa", "windows"])
        callback.assert_called_once_with(listener, True)
        windows.close.assert_called_once()

    def test_cancel_during_load(self):
        gate = Event()
        callback = Mock()
        def factory(*args):
            gate.wait(2)
            return Mock()
        listener = KeywordListener("stop", callback, factory=factory)
        listener.close()
        gate.set()
        listener.worker.join(2)
        self.assertFalse(listener.worker.is_alive())
        callback.assert_not_called()

    def test_overflow_disables_detection(self):
        gate = Event()
        callback = Mock()
        def factory(*args):
            gate.wait(2)
            return Mock()
        listener = KeywordListener("stop", callback, factory=factory)
        for _ in range(513):
            listener.feed(None)
        gate.set()
        listener.worker.join(2)
        callback.assert_called_once_with(listener, False)

    def test_failed_worker_keeps_manual_stop(self):
        controller = ChirpController()
        mic = controller.microphone
        mic.start = Mock()
        mic.stop = Mock(return_value=None)
        controller.state = "recording"
        controller.active_recorder = mic
        mic.listener = Mock()
        controller._heard(mic.listener, False)
        self.assertTrue(controller.keyword_warning)
        self.assertEqual(controller.state, "recording")
        controller.stop()
        mic.stop.assert_called_once()

    def test_no_engine_available(self):
        finished = Mock()
        factory = Mock(side_effect=RuntimeError("unavailable"))
        with self.assertLogs("chirp.keyword"):
            listener = KeywordListener("stop", finished, "auto", factory)
            listener.worker.join(2)
        self.assertEqual(factory.call_count, 2)
        finished.assert_called_once_with(listener, False)

    def test_cancel_while_decoding(self):
        entered, release = Event(), Event()
        def decode(chunk):
            entered.set()
            release.wait(2)
            return True
        detector = Mock()
        detector.accept.side_effect = decode
        detector.check.return_value = False
        finished = Mock()
        listener = KeywordListener("stop", finished, "sherpa", Mock(return_value=detector))
        listener.feed(np.zeros(320))
        self.assertTrue(entered.wait(2))
        listener.close()
        release.set()
        listener.worker.join(2)
        finished.assert_not_called()
        detector.close.assert_called_once()

    def test_stale_callback(self):
        c = ChirpController()
        c.state = "recording"
        c.microphone.listener = Mock()
        c._heard(Mock(), True)
        self.assertEqual(c.state, "recording")

    def test_stop_race(self):
        for _ in range(40):
            c = ChirpController()
            c.state = "recording"
            c.active_recorder = c.microphone
            c.microphone.stop = Mock(return_value=None)
            listener = c.microphone.listener = Mock()
            barrier = Barrier(2)
            def automatic():
                barrier.wait()
                c._heard(listener, True)
            thread = Thread(target=automatic, daemon=True)
            thread.start()
            barrier.wait()
            try:
                c.stop()
            except RuntimeError as error:
                self.assertEqual(str(error), "No active recording.")
            thread.join(1)
            self.assertFalse(thread.is_alive())
            c.microphone.stop.assert_called_once()
            listener.close.assert_called_once()
            self.assertEqual(c.state, "idle")

    def test_real_model_reuse_and_isolation(self):
        config = Config.environment()
        folder = config.directory / "test_wavs"
        if not folder.is_dir():
            self.skipTest("Install the official speech model for integration tests")
        from scipy.io.wavfile import read
        first = SherpaDetector("light up", config)
        second = SherpaDetector("purple elephant", config)
        self.assertIs(first.model, second.model)
        self.assertIsNot(first.stream, second.stream)
        rate, pcm = read(folder / "0.wav")
        self.assertEqual(rate, 16000)
        samples = pcm.astype(np.float32) / 32768
        for i in range(0, len(samples), 320):
            block = samples[i:i + 320]
            if not first.check():
                first.accept(block)
            self.assertFalse(second.accept(block))
        self.assertTrue(first.check())

    def test_model_to_controller(self):
        config = Config.environment()
        audio = config.directory / "test_wavs" / "0.wav"
        if not audio.is_file():
            self.skipTest("Install the model sample audio")
        from scipy.io.wavfile import read
        _, pcm = read(audio)
        c = ChirpController()
        c.microphone.start = Mock()
        c.microphone.stop = Mock(return_value=pcm)
        c.process = Mock()
        with patch.dict("os.environ", CHIRP_KWS_ENGINE="sherpa"):
            c.start(mode="recording", keyword="light up")
        listener = c.microphone.listener
        samples = pcm.astype(np.float32).reshape(-1, 1) / 32768
        for i in range(0, len(samples), 320):
            block = samples[i:i + 320]
            c.microphone.callback(block, len(block), None, None)
        listener.worker.join(10)
        self.assertFalse(listener.worker.is_alive())
        self.assertEqual(c.get_status()["state"], "processing")
        c.microphone.stop.assert_called_once()
        c.process.assert_called_once_with(pcm, "microphone", "recording", "light up")
