"""Run a command on the last commit in a clean clone, with an empty home directory.

    from studykit import fresh
    code, output = fresh.run(root, "python -m pytest -q -m 'not slow'")

The clone is local (`git clone` of HEAD: no network, and nothing uncommitted or ignored). The
command runs in the clone with HOME pointing at an empty folder, PAPERSTORE unset,
STUDYKIT_NO_UPDATE=1 (no kit update) and STUDYKIT_FRESH=1 (so the test that calls this does not
call itself). The current Python environment is reused: this finds files missing from git and
reliance on the home directory, not every dependency on the machine.
"""
import os
import subprocess
import tempfile
from pathlib import Path


def run(root, command, timeout=1800):
    """(returncode, combined output) of command run with shell=True in a fresh clone of root.
    A failed clone or a timeout gives a non-zero code and says so in the output."""
    with tempfile.TemporaryDirectory() as tmp:
        clone, home = Path(tmp) / "repo", Path(tmp) / "home"
        home.mkdir()
        c = subprocess.run(["git", "clone", "-q", str(root), str(clone)], capture_output=True, text=True)
        if c.returncode:
            return c.returncode, f"git clone failed: {c.stderr}"
        # the clone's origin is the local path; give it the original's, so URLs derived from it agree
        url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=root, capture_output=True, text=True)
        if url.returncode == 0:
            subprocess.run(["git", "remote", "set-url", "origin", url.stdout.strip()], cwd=clone, check=True)
        env = {**os.environ, "HOME": str(home), "STUDYKIT_NO_UPDATE": "1", "STUDYKIT_FRESH": "1"}
        env.pop("PAPERSTORE", None)
        try:
            r = subprocess.run(command, shell=True, cwd=clone, env=env, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            partial = (e.stdout or b"") + (e.stderr or b"")
            return 124, f"timed out after {timeout} s\n" + (partial.decode(errors="replace") if isinstance(partial, bytes) else partial)
        return r.returncode, r.stdout + r.stderr
