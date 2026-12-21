#!/usr/bin/env python3
"""Generate the artwork for the GitHub profile README.

    python tools/build.py           write assets/
    python tools/build.py --check   confirm assets/ and README.md are current

Every piece is drawn twice, at the size GitHub shows it: WIDE for the desktop
column and TALL for phones and tablets, where the README is 290 to 620 px across.
README.md picks one with <picture>. Text is drawn as glyph outlines (see ttf.py)
because GitHub shows README images through <img>, where SVG files cannot load
fonts. Animations are CSS only and stop for readers who ask for reduced motion;
the still state of every file is a complete picture.

Fonts: Barlow and Barlow Semi Condensed (SIL OFL 1.1, tools/fonts). Icons are
adapted from Lucide (ISC License). The starship is tools/model/ship.py.
"""

from __future__ import annotations

import base64
import json
import random
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from ttf import Font

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
TOOLS = ROOT / "tools"

# Drawing width, and its scale in GitHub's column on a 1280 px desktop and a 375 px phone.
WIDE, TALL = 846, 400
SCALE = {WIDE: 831 / 846, TALL: 294 / 400}
MIN_PX = 10.8  # no lettering may land smaller than this on screen

NAVY, MIDNIGHT, DEEP, CORE, SKY = "#0B153B", "#112262", "#1A3FC4", "#2472EC", "#3FB6F6"
INK, INK2, WHITE, SPACE = "#BDE4FF", "#87D1FF", "#FFFFFF", "#040A20"

FONT_FILES = {
    "display": "BarlowSemiCondensed-Bold.ttf", "label": "BarlowSemiCondensed-SemiBold.ttf",
    "body": "Barlow-Regular.ttf", "medium": "Barlow-Medium.ttf", "semibold": "Barlow-SemiBold.ttf",
}
_FONTS: dict[str, Font] = {}

ICONS = {
    "globe": '<circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
    "hexagon": '<path d="M12 3 20 7.5v9L12 21l-8-4.5v-9z"/><path d="m8.5 13.5 3.5-3 3.5 3"/>',
    "crosshair": '<circle cx="12" cy="12" r="10"/><path d="M22 12h-4M6 12H2M12 6V2M12 22v-4"/>',
    "wave": '<path d="M3 10v4M7.5 6v12M12 3v18M16.5 8v8M21 11v2"/>',
    "x": '<path d="M4 4l16 16M20 4 4 20"/>',
    "video": '<rect x="2" y="5" width="20" height="14" rx="4"/><path d="m10 9 5 3-5 3z"/>',
    "download": '<path d="M12 3v12M7 10l5 5 5-5M4 20h16"/>',
    "play": '<path d="M7 4v16l13-8z"/>',
    "code": '<path d="m8 7-5 5 5 5M16 7l5 5-5 5"/>',
    "arrow": '<path d="M4 12h16M13 5l7 7-7 7"/>',
    "rocket": '<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/><path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>',
    "layout": '<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
    "cpu": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2"/>',
    "ruler": '<path d="M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.41 2.41 0 0 1 0-3.4l2.6-2.6a2.41 2.41 0 0 1 3.4 0Z"/><path d="m14.5 12.5 2-2M11.5 9.5l2-2M8.5 6.5l2-2M17.5 15.5l2-2"/>',
}


def font(key: str) -> Font:
    if key not in _FONTS:
        _FONTS[key] = Font(str(TOOLS / "fonts" / FONT_FILES[key]))
    return _FONTS[key]


def n(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def wrap(text: str, key: str, size: float, width: float) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and font(key).width(trial, size) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line] if line else lines


def data_uri(name: str) -> str:
    data = (TOOLS / "images" / name).read_bytes()
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError(f"{name} is not a WebP image")
    return "data:image/webp;base64," + base64.b64encode(data).decode()


