import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import telegram_bot
import views
from telegram_bot import Action

FAKE_TOKEN = "123456:" + "x" * 30


def update(index, text="/start secure", kind="private", sender=None):
    return {
        "update_id": index,
        "message": {
            "text": text,
            "chat": {"id": index, "type": kind},
            "from": {"id": sender or index},
        },
    }


class TelegramTests(unittest.TestCase):
    @patch("telegram_bot.call")
    def test_actions_only_from_paired_private_sender(self, call):
        def tap(index, sender, data="check"):
            message = {"message_id": 9, "chat": {"id": 5, "type": "private"}}
            query = {"id": "q", "data": data, "from": {"id": sender}, "message": message}
            return {"update_id": index, "callback_query": query}

        bot = {"token": FAKE_TOKEN, "chat_id": 5}
        call.return_value = [
            update(2, "/grades"),
            update(5, "/grades", kind="group"),
            update(5, "/grades", sender=4),
            tap(6, sender=4),
            {"update_id": 7, "edited_message": {}},
        ]
        self.assertEqual(telegram_bot.read_actions(bot, 0, 15), (8, []))
        call.return_value = [update(5, " /Grades@my_bot now"), update(5, "hello"), tap(8, 5)]
        self.assertEqual(
            telegram_bot.read_actions(bot, 0, 15),
            (9, [Action("grades"), Action(""), Action("check", 9, "q")]),
        )
        self.assertIn("callback_query", call.call_args.kwargs["allowed_updates"])

    @patch("telegram_bot.call")
    def test_message_format_and_buttons(self, call):
        bot = {"token": FAKE_TOKEN, "chat_id": 5}
        telegram_bot.send(bot, "Saved by an older version <3")
        self.assertNotIn("parse_mode", call.call_args.kwargs)
        telegram_bot.send(bot, views.help_text())
        rows = call.call_args.kwargs["reply_markup"]["inline_keyboard"]
        self.assertEqual([len(row) for row in rows], [2, 1])
        self.assertEqual(call.call_args.kwargs["parse_mode"], "HTML")
        known = {*views.COMMANDS, "resume"}
        self.assertLessEqual({key["callback_data"] for row in rows for key in row}, known)

    @patch("telegram_bot.print")
    @patch("telegram_bot.getpass", return_value=FAKE_TOKEN)
    @patch("telegram_bot.secrets.token_urlsafe", return_value="secure")
    @patch("telegram_bot.call")
    def test_pairing_accepts_only_the_right_private_start(self, call, *_):
        call.side_effect = [
            {"username": "demo_bot"},
            [update(1, "/start"), update(2, kind="group"), update(3, sender=4)],
            [update(5)],
            {},
        ]
        bot = telegram_bot.pair()
        self.assertEqual(bot["chat_id"], 5)
        self.assertEqual(call.call_args_list[2].kwargs["offset"], 4)
        self.assertEqual(call.call_args.kwargs["chat_id"], 5)
        self.assertTrue(call.call_args.kwargs["protect_content"])

    @patch("telegram_bot.urlopen")
    def test_error_messages_never_contain_bot_token(self, urlopen):
        for failure in (OSError(FAKE_TOKEN), HTTPError(FAKE_TOKEN, 401, "bad token", {}, None)):
            urlopen.side_effect = failure
            with self.assertRaises(telegram_bot.TelegramError) as error:
                telegram_bot.call(FAKE_TOKEN, "getMe")
            self.assertNotIn(FAKE_TOKEN, str(error.exception))

    @patch("telegram_bot.urlopen")
    def test_unsuccessful_api_body_is_not_a_sent_message(self, urlopen):
        urlopen.return_value = io.BytesIO(b'{"ok":false}')
        with self.assertRaises(telegram_bot.TelegramError):
            telegram_bot.send({"chat_id": 5, "token": FAKE_TOKEN}, "New grade")
