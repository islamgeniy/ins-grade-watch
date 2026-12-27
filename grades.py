"""Read the Course Evaluation report and compare it with the last good grades."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Course:
    number: str
    section: str
    title: str
    grade: str

    @property
    def key(self) -> str:
        return f"{self.number}/{self.section}"


@dataclass(frozen=True)
class Change:
    course: Course
    old: str = ""


@dataclass(frozen=True)
class Report:
    courses: list[Course]
    summary: str = ""

    def changes(self, previous: dict[str, str] | None) -> tuple[dict[str, str], list[Change]]:
        # A temporary blank, missing row or "none" must not erase a posted grade.
        known = dict(previous or {})
        alerts = []
        for course in self.courses:
            if not course.grade:
                continue
            old = known.get(course.key)
            known[course.key] = course.grade
            if previous is None or old == course.grade:
                continue
            alerts.append(Change(course, old or ""))
        return known, alerts

    @property
    def posted(self) -> int:
        return sum(bool(course.grade) for course in self.courses)

    def status(self) -> str:
        return f"{self.posted} of {len(self.courses)} grades posted\n{self.summary}".rstrip()


def normalize_grade(value: str) -> str:
    grade = re.sub(r"\s+", "", value).upper().replace("−", "-")
    if grade in {"", "-", "--", "—", "–", "NONE", "N/A", "PENDING", "NOTGRADED"}:
        return ""
    # Reject loading messages, links and incidental text rather than reporting a grade.
    if not re.fullmatch(
        r"(?:[A-DF][+0-]?|P|NP|U|S|I|W|IP|PASS|FAIL|F/A|[0-9]{1,3}(?:\.\d+)?)", grade
    ):
        raise ValueError("Unexpected grade cell")
    return grade


def totals(text: str) -> str:
    values = []
    for label in ("GPA", "Credits Attempted", "Credits Acquired"):
        match = re.search(rf"\b{label}\s*:?\s*(\d+(?:[.,]\d+)?)", text, re.IGNORECASE)
        if match:
            values.append(f"{label} {match[1]}")
    return " · ".join(values)


def parse_table(rows: list[list[str]], footer: str) -> Report | None:
    """Accept either th or td headers, in any order, with optional extra columns."""
    columns = ["coursenumber", "classnumber", "coursetitle", "grade"]
    for i, row in enumerate(rows):
        names = [re.sub(r"[^a-z]", "", cell.lower()) for cell in row]
        if not all(field in names for field in columns):
            continue
        indices = [names.index(field) for field in columns]
        courses = {}
        for cells in rows[i + 1 :]:
            if not any(cells):
                continue
            if len(cells) != len(names):
                if len(cells) == 1 and totals(cells[0]):
                    continue
                raise ValueError("Incomplete course row")
            number, section, title, grade = (cells[j] for j in indices)
            if not (number and section and title) or len(number) > 32 or len(section) > 20:
                raise ValueError("Invalid course details")
            course = Course(number, section, title[:250], normalize_grade(grade))
            if course.key in courses:
                raise ValueError("Duplicate course and class number")
            courses[course.key] = course
        if courses:
            return Report(list(courses.values()), totals(footer))
    return None