class Doc:
    """One SVG file. Text that is too small, too wide or outside the sheet stops the build."""

    def __init__(self, w: int, h: int, title: str, scale: float | None = None):
        self.w, self.h, self.title = w, h, title
        self.scale = SCALE[w] if scale is None else scale
        self.defs: list[str] = []
        self.css: list[str] = []
        self.body: list[str] = []
        self.glyphs: dict[str, str] = {}
        self._n = 0
        self.framed = True

    def uid(self, prefix: str) -> str:
        self._n += 1
        return f"{prefix}{self._n}"

    def add(self, *parts: str) -> None:
        self.body.extend(parts)

    def text_svg(self, s: str, x: float, y: float, size: float, key: str = "body", fill: str = WHITE,
                 anchor: str = "start", tracking: float = 0.0, opacity: float | None = None,
                 max_width: float | None = None) -> tuple[str, float]:
        f = font(key)
        if size * self.scale < MIN_PX:
            raise ValueError(f"{s!r} would show at {size * self.scale:.1f} px, under {MIN_PX}")
        glyphs, width = f.layout(s, size, tracking)
        if max_width is not None and width > max_width:
            raise ValueError(f"{s!r} is {width:.0f} wide, over {max_width:.0f}")
        x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
        if x < 0 or x + width > self.w or y - size * .75 < 0 or y > self.h:
            raise ValueError(f"{s!r} runs outside the {self.w} x {self.h} sheet")
        sc, uses = size / f.upem, []
        for g, gx in glyphs:
            if f.contours(g):
                gid = f"{key[0]}{g}"
                self.glyphs.setdefault(gid, f.glyph_path(g))
                uses.append(f'<use href="#{gid}" x="{round(gx / sc)}"/>')
        op = "" if opacity is None else f' fill-opacity="{n(opacity)}"'
        return (f'<g transform="translate({n(x)} {n(y)}) scale({sc:.6g} {-sc:.6g})" fill="{fill}"{op}>'
                f'{"".join(uses)}</g>'), width

    def text(self, *args, **kwargs) -> float:
        svg, width = self.text_svg(*args, **kwargs)
        self.add(svg)
        return width

    def para(self, s: str, x: float, y: float, size: float, width: float, lead: float, **kw) -> float:
        for line in wrap(s, kw.get("key", "body"), size, width):
            self.text(line, x, y, size, max_width=width, **kw)
            y += lead
        return y

    def icon(self, name: str, cx: float, cy: float, size: float, stroke: str = SKY, width: float = 2) -> None:
        s = size / 24
        self.add(f'<g transform="translate({n(cx - 12 * s)} {n(cy - 12 * s)}) scale({s:.4g})" fill="none" '
                 f'stroke="{stroke}" stroke-width="{n(width)}" stroke-linecap="round" '
                 f'stroke-linejoin="round">{ICONS[name]}</g>')

    def gradient(self, stops: list[tuple[float, str, float]], x2: float = 1, y2: float = 0) -> str:
        gid = self.uid("g")
        self.defs.append(f'<linearGradient id="{gid}" x2="{n(x2)}" y2="{n(y2)}">' + "".join(
            f'<stop offset="{n(o)}" stop-color="{c}" stop-opacity="{n(a)}"/>' for o, c, a in stops) + "</linearGradient>")
        return f"url(#{gid})"

    def blueprint(self, grid: int = 20) -> None:
        """The cyanotype ground."""
        pool, pat = self.uid("p"), self.uid("g")
        self.defs += [
            f'<radialGradient id="{pool}" cx=".75" cy="0" r="1.1"><stop offset="0" stop-color="{DEEP}"/>'
            f'<stop offset=".6" stop-color="{MIDNIGHT}"/><stop offset="1" stop-color="{NAVY}"/></radialGradient>',
            f'<pattern id="{pat}" width="{grid}" height="{grid}" patternUnits="userSpaceOnUse">'
            f'<path d="M{grid} 0H0V{grid}" fill="none" stroke="{INK}" stroke-opacity=".09"/></pattern>']
        self.add(f'<rect width="{self.w}" height="{self.h}" fill="url(#{pool})"/>'
                 f'<rect width="{self.w}" height="{self.h}" fill="url(#{pat})"/>')

    def render(self) -> str:
        glyphs = "".join(f'<path id="{k}" d="{v}"/>' for k, v in self.glyphs.items())
        css = "".join(dict.fromkeys(self.css))
        style = f"<style>{css}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>" if css else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" '
            f'height="{self.h}" role="img"><title>{escape(self.title)}</title>'
            "<!-- Generated by tools/build.py. Lettering: Barlow outlines (SIL OFL 1.1). "
            "Icons adapted from Lucide (ISC License). -->"
            f'{style}<defs><clipPath id="sheet"><rect width="{self.w}" height="{self.h}" rx="10"/></clipPath>'
            f'{"".join(self.defs)}{glyphs}</defs><g clip-path="url(#sheet)">{"".join(self.body)}</g>'
            + (f'<rect x=".5" y=".5" width="{self.w - 1}" height="{self.h - 1}" rx="9.5" fill="none" '
               f'stroke="{INK}" stroke-opacity=".22"/>' if self.framed else "") + "</svg>\n")


def keyframes(name: str, total: float, stops: list[tuple[float, str]], timing: str = "linear") -> str:
    """CSS for `.name`, from (seconds, declarations) stops over one looping timeline."""
    body = "".join(f"{n(t / total * 100)}%{{{decl}}}" for t, decl in stops)
    return f".{name}{{animation:{name} {n(total)}s {timing} infinite}}@keyframes {name}{{{body}}}"


# ----------------------------------------------------------------------- hero

# The first four are built and turn from drawing to ship. The last one is still private work.
IDEAS = [
    ("a 1997 war game could field 20,000 units?", True),
    ("the robots of 1994 could fight in HD?", True),
    ("Quake 4 remembered your settings?", True),
    ("AI songs could sound mastered at home?", True),
    ("old PCs could borrow a newer one’s AI?", False),
]
SLOT = 6.4


def chip(doc: Doc, label: str, right: float, y: float, size: float, built: bool) -> str:
    w = font("label").width(label, size, 1.4) + 22
    x, h = right - w, size + 12
    fill, ink, edge = (SKY, NAVY, SKY) if built else (NAVY, INK, INK2)
    svg, _ = doc.text_svg(label, x + 11, y + h / 2 + size * .35, size, "label", ink, tracking=1.4)
    dash = "" if built else ' stroke-dasharray="4 3"'
    return (f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}" rx="{n(h / 2)}" fill="{fill}" '
            f'fill-opacity="{1 if built else .7}" stroke="{edge}"{dash}/>{svg}')


