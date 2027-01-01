"""A kit command that sends, pulls, pushes or releases does nothing when asked for help or given an option it does
not know: it leaves with 0 for help and 2 for the unknown option, before any process, connection or file write.
(A hand-written parser once ignored `--help`, took the default paper and ran a real `review apply`.)"""
import importlib.util
import pathlib
import runpy
import socket
import subprocess
import sys

import pytest

from studykit import feedback, olcomments, ollogin, overleaf, overview, review

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("release", ROOT / "tools" / "release.py")
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)


class Acted(BaseException):
    """Not an Exception: the commands' own `except Exception` must not swallow it."""


@pytest.fixture
def tripwires(monkeypatch):
    def trip(name):
        def acted(*a, **k):
            raise Acted(f"{name} was reached")
        return acted
    for owner, name in ((subprocess, "Popen"), (socket, "getaddrinfo"), (socket.socket, "connect"),
                        (pathlib.Path, "write_text"), (pathlib.Path, "write_bytes"), (pathlib.Path, "mkdir"),
                        (overleaf, "push"), (overleaf, "pull"), (overleaf, "init"), (review, "apply"), (review, "build"),
                        (review, "post"), (ollogin, "login"), (ollogin, "refresh"), (feedback, "write"),
                        (olcomments, "write"), (olcomments, "write_pending")):
        monkeypatch.setattr(owner, name, trip(f"{owner.__name__}.{name}"))


def studykit(*command):
    """`python -m studykit COMMAND...` in this process, so the tripwires hold."""
    def main(args):
        sys.argv = ["studykit", *command, *args]
        runpy.run_module("studykit.__main__", run_name="__main__")
    return main


COMMANDS = {
    "review apply": lambda a: review.main(["apply", *a]),
    "review build": lambda a: review.main(["build", *a]),
    "studykit review apply": studykit("review", "apply"),
    "overleaf push": lambda a: overleaf.main(["push", *a]),
    "overleaf pull": lambda a: overleaf.main(["pull", *a]),
    "overleaf init": lambda a: overleaf.main(["init", *a]),
    "overleaf edits": lambda a: overleaf.main(["edits", *a]),
    "overleaf-login": ollogin.main,
    "feedback": feedback.main,
    "feedback add": lambda a: feedback.main(["add", *a]),
    "feedback comments": lambda a: feedback.main(["comments", *a]),
    "release": lambda a: release.main(["99.0.0", *a]),
    "overview build": lambda a: overview.main(["build", *a]),
    "status": studykit("status"),
    "bump": studykit("bump"),
    "sync": studykit("sync"),
    "move": studykit("move"),
}


@pytest.mark.parametrize("option, status", [("--help", 0), ("--bogus", 2)])
@pytest.mark.parametrize("command", COMMANDS)
def test_help_and_unknown_options_act_on_nothing(tripwires, monkeypatch, command, option, status):
    monkeypatch.setattr(sys, "argv", list(sys.argv))
    try:
        left = COMMANDS[command]([option])
    except SystemExit as e:
        left = e.code
    assert left == status
