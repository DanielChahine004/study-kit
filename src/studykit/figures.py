"""Figures that match the writeup: vector PDF, lettered in the papers' faces (Latin Modern
Roman 8 for text, Computer Modern math), on a transparent background, saved only when no
legend covers the data, no lettering is below the minimum size and none is cropped at the edge.

    from studykit.figures import plt, save     # plt is matplotlib.pyplot with the kit style applied
    fig, ax = plt.subplots(figsize=(6.3, 2.4))  # drawn at the width it prints at
    ...
    save(fig, OUT / "name.pdf")

A figure with more than one panel letters them (a), (b), (c): call `label_panels(fig)` before `save`.
`save(fig, path, panels=N)` states the true panel count when `panels(fig)` counts wrongly (N=1 turns the
check off for that figure); kit.toml `[checks] panel_labels = false` turns it off for the repository.
Write symbols the text face lacks (l, sigma, alpha, approx) as mathtext, $\\ell$.
A repository can change the minimum text size in kit.toml ([checks] min_text_pt).
"""
import logging
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402
from matplotlib.text import Text  # noqa: E402
from matplotlib.transforms import Bbox  # noqa: E402

from studykit import config  # noqa: E402
from studykit.pdfpanels import pdf_panels  # noqa: E402,F401  (kept free of matplotlib so a test can read it at collection)

FONTS = Path(__file__).resolve().parent / "fonts"
STYLE = {"font.family": "Latin Modern Roman", "mathtext.fontset": "cm", "axes.formatter.use_mathtext": True,
         "pdf.fonttype": 42, "figure.facecolor": "none", "axes.facecolor": "none",
         "font.size": 8, "legend.fontsize": 7}

logging.getLogger("fontTools").setLevel(logging.ERROR)    # the Latin Modern files carry old timestamps it warns about
for _f in FONTS.glob("*.otf"):
    font_manager.fontManager.addfont(_f)
plt.rcParams.update(STYLE)


