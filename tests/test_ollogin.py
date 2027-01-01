"""The Overleaf sign-in helper, with the browser faked: the cookie reaches its file with mode 600 and no
output, a signed-out profile gives exit 1, and the comment reader renews an expired cookie once."""
import datetime
import io
import stat
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest

from studykit import ollogin, olcomments

SECRET = "s%3AnEvEr-sHoWn.0123456789abcdef"
WHEN = datetime.datetime(2027, 1, 7, 12, 0, tzinfo=datetime.timezone.utc)


class FakeBrowser:
    """The browser layer: `signed_in` says whether the profile holds a signed-in session."""

    def __init__(self, signed_in=True, closed=True):
        self.signed_in, self.closed, self.calls = signed_in, closed, []

    def sign_in(self, profile: ollogin.ProfileDir, timeout_s: float) -> bool:
        """Record the call and the profile's mode; no window."""
        self.calls.append(("sign_in", stat.S_IMODE(profile.stat().st_mode), timeout_s))
        return self.closed

    def session(self, profile: ollogin.ProfileDir) -> ollogin.Session | None:
        """The session when signed in, else None."""
        self.calls.append(("session",))
        return ollogin.Session(ollogin.CookieValue(SECRET), WHEN) if self.signed_in else None


@pytest.fixture
def places(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """(profile directory, cookie file) under tmp_path, named by the two environment variables."""
    profile, dest = tmp_path / "share" / "profile", tmp_path / "config" / "cookie"
    monkeypatch.setenv("STUDYKIT_OVERLEAF_PROFILE", str(profile))
    monkeypatch.setenv("STUDYKIT_OVERLEAF_COOKIE", str(dest))
    return profile, dest


def mode(p: Path) -> int:
    """The permission bits of p."""
    return stat.S_IMODE(p.stat().st_mode)


def test_sign_in_writes_the_cookie_privately_and_never_shows_it(places, monkeypatch, capsys):
    profile, dest = places
    fake = FakeBrowser()
    monkeypatch.setattr(ollogin, "PlaywrightBrowser", lambda: fake)
    assert ollogin.main([]) == 0
    out, err = capsys.readouterr()
    assert SECRET not in out + err and "nEvEr" not in out + err
    assert out.splitlines()[-1].startswith(f"signed in; cookie written to {dest} (expires 2027-01-0")
    assert dest.read_text() == SECRET + "\n" and mode(dest) == 0o600
    assert [p.name for p in dest.parent.iterdir()] == ["cookie"]          # no temporary file left behind
    assert mode(profile) == 0o700
    assert fake.calls == [("sign_in", 0o700, 600.0), ("session",)]        # private before the browser opens it
    assert olcomments.cookie() == f"overleaf_session2={SECRET}"           # the reader accepts what was written


def test_an_existing_profile_and_cookie_are_made_private(places):
    profile, dest = places
    profile.mkdir(parents=True, mode=0o755)
    profile.chmod(0o755)
    dest.parent.mkdir(parents=True)
    dest.write_text("old\n")
    dest.chmod(0o644)
    ollogin.login(FakeBrowser())
    assert mode(profile) == 0o700 and mode(dest) == 0o600 and dest.read_text() == SECRET + "\n"


def test_the_session_hides_the_value():
    s = ollogin.Session(ollogin.CookieValue(SECRET), WHEN)
    assert SECRET not in repr(s) and SECRET not in str(s) and SECRET not in f"{s}"


@pytest.mark.parametrize("closed, said", [(True, "closed before anybody signed in"), (False, "nobody signed in within 10 minutes")])
def test_no_sign_in_gives_exit_1_and_writes_nothing(places, monkeypatch, capsys, closed, said):
    monkeypatch.setattr(ollogin, "PlaywrightBrowser", lambda: FakeBrowser(signed_in=False, closed=closed))
    assert ollogin.main([]) == 1
    assert said in capsys.readouterr().err and not places[1].exists()


def test_refresh_rewrites_the_cookie_with_one_line(places, monkeypatch, capsys):
    profile, dest = places
    profile.mkdir(parents=True)
    fake = FakeBrowser()
    monkeypatch.setattr(ollogin, "PlaywrightBrowser", lambda: fake)
    assert ollogin.main(["--refresh"]) == 0
    out, err = capsys.readouterr()
    assert len(out.splitlines()) == 1 and out.startswith("session renewed; cookie written to") and not err
    assert SECRET not in out and dest.read_text() == SECRET + "\n" and mode(dest) == 0o600
    assert fake.calls == [("session",)]                                   # no window


@pytest.mark.parametrize("profile_exists", [True, False])
def test_refresh_of_a_signed_out_profile_gives_exit_1_and_the_message(places, monkeypatch, capsys, profile_exists):
    profile, dest = places
    if profile_exists:
        profile.mkdir(parents=True)
    fake = FakeBrowser(signed_in=False)
    monkeypatch.setattr(ollogin, "PlaywrightBrowser", lambda: fake)
    assert ollogin.main(["--refresh"]) == 1
    out, err = capsys.readouterr()
    assert "session expired: run overleaf-login" in err and not out and not dest.exists()
    assert fake.calls == ([("session",)] if profile_exists else [])       # a missing profile starts no browser
    assert profile.exists() == profile_exists                             # refresh never makes the profile


def test_a_missing_library_names_the_install_command(places, monkeypatch, capsys):
    places[0].mkdir(parents=True)
    monkeypatch.setenv("STUDYKIT_BROWSER_PYTHON", sys.executable)
    real = subprocess.run

    def run(cmd, **kw):                    # this Python, with playwright hidden from the import check
        if cmd[1:] == ["-c", "import playwright"]:
            cmd = [cmd[0], "-c", "import sys; sys.modules['playwright'] = None; import playwright"]
        return real(cmd, **kw)
    monkeypatch.setattr(ollogin.subprocess, "run", run)
    assert ollogin.main(["--refresh"]) == 1
    err = capsys.readouterr().err
    assert "pip install playwright && playwright install chromium" in err and "STUDYKIT_BROWSER_PYTHON" in err


def test_the_real_browser_answer_is_read_without_showing_the_cookie(places, monkeypatch, capsys):
    b = ollogin.PlaywrightBrowser(python="py")
    answers = iter([{"url": "https://www.overleaf.com/project", "status": 200, "value": SECRET, "expires": WHEN.timestamp()},
                    {"url": "https://www.overleaf.com/login", "status": 200},
                    {"url": "https://www.overleaf.com/project", "status": 403}])
    monkeypatch.setattr(b, "_drive", lambda arg: next(answers))
    assert b.session(places[0]) == ollogin.Session(ollogin.CookieValue(SECRET), WHEN)
    assert b.session(places[0]) is None
    with pytest.raises(ollogin.LoginError, match="HTTP 403") as e:
        b.session(places[0])
    assert SECRET not in str(e.value)


def test_a_broken_browser_answer_is_not_echoed(monkeypatch):
    b = ollogin.PlaywrightBrowser(python=sys.executable)
    done = subprocess.CompletedProcess([], 0, stdout=f"garbage {SECRET}\n", stderr="")
    monkeypatch.setattr(ollogin.subprocess, "run", lambda cmd, **kw: done)
    with pytest.raises(ollogin.LoginError) as e:
        b._drive({"mode": "read"})
    assert SECRET not in str(e.value)


def test_the_command_is_registered():
    r = subprocess.run([sys.executable, "-m", "studykit", "overleaf-login", "--nosuch"], capture_output=True, text=True)
    assert r.returncode == 2 and "usage: python -m studykit overleaf-login [-h] [--refresh]" in r.stderr


# ---------------------------------------------------------------- the comment reader's renewal

class _Reply(io.BytesIO):
    def geturl(self) -> str:
        """The address the reply came from."""
        return "https://www.overleaf.com/project/abc/threads"


def _site(good):
    """(opener, cookies seen): 403 unless the request carries the cookie `good`."""
    seen = []

    def opener(req, timeout):
        seen.append(req.get_header("Cookie"))
        if seen[-1] != f"overleaf_session2={good}":
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
        return _Reply(b'{"a": 1}')
    return opener, seen


def _stale(places: tuple[Path, Path]) -> None:
    """An existing profile and a cookie file holding an expired value."""
    profile, dest = places
    profile.mkdir(parents=True)
    dest.parent.mkdir(parents=True)
    dest.write_text("stale\n")
    dest.chmod(0o600)


def test_the_reader_renews_an_expired_cookie_once_and_says_so(places, capsys):
    _stale(places)
    opener, seen = _site(SECRET)
    renewals = []
    get = olcomments.reader(opener, renew=lambda: renewals.append(ollogin.refresh(FakeBrowser())))
    assert get("/project/abc/threads") == {"a": 1} and get("/project/abc/ranges") == {"a": 1}
    assert seen == ["overleaf_session2=stale", f"overleaf_session2={SECRET}", f"overleaf_session2={SECRET}"]
    out, err = capsys.readouterr()
    assert len(renewals) == 1 and err.count("renewing it from the sign-in profile") == 1 and SECRET not in out + err


def test_the_reader_does_not_renew_twice(places, capsys):
    _stale(places)
    opener, seen = _site("never accepted")
    renewals = []
    get = olcomments.reader(opener, renew=lambda: renewals.append(ollogin.refresh(FakeBrowser())))
    for _ in range(2):
        with pytest.raises(SystemExit, match="403") as e:
            get("/project/abc/threads")
        assert SECRET not in str(e.value)
    assert len(renewals) == 1 and len(seen) == 3        # read, renewed read, then one read with no renewal


def test_a_failed_renewal_raises_the_read_error_with_the_command(places, capsys):
    _stale(places)
    opener, seen = _site(SECRET)
    get = olcomments.reader(opener, renew=lambda: ollogin.refresh(FakeBrowser(signed_in=False)))
    with pytest.raises(SystemExit, match=r"HTTP 403 \(cookie expired.*session expired.*run: python -m studykit overleaf-login"):
        get("/project/abc/threads")
    assert len(seen) == 1 and "renewing it" in capsys.readouterr().err and places[1].read_text() == "stale\n"


def test_without_a_profile_the_reader_names_the_command_and_starts_nothing(places, capsys):
    _stale(places)
    places[0].rmdir()
    opener, seen = _site(SECRET)
    get = olcomments.reader(opener, renew=lambda: pytest.fail("no renewal without a profile"))
    with pytest.raises(SystemExit, match="run: python -m studykit overleaf-login"):
        get("/project/abc/threads")
    assert len(seen) == 1 and not capsys.readouterr().err
