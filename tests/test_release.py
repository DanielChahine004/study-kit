import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("release", Path(__file__).parents[1] / "tools" / "release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def test_a_second_release_within_a_day_is_refused_unless_it_unblocks_pushes():
    # 26 Dec 2026: v1.26.0 at 02:13:31, v1.26.1 at 02:26:22, and five more by 04:48
    v1260, v1261 = 1798211611, 1798212382
    assert "at most one release a day" in release.refusal(v1261, ("v1.26.0", v1260), None)
    assert release.refusal(v1261, ("v1.26.0", v1260), "pushes refused: origin URL in the clone") is None
    assert release.refusal(v1260 + release.DAY_S + 1, ("v1.26.0", v1260), None) is None
    assert release.refusal(v1261, None, None) is None
