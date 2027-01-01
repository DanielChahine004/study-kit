"""The overview's rendering: the approved page shell, plan/overview.sources.md and the printed typed-value list.
studykit.overview checks the project and builds the model; this module only turns that model into text."""
import html
import math
import re
from html.parser import HTMLParser
from pathlib import Path

from studykit.overview import (Bar, Bars, Block, CITED, Compare, CompareRow, END_SUP, SUP, Flow, Fold, Form, Grid,
                               Image, Model, Picture, Scale, Section, Style, Table, Text, UNCOMMITTED, SOURCES, Value, bare,
                               count_words)


# The page's own colours, (light, dark) by variable name: the style sheet names no colour, so that it follows the
# viewer's theme. Data colours (bars, maps) are the same in both. `paper` is the light panel behind a picture that
# has no dark variant; in a light theme the card is already light.
THEME: dict[str, tuple[str, str]] = {
    "page": ("#f4f4f2", "#17181a"), "card": ("#fff", "#212326"), "ink": ("#1b1b1b", "#e4e4e1"),
    "muted": ("#666", "#a8abaf"), "soft": ("#444", "#c6c8ca"), "faint": ("#555", "#b1b4b8"),
    "line": ("#e3e3e3", "#3c4044"), "axis": ("#999", "#7c8086"), "rail": ("#666", "#8b8f94"),
    "link": ("#0000ee", "#8ec5ff"), "visited": ("#551a8b", "#c5a8f2"), "summary": ("#0b5c8c", "#7cc0ee"),
    "in": ("#eef3f7", "#23303b"), "step": ("#f6f1e8", "#322c22"), "out": ("#eaf4ec", "#223228"),
    "gap": ("#fff4d6", "#393121"), "check-line": ("#c99700", "#a98200"), "check-ink": ("#5c4300", "#f0d78a"),
    "paper": ("transparent", "#ecece8"), "paper-radius": ("0", "2px")}


def variables(theme: int) -> str:
    """The declarations of THEME's light (0) or dark (1) colours."""
    return ";".join(f"--{name}:{colours[theme]}" for name, colours in THEME.items())


