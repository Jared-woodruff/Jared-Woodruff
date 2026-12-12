#!/usr/bin/env python3
"""Generate the artwork for the GitHub profile README.

    python tools/build.py

Writes every SVG in assets/. The artwork follows the JMW drafting-sheet
register: a cyanotype ground, a ruled border with zone ticks, title blocks of
real facts. Every word is drawn as glyph outlines (see ttf.py) because GitHub
shows README images through <img>, where SVG files cannot load fonts.
Animations are CSS only and stop for readers who ask for reduced motion.

Fonts: Barlow and Barlow Semi Condensed (SIL OFL 1.1, tools/fonts) and
Cascadia Mono (SIL OFL 1.1, ships with Windows 11). Icons are adapted from
Lucide (ISC License) through the JMW Design System icon set.
"""

from __future__ import annotations

import base64
import math
import os
import random
import struct
from pathlib import Path
from xml.sax.saxutils import escape

from ttf import Font

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
TOOLS = ROOT / "tools"

# Palette: the JMW cobalt ramp.
NAVY, MIDNIGHT, DEEP, CORE, SKY = "#0B153B", "#112262", "#1A3FC4", "#2472EC", "#3FB6F6"
INK, INK2, WHITE = "#BDE4FF", "#87D1FF", "#FFFFFF"

FONT_FILES = {
    "display": TOOLS / "fonts" / "BarlowSemiCondensed-Bold.ttf",
    "label": TOOLS / "fonts" / "BarlowSemiCondensed-SemiBold.ttf",
    "body": TOOLS / "fonts" / "Barlow-Regular.ttf",
    "medium": TOOLS / "fonts" / "Barlow-Medium.ttf",
    "semibold": TOOLS / "fonts" / "Barlow-SemiBold.ttf",
    "mono": Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "CascadiaMono.ttf",
}
FONT_TAGS = {"display": "d", "label": "l", "body": "b", "medium": "m", "semibold": "s", "mono": "c"}
_FONTS: dict[str, Font] = {}

# Lucide icon geometry (24 unit grid, 2 unit stroke), from the JMW icon set.
ICONS = {
    "globe": '<circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
    "hexagon": '<path d="M12 3 20 7.5v9L12 21l-8-4.5v-9z"/><path d="m8.5 13.5 3.5-3 3.5 3"/>',
    "crosshair": '<circle cx="12" cy="12" r="10"/><path d="M22 12h-4M6 12H2M12 6V2M12 22v-4"/>',
    "wave": '<path d="M3 10v4M7.5 6v12M12 3v18M16.5 8v8M21 11v2"/>',
    "x": '<path d="M4 4l16 16M20 4 4 20"/>',
    "rocket": '<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/>'
              '<path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/>'
              '<path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>',
    "layout": '<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/>'
              '<rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
    "cpu": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6" rx="1"/>'
           '<path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2"/>',
    "ruler": '<path d="M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.41 2.41 0 0 1 0-3.4l2.6-2.6a2.41 2.41 0 0 1 3.4 0Z"/>'
             '<path d="m14.5 12.5 2-2M11.5 9.5l2-2M8.5 6.5l2-2M17.5 15.5l2-2"/>',
}

REDUCED_MOTION = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"


def font(key: str) -> Font:
    if key not in _FONTS:
        _FONTS[key] = Font(str(FONT_FILES[key]))
    return _FONTS[key]


