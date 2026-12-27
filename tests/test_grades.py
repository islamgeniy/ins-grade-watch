import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import views
from grades import parse_table
from monitor import Monitor, load, save
from telegram_bot import TelegramError


def report(grade="none"):
    return parse_table(
        [
            [
                "Course Number",
                "Class Number",
                "Course Title",
                "Professor",
                "Course Type",
                "Credit",
                "Grade",
            ],
            ["ABC100", "001", "Circuits", "Instructor", "Elective", "3.0", grade],
            ["ABC101", "002", "Signals", "Instructor", "Elective", "3.0", "A0"],
            ["ABC102", "001", "Algorithms", "Instructor", "Required", "3.0", "A+"],
        ],
        "Credits Attempted: 6 Credits Acquired: 6 GPA : 4.25",
    )


class GradeTests(unittest.TestCase):
    def test_baseline_then_post_then_correction(self):
        known, alerts = report().changes(None)
        self.assertEqual(alerts, [])
        self.assertEqual(known, {"ABC101/002": "A0", "ABC102/001": "A+"})
        known, alerts = report("B+").changes(known)
        (new,) = alerts
        self.assertEqual((new.old, new.course.grade, new.course.key), ("", "B+", "ABC100/001"))
        self.assertEqual(report(" B + ").changes(known), (known, []))
        (correction,) = report("A0").changes(known)[1]
        self.assertEqual((correction.old, correction.course.grade), ("B+", "A0"))

    def test_blank_not_reposted(self):
        known, _ = report("P").changes(None)
        for value in ("", "None", "N/A", "-", "—", "pending"):
            self.assertEqual(report(value).changes(known), (known, []))
        self.assertEqual(report("P").changes(known)[1], [])

    def test_handles_all_pending_baseline_and_reordered_columns(self):
        headers = ["Grade", "Course\nTitle", "Class Number", "Course Number"]
        first = parse_table([headers, ["none", "Systems", "001", "TEST"]], "")
        self.assertEqual(first.changes(None), ({}, []))
        second = parse_table(
            [headers, ["F", "Systems", "002", "TEST"], ["A0", "Systems", "001", "TEST"]], ""
        )
        known, alerts = second.changes({})
        self.assertEqual(len(alerts), 2)
        second.courses.reverse()
        self.assertEqual(second.changes(known), (known, []))

    def test_full_list_groups_courses(self):
        (message,) = views.grades(report("B+"), 0)
        self.assertIn("3 of 3 posted", message["text"])
        self.assertIn("<b>B+</b> · Circuits", message["text"])
        self.assertNotIn("Waiting", message["text"])
        (message,) = views.grades(report(), 0)
        self.assertIn("GPA <b>4.25</b>", message["text"])
        self.assertIn("<b>Waiting</b>\n• Circuits", message["text"])
        self.assertIn("Checked 05:00, 01 Jan", message["text"])  # Tashkent time

    def test_alert_covers_new_changed_and_final_grades(self):
        new = report("B+")
        _, changes = new.changes({"ABC101/002": "B0", "ABC102/001": "A+"})
        text = views.alert(changes, new, "GPA 4.10")["text"]
        self.assertIn("2 grade updates", text)
        self.assertIn("<b>B+</b> · Circuits", text)
        self.assertIn("<b>B0 → A0</b> · Signals", text)
        self.assertIn("GPA <b>4.25</b> (was 4.10)", text)
        self.assertIn("every grade", text)

    def test_long_lists_split_on_whole_lines(self):
        headers = ["Course Number", "Course Title", "Class Number", "Grade"]
        rows = [[f"S{i}", f"S{i}/" + "📘" * 220, "001", "B+"] for i in range(25)]
        long = parse_table([headers, *rows], "")
        messages = views.grades(long, 0)
        messages.append(views.alert(long.changes({})[1], long, ""))
        self.assertGreater(len(messages), 2)
        for message in messages:
            self.assertLessEqual(len(message["text"].encode("utf-16-le")), 8192)
        for i in range(25):
            self.assertEqual(sum(f"· S{i}/" in m["text"] for m in messages[:-1]), 1)

    def test_portal_text_cannot_break_message_markup(self):
        headers = ["Course Number", "Course Title", "Class Number", "Grade"]
        odd = parse_table([headers, ["X", "C & <b>Unix", "1", "A0"], ["Y", "R<D", "1", ""]], "")
        for message in (*views.grades(odd, 0), views.alert(odd.changes({})[1], odd, "")):
            self.assertIn("C &amp; &lt;b&gt;Unix", message["text"])

    def test_rejects_unexpected_or_ambiguous_rows(self):
        self.assertIsNone(parse_table([["Grade", "Title"]], ""))
        with self.assertRaises(ValueError):
            report("Loading...")
        header = ["Grade", "Course Title", "Class Number", "Course Number"]
        row = ["A+", "Systems", "001", "TEST"]
        for malformed in (row, row[:-1], ["P", "", "001", "OTHER"]):
            with self.assertRaises(ValueError):
                parse_table([header, row, malformed], "")


class MonitorTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "state.json"
        self.monitor = Monitor(self.path, {})
        self.monitor.record(report())

    @patch("monitor.send")
    def test_durable_alerts_and_failed_delivery(self, send):
        self.monitor.record(report("B+"))
        send.side_effect = TelegramError("Offline")
        self.assertFalse(self.monitor.deliver())
        restarted = Monitor(self.path, {})
        restarted.record(report("B+"))
        restarted.record(report("A+"))
        send.reset_mock()
        send.side_effect = None
        self.assertTrue(restarted.deliver())
        self.assertEqual(send.call_count, 2)
        self.assertIn("New grade", send.call_args_list[0].args[1]["text"])
        self.assertIn("B+ → A+", send.call_args_list[1].args[1]["text"])
        self.assertTrue(Monitor(self.path, {}).deliver())
        self.assertEqual(send.call_count, 2)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_outage_then_recovery_keeps_previous_grades(self):
        self.monitor.failure(paused=False)
        self.monitor.failure(paused=False)
        self.assertEqual(self.monitor.queue, [])
        self.monitor.failure(paused=False)
        self.monitor.failure(paused=False)
        self.assertEqual(len(self.monitor.queue), 1)
        self.monitor.record(report("A0"))
        self.assertEqual(len(self.monitor.queue), 3)
        self.assertIn("New grade", self.monitor.queue[1]["text"])
        self.assertIn("working again", self.monitor.queue[2]["text"])
        self.assertEqual(load(self.path)["failures"], 0)

    def test_new_term_does_not_resend_old_grades(self):
        self.monitor.record(report("A0"), new_term=True)
        self.assertEqual(self.monitor.queue, [])

    def test_setup_sends_full_report_and_no_repeat_on_next_check(self):
        self.monitor.record(report(), setup=True)
        self.monitor.record(report())
        self.assertEqual(len(self.monitor.queue), 1)
        self.assertIn("2 of 3 posted", self.monitor.queue[0]["text"])

    def test_failed_write_preserves_last_good_state(self):
        previous = load(self.path)
        with (
            patch("monitor.os.replace", side_effect=OSError("disk error")),
            self.assertRaises(OSError),
        ):
            save(self.path, {"grades": {}})
        self.assertEqual(load(self.path), previous)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