# The approved page shell.
CSS = f":root{{color-scheme:light dark;{variables(0)}}}\n@media (prefers-color-scheme: dark){{:root{{{variables(1)}}}}}" + """
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:14px/1.4 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-wrap:break-word}
main{max-width:1100px;margin:0 auto;padding:8px}header{padding:2px 2px 8px}h1{font-size:20px;line-height:1.2;margin:0 0 4px}
section,main>.wide>details{background:var(--card);border-radius:10px;padding:10px;margin:0 0 7px;min-width:0}
h2{font-size:16.5px;line-height:1.25;margin:0;text-wrap:balance}h3{font-size:14px;margin:9px 0 0;border-top:2px solid var(--ink);padding-top:5px}
h4{font-size:13px;margin:9px 0 3px}p{margin:5px 0;text-wrap:pretty}.d{font-size:11.5px;color:var(--muted);margin:0 0 5px}.s{font-size:12.5px;color:var(--soft);line-height:1.35}
.r{display:grid;grid-template-columns:96px 1fr 62px;gap:6px;align-items:center;font-size:12.5px;margin:2px 0}
.g{display:grid;grid-template-columns:76px 1fr 1fr;column-gap:14px;align-items:center;font-size:12px;line-height:17px}
.g.hd{margin-top:8px;font-weight:700;line-height:1.25}.c{display:grid;grid-template-columns:1fr 44px;gap:4px;align-items:center}
.t{display:block;height:10px;position:relative}.t b{position:absolute;top:-2px;bottom:-2px;border-left:2px solid var(--ink)}.t i{display:block;height:100%;min-width:2px;border-radius:0 3px 3px 0}.v{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.sub{font-size:12px;color:var(--soft);margin:4px 0 1px}
.key{display:flex;flex-wrap:wrap;gap:12px;font-size:12px}.key i{display:inline-block;width:10px;height:10px;margin-right:4px}
.cr{display:grid;grid-template-columns:96px 1fr;gap:6px;align-items:center;font-size:12.5px;margin:6px 0}.cb{position:relative}
.cv{display:grid;grid-template-columns:1fr 62px;gap:6px;align-items:center;margin:1px 0}
.tk{position:absolute;left:0;right:68px;top:0;bottom:0}.tk i{position:absolute;top:0;bottom:0;border-left:2px solid var(--ink)}
.tl{font-size:11px;color:var(--faint);margin-right:68px;text-align:right}.g .tl{margin-right:48px}.tl.lower{text-align:left}
.hm{display:block;width:100%;max-height:420px;margin:4px 0}.lg{display:flex;gap:6px;align-items:center;font-size:12px}
.lg i{display:block;flex:1;max-width:220px;height:10px}.ax{font-size:11.5px;color:var(--faint)}
.lx{display:block;width:100%;max-width:252px;overflow:visible}.lx text{font-size:14.9px;fill:var(--faint)}.lx line{stroke:var(--axis)}.lx line.at{stroke:var(--ink)}.lx tspan{font-size:10.5px}.pt{display:flex;gap:14px;font-size:12px}.pt i{display:inline-block;width:8px;height:8px;border-radius:4px;margin-right:4px}
a{color:var(--link)}a:visited{color:var(--visited)}
/* the shadow pads the paper panel without moving anything */
img{max-width:100%;display:block;margin:0 auto;background:var(--paper);box-shadow:0 0 0 3px var(--paper);border-radius:var(--paper-radius)}
picture{display:contents}picture img{background:none;box-shadow:none;border-radius:0}.pair{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:4px 0;text-align:center;font-size:12.5px}
.pair img{width:100%;max-width:146px}
summary{cursor:pointer;color:var(--summary);padding:6px 0 2px;font-size:13px}
.wide>details>summary{font-size:14px;font-weight:600;padding:0}.wide>details[open]>summary{margin-bottom:6px}
table{border-collapse:collapse;width:100%;font-size:12px;margin-top:8px}th,td{text-align:right;padding:3px 4px;border-bottom:1px solid var(--line)}th:first-child,td:first-child{text-align:left}
.flow{list-style:none;padding:0;margin:6px 0}.flow li{border-radius:8px;padding:6px 9px;position:relative;margin-bottom:14px}
.flow li:not(:last-child):after{content:"\\2193";position:absolute;left:50%;bottom:-16px;font-size:13px;line-height:16px;color:var(--faint)}
.in{background:var(--in)}.st{background:var(--step)}.out{background:var(--out);margin-bottom:0!important}
.in{display:flex;gap:8px;align-items:center}.th{display:flex;gap:4px;text-align:center;font-size:12px;flex:none}.th img{width:70px}
.out{display:flex;gap:10px;align-items:center}.out img{width:70px;margin:0;flex:none}
@media(min-width:600px){.flow.row{display:flex;gap:16px;align-items:stretch}.flow.row li{flex:1 1 0;min-width:0;margin:0;text-align:center}
.flow.row li:not(:last-child):after{content:"\\2192";left:auto;right:-15px;bottom:auto;top:50%;transform:translateY(-50%)}
.flow.row .in,.flow.row .out{flex-direction:column;justify-content:center}.flow.row .th{justify-content:center}}
.gap{background:var(--gap);border-radius:10px;padding:8px 10px;margin:0 0 8px}.gap p{margin:0}
ul.n{padding-left:18px;margin:6px 0}ul.n li{margin:4px 0}
.rail{border-left:4px solid var(--rail);padding:2px 0 2px 9px;margin:9px 0}
.check{display:inline-block;background:var(--gap);border:1px solid var(--check-line);border-radius:6px;font-size:11px;font-weight:400;color:var(--check-ink);padding:0 6px;margin:2px 0}
@media(min-width:900px){.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;align-items:start}main{padding:16px}}
"""


