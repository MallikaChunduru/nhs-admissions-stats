"""Shared terminal-capture renderer: turns REAL command stdout into a PNG.

Only renders text that a command actually produced. Nothing is fabricated.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def run(cmd: list[str], cwd: Path, timeout: int = 300) -> list[str]:
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    out = (p.stderr or "") + (p.stdout or "")
    return ANSI.sub("", out).splitlines()


def render(blocks, out_path: Path, width: int = 104, max_lines: int = 40,
           highlight=None, size: int = 15) -> None:
    """blocks: list of (prompt_string, [real output lines])."""
    lines: list[tuple[str, str]] = []
    for prompt, output in blocks:
        for pl in prompt if isinstance(prompt, list) else [prompt]:
            lines.append(("prompt", pl))
        body: list[str] = []
        for raw in output:
            rest = raw.rstrip("\n")
            while len(rest) > width:
                body.append(rest[:width])
                rest = rest[width:]
            body.append(rest)
        if len(body) > max_lines:
            keep = max_lines - 1
            head, tail = body[: keep // 2], body[-(keep - keep // 2):]
            omitted = len(body) - len(head) - len(tail)
            body = head + [f"[... {omitted} lines omitted from this screenshot ...]"] + tail
        lines.extend(("out", b) for b in body)

    font = ImageFont.truetype(MONO, size)
    bold = ImageFont.truetype(MONO_BOLD, size)
    ch_w = font.getlength("M" * 10) / 10  # advance width, not glyph ink box
    line_h, pad, bar_h = int(size * 1.6), 18, 34
    img_w = int(pad * 2 + ch_w * (width + 1))
    img_h = bar_h + pad * 2 + line_h * len(lines)

    img = Image.new("RGB", (img_w, img_h), "#0d1117")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, img_w, bar_h), fill="#161b22")
    for i, color in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
        cx = 18 + i * 22
        d.ellipse((cx, bar_h // 2 - 6, cx + 12, bar_h // 2 + 6), fill=color)

    y = bar_h + pad
    for kind, text in lines:
        fill, fnt = "#9da5b4", font
        if kind == "prompt":
            fill, fnt = "#7ee787", bold
        elif text.startswith("[..."):
            fill = "#6e7681"
        elif highlight:
            for pat, col in highlight:
                if pat in text:
                    fill, fnt = col, bold
                    break
        d.text((pad, y), text, font=fnt, fill=fill)
        y += line_h
    img.save(out_path, optimize=True)
