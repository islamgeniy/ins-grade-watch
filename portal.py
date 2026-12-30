"""Playwright navigation for the English INS portal."""

import re
import shutil
import time
from collections.abc import Callable
from pathlib import Path

from playwright.sync_api import Browser, Error, Frame, Locator, Page, Playwright

from grades import Report, parse_table

HOME = "https://ins.inha.uz/"
EVALUATION = re.compile(r"^\s*[-–•]?\s*Course\s+Evaluation\s*$", re.IGNORECASE)
COURSES = re.compile(r"^\s*[+−-]?\s*Courses\s*[+−-]?\s*$", re.IGNORECASE)
LOGIN = re.compile(r"^\s*log\s*in\s*$", re.IGNORECASE)

# Read the rendered cells, including old-style tables with td headings. Ignore
# hidden page templates and layout tables surrounding the actual data table.
READ_TABLES = r"""
() => {
    const clean = text => text.replace(/\s+/g, ' ').trim();
    const visible = element => element.getClientRects().length &&
        getComputedStyle(element).visibility !== 'hidden';
    const tables = [];
    for (const table of document.querySelectorAll('table')) {
        if (!visible(table) || !/grade/i.test(table.textContent)) continue;
        const rows = Array.from(table.rows).filter(visible).map(row =>
            Array.from(row.cells, cell => clean(cell.innerText)));
        if (rows.some(row => row.some(cell => /^grade$/i.test(cell)))) tables.push(rows);
    }
    return {tables, footer: tables.length ? clean(document.body.innerText) : ''};
}
"""


TRANSCRIPT = HOME + "ITIS/STD/SJ/SJ_51001/MarkView_xml.aspx"

# This file also holds the student's name and national ID number. Only the course
# fields named here and the overall GPA ever leave the page.
READ_TRANSCRIPT = """
async address => {
    const reply = await fetch(address, {signal: AbortSignal.timeout(15000)});
    const xml = new DOMParser().parseFromString((await reply.text()).trim(), 'text/xml');
    const read = (node, name) => (node.getElementsByTagName(name)[0]?.textContent ?? '').trim();
    const fields = ['YEARTERM', 'DISPLAY_YEARTERM', 'HAKSU_NO', 'KWAMOK_KNAME', 'CREDIT', 'MARKS',
        'JONG_AKNAME'];
    const rows = Array.from(xml.getElementsByTagName('MARK'), mark =>
        fields.map(name => read(mark, name)));
    return [rows, read(xml, 'SIN_PYUNG')];
}
"""


class PortalError(Exception):
    """A safe error for the local log, without page text or credentials."""


class SignInRequired(PortalError):
    pass


class SignInLater(PortalError):
    """The last sign-in worked. Wait before submitting the password again."""


class GradesUnavailable(PortalError):
    """Sign-in worked because the portal menu opened, but no grades could be read."""


class Unavailable(PortalError):
    """INS itself is down, so trying other addresses or signing in will not help."""


def launch(engine: Playwright, *, visible: bool = False) -> Browser:
    chromium = engine.chromium
    # Also works on machines that already provide system Chromium.
    executable = None
    if not Path(chromium.executable_path).is_file():
        executable = shutil.which("chromium")
        if not executable and not visible:
            executable = shutil.which("chromium-headless-shell")
    return chromium.launch(headless=not visible, executable_path=executable)


def login_controls(frame: Frame) -> tuple[Locator, Locator, Locator]:
    # The INS submit input can lack an accessible LOGIN label.
    form = frame.locator("form#form1").filter(has=frame.locator("input#txtPW:visible"))
    if form.count():
        user = form.locator("input#txtInhaID:is([type=text], :not([type])):visible")
        password = form.locator("input#txtPW[type=password]:visible")
        button = form.locator("input#btnLogin[type=submit]:visible")
    else:
        user = frame.locator("input:is([type=text], [type=email], :not([type])):visible")
        password = frame.locator("input[type=password]:visible")
        button = frame.get_by_role("button", name=LOGIN)
        if not button.count():
            button = frame.get_by_text(LOGIN)
        if not button.count():
            button = frame.locator(
                'input[type=image][alt="login" i]:visible, img[alt="login" i]:visible'
            )
    counts = user.count(), password.count(), button.count()
    if counts != (1, 1, 1):
        raise SignInRequired(
            f"Could not identify the INS login form. Matching ID fields {counts[0]}, "
            f"password fields {counts[1]}, login buttons {counts[2]}."
        )

    for control in (user, password, button):
        safe = control.evaluate("""el => {
            const action = el.getAttribute('formaction') || el.form?.action || location.href;
            const method = el.getAttribute('formmethod') || el.form?.method;
            return location.origin === 'https://ins.inha.uz' &&
                   (!method || method.toLowerCase() === 'post') &&
                   new URL(action, document.baseURI).origin === location.origin;
        }""")
        if not safe:
            raise SignInRequired("Unexpected sign-in destination. Use manual setup.")
    return user, password, button


def click_menu(frames: list[Frame], pattern: re.Pattern[str]) -> bool:
    for frame in frames:
        for item in frame.get_by_text(pattern).all():
            if item.is_visible():
                item.click(timeout=3000)
                return True
    return False