def esc(text: str, markup: bool = False) -> str:
    """Escaped text, with **bold** and *italic* if `markup`; a cited value gets its citation as a title."""
    spans: list[str] = []

    def keep(m: re.Match) -> str:
        spans.append(f'<span title="{html.escape(m.group(2))}">{html.escape(m.group(1))}</span>')
        return f"\x02{len(spans) - 1}\x03"

    out = html.escape(CITED.sub(keep, text))
    if markup:
        out = re.sub(r"\*\*(\S(?:.*?\S)?)\*\*", r"<b>\1</b>", out, flags=re.S)
        out = re.sub(r"(?<!\*)\*(\S(?:[^*]*?\S)?)\*(?!\*)", r"<i>\1</i>", out)
    out = re.sub("\x02(\\d+)\x03", lambda m: spans[int(m.group(1))], out)
    return out.replace(SUP, "<sup>").replace(END_SUP, "</sup>")


def rich(text: str) -> str:
    return esc(text, markup=True)


def img(i: Image, extra: str = "") -> str:
    """The picture's tag; with a dark variant, one that takes it in a dark theme."""
    tag = f'<img src="{i.uri}" alt="{html.escape(i.alt)}"{extra}>'
    if i.dark is None:
        return tag
    return f'<picture><source media="(prefers-color-scheme: dark)" srcset="{i.dark}">{tag}</picture>'


def paragraph(text: str, style: Style) -> str:
    """One paragraph; lines that all start "- " are a list."""
    lines = [l.strip() for l in text.split("\n")]
    if all(l.startswith("- ") for l in lines):
        return '<ul class="n">' + "".join(f"<li>{rich(l[2:])}</li>" for l in lines) + "</ul>"
    if style == "heading":
        return f"<h3>{rich(text)}</h3>"
    if style == "rail":
        return '<div class="rail">' + "<br>".join(rich(l) for l in lines) + "</div>"
    if style == "sub":
        return f'<div class="sub">{rich(text)}</div>'
    return f'<p class="s">{rich(text)}</p>' if style == "small" else f"<p>{rich(text)}</p>"


def said_target(target: Bar | None, measure: bool) -> str:
    """A target in words; where a measure's chart or row has none, that it has none."""
    if target is None:
        return f'<span class="{TOOL}">no target set</span>' if measure else ""
    return f'<span class="{TOOL}">target</span> {esc(target.shown)}'


def render_bars(b: Bars, measure: bool) -> str:
    def track(bar: Bar, colour: str, target: Bar | None) -> str:
        tick = "" if target is None else f'<b style="left:{target.percent:.1f}%"></b>'
        return f'<span class="t"><i style="width:{bar.percent:.1f}%;background:{colour}"></i>{tick}</span>'

    value = lambda bar: f'<span class="v">{esc(bar.shown)}</span>'
    if not b.grouped:
        rows = "".join(f'<div class="r"><span class="l">{rich(r.label)}</span> {track(r.bars[0], r.colour, b.targets[0])} '
                       f"{value(r.bars[0])}</div>" for r in b.rows)
        if b.rows and (said := said_target(b.targets[0], measure)):
            rows += f'<div class="tl">{said}</div>'
        title = f"<h4>{rich(b.titles[0])}</h4>" if b.titles[0] else ""
        return f'<div class="m">{title}{rows}</div>'
    columns = "" if len(b.titles) == 2 else f' style="grid-template-columns:76px repeat({len(b.titles)},1fr)"'
    out = ""
    if b.head:
        out += f'<div class="g hd"{columns}><span></span>' + "".join(f"<span>{rich(t)}</span>" for t in b.titles) + "</div>"
    if b.rows:
        ends = [said_target(t, measure) for t in b.targets]
        ends = "<span></span> " + " ".join(f'<span class="tl">{s}</span>' for s in ends) if any(ends) else ""
        out += f'<div class="g"{columns}>' + "".join(
            f"<span>{rich(r.label)}</span> " + " ".join(
                f'<span class="c">{track(bar, r.colour, t)} {value(bar)}</span>' for bar, t in zip(r.bars, b.targets))
            for r in b.rows) + ends + "</div>"
    return out


