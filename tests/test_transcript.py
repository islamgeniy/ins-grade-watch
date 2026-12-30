import unittest
from unittest.mock import patch

import mini_app
import transcript
from grades import Course, Report
from test_mini_app import URL, unpack

ROWS = [
    ["20242", "2024 Fall Semester", "OLD1", "Drawing", "3.0", "A0", "GE-R"],
    ["20251", "2025 Spring Semester", "OLD2", "Statics", "1.5", "F", "M-R"],
    ["20252", "Course registration", "NOW1", "Signals", "3.0", "-", "M-R"],
    ["20252", "Course registration", "NOW2", "Database", "2.0", "-", "GE-E"],
    ["20261", "Course registration", "NEXT", "Robotics", "3.0", "-", "M-E"],
]
REPORT = Report([Course("NOW1", "1", "Signals", "A+"), Course("NOW2", "1", "Database", "")])


class TranscriptTests(unittest.TestCase):
    def test_running_term_gives_credits_and_other_graded_terms_are_past(self):
        running, past = transcript.split(transcript.parse(ROWS), REPORT)
        self.assertEqual([(e.number, e.name, e.credits) for e in running],
                         [("NOW1", "2025 Fall", 3), ("NOW2", "2025 Fall", 2)])  # fmt: skip
        self.assertEqual([[e.number for e in term] for term in past], [["OLD1"], ["OLD2"]])
        self.assertEqual(past[0][0].name, "2024 Fall")
        # Once INS moves this term's grades into the transcript, it still isn't counted twice.
        final = [[*row[:5], "A+", row[6]] if row[0] == "20252" else row for row in ROWS]
        self.assertEqual(len(transcript.split(transcript.parse(final), REPORT)[1]), 2)
        self.assertEqual(transcript.split([], REPORT), ([], []))
        elsewhere = Report([Course("OTHER", "1", "Art", "")])
        self.assertEqual(transcript.split(transcript.parse(ROWS), elsewhere)[0], [])

    def test_official_gpa_is_kept_only_when_it_disagrees(self):
        entries = transcript.parse(ROWS)
        self.assertEqual(transcript.differs(entries, "2.666667"), "")
        self.assertEqual(transcript.differs(entries, "4.000000"), "4.00")
        self.assertEqual(transcript.differs(entries, ""), "")

    def test_strange_rows_are_refused(self):
        for place, value in ((0, "now"), (2, ""), (4, "-3"), (4, "many"), (5, "Loading")):
            row = list(ROWS[0])
            row[place] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                transcript.parse([row])
        with self.assertRaises(ValueError):
            transcript.parse([])

    def test_link_carries_terms_and_drops_them_last(self):
        entries = transcript.parse(ROWS)
        data = unpack(mini_app.link(URL, REPORT, 5, [], entries, "4.00"))[1]
        self.assertEqual(data["courses"][0], ["NOW1", "1", "Signals", "A+", 3, "M-R"])
        self.assertEqual(data["past"][1], ["2025 Spring", [["OLD2", "Statics", 1.5, "F", "M-R"]]])
        self.assertEqual((data["term"], data["official"]), ("2025 Fall", "4.00"))
        history = [{"at": 7919 * i, "gpa": f"{i % 5}.{i:02}", "changes": []} for i in range(60)]
        full = len(mini_app.link(URL, REPORT, 5, [], entries))
        with patch("mini_app.MAX_LINK", full + 20):
            data = unpack(mini_app.link(URL, REPORT, 5, history, entries))[1]
            self.assertEqual(len(data["past"]), 2)
            self.assertLess(len(data["history"]), 60)
        with patch("mini_app.MAX_LINK", full - 20):
            self.assertNotIn("past", unpack(mini_app.link(URL, REPORT, 5, [], entries))[1])


if __name__ == "__main__":
    unittest.main()