def read_page(
    page: Page, login: Callable[[], dict[str, str]] | None, timeout: float = 22
) -> tuple[Report, Frame]:
    deadline = time.monotonic() + timeout
    attempted = expanded = selected = False
    previous = None
    issue = "Could not find Courses → Course Evaluation."
    while time.monotonic() < deadline:
        if page.is_closed():
            raise PortalError("Browser window closed.")
        if not page.url.startswith(HOME):
            raise SignInRequired("INS redirected outside the portal. Use manual setup.")
        frames = [frame for frame in page.frames if frame.url.startswith(HOME)]
        try:
            form = next(
                (f for f in frames if f.locator("input[type=password]:visible").count()), None
            )
            if form:
                if not login:
                    raise SignInRequired("INS needs you to sign in again.")
                if not attempted:
                    user, password, button = login_controls(form)
                    credentials = login()
                    attempted = True
                    user.fill(credentials["id"])
                    password.fill(credentials["password"])
                    button.click()
                    deadline = time.monotonic() + timeout
                issue = "INS still shows the login form after submission."
            else:
                if attempted and not selected and not expanded:
                    issue = "The login form closed. Could not find Courses → Course Evaluation."
                reports = []
                for frame in frames:
                    data = frame.evaluate(READ_TABLES)
                    for table in data["tables"]:
                        report = parse_table(table, data["footer"])
                        if report:
                            reports.append((report, frame))
                if len(reports) > 1:
                    raise PortalError("More than one grade table is visible.")
                if reports:
                    # Wait for asynchronous row updates to settle.
                    if previous == reports[0][0]:
                        return reports[0]
                    previous = reports[0][0]
                elif not selected and click_menu(frames, EVALUATION):
                    selected = True
                    issue = "Course Evaluation opened but no grade table was available."
                elif not expanded and not selected and click_menu(frames, COURSES):
                    expanded = True
                    issue = "Courses opened but Course Evaluation was unavailable."
        except ValueError as exc:
            previous = None
            issue = str(exc)
        except Error:
            # An iframe may have navigated or detached between the checks.
            previous = None
        time.sleep(0.4)
    if attempted:
        if expanded or selected:
            raise GradesUnavailable(issue)
        raise SignInRequired(issue)
    raise PortalError(issue)


def open_page(page: Page, address: str) -> None:
    try:
        response = page.goto(address, wait_until="domcontentloaded", timeout=25000)
    except Error:
        raise Unavailable("Could not load INS. Check your connection and HTTPS access.") from None
    if response and response.status in (401, 403):
        raise SignInRequired("INS refused access. Check your session and network.")
    if response and response.status in (502, 503, 504):
        raise Unavailable(f"INS returned HTTP {response.status}.")
    if response and not response.ok:
        raise PortalError(f"INS returned HTTP {response.status}.")


def read_transcript(browser: Browser, access: dict) -> tuple[list[list[str]], str]:
    """Course rows and the overall GPA behind Academic Results, using the saved session."""
    context = browser.new_context(storage_state=access.get("session"), locale="en-US")
    try:
        page = context.new_page()
        # INS sends an incomplete certificate chain, so only a real browser page can fetch this.
        open_page(page, (access.get("pages") or [HOME])[0])
        rows, official = page.evaluate(READ_TRANSCRIPT, TRANSCRIPT)
        return rows, official
    except Error:
        raise PortalError("Could not read the INS transcript.") from None
    finally:
        context.close()


def frame_addresses(frame: Frame | None) -> list[str]:
    """The grade page, then the pages around it. The bare home page always shows the login."""
    addresses = []
    while frame:
        if frame.url.startswith(HOME) and frame.url != HOME and frame.url not in addresses:
            addresses.append(frame.url)
        frame = frame.parent_frame
    return addresses


def check(
    browser: Browser,
    access: dict,
    *,
    manual: bool = False,
    before_login: Callable[[], dict[str, str]] | None = None,
) -> Report:
    """Use a fresh page so an expired session cannot leave a stale table on screen."""
    # INS keeps its address at the home page while everything happens in a frame. Opening
    # the home page again loads the login frame even if the session is still valid, so
    # reopen the framed pages first.
    saved = access.get("pages") or [access.get("entry", HOME)]
    if not all(address.startswith(HOME) for address in saved):
        raise PortalError("Invalid saved INS address. Run setup again.")
    saved = [address for address in saved if address != HOME]
    context = browser.new_context(storage_state=access.get("session"), locale="en-US")
    try:
        page = context.new_page()
        page.set_default_timeout(6000)
        problem = None
        for address in saved:
            try:
                open_page(page, address)
                report, _ = read_page(page, None, timeout=12)
            except Unavailable:
                raise
            except PortalError as exc:
                if not isinstance(exc, SignInRequired):
                    problem = exc
                continue
            # Start with the address that worked next time.
            pages = [address, *(other for other in saved if other != address)]
            break
        else:
            open_page(page, HOME)
            if manual:
                input(
                    "Sign in to INS in the browser. Open Courses → Course Evaluation,\n"
                    "then press Enter here with the grade table still open. "
                )
            try:
                report, frame = read_page(page, before_login)
            except SignInRequired:
                # The home page shows a login form even to a valid session. Without saved
                # credentials, trust what the saved pages said.
                if problem and not before_login:
                    raise problem from None
                raise
            pages = frame_addresses(frame)
        session = context.storage_state()
        access["session"] = {
            "cookies": [
                cookie
                for cookie in session["cookies"]
                if cookie["domain"] in ("ins.inha.uz", ".ins.inha.uz", ".inha.uz")
            ],
            "origins": [origin for origin in session["origins"] if origin["origin"] == HOME[:-1]],
        }
        access["pages"] = pages
        access.pop("entry", None)
        return report
    except Error:
        raise PortalError("Could not load INS. Check your connection and HTTPS access.") from None
    finally:
        context.close()