def log_axis(r: CompareRow, colours: tuple[str, str]) -> str:
    """A row of a compare as dots on decade ticks (300 wide, 10 free at each end), its numbers under them."""
    first, last = r.decades
    x = lambda percent: f"{10 + 2.8 * percent:.1f}"
    step = math.ceil((last - first) / 6)                  # at most seven labels, so that none touch
    out = ['<line x1="10" y1="24" x2="290" y2="24"/>']
    for d in range(first, last + 1):
        at = x(100 * (d - first) / (last - first))
        out.append(f'<line x1="{at}" y1="21" x2="{at}" y2="27"/>')
        if not (d - first) % step:
            power = str(d).replace("-", "\u2212")
            out.append(f'<text x="{at}" y="40" font-size="10" text-anchor="middle">10'
                       f'<tspan baseline-shift="super" font-size="7">{power}</tspan></text>')
    if r.target is not None:
        at = x(r.target.percent)
        out.append(f'<line class="at" x1="{at}" y1="2" x2="{at}" y2="28" stroke-width="2"/>')
    drawn = [(bar, colour) for bar, colour in zip((r.ours, r.other), colours) if bar is not None]
    for (bar, colour), y in zip(drawn, (10, 17)):
        out.append(f'<circle cx="{x(bar.percent)}" cy="{y}" r="4" fill="{colour}"/>')
    said = "".join(f'<span><i style="background:{colour}"></i>{esc(bar.shown)}</span> '
                   for bar, colour in drawn)
    return f'<svg class="lx" viewBox="0 0 300 44">{"".join(out)}</svg><div class="pt">{said}</div>'


def render_compare(c: Compare, legend: bool, measure: bool) -> str:
    def bar(b: Bar, colour: str) -> str:
        return (f'<div class="cv"><span class="t"><i style="width:{b.percent:.1f}%;background:{colour}"></i></span> '
                f'<span class="v">{esc(b.shown)}</span></div>')

    title = f"<h4>{rich(c.title)}</h4>" if c.title else ""
    key = "".join(f'<span><i style="background:{colour}"></i>{rich(name)}</span> ' for name, colour in zip(c.series, c.colours))
    rows = ""
    for r in c.rows:
        unit = f" <span>({esc(r.unit)})</span>" if r.unit else ""
        tick = ""
        if r.target is not None:
            tick = f'<span class="tk"><i style="left:{r.target.percent:.1f}%"></i></span>'
        end = " lower" if c.better == "lower" and r.target is not None else ""
        target = f'<div class="tl{end}">{said}</div>' if (said := said_target(r.target, measure)) else ""
        rows += (f'<div class="cr"><span class="l">{rich(r.label)}{unit}</span> <div><div class="cb">'
                 + (log_axis(r, c.colours) if r.decades else
                    f"{bar(r.ours, c.colours[0])}{bar(r.other, c.colours[1]) if r.other else ''}{tick}")
                 + f"</div>{target}</div></div>")
    key = f'<div class="key">{key}</div>' if legend else ""
    return f'<div class="m">{title}{key}{rows}</div>'


# colour-blind-safe scales: viridis, and ColorBrewer's RdBu from blue to red
PALETTES: dict[Scale, tuple[str, ...]] = {
    "sequential": ("#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"),
    "diverging": ("#2166ac", "#67a9cf", "#d1e5f0", "#f7f7f7", "#fddbc7", "#ef8a62", "#b2182b")}
CELL = (40, 24)                                  # a cell's width and height in the drawing's own units


def shade(palette: tuple[str, ...], at: float) -> tuple[int, int, int]:
    """The colour at `at` (0 to 1) of a palette, between its two nearest stops."""
    where = at * (len(palette) - 1)
    k = min(int(where), len(palette) - 2)
    ends = [tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in palette[k:k + 2]]
    return tuple(round(a + (b - a) * (where - k)) for a, b in zip(*ends))


