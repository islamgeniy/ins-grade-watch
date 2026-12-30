#!/usr/bin/env python3
"""Run a personal Inha INS grade watcher."""

import argparse
import fcntl
import math
import os
import sys
import time
from getpass import getpass
from pathlib import Path

from playwright.sync_api import Browser, Error, Playwright, sync_playwright

import portal
import telegram_bot
import views
from monitor import Monitor, load, save, write_private
from settings import ENV_FILE, Settings, read_settings

DATA = Path.home() / ".ins-grade-watch"
BOT = DATA / "bot.json"
ACCESS = DATA / "access.json"
STATE = DATA / "state.json"
LOGIN_GAP = 600  # minimum seconds between automatic sign-ins
PAST_RETRY = 3600  # seconds before trying an unreadable transcript again


def ask_credentials() -> dict[str, str]:
    user = getpass("INS student ID (hidden): ").strip()
    password = getpass("INS password (hidden): ")
    if not user or not password:
        raise SystemExit("Both fields are required.")
    return {"id": user, "password": password}


def configure_env() -> int:
    """Create a private server configuration, reusing a local pairing if available."""
    if not sys.stdin.isatty():
        raise SystemExit("Use a private interactive terminal to create .env.")
    if (
        ENV_FILE.exists()
        and ENV_FILE.read_bytes() != ENV_FILE.with_name(".env.example").read_bytes()
    ):
        raise SystemExit("Your .env has been edited. Keeping it intact. Edit it directly.")
    print("This saves your INS sign-in and Telegram bot details in plaintext in .env.")
    bot = load(BOT) or telegram_bot.pair()
    credentials = ask_credentials()
    write_private(
        ENV_FILE,
        (
            f"INS_LOGIN={credentials['id']}\n"
            f"INS_PASSWORD={credentials['password']}\n"
            f"TELEGRAM_BOT_TOKEN={bot['token']}\n"
            f"TELEGRAM_CHAT_ID={bot['chat_id']}\n"
            "CHECK_INTERVAL_SECONDS=60\n"
            "MINI_APP_URL=\n"
        ),
    )
    print("Saved .env with owner-only permissions. Keep it private.")
    return 0


def setup(engine: Playwright, args: argparse.Namespace, settings: Settings) -> int:
    bot = settings.bot or load(BOT)
    if args.pair and settings.bot:
        raise SystemExit("Update the Telegram values in .env or the host's variables to re-pair.")
    if not sys.stdin.isatty() and (not bot or args.pair or not settings.credentials):
        raise SystemExit("Use an interactive terminal or provide all four private settings.")
    if not bot or args.pair:
        bot = telegram_bot.pair()
        save(BOT, bot)
    monitor = Monitor(STATE, bot, app_url=settings.app_url)
    access: dict = {}
    credentials = settings.credentials
    if args.auto_login and not credentials:
        print("Automatic login saves your ID and password in a private, unencrypted file")
        print(f"on this computer at {ACCESS}. Use Ctrl+C to cancel.")
        credentials = ask_credentials()
        access["credentials"] = credentials
    if credentials:
        access["last_login"] = time.time()
    browser = portal.launch(engine, visible=not credentials)
    try:
        report = portal.check(
            browser,
            access,
            manual=not credentials,
            before_login=(lambda: credentials) if credentials else None,
        )
    finally:
        browser.close()
    save(ACCESS, access)
    monitor.record(report, setup=True, new_term=args.new_term)
    print(report.status())
    if not monitor.deliver():
        print("Check the Telegram bot token, chat ID and bot permissions.")
        return 1
    print("INS setup complete.")
    return 0


def login_wait(access: dict) -> int:
    """Seconds until another automatic sign-in is allowed."""
    return max(0, math.ceil(access.get("last_login", 0) + LOGIN_GAP - time.time()))


def poll(browser: Browser, access: dict, monitor: Monitor, credentials: dict | None = None) -> bool:
    credentials = credentials or access.get("credentials")

    def automatic_login() -> dict[str, str]:
        # A failed sign-in pauses the watcher, so the last one worked. Only space them out.
        if login_wait(access):
            raise portal.SignInLater("INS asked for another login. Waiting before signing in.")
        access["last_login"] = time.time()
        access["paused"] = True  # fail closed, even if interrupted mid-login
        save(ACCESS, access)
        assert credentials
        return credentials

    try:
        report = portal.check(
            browser, access, before_login=automatic_login if credentials else None
        )
    except portal.SignInLater as exc:
        print(str(exc), flush=True)
        return False
    except portal.PortalError as exc:
        if isinstance(exc, portal.GradesUnavailable):
            access.pop("paused", None)
            save(ACCESS, access)
        elif isinstance(exc, portal.SignInRequired):
            access["paused"] = True
            save(ACCESS, access)
        monitor.failure(paused=access.get("paused", False))
        print(str(exc), flush=True)
        return False
    access.pop("paused", None)
    save(ACCESS, access)
    monitor.record(report, setup="grades" not in monitor.state)
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "INS checked.", flush=True)
    if monitor.past_due():
        # Past terms are extra. A problem here must never look like a failed grade check.
        monitor.past_next = time.time() + PAST_RETRY
        try:
            monitor.record_past(*portal.read_transcript(browser, access))
        except (portal.PortalError, ValueError) as exc:
            print(f"{exc} Past terms not updated.", flush=True)
    return True


