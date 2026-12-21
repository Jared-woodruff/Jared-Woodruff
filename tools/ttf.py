"""Minimal TrueType reader: glyph outlines, advances and GPOS pair kerning.

GitHub serves README images through <img>, where SVG files cannot load web
fonts. The banner generator therefore draws every word as glyph outlines read
from the fonts in tools/fonts (Barlow, SIL OFL 1.1). Only the
standard library is used, so the generator runs on any Python 3.9+.
"""

from __future__ import annotations

import struct


def _fmt(v: float) -> str:
    s = f"{v:.1f}"
    if s.endswith(".0"):
        s = s[:-2]
    if s == "-0":
        s = "0"
    return s


class Font:
    def __init__(self, path: str):
        self.path = path
        with open(path, "rb") as f:
            self.data = f.read()
        d = self.data
        self.tables: dict[str, int] = {}
        num_tables = struct.unpack_from(">H", d, 4)[0]
        for i in range(num_tables):
            rec = 12 + 16 * i
            tag = d[rec:rec + 4].decode("latin-1")
            self.tables[tag] = struct.unpack_from(">I", d, rec + 8)[0]

        head = self.tables["head"]
        self.upem = self.u16(head + 18)
        loc_format = self.i16(head + 50)
        self.num_glyphs = self.u16(self.tables["maxp"] + 4)

        hhea = self.tables["hhea"]
        self.ascender = self.i16(hhea + 4)
        self.descender = self.i16(hhea + 6)
        n_hmetrics = self.u16(hhea + 34)
        hmtx = self.tables["hmtx"]
        self.advances = [self.u16(hmtx + 4 * i) for i in range(n_hmetrics)]

        loca = self.tables["loca"]
        if loc_format == 0:
            self.loca = [self.u16(loca + 2 * i) * 2 for i in range(self.num_glyphs + 1)]
        else:
            self.loca = [self.u32(loca + 4 * i) for i in range(self.num_glyphs + 1)]
        self.glyf = self.tables["glyf"]

        self.cmap = self._parse_cmap()
        self._contours: dict[int, list] = {}
        self._kern_cache: dict[tuple[int, int], int] = {}
        self._pair_lookups = self._parse_gpos_kern()

    # -- binary helpers -------------------------------------------------
    def u16(self, o: int) -> int:
        return struct.unpack_from(">H", self.data, o)[0]

    def i16(self, o: int) -> int:
        return struct.unpack_from(">h", self.data, o)[0]

    def u32(self, o: int) -> int:
        return struct.unpack_from(">I", self.data, o)[0]

    def f2dot14(self, o: int) -> float:
        return self.i16(o) / 16384.0

    # -- cmap -----------------------------------------------------------
    def _parse_cmap(self) -> dict[int, int]:
        base = self.tables["cmap"]
        n = self.u16(base + 2)
        subs = {}
        for i in range(n):
            rec = base + 4 + 8 * i
            subs[(self.u16(rec), self.u16(rec + 2))] = base + self.u32(rec + 4)
        for key in ((3, 10), (0, 4), (0, 6), (3, 1), (0, 3), (0, 1), (0, 0)):
            if key not in subs:
                continue
            st = subs[key]
            fmt = self.u16(st)
            if fmt == 12:
                return self._cmap12(st)
            if fmt == 4:
                return self._cmap4(st)
        raise ValueError("no usable cmap subtable")

    def _cmap4(self, st: int) -> dict[int, int]:
        seg_x2 = self.u16(st + 6)
        segs = seg_x2 // 2
        end_o = st + 14
        start_o = end_o + seg_x2 + 2
        delta_o = start_o + seg_x2
        range_o = delta_o + seg_x2
        out = {}
        for s in range(segs):
            end = self.u16(end_o + 2 * s)
            start = self.u16(start_o + 2 * s)
            delta = self.u16(delta_o + 2 * s)
            ro = self.u16(range_o + 2 * s)
            for c in range(start, end + 1):
                if c == 0xFFFF:
                    continue
                if ro == 0:
                    g = (c + delta) & 0xFFFF
                else:
                    g = self.u16(range_o + 2 * s + ro + 2 * (c - start))
                    if g:
                        g = (g + delta) & 0xFFFF
                if g:
                    out[c] = g
        return out

    def _cmap12(self, st: int) -> dict[int, int]:
        groups = self.u32(st + 12)
        out = {}
        for i in range(groups):
            rec = st + 16 + 12 * i
            a, b, g = self.u32(rec), self.u32(rec + 4), self.u32(rec + 8)
            for c in range(a, b + 1):
                out[c] = g + (c - a)
        return out

    # -- metrics ---------------------------------------------------------
    def glyph(self, ch: str) -> int:
        g = self.cmap.get(ord(ch), 0)
        if not g:
            raise ValueError(f"{self.path} has no glyph for {ch!r} (U+{ord(ch):04X})")
        return g

    def advance(self, g: int) -> int:
        return self.advances[g] if g < len(self.advances) else self.advances[-1]

    # -- outlines --------------------------------------------------------
    def contours(self, g: int) -> list:
        if g in self._contours:
            return self._contours[g]
        start, end = self.loca[g], self.loca[g + 1]
        out: list = []
        if end > start:
            o = self.glyf + start
            n_contours = self.i16(o)
            p = o + 10
            if n_contours >= 0:
                out = self._simple(p, n_contours)
            else:
                out = self._composite(p)
        self._contours[g] = out
        return out

    def _simple(self, p: int, n: int) -> list:
        d = self.data
        end_pts = [self.u16(p + 2 * i) for i in range(n)]
        p += 2 * n
        p += 2 + self.u16(p)
        n_pts = end_pts[-1] + 1 if n else 0
        flags: list[int] = []
        while len(flags) < n_pts:
            fl = d[p]
            p += 1
            flags.append(fl)
            if fl & 8:
                flags.extend([fl] * d[p])
                p += 1
        flags = flags[:n_pts]
        xs, x = [], 0
        for fl in flags:
            if fl & 2:
                x += d[p] if fl & 16 else -d[p]
                p += 1
            elif not fl & 16:
                x += self.i16(p)
                p += 2
            xs.append(x)
        ys, y = [], 0
        for fl in flags:
            if fl & 4:
                y += d[p] if fl & 32 else -d[p]
                p += 1
            elif not fl & 32:
                y += self.i16(p)
                p += 2
            ys.append(y)
        out, s = [], 0
        for e in end_pts:
            out.append([(xs[i], ys[i], bool(flags[i] & 1)) for i in range(s, e + 1)])
            s = e + 1
        return out

    def _composite(self, p: int) -> list:
        out = []
        while True:
            fl, gi = self.u16(p), self.u16(p + 2)
            p += 4
            if fl & 1:
                a1, a2 = (self.i16(p), self.i16(p + 2)) if fl & 2 else (self.u16(p), self.u16(p + 2))
                p += 4
            else:
                if fl & 2:
                    a1, a2 = struct.unpack_from(">bb", self.data, p)
                else:
                    a1, a2 = self.data[p], self.data[p + 1]
                p += 2
            a, b, c, dd = 1.0, 0.0, 0.0, 1.0
            if fl & 8:
                a = dd = self.f2dot14(p)
                p += 2
            elif fl & 0x40:
                a, dd = self.f2dot14(p), self.f2dot14(p + 2)
                p += 4
            elif fl & 0x80:
                a, b, c, dd = (self.f2dot14(p + 2 * k) for k in range(4))
                p += 8
            dx, dy = (a1, a2) if fl & 2 else (0, 0)
            for cont in self.contours(gi):
                out.append([(a * x + c * y + dx, b * x + dd * y + dy, on) for x, y, on in cont])
            if not fl & 0x20:
                break
        return out

    def glyph_path(self, g: int) -> str:
        """Outline of glyph g in font units with the y axis pointing up."""
        parts = []
        for cont in self.contours(g):
            if len(cont) < 2:
                continue
            pts = list(cont)
            first_on = next((i for i, pt in enumerate(pts) if pt[2]), None)
            if first_on is None:
                (x0, y0, _), (x1, y1, _) = pts[-1], pts[0]
                pts.insert(0, ((x0 + x1) / 2, (y0 + y1) / 2, True))
            else:
                pts = pts[first_on:] + pts[:first_on]
            n = len(pts)
            seg = [f"M{_fmt(pts[0][0])} {_fmt(pts[0][1])}"]
            prev_off = None
            for i in range(1, n + 1):
                x, y, on = pts[i % n]
                if on:
                    if prev_off is None:
                        seg.append(f"L{_fmt(x)} {_fmt(y)}")
                    else:
                        seg.append(f"Q{_fmt(prev_off[0])} {_fmt(prev_off[1])} {_fmt(x)} {_fmt(y)}")
                        prev_off = None
                else:
                    if prev_off is not None:
                        mx, my = (prev_off[0] + x) / 2, (prev_off[1] + y) / 2
                        seg.append(f"Q{_fmt(prev_off[0])} {_fmt(prev_off[1])} {_fmt(mx)} {_fmt(my)}")
                    prev_off = (x, y)
            seg.append("Z")
            parts.append("".join(seg))
        return "".join(parts)

    # -- GPOS pair kerning ------------------------------------------------
    def _parse_gpos_kern(self) -> list[list[int]]:
        """Pair subtables of the kern feature, grouped by lookup."""
        if "GPOS" not in self.tables:
            return []
        base = self.tables["GPOS"]
        fl = base + self.u16(base + 6)
        ll = base + self.u16(base + 8)
        lookups = set()
        for i in range(self.u16(fl)):
            rec = fl + 2 + 6 * i
            if self.data[rec:rec + 4] == b"kern":
                f = fl + self.u16(rec + 4)
                for j in range(self.u16(f + 2)):
                    lookups.add(self.u16(f + 4 + 2 * j))
        out = []
        for li in sorted(lookups):
            subtables = []
            lo = ll + self.u16(ll + 2 + 2 * li)
            ltype = self.u16(lo)
            for s in range(self.u16(lo + 4)):
                st = lo + self.u16(lo + 6 + 2 * s)
                t = ltype
                if t == 9:
                    t = self.u16(st + 2)
                    st = st + self.u32(st + 4)
                if t == 2:
                    subtables.append(st)
            out.append(subtables)
        return out

    def _coverage(self, o: int, g: int):
        fmt = self.u16(o)
        if fmt == 1:
            lo, hi = 0, self.u16(o + 2) - 1
            while lo <= hi:
                mid = (lo + hi) // 2
                v = self.u16(o + 4 + 2 * mid)
                if v == g:
                    return mid
                if v < g:
                    lo = mid + 1
                else:
                    hi = mid - 1
            return None
        for i in range(self.u16(o + 2)):
            rec = o + 4 + 6 * i
            a, b = self.u16(rec), self.u16(rec + 2)
            if a <= g <= b:
                return self.u16(rec + 4) + g - a
        return None

    def _class(self, o: int, g: int) -> int:
        fmt = self.u16(o)
        if fmt == 1:
            start, count = self.u16(o + 2), self.u16(o + 4)
            if start <= g < start + count:
                return self.u16(o + 6 + 2 * (g - start))
            return 0
        for i in range(self.u16(o + 2)):
            rec = o + 4 + 6 * i
            if self.u16(rec) <= g <= self.u16(rec + 2):
                return self.u16(rec + 4)
        return 0

    @staticmethod
    def _vsize(vf: int) -> int:
        return 2 * bin(vf & 0xFF).count("1")

    def _xadv(self, rec: int, vf: int) -> int:
        if not vf & 4:
            return 0
        return self.i16(rec + 2 * bin(vf & 3).count("1"))

    def kern(self, g1: int, g2: int) -> int:
        key = (g1, g2)
        if key in self._kern_cache:
            return self._kern_cache[key]
        # The first matching subtable wins inside a lookup; separate lookups add up.
        value = sum(self._lookup_kern(subtables, g1, g2) for subtables in self._pair_lookups)
        self._kern_cache[key] = value
        return value

    def _lookup_kern(self, subtables: list[int], g1: int, g2: int) -> int:
        for st in subtables:
            fmt = self.u16(st)
            ci = self._coverage(st + self.u16(st + 2), g1)
            if ci is None:
                continue
            vf1, vf2 = self.u16(st + 4), self.u16(st + 6)
            s1, s2 = self._vsize(vf1), self._vsize(vf2)
            if fmt == 1:
                ps = st + self.u16(st + 10 + 2 * ci)
                for k in range(self.u16(ps)):
                    rec = ps + 2 + k * (2 + s1 + s2)
                    if self.u16(rec) == g2:
                        return self._xadv(rec + 2, vf1)
            elif fmt == 2:
                c1 = self._class(st + self.u16(st + 8), g1)
                c2 = self._class(st + self.u16(st + 10), g2)
                rec = st + 16 + (c1 * self.u16(st + 14) + c2) * (s1 + s2)
                return self._xadv(rec, vf1)
        return 0

    # -- layout ----------------------------------------------------------
    def layout(self, text: str, size: float, tracking: float = 0.0):
        """Return ([(glyph, x_px)], width_px) for a single line of text."""
        scale = size / self.upem
        x = 0.0
        out = []
        prev = None
        for ch in text:
            g = self.glyph(ch)
            if prev is not None:
                x += self.kern(prev, g) * scale
            out.append((g, x))
            x += self.advance(g) * scale + tracking
            prev = g
        width = x - tracking if out else 0.0
        return out, width

    def width(self, text: str, size: float, tracking: float = 0.0) -> float:
        return self.layout(text, size, tracking)[1]
