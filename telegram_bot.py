"""Private Telegram pairing and delivery. Only the paired chat receives alerts."""

import json
import re
import secrets
import time
from dataclasses import dataclass
from getpass import getpass
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import Request, urlopen


class TelegramError(Exception):
    code = 0
    reason = ""


def call(token: str, method: str, **params):
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{20,}", token):
        raise TelegramError("Invalid token format. Copy the token from @BotFather.")
    request = Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=params.get("timeout", 15) + 10) as response:
            result = json.load(response)
        if isinstance(result, dict) and result.get("ok") and "result" in result:
            return result["result"]
    except HTTPError as exc:
        # urllib exception strings can include a URL containing the bot token.
        error = TelegramError(f"Telegram rejected {method} (HTTP {exc.code}).")
        error.code = exc.code
        try:
            error.reason = str(json.load(exc).get("description", ""))
        except (OSError, HTTPException, ValueError, AttributeError):
            pass
        raise error from None
    except (OSError, HTTPException, ValueError):
        raise TelegramError("Could not reach Telegram. Check your connection.") from None
    raise TelegramError("Unexpected response from Telegram.")


@dataclass(frozen=True)
class Action:
    """A command, or a tap on a button under one of the bot's messages."""

    name: str
    message_id: int = 0
    callback_id: str = ""


def content(message: str | dict) -> dict:
    if isinstance(message, str):
        return {"text": message}
    params = {"text": message["text"], "parse_mode": "HTML"}
    if message["buttons"]:
        # Two buttons per row stay readable on a phone.
        keys = [
            {"text": text, "web_app": {"url": action}}
            if action.startswith("https://")
            else {"text": text, "callback_data": action}
            for text, action in message["buttons"]
        ]
        rows = [keys[i : i + 2] for i in range(0, len(keys), 2)]
        params["reply_markup"] = {"inline_keyboard": rows}
    return params


def post(bot: dict, method: str, message: str | dict, **params) -> dict:
    params |= {"chat_id": bot["chat_id"], "link_preview_options": {"is_disabled": True}}
    try:
        return call(bot["token"], method, **params, **content(message))
    except TelegramError as exc:
        if exc.code != 400 or "not modified" in exc.reason or isinstance(message, str):
            raise
        plain = [button for button in message["buttons"] if not button[1].startswith("https://")]
        if len(plain) == len(message["buttons"]):
            raise
    # A rejected mini app link must never hold back the grade itself.
    print("Telegram rejected the mini app link. Sending without it.", flush=True)
    return call(bot["token"], method, **params, **content({**message, "buttons": plain}))


def send(bot: dict, message: str | dict) -> dict:
    return post(bot, "sendMessage", message, protect_content=True)


def edit(bot: dict, message_id: int, message: dict) -> None:
    post(bot, "editMessageText", message, message_id=message_id)


def acknowledge(bot: dict, callback_id: str, text: str = "") -> None:
    """Stop the button's loading spinner, optionally with a short notice."""
    call(bot["token"], "answerCallbackQuery", callback_query_id=callback_id, text=text)


def set_menu(bot: dict, commands: dict[str, str]) -> None:
    """Show the command menu in the paired chat only."""
    call(
        bot["token"],
        "setMyCommands",
        commands=[{"command": name, "description": text} for name, text in commands.items()],
        scope={"type": "chat", "chat_id": bot["chat_id"]},
    )


def set_app_button(bot: dict, link: str) -> None:
    """Open the mini app from the button beside the message box, or restore the default."""
    button = {"type": "web_app", "text": "Grades", "web_app": {"url": link}}
    call(
        bot["token"],
        "setChatMenuButton",
        chat_id=bot["chat_id"],
        menu_button=button if link else {"type": "default"},
    )


def read_actions(bot: dict, offset: int, timeout: int) -> tuple[int, list[Action]]:
    """Commands and taps from the paired private chat. Everyone else is ignored."""
    updates = call(
        bot["token"],
        "getUpdates",
        offset=offset,
        timeout=timeout,
        allowed_updates=["message", "callback_query"],
    )
    actions = []
    for update in updates:
        offset = update["update_id"] + 1
        query = update.get("callback_query")
        message = (query or update).get("message") or {}
        chat = message.get("chat", {})
        sender = (query or message).get("from", {}).get("id")
        if chat.get("type") != "private" or not chat.get("id") == sender == bot["chat_id"]:
            continue
        if query:
            actions.append(Action(query.get("data", ""), message.get("message_id", 0), query["id"]))
        else:
            words = message.get("text", "").split()
            command = words[0].lower().partition("@")[0] if words else ""
            actions.append(Action(command[1:] if command.startswith("/") else ""))
    return offset, actions


def pair() -> dict:
    print("Create a dedicated bot with /newbot at https://t.me/BotFather.")
    token = getpass("Bot token (hidden): ").strip()
    username = call(token, "getMe")["username"]
    nonce = secrets.token_urlsafe(16)
    print(f"Open https://t.me/{username}?start={nonce} and tap Start within 3 minutes.")
    print(f"Or send /start {nonce} to @{username} in a private chat.")
    deadline = time.monotonic() + 180
    offset = 0
    while time.monotonic() < deadline:
        updates = call(token, "getUpdates", offset=offset, timeout=15, allowed_updates=["message"])
        for update in updates:
            offset = update["update_id"] + 1
            message = update.get("message", {})
            chat = message.get("chat", {})
            if (
                chat.get("type") == "private"
                and chat.get("id") == message.get("from", {}).get("id")
                and message.get("text") == f"/start {nonce}"
            ):
                bot = {"token": token, "chat_id": chat["id"]}
                send(bot, "Telegram connected. Finish INS setup on your computer.")
                return bot
    raise TelegramError("Pairing timed out. Run setup to get a fresh link.")
