"""Exercise the private desktop shutdown pipe without opening audio devices."""
from io import StringIO
from threading import Lock
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from run_backend import supervise


class DesktopShutdown(TestCase):
    def setUp(self):
        self.server = SimpleNamespace(should_exit=False)
        self.controller = SimpleNamespace(
            lock=Lock(), closing=False, state="idle", _stop_locked=Mock()
        )
        self.reply = StringIO()

    def test_idle_shutdown(self):
        with patch("sys.stdin", StringIO("quit\n")):
            supervise(self.server, self.controller, self.reply)
        self.assertEqual(self.reply.getvalue(), "closing\n")
        self.assertTrue(self.controller.closing)
        self.assertTrue(self.server.should_exit)

    def test_busy_quit_can_be_retried(self):
        def commands():
            for state in ("recording", "processing"):
                self.controller.state = state
                yield "quit\n"
                self.assertFalse(self.controller.closing)
                self.assertFalse(self.server.should_exit)
            self.controller.state = "idle"
            yield "quit\n"

        with patch("sys.stdin", commands()):
            supervise(self.server, self.controller, self.reply)
        self.assertEqual(self.reply.getvalue(), "busy\nbusy\nclosing\n")
        self.controller._stop_locked.assert_not_called()

    def test_parent_disconnect_finishes_recording(self):
        self.controller.state = "recording"
        with patch("sys.stdin", StringIO()):
            supervise(self.server, self.controller, self.reply)
        self.controller._stop_locked.assert_called_once()
        self.assertTrue(self.server.should_exit)