def legends_clear(fig):
    """Fails if a legend covers a plotted line, marker or point: move the legend to an empty
    corner or above the panels (fig.legend(loc="outside upper center")), or give it room."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    inside = lambda box, xy: any(box.contains(x, y) for x, y in xy[np.isfinite(xy).all(axis=1)])
    for leg in [ax.get_legend() for ax in fig.axes if ax.get_legend()] + list(fig.legends):
        box = leg.get_window_extent(r)
        for ax in fig.axes:
            if not box.overlaps(ax.get_window_extent(r)):
                continue
            for art in [*ax.lines, *ax.collections]:
                if not art.get_visible():
                    continue
                if isinstance(art, Line2D):
                    xy = art.get_transform().transform(np.asarray(art.get_xydata(), float))
                    xy = xy[np.isfinite(xy).all(axis=1)]
                    joined = art.get_linestyle() not in ("None", "none", "", " ") and len(xy) > 1
                    hit = MPath(xy).intersects_bbox(box, filled=False) if joined else inside(box, xy)
                elif len(art.get_offsets()) and len(art.get_paths()) <= 1:     # markers: where they sit
                    hit = inside(box, art.get_offset_transform().transform(np.asarray(art.get_offsets(), float)))
                else:                                                          # lines and bars: their paths
                    t = art.get_transform()
                    hit = any(p.transformed(t).intersects_bbox(box, filled=False) for p in art.get_paths())
                what = art.get_label() if not str(art.get_label()).startswith("_") else type(art).__name__
                assert not hit, f"the legend covers {what!r} in panel {ax.get_title(loc='left') or ax.get_title()!r}"


def text_large_enough(fig, min_pt=None):
    """Fails if any lettering, tick labels included, is set below the minimum size."""
    min_pt = min_pt or config.load()["checks"]["min_text_pt"]
    small = sorted({(round(x.get_fontsize(), 1), x.get_text()[:30]) for x in fig.findobj(Text)
                    if x.get_visible() and x.get_text().strip() and x.get_fontsize() < min_pt})
    assert not small, f"text below {min_pt} pt: {small[:5]}"


def lettering_inside(fig, tol_in=0.01):
    """Fails if anything drawn, lettering and legends included, reaches past the edge of the figure,
    where the PDF crops it (a legend anchored above the panels, a suptitle with no room): give it room
    with fig.tight_layout(rect=...) or a taller figure."""
    fig.canvas.draw()
    t, f = fig.get_tightbbox(fig.canvas.get_renderer()), fig.bbox_inches
    over = {"left": f.x0 - t.x0, "bottom": f.y0 - t.y0, "right": t.x1 - f.x1, "top": t.y1 - f.y1}
    out = {k: round(v, 2) for k, v in over.items() if v > tol_in}
    assert not out, f"cropped at the figure edge, by inches: {out}"


def _all_axes(f):
    """Every axes of a figure, those of its subfigures included."""
    out = list(f.axes)
    for sf in getattr(f, "subfigs", []):
        out += [a for a in _all_axes(sf) if a not in out]
    return out


def _root(f):
    while getattr(f, "parent", None) is not None:
        f = f.parent
    return f


def _boxes(axes):
    """{axes: its box as fractions of the whole figure}, measured after a draw so that subfigures and
    layout managers (constrained layout, ImageGrid) have placed it."""
    if not axes:
        return {}
    root = _root(axes[0].figure)
    root.canvas.draw()
    w, h = root.bbox.size
    return {ax: Bbox.from_extents(*(np.array(ax.get_window_extent().extents) / [w, h, w, h])) for ax in axes}


def _reading_order(axes):
    """Top to bottom, then left to right. An axes joins the current row when its top is within 0.03 of
    the row's first axes, or its vertical centre lies within the first axes' height."""
    box = _boxes(axes)
    ordered = sorted(axes, key=lambda a: (-box[a].y1, box[a].x0))
    rows = []
    for ax in ordered:
        b = box[ax]
        if rows and (abs(b.y1 - rows[-1][0].y1) < 0.03 or rows[-1][0].y0 < (b.y0 + b.y1) / 2 < rows[-1][0].y1):
            rows[-1][1].append(ax)
        else:
            rows.append((b, [ax]))
    return [ax for _, row in rows for ax in sorted(row, key=lambda a: box[a].x0)]


def panels(fig):
    """The data panels in reading order: visible axes that are not colourbars, not twins of an
    earlier axes (twinx, twiny) and not insets (child axes of another axes)."""
    axes = _all_axes(fig)
    insets = {id(c) for ax in axes for c in ax.child_axes}
    keep = []
    for ax in axes:
        twin = any(o is not ax and o in keep for o in ax._twinned_axes.get_siblings(ax))
        if ax.get_visible() and not hasattr(ax, "_colorbar") and id(ax) not in insets and not twin:
            keep.append(ax)
    return _reading_order(keep)


LETTER = re.compile(r"^\(([a-z])\)\s*")


def label_panels(fig_or_axes, fontsize=None):
    """The one way to letter panels: each panel's left title becomes "(a) <text>" in reading order,
    where <text> is its left title, else its centre title (cleared if the left one was empty), else
    nothing. A different leading letter is replaced. The title keeps its font unless fontsize is given.
    Pass a list of axes to letter only those. Safe to repeat."""
    axes = panels(fig_or_axes) if hasattr(fig_or_axes, "axes") else _reading_order(list(fig_or_axes))
    for letter, ax in zip("abcdefghijklmnopqrstuvwxyz", axes):
        left = ax._left_title
        if left.get_text():
            src = left
        else:
            src = ax.title
            if src.get_text():
                left.update({k: getattr(src, "get_" + k)() for k in ("fontsize", "fontweight", "color", "fontstyle")})
        text = LETTER.sub("", src.get_text())
        if not src.get_text().startswith(f"({letter})"):
            if src is ax.title:
                ax.title.set_text("")
            left.set_text(f"({letter}) {text}".rstrip())
        if fontsize:
            left.set_fontsize(fontsize)
    return axes


LETTERED = re.compile(r"^\s*\(([a-z])\)")


def panel_letters(fig):
    """The letters the figure carries: any title (left, centre, right) or any text, on the figure or
    an axes, that starts with (x) for a single lowercase letter x."""
    texts = [t for ax in fig.axes for loc in ("left", "center", "right") for t in [ax.get_title(loc=loc)]]
    texts += [t.get_text() for t in fig.texts] + [t.get_text() for ax in fig.axes for t in ax.texts]
    return sorted({m.group(1) for t in texts if (m := LETTERED.match(t))})


def panels_labelled(fig, n=None):
    """Fails if a figure with several panels does not carry the letters (a), (b), ... up to its panel
    count. Letters beyond the count and other text such as "(i) diffusive regime" are ignored."""
    n = n or len(panels(fig))
    if n < 2:
        return
    assert n <= 26, (f"the figure has {n} panels, more than the 26 letters: split the figure, or if the count is "
                     "wrong state the true one with save(fig, path, panels=N)")
    found = panel_letters(fig)
    missing = [c for c in "abcdefghijklmnopqrstuvwxyz"[:n] if c not in found]
    assert not missing, (
        f"the figure has {n} panels and carries the letters {', '.join(found) or 'none'}; missing "
        f"{', '.join('(%s)' % c for c in missing)}: call figures.label_panels(fig). If something that is not "
        "a data panel is counted (a legend-holder or an axes added by hand), letter only the real panels with "
        "figures.label_panels([ax1, ax2]) and state their number with save(fig, path, panels=N) (N=1 turns the "
        "check off for this figure); or set [checks] panel_labels = false in kit.toml for the whole repository")


def save(fig, path, **kw):
    """Every figure is saved through here: legend, text-size and panel-letter checks, then a PDF with no
    creation timestamp, so an unchanged figure is byte-identical on rerun. A PDF of several panels
    records the count (read back by pdf_panels)."""
    n = kw.pop("panels", None) or len(panels(fig))
    legends_clear(fig)
    text_large_enough(fig)
    if kw.get("bbox_inches") != "tight":                     # a tight box grows to fit, so nothing is cropped
        lettering_inside(fig)
    if config.load()["checks"]["panel_labels"]:
        panels_labelled(fig, n)
    meta = {"CreationDate": None}
    if n > 1 and (kw.get("format") or Path(str(path)).suffix.lstrip(".")).lower() == "pdf":
        meta["Keywords"] = f"panels={n}"
    fig.savefig(path, metadata=meta, **kw)
