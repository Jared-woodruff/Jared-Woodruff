#!/usr/bin/env python3
"""Render README.md into tools/preview.html, styled like a GitHub profile page.

    python tools/preview.py
    python -m http.server 8642      (from the repository root)
    open http://localhost:8642/tools/preview.html

The converter handles only what this README uses: raw HTML blocks, paragraphs,
bullet lists, bold text and links, and stops on any other Markdown. Like GitHub, it
links an image to its raw file unless a link or <picture> is around it, and the page
uses the column widths measured on a live profile. Press T, or use the button, to switch between
GitHub's dark and light themes.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return text


def convert(md: str) -> str:
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    out = []
    for block in re.split(r"\n\s*\n", md.strip()):
        block = block.strip()
        if not block:
            continue
        if block.startswith("<"):
            out.append(block)
        elif all(line.startswith("- ") for line in block.splitlines()):
            items = "".join(f"<li>{inline(line[2:])}</li>" for line in block.splitlines())
            out.append(f"<ul>{items}</ul>")
        elif re.search(r"^(#{1,6} |[*+] |\d+\. |> |```|\|)", block, flags=re.M) or "`" in block or "\n- " in block:
            raise ValueError(f"preview.py cannot show this Markdown yet: {block[:60]!r}")
        else:
            out.append(f"<p>{inline(' '.join(block.splitlines()))}</p>")
    page = re.sub(r'(src|srcset)="assets/', r'\1="../assets/', "\n".join(out))
    # GitHub shrinks an image to its height attribute but never enlarges it.
    page = re.sub(r'(<img[^>]*) height="(\d+)"', r'\1 style="height: auto; max-height: \2px"', page)
    parts = re.split(r"(<(?:a|picture)\b.*?</(?:a|picture)>)", page, flags=re.S)
    parts[::2] = [re.sub(r'<img[^>]*src="([^"]+)"[^>]*>', r'<a href="\1">\g<0></a>', part) for part in parts[::2]]
    return "".join(parts)


PAGE = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Preview: Jared-woodruff profile README</title>
<style>
  :root[data-theme="dark"] { --bg:#0d1117; --card:#0d1117; --border:#3d444d; --text:#f0f6fc; --muted:#9198a1; --link:#4493f8; --chip:#151b23; }
  :root[data-theme="light"] { --bg:#ffffff; --card:#ffffff; --border:#d1d9e0; --text:#1f2328; --muted:#59636e; --link:#0969da; --chip:#f6f8fa; }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--text);
         font: 14px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif; }
  header { height: 64px; border-bottom: 1px solid var(--border); background: var(--chip); display: flex; align-items: center; padding: 0 24px; gap: 12px; color: var(--muted); }
  header button { margin-left: auto; background: var(--card); color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 5px 12px; font: inherit; cursor: pointer; }
  .layout { max-width: 1280px; margin: 0 auto; padding: 24px 32px; display: grid; grid-template-columns: 296px minmax(0, 1fr); gap: 24px; }
  .side .avatar { width: 100%; aspect-ratio: 1; border-radius: 50%; border: 1px solid var(--border); background: radial-gradient(circle at 30% 30%, #3FB6F6, #1A3FC4 60%, #0B153B); }
  .side h1 { font-size: 24px; line-height: 1.25; margin: 16px 0 0; font-weight: 600; }
  .side .login { font-size: 20px; color: var(--muted); font-weight: 300; }
  .side p { margin: 16px 0; font-size: 16px; }
  .card { border: 1px solid var(--border); border-radius: 6px; background: var(--card); }
  .card .bar { padding: 8px 16px; border-bottom: 1px solid var(--border); color: var(--muted); font-size: 12px; font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; }
  .markdown-body { padding: 24px; font-size: 16px; line-height: 1.5; word-wrap: break-word; }
  .markdown-body > *:first-child { margin-top: 0 !important; }
  .markdown-body p, .markdown-body ul { margin: 0 0 16px; }
  .markdown-body ul { padding-left: 2em; }
  .markdown-body li + li { margin-top: .25em; }
  .markdown-body a { color: var(--link); text-decoration: none; }
  .markdown-body a:hover { text-decoration: underline; }
  .markdown-body h3 { margin: 24px 0 16px; font-size: 1.25em; line-height: 1.25; }
  .markdown-body sub { font-size: 75%; position: relative; bottom: -.25em; line-height: 0; }
  .markdown-body strong { font-weight: 600; }
  .markdown-body img { max-width: 100%; box-sizing: content-box; border-style: none; vertical-align: middle; }
  .note { max-width: 1280px; margin: 0 auto; padding: 0 32px 48px; color: var(--muted); font-size: 12px; }
  @media (max-width: 1011px) { .layout { grid-template-columns: 256px minmax(0, 1fr); gap: 16px; padding: 24px; } }
  @media (max-width: 767px) { .layout { grid-template-columns: minmax(0, 1fr); padding: 16px; } .side .avatar { width: 64px; } }
</style>
</head>
<body>
<header><strong>Local preview</strong><span>GitHub profile layout, approximate</span>
<button id="theme" type="button">Switch to light theme</button></header>
<div class="layout">
  <aside class="side"><div class="avatar"></div><h1>Jared Woodruff</h1><div class="login">Jared-woodruff</div>
  <p>Wouldn’t it be cool if...</p></aside>
  <main><div class="card"><div class="bar">Jared-woodruff / README.md</div>
  <article class="markdown-body">
%CONTENT%
  </article></div></main>
</div>
<p class="note">Generated by tools/preview.py from README.md. Badges from shields.io load live.</p>
<script>
  const root = document.documentElement, btn = document.getElementById('theme');
  function flip() { const light = root.dataset.theme === 'dark'; root.dataset.theme = light ? 'light' : 'dark';
    btn.textContent = light ? 'Switch to dark theme' : 'Switch to light theme'; }
  btn.addEventListener('click', flip);
  addEventListener('keydown', e => { if (e.key === 't' || e.key === 'T') flip(); });
</script>
</body>
</html>
"""


def main() -> None:
    content = convert((ROOT / "README.md").read_text(encoding="utf-8"))
    out = ROOT / "tools" / "preview.html"
    out.write_text(PAGE.replace("%CONTENT%", content), encoding="utf-8", newline="\n")
    print(f"Wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