def hero(w: int) -> Doc:
    wide = w == WIDE
    h, image = (202, "hero-wide.webp") if wide else (320, "hero-tall.webp")
    sx, sy, sw = (400, -26, 505) if wide else (40, 78.33, 376.67)  # where the render sits, as drawn into the scene
    doc = Doc(w, h, "Jared Woodruff. Wouldn’t it be cool if…")
    total = SLOT * len(IDEAS)

    # The idea: a blueprint of the ship that draws itself.
    doc.blueprint()
    lines = json.loads((TOOLS / "images" / "ship-lines.json").read_text(encoding="utf-8"))
    draw = []
    for i in range(len(IDEAS)):
        draw += [(i * SLOT, "stroke-dashoffset:1"), (i * SLOT + 2, "stroke-dashoffset:0"),
                 ((i + 1) * SLOT - .01, "stroke-dashoffset:0")]
    doc.css.append(keyframes("draw", total, draw))
    for kind, op, width in (("detail", .5, .6), ("silhouette", .95, .9)):
        d = "".join(f"M{n(sx + a * sw / 1e4)} {n(sy + b * sw / 2e4)}L{n(sx + c * sw / 1e4)} {n(sy + e * sw / 2e4)}"
                    for a, b, c, e in lines[kind])
        doc.add(f'<path class="draw" d="{d}" pathLength="1" stroke-dasharray="1" fill="none" stroke="{INK}" '
                f'stroke-opacity="{op}" stroke-width="{width}" stroke-linecap="round"/>')
    right, cy, cs = (832, 12, 11.5) if wide else (386, 112, 15)
    doc.add(chip(doc, "IDEA", right, cy, cs, False))

    # The real thing: the same ship, rendered, wiped in from the left.
    # `hold` keeps a value until the next stop, so nothing slides back across the sheet between ideas.
    hold = ";animation-timing-function:step-end"
    away, off = f"transform:translateX(-{w}px)", "transform:translateX(-20px)"
    # The bar rides the edge of the wipe, then runs on past the sheet so its glow never rests on the rim.
    edge, gone = f"transform:translateX({w}px)", f"transform:translateX({w + 44}px)" + hold
    wipe, bar = [], []
    for i, (_, built) in enumerate(IDEAS):
        t = i * SLOT
        wipe.append((t, away + hold))
        bar.append((t, off + hold))
        if built:
            wipe += [(t + 2.3, away), (t + 3.2, "transform:none" + hold), (t + 5.7, "transform:none"),
                     (t + 6.35, edge + hold)]
            bar += [(t + 2.3, "transform:none"), (t + 3.2, edge), (t + 3.24, gone),
                    (t + 5.7, "transform:none"), (t + 6.35, edge), (t + 6.39, gone)]
    wipe.append((total, away))
    bar.append((total, off))
    doc.css += [keyframes("wipe", total, wipe), keyframes("bar", total, bar)]
    doc.defs.append(f'<clipPath id="built"><rect class="wipe" width="{w}" height="{h}"/></clipPath>')
    if wide:
        shade = f'<rect width="{w}" height="{h}" fill="{doc.gradient([(.1, SPACE, .82), (.56, SPACE, 0)])}"/>'
    else:
        shade = f'<rect y="200" width="{w}" height="120" fill="{doc.gradient([(0, SPACE, 0), (.45, SPACE, .8)], 0, 1)}"/>'
    doc.add(f'<g clip-path="url(#built)"><image href="{data_uri(image)}" width="{w}" height="{h}" '
            f'preserveAspectRatio="none"/>{shade}{chip(doc, "BUILT", right, cy, cs, True)}</g>')
    glow = doc.gradient([(0, SKY, 0), (.8, SKY, .45), (.9, WHITE, 1), (1, SKY, 0)])
    doc.add(f'<rect class="bar" x="-40" width="44" height="{h}" fill="{glow}" transform="translate(-20)"/>')

    x = 26 if wide else 18
    if wide:
        doc.text("Jared Woodruff", x - 2, 65, 58, "display", tracking=-.4)
        doc.text("AI engineer · developer · cloud architect · sci-fi nerd", x, 92, 15.5, "medium", INK)
        qy, qs, iy, size = 142, 22, 170, 21
    else:
        doc.text("Jared Woodruff", x - 1, 52, 50, "display", tracking=-.3)
        doc.text("AI engineer · developer", x, 80, 18, "medium", INK)
        doc.text("cloud architect · sci-fi nerd", x, 102, 18, "medium", INK)
        qy, qs, iy, size = 272, 21, 299, 19.5
    doc.text("Wouldn’t it be cool if…", x, qy, qs, "display", SKY)

    # Each ending types itself, one letter at a time, at its true letter widths.
    f = font("semibold")
    for i, (idea, _) in enumerate(IDEAS):
        svg, tw = doc.text_svg(idea, x, iy, size, "semibold", max_width=w - 2 * x)
        t0 = i * SLOT
        stops = [(0, f"transform:translateX(-{n(tw)}px)")] if i else []
        for k in range(len(idea) + 1):
            stops.append((t0 + .2 + k * .042 if k else t0, f"transform:translateX({n(f.width(idea[:k], size) - tw)}px)"))
        show = [(t0, "opacity:1"), (t0 + SLOT, "opacity:0")]
        if i:
            show.insert(0, (0, "opacity:0"))
        doc.css += [keyframes(f"t{i}", total, stops, "step-end"), keyframes(f"s{i}", total, show, "step-end")]
        doc.defs.append(f'<clipPath id="c{i}"><rect class="t{i}" x="{x - 1}" y="{n(iy - size)}" width="{n(tw + 1)}" '
                        f'height="{n(size * 1.4)}"/></clipPath>')
        doc.add(f'<g class="s{i}"{"" if i == 0 else " opacity=" + chr(34) + "0" + chr(34)}>'
                f'<g clip-path="url(#c{i})">{svg}</g><g class="t{i}"><rect class="blink" x="{n(x + tw + 4)}" '
                f'y="{n(iy - size * .78)}" width="{n(size * .45)}" height="{n(size * .95)}" fill="{SKY}"/></g></g>')
    doc.css.append(".blink{animation:blink 1.1s step-end infinite}@keyframes blink{50%{opacity:0}}")
    return doc


