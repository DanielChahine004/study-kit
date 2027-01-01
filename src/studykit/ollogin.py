r"""Sign in to Overleaf once in a private browser profile; afterwards the session cookie renews itself.

    python -m studykit overleaf-login             # a browser window: sign in, then close the window
    python -m studykit overleaf-login --refresh   # no window: renew the session and rewrite the cookie file

The comment reader (olcomments.py) needs the `overleaf_session2` cookie of a signed-in browser in the
cookie file (STUDYKIT_OVERLEAF_COOKIE, default ~/.config/studykit/overleaf-cookie). This command keeps a
browser profile used for Overleaf alone (STUDYKIT_OVERLEAF_PROFILE, default
~/.local/share/studykit/overleaf-profile, mode 700) and copies the cookie from it into that file.

Sign-in: the window is the Playwright Chromium started as a plain program on the profile, with no
automation switch, because sign-in pages (Google single sign-on, captchas) refuse a browser that is
under automation. Sign in, then close the window; after 10 minutes the window is closed for you. Only
then is the same profile opened without a window, under automation, to load Overleaf's project list:
reaching it proves the session is signed in (the cookie's presence does not), and the cookie is written
to the file (atomically, mode 600). `--refresh` is that second half alone: exit 0 and one line, or exit 1
with "session expired: run overleaf-login". olcomments.py runs it once by itself when a read finds the
cookie expired.

The cookie's value is never printed, logged or put in an error. The profile is a credential, like the
cookie file: never in a repository, and never in a backup that leaves the machine.

The browser library is optional: Playwright, in the Python named by STUDYKIT_BROWSER_PYTHON (default:
this one). Install: `pip install playwright && playwright install chromium`.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import NewType, Protocol

SITE = "https://www.overleaf.com"
COOKIE_NAME = "overleaf_session2"
LOGIN_PAGE = SITE + "/login"
SIGNED_IN_PAGE = SITE + "/project"      # the project list: redirects to /login without a session
DEFAULT_COOKIE = Path.home() / ".config" / "studykit" / "overleaf-cookie"
DEFAULT_PROFILE = Path.home() / ".local" / "share" / "studykit" / "overleaf-profile"
SIGN_IN_TIMEOUT_S = 600.0
INSTALL = "pip install playwright && playwright install chromium"
COMMAND = "python -m studykit overleaf-login"
EXPIRED = f"session expired: run overleaf-login ({COMMAND})"

CookieValue = NewType("CookieValue", str)    # the secret itself: only ever written to the cookie file
CookieFile = NewType("CookieFile", Path)
ProfileDir = NewType("ProfileDir", Path)


class LoginError(Exception):
    """The browser step could not be done; the message names the cause and never holds the cookie."""


@dataclass(frozen=True)
class Session:
    """A signed-in session's cookie. The value is left out of repr, so it cannot reach a log by accident."""
    value: CookieValue = field(repr=False)
    expires: datetime.datetime | None


class Browser(Protocol):
    def sign_in(self, profile: ProfileDir, timeout_s: float) -> bool:
        """Show a window on the sign-in page and wait until it is closed; False if it had to be closed at the timeout."""

    def session(self, profile: ProfileDir) -> Session | None:
        """Without a window: load Overleaf on the profile; the session if signed in, else None."""


def cookie_file() -> CookieFile:
    """The cookie file: STUDYKIT_OVERLEAF_COOKIE, else the default."""
    return CookieFile(Path(os.environ.get("STUDYKIT_OVERLEAF_COOKIE", DEFAULT_COOKIE)).expanduser())


def profile_dir() -> ProfileDir:
    """The sign-in profile directory: STUDYKIT_OVERLEAF_PROFILE, else the default."""
    return ProfileDir(Path(os.environ.get("STUDYKIT_OVERLEAF_PROFILE", DEFAULT_PROFILE)).expanduser())


def make_profile(profile: ProfileDir) -> None:
    """The profile directory, readable by its owner alone."""
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(profile, 0o700)


