"""Past terms and course credits from the INS transcript."""

import re
from dataclasses import dataclass

from grades import Report, normalize_grade

SEASONS = {"1": "Spring", "2": "Fall"}
POINTS = {
    **{"A+": 4.5, "A0": 4, "B+": 3.5, "B0": 3, "C+": 2.5, "C0": 2, "D+": 1.5, "D0": 1, "F": 0},
    **{"A": 4, "B": 3, "C": 2, "D": 1, "F/A": 0},
}


@dataclass(frozen=True)
class Entry:
    term: str
    name: str
    number: str
    title: str
    credits: float
    grade: str
    kind: str


def term_name(term: str, shown: str) -> str:
    # INS calls the running term "Course registration" until it is finished.
    if re.match(r"\d{4} \w", shown):
        return shown.removesuffix(" Semester")[:30]
    return f"{term[:4]} {SEASONS.get(term[4], '')}".strip()


def parse(rows: list[list[str]]) -> list[Entry]:
    entries = []
    for term, shown, number, title, credits, grade, kind in rows:
        value = float(credits or 0)
        if not re.fullmatch(r"\d{5}", term) or not 0 < len(number) <= 32 or not 0 <= value <= 30:
            raise ValueError("Unexpected transcript row.")
        entries.append(
            Entry(
                term, term_name(term, shown), number, title[:250], value,
                normalize_grade(grade), kind[:8],
            )
        )  # fmt: skip
    if not entries:
        raise ValueError("The transcript has no courses.")
    return entries


def differs(entries: list[Entry], official: str) -> str:
    """The official GPA if simple averaging does not reproduce it, for example after retakes."""
    counted = [(POINTS[e.grade], e.credits) for e in entries if e.grade in POINTS]
    credits = sum(credit for _, credit in counted)
    if not credits or not re.fullmatch(r"\d(\.\d+)?", official):
        return ""
    mine = sum(points * credit for points, credit in counted) / credits
    return f"{float(official):.2f}" if abs(mine - float(official)) > 0.011 else ""


def split(entries: list[Entry], report: Report) -> tuple[list[Entry], list[list[Entry]]]:
    """The running term's courses, then the graded courses of every other term, oldest first."""
    terms: dict[str, list[Entry]] = {}
    for entry in sorted(entries, key=lambda entry: entry.term):
        terms.setdefault(entry.term, []).append(entry)
    numbers = {course.number for course in report.courses}
    shared = {term: sum(e.number in numbers for e in group) for term, group in terms.items()}
    current = max(shared, key=lambda term: (shared[term], term), default="")
    running = terms.pop(current) if shared.get(current) else []
    graded = [[entry for entry in group if entry.grade] for group in terms.values()]
    return running, [group for group in graded if group]