# ------------------------------------------------------------ section banner

def section(w: int, title: str, subtitle: str) -> Doc:
    wide = w == WIDE
    doc = Doc(w, 62 if wide else 82, f"{title}: {subtitle}")
    doc.blueprint()
    doc.css.append(keyframes("scan", 9, [(0, "transform:none"), (5, f"transform:translateX({w + 300}px)"),
                                         (9, f"transform:translateX({w + 300}px)")], "ease-in-out"))
    doc.add(f'<rect class="scan" x="-260" width="220" height="{doc.h}" '
            f'fill="{doc.gradient([(0, SKY, 0), (.9, SKY, .3), (1, SKY, 0)])}"/>'
            f'<rect width="5" height="{doc.h}" fill="{SKY}"/>')
    if wide:
        tw = doc.text(title, 26, 41, 31, "display", tracking=-.2)
        doc.text(subtitle, 824, 38, 16, "medium", INK, "end", max_width=824 - 26 - tw - 40)
    else:
        doc.text(title, 22, 38, 30, "display", max_width=360)
        doc.text(subtitle, 22, 64, 17, "medium", INK, max_width=360)
    return doc


# ---------------------------------------------------------- featured project

def before_after(doc: Doc, x: float, y: float, w: float, h: float, before: str, after: str,
                 labels: tuple[str, str], span: tuple[float, float], seconds: float) -> None:
    """Two views of one thing with a handle that sweeps between them. `span` limits the sweep."""
    lo, hi = (x + w * s for s in span)
    rest = lo + (hi - lo) * .45
    stops = [(0, lo), (.12, lo), (.45, hi), (.6, hi), (.93, lo), (1, lo)]
    doc.css.append(keyframes("ba", seconds, [(t * seconds, f"transform:translateX({n(v)}px)") for t, v in stops], "ease-in-out"))
    doc.defs.append(f'<clipPath id="after"><rect class="ba" transform="translate({n(rest)})" y="{n(y)}" '
                    f'width="{n(w)}" height="{n(h)}"/></clipPath>'
                    f'<clipPath id="art"><rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}"/></clipPath>')
    size = 11.5 if doc.w == WIDE else 15
    left, lw = doc.text_svg(labels[0], 0, size, size, "label", INK, tracking=1.2)
    right, rw = doc.text_svg(labels[1], 0, size, size, "label", NAVY, tracking=1.2)
    ph, ty = size + 11, y + (h - size - 24 if doc.w == WIDE else 14)
    doc.add(f'<g clip-path="url(#art)">{before}<g clip-path="url(#after)">{after}</g>'
            f'<g class="ba" transform="translate({n(rest)})"><path d="M0 {n(y)}V{n(y + h)}" stroke="{WHITE}" stroke-width="2"/>'
            f'<circle cy="{n(y + h * .42)}" r="13" fill="{NAVY}" stroke="{WHITE}" stroke-width="2"/>'
            f'<path d="m-3 {n(y + h * .42 - 4)}-4 4 4 4M3 {n(y + h * .42 - 4)}l4 4-4 4" fill="none" stroke="{WHITE}" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<g transform="translate({n(-lw - 30)} {n(ty)})"><rect width="{n(lw + 18)}" height="{n(ph)}" rx="4" fill="{NAVY}" '
            f'fill-opacity=".88"/><g transform="translate(9 {n(5.5 - size * .15)})">{left}</g></g>'
            f'<g transform="translate(12 {n(ty)})"><rect width="{n(rw + 18)}" height="{n(ph)}" rx="4" fill="{SKY}"/>'
            f'<g transform="translate(9 {n(5.5 - size * .15)})">{right}</g></g></g></g>')


