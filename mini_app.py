"""The private link that opens the mini app with the last good report inside it."""

import json
import re
import zlib
from base64 import urlsafe_b64encode

from grades import Report

MAX_LINK = 2000  # characters


def total(summary: str, label: str) -> str:
    match = re.search(rf"{label} (\S+)", summary)
    return match[1] if match else ""


def link(url: str, report: Report, checked: float, history: list[dict]) -> str:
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
    data = {
        "v": 1,
        "at": int(checked),
        "gpa": total(report.summary, "GPA"),
        "attempted": total(report.summary, "Credits Attempted"),
        "acquired": total(report.summary, "Credits Acquired"),
        "courses": [[c.number, c.section, c.title, c.grade] for c in report.courses],
    }
    # Drop the oldest history first if Telegram's button cannot hold everything.
    for start in range(len(moments) + 1):
        text = json.dumps(data | {"history": moments[start:]}, separators=(",", ":"))
        packer = zlib.compressobj(9, wbits=-15)
        packed = packer.compress(text.encode()) + packer.flush()
        address = f"{url}#{urlsafe_b64encode(packed).decode().rstrip('=')}"
        if len(address) <= MAX_LINK:
            return address
    return ""