def run(engine: Playwright, args: argparse.Namespace, settings: Settings) -> int:
    access, bot = load(ACCESS), settings.bot or load(BOT)
    if not bot or (not access and not settings.credentials):
        print("Run sh start.sh setup first or provide the four private settings.")
        return 2
    if settings.credentials:
        access.pop("credentials", None)
    monitor = Monitor(STATE, bot, args.interval, settings.app_url)
    if not args.once:
        try:
            telegram_bot.set_menu(bot, views.COMMANDS)
            if not settings.app_url:
                telegram_bot.set_app_button(bot, "")
        except telegram_bot.TelegramError as exc:
            print(f"{exc} Command menu not updated.", flush=True)
        if not access.get("paused"):
            print(f"Watching INS every {args.interval} seconds. Press Ctrl+C to stop.", flush=True)
    while True:
        monitor.sign_in_at = 0
        if access.get("paused"):
            if monitor.state.get("problem") != "login":
                monitor.failure(paused=True)
            ok = False
        else:
            monitor.attempted = time.time()
            # Release browser memory while waiting for the next check on small hosts.
            browser = portal.launch(engine)
            try:
                ok = poll(browser, access, monitor, settings.credentials)
            finally:
                browser.close()
        monitor.paused = bool(access.get("paused"))
        delivered = monitor.deliver()
        if ok:
            monitor.share_app()
        if monitor.paused:
            option = " --auto-login" if "credentials" in access else ""
            print(
                f"Sign-in paused. Tap Try signing in again in Telegram, or stop the watcher "
                f"and run sh start.sh setup{option}.",
                flush=True,
            )
            if args.once:
                return 2
            # Keep answering Telegram. INS stays untouched until the owner asks.
            while not monitor.listen(3600):
                pass
            access.pop("paused")
            save(ACCESS, access)
            continue
        if args.once:
            return 0 if ok and delivered else 1
        failures = monitor.state.get("failures", 0)
        delay = args.interval
        if failures:
            delay = min(args.interval * 2 ** min(failures - 1, 5), max(900, args.interval))
        if not ok:
            if not failures:
                delay = max(delay, login_wait(access))
                monitor.sign_in_at = time.time() + delay
            print(f"Retrying in {delay} seconds.", flush=True)
        monitor.listen(delay)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("env", help="Create a private .env file for a server")
    configure = commands.add_parser("setup", help="Pair Telegram and verify INS access")
    configure.add_argument(
        "--auto-login", action="store_true", help="Save INS credentials for unattended sign-in"
    )
    configure.add_argument("--pair", action="store_true", help="Replace the Telegram pairing")
    configure.add_argument("--new-term", action="store_true", help="Start a fresh grade baseline")
    watch = commands.add_parser("run", help="Monitor INS in the background browser")
    watch.add_argument("--once", action="store_true", help="Check and deliver once, then exit")
    watch.add_argument(
        "--interval", type=int, help="Seconds between checks (default 60, minimum 30)"
    )
    args = parser.parse_args()
    settings = read_settings()
    if args.command == "run":
        if args.interval is None:
            args.interval = settings.interval
        if not 30 <= args.interval <= 86400:
            parser.error("Use between 30 and 86400 seconds between INS checks.")

    os.umask(0o077)
    DATA.mkdir(mode=0o700, exist_ok=True)
    DATA.chmod(0o700)
    with (DATA / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(
                "Another watcher is running. Stop it before starting a second one."
            ) from None
        if args.command == "env":
            return configure_env()
        with sync_playwright() as engine:
            if args.command == "setup":
                return setup(engine, args, settings)
            return run(engine, args, settings)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit("Stopped.")
    except (portal.PortalError, telegram_bot.TelegramError) as error:
        sys.exit(str(error))
    except Error:
        sys.exit("Browser error. Check that Playwright Chromium is installed and can start here.")
    except (ValueError, KeyError, TypeError, OSError):
        sys.exit(f"Cannot read or write watcher data. Check the files and permissions in {DATA}.")