def waveform(x: float, y: float, w: float, h: float, mastered: bool) -> str:
    """A track before and after mastering: the same song, quiet and uneven, then full and level."""
    rnd, bars, mid = random.Random(4), [], y + h * .42
    step = 6
    for i in range(int(w / step) + 1):
        t = i * step / w
        song = .32 + .3 * (.18 < t < .46 or .62 < t < .9) + .14 * rnd.random() + .16 * (i % 8 == 0)
        a = h * .5 * (min(.74, .6 + .16 * song) if mastered else song * .42)
        bars.append(f"M{n(x + i * step + 3)} {n(mid - a)}v{n(2 * a)}")
    ground, ink = ("#0C0D10", "#FF4D00") if mastered else ("#17191E", "#767C88")
    grid = "".join(f"M{n(x + w * k / 8)} {n(y)}v{n(h)}" for k in range(1, 8))
    return (f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}" fill="{ground}"/>'
            f'<path d="{grid}M{n(x)} {n(mid)}h{n(w)}" stroke="#FFF" stroke-opacity=".08"/>'
            f'<path d="{"".join(bars)}" stroke="{ink}" stroke-width="3.4" stroke-linecap="round"/>')


def plate(w: int, p: dict) -> Doc:
    wide = w == WIDE
    aw, ah = (450, 270) if wide else (400, 240)
    h = ah
    if not wide:  # as tall as its own words need
        h = round(268 + 27.3 + 24.18 * len(wrap(p["question"], "medium", 19.5, 356)) + 29.6 + 31.25
                  + 25 * len(wrap(p["desc"], "body", 18, 356)) + 32)
    doc = Doc(w, h, f'{p["name"]}: {p["question"]}')
    left = p["side"] == "left" or not wide
    ax = 0 if left else w - aw
    doc.add(f'<rect width="{w}" height="{doc.h}" fill="{NAVY}"/>')
    if "image" in p:
        before, after = (f'<image href="{data_uri(p["image"] + s + ".webp")}" x="{ax}" y="0" width="{aw}" height="{ah}" '
                         'preserveAspectRatio="none"/>' for s in ("-before", "-after"))
    else:
        before, after = waveform(ax, 0, aw, ah, False), waveform(ax, 0, aw, ah, True)
    span = (.2, .8) if not wide else ((.2, .68) if left else (.32, .8))
    before_after(doc, ax, 0, aw, ah, before, after, p["labels"], span, p["seconds"])

    # The art runs into the sheet, and the words sit on the clear side.
    if wide:
        stops = [(0, NAVY, 0), (1, NAVY, 1)] if left else [(0, NAVY, 1), (1, NAVY, 0)]
        gx = ax + aw - 110 if left else ax
        doc.add(f'<rect x="{gx - (0 if left else 1)}" width="111" height="{h}" fill="{doc.gradient(stops)}"/>')
        tx, tw = (474, 346) if left else (26, 346)
        y, sizes = 38, (13.5, 17, 36, 15, 21, 12.5)
    else:
        doc.add(f'<rect y="{ah - 50}" width="{w}" height="51" fill="{doc.gradient([(0, NAVY, 0), (1, NAVY, 1)], 0, 1)}"/>')
        tx, tw, y, sizes = 22, 356, 268, (16, 19.5, 40, 18, 25, 15.5)
    eyebrow, qs, ns, bs, lead, fs = sizes
    doc.text("Wouldn’t it be cool if…", tx, y, eyebrow, "semibold", SKY)
    y = doc.para(p["question"], tx, y + qs * 1.4, qs, tw, qs * 1.24, key="medium", fill=INK)
    y += ns * .74
    doc.text(p["name"], tx - 1, y, ns, "display", max_width=tw, tracking=-.2)
    y = doc.para(p["desc"], tx, y + lead * 1.25, bs, tw, lead, fill=WHITE, opacity=.9)
    foot = doc.h - (22 if wide else 24)
    if y - lead + 8 > foot - fs:
        raise ValueError(f'{p["name"]}: the description runs into the footer line')
    doc.text(p["facts"], tx, foot, fs, "label", INK2, tracking=.3, max_width=tw)
    return doc


# ------------------------------------------------------------------ workshop

