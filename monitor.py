"""Private local storage, change detection and retryable Telegram delivery."""

import json
import os
import tempfile
import time
from dataclasses import astuple
from pathlib import Path

import mini_app
import transcript
import views
from grades import Change, Course, Report
from telegram_bot import (
    Action,
    TelegramError,
    acknowledge,
    edit,
    read_actions,
    send,
    set_app_button,
)


def load(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise TypeError("Invalid local data")
    return data


def save(path: Path, data: dict) -> None:
    write_private(path, json.dumps(data, ensure_ascii=False))


def write_private(path: Path, text: str) -> None:
    # Interrupting a write must never truncate the last valid snapshot.
    temp = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, delete=False, mode="w", encoding="utf-8"
        ) as file:
            temp = Path(file.name)
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, path)
    finally:
        if temp:
            temp.unlink(missing_ok=True)


CHECK_GAP = 20  # seconds before another requested check reaches INS
APP_GAP = 300  # seconds between refreshes of an unchanged mini app link
PAST_GAP = 86400  # seconds between transcript readings
MAX_HISTORY = 60


class Monitor:
    def __init__(self, path: Path, bot: dict, interval: int = 60, app_url: str = ""):
        self.path = path
        self.bot = bot
        self.interval = interval
        self.app_url = app_url
        self.app_shared = 0.0
        self.state = load(path)
        self.queue = self.state.setdefault("queue", [])
        self.past_next = self.state.get("past", {}).get("read", 0) + PAST_GAP
        self.paused = False
        self.sign_in_at = 0.0
        self.next_check = 0.0
        self.attempted = 0.0
        # The message to update once a requested check finishes.
        self.waiting = 0

    def report(self) -> Report | None:
        saved = self.state.get("report")
        if not saved:
            return None
        return Report([Course(*course) for course in saved["courses"]], saved["summary"])

    def checked(self) -> float:
        return self.state.get("report", {}).get("checked", 0)

    def grades(self) -> list[dict]:
        return views.grades(self.report(), self.checked(), self.app())

    def app(self) -> str:
        """A mini app link holding the last good report, if the app is set up."""
        report = self.report()
        if not self.app_url or not report:
            return ""
        past = self.state.get("past", {})
        return mini_app.link(
            self.app_url,
            report,
            self.checked(),
            self.state.get("history", []),
            [transcript.Entry(*entry) for entry in past.get("entries", [])],
            past.get("official", ""),
        )

    def past_due(self) -> bool:
        return bool(self.app_url) and time.time() >= self.past_next

    def record_past(self, rows: list[list[str]], official: str) -> None:
        """Keep past terms and credits for the mini app."""
        entries = transcript.parse(rows)
        self.state["past"] = {
            "read": time.time(),
            "entries": [astuple(entry) for entry in entries],
            "official": transcript.differs(entries, official),
        }
        self.past_next = time.time() + PAST_GAP
        self.app_shared = 0.0
        save(self.path, self.state)

    def share_app(self) -> None:
        """Keep the chat's menu button pointing at the latest report."""
        if not self.app_url or time.time() - self.app_shared < APP_GAP:
            return
        self.app_shared = time.time()
        try:
            set_app_button(self.bot, self.app())
        except TelegramError as exc:
            print(f"{exc} Mini app button not updated.", flush=True)

    def remember(self, report: Report, changes: list[Change], *, fresh: bool) -> None:
        """Keep the moments when grades or the GPA moved, for the mini app's statistics."""
        history = [] if fresh else self.state.get("history", [])
        if fresh and "past" in self.state:
            self.state["past"]["read"] = 0  # the finished term belongs in the past now
        gpa = views.gpa(report.summary)
        if not history or changes or gpa not in ("", history[-1]["gpa"]):
            moved = [[change.course.key, change.old, change.course.grade] for change in changes]
            history.append({"at": int(time.time()), "gpa": gpa, "changes": moved})
            self.app_shared = 0.0
        self.state["history"] = history[-MAX_HISTORY:]

    def status(self) -> dict:
        return views.status(
            paused=self.paused,
            failures=self.state.get("failures", 0),
            sign_in_at=self.sign_in_at,
            next_check=self.next_check,
            interval=self.interval,
            checked=self.checked(),
        )

    def record(self, report: Report, *, setup: bool = False, new_term: bool = False) -> None:
        previous = None if new_term else self.state.get("grades")
        old_summary = self.state.get("report", {}).get("summary", "")
        self.state["grades"], changes = report.changes(previous)
        self.state["report"] = {
            "courses": [[c.number, c.section, c.title, c.grade] for c in report.courses],
            "summary": report.summary,
            "checked": time.time(),
        }
        self.remember(report, changes, fresh=previous is None)
        if setup:
            self.queue.extend(self.grades())
        elif changes:
            self.queue.append(views.alert(changes, report, old_summary, self.app()))
        if not setup and self.state.get("problem"):
            self.queue.append(views.resumed())
        self.state["failures"] = 0
        self.state["problem"] = None
        save(self.path, self.state)

    def listen(self, seconds: int) -> bool:
        """Answer the paired chat until the next check. True means check INS right away."""
        deadline = time.monotonic() + seconds
        self.next_check = time.time() + seconds
        self.finish_request()
        while (remaining := deadline - time.monotonic()) >= 1:
            offset = self.state.get("offset", 0)
            try:
                next_offset, actions = read_actions(self.bot, offset, min(25, int(remaining)))
            except TelegramError as exc:
                print(f"{exc} Telegram commands temporarily unavailable.", flush=True)
                time.sleep(min(30, max(0, deadline - time.monotonic())))
                continue
            if next_offset != offset:
                # Save first so a restart cannot repeat a request.
                self.state["offset"] = next_offset
                save(self.path, self.state)
            self.deliver()
            # Answer everything before checking. Several requests share one check.
            if any([self.answer(action) for action in actions]):
                return True
        time.sleep(max(0, deadline - time.monotonic()))
        return False

    def answer(self, action: Action) -> bool:
        notice, check = "", False
        if action.name == "resume" and self.paused:
            notice, check = "Trying to sign in…", True
        elif action.name == "check" and not self.paused:
            check = time.time() - self.attempted >= CHECK_GAP
            notice = "Checking INS…" if check else "Tried just now"
        if action.callback_id:
            try:
                acknowledge(self.bot, action.callback_id, notice)
            except TelegramError:
                pass  # Telegram rejects taps that waited too long. Still answer them.

        if check:
            self.waiting = action.message_id
            if self.waiting and self.paused:
                # Show progress, so a second failure is visibly a new result.
                self.reply([views.checking()], self.waiting)
            if not self.waiting:
                try:
                    self.waiting = send(self.bot, views.checking())["message_id"]
                except TelegramError as exc:
                    print(str(exc), flush=True)
            return True
        failing = self.paused or self.sign_in_at or self.state.get("failures")
        if action.name == "grades" or (action.name == "check" and not failing):
            replies = self.grades()
        elif action.name in ("status", "check", "resume"):
            replies = [self.status()]
        elif action.name in ("start", "help"):
            replies = [views.help_text()]
        else:
            replies = [views.unknown()]
        self.reply(replies, action.message_id)
        return False

    def finish_request(self) -> None:
        """Replace the message that asked for a check with its result."""
        if not self.waiting:
            return
        message_id, self.waiting = self.waiting, 0
        good = self.checked() >= self.attempted
        self.reply(self.grades() if good else [self.status()], message_id)

    def reply(self, messages: list[dict], message_id: int = 0) -> None:
        """Update the tapped message in place. Send new ones for commands and long lists."""
        if message_id and len(messages) == 1:
            try:
                edit(self.bot, message_id, messages[0])
                return
            except TelegramError as exc:
                if exc.code == 400 and "not modified" in exc.reason:
                    return
        self.queue.extend(messages)
        save(self.path, self.state)
        self.deliver()

    def failure(self, *, paused: bool) -> None:
        self.state["failures"] = self.state.get("failures", 0) + 1
        self.paused = paused
        problem = "login" if paused else "portal"
        if self.state.get("problem") != problem and (paused or self.state["failures"] >= 3):
            self.queue.append(self.status() if paused else views.outage())
            self.state["problem"] = problem
        save(self.path, self.state)

    def deliver(self) -> bool:
        while self.queue:
            try:
                send(self.bot, self.queue[0])
            except TelegramError as exc:
                print(f"{exc} Alert saved for retry.", flush=True)
                return False
            self.queue.pop(0)
            save(self.path, self.state)
        return True
