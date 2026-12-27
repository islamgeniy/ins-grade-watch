"""What the owner sees after each command or button tap."""

import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from grades import Course, Report
from monitor import Monitor, load
from telegram_bot import Action, TelegramError

REPORT = Report([Course("A", "1", "Signals", "A0"), Course("B", "1", "Database", "")], "GPA 4.00")


class ChatTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "state.json"
        self.monitor = Monitor(self.path, {})
        self.monitor.record(REPORT)
        for name in ("send", "edit", "acknowledge", "read_actions"):
            patcher = patch(f"monitor.{name}")
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        self.send.return_value = {"message_id": 7}

    def sent(self):
        return self.send.call_args.args[1]["text"]

    def edited(self):
        return self.edit.call_args.args[2]["text"]

    def test_each_command_gets_one_reply(self):
        for name, expected in {
            "grades": "Your grades",
            "status": "Watching INS",
            "help": "/check",
            "start": "/check",
            "": "/help",
            "nonsense": "/help",
        }.items():
            with self.subTest(command=name):
                self.send.reset_mock()
                self.assertFalse(self.monitor.answer(Action(name)))
                self.send.assert_called_once()
                self.assertIn(expected, self.sent())

    def test_button_updates_its_own_message(self):
        self.assertFalse(self.monitor.answer(Action("status", 3, "q")))
        self.acknowledge.assert_called_once()
        self.assertEqual(self.edit.call_args.args[1], 3)
        self.assertIn("Watching INS", self.edited())
        self.send.assert_not_called()

    def test_expired_tap_and_failed_edit_still_get_an_answer(self):
        self.acknowledge.side_effect = TelegramError("too old")
        self.edit.side_effect = TelegramError("gone")
        self.monitor.answer(Action("grades", 3, "q"))
        self.assertIn("Your grades", self.sent())
        unchanged = TelegramError("same")
        unchanged.code, unchanged.reason = 400, "Bad Request: message is not modified"
        self.edit.side_effect = unchanged
        self.send.reset_mock()
        self.monitor.answer(Action("grades", 3, "q"))
        self.send.assert_not_called()

    def test_check_command_replaces_its_progress_message(self):
        self.read_actions.return_value = (5, [Action("check"), Action("status")])
        self.assertTrue(self.monitor.listen(60))
        self.assertEqual(load(self.path)["offset"], 5)
        self.monitor.attempted = time.time()
        self.monitor.record(REPORT)
        self.monitor.listen(0)
        self.assertEqual(self.edit.call_args.args[1], 7)
        self.assertIn("Your grades", self.edited())
        self.edit.reset_mock()
        self.monitor.listen(0)
        self.edit.assert_not_called()

    def test_failed_check_never_shows_old_grades_as_the_result(self):
        self.assertTrue(self.monitor.answer(Action("check", 3, "q")))
        self.monitor.attempted = time.time() + 1
        self.monitor.failure(paused=False)
        self.monitor.listen(0)
        self.assertIn("isn’t responding", self.edited())
        self.monitor.attempted = time.time()
        self.assertFalse(self.monitor.answer(Action("check", 3, "q")))
        self.assertIn("isn’t responding", self.edited())

    def test_repeated_checks_do_not_hammer_ins(self):
        self.monitor.attempted = time.time()
        self.assertFalse(self.monitor.answer(Action("check")))
        self.assertIn("Your grades", self.sent())

    def test_paused_offers_retry_and_only_that_reaches_ins(self):
        self.assertFalse(self.monitor.answer(Action("resume", 3, "q")))  # old button, not paused
        self.monitor.failure(paused=True)
        self.assertIn(["🔑 Try signing in again", "resume"], self.monitor.queue[0]["buttons"])
        for name in ("check", "status", "grades"):
            self.assertFalse(self.monitor.answer(Action(name)))
        self.assertTrue(self.monitor.answer(Action("resume", 3, "q")))
        self.assertIn("Checking", self.edited())
        self.monitor.attempted = time.time() + 1
        self.monitor.listen(0)
        self.assertIn("Paused", self.edited())

    def test_grades_survive_restart_and_old_state_file(self):
        restarted = Monitor(self.path, {})
        self.assertIn("Signals", restarted.grades()[0]["text"])
        restarted.state.pop("report")
        self.assertIn("No grades read yet", restarted.grades()[0]["text"])
        restarted.record(REPORT)
        self.assertEqual(restarted.queue, [])

    def test_telegram_outage_does_not_end_the_wait_early(self):
        self.read_actions.side_effect = [TelegramError("Offline"), (1, [Action("check")])]
        with patch("monitor.time.sleep") as sleep:
            self.assertTrue(self.monitor.listen(60))
        self.assertAlmostEqual(sleep.call_args.args[0], 30, delta=1)
