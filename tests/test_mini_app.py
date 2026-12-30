"""The mini app link, its history and what happens when Telegram refuses it."""

import json
import time
import unittest
import zlib
from base64 import urlsafe_b64decode
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import mini_app
import telegram_bot
from grades import Course, Report
from monitor import Monitor, load
from settings import read_settings
from telegram_bot import TelegramError

URL = "https://example.test/app/"
TOKEN = "123456:" + "x" * 30


def report(grade="", gpa="4.00"):
    courses = [Course("A", "1", "Signals · Сигналы", "A0"), Course("B", "1", "Database", grade)]
    return Report(courses, f"GPA {gpa} · Credits Attempted 6 · Credits Acquired 3")


def unpack(link):
    page, _, packed = link.partition("#")
    data = zlib.decompress(urlsafe_b64decode(packed + "=" * (-len(packed) % 4)), wbits=-15)
    return page, json.loads(data)


class LinkTests(unittest.TestCase):
    def test_grades_travel_only_after_the_hash(self):
        history = [
            {"at": 5, "gpa": "4.00", "changes": []},
            {"at": 9, "gpa": "4.25", "changes": [["B/1", "", "A+"], ["GONE/1", "", "F"]]},
        ]
        link = mini_app.link(URL, report("A+", "4.25"), 9.7, history)
        self.assertRegex(link, rf"^{URL}#[\w-]+$")
        page, data = unpack(link)
        self.assertEqual(page, URL)
        self.assertEqual((data["at"], data["gpa"]), (9, "4.25"))
        self.assertEqual((data["attempted"], data["acquired"]), ("6", "3"))
        self.assertEqual(data["courses"][0], ["A", "1", "Signals · Сигналы", "A0"])
        self.assertEqual(data["history"], [[5, "4.00", []], [9, "4.25", [[1, "", "A+"]]]])

    def test_long_history_loses_its_oldest_part_and_huge_reports_get_no_link(self):
        history = [{"at": i * 7919, "gpa": f"{i}.17", "changes": []} for i in range(900)]
        link = mini_app.link(URL, report(), 0, history)
        self.assertLessEqual(len(link), mini_app.MAX_LINK)
        kept = unpack(link)[1]["history"]
        self.assertEqual(kept[-1][0], 899 * 7919)
        self.assertLess(len(kept), 900)
        with patch("mini_app.MAX_LINK", 50):
            self.assertEqual(mini_app.link(URL, report(), 0, []), "")


class MonitorAppTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "state.json"
        self.monitor = Monitor(self.path, {}, app_url=URL)
        patcher = patch("monitor.set_app_button")
        self.button = patcher.start()
        self.addCleanup(patcher.stop)

    def history(self):
        return [(m["gpa"], m["changes"]) for m in load(self.path)["history"]]

    def test_history_records_only_what_moved(self):
        self.monitor.record(report())
        self.monitor.record(report())
        self.monitor.record(report("A+", "4.25"))
        self.monitor.record(report("A+", ""))
        self.monitor.record(report("A+", "4.30"))
        self.assertEqual(
            self.history(), [("4.00", []), ("4.25", [["B/1", "", "A+"]]), ("4.30", [])]
        )
        self.monitor.record(report("", "0.00"), new_term=True)
        self.assertEqual(self.history(), [("0.00", [])])

    def test_state_from_an_older_version_starts_a_history(self):
        self.monitor.record(report())
        self.monitor.state.pop("history")
        self.assertTrue(self.monitor.app().startswith(URL + "#"))
        self.monitor.record(report())
        self.assertEqual(self.history(), [("4.00", [])])

    def test_menu_button_follows_changes_without_a_call_every_minute(self):
        self.monitor.record(report())
        self.monitor.share_app()
        self.monitor.record(report())
        self.monitor.share_app()
        self.button.assert_called_once()
        self.monitor.record(report("A+"))
        self.button.side_effect = TelegramError("Offline")
        self.monitor.share_app()
        self.assertEqual(unpack(self.button.call_args.args[1])[1]["courses"][1][3], "A+")
        self.monitor.app_shared = time.time() - 301
        self.monitor.share_app()
        self.assertEqual(self.button.call_count, 3)

    def test_messages_open_the_app_only_when_it_is_set_up(self):
        self.monitor.record(report())
        self.monitor.record(report("A+"))
        self.assertTrue(self.monitor.queue[0]["buttons"][0][1].startswith(URL + "#"))
        self.assertTrue(self.monitor.grades()[0]["buttons"][0][1].startswith(URL + "#"))
        plain = Monitor(self.path, {})
        self.assertNotIn("https://", json.dumps(plain.grades()))
        plain.share_app()
        self.button.assert_not_called()


class TelegramAppTests(unittest.TestCase):
    message = {"text": "New grade", "buttons": [["Open", URL + "#x"], ["All", "grades"]]}
    bot = {"token": TOKEN, "chat_id": 5}

    def test_app_button_and_menu_button_format(self):
        with patch("telegram_bot.call") as call:
            telegram_bot.send(self.bot, self.message)
            row = call.call_args.kwargs["reply_markup"]["inline_keyboard"][0]
            self.assertEqual(row[0], {"text": "Open", "web_app": {"url": URL + "#x"}})
            self.assertEqual(row[1], {"text": "All", "callback_data": "grades"})
            telegram_bot.set_app_button(self.bot, URL)
            self.assertEqual(call.call_args.kwargs["menu_button"]["web_app"], {"url": URL})
            telegram_bot.set_app_button(self.bot, "")
            self.assertEqual(call.call_args.kwargs["menu_button"], {"type": "default"})

    def test_refused_link_never_holds_back_the_grade(self):
        refused = TelegramError("Rejected")
        refused.code, refused.reason = 400, "Bad Request: BUTTON_URL_INVALID"
        with patch("telegram_bot.call", side_effect=[refused, {"message_id": 1}]) as call:
            telegram_bot.send(self.bot, self.message)
        self.assertEqual(call.call_args.kwargs["text"], "New grade")
        self.assertNotIn("web_app", json.dumps(call.call_args.kwargs["reply_markup"]))
        refused.reason = "Bad Request: message is not modified"
        with (
            patch("telegram_bot.call", side_effect=refused) as call,
            self.assertRaises(TelegramError),
        ):
            telegram_bot.edit(self.bot, 3, self.message)
        call.assert_called_once()

    def test_setting_accepts_only_a_plain_https_page(self):
        with TemporaryDirectory() as folder, patch.dict("os.environ", {}, clear=True):
            env = Path(folder) / ".env"
            env.write_text(f"MINI_APP_URL={URL}\n")
            self.assertEqual(read_settings(env).app_url, URL)
            for bad in ("http://example.test/", URL + "?a=1", URL + "#x", "https://example.test"):
                env.write_text(f"MINI_APP_URL={bad}\n")
                with self.subTest(url=bad), self.assertRaises(SystemExit):
                    read_settings(env)


if __name__ == "__main__":
    unittest.main()
