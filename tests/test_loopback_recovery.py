from unittest import TestCase
from unittest.mock import Mock, patch
from chirp import system_audio as sound


class LoopbackRecovery(TestCase):
    def setUp(self):
        self.enterContext(patch.object(sound, "sleep"))
        self.log = self.enterContext(patch.object(sound, "log_failure"))
        self.factory = self.enterContext(patch.object(sound.pyaudio, "PyAudio"))
        self.recorder = sound.SystemAudioRecorder()
        self.addCleanup(self.recorder.close)

    def host(self, index):
        host = Mock()
        host.get_default_wasapi_loopback.return_value = dict(
            index=index, name="test", defaultSampleRate=48000, maxInputChannels=2)
        return host

    def test_retry_after_device_disconnect_and_refresh_on_next_session(self):
        first, second, third = [self.host(i) for i in range(3)]
        first.open.return_value.start_stream.side_effect = OSError("Disconnected")
        self.factory.side_effect = [first, second, third]
        self.recorder.start()
        first.open.return_value.close.assert_called_once()
        first.terminate.assert_called_once()
        self.assertEqual(second.open.call_args.kwargs["input_device_index"], 1)
        self.recorder.callback(bytes(9600), 2400, None, 0)
        self.assertEqual(len(self.recorder.stop()), 800)
        second.terminate.assert_called_once()
        self.recorder.start()
        self.assertEqual(third.open.call_args.kwargs["input_device_index"], 2)
        self.assertIsNone(self.recorder.stop())
        third.terminate.assert_called_once()

    def test_no_device_retries_once_and_can_recover(self):
        host = self.host(1)
        host.get_default_wasapi_loopback.side_effect = LookupError("No default output")
        self.factory.side_effect = [host, host, self.host(3)]
        with self.assertRaisesRegex(RuntimeError, "No default output"):
            self.recorder.start()
        self.assertEqual(host.terminate.call_count, 2)
        self.assertEqual(self.log.call_count, 2)
        self.assertFalse(self.recorder.is_recording)
        self.recorder.start()
        self.assertTrue(self.recorder.is_recording)
