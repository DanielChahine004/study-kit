"""pytest plugin, loaded wherever the kit is installed: one header line saying which kit
version the tests run against and whether a newer one is out (checked at most once a day,
never failing a run). And after a run in a repository with papers, one line per paper counting
its claims by the state of their passage; it only prints (`python -m studykit claims --submission` refuses)."""


def pytest_report_header(config):
    try:
        from studykit.__main__ import status_line
        return status_line()
    except Exception:
        return None


def pytest_configure(config):
    for line in ("slow: a test that runs a real computation rather than checking a declaration",
                 "release: a check that holds only for a finished study (run with -m release, before submission)"):
        config.addinivalue_line("markers", line)


def pytest_terminal_summary(terminalreporter):
    from studykit import config
    if not config.load()["papers"]:
        return
    try:
        from studykit import sources
        lines = [sources.claim_count(p, sources.claim_states(p)) for p in sources.PAPERS]
    except (Exception, SystemExit) as e:       # printed, not raised: this count never fails a run
        lines = [f"claims NOT COUNTED: {type(e).__name__}: {e}"]
    for line in lines:
        terminalreporter.write_line(line)