def render_grid(g: Grid, captioned: bool = True) -> str:
    palette, (w, h) = PALETTES[g.scale], CELL
    rects = []
    for y, row in enumerate(g.cells):
        for x, cell in enumerate(row):
            r, gr, b = shade(palette, cell.at)
            rects.append(f'<rect x="{x * w}" y="{y * h}" width="{w}" height="{h}" fill="#{r:02x}{gr:02x}{b:02x}"/>')
            if cell.text:
                ink = "#000" if 0.299 * r + 0.587 * gr + 0.114 * b > 140 else "#fff"
                rects.append(f'<text x="{x * w + w // 2}" y="{y * h + h // 2}" fill="{ink}" font-size="10" '
                             f'text-anchor="middle" dominant-baseline="central">{html.escape(cell.text)}</text>')
    title = f"<h4>{rich(g.title)}</h4>" if g.title else ""
    drawing = (f'<svg class="hm" viewBox="0 0 {len(g.cells[0]) * w} {len(g.cells) * h}" role="img" '
               f'aria-label="{html.escape(g.alt)}">{"".join(rects)}</svg>')
    unit = f" <span>{rich(g.unit)}</span>" if g.unit else ""
    legend = (f'<div class="lg"><span>{esc(g.low)}</span> <i style="background:linear-gradient(90deg,{",".join(palette)})">'
              f'</i> <span>{esc(g.high)}</span>{unit}</div>')
    axes = []
    for label, ends, arrow in ((g.ylabel, g.down, "&#8595;"), (g.xlabel, g.across, "&#8594;")):
        said = f"<span>{' &#8211; '.join(map(esc, ends))}</span>" if ends else ""
        if label or said:
            axes.append(" ".join(x for x in (rich(label), said, arrow) if x))
    axes = f'<div class="ax">{" &#183; ".join(axes)}</div>' if axes else ""
    caption = f'<p class="s">{esc(g.alt)}</p>' if captioned else ""
    return f'<div class="m">{title}{axes}{drawing}{legend}{caption}</div>'


def normal(text: str) -> str:
    """A text as compared for showing it once: case, spaces, emphasis marks and a final stop aside."""
    return " ".join(bare(text).replace("*", "").split()).casefold().rstrip(".")


def render_blocks(blocks: tuple[Block, ...], measure: bool, said: set[str], keyed: set | None = None) -> str:
    """The elements of a section; `measure` says it is a measure's, `said` holds the texts it already shows (so a
    map's caption is not said twice) and `keyed` the compare legends it has already shown."""
    said = said | {normal(p) for b in blocks if isinstance(b, Text) for p in b.paragraphs}
    out, pair = [], []
    keyed = set() if keyed is None else keyed

    def close_pair() -> None:
        if pair:
            out.append('<div class="pair">' + "".join(pair) + "</div>")
            pair.clear()

    for b in blocks:
        if isinstance(b, Picture) and b.half:
            pair.append(f"<div><b>{rich(b.caption)}</b>{img(b.image)}</div>")
            continue
        close_pair()
        match b:
            case Text():
                out += [paragraph(p, b.style) for p in b.paragraphs]
            case Bars():
                out.append(render_bars(b, measure))
            case Compare():
                out.append(render_compare(b, (b.series, b.colours) not in keyed, measure))
                keyed.add((b.series, b.colours))
            case Grid():
                out.append(render_grid(b, normal(b.alt) not in said | {normal(b.title)}))
            case Table():
                out.append("<table><tr>" + " ".join(f"<th>{rich(h)}</th>" for h in b.head) + "</tr>" + "".join(
                    "<tr>" + " ".join(f"<td>{rich(c)}</td>" for c in r) + "</tr>" for r in b.rows) + "</table>")
            case Picture():
                size = f' style="width:100%;max-width:{b.width}px"' if b.width else ""
                out.append(f'{img(b.image, size)}<p class="s">{rich(b.caption)}</p>')
            case Fold():
                out.append(f"<details><summary>{rich(b.summary)}</summary>{render_blocks(b.body, measure, said, set(keyed))}</details>")
            case Flow():
                items = []
                for n, step in enumerate(b.steps):
                    cls = "in" if n == 0 else "out" if n == len(b.steps) - 1 else "st"
                    thumbs = "".join(f"<div>{img(i)}{rich(i.label)}</div>" for i in step.images)
                    thumbs = f'<div class="th">{thumbs}</div>' if thumbs else ""
                    label = step.text                # not `said`: a fold after this flow reads that set
                    if cls == "st":                  # numbered here: a typed number is refused
                        bold = "**" if label.startswith("**") else ""
                        label = f"{bold}{n}. {label[len(bold):]}"
                    text = f"<div>{rich(label)}</div>" if thumbs or cls != "st" else rich(label)
                    items.append(f'<li class="{cls}">{text}{thumbs}</li>')
                out.append(f'<ol class="flow{" row" if b.row else ""}">' + "".join(items) + "</ol>")
    close_pair()
    return "\n".join(out)