def workshop(w: int, groups: list[dict]) -> Doc:
    """Private work, by direction and never by name. It stays a drawing: none of it is public yet."""
    wide = w == WIDE
    cols, pad, gap, ip = (2, 16, 14, 20) if wide else (1, 12, 12, 18)
    cw = (w - 2 * pad - (cols - 1) * gap) / cols
    tw = cw - 2 * ip
    ts, as_, bs, lead, fs = (25, 15.5, 14.5, 20.5, 12) if wide else (27, 17.2, 17, 24, 15.5)
    lines = max(len(wrap(g["blurb"], "body", bs, tw)) for g in groups)
    ch = 86 + lead * lines + 34
    rows = -(-len(groups) // cols)
    doc = Doc(w, round(2 * pad + rows * ch + (rows - 1) * gap), "On the drawing board")
    doc.blueprint()
    doc.css.append(".march{animation:march 1.6s linear infinite}@keyframes march{to{stroke-dashoffset:-12}}")
    for i, g in enumerate(groups):
        x, y = pad + (i % cols) * (cw + gap), pad + (i // cols) * (ch + gap)
        doc.add(f'<rect class="march" x="{n(x)}" y="{n(y)}" width="{n(cw)}" height="{n(ch)}" rx="8" fill="{NAVY}" '
                f'fill-opacity=".62" stroke="{INK2}" stroke-opacity=".75" stroke-dasharray="7 5"/>')
        doc.icon(g["icon"], x + ip + 13, y + 33, 26, SKY, 1.8)
        doc.text(g["title"], x + ip + 40, y + 42, ts, "display", max_width=tw - 40)
        doc.text(g["aim"], x + ip, y + 70, as_, "semibold", INK2, max_width=tw)
        doc.para(g["blurb"], x + ip, y + 70 + lead + 3, bs, tw, lead, opacity=.88)
        doc.text(g["stack"], x + ip, y + ch - 16, fs, "label", INK2, tracking=.3, max_width=tw)
    return doc


# ------------------------------------------------------------------- loadout

def loadout(w: int, slots: list[tuple], extras: list[tuple[str, str]]) -> Doc:
    wide = w == WIDE
    cols, pad, gap = (3, 16, 12) if wide else (1, 12, 10)
    cw = (w - 2 * pad - (cols - 1) * gap) / cols
    ch = 120 if wide else 116
    es, elead = (13.5, 20) if wide else (16.5, 23)
    ew = w - 2 * pad - (110 if wide else 0)
    blocks = [(label, wrap(items, "medium", es, ew)) for label, items in extras]
    rows = -(-len(slots) // cols)
    top = 2 * pad + rows * ch + (rows - 1) * gap
    extra_h = sum(len(b) * elead + (8 if wide else elead + 10) for _, b in blocks)
    doc = Doc(w, round(top + extra_h + 6), "Loadout")
    doc.blueprint()
    for i, (slot, main, note, items) in enumerate(slots):
        x, y = pad + (i % cols) * (cw + gap), pad + (i // cols) * (ch + gap)
        hot = i == 0
        fill = doc.gradient([(0, CORE if hot else MIDNIGHT, .95), (1, DEEP if hot else NAVY, .9)], 1, 1)
        doc.add(f'<rect x="{n(x)}" y="{n(y)}" width="{n(cw)}" height="{ch}" rx="8" fill="{fill}" '
                f'stroke="{SKY if hot else INK2}" stroke-opacity="{.95 if hot else .4}"/>')
        ls = 12 if wide else 15.5
        doc.text(slot, x + 16, y + 25, ls, "label", WHITE if hot else SKY, tracking=1.6)
        doc.text(note, x + cw - 16, y + 25, ls, "label", INK, "end", opacity=.9)
        doc.text(main, x + 15, y + 61, 32, "display", max_width=cw - 30)
        doc.para(items, x + 16, y + 84, 13.5 if wide else 16.5, cw - 32, 18.5 if wide else 21, key="medium", fill=INK)
    y = top + 12
    for label, body in blocks:
        ls = 12 if wide else 15.5
        doc.text(label, pad + 2, y, ls, "label", SKY, tracking=1.6)
        if not wide:
            y += elead
        for line in body:
            doc.text(line, pad + (110 if wide else 2), y, es, "medium", INK)
            y += elead
        y += 8 if wide else 10
    return doc


# ------------------------------------------------------------- footer, buttons

def footer(w: int) -> Doc:
    wide = w == WIDE
    doc = Doc(w, 176 if wide else 236, "Your turn. Wouldn’t it be cool if…")
    doc.add(f'<rect width="{w}" height="{doc.h}" fill="{doc.gradient([(0, SPACE, 1), (1, "#0C2A7A", 1)], 0, 1)}"/>')
    rnd = random.Random(21)
    doc.css.append(".tw{animation:tw 5s ease-in-out infinite}@keyframes tw{50%{opacity:.15}}")
    for i in range(90 if wide else 60):
        cls = f' class="tw" style="animation-delay:-{rnd.uniform(0, 5):.1f}s"' if i % 3 == 0 else ""
        doc.add(f'<circle cx="{n(rnd.uniform(4, w - 4))}" cy="{n(rnd.uniform(4, doc.h - 4))}" '
                f'r="{rnd.choice((.5, .7, 1))}" fill="{INK}" fill-opacity="{rnd.uniform(.25, .8):.2f}"{cls}/>')
    c, fy = w / 2, doc.h - (54 if wide else 68)
    size = 38 if wide else 32
    tw = doc.text("Wouldn’t it be cool if", c - 12, 52, size, "display", anchor="middle", tracking=-.2)
    doc.css.append(".blink{animation:blink 1.1s step-end infinite}@keyframes blink{50%{opacity:0}}")
    doc.add(f'<rect class="blink" x="{n(c - 12 + tw / 2 + 9)}" y="{n(52 - size * .74)}" width="{n(size * .4)}" height="{n(size * .8)}" fill="{SKY}"/>')
    if wide:
        doc.text("Your turn. Finish the sentence and send it to me.", c, 80, 17, "medium", INK, "middle")
    else:
        doc.text("Your turn. Finish the sentence", c, 82, 19, "medium", INK, "middle")
        doc.text("and send it to me.", c, 106, 19, "medium", INK, "middle")
    # The ship flies past with a trail.
    trail = doc.gradient([(0, SKY, 0), (1, SKY, .75)])
    doc.css.append(keyframes("fly", 14, [(0, "transform:translate(-520px,10px)"), (14, f"transform:translate({w + 60}px,-14px)")]))
    doc.add(f'<g class="fly" style="animation-delay:-5s" transform="translate({n(c - 60)} 0)"><path d="M-150 {n(fy + 17)}L8 {n(fy + 13)}V{n(fy + 27)}Z" fill="{trail}"/>'
            f'<image href="{data_uri("ship.webp")}" x="0" y="{n(fy - 8)}" width="112" height="57"/></g>')
    return doc


def button(label: str, icon: str, w: int, primary: bool = False) -> Doc:
    """Shown at its own size, so buttons wrap into rows on a phone and stay easy to tap."""
    doc = Doc(w, 44, label, scale=1)
    doc.framed = False  # 3 px of clear space above and below keeps wrapped rows apart
    fill = doc.gradient([(0, CORE if primary else MIDNIGHT, 1), (1, DEEP if primary else NAVY, 1)], 0, 1)
    doc.add(f'<rect x=".5" y="3.5" width="{w - 1}" height="37" rx="9.5" fill="{fill}" stroke="{INK}" stroke-opacity=".3"/>')
    size = 14
    tw = font("semibold").width(label, size)
    x = (w - tw - 24) / 2
    doc.icon(icon, x + 8, 22, 16, WHITE if primary else SKY, 2.2)
    doc.text(label, x + 24, 27, size, "semibold", max_width=w - 40)
    return doc


# ------------------------------------------------------------------- content

SECTIONS = {
    "about": ("About me", "Writing code since 2002"),
    "featured": ("Wouldn’t it be cool if…", "Four ideas you can run today"),
    "workshop": ("On the drawing board", "Where the private work is heading"),
    "loadout": ("Loadout", "What I build with"),
}

PLATES = {
    "ta-reborn": {
        "name": "TA Reborn", "side": "left", "image": "ta", "labels": ("1997", "REBORN"), "seconds": 9,
        "question": "the war game you grew up with looked the way you remember it?",
        "desc": "Total Annihilation, rebuilt in Rust. Bring your own GOG or Steam copy and fight its battles in "
                "a lit, living 3D world.",
        "facts": "20,000 units  ·  ray tracing  ·  Windows, macOS, Linux"},
    "omf-2097": {
        "name": "OMF 2097 Remastered", "side": "right", "image": "omf", "labels": ("1994", "HD"), "seconds": 8,
        "question": "the robots of 1994 could fight in HD?",
        "desc": "One Must Fall 2097, rebuilt from the ground up. One key flips between the 1994 look and the "
                "remaster, even mid-fight.",
        "facts": "Plays in your browser  ·  Windows, macOS, Linux"},
    "quake-4-reborn": {
        "name": "Quake 4 Reborn", "side": "left", "image": "q4", "labels": ("2005", "FIXED"), "seconds": 10,
        "question": "Quake 4 remembered your settings?",
        "desc": "A launcher that locks your settings in and fixes the 2005 bugs that shrink textures and reset "
                "your resolution.",
        "facts": "Play Hub  ·  HD textures  ·  Windows XP to 11"},
    "j-master": {
        "name": "J-Master", "side": "right", "labels": ("RAW", "MASTERED"), "seconds": 7,
        "question": "your AI songs sounded like finished records?",
        "desc": "A mastering console for the AI music era. It finds what’s wrong with a track, fixes it and shows "
                "every decision it made.",
        "facts": "Works offline  ·  WAV, FLAC, MP3, Ogg Opus"},
}

# Private work, described by direction: no project names and no counts.
WORKSHOP = [
    {"title": "Games and engines", "icon": "rocket", "aim": "Classic games, kept alive for modern players",
     "blurb": "Clean-room engines that run the original game files you already own, with modern rendering, mod "
              "support and fixes for bugs that shipped in the box. Plus original games written from scratch.",
     "stack": "Rust  ·  C++  ·  C#  ·  TypeScript"},
    {"title": "Desktop apps", "icon": "layout", "aim": "The apps I use every day, built myself",
     "blurb": "Offline-first apps for documents, PDFs, notes, text recognition, painting and music, built to one "
              "design system. Next: the whole suite in a single app for Windows, macOS and Linux.",
     "stack": "C#  ·  .NET 10  ·  WPF  ·  Rust"},
    {"title": "Systems and AI", "icon": "cpu", "aim": "Running AI and servers on hardware you own",
     "blurb": "Computers you trust sharing spare GPU and NPU time, so an older PC can use AI it couldn’t run "
              "alone. Plus the tools that run my home labs.",
     "stack": "C#  ·  .NET 10  ·  TypeScript"},
    {"title": "Tools and web", "icon": "ruler", "aim": "The standard and tools behind every release",
     "blurb": "A written build contract that every repository follows, installers with built-in updates, and "
              "utilities for benchmarks, disc images and SSDs.",
     "stack": "C#  ·  Rust  ·  Astro  ·  Cloudflare"},
]

SLOTS = [
    ("PRIMARY", "C#", "since 2002", ".NET 10, WPF, Blazor, NativeAOT, WebView2"),
    ("SECONDARY", "Rust", "engines", "wgpu, WGSL, egui, ray tracing, Tauri 2"),
    ("SIDEARM", "TypeScript", "web and tools", "React 19, WebGL2, WebGPU, Electron, Astro"),
    ("HEAVY", "C++", "close to the metal", "Win32, Direct3D 11, HLSL"),
    ("CO-PILOT", "Claude Code", "AI", "MCP servers, ONNX Runtime, llama.cpp, PaddleOCR, Suno"),
    ("HOME BASE", "The lab", "servers", "ESXi, Hyper-V, Proxmox, DNS, NTP, PKI, Cloudflare"),
]
EXTRAS = [
    ("ALSO", "Python, PowerShell, Blender, GitHub Actions"),
    ("SHIPS TO", "Windows XP to 11 on x86, x64 and ARM64, macOS, Linux, Steam Deck and the browser"),
]

BUTTONS = {
    "link-jmw": ("JMW Software", "globe", 134, False), "link-ta-reborn": ("TA Reborn", "hexagon", 134, False),
    "link-omf": ("OMF 2097", "crosshair", 134, False), "link-jamware": ("Jamware", "wave", 134, False),
    "link-youtube": ("YouTube", "video", 134, False), "link-x": ("Follow on X", "x", 134, False),
    "btn-download": ("Download", "download", 126, True), "btn-play": ("Play in browser", "play", 160, True),
    "btn-source": ("Source", "code", 104, False), "btn-site": ("Website", "globe", 112, False),
}


def draw_all() -> dict[str, str]:
    out: dict[str, Doc] = {}
    for w, suffix in ((WIDE, ""), (TALL, "-tall")):
        out[f"hero{suffix}"] = hero(w)
        for slug, (title, subtitle) in SECTIONS.items():
            out[f"section-{slug}{suffix}"] = section(w, title, subtitle)
        for slug, p in PLATES.items():
            out[f"plate-{slug}{suffix}"] = plate(w, p)
        out[f"workshop{suffix}"] = workshop(w, WORKSHOP)
        out[f"loadout{suffix}"] = loadout(w, SLOTS, EXTRAS)
        out[f"footer{suffix}"] = footer(w)
    for slug, args in BUTTONS.items():
        out[slug] = button(*args)
    return {f"{name}.svg": doc.render() for name, doc in out.items()}


def words(text: str) -> set[str]:
    return set(re.findall(r"[\w.+#’-]*[\w+#]", text.casefold()))


def alt_gaps(readme: str) -> list[str]:
    """Words drawn in the artwork that its alt text leaves out."""
    drawn = {f"section-{k}": " ".join(v) for k, v in SECTIONS.items()}
    drawn |= {f"plate-{k}": " ".join(p[f] for f in ("name", "question", "desc", "facts")) for k, p in PLATES.items()}
    drawn["workshop"] = " ".join(f'{g["title"]} {g["aim"]}' for g in WORKSHOP)
    drawn["loadout"] = " ".join([f"{s[0]} {s[1]} {s[3]}" for s in SLOTS] + [items for _, items in EXTRAS])
    found = []
    for name, text in drawn.items():
        alt = re.search(rf'<img[^>]*src="assets/{name}\.svg"[^>]*alt="([^"]*)"', readme)
        missing = words(text) - words(alt.group(1)) if alt else {"everything"}
        if missing:
            found.append(f"the alt text for {name} is missing: {', '.join(sorted(missing))}")
    return found


def problems(files: dict[str, str]) -> list[str]:
    """Everything that would publish a page out of step with this script."""
    found = []
    for name, svg in files.items():
        path = ASSETS / name
        if not path.exists() or path.read_text(encoding="utf-8") != svg:
            found.append(f"assets/{name} is out of date: run python tools/build.py")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    used = set(re.findall(r'(?:src|srcset)="assets/([^"]+)"', readme)) | set(re.findall(r"/assets/([\w.-]+\.stl)", readme))
    have = {p.name for p in ASSETS.iterdir()}
    found += [f"README.md uses assets/{f}, which does not exist" for f in sorted(used - have)]
    found += [f"assets/{f} is not used by README.md" for f in sorted(have - used)]
    for tag in re.findall(r"<img[^>]*>", readme):
        if not re.search(r'alt="[^"]+"', tag):
            found.append(f"image without alt text: {tag[:80]}")
    found += alt_gaps(readme)
    bare = re.sub(r"<(picture|a)\b.*?</\1>", "", readme, flags=re.S)
    found += [f"GitHub will link this image to its raw file: {t[:80]}" for t in re.findall(r"<img[^>]*>", bare)]
    if "/stargazers" in readme:
        found.append("/stargazers links show signed-out visitors a 404")
    return found


def main() -> int:
    files = draw_all()  # everything is drawn before anything is written
    if "--check" not in sys.argv[1:]:
        ASSETS.mkdir(exist_ok=True)
        for name, svg in files.items():
            (ASSETS / name).write_bytes(svg.encode("utf-8"))
        for old in ASSETS.iterdir():
            if old.suffix == ".svg" and old.name not in files:
                old.unlink()
                print(f"removed {old.name}")
        print(f"wrote {len(files)} files, {sum(len(s) for s in files.values()) / 1024:.0f} KB")
    found = problems(files)
    print("\n".join(found) if found else "assets/ and README.md agree")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
