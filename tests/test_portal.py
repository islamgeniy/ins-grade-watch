"""Exercise the real Chromium browser offline using synthetic INS pages."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

import portal
import watch
from monitor import Monitor, load

LOGIN = """
<h1>IUT Portal System</h1>
<form method="post" action="/sign-in">
  <input name="student" type="text"><input name="secret" type="password">
  <input type="submit" value="LOGIN">
</form>
"""
MENU = """
<button onclick="document.querySelector('a').hidden=false">Courses <span>+</span></button>
<a hidden href="/results" target="content">- Course Evaluation</a>
<iframe name="content"></iframe>
"""
TABLE = """
<h1>Course Evaluation</h1>
<table><tr><td>
<table>
<tr><td>Course<br>Number</td><td>Class Number</td><td>Course Title</td><td>Professor</td>
<td>Course Type</td><td>Credit</td><td>Grade</td></tr>
<tr><td>AAA100</td><td>001</td><td>Operating System</td><td>Teacher</td><td>Major</td>
<td>3.0</td><td>{grade}</td></tr>
<tr><td>AAA200</td><td>001</td><td>Algorithms</td><td>Teacher</td><td>Major</td>
<td>3.0</td><td>A+</td></tr>
</table>
<div>Credits Attempted: 3 &nbsp; Credits Acquired: 3 &nbsp; GPA : <span>4.50</span></div>
</td></tr></table>
"""


class PortalCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine = sync_playwright().start()
        cls.addClassCleanup(engine.stop)
        cls.browser = portal.launch(engine)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.monitor = Monitor(self.directory / "state.json", {})
        self.access = {"credentials": {"id": "sample", "password": "fake"}}
        self.grade = "none"
        self.login_page = LOGIN
        self.sign_ins = 0
        self.offline = False

    def new_context(self, **kwargs):
        context = self.browser.new_context(**kwargs)
        context.route("**/*", self.route)
        return context

    def route(self, route):
        req = route.request
        self.assertTrue(req.url.startswith(portal.HOME))
        url = urlsplit(req.url)
        if self.offline:
            route.fulfill(status=503, body="Unavailable")
        elif url.path == "/sign-in" and req.method == "POST":
            self.assertEqual(req.post_data, "student=sample&secret=fake")
            self.sign_ins += 1
            # Start a new intercepted request. Playwright follows HTTP redirects
            # without passing the destination back through the route handler.
            route.fulfill(
                content_type="text/html",
                headers={"Set-Cookie": "signedIn=yes; Path=/; Secure; HttpOnly"},
                body="<script>location.replace('/home')</script>",
            )
        elif "signedIn=yes" not in (req.header_value("cookie") or ""):
            route.fulfill(content_type="text/html", body=self.login_page)
        elif url.path == "/results":
            route.fulfill(content_type="text/html", body=TABLE.format(grade=self.grade))
        else:
            route.fulfill(content_type="text/html", body=MENU)


class PortalTests(PortalCase):
    def test_login_frame_navigation_refresh_and_alert(self):
        access = self.directory / "access.json"
        with patch.object(watch, "ACCESS", access), patch("monitor.send") as send:
            self.assertTrue(watch.poll(self, self.access, self.monitor))
            self.assertEqual(self.monitor.state["grades"], {"AAA200/001": "A+"})
            self.assertTrue(self.monitor.deliver())
            send.assert_called_once()
            self.assertIn("1 of 2 posted", send.call_args.args[1]["text"])
            self.assertIn("<b>A+</b> · Algorithms", send.call_args.args[1]["text"])
            send.reset_mock()
            self.grade = "A0"
            restored = load(access)
            self.assertTrue(watch.poll(self, restored, self.monitor))
            self.assertTrue(self.monitor.deliver())
            self.assertTrue(watch.poll(self, restored, self.monitor))
            self.assertTrue(self.monitor.deliver())
            send.assert_called_once()
            self.assertIn("<b>A0</b> · Operating System", send.call_args.args[1]["text"])
            self.assertIn("GPA <b>4.50</b>", send.call_args.args[1]["text"])
            self.assertEqual(self.sign_ins, 1)

    def test_manual_session_expired_pauses_immediately(self):
        path = self.directory / "access.json"
        with patch.object(watch, "ACCESS", path):
            self.assertFalse(watch.poll(self, {}, self.monitor))
        self.assertTrue(load(path)["paused"])
        self.assertEqual(self.sign_ins, 0)
        self.assertIn("Paused", self.monitor.queue[0]["text"])

    def test_cross_origin_form_rejected_before_submit(self):
        self.login_page = LOGIN.replace("/sign-in", "https://example.org/")
        with self.assertRaisesRegex(portal.SignInRequired, "destination"):
            portal.check(self, self.access, before_login=lambda: self.access["credentials"])
        self.assertEqual(self.sign_ins, 0)

    def test_expired_session_renews_once_and_clears_pause(self):
        access = self.directory / "access.json"
        self.access.update({"session": {"cookies": [], "origins": []}, "last_login": 1})
        with patch.object(watch, "ACCESS", access):
            self.assertTrue(watch.poll(self, self.access, self.monitor))
        self.assertEqual(self.sign_ins, 1)
        saved = load(access)
        self.assertNotIn("paused", saved)
        self.assertGreater(saved["last_login"], 1)
        self.assertEqual(saved["session"]["cookies"][0]["name"], "signedIn")

    def test_login_with_get_form_is_not_submitted(self):
        self.login_page = LOGIN.replace('method="post"', 'method="get"')
        with self.assertRaises(portal.SignInRequired):
            portal.check(self, self.access, before_login=lambda: self.access["credentials"])
        self.assertEqual(self.sign_ins, 0)

    def test_repeated_sign_in_prompt_does_not_resubmit(self):
        access = self.directory / "access.json"
        with patch.object(watch, "ACCESS", access):
            self.assertTrue(watch.poll(self, self.access, self.monitor))
            self.access["session"] = None
            self.assertFalse(watch.poll(self, self.access, self.monitor))
        self.assertEqual(self.sign_ins, 1)
        self.assertNotIn("paused", load(access))

    def test_portal_503_does_not_prompt_for_credentials(self):
        self.offline = True
        with self.assertRaisesRegex(portal.PortalError, "HTTP 503"):
            portal.check(self, self.access, before_login=self.fail)
        self.assertEqual(self.sign_ins, 0)
