"""The overview page follows the viewer's theme: every colour of its own is a variable with a light and a dark value,
and a picture with a NAME.dark.EXT sibling is swapped for it in a dark theme. Contrast ratios are computed here
from the WCAG 2 definition."""
import base64
import re

import pytest

from test_overview import (ALL, AVIF, AVIF_PICTURE, DRAWN, META, OUT_SVG, PICTURE, SVG, body, box, built, drawing, ftyp,
                           git, look, png, project, refused, run, sub)

DARK = b'<svg xmlns="http://www.w3.org/2000/svg" width="5" height="5"/>'
SVG_PICTURE = PICTURE.replace("a.png", "b.svg")
COMPARE = """
[[section.body]]
type = "compare"
series = ["Ours", "Theirs"]
better = "lower"
axis = "log"
items = [{ label = "Edge", value = "pet", against = "big", target = "plan", unit = "mm" }]
"""
FIXED = re.compile(r"#[0-9a-fA-F]{3,8}\b|(?<![\w-])(?:white|black)(?![\w-])|\brgba?\(|\bhsla?\(")


def uri(raw: bytes, mime: str = "svg+xml") -> str:
    """The data URI of a picture's bytes."""
    return f"data:image/{mime};base64,{base64.b64encode(raw).decode()}"


def style(page: str) -> str:
    """The page's style sheet."""
    return page.split("<style>")[1].split("</style>")[0]


def variables(css: str) -> tuple[dict[str, str], dict[str, str], str]:
    """The light set, the dark set, and the style sheet without the two blocks."""
    dark = re.search(r"@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*:root\s*\{([^}]*)\}\s*\}", css)
    assert dark, "no dark variable set"
    rest = css[:dark.start()] + css[dark.end():]
    light = re.search(r":root\s*\{([^}]*)\}", rest)
    assert light, "no light variable set"
    named = lambda text: dict((k, v.strip()) for k, v in re.findall(r"(--[\w-]+):([^;}]+)", text))
    return named(light[1]), named(dark[1]), rest[:light.start()] + rest[light.end():]


def test_the_page_declares_both_schemes_and_no_fixed_colour(tmp_path):
    page = built(look(tmp_path, ALL + COMPARE))
    assert 'class="lx"' in page
    assert not re.search(r"color-scheme:\s*light(?!\s+dark)", page)
    assert re.search(r"color-scheme:\s*light dark", page)
    light, dark, rules = variables(style(page))
    assert not FIXED.findall(rules), FIXED.findall(rules)
    markup = page.split("</style>")[1]
    # #999999 as a bar's background is a data colour, the same in both themes; the drawing greys were fixed inks
    assert not re.search(r'(?:style|fill|stroke)="[^"]*(?:#fff\b|#ffffff\b|#000\b|white|black)|'
                         r'(?:fill|stroke)="#(?:555|999|1b1b1b)"', markup)


def test_both_sets_define_the_same_names_and_every_used_name(tmp_path):
    light, dark, rules = variables(style(built(look(tmp_path))))
    assert light and set(light) == set(dark)
    assert set(re.findall(r"var\((--[\w-]+)\)", rules)) <= set(light)


def luminance(colour: str) -> float:
    """WCAG 2 relative luminance of a hex colour."""
    digits = colour.lstrip("#")
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    channels = [int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a: str, b: str) -> float:
    """WCAG 2 contrast ratio of two hex colours."""
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


# text colour: the backgrounds it stands on
PAIRS = {"--ink": ("--page", "--card", "--in", "--step", "--out", "--gap"), "--muted": ("--page", "--card", "--gap"),
         "--soft": ("--card", "--gap", "--in", "--step", "--out"), "--faint": ("--card", "--gap"),
         "--link": ("--page", "--card", "--gap"), "--summary": ("--page", "--card", "--gap"),
         "--visited": ("--page", "--card"), "--check-ink": ("--gap",)}


@pytest.mark.parametrize("theme", [0, 1], ids=["light", "dark"])
def test_text_meets_wcag_aa(tmp_path, theme):
    colours = variables(style(built(look(tmp_path))))[theme]
    low = {(t, g): round(ratio(colours[t], colours[g]), 2) for t, grounds in PAIRS.items() for g in grounds
           if ratio(colours[t], colours[g]) < 4.5}
    assert not low


def test_the_dark_theme_is_low_glare(tmp_path):
    dark = variables(style(built(look(tmp_path))))[1]
    assert dark["--page"] != "#000000" and luminance(dark["--page"]) < 0.05
    assert dark["--ink"] != "#ffffff" and luminance(dark["--ink"]) > 0.6