def write_cookie(dest: CookieFile, value: CookieValue) -> None:
    """Write the value to dest with mode 600, through a temporary file in the same directory."""
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=".cookie-")     # mkstemp creates it with mode 600
    try:
        with os.fdopen(fd, "w") as f:
            f.write(value + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------- the real browser

# Run by the browser Python. Prints one JSON line; the cookie's value is in it only when the signed-in
# page was reached, and the line goes to a pipe read by PlaywrightBrowser, never to a terminal.
DRIVER = r"""
import sys, json
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
a = json.loads(sys.argv[1])
with sync_playwright() as p:
    if a["mode"] == "path":
        print(json.dumps({"path": p.chromium.executable_path}))
        sys.exit(0)
    c = p.chromium.launch_persistent_context(a["profile"], headless=True, channel="chromium")
    try:
        pg = c.pages[0] if c.pages else c.new_page()
        r = pg.goto(a["url"], wait_until="domcontentloaded", timeout=60000)
        out = {"url": pg.url.split("?")[0], "status": r.status if r else None}
        ok = urlsplit(pg.url).path.rstrip("/") == urlsplit(a["url"]).path.rstrip("/") and r is not None and r.status == 200
        if ok:
            ck = [k for k in c.cookies(a["url"]) if k["name"] == a["name"]]
            if ck:
                out["value"], out["expires"] = ck[0]["value"], ck[0].get("expires", -1)
        print(json.dumps(out))
    finally:
        c.close()
"""


class PlaywrightBrowser:
    """The Playwright Chromium, driven from the Python named by STUDYKIT_BROWSER_PYTHON (default: this one)."""

    def __init__(self, python: str | None = None, login_page: str = LOGIN_PAGE, signed_in_page: str = SIGNED_IN_PAGE,
                 cookie_name: str = COOKIE_NAME):
        self.python = python or os.environ.get("STUDYKIT_BROWSER_PYTHON") or sys.executable
        self.login_page, self.signed_in_page, self.cookie_name = login_page, signed_in_page, cookie_name

    def _drive(self, arg: dict) -> dict:
        """Run DRIVER in the browser Python and return its JSON answer; LoginError names what is missing."""
        try:
            has = subprocess.run([self.python, "-c", "import playwright"], capture_output=True, timeout=60).returncode == 0
        except (OSError, subprocess.SubprocessError) as e:
            raise LoginError(f"cannot run the browser Python {self.python}: {type(e).__name__}")
        if not has:
            raise LoginError(f"the browser library is missing in {self.python}: {INSTALL} "
                             f"(or name a Python that has Playwright in STUDYKIT_BROWSER_PYTHON)")
        try:
            r = subprocess.run([self.python, "-c", DRIVER, json.dumps(arg)], capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            raise LoginError("the browser did not answer within 180 s")
        if r.returncode != 0:
            raise LoginError("the browser could not be started or the page did not load: "
                             + " | ".join(r.stderr.strip().splitlines()[-6:])[-800:]
                             + f" (browser not installed? {INSTALL}; is another window open on the profile?)")
        try:
            return json.loads(r.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            raise LoginError("the browser gave no answer")      # its output may hold the cookie: not shown

    def sign_in(self, profile: ProfileDir, timeout_s: float) -> bool:
        """Start the browser as a plain program on the sign-in page and wait for its window to close."""
        exe = self._drive({"mode": "path"})["path"]
        if not Path(exe).exists():
            raise LoginError(f"no browser at {exe}: {INSTALL}")
        env = dict(os.environ)
        if not env.get("DISPLAY") and not env.get("WAYLAND_DISPLAY"):
            if not Path("/tmp/.X11-unix/X0").exists():
                raise LoginError("no display for the sign-in window: set DISPLAY (or WAYLAND_DISPLAY) and run again")
            env["DISPLAY"] = ":0"
            print("studykit: DISPLAY is not set; using the local display :0", file=sys.stderr)
        # a plain browser: no automation switch, so sign-in pages treat it as a person's browser.
        # --password-store=basic: the same cookie encryption as the automated read that follows.
        proc = subprocess.Popen([exe, f"--user-data-dir={profile}", "--password-store=basic", "--no-first-run",
                                 "--no-default-browser-check", self.login_page],
                                env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            code = proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            proc.terminate()                    # Chromium saves its cookies on SIGTERM
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            return False
        except BaseException:
            proc.terminate()
            raise
        if code != 0:
            raise LoginError(f"the browser window could not open (exit {code}); is a display reachable "
                             f"(DISPLAY={env.get('DISPLAY', '')!r}), and is another window open on the profile?")
        return True

    def session(self, profile: ProfileDir) -> Session | None:
        """Load the project list on the profile without a window; the session if that page was reached."""
        out = self._drive({"mode": "read", "profile": str(profile), "url": self.signed_in_page, "name": self.cookie_name})
        if "value" in out:
            e = out.get("expires", -1)
            when = datetime.datetime.fromtimestamp(e, datetime.timezone.utc) if isinstance(e, (int, float)) and e > 0 else None
            return Session(CookieValue(out["value"]), when)
        if "/login" in str(out.get("url", "")):
            return None
        if out.get("status") == 200:
            raise LoginError(f"Overleaf's page loaded at {out.get('url')} without a {self.cookie_name} cookie (the site may have changed)")
        raise LoginError(f"Overleaf answered HTTP {out.get('status')} at {out.get('url')}: neither the project list nor "
                         f"the sign-in page (it may be refusing a browser without a window)")


# ---------------------------------------------------------------- the two commands

def _line(dest: CookieFile, s: Session) -> str:
    """The one line a command prints: where the cookie went and when it expires, never its value."""
    when = s.expires.astimezone().strftime("%Y-%m-%d %H:%M") if s.expires else "no date given"
    return f"cookie written to {dest} (expires {when})"


def refresh(browser: Browser | None = None, profile: ProfileDir | None = None, dest: CookieFile | None = None) -> Session:
    """Renew the session from the profile and rewrite the cookie file. Raises LoginError(EXPIRED) when the
    profile is missing or no longer signed in, and LoginError with the cause when the browser step fails."""
    profile, dest = profile or profile_dir(), dest or cookie_file()
    if not profile.is_dir():
        raise LoginError(EXPIRED)
    s = (browser or PlaywrightBrowser()).session(profile)
    if s is None:
        raise LoginError(EXPIRED)
    write_cookie(dest, s.value)
    return s


def login(browser: Browser | None = None, profile: ProfileDir | None = None, dest: CookieFile | None = None,
          timeout_s: float = SIGN_IN_TIMEOUT_S) -> Session:
    """Show the sign-in window, and once it is closed read the cookie of the signed-in session into the file."""
    browser, profile, dest = browser or PlaywrightBrowser(), profile or profile_dir(), dest or cookie_file()
    make_profile(profile)
    print(f"sign in to Overleaf in the browser window, then close the window (it closes itself after {timeout_s / 60:.0f} minutes)",
          flush=True)
    closed = browser.sign_in(profile, timeout_s)
    s = browser.session(profile)
    if s is None:
        raise LoginError((f"nobody signed in within {timeout_s / 60:.0f} minutes" if not closed else
                          "the window was closed before anybody signed in") + f": run {COMMAND} again")
    write_cookie(dest, s.value)
    return s


def main(args: list[str]) -> int:
    """`overleaf-login [--refresh]`: 0 and one line, or 1 with the cause on stderr."""
    ap = argparse.ArgumentParser(prog=COMMAND, allow_abbrev=False)
    ap.add_argument("--refresh", action="store_true", help="no window: renew the session and rewrite the cookie file")
    o = ap.parse_args(args)
    try:
        if o.refresh:
            print("session renewed; " + _line(cookie_file(), refresh()))
        else:
            print("signed in; " + _line(cookie_file(), login()))
    except LoginError as e:
        print(str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
