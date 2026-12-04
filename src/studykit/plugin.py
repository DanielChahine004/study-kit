"""pytest plugin, loaded wherever the kit is installed: one header line saying which kit
version the tests run against and whether a newer one is out (checked at most once a day,
never failing a run)."""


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