def test_a_dark_sibling_is_picked_up(tmp_path):
    page = built(look(tmp_path, SVG_PICTURE, files={"figures/b.dark.svg": DARK}))
    assert (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{uri(DARK)}">'
            f'<img src="{uri(SVG)}" alt="a head slice"></picture>') in page


def test_a_flow_picture_takes_its_dark_sibling(tmp_path):
    page = built(look(tmp_path, files={"figures/b.dark.svg": DARK}))
    assert f'srcset="{uri(DARK)}"' in page


def test_without_a_sibling_the_picture_is_unwrapped_on_a_paper_panel_in_dark_only(tmp_path):
    page = built(look(tmp_path, SVG_PICTURE))
    assert "<picture" not in page and f'<img src="{uri(SVG)}"' in page
    light, dark, rules = variables(style(page))
    assert light["--paper"] == "transparent" and luminance(dark["--paper"]) > 0.7
    assert re.search(r"(?<![\w.])img\{[^}]*background:var\(--paper\)[^}]*box-shadow:[^};]*var\(--paper\)", rules)
    assert "invert" not in rules and "filter" not in rules


@pytest.mark.parametrize("raw, said", [
    (b"plain words", "not a PNG"),
    (b'<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>', "not allowed"),
    (b'<svg xmlns="http://www.w3.org/2000/svg"><text>' + b" " * 2_000_000 + b"</text></svg>", "more than 2,000,000")],
    ids=["not-a-picture", "script", "too-big"])
def test_a_dark_sibling_passes_the_same_checks(tmp_path, raw, said):
    (line,) = refused(look(tmp_path, SVG_PICTURE, files={"figures/b.dark.svg": raw}))
    assert "figures/b.dark.svg" in line and said in line


def test_an_untracked_dark_sibling_is_refused(tmp_path):
    repo = look(tmp_path, SVG_PICTURE)
    (repo / "figures/b.dark.svg").write_bytes(DARK)
    (line,) = refused(repo)
    assert "figures/b.dark.svg is not tracked" in line


def test_a_changed_dark_sibling_asks_for_the_wording_again(tmp_path):
    repo = look(tmp_path, SVG_PICTURE, files={"figures/b.dark.svg": DARK})
    assert run(repo, "confirm", "aim").returncode == 0
    assert "check the wording" not in run(repo, "check").stdout
    (repo / "figures/b.dark.svg").write_bytes(DARK.replace(b'"5"', b'"6"'))
    git(repo, "commit", "-qam", "dark")
    assert "its text or values changed" in run(repo, "check").stdout


def test_a_path_in_a_dark_picture_payload_is_not_searched(tmp_path):
    """The base64 of a picture may spell a home path; that is no text of the page."""
    raw = next(d for d in (png(b"x" * pad + base64.b64decode("AA/home/")) for pad in range(3))
               if "/" + "home/" in base64.b64encode(d).decode())
    assert "<picture>" in built(look(tmp_path, PICTURE, files={"figures/a.dark.png": raw}))


def test_a_drawing_script_may_write_the_dark_variant(tmp_path):
    script = ("import sys\nfrom pathlib import Path\nout = Path(sys.argv[1])\n"
              f"out.write_bytes({SVG!r})\nout.with_name(out.stem + '.dark' + out.suffix).write_bytes({DARK!r})\n")
    page = built(drawing(tmp_path, script))
    assert f'srcset="{uri(DARK)}"' in page and f'<img src="{uri(SVG)}"' in page


def test_named_drawings_may_write_dark_variants(tmp_path):
    script = ("import sys\nfrom pathlib import Path\nfor pair in sys.argv[2:]:\n"
              "    out = Path(pair.partition('=')[2])\n"
              f"    out.write_bytes({SVG!r})\n    out.with_name(out.stem + '.dark.svg').write_bytes({DARK!r})\n")
    page = built(drawing(tmp_path, script, sub('format = "svg"', 'format = "svg"\nname = "one"', DRAWN)))
    assert f'srcset="{uri(DARK)}"' in page


def test_an_avif_picture_takes_its_dark_sibling(tmp_path):
    dark = ftyp(b"avif") + META + box(b"mdat", b"dark pixels")
    page = built(look(tmp_path, AVIF_PICTURE, files={"figures/c.avif": AVIF, "figures/c.dark.avif": dark}))
    assert (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{uri(dark, "avif")}">'
            f'<img src="{uri(AVIF, "avif")}" alt="a head slice"></picture>') in page
