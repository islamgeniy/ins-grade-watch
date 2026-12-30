"""The real INS home page is a static frameset that always opens the login frame."""

import argparse
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import portal
import watch
from monitor import load, save
from settings import Settings
from test_portal import MENU, TABLE, PortalCase

FRAMESET = '<html><frameset rows="*"><frame name="IUT" src="./ITIS/Start.aspx"></frameset></html>'
LOGIN = """
<form method="post" action="Start.aspx" id="form1">
  <input name="txtInhaID" type="text" id="txtInhaID"><input name="txtPW" type="password" id="txtPW">
  <input type="submit" name="btnLogin" value="" id="btnLogin" style="width:50px;height:50px">
</form>
"""
TRANSCRIPT = """
<?xml version="1.0" encoding="utf-8" ?>
<root><MAIN><STNO>U0000000</STNO><KNAME>PRIVATE NAME</KNAME><JUMIN>00000000-AA0000000</JUMIN>
<SIN_PYUNG>4.000000</SIN_PYUNG><MARK><STNO>U0000000</STNO><YEARTERM>20251</YEARTERM>
<DISPLAY_YEARTERM>2025 Spring Semester</DISPLAY_YEARTERM><HAKSU_NO>OLD1</HAKSU_NO>
<KWAMOK_KNAME>Signals &amp; Systems</KWAMOK_KNAME><CREDIT>3.0</CREDIT><MARKS>A0</MARKS>
<JONG_AKNAME>M-R</JONG_AKNAME></MARK></MAIN></root>
"""


