import argparse
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import watch
from grades import Course, Report
from monitor import load, save
from settings import read_settings

TOKEN = "12345:" + "x" * 30
PASSWORD = "x$!#=:' spaces & $(ignored) \\"
EXAMPLE = (
    f"INS_LOGIN=demo\nINS_PASSWORD={PASSWORD}\nTELEGRAM_BOT_TOKEN={TOKEN}\nTELEGRAM_CHAT_ID=42\n"
)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.env = self.root / ".env"
        environment = patch.dict(os.environ, {}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)

    def test_no_file_means_original_manual_setup(self):
        settings = read_settings(self.env)
        self.assertIsNone(settings.credentials)
        self.assertIsNone(settings.bot)
        self.assertEqual(settings.interval, 60)

    def test_private_values_literal_and_host_overrides(self):
        self.env.write_text("# local\n" + EXAMPLE)
        os.environ.update(INS_LOGIN="other", CHECK_INTERVAL_SECONDS="120")
        settings = read_settings(self.env)
        self.assertEqual(settings.credentials, {"id": "other", "password": PASSWORD})
        self.assertEqual(settings.interval, 120)
        self.assertEqual(settings.bot, {"token": TOKEN, "chat_id": 42})
        self.assertNotIn(PASSWORD, repr(settings))
        self.assertNotIn(TOKEN, repr(settings))

    def test_reject_partial_invalid_or_non_private_without_echoing_secrets(self):
        for value in (
            f"INS_PASSWORD={PASSWORD}",
            f"TELEGRAM_BOT_TOKEN={TOKEN}",
            "CHECK_INTERVAL_SECONDS=12",
            f"bad {PASSWORD}",
            EXAMPLE + "INS_LOGIN=test",
            EXAMPLE.replace("CHAT_ID=42", "CHAT_ID=-42"),
        ):
            with self.subTest(setting=value.split("=")[0]):
                self.env.write_text(value)
                with self.assertRaises(SystemExit) as error:
                    read_settings(self.env)
                self.assertNotIn(TOKEN, str(error.exception))
                self.assertNotIn(PASSWORD, str(error.exception))

    def test_env_wizard_reuses_bot_and_protects_existing_file(self):
        bot_file = self.root / "bot.json"
        save(bot_file, {"token": TOKEN, "chat_id": 42})
        template = Path(__file__).parents[1].joinpath(".env.example").read_bytes()
        self.env.write_bytes(template)
        (self.root / ".env.example").write_bytes(template)
        output = io.StringIO()
        with (
            patch.object(watch, "ENV_FILE", self.env),
            patch.object(watch, "BOT", bot_file),
            patch("watch.sys.stdin.isatty", return_value=True),
            patch("watch.getpass", side_effect=["demo", PASSWORD]),
            redirect_stdout(output),
        ):
            self.assertEqual(watch.configure_env(), 0)
            original = self.env.read_bytes()
            with self.assertRaises(SystemExit):
                watch.configure_env()
        self.assertNotIn(PASSWORD, output.getvalue())
        self.assertNotIn(TOKEN, output.getvalue())
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.env.read_bytes(), original)
        self.assertEqual(read_settings(self.env).credentials["password"], PASSWORD)
        self.assertEqual(read_settings(self.env).bot["chat_id"], 42)

    def test_host_first_run_and_restart_do_not_store_secrets(self):
        os.environ.update(
            INS_LOGIN="demo", INS_PASSWORD=PASSWORD, TELEGRAM_BOT_TOKEN=TOKEN, TELEGRAM_CHAT_ID="42"
        )
        settings = read_settings(self.env)
        self.assertFalse(self.env.exists())
        args = argparse.Namespace(once=True, interval=60)

        def fake_ins(browser, access, before_login):
            if not access.get("session"):
                self.assertEqual(before_login(), settings.credentials)
                access["session"] = {"cookies": [], "origins": []}
            return Report([Course("ABC", "001", "Signals", "A0")])

        with (
            patch.multiple(
                watch, ACCESS=self.root / "access", STATE=self.root / "state", BOT=self.root / "bot"
            ),
            patch("portal.launch"),
            patch("portal.check", side_effect=fake_ins),
            patch("monitor.send") as send,
        ):
            self.assertEqual(watch.run(None, args, settings), 0)
            self.assertEqual(watch.run(None, args, settings), 0)
            send.assert_called_once()
            self.assertIn("Signals", send.call_args.args[1]["text"])
            self.assertFalse(watch.BOT.exists())
            self.assertNotIn("credentials", load(watch.ACCESS))
            for file in self.root.iterdir():
                self.assertNotIn(TOKEN, file.read_text())
                self.assertNotIn(PASSWORD, file.read_text())
