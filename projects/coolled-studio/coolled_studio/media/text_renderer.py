"""Text-to-LED-bitmap renderer with inline color tags, rainbow mode, and font discovery.

Supports inline color markup like:
    <#00FFFF>COOL<#FF00FF>LED <#FFFF00>1248
or standard solid color / rainbow gradient per character.
"""

from __future__ import annotations

import colorsys
import os
import re
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

from .converter import HorizontalAlign, VerticalAlign

_COLOR_TAG_RE = re.compile(r"<(#[0-9a-fA-F]{6}|[a-zA-Z]+)>")

# Candidate system font directories on Windows, Linux, and macOS
_FONT_DIRS: tuple[Path, ...] = (
    Path("C:/Windows/Fonts"),
    Path("/usr/share/fonts/truetype"),
    Path("/usr/share/fonts"),
    Path("/System/Library/Fonts"),
    Path("/Library/Fonts"),
)

_PREFERRED_FONT_NAMES: tuple[str, ...] = (
    "consola.ttf",
    "consolab.ttf",
    "segoeui.ttf",
    "segoeuib.ttf",
    "arial.ttf",
    "arialbd.ttf",
    "impact.ttf",
    "lucon.ttf",
    "verdana.ttf",
    "DejaVuSans-Bold.ttf",
    "DejaVuSansMono-Bold.ttf",
    "DejaVuSans.ttf",
    "LiberationSans-Bold.ttf",
    "FreeSansBold.ttf",
)


def discover_system_fonts() -> list[tuple[str, str]]:
    """Return a deduplicated sorted list of ``(display_name, path)`` system TTF/OTF fonts."""
    found: dict[str, str] = {}
    for root in _FONT_DIRS:
        if not root.exists():
            continue
        try:
            for dirpath, _, filenames in os.walk(root):
                for fname in filenames:
                    lower = fname.lower()
                    if lower.endswith((".ttf", ".otf")):
                        full = os.path.join(dirpath, fname)
                        label = Path(fname).stem
                        if label not in found:
                            found[label] = full
        except OSError:
            continue

    preferred_items: list[tuple[str, str]] = []
    other_items: list[tuple[str, str]] = []
    pref_stems = {Path(n).stem.lower(): i for i, n in enumerate(_PREFERRED_FONT_NAMES)}

    for label, path in found.items():
        if label.lower() in pref_stems:
            preferred_items.append((label, path))
        else:
            other_items.append((label, path))

    preferred_items.sort(key=lambda item: pref_stems[item[0].lower()])
    other_items.sort(key=lambda item: item[0].lower())
    return [("Built-in Pixel Default", "")] + preferred_items + other_items[:80]


def load_font(font_path: str | None, font_size: int) -> ImageFont.ImageFont:
    """Load a TrueType/OpenType font at ``font_size`` with safe fallback."""
    size = max(6, int(font_size))
    if font_path:
        try:
            return ImageFont.truetype(font_path, size)
        except OSError:
            pass

    for _, candidate in discover_system_fonts():
        if candidate:
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                continue

    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def parse_colored_segments(
    text: str,
    default_color: str = "#00FFFF",
) -> list[tuple[tuple[int, int, int], str]]:
    """Parse inline ``<#RRGGBB>`` / ``<red>`` tags into ``(rgb, substring)`` pairs."""
    default_rgb = _safe_rgb(default_color, (0, 255, 255))
    segments: list[tuple[tuple[int, int, int], str]] = []
    current_rgb = default_rgb
    pos = 0

    for match in _COLOR_TAG_RE.finditer(text):
        start, end = match.span()
        if start > pos:
            segments.append((current_rgb, text[pos:start]))
        tag_color = match.group(1)
        current_rgb = _safe_rgb(tag_color, current_rgb)
        pos = end

    if pos < len(text):
        segments.append((current_rgb, text[pos:]))

    return segments or [(default_rgb, "")]