class FramedPortalTests(PortalCase):
    def setUp(self):
        super().setUp()
        self.path = self.directory / "access.json"
        patcher = patch.object(watch, "ACCESS", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.valid = True
        self.broken = {}
        self.requests = []
        self.transcript = TRANSCRIPT

    def route(self, route):
        req = route.request
        self.assertTrue(req.url.startswith(portal.HOME))
        path = urlsplit(req.url).path
        self.requests.append(path)
        signed_in = self.valid and "signedIn=yes" in (req.header_value("cookie") or "")

        def page(body, **kwargs):
            route.fulfill(content_type="text/html", body=body, **kwargs)

        if self.offline:
            route.fulfill(status=503, body="Unavailable")
        elif path == "/":
            page(FRAMESET)
        elif path == "/ITIS/Start.aspx" and req.method == "POST":
            self.sign_ins += 1
            self.valid = True
            page(
                "<script>location.replace('/ITIS/Main.aspx')</script>",
                headers={"Set-Cookie": "signedIn=yes; Path=/; Secure; HttpOnly"},
            )
        elif path == "/ITIS/Start.aspx" or not signed_in:
            page(LOGIN)
        elif path in self.broken and req.frame.parent_frame is None:
            page("No access", status=self.broken[path])
        elif path == "/results":
            page(TABLE.format(grade=self.grade))
        elif path == urlsplit(portal.TRANSCRIPT).path:
            page(self.transcript)
        else:
            page(MENU)

    def poll(self, access=None):
        return watch.poll(self, load(self.path) if access is None else access, self.monitor)

    def test_valid_session_is_reused_and_change_alerts_once(self):
        with patch("monitor.send") as send:
            self.assertTrue(self.poll(self.access))
            self.assertTrue(self.monitor.deliver())
            send.reset_mock()
            self.grade = "A0"
            for _ in range(3):
                self.assertTrue(self.poll())
                self.assertTrue(self.monitor.deliver())
            send.assert_called_once()
            self.assertIn("<b>A0</b> · Operating System", send.call_args.args[1]["text"])
        self.assertEqual(self.sign_ins, 1)

    def test_transcript_is_read_daily_and_leaves_private_fields_behind(self):
        self.assertTrue(self.poll(self.access))
        self.assertNotIn("past", self.monitor.state)
        self.monitor.app_url = "https://example.test/app/"
        self.monitor.past_next = 0
        self.assertTrue(self.poll())
        self.assertTrue(self.poll())
        self.assertEqual(self.requests.count(urlsplit(portal.TRANSCRIPT).path), 1)
        entries = load(self.monitor.path)["past"]["entries"]
        self.assertEqual(
            entries, [["20251", "2025 Spring", "OLD1", "Signals & Systems", 3.0, "A0", "M-R"]]
        )
        for private in ("PRIVATE", "00000000-AA", "U0000000"):
            self.assertNotIn(private, self.monitor.path.read_text())

    def test_unreadable_transcript_never_counts_as_a_failed_check(self):
        self.assertTrue(self.poll(self.access))
        self.monitor.app_url = "https://example.test/app/"
        for body in (LOGIN, TRANSCRIPT.replace("3.0<", "many<")):
            self.monitor.past_next = 0
            self.transcript = body
            self.assertTrue(self.poll())
            self.assertEqual(self.monitor.state["failures"], 0)
            self.assertNotIn("past", self.monitor.state)
            self.assertFalse(self.monitor.past_due())
        self.assertEqual(self.sign_ins, 1)

    def test_menu_is_used_when_grade_page_cannot_open_directly(self):
        self.assertTrue(self.poll(self.access))
        self.broken = {"/results": 500}
        self.assertTrue(self.poll())
        self.assertEqual(urlsplit(load(self.path)["pages"][0]).path, "/ITIS/Main.aspx")
        self.assertEqual(self.sign_ins, 1)

    def test_expired_session_waits_then_signs_in_once(self):
        self.assertTrue(self.poll(self.access))
        self.valid = False
        self.assertFalse(self.poll())
        self.assertEqual(self.sign_ins, 1)
        self.assertNotIn("paused", load(self.path))
        self.assertEqual(self.monitor.state["failures"], 0)
        saved = load(self.path)
        saved["last_login"] = time.time() - watch.LOGIN_GAP
        self.assertTrue(self.poll(saved))
        self.assertEqual(self.sign_ins, 2)

    def test_outage_is_not_reported_as_fresh_or_as_a_login_problem(self):
        self.assertTrue(self.poll(self.access))
        latest = self.monitor.checked()
        saved = load(self.path)
        saved["last_login"] = 1
        self.offline = True
        self.requests.clear()
        self.assertFalse(self.poll(saved))
        self.assertEqual(self.requests, ["/results"])
        self.assertEqual(self.monitor.checked(), latest)
        self.assertEqual(self.monitor.state["failures"], 1)
        self.assertEqual(self.sign_ins, 1)
        self.offline = False
        self.assertTrue(self.poll())

    def test_manual_session_survives_unreadable_pages(self):
        self.assertTrue(self.poll(self.access))
        saved = load(self.path)
        saved.pop("credentials")
        self.broken = {"/results": 500, "/ITIS/Main.aspx": 500}
        self.assertFalse(self.poll(saved))
        self.assertNotIn("paused", saved)

    def test_missing_grades_after_sign_in_do_not_pause(self):
        read_page = portal.read_page
        with (
            patch(f"{__name__}.TABLE", "<p>Closed {grade}</p>"),
            patch.object(portal, "read_page", lambda page, login: read_page(page, login, 3)),
        ):
            self.assertFalse(self.poll(self.access))
        self.assertEqual(self.sign_ins, 1)
        self.assertNotIn("paused", load(self.path))
        self.assertEqual(self.monitor.state["failures"], 1)


class RunTests(unittest.TestCase):
    setUp = PortalCase.setUp

    def run_watcher(self, access, check, taps=()):
        """Run until the taps run out. Each one ends a wait for the next check."""
        settings = Settings({"id": "sample", "password": "fake"}, {"token": "x", "chat_id": 1})
        delays, taps = [], iter(taps)

        def listen(monitor, seconds):
            delays.append(seconds)
            self.monitor = monitor
            try:
                return next(taps)
            except StopIteration:
                raise KeyboardInterrupt from None

        with (
            patch.multiple(
                watch, ACCESS=self.directory / "access.json", STATE=self.directory / "state.json"
            ),
            patch("portal.launch"),
            patch("portal.check", side_effect=check) as checked,
            patch("monitor.send"),
            patch("telegram_bot.set_menu") as menu,
            patch("monitor.Monitor.listen", listen),
        ):
            save(watch.ACCESS, access)
            with self.assertRaises(KeyboardInterrupt):
                watch.run(None, argparse.Namespace(once=False, interval=60), settings)
            menu.assert_called_once()
            return delays, checked.call_count, load(watch.ACCESS)

    def test_early_login_prompt_waits_instead_of_exiting(self):
        def check(browser, access, before_login):
            before_login()

        delays, _, access = self.run_watcher({"last_login": time.time() - 100}, check)
        self.assertAlmostEqual(delays[0], 500, delta=5)
        self.assertNotIn("paused", access)
        self.assertIn("Waiting to sign in", self.monitor.status()["text"])

    def test_paused_bot_stays_online_and_signs_in_only_when_asked(self):
        def check(browser, access, before_login):
            before_login()
            raise KeyboardInterrupt

        access = {"last_login": 1, "paused": True}
        delays, calls, access = self.run_watcher(access, check, [False, False])
        self.assertEqual((len(delays), calls), (3, 0))
        self.assertTrue(access["paused"])
        self.assertIn("Paused", self.monitor.status()["text"])
        _, calls, access = self.run_watcher(access, check, [True])
        self.assertEqual(calls, 1)
        self.assertTrue(access["paused"])  # an interrupted attempt is not repeated