def render_section(s: Section, number: int | None) -> str:
    """One section as a card, a fold or the callout, with its date line and marker."""
    badge = ("Wording not yet confirmed by the project's owner" if s.marks == ("not confirmed yet",)
             else f"check the wording: {', '.join(s.marks)}")
    mark = f'<span class="check">{html.escape(badge, quote=False)}</span>' if s.marks else ""
    dated = f"results saved {s.date}" if s.date else ""
    if s.objective_uncommitted and UNCOMMITTED not in s.date:
        dated = f"{dated} {UNCOMMITTED}".strip()
    note = rich(s.note)
    note = note[:1].upper() + note[1:]
    if dated:                                  # the tool's own words: not counted against the cap
        dated = dated if note else dated[0].upper() + dated[1:]
        dated = f'<span class="{TOOL}">{html.escape(dated)}</span>'
    line = "; ".join(x for x in (note, dated) if x)
    line = f'<p class="d">{line}</p>' if line else ""
    if s.date and s.sources:
        line += f'<p class="d"><span class="{TOOL}">From {html.escape(", ".join(s.sources))}</span></p>'
    body = render_blocks(s.body, s.kind == "measure", {normal(s.title), normal(s.note)})
    if s.place == "gap":
        return f'<div class="gap">{mark}{line}{body}</div>'
    if s.place == "fold":
        return f"<details><summary>{esc(s.title)} {mark}</summary>{line}{body}</details>"
    return f"<section><h2>{number}. {esc(s.title)}</h2>{mark}{line}\n{body}</section>"


INLINE = ("a", "b", "i", "span", "sub", "sup")          # tags that do not end a word
TOOL = "tool"                                           # the class of a line the tool adds by itself
UNCOUNTED = ("check", TOOL)                             # spans whose words are not the writer's


class Visible(HTMLParser):
    """The text a reader sees before any tap: no style, script, title or picture, of a closed fold only its summary."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.unseen = 0          # open style, script, title, svg elements and the tool's own spans
        self.folds = 0           # open <details>
        self.summary = False
        self.spans: list[bool] = []

    def handle_starttag(self, tag, attrs):
        if tag == "span":
            added = dict(attrs).get("class") in UNCOUNTED
            self.spans.append(added)
            self.unseen += added
        self.unseen += tag in ("style", "script", "title", "svg")
        self.folds += tag == "details"
        self.summary = self.summary or (tag == "summary" and self.folds == 1)
        if tag not in INLINE:
            self.out.append(" ")

    def handle_endtag(self, tag):
        if tag == "span":
            self.unseen -= self.spans.pop()
            self.out.append(" ")             # two spans side by side are two cells
        self.unseen -= tag in ("style", "script", "title", "svg")
        self.folds -= tag == "details"
        self.summary = self.summary and tag != "summary"
        if tag not in INLINE:
            self.out.append(" ")

    def handle_data(self, data):
        if not self.unseen and (not self.folds or self.summary):
            self.out.append(data)


def visible_words(page: str) -> int:
    """The words of a page or a part of it that show before any tap."""
    reader = Visible()
    reader.feed(page)
    reader.close()
    return count_words("".join(reader.out))


def picture_words(blocks: tuple[Block, ...]) -> int:
    """The words drawn as text in the pictures of a section that show before any tap."""
    total = 0
    for b in blocks:
        if isinstance(b, Picture):
            total += b.image.words
        elif isinstance(b, Flow):
            total += sum(i.words for step in b.steps for i in step.images)
    return total


def word_counts(model: Model) -> tuple[tuple[str, int], ...]:
    """(part, visible words) for the headline and each section; their sum is the page's."""
    parts = [("headline", visible_words(headline(model)))]
    numbers = numbering(model)
    parts += [(s.id, visible_words(render_section(s, numbers.get(s.id)))
               + (0 if s.place == "fold" else picture_words(s.body))) for s in model.sections]
    return tuple(parts)