def _safe_rgb(color_str: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    try:
        rgb = ImageColor.getrgb(color_str)
        return (rgb[0], rgb[1], rgb[2])
    except ValueError:
        return fallback


def _rainbow_rgb(index: int, total: int) -> tuple[int, int, int]:
    hue = (index / max(1, total)) % 1.0
    r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
    return (int(r * 255), int(g * 255), int(b * 255))


def render_text_banner(
    text: str,
    panel_width: int,
    panel_height: int,
    font_path: str | None = None,
    font_size: int | None = None,
    color: str = "#00FFFF",
    bg_color: str = "#000000",
    rainbow: bool = False,
    bold_stroke: int = 0,
    h_align: HorizontalAlign = HorizontalAlign.CENTER,
    v_align: VerticalAlign = VerticalAlign.CENTER,
    allow_scroll_overflow: bool = True,
) -> Image.Image:
    """Render styled text into a crisp RGB image sized for the LED panel.

    If ``allow_scroll_overflow`` is True and the rendered text is wider than
    ``panel_width``, the returned image expands horizontally so the LED panel
    can scroll the full message smoothly.
    """
    bg_rgb = _safe_rgb(bg_color, (0, 0, 0))
    effective_size = font_size if font_size else max(8, panel_height - 2)
    font = load_font(font_path, effective_size)

    if rainbow:
        plain = _COLOR_TAG_RE.sub("", text)
        non_space = max(1, sum(1 for ch in plain if not ch.isspace()))
        segments: list[tuple[tuple[int, int, int], str]] = []
        color_idx = 0
        for ch in plain:
            if ch.isspace():
                segments.append((_safe_rgb(color, (255, 255, 255)), ch))
            else:
                segments.append((_rainbow_rgb(color_idx, non_space), ch))
                color_idx += 1
    else:
        segments = parse_colored_segments(text, default_color=color)

    # Measure total width and bounding box using a scratch draw surface
    scratch = Image.new("RGB", (4096, max(64, panel_height * 3)), bg_rgb)
    draw = ImageDraw.Draw(scratch)

    x_cursor = 0
    min_top = 10_000
    max_bottom = 0
    drawn_any = False

    for seg_rgb, seg_text in segments:
        if not seg_text:
            continue
        bbox = draw.textbbox(
            (x_cursor, 0),
            seg_text,
            font=font,
            stroke_width=bold_stroke,
        )
        draw.text(
            (x_cursor, 0),
            seg_text,
            fill=seg_rgb,
            font=font,
            stroke_width=bold_stroke,
            stroke_fill=seg_rgb,
        )
        advance = draw.textlength(seg_text, font=font)
        x_cursor += max(int(round(advance)), bbox[2] - x_cursor)
        min_top = min(min_top, bbox[1])
        max_bottom = max(max_bottom, bbox[3])
        drawn_any = True

    if not drawn_any or x_cursor <= 0:
        return Image.new("RGB", (panel_width, panel_height), bg_rgb)

    glyph_h = max(1, max_bottom - min_top)
    cropped = scratch.crop((0, max(0, min_top), x_cursor, max(1, max_bottom)))

    # If the glyph height exceeds the panel height, scale down cleanly to fit height
    if glyph_h > panel_height:
        scale = panel_height / glyph_h
        new_w = max(1, int(round(cropped.width * scale)))
        cropped = cropped.resize((new_w, panel_height), Image.Resampling.BILINEAR)

    if allow_scroll_overflow and cropped.width > panel_width:
        # Add slight trailing padding so wrap-around scrolling has breathing room
        out_w = cropped.width + 4
        canvas = Image.new("RGB", (out_w, panel_height), bg_rgb)
        x_off = 2
    else:
        out_w = panel_width
        canvas = Image.new("RGB", (out_w, panel_height), bg_rgb)
        if h_align == HorizontalAlign.LEFT:
            x_off = 0
        elif h_align == HorizontalAlign.RIGHT:
            x_off = out_w - cropped.width
        else:
            x_off = (out_w - cropped.width) // 2

    if v_align == VerticalAlign.TOP:
        y_off = 0
    elif v_align == VerticalAlign.BOTTOM:
        y_off = panel_height - cropped.height
    else:
        y_off = (panel_height - cropped.height) // 2

    canvas.paste(cropped, (x_off, y_off))
    return canvas
