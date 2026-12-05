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

The style is the journal look of writing rules F1-F8: black thin axes with ticks pointing in on all four
sides, no grid, no legend frame, viridis for images, and a colour-only default cycle. It is applied when this
module is imported, not by `save`. `ramp(n)` gives n light-to-dark colours for an ordered quantity;
`CATEGORIES` lists (colour, marker, linestyle) for unordered series and `series(i)` gives the i-th as keyword
arguments: `ax.plot(x, y, **series(1), label=...)`. `save()` also refuses a figure whose ink is not dark
(`ink_dark`), whose labelled series differ by colour alone (`series_distinct`), that uses a rainbow colour
map (`no_rainbow`), whose bars do not start at zero (`bars_from_zero`) or whose axes lack labels
(`axes_labelled`). Switch them off with `save(fig, path, look=False)` for one figure, or
`[checks] figure_look = false` in kit.toml for a repository. The checks skip 3D axes, axes turned off, inset
axes, category-name axes (axes_labelled) and polar axes. Rules F1-F8 of the writing rules say why.
"""
import colorsys
import logging
import re
from pathlib import Path

from cycler import cycler

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.cm import ScalarMappable  # noqa: E402
from matplotlib.collections import PathCollection
from matplotlib.colors import to_hex, to_rgb, to_rgba  # noqa: E402
from matplotlib.container import BarContainer, ErrorbarContainer  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402
from matplotlib.text import Text  # noqa: E402
from matplotlib.transforms import Bbox  # noqa: E402

from studykit import config  # noqa: E402
from studykit.pdfpanels import pdf_panels  # noqa: E402,F401  (kept free of matplotlib so a test can read it at collection)

FONTS = Path(__file__).resolve().parent / "fonts"

# (colour, marker, linestyle) for unordered series: successive entries differ in marker and line style as
# well as colour, so the series read in greyscale and for a colour-blind reader (rule F5). The default
# colour cycle is these colours only; ask for the full triple with series(i).
CATEGORIES = [("#000000", "o", "-"),
              ("#1c5cab", "s", "--"),
              ("#c8553d", "^", "-."),
              ("#2f8f5b", "D", ":"),
              ("#7a4fa0", "v", (0, (5, 1, 1, 1, 1, 1))),
              ("#a07a1c", "P", (0, (3, 1, 1, 1, 1, 1, 1, 1)))]


def _luma(color):
    """Greyscale luminance 0 (black) to 1 (white) of any matplotlib colour, as a greyscale print shows it."""
    r, g, b, _ = to_rgba(color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def series(i):
    """dict(color=, marker=, linestyle=) of the i-th unordered series (wrapping round), from CATEGORIES:
    ax.plot(x, y, **series(1), label="...")."""
    c, m, ls = CATEGORIES[i % len(CATEGORIES)]
    return dict(color=c, marker=m, linestyle=ls)


def ramp(n, lo=0.44, hi=1.0):
    """n hex colours for an ordered quantity, light to dark, from the Blues map between the fractions lo and
    hi of it (the lightest colour has luminance about 0.70), spaced so that their greyscale luminance falls
    in equal steps (strictly monotonic). ramp(1) is the darkest colour."""
    if n < 1:
        return []
    cmap = matplotlib.colormaps["Blues"]
    if n == 1:
        return [to_hex(cmap(hi))]
    t = np.linspace(lo, hi, 256)
    lum = np.array([_luma(cmap(x)) for x in t])                 # falls with t
    want = np.linspace(lum[0], lum[-1], n)
    return [to_hex(cmap(x)) for x in np.interp(-want, -lum, t)]


STYLE = {"font.family": "Latin Modern Roman", "mathtext.fontset": "cm", "axes.formatter.use_mathtext": True,
         "pdf.fonttype": 42, "figure.facecolor": "none", "axes.facecolor": "none",
         "font.size": 8, "legend.fontsize": 7, "axes.titlesize": 8,
         "axes.edgecolor": "black", "axes.labelcolor": "black", "text.color": "black",
         "xtick.color": "black", "ytick.color": "black", "axes.linewidth": 0.6, "axes.grid": False,
         "axes.spines.top": True, "axes.spines.right": True, "axes.spines.left": True, "axes.spines.bottom": True,
         "xtick.direction": "in", "ytick.direction": "in", "xtick.top": True, "ytick.right": True,
         "xtick.major.size": 3, "ytick.major.size": 3, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
         "xtick.minor.size": 1.5, "ytick.minor.size": 1.5, "xtick.minor.width": 0.4, "ytick.minor.width": 0.4,
         "lines.linewidth": 1.0, "lines.markersize": 3.5, "legend.frameon": False, "image.cmap": "viridis",
         "errorbar.capsize": 2,
         "axes.prop_cycle": cycler(color=[c for c, _, _ in CATEGORIES])}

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


# --- the journal look (writing rules F1-F8) ---------------------------------------------------------

RAINBOW = {"jet", "rainbow", "hsv", "gist_rainbow", "nipy_spectral", "gist_ncar", "turbo"}


def _flat(ax):
    """True for an axes the look checks skip: three-dimensional, or switched off (a schematic)."""
    return getattr(ax, "name", "") == "3d" or not ax.axison


def ink_dark(fig, max_luma=0.35):
    """Fails if a visible spine, tick label, axis label or title is not dark (luminance above about 0.35):
    axes, ticks and lettering are black and thin, the data carry the colour. Set the colour to black
    (the kit style does) instead of a light grey or a data colour."""
    fig.canvas.draw()
    bad = []
    for ax in _all_axes(fig):
        if _flat(ax):
            continue
        items = [(f"spine {k}", sp.get_edgecolor()) for k, sp in ax.spines.items() if sp.get_visible()]
        for axis, name in ((ax.xaxis, "x"), (ax.yaxis, "y")):
            items += [(f"{name} tick label {t.get_text()!r}", t.get_color()) for t in axis.get_ticklabels(which="both")
                      if t.get_visible() and t.get_text().strip()]
            if axis.get_label().get_text().strip():
                items.append((f"{name} label {axis.get_label().get_text()!r}", axis.get_label().get_color()))
        for loc in ("left", "center", "right"):
            t = {"left": ax._left_title, "center": ax.title, "right": ax._right_title}[loc]
            if t.get_text().strip():
                items.append((f"title {t.get_text()!r}", t.get_color()))
        for what, c in items:
            if to_rgba(c)[3] > 0 and _luma(c) > max_luma:
                bad.append(f"{what} is {to_hex(c)}")
    assert not bad, f"ink is not dark: {sorted(set(bad))[:5]}: set it to black (the kit style does)"


def _marker(line):
    m = line.get_marker()
    return "" if m in (None, "None", "none", "", " ") else m


def _dash(line):
    """The dash pattern a line is drawn with (so two different dash tuples differ), or "none" for no line."""
    if line.get_linestyle() in ("None", "none", "", " "):
        return "none"
    d = getattr(line, "_unscaled_dash_pattern", None)
    if d is None:
        return line.get_linestyle()
    off, seq = d
    return (round(float(off), 3), None if seq is None else tuple(round(float(x), 3) for x in seq))


def _series_of(ax):
    """(label, colour, marker, dash) of each labelled series of an axes: lines, the data line of an errorbar
    container, and scatter collections. Lines handed to a legend only by legend(handles=...) are not seen."""
    out, seen = [], set()
    for c in ax.containers:
        if isinstance(c, ErrorbarContainer) and c.lines[0] is not None and not str(c.get_label()).startswith("_"):
            ln = c.lines[0]
            seen.add(id(ln))
            out.append((c.get_label(), ln.get_color(), _marker(ln), _dash(ln)))
    for ln in ax.lines:
        if (id(ln) not in seen and ln.get_visible() and not str(ln.get_label()).startswith("_")
                and (_marker(ln) or _dash(ln) != "none")):
            out.append((ln.get_label(), ln.get_color(), _marker(ln), _dash(ln)))
    for col in ax.collections:
        if (isinstance(col, PathCollection) and col.get_visible() and not str(col.get_label()).startswith("_")
                and col.get_array() is None and len(col.get_paths()) and len(col.get_facecolor())):
            v = np.round(col.get_paths()[0].vertices, 3)
            out.append((col.get_label(), tuple(col.get_facecolor()[0]), ("path", v.shape, tuple(v.ravel())), "none"))
    return out


def _hue_sat(color):
    h, sat, _ = colorsys.rgb_to_hsv(*to_rgb(color))
    return h * 360, sat


def series_distinct(fig, min_luma_gap=0.12, ramp_luma_gap=0.04, ramp_hue=25, grey_sat=0.15):
    """Fails if two labelled series of one axes (lines, errorbar series, scatter) look alike: they must differ
    in marker, or in dash pattern, or in greyscale luminance by at least 0.12; two colours of one hue family
    (within 25 degrees, or either near grey) need only differ by 0.04 in luminance, as a light-to-dark ramp
    does. Give each series its marker and line style from figures.series(i) (CATEGORIES), or colour an
    ordered quantity with figures.ramp."""
    for ax in _all_axes(fig):
        if _flat(ax):
            continue
        ser = _series_of(ax)
        for i, (la, ca, ma, da) in enumerate(ser):
            for lb, cb, mb, db in ser[i + 1:]:
                if ma != mb or da != db:
                    continue
                gap = abs(_luma(ca) - _luma(cb))
                (ha, sa), (hb, sb) = _hue_sat(ca), _hue_sat(cb)
                dh = min(abs(ha - hb), 360 - abs(ha - hb))
                if gap >= min_luma_gap or (gap >= ramp_luma_gap and (dh <= ramp_hue or min(sa, sb) < grey_sat)):
                    continue
                if to_rgba(ca) == to_rgba(cb):
                    raise AssertionError(
                        f"series {la!r} and {lb!r} are identical (colour, marker and line style: the colour cycle "
                        "repeated): give each its own marker and line style, figures.series(i)")
                raise AssertionError(
                    f"series {la!r} and {lb!r} differ by colour alone (luminance {_luma(ca):.2f} and "
                    f"{_luma(cb):.2f}, hues {ha:.0f} and {hb:.0f} degrees): give them different markers or line "
                    "styles (figures.series(i)), or colours of one hue that differ in lightness (figures.ramp)")


def no_rainbow(fig):
    """Fails if an image, pcolormesh, contourf or colour-mapped scatter uses a rainbow colour map (jet,
    rainbow, hsv, gist_rainbow, nipy_spectral, gist_ncar, turbo): use a perceptually uniform sequential map
    (viridis, the kit default) for a magnitude, a diverging map centred on zero for a signed quantity."""
    bad = sorted({m.cmap.name for m in fig.findobj(lambda a: isinstance(a, ScalarMappable))
                  if m.get_array() is not None and m.cmap.name.removesuffix("_r") in RAINBOW})
    assert not bad, f"rainbow colour map {bad}: use viridis (the kit default) or a diverging map such as RdBu_r"


def bars_from_zero(fig):
    """Fails if bars are drawn on a linear value axis whose limits do not include zero: a bar's length is its
    value, so start the value axis at zero (ax.set_ylim(bottom=0), or ax.set_xlim(left=0) for horizontal
    bars), or use points for a value far from zero. Log and symlog axes are exempt."""
    for ax in _all_axes(fig):
        if _flat(ax):
            continue
        for c in ax.containers:
            if not isinstance(c, BarContainer) or not len(c.patches):
                continue
            horiz = getattr(c, "orientation", None) == "horizontal"
            axis, scale = (ax.xaxis, ax.get_xscale()) if horiz else (ax.yaxis, ax.get_yscale())
            if scale != "linear":
                continue
            a, b = sorted(axis.get_view_interval())
            where = "x" if horiz else "y"
            assert a <= 0 <= b, (
                f"bars are drawn on a {where} axis running from {a:g} to {b:g}, which excludes zero: set the "
                f"{where} limit to include 0 (ax.set_{where}lim({'left' if horiz else 'bottom'}=0))")


def _wordy(text):
    return bool(re.search(r"[A-Za-z]{2,}", re.sub(r"\\[A-Za-z]+", "", text)))


def _sup_label(ax, name):
    f = ax.figure
    while f is not None:
        t = getattr(f, f"get_sup{name}label", lambda: "")()
        if t and t.strip():
            return True
        f = getattr(f, "parent", None)
    return False


def axes_labelled(fig):
    """Fails if a data axes (twin axes included) shows numeric tick labels on an axis that has no label, or a
    colour bar has neither label nor title: every axis names its quantity and unit (F3): ax.set_xlabel("..."),
    cbar.set_label("..."). Passes an axis of category names, an axis that shares with a labelled axes (sharex,
    sharey), one named by fig.supxlabel / supylabel, and axes turned off, polar, 3D or inset."""
    fig.canvas.draw()
    allax = _all_axes(fig)
    insets = {id(c) for ax in allax for c in ax.child_axes}
    for ax in allax:
        if _flat(ax) or not ax.get_visible() or getattr(ax, "name", "") == "polar":
            continue
        if hasattr(ax, "_colorbar"):
            named = (ax.get_ylabel() or ax.get_xlabel() or ax.get_title() or ax.get_title(loc="left")
                     or ax.get_title(loc="right"))
            assert named.strip(), "a colour bar has no label: cbar.set_label('quantity (unit)')"
            continue
        if id(ax) in insets:
            continue
        for name, axis, get, share in (("x", ax.xaxis, ax.get_xlabel, ax.get_shared_x_axes()),
                                       ("y", ax.yaxis, ax.get_ylabel, ax.get_shared_y_axes())):
            texts = [t.get_text() for t in axis.get_ticklabels(which="both") if t.get_visible() and t.get_text().strip()]
            if not axis.get_visible() or not texts or get().strip() or all(_wordy(t) for t in texts) \
                    or getattr(axis, "units", None) is not None:
                continue
            if any((o.get_xlabel() if name == "x" else o.get_ylabel()).strip()
                   for o in share.get_siblings(ax) if o is not ax) or _sup_label(ax, name):
                continue
            raise AssertionError(f"the {name} axis of panel {ax.get_title(loc='left') or ax.get_title()!r} shows tick "
                                 f"labels but has no label: ax.set_{name}label('quantity (unit)')")


def save(fig, path, **kw):
    """Every figure is saved through here: legend, text-size, journal-look and panel-letter checks (the look
    checks are off for one figure with look=False, for a repository with [checks] figure_look = false), then a PDF with no creation timestamp, so an unchanged figure is byte-identical on rerun. A PDF of several panels
    records the count (read back by pdf_panels)."""
    n = kw.pop("panels", None) or len(panels(fig))
    look = kw.pop("look", True)
    legends_clear(fig)
    text_large_enough(fig)
    if kw.get("bbox_inches") != "tight":                     # a tight box grows to fit, so nothing is cropped
        lettering_inside(fig)
    if look and config.load()["checks"]["figure_look"]:
        for check in (ink_dark, series_distinct, no_rainbow, bars_from_zero, axes_labelled):
            check(fig)
    if config.load()["checks"]["panel_labels"]:
        panels_labelled(fig, n)
    meta = {"CreationDate": None}
    if n > 1 and (kw.get("format") or Path(str(path)).suffix.lstrip(".")).lower() == "pdf":
        meta["Keywords"] = f"panels={n}"
    fig.savefig(path, metadata=meta, **kw)
