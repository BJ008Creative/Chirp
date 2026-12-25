import subprocess
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from chirp.system_audio import SystemAudioRecorder


class LoopbackRecovery(TestCase):
    @patch("subprocess.check_output", side_effect=["first", "second"])
    @patch("subprocess.Popen")
    def test_disconnect_then_new_device(self, spawn, sink):
        recorder = SystemAudioRecorder()
        self.addCleanup(recorder.close)
        spawn.return_value.wait.side_effect = [1, 1, subprocess.TimeoutExpired("parec", .3), 0]
        with self.assertRaises(RuntimeError):
            recorder.start()
        self.assertTrue(spawn.call_args.kwargs["stdout"].closed)
        recorder.start()
        self.assertIn("--device=second.monitor", spawn.call_args.args[0])
        spawn.call_args.kwargs["stdout"].write(np.array([-16384, 8192], "<i2").tobytes())
        np.testing.assert_equal(recorder.stop(), [-.5, .25])
        self.assertIsNone(recorder.stop())
