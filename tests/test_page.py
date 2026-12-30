"""The bot's link must open in the real page, without the grades leaving the device."""

import threading
import time
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

import mini_app
import portal
import transcript
from grades import Course, Report

DOCS = Path(__file__).parents[1] / "docs"
# Telegram adds its own launch details behind the bot's part of the link.
TELEGRAM = "?tgWebAppData=query_id%3DA&tgWebAppVersion=8.0&tgWebAppPlatform=ios"


class Files(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Files, directory=DOCS))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/"
        engine = sync_playwright().start()
        cls.addClassCleanup(engine.stop)
        cls.browser = portal.launch(engine)
        cls.addClassCleanup(cls.browser.close)

    def open(self, address):
        context = self.browser.new_context(viewport={"width": 390, "height": 844})
        self.addCleanup(context.close)
        page = context.new_page()
        page.set_default_timeout(5000)
        self.requests = []
        page.on("request", lambda request: self.requests.append(request.url))
        page.route("https://telegram.org/**", lambda route: route.abort())
        page.goto(address)
        return page

    def test_link_opens_grades_statistics_and_calculator(self):
        courses = [
            Course("A1", "1", "Signals · Сигналы", "A+"),
            Course("B1", "1", "<b>Database</b>", "B0"),
            Course("C1", "1", "Networks", ""),
        ]
        report = Report(courses, "GPA 3.75 · Credits Attempted 6 · Credits Acquired 6")
        now = int(time.time())
        history = [
            {"at": now - 900, "gpa": "4.50", "changes": []},
            {"at": now, "gpa": "3.75", "changes": [["B1/1", "C0", "B0"]]},
        ]
        page = self.open(mini_app.link(self.url, report, now, history) + TELEGRAM)
        self.assertIn("2 of 3 posted", page.inner_text("#tiles"))
        self.assertEqual(page.locator("#courses .badge.none").count(), 1)
        self.assertIn("Signals · Сигналы", page.inner_text("#courses"))
        self.assertIn("<b>Database</b>", page.inner_text("#courses"))
        page.click("#tab-statistics")
        self.assertIn("GPA 4.50 → 3.75", page.inner_text("#timeline"))
        self.assertIn("changed from C0", page.inner_text("#timeline"))
        page.click("#tab-calculator")
        self.assertIn("match your INS total", page.inner_text("#posted"))
        page.select_option("#waiting select", "A0")
        self.assertIn("3.83", page.inner_text("#results"))
        for request in self.requests:
            self.assertTrue(request.startswith((self.url, "https://telegram.org/", "data:")))
            self.assertNotIn("Database", request)

    def test_past_terms_and_credits_from_the_transcript(self):
        rows = [
            ["20251", "2025 Spring Semester", "OLD1", "Statics", "3.0", "B0", "GE-R"],
            ["20252", "Course registration", "A1", "Signals", "1.0", "-", "M-R"],
            ["20252", "Course registration", "B1", "Database", "2.0", "-", "M-R"],
        ]
        report = Report([Course("A1", "1", "Signals", "A+"), Course("B1", "1", "Database", "")])
        page = self.open(mini_app.link(self.url, report, 5, [], transcript.parse(rows)))
        self.assertIn("overall 3.38", page.inner_text("#tiles"))  # (3 × 3 + 1 × 4.5) / 4
        page.click("#tab-statistics")
        page.click("#terms .bar")
        self.assertIn("Statics", page.inner_text("#terms"))
        page.click("#filters button:text-is('Major')")
        self.assertEqual(page.locator("#breakdown .count").all_inner_texts(), ["1", "1"])
        page.click("#tab-calculator")
        self.assertEqual(page.locator(".credits button").count(), 0)
        page.select_option("#waiting select", "A0")
        self.assertIn("4.17", page.inner_text("#results"))
        self.assertIn("3.58", page.inner_text("#results"))

    def test_page_without_grades_explains_itself(self):
        for address in (self.url, f"{self.url}#{TELEGRAM[1:]}", f"{self.url}#broken"):
            with self.subTest(address=address):
                page = self.open(address)
                page.wait_for_selector("#start:not([hidden])")
                self.assertIn("Grades button", page.inner_text("#start-text"))
        page.click("#sample")
        self.assertIn("Sample data", page.inner_text("#checked"))


if __name__ == "__main__":
    unittest.main()