def n(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def polar(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    a = math.radians(deg)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def wrap(text: str, key: str, size: float, width: float) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and font(key).width(trial, size) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def jpeg_size(data: bytes) -> tuple[int, int]:
    i = 2
    while i < len(data):
        marker, length = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + length
    raise ValueError("no SOF marker")


class Doc:
    """One SVG file: definitions, CSS, a clipped sheet and the content."""

    def __init__(self, w: int, h: int, title: str, desc: str = ""):
        self.w, self.h, self.title, self.desc = w, h, title, desc
        self.defs: list[str] = []
        self.css: list[str] = []
        self.back: list[str] = []
        self.body: list[str] = []
        self.front: list[str] = []
        self.glyphs: dict[str, str] = {}
        self.clip: str | None = None
        self._n = 0

    def uid(self, prefix: str) -> str:
        self._n += 1
        return f"{prefix}{self._n}"

    def text_svg(self, s: str, x: float, y: float, size: float, key: str = "body",
                 fill: str = WHITE, anchor: str = "start", tracking: float = 0.0,
                 opacity: float | None = None) -> tuple[str, float]:
        f = font(key)
        glyphs, width = f.layout(s, size, tracking)
        if anchor == "middle":
            x -= width / 2
        elif anchor == "end":
            x -= width
        sc = size / f.upem
        uses = []
        for g, gx in glyphs:
            if not f.contours(g):
                continue
            gid = f"{FONT_TAGS[key]}{g}"
            if gid not in self.glyphs:
                self.glyphs[gid] = f.glyph_path(g)
            uses.append(f'<use href="#{gid}" x="{round(gx / sc)}"/>')
        op = f' fill-opacity="{n(opacity)}"' if opacity is not None else ""
        svg = (f'<g transform="translate({n(x)} {n(y)}) scale({sc:.6g} {-sc:.6g})" '
               f'fill="{fill}"{op}>{"".join(uses)}</g>')
        return svg, width

    def text(self, *args, layer: list[str] | None = None, **kwargs) -> float:
        svg, width = self.text_svg(*args, **kwargs)
        (self.body if layer is None else layer).append(svg)
        return width

    def fit(self, s: str, key: str, size: float, max_width: float, tracking: float = 0.0) -> float:
        w = font(key).width(s, size, tracking)
        return size if w <= max_width else size * max_width / w

    def icon(self, name: str, cx: float, cy: float, size: float, stroke: str = SKY,
             width: float = 2.0) -> None:
        s = size / 24
        self.body.append(
            f'<g transform="translate({n(cx - 12 * s)} {n(cy - 12 * s)}) scale({n(s)})" fill="none" '
            f'stroke="{stroke}" stroke-width="{n(width)}" stroke-linecap="round" '
            f'stroke-linejoin="round">{ICONS[name]}</g>')

    def render(self) -> str:
        glyph_defs = "".join(f'<path id="{k}" d="{v}"/>' for k, v in self.glyphs.items())
        css = "".join(self.css)
        style = f"<style>{css}{REDUCED_MOTION}</style>" if css else ""
        inner = "".join(self.back) + "".join(self.body)
        if self.clip:
            inner = f'<g clip-path="url(#{self.clip})">{inner}</g>'
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
            f'width="{self.w}" height="{self.h}" role="img" aria-labelledby="title desc">'
            f'<title id="title">{escape(self.title)}</title><desc id="desc">{escape(self.desc)}</desc>'
            "<!-- Generated by tools/build.py. Lettering: Barlow and Cascadia Mono outlines (SIL OFL 1.1). "
            "Icons adapted from Lucide (ISC License). -->"
            f"{style}<defs>{''.join(self.defs)}{glyph_defs}</defs>{inner}{''.join(self.front)}</svg>\n"
        )

    def save(self, name: str) -> None:
        out = self.render()
        (ASSETS / name).write_text(out, encoding="utf-8")
        print(f"  {name:<28} {len(out.encode()) / 1024:7.1f} KB")


# ------------------------------------------------------------------ the sheet

def sheet(doc: Doc, inset: int = 12, cols: int = 8, rows: int = 0, labels: bool = False,
          pool: tuple[float, float, float] = (0.16, 0.0, 1.05), radius: int = 14,
          scan: float | None = 9.0) -> None:
    """Cyanotype ground, grid, ruled border with zone ticks, optional scan band."""
    w, h = doc.w, doc.h
    doc.clip = doc.uid("k")
    pool_id, grid_id = doc.uid("p"), doc.uid("g")
    doc.defs += [
        f'<clipPath id="{doc.clip}"><rect width="{w}" height="{h}" rx="{radius}"/></clipPath>',
        f'<radialGradient id="{pool_id}" cx="{pool[0]}" cy="{pool[1]}" r="{pool[2]}">'
        f'<stop offset="0" stop-color="{DEEP}"/><stop offset=".55" stop-color="{MIDNIGHT}"/>'
        f'<stop offset="1" stop-color="{NAVY}"/></radialGradient>',
        f'<pattern id="{grid_id}" width="32" height="32" patternUnits="userSpaceOnUse">'
        f'<path d="M32 0H0V32" fill="none" stroke="{INK}" stroke-opacity=".07"/></pattern>',
    ]
    b = doc.back
    b.append(f'<rect width="{w}" height="{h}" fill="{NAVY}"/>'
             f'<rect width="{w}" height="{h}" fill="url(#{pool_id})"/>'
             f'<rect x="{inset}" y="{inset}" width="{w - 2 * inset}" height="{h - 2 * inset}" '
             f'fill="url(#{grid_id})"/>')
    if scan:
        band = doc.uid("s")
        doc.defs.append(
            f'<linearGradient id="{band}"><stop offset="0" stop-color="{SKY}" stop-opacity="0"/>'
            f'<stop offset=".5" stop-color="{SKY}" stop-opacity=".12"/>'
            f'<stop offset="1" stop-color="{SKY}" stop-opacity="0"/></linearGradient>')
        doc.css.append(
            f".scan{{animation:scan {scan}s cubic-bezier(.45,0,.25,1) infinite}}"
            f"@keyframes scan{{0%{{transform:translateX(0)}}60%,100%{{transform:translateX({w + 560}px)}}}}")
        b.append(f'<rect class="scan" x="-420" y="0" width="300" height="{h}" fill="url(#{band})"/>')
    x0, y0 = inset + 0.5, inset + 0.5
    b.append(f'<rect x="{x0}" y="{y0}" width="{w - 2 * inset - 1}" height="{h - 2 * inset - 1}" '
             f'fill="none" stroke="{INK}" stroke-opacity=".42"/>')
    ticks = []
    for i in range(1, cols):
        x = n(inset + i * (w - 2 * inset) / cols)
        ticks.append(f"M{x} {inset}v7M{x} {h - inset}v-7")
    for j in range(1, rows):
        y = n(inset + j * (h - 2 * inset) / rows)
        ticks.append(f"M{inset} {y}h7M{w - inset} {y}h-7")
    if ticks:
        b.append(f'<path d="{"".join(ticks)}" fill="none" stroke="{INK}" stroke-opacity=".42"/>')
    if labels:
        for i in range(cols):
            cx = inset + (i + 0.5) * (w - 2 * inset) / cols
            for yy in (inset / 2 + 4.5, h - inset / 2 + 4.5):
                doc.text(str(i + 1), cx, yy, 12, "label", INK, "middle", opacity=0.55, layer=b)
        for j in range(rows):
            cy = inset + (j + 0.5) * (h - 2 * inset) / rows + 4.5
            for xx in (inset / 2, w - inset / 2):
                doc.text("ABCDEFGH"[j], xx, cy, 12, "label", INK, "middle", opacity=0.55, layer=b)
    doc.front.append(f'<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="{radius - 0.5}" '
                     f'fill="none" stroke="{INK}" stroke-opacity=".18" stroke-width="1.5"/>')


def stars(doc: Doc, count: int, seed: int, region: tuple[float, float, float, float],
          avoid: tuple[tuple[float, float, float, float], ...] = ()) -> None:
    """A scatter of faint stars, kept out of the `avoid` boxes so none sits on lettering."""
    rnd = random.Random(seed)
    x0, y0, x1, y1 = region
    out = []
    while len(out) < count:
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        if any(ax0 <= x <= ax1 and ay0 <= y <= ay1 for ax0, ay0, ax1, ay1 in avoid):
            continue
        r = rnd.choice((0.7, 0.9, 1.1, 1.3, 1.7))
        op = rnd.uniform(0.18, 0.6)
        twinkle = ""
        if rnd.random() < 0.35:
            twinkle = f' class="tw" style="animation-delay:-{rnd.uniform(0, 5):.1f}s"'
        out.append(f'<circle cx="{n(x)}" cy="{n(y)}" r="{r}" fill="{INK}" fill-opacity="{op:.2f}"{twinkle}/>')
    doc.css.append(".tw{animation:tw 5s ease-in-out infinite}@keyframes tw{0%,100%{opacity:1}50%{opacity:.12}}")
    doc.back.append("".join(out))


def corner_marks(x: float, y: float, w: float, h: float, gap: float = 10, arm: float = 22,
                 color: str = SKY, width: float = 2) -> str:
    l, t, r, b = x - gap, y - gap, x + w + gap, y + h + gap
    d = (f"M{n(l)} {n(t + arm)}V{n(t)}H{n(l + arm)}M{n(r - arm)} {n(t)}H{n(r)}V{n(t + arm)}"
         f"M{n(r)} {n(b - arm)}V{n(b)}H{n(r - arm)}M{n(l + arm)} {n(b)}H{n(l)}V{n(b - arm)}")
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="square"/>'


def ping_css() -> str:
    return (".ping{opacity:0;animation:ping 2.6s ease-out infinite}"
            "@keyframes ping{0%{transform:scale(1);opacity:.9}70%,100%{transform:scale(3.4);opacity:0}}")


def status_light(doc: Doc, x: float, y: float) -> None:
    doc.css.append(ping_css())
    doc.body.append(f'<circle cx="{n(x)}" cy="{n(y)}" r="4" fill="{SKY}"/>'
                    f'<circle class="ping" cx="{n(x)}" cy="{n(y)}" r="4" fill="none" stroke="{SKY}" '
                    f'stroke-width="1.5" style="transform-origin:{n(x)}px {n(y)}px"/>')


# ----------------------------------------------------------------------- hero

def radar(doc: Doc, cx: float, cy: float, R: float, period: float,
          contacts: list[tuple[str | None, float, float, str]], label_size: float = 17,
          bearing_size: float = 14) -> None:
    """A sweeping radar. Contacts with a label are public projects; unlabelled ones are private."""
    b = doc.body
    glass = doc.uid("r")
    doc.defs.append(f'<radialGradient id="{glass}"><stop offset="0" stop-color="{SKY}" stop-opacity=".18"/>'
                    f'<stop offset=".72" stop-color="{SKY}" stop-opacity=".05"/>'
                    f'<stop offset="1" stop-color="{SKY}" stop-opacity="0"/></radialGradient>')
    b.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="{NAVY}" fill-opacity=".6"/>'
             f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#{glass})"/>')
    for k, op, dash in ((0.25, 0.22, "2 6"), (0.5, 0.22, ""), (0.75, 0.22, "2 6")):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        b.append(f'<circle cx="{cx}" cy="{cy}" r="{n(R * k)}" fill="none" stroke="{INK}" stroke-opacity="{op}"{da}/>')
    b.append(f'<path d="M{n(cx - R)} {cy}H{n(cx + R)}M{cx} {n(cy - R)}V{n(cy + R)}" stroke="{INK}" stroke-opacity=".14"/>')

    # The sweep: nested wedges that all share the leading edge, so the trail fades without seams.
    trail, layers = 80, 26
    wedges = []
    for i in range(1, layers + 1):
        a1, a2 = -90 - trail * i / layers, -90.0
        x1, y1 = polar(cx, cy, R, a1)
        x2, y2 = polar(cx, cy, R, a2)
        wedges.append(f'<path d="M{cx} {cy}L{n(x1)} {n(y1)}A{R} {R} 0 0 1 {n(x2)} {n(y2)}Z" fill="{SKY}" fill-opacity=".016"/>')
    b.append(f'<g class="sweep">{"".join(wedges)}'
             f'<path d="M{cx} {cy}V{n(cy - R)}" stroke="{SKY}" stroke-width="2" stroke-opacity=".95"/></g>')
    doc.css.append(f".sweep{{transform-box:view-box;transform-origin:{cx}px {cy}px;"
                   f"animation:spin {period}s linear infinite}}@keyframes spin{{to{{transform:rotate(360deg)}}}}")

    ticks = []
    for deg in range(0, 360, 5):
        length = 12 if deg % 30 == 0 else 5
        xa, ya = polar(cx, cy, R, deg - 90)
        xb, yb = polar(cx, cy, R - length, deg - 90)
        ticks.append(f"M{n(xa)} {n(ya)}L{n(xb)} {n(yb)}")
    b.append(f'<path d="{"".join(ticks)}" stroke="{INK}" stroke-opacity=".5" stroke-width="1.2"/>')
    b.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="{INK}" stroke-opacity=".55" stroke-width="1.5"/>')
    for deg, label in ((0, "000"), (90, "090"), (180, "180"), (270, "270")):
        lx, ly = polar(cx, cy, R + bearing_size * 1.5, deg - 90)
        doc.text(label, lx, ly + bearing_size * 0.36, bearing_size, "mono", INK2, "middle", opacity=0.8)

    doc.css.append(
        f".blip{{animation:glow {period}s linear infinite}}"
        "@keyframes glow{0%{opacity:1}35%,100%{opacity:.42}}"
        f".tag{{animation:tag {period}s linear infinite}}"
        "@keyframes tag{0%{opacity:1}35%,100%{opacity:.82}}"
        f".echo{{opacity:0;animation:echo {period}s ease-out infinite}}"
        "@keyframes echo{0%{transform:scale(1);opacity:.95}22%,100%{transform:scale(3.8);opacity:0}}")
    for label, bearing, rng, side in contacts:
        px, py = polar(cx, cy, R * rng, bearing - 90)
        delay = f"{bearing / 360 * period - period:.2f}s"
        if label is None:
            b.append(f'<g class="blip" style="animation-delay:{delay}">'
                     f'<circle cx="{n(px)}" cy="{n(py)}" r="4" fill="{NAVY}" stroke="{INK}" stroke-width="1.6"/></g>'
                     f'<circle class="echo" cx="{n(px)}" cy="{n(py)}" r="4.5" fill="none" stroke="{SKY}" '
                     f'stroke-width="1.2" style="transform-origin:{n(px)}px {n(py)}px;animation-delay:{delay}"/>')
            continue
        if side == "right":
            label_svg, _ = doc.text_svg(label, px + 11, py + label_size * 0.35, label_size, "mono", INK)
        else:
            label_svg, _ = doc.text_svg(label, px - 11, py + label_size * 0.35, label_size, "mono", INK, "end")
        b.append(f'<g class="blip" style="animation-delay:{delay}">'
                 f'<circle cx="{n(px)}" cy="{n(py)}" r="4.5" fill="{WHITE}"/></g>'
                 f'<g class="tag" style="animation-delay:{delay}">{label_svg}</g>'
                 f'<circle class="echo" cx="{n(px)}" cy="{n(py)}" r="5" fill="none" stroke="{SKY}" '
                 f'stroke-width="1.5" style="transform-origin:{n(px)}px {n(py)}px;animation-delay:{delay}"/>')
    b.append(f'<circle cx="{cx}" cy="{cy}" r="3.5" fill="{WHITE}"/>')


def hero(total: int, facts: dict) -> Doc:
    W, H = 1600, 380
    doc = Doc(W, H, "Jared Woodruff. AI engineer, developer, cloud architect and sci-fi nerd.",
              "JMW Software, Melbourne, Australia. Now building game engines, Windows apps and local AI.")
    sheet(doc, inset=22, cols=8, rows=3, labels=True, pool=(0.22, 0.08, 1.1), scan=None)
    stars(doc, 70, 7, (36, 36, W - 36, H - 36),
          avoid=((70, 50, 960, 345), (1146, 26, 1526, 362)))
    X = 88

    doc.text("JMW SOFTWARE  ·  MELBOURNE, AUSTRALIA", X + 2, 82, 17, "label", INK2, tracking=3.4)
    doc.text("Jared Woodruff", X - 4, 176, 110, "display", WHITE, tracking=-0.8)
    doc.text("AI engineer · developer · cloud architect · sci-fi nerd", X, 220, 28, "medium", INK)

    # A prompt that types itself, holds, then clears.
    size, ty = 20, 258
    prompt, line = "$", "now building game engines, windows apps and local ai"
    mono = font("mono")
    adv = mono.advance(mono.glyph("a")) * size / mono.upem
    full = f"{prompt} {line}"
    steps, tw = len(full), mono.width(full, size)
    clip = doc.uid("t")
    doc.defs.append(f'<clipPath id="{clip}"><rect class="type" x="{n(X - 2)}" y="{ty - 23}" '
                    f'width="{n(tw + 4)}" height="32"/></clipPath>')
    p_svg, _ = doc.text_svg(prompt, X, ty, size, "mono", SKY)
    l_svg, _ = doc.text_svg(line, X + 2 * adv, ty, size, "mono", INK2)
    doc.body.append(f'<g clip-path="url(#{clip})">{p_svg}{l_svg}</g>')
    doc.body.append(f'<rect class="cur" x="{n(X + tw + 4)}" y="{ty - 17}" width="10" height="21" fill="{SKY}"/>')
    cycle = 12
    doc.css.append(
        f".type{{transform-box:view-box;transform-origin:{n(X - 2)}px {ty}px;animation:type {cycle}s infinite}}"
        f"@keyframes type{{0%{{transform:scaleX(0);animation-timing-function:steps({steps},end)}}"
        f"30%{{transform:scaleX(1)}}86%{{transform:scaleX(1);animation-timing-function:steps({steps},end)}}"
        f"95%,100%{{transform:scaleX(0)}}}}"
        f".cur{{animation:cur {cycle}s infinite,blink 1.1s step-end infinite}}"
        f"@keyframes cur{{0%{{transform:translateX(-{n(tw)}px);animation-timing-function:steps({steps},end)}}"
        f"30%{{transform:translateX(0)}}86%{{transform:translateX(0);animation-timing-function:steps({steps},end)}}"
        f"95%,100%{{transform:translateX(-{n(tw)}px)}}}}"
        "@keyframes blink{50%{opacity:0}}")

    # Title block of real facts.
    bx, by, bw, bh = X, 282, 840, 52
    cells = [("DRAWN BY", "J. Woodruff"), ("BASED IN", "Melbourne"),
             ("CODING SINCE", "2002"), ("FIRST LANGUAGE", "C#"),
             ("SHEET", f"1 of {total}")]
    cw = bw / len(cells)
    doc.body.append(f'<rect x="{bx + 0.5}" y="{by + 0.5}" width="{bw}" height="{bh}" fill="{NAVY}" '
                    f'fill-opacity=".6" stroke="{INK2}" stroke-width="1.5"/>')
    doc.body.append('<path d="' + "".join(f"M{n(bx + i * cw + 0.5)} {by + 1}v{bh}" for i in range(1, len(cells)))
                    + f'" stroke="{INK2}" stroke-opacity=".45"/>')
    for i, (label, value) in enumerate(cells):
        cx = bx + i * cw + 15
        doc.text(label, cx, by + 20, 12.5, "label", INK2, tracking=1.8)
        doc.text(value, cx, by + 42, 17, "mono", WHITE)

    # Contacts: (label, bearing, range as a fraction of the radius, label side).
    # Public projects are named; private ones show as unlabelled contacts.
    rx, ry, R = 1336, 190, 134
    radar(doc, rx, ry, R, 8, [
        ("TA REBORN", 30, 0.4, "right"),
        ("QUAKE 4", 110, 0.55, "left"),
        ("OMF 2097", 150, 0.78, "left"),
        ("J-MASTER", 235, 0.62, "right"),
        (None, 15, 0.8, ""), (None, 100, 0.85, ""), (None, 190, 0.5, ""),
        (None, 205, 0.85, ""), (None, 295, 0.45, ""), (None, 325, 0.78, ""),
    ], label_size=16, bearing_size=13)
    lx, ly = rx - R - 44, 56
    doc.body.append(f'<circle cx="{lx + 5}" cy="{ly - 4.3}" r="4" fill="{WHITE}"/>'
                    f'<circle cx="{lx + 5}" cy="{ly + 17.7}" r="3.6" fill="{NAVY}" stroke="{INK}" stroke-width="1.5"/>')
    doc.text("PUBLIC", lx + 17, ly, 12.5, "label", INK2, tracking=2.2, opacity=0.8)
    doc.text("PRIVATE", lx + 17, ly + 22, 12.5, "label", INK2, tracking=2.2, opacity=0.8)
    doc.text("ACTIVE PROJECTS", lx, 349, 12.5, "label", INK2, tracking=2.2, opacity=0.8)
    doc.text(facts["date"], rx + R + 44, 349, 12.5, "label", INK2, "end", tracking=2.2, opacity=0.8)
    return doc


# ------------------------------------------------------------ section banner

def section(num: int, sheet_no: int, total: int, title: str, subtitle: str, note: str) -> Doc:
    doc = Doc(1600, 180, f"{title}. {subtitle}", f"Section {num:02d}, sheet {sheet_no} of {total}.")
    sheet(doc, scan=8 + num % 3)
    doc.body.append(f'<rect x="40.5" y="40.5" width="99" height="99" rx="3" fill="{NAVY}" fill-opacity=".55" '
                    f'stroke="{INK2}" stroke-width="1.5"/><path d="M40.5 70.5H139.5" stroke="{INK}" stroke-opacity=".4"/>')
    doc.text("SECTION", 90, 61, 13, "label", INK2, "middle", tracking=1.6)
    doc.text(f"{num:02d}", 90, 124, 46, "display", WHITE, "middle")
    doc.text(title, 176, 94, 54, "display", WHITE, tracking=-0.6)
    doc.text(subtitle, 178, 133, 24, "body", INK)
    doc.text(note, 1552, 94, 22, "mono", INK2, "end")
    sw = doc.text(f"SHEET {sheet_no} OF {total}", 1552, 130, 15, "label", INK, "end", tracking=2, opacity=0.75)
    status_light(doc, 1552 - sw - 20, 124.5)
    return doc


# --------------------------------------------------------- featured project

def plate(image: str, side: str, eyebrow: str, name: str, tagline: str, desc: str,
          rows: list[tuple[str, str]], alt: str) -> Doc:
    W, H = 1600, 620
    doc = Doc(W, H, f"{name}. {tagline}.", alt)
    sheet(doc, scan=None)
    data = (TOOLS / "images" / image).read_bytes()
    iw, ih = jpeg_size(data)
    fw = 960
    fh = round(fw * ih / iw)
    fx = 48 if side == "left" else W - 48 - fw
    fy = round((H - fh) / 2)
    clip = doc.uid("i")
    doc.defs.append(f'<clipPath id="{clip}"><rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="6"/></clipPath>')
    b64 = base64.b64encode(data).decode()
    doc.body.append(f'<g clip-path="url(#{clip})"><image href="data:image/jpeg;base64,{b64}" x="{fx}" y="{fy}" '
                    f'width="{fw}" height="{fh}" preserveAspectRatio="xMidYMid slice"/>')
    # A faint horizontal scan line travels down the screenshot.
    band = doc.uid("v")
    doc.defs.append(f'<linearGradient id="{band}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{SKY}" stop-opacity="0"/>'
                    f'<stop offset=".5" stop-color="{SKY}" stop-opacity=".16"/><stop offset="1" stop-color="{SKY}" stop-opacity="0"/></linearGradient>')
    doc.css.append(f".vscan{{animation:vscan 7s cubic-bezier(.45,0,.25,1) infinite}}"
                   f"@keyframes vscan{{0%{{transform:translateY(0)}}55%,100%{{transform:translateY({fh + 160}px)}}}}")
    doc.body.append(f'<rect class="vscan" x="{fx}" y="{fy - 120}" width="{fw}" height="90" fill="url(#{band})"/></g>')
    doc.body.append(f'<rect x="{fx + 0.5}" y="{fy + 0.5}" width="{fw - 1}" height="{fh - 1}" rx="6" fill="none" '
                    f'stroke="{INK2}" stroke-opacity=".7"/>')
    doc.body.append(corner_marks(fx, fy, fw, fh))

    tx =fx + fw + 48 if side == "left" else 48
    tw = (W - 48 - tx) if side == "left" else (fx - 48 - 48)
    doc.text(eyebrow, tx, 104, 16.5, "label", SKY, tracking=3)
    size = doc.fit(name, "display", 68, tw, -0.6)
    doc.text(name, tx - 2, 170, size, "display", WHITE, tracking=-0.6)
    doc.text(tagline, tx, 214, 27, "medium", INK)
    y = 262
    for line in wrap(desc, "body", 23, tw):
        doc.text(line, tx, y, 23, "body", INK, opacity=0.88)
        y += 32
    y = max(y + 26, 386)
    rules = []
    for label, value in rows:
        rules.append(f"M{tx} {y - 29}h{tw}")
        doc.text(label, tx, y, 14.5, "label", INK2, tracking=2.4)
        vsize = doc.fit(value, "medium", 22, tw - 140)
        doc.text(value, tx + 140, y + 0.5, vsize, "medium", WHITE)
        y += 45
    rules.append(f"M{tx} {y - 29}h{tw}")
    doc.body.append(f'<path d="{"".join(rules)}" stroke="{INK}" stroke-opacity=".2"/>')
    return doc


# --------------------------------------------------------------- workshop

def workshop(groups: list[dict], note: str) -> Doc:
    """Private work as four cards: what each group is building towards, without project names."""
    W, pad, gap, ip = 1600, 48, 32, 34
    cw = (W - 2 * pad - gap) / 2
    tw = cw - 2 * ip
    blurbs = [wrap(g["blurb"], "body", 23, tw) for g in groups]
    lines = max(len(b) for b in blurbs)
    ch = 204 + (lines - 1) * 32 + 30 + 28 + ip
    grid_rows = math.ceil(len(groups) / 2)
    H = pad + grid_rows * ch + (grid_rows - 1) * gap + 70
    alt = " ".join(f'{g["title"]}: {g["aim"].lower()}. {g["blurb"]}' for g in groups)
    doc = Doc(W, H, "The workshop: what the private work is building towards.", alt)
    sheet(doc, cols=8, scan=11)
    for i, g in enumerate(groups):
        x = pad + (i % 2) * (cw + gap)
        y = pad + (i // 2) * (ch + gap)
        doc.body.append(f'<rect x="{n(x + 0.5)}" y="{n(y + 0.5)}" width="{n(cw)}" height="{n(ch)}" rx="6" '
                        f'fill="{NAVY}" fill-opacity=".55" stroke="{INK2}" stroke-opacity=".6"/>')
        doc.body.append(corner_marks(x, y, cw, ch, gap=-6, arm=14, color=SKY, width=1.5))

        # Header: an icon plate, the group and its size, the title.
        ix, iy, isz = x + ip, y + ip, 64
        doc.body.append(f'<rect x="{n(ix + 0.5)}" y="{n(iy + 0.5)}" width="{isz}" height="{isz}" rx="3" '
                        f'fill="{NAVY}" fill-opacity=".7" stroke="{INK2}" stroke-width="1.5"/>')
        doc.icon(g["icon"], ix + isz / 2 + 0.5, iy + isz / 2 + 0.5, 34, SKY, 1.8)
        hx = ix + isz + 24
        doc.text(f"GROUP {'ABCD'[i]}", hx, y + 56, 15, "label", SKY, tracking=3)
        doc.text(g["title"], hx - 1, y + 96, 42, "display", WHITE, tracking=-0.4)
        doc.body.append(f'<path d="M{n(x + ip)} {n(y + 122.5)}h{n(tw)}" stroke="{INK2}" stroke-opacity=".5"/>')

        # What the group is building towards, then the detail.
        doc.text(g["aim"], x + ip, y + 164, doc.fit(g["aim"], "medium", 26, tw), "medium", WHITE)
        by = y + 204
        for line in blurbs[i]:
            doc.text(line, x + ip, by, 23, "body", INK, opacity=0.88)
            by += 32

        # What it is built with.
        cy = y + ch - ip - 28
        lw = doc.text("BUILT WITH", x + ip, cy + 19, 14, "label", INK2, tracking=2.4)
        cx = x + ip + lw + 18
        for chip in g["chips"]:
            w = font("mono").width(chip, 15) + 20
            if cx + w > x + cw - ip:
                raise ValueError(f"workshop chips for {g['title']!r} are too wide at {chip!r}")
            doc.body.append(f'<rect x="{n(cx)}" y="{n(cy)}" width="{n(w)}" height="28" rx="4" fill="{NAVY}" '
                            f'fill-opacity=".5" stroke="{INK2}" stroke-opacity=".55"/>')
            doc.text(chip, cx + w / 2, cy + 19.5, 15, "mono", INK2, "middle")
            cx += w + 8
    doc.text(note, pad, H - 30, 14.5, "mono", INK, opacity=0.6)
    return doc


# ------------------------------------------------------------------- stack

def stack(rows: list[tuple[str, list[str], set[str]]]) -> Doc:
    W, top, pitch = 1600, 80, 70
    H = top + len(rows) * pitch + 18
    alt = "; ".join(f"{label.title()}: " + ", ".join(items) for label, items, _ in rows)
    doc = Doc(W, H, "Tech stack.", alt)
    sheet(doc, scan=10)
    x_label, x_chips, x_max = 56, 296, 1548
    for ri, (label, items, primary) in enumerate(rows):
        cy = top + ri * pitch
        doc.text(label, x_label, cy + 5.5, 15.5, "label", SKY, tracking=3)
        doc.body.append(f'<path d="M{x_label} {cy + 29.5}H{x_max}" stroke="{INK}" stroke-opacity=".08"/>')
        x = x_chips
        for item in items:
            tw = font("medium").width(item, 22)
            w = tw + (46 if item in primary else 34)
            if x + w > x_max:
                raise ValueError(f"stack row {label!r} is too wide at {item!r}")
            strong = item in primary
            fill, fop, stroke, sop = (CORE, ".34", SKY, ".95") if strong else (NAVY, ".5", INK, ".38")
            doc.body.append(f'<rect x="{n(x)}" y="{cy - 20.5}" width="{n(w)}" height="42" rx="7" fill="{fill}" '
                            f'fill-opacity="{fop}" stroke="{stroke}" stroke-opacity="{sop}"/>')
            if strong:
                doc.body.append(f'<circle cx="{n(x + 15)}" cy="{cy}" r="3.2" fill="{SKY}"/>')
                doc.text(item, x + 27, cy + 7.5, 22, "medium", WHITE)
            else:
                doc.text(item, x + 17, cy + 7.5, 22, "medium", WHITE, opacity=0.92)
            x += w + 12
    return doc


# ----------------------------------------------------------------- footer

def ship_svg() -> str:
    """A small starship in drafting linework, pointing right, about 150 by 44."""
    hull = ("M150 22 L126 15 L96 12 L64 11 L46 4 L26 4 L34 12 L14 14 L10 18 L10 26 L14 30 "
            "L34 32 L26 40 L46 40 L64 33 L96 32 L126 29 Z")
    return (f'<path d="{hull}" fill="{MIDNIGHT}" stroke="{INK}" stroke-width="1.6" stroke-linejoin="round"/>'
            f'<path d="M64 11 L64 33 M96 12 L96 32 M34 12 L40 22 L34 32 M46 4 L58 22 L46 40" fill="none" '
            f'stroke="{INK}" stroke-opacity=".55" stroke-width="1.2"/>'
            f'<path d="M112 19 Q124 22 112 25 Q104 22 112 19 Z" fill="{SKY}"/>'
            f'<g class="flame"><path d="M10 17 L-26 22 L10 27 Z" fill="{SKY}" fill-opacity=".9"/>'
            f'<path d="M10 19.5 L-12 22 L10 24.5 Z" fill="{WHITE}"/></g>')


def footer(sheet_no: int, total: int) -> Doc:
    W, H = 1600, 250
    doc = Doc(W, H, "Build what you need first, and do what brings you joy.",
              f"JMW Software, Jamware Records and @WoodruffJared. Sheet {sheet_no} of {total}, end of set.")
    sheet(doc, cols=8, scan=None, pool=(0.5, 1.0, 1.0))
    stars(doc, 70, 21, (20, 20, W - 20, H - 20),
          avoid=((280, 40, 1320, 178), (36, 50, 172, 82), (1418, 50, 1566, 82)))
    doc.text("END OF SET", 800, 70, 15, "label", SKY, "middle", tracking=4)
    doc.text("Build what you need first, and do what brings you joy", 800, 124, 46, "display", WHITE, "middle",
             tracking=-0.4)
    doc.text("JMW Software  ·  Jamware Records  ·  @WoodruffJared", 800, 162, 23, "body", INK, "middle")
    # Flight path with dimension ticks, and a ship that crosses it.
    y = 206
    ticks = "".join(f"M{x} {y - 4}v8" for x in range(60, 1560, 60))
    doc.body.append(f'<path d="M40 {y}H1560" stroke="{INK}" stroke-opacity=".28" stroke-dasharray="3 7"/>'
                    f'<path d="{ticks}" stroke="{INK}" stroke-opacity=".28"/>')
    doc.css.append(".ship{animation:fly 16s linear infinite}"
                   "@keyframes fly{from{transform:translate(-240px,177px) scale(1.3)}"
                   "to{transform:translate(1800px,177px) scale(1.3)}}"
                   ".flame{transform-box:fill-box;transform-origin:right center;animation:flicker .18s steps(2) infinite alternate}"
                   "@keyframes flicker{to{transform:scaleX(.7)}}")
    doc.body.append(f'<g class="ship" transform="translate(1180 177) scale(1.3)">{ship_svg()}</g>')
    doc.text(f"SHEET {sheet_no} OF {total}", 1552, 70, 14, "label", INK2, "end", tracking=2.4, opacity=0.8)
    doc.text("SCALE 1:1", 48, 70, 14, "label", INK2, tracking=2.4, opacity=0.8)
    return doc


# ---------------------------------------------------------------- buttons

def button(eyebrow: str, value: str, icon: str) -> Doc:
    W, H = 300, 76
    doc = Doc(W, H, f"{eyebrow}: {value}")
    sheet(doc, inset=6, cols=0, scan=None, radius=12, pool=(0.1, 0.0, 1.2))
    doc.body.append(f'<circle cx="38" cy="38" r="21" fill="{NAVY}" fill-opacity=".6" stroke="{INK2}" stroke-opacity=".7"/>')
    doc.icon(icon, 38, 38, 22, SKY, 2)
    doc.text(eyebrow, 72, 31, 13.5, "label", INK2, tracking=2.2)
    size = doc.fit(value, "semibold", 22.5, W - 72 - 14)
    doc.text(value, 72, 58, size, "semibold", WHITE)
    return doc


# ------------------------------------------------------------------ content

FACTS = {"date": "2026-12-10"}
TOTAL_SHEETS = 6

# The private repositories, described by what each group is building towards, without
# project names or counts.
WORKSHOP = [
    {"title": "Games and engines", "icon": "rocket",
     "aim": "Classic games, kept alive for modern players",
     "blurb": "Clean-room engines that run the original game files you already own, with modern "
              "rendering, mod support and fixes for bugs that shipped in the box. Alongside them, "
              "original games written from scratch in Rust, C# and TypeScript.",
     "chips": ["RUST", "C++", "C#", "PYTHON", "TYPESCRIPT"]},
    {"title": "Desktop apps", "icon": "layout",
     "aim": "The apps I use every day, built myself",
     "blurb": "Offline-first Windows apps for documents, PDFs, notes, text recognition, painting and "
              "music, all built to one design system. The next step brings the whole suite into a single Rust "
              "app for Windows, macOS and Linux, on x64 and ARM64.",
     "chips": ["C#", ".NET 10", "WPF", "ONNX RUNTIME", "RUST"]},
    {"title": "Systems and AI", "icon": "cpu",
     "aim": "Running AI and servers on hardware you own",
     "blurb": "Local AI that lets computers you trust share spare GPU and NPU time, so an older PC "
              "can use AI it couldn’t run alone. Plus the tools behind my home labs: virtual "
              "machines on ESXi, Hyper-V and Proxmox, and local DNS, time and certificates.",
     "chips": ["C#", ".NET 10", "TYPESCRIPT"]},
    {"title": "Tools and web", "icon": "ruler",
     "aim": "The standard and tools behind every release",
     "blurb": "A written build contract that every repository follows, installers with built-in "
              "updates, and the product and label websites on Cloudflare. Plus utilities for "
              "benchmarks, disc images and SSDs, from Windows XP to ARM64.",
     "chips": ["C#", "RUST", "TYPESCRIPT", "ASTRO", "CLOUDFLARE"]},
]

STACK = [
    ("LANGUAGES", ["C#", "Rust", "TypeScript", "C++", "Python", "WGSL", "HLSL", "PowerShell"],
     {"C#", "Rust", "TypeScript"}),
    ("GRAPHICS", ["wgpu", "Ray tracing", "WebGL2", "WebGPU", "Direct3D 11", "egui", "Blender"],
     {"wgpu"}),
    ("APPLICATIONS", [".NET 10", "WPF", "Blazor", "NativeAOT", "WebView2", "Tauri 2", "Electron", "React 19", "Astro"],
     {".NET 10", "WPF"}),
    ("AI", ["Claude Code", "MCP servers", "ONNX Runtime", "PaddleOCR", "llama.cpp", "Local inference", "Suno"],
     {"Claude Code", "MCP servers"}),
    ("INFRASTRUCTURE", ["Cloudflare", "GitHub Actions", "ESXi", "Hyper-V", "Proxmox", "DNS, NTP and PKI"],
     {"Cloudflare"}),
    ("PLATFORMS", ["Windows x86, x64, ARM64", "Windows XP to 11", "macOS", "Linux", "Steam Deck", "Browser"],
     {"Windows x86, x64, ARM64"}),
]

def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    print("Writing assets/")
    hero(TOTAL_SHEETS, FACTS).save("hero.svg")

    sections = [
        ("about", "About me", "Writing code since 2002", "~/about"),
        ("featured", "Featured projects", "Open source and playable today", "~/featured"),
        ("workshop", "The workshop", "What the private work is building towards", "~/workshop"),
        ("stack", "Tech stack", "Languages, engines and platforms I ship on", "~/stack"),
    ]
    for i, (slug, title, subtitle, note) in enumerate(sections, start=1):
        section(i, i + 1, TOTAL_SHEETS, title, subtitle, note).save(f"section-{slug}.svg")

    plate("ta-reborn.jpg", "left", "FEATURED 01  ·  OPEN SOURCE", "TA Reborn",
          "Total Annihilation, rebuilt in Rust",
          "A clean-room engine for the 1997 RTS. Point it at your own GOG or Steam copy and the "
          "same units, maps and campaigns fight in a lit, living 3D world.",
          [("ENGINE", "Rust · wgpu · ray tracing"), ("SCALE", "20,000 units in one battle"),
           ("NETWORK", "Deterministic lockstep at 30 Hz"), ("PLATFORMS", "Windows · macOS · Linux")],
          "TA Reborn in-game: a night battle on the water under the TA Reborn logo."
          ).save("plate-ta-reborn.svg")
    plate("omf-2097.jpg", "right", "FEATURED 02  ·  FREEWARE", "OMF 2097 Remastered",
          "The 1994 robot fighter, rebuilt",
          "A faithful reimplementation that plays the original game files, in HD or exactly as it "
          "looked in 1994. F2 switches between the two, even mid-fight.",
          [("STACK", "TypeScript · WebGL2 · Tauri"), ("PLAYS ON", "Windows · macOS · Linux · browser"),
           ("EXTRAS", "Training lab · replays · tournaments"), ("MODDING", "OMF Studio mod tools")],
          "One Must Fall 2097 Remastered key art: a robot in a night city arena."
          ).save("plate-omf-2097.svg")
    plate("quake-4-reborn.jpg", "left", "FEATURED 03  ·  OPEN SOURCE", "Quake 4 Reborn",
          "Your settings, locked in",
          "A launcher for Quake 4 on GOG and Steam. It keeps your settings the way you set them "
          "and fixes the 2005 bugs that shrink textures and reset your resolution.",
          [("STACK", "C++ · Win32 · one small exe"), ("RUNS ON", "Windows XP to 11"),
           ("ENGINES", "Retail Quake 4 or openQ4"), ("EXTRAS", "Play Hub · HD textures · mods")],
          "Quake 4 Reborn key art: the logo with “Windows launcher” and “Settings, mods, HD textures”, "
          "beside an armoured marine watching an eclipse over a burning city."
          ).save("plate-quake-4-reborn.svg")
    plate("j-master.jpg", "right", "FEATURED 04  ·  OPEN SOURCE", "J-Master",
          "Mastering for the AI music era",
          "Load a track from Suno, Udio or any DAW. J-Master diagnoses it, masters it to an exact "
          "loudness and shows every decision it makes.",
          [("STACK", "TypeScript · Electron"), ("LOUDNESS", "Measured, limited, verified"),
           ("FORMATS", "WAV · FLAC · MP3 · Ogg Opus"), ("PRIVACY", "Nothing leaves your machine")],
          "The J-Master console: waveform, macro processors and meters."
          ).save("plate-j-master.svg")

    workshop(WORKSHOP, "Private repositories, grouped by what they’re building towards. "
                       "Ask me about any of them.").save("workshop.svg")
    stack(STACK).save("stack.svg")
    footer(TOTAL_SHEETS, TOTAL_SHEETS).save("footer.svg")

    for slug, eyebrow, value, icon in (
        ("jmw", "WEBSITE", "jmwsoftware.com.au", "globe"),
        ("ta-reborn", "TA REBORN", "ta-reborn.com", "hexagon"),
        ("omf", "OMF 2097", "omf-2097.com", "crosshair"),
        ("jamware", "JAMWARE RECORDS", "jamwarerecords.com", "wave"),
        ("x", "X", "@WoodruffJared", "x"),
    ):
        button(eyebrow, value, icon).save(f"link-{slug}.svg")


if __name__ == "__main__":
    main()