def numbering(model: Model) -> dict[str, int]:
    """The number of each open section: left column first."""
    ordered = [s for place in ("left", "right") for s in model.sections if s.place == place]
    return {s.id: n for n, s in enumerate(ordered, 1)}


def headline(model: Model) -> str:
    lead = f"<div>{rich(model.lead)}</div>" if model.lead else ""
    return f"<header><h1>{html.escape(model.title)}</h1>{lead}</header>"


def render_html(model: Model) -> str:
    """The approved page: headline, open sections in one or two columns, then the callout and folds."""
    columns = {p: [s for s in model.sections if s.place == p] for p in ("left", "right", "gap", "fold")}
    numbers = numbering(model)
    cards = {place: [render_section(s, numbers[s.id]) for s in columns[place]] for place in ("left", "right")}
    left, right = ("\n".join(cards[p]) for p in ("left", "right"))
    top = f'<div class="grid"><div>\n{left}\n</div><div>\n{right}\n</div></div>' if right else left
    wide = "\n".join(render_section(s, None) for p in ("gap", "fold") for s in columns[p])
    title = html.escape(model.title)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1">\n<title>{title}</title><style>{CSS}</style></head><body><main>\n'
            f"{headline(model)}\n{top}\n"
            + (f'<div class="wide">\n{wide}\n</div>' if wide else "")
            + f'<p class="d"><span class="{TOOL}">Full list of sources: <a href="{Path(SOURCES).name}">{SOURCES}</a></span></p>'
            "</main></body></html>\n")


def one_line(text: str) -> str:
    return " ".join(text.split())


def typed_lines(typed: tuple[Value, ...], terms: tuple[str, ...]) -> list[str]:
    """What `check` and `build` print about the values typed by hand."""
    values = [f"  {v.name} = {one_line(bare(v.text))} ({one_line(v.origin)})" for v in typed]
    return [f"typed by hand: {len(typed)}"] + values + [f"  term: {t}" for t in terms]


# what sources.md calls each kind of value, so that a development result is not read as a number a paper prints
KINDS: dict[Form, str] = {"fact": "paper fact", "file": "result-file row", "objective": "from the Objective",
                          "cite": "cited (typed by hand)", "date": "date"}


def render_sources(model: Model) -> str:
    """Where each value comes from, kept out of the page."""
    cell = lambda text: one_line(text).replace("|", "\\|")
    out = [f"# Sources of the overview: {model.title}", "", f"## Typed by hand: {len(model.typed)}", "",
           "| name | value | kind | cite |", "|---|---|---|---|"]
    out += [f"| {v.name} | {cell(v.text)} | {KINDS[v.form]} | {cell(v.origin)} |" for v in model.typed] + [""]
    out += [f"- term `{t}`" for t in model.terms] + ([""] if model.terms else [])
    out += [f"## From the Objective: {len(model.quoted)}", ""] + [f"- `{v.name}` = {v.text}" for v in model.quoted] + [""]
    for s in model.sections:
        out += [f"## {s.id}: {bare(s.title)}", ""]
        for name in s.cited:
            v = model.values[name]
            parts = [f"`{name}` = {bare(v.text)}", KINDS[v.form], v.origin]
            if v.code:
                parts.append("computed by " + model.refs[v.code])
            if v.files:
                parts.append("from " + ", ".join(model.refs[f] for f in v.files))
            out.append("- " + "; ".join(parts))
        out += [f"- {p}" for p in s.pictures]
        out.append("")
    out += ["## Measures of the Objective", ""] + [f"- {line.source_line()}" for line in model.coverage]
    return "\n".join(out) + "\n"
