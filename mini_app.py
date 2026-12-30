"""The private link that opens the mini app with the last good report inside it."""

import json
import re
import zlib
from base64 import urlsafe_b64encode

from grades import Report
from transcript import Entry, split

MAX_LINK = 2000  # characters


def total(summary: str, label: str) -> str:
    match = re.search(rf"{label} (\S+)", summary)
    return match[1] if match else ""


def number(value: float) -> float:
    return int(value) if value == int(value) else value


def link(
    url: str,
    report: Report,
    checked: float,
    history: list[dict],
    entries: list[Entry] | None = None,
    official: str = "",
) -> str:
    """Put grades after #. Browsers never send that part to the page's host."""
    places = {course.key: i for i, course in enumerate(report.courses)}
    moments = [
        [
            moment["at"],
            moment["gpa"],
            [[places[key], old, new] for key, old, new in moment["changes"] if key in places],
        ]
        for moment in history
    ]
    running, terms = split(entries or [], report)
    extra = {entry.number: [number(entry.credits), entry.kind] for entry in running}
    data = {
        "v": 1,
        "at": int(checked),
        "gpa": total(report.summary, "GPA"),
        "attempted": total(report.summary, "Credits Attempted"),
        "acquired": total(report.summary, "Credits Acquired"),
        "courses": [
            [c.number, c.section, c.title, c.grade, *extra.get(c.number, [])]
            for c in report.courses
        ],
    }
    past = {
        "term": running[0].name if running else "",
        "official": official,
        "past": [
            [term[0].name, [[e.number, e.title, number(e.credits), e.grade, e.kind] for e in term]]
            for term in terms
        ],
    }
    # If Telegram's button cannot hold everything, drop the oldest history, then past terms.
    for more in (past, {}):
        for start in range(len(moments) + 1):
            text = json.dumps(data | more | {"history": moments[start:]}, separators=(",", ":"))
            packer = zlib.compressobj(9, wbits=-15)
            packed = packer.compress(text.encode()) + packer.flush()
            address = f"{url}#{urlsafe_b64encode(packed).decode().rstrip('=')}"
            if len(address) <= MAX_LINK:
                return address
    return ""
