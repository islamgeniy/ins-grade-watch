"""Every Telegram message and button in one place. Text uses Telegram's HTML format."""

import re
from datetime import datetime, timedelta, timezone
from html import escape

from grades import Change, Report

TASHKENT = timezone(timedelta(hours=5))
COMMANDS = {
    "grades": "Show your grades",
    "check": "Check INS now",
    "status": "Is the watcher working?",
    "help": "What this bot does",
}
GRADES = ("📚 Grades", "grades")
CHECK = ("🔄 Check now", "check")
STATUS = ("ℹ️ Status", "status")
APP = "📊 Open app"
RESUME = ("🔑 Try signing in again", "resume")


def message(lines: list[str], *buttons: tuple[str, str]) -> dict:
    return {"text": "\n".join(lines), "buttons": [list(button) for button in buttons]}


def open_app(link: str) -> list[tuple[str, str]]:
    return [(APP, link)] if link else []


def clock(when: float) -> str:
    return datetime.fromtimestamp(when, TASHKENT).strftime("%H:%M, %d %b")


def gpa(summary: str) -> str:
    match = re.search(r"GPA (\S+)", summary)
    return match[1] if match else ""


def progress(report: Report) -> str:
    total = len(report.courses)
    width = min(total, 10)
    filled = report.posted * width // total
    return f"{'▰' * filled}{'▱' * (width - filled)}  {report.posted} of {total} posted"


def grades(report: Report | None, checked: float, app: str = "") -> list[dict]:
    """The full list, split between lines if a schedule is too long for one message."""
    if not report:
        return [message(["No grades read yet. The first INS check is still pending."], STATUS)]
    lines = ["📚 <b>Your grades</b>", progress(report)]
    if report.summary:
        lines.append(re.sub(r"GPA (\S+)", r"GPA <b>\1</b>", escape(report.summary)))
    posted = [f"<b>{escape(c.grade)}</b> · {escape(c.title)}" for c in report.courses if c.grade]
    waiting = [f"• {escape(c.title)}" for c in report.courses if not c.grade]
    if posted:
        lines += ["", "✅ <b>Posted</b>", *posted]
    if waiting:
        lines += ["", "⏳ <b>Waiting</b>", *waiting]
    lines += ["", f"<i>Checked {clock(checked)}</i>"]

    chunks: list[list[str]] = [[]]
    size = 0
    for line in lines:
        length = len(line.encode("utf-16-le")) // 2 + 1
        if size + length > 4000:
            chunks.append([])
            size = 0
        chunks[-1].append(line)
        size += length
    return [*(message(chunk) for chunk in chunks[:-1]), message(chunks[-1], *open_app(app), CHECK, STATUS)]


def alert(changes: list[Change], report: Report, old_summary: str, app: str = "") -> dict:
    new = sum(not change.old for change in changes)
    if not new:
        title = "Grade changed" if len(changes) == 1 else f"{len(changes)} grades changed"
    elif new < len(changes):
        title = f"{len(changes)} grade updates"
    else:
        title = "New grade" if new == 1 else f"{new} new grades"
    lines = [f"📬 <b>{title}</b>", ""]
    # Keep a very large first batch within one message. The full list is one tap away.
    for change in changes[:12]:
        value = f"{change.old} → {change.course.grade}" if change.old else change.course.grade
        lines.append(f"<b>{escape(value)}</b> · {escape(change.course.title[:100])}")
    if len(changes) > 12:
        lines.append(f"and {len(changes) - 12} more")
    lines += ["", progress(report)]
    now, before = gpa(report.summary), gpa(old_summary)
    if now:
        lines.append(f"GPA <b>{now}</b>" + (f" (was {before})" if before not in ("", now) else ""))
    if report.posted == len(report.courses):
        lines += ["", "🏁 That’s every grade on the list."]
    return message(lines, *open_app(app), ("📚 All grades", "grades"))


def status(
    *,
    paused: bool,
    failures: int,
    sign_in_at: float,
    next_check: float,
    interval: int,
    checked: float,
) -> dict:
    last = f"Last good check: {clock(checked)}" if checked else "No successful check yet"
    if paused:
        return message(
            [
                "⏸ <b>Paused: INS sign-in failed</b>",
                "",
                "I stopped so a wrong password isn’t sent again and again. New grades won’t "
                "arrive until this is fixed.",
                "",
                "• Password unchanged? Tap the button to try once more.",
                "• Password changed? Update it on the server first.",
                "",
                last,
            ],
            RESUME,
            GRADES,
        )
    if sign_in_at:
        lines = [
            "🔑 <b>Waiting to sign in again</b>",
            "",
            "INS ended the session. I leave 10 minutes between sign-ins.",
            f"Next try: {clock(sign_in_at)}",
        ]
    elif failures:
        lines = [
            "⚠️ <b>INS isn’t responding properly</b>",
            "",
            f"Failed checks in a row: {failures}",
            f"Next try: {clock(next_check)}",
        ]
    else:
        lines = ["🟢 <b>Watching INS</b>", "", f"Checking every {interval} seconds"]
    return message([*lines, last], CHECK, GRADES)


def help_text() -> dict:
    commands = [f"/{name} · {about}" for name, about in COMMANDS.items()]
    return message(
        [
            "👋 <b>INS Grade Watcher</b>",
            "",
            "I check INS for you and message you when a grade is posted or changed.",
            "",
            *commands,
        ],
        GRADES,
        CHECK,
        STATUS,
    )


def unknown() -> dict:
    return message(["I don’t know that one. Try a button or /help."], GRADES, CHECK, STATUS)


def checking() -> dict:
    return message(["🔄 Checking INS…"])


def outage() -> dict:
    return message(
        [
            "⚠️ <b>INS failed 3 checks in a row</b>",
            "",
            "I’ll keep trying and tell you when it works again.",
        ],
        STATUS,
        GRADES,
    )


def resumed() -> dict:
    return message(["🟢 <b>INS checks are working again</b>"], GRADES)
