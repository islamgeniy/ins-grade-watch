"""Read private configuration as data, without shell expansion or extra packages."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

ENV_FILE = Path(__file__).resolve().with_name(".env")


@dataclass(frozen=True, repr=False)
class Settings:
    credentials: dict[str, str] | None = None
    bot: dict | None = None
    interval: int = 60
    app_url: str = ""


def read_settings(path: Path = ENV_FILE) -> Settings:
    values = {}
    if path.is_file():
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            key, sep, value = line.partition("=")
            key = key.strip()
            if not sep or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key) or key in values:
                raise SystemExit(f"Invalid or repeated setting on .env line {number}.")
            # Match Docker's --env-file syntax. Everything after the first = is literal.
            values[key] = value

    def setting(name: str) -> str:
        return os.environ.get(name, values.get(name, ""))

    login = setting("INS_LOGIN").strip()
    password = setting("INS_PASSWORD")
    token = setting("TELEGRAM_BOT_TOKEN").strip()
    chat = setting("TELEGRAM_CHAT_ID").strip()
    interval = setting("CHECK_INTERVAL_SECONDS") or "60"
    if bool(login) != bool(password):
        raise SystemExit("Set both INS_LOGIN and INS_PASSWORD or leave both empty.")
    if bool(token) != bool(chat):
        raise SystemExit("Set both TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID or leave both empty.")
    if token and not re.fullmatch(r"\d+:[A-Za-z0-9_-]{20,}", token):
        raise SystemExit("Check TELEGRAM_BOT_TOKEN.")
    if chat and not re.fullmatch(r"[1-9][0-9]{0,15}", chat):
        raise SystemExit("TELEGRAM_CHAT_ID must be a positive private chat ID.")
    if not re.fullmatch(r"[0-9]{1,5}", interval) or not 30 <= int(interval) <= 86400:
        raise SystemExit("CHECK_INTERVAL_SECONDS must be between 30 and 86400.")
    app_url = setting("MINI_APP_URL").strip()
    if app_url and not re.fullmatch(r"https://[^\s/?#]+/[^\s?#]*", app_url):
        raise SystemExit("MINI_APP_URL must start with https:// and contain no ? or #.")
    return Settings(
        credentials={"id": login, "password": password} if login else None,
        bot={"token": token, "chat_id": int(chat)} if token else None,
        interval=int(interval),
        app_url=app_url,
    )
