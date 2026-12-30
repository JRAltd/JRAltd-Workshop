"""Built-in library of premade static & animated LED designs (CoolLED1248-style gallery).

Every design is procedurally generated to fit the active panel's exact
(width, height) cleanly — from compact 12x48 / 16x32 strips up to 32x128 banners —
and stays well within CoolLED1248's safe 40-frame firmware animation limit.
"""

from __future__ import annotations

import colorsys
import math
from dataclasses import dataclass
from typing import Callable

from PIL import Image, ImageDraw

from .text_renderer import load_font


@dataclass(frozen=True)
class PremadeDesignInfo:
    """Metadata describing a premade LED gallery item."""

    id: str
    name: str
    category: str  # "Eyes & Faces", "Effects", "Retro & Fun", "Signs & Badges"
    description: str
    delay_ms: int
    frame_count: int
    generator: Callable[[int, int], list[Image.Image]]


def _hsv_rgb(h: float, s: float = 1.0, v: float = 1.0) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return (int(r * 255), int(g * 255), int(b * 255))


def _new_frame(w: int, h: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (w, h), (0, 0, 0))
    return img, ImageDraw.Draw(img)


# ---------------------------------------------------------------------------
# 1. Devil Eyes (Blinking & Glancing Crimson/Amber Eyes — iconic CoolLED look)
# ---------------------------------------------------------------------------
def gen_devil_eyes(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    # (pupil_dx, blink_ratio 0=open..1=closed)
    sequence = [
        (0, 0.0), (0, 0.0), (-2, 0.0), (-2, 0.0),
        (0, 0.0), (2, 0.0), (2, 0.0), (0, 0.0),
        (0, 0.45), (0, 0.9), (0, 0.45), (0, 0.0),
    ]
    cx_left = max(6, width // 4)
    cx_right = min(width - 7, (3 * width) // 4)
    cy = height // 2
    eye_rx = max(4, min(width // 6, int(height * 0.72)))
    eye_ry = max(3, int(height * 0.42))

    for dx, blink in sequence:
        img, draw = _new_frame(width, height)
        open_ry = max(1, int(round(eye_ry * (1.0 - blink))))
        for side, cx in ((-1, cx_left), (1, cx_right)):
            # Slanted fierce devil-eye polygon
            pts = [
                (cx - eye_rx, cy - int(open_ry * (0.2 if side == 1 else 0.95))),
                (cx, cy - open_ry),
                (cx + eye_rx, cy - int(open_ry * (0.95 if side == 1 else 0.2))),
                (cx + int(eye_rx * 0.75), cy + open_ry),
                (cx - int(eye_rx * 0.75), cy + open_ry),
            ]
            draw.polygon(pts, fill=(255, 0, 0))
            if blink < 0.7:
                # Glowing amber/yellow inner slit pupil
                px = cx + dx
                pr_x = max(1, eye_rx // 5)
                pr_y = max(1, open_ry - 1)
                draw.ellipse([px - pr_x, cy - pr_y, px + pr_x, cy + pr_y], fill=(255, 255, 0))
                draw.point((px, cy), fill=(0, 0, 0))
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 2. Friendly Winking Cyber Eyes (Cyan glowing eyes with happy wink)
# ---------------------------------------------------------------------------
def gen_cyber_eyes(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    # (left_wink, right_wink, shift_x)
    seq = [
        (False, False, 0), (False, False, 0), (False, False, -2),
        (False, False, 2), (False, False, 0), (False, True, 0),
        (False, True, 0), (False, False, 0), (True, True, 0),
        (False, False, 0),
    ]
    cx_l = max(5, width // 4)
    cx_r = min(width - 6, (3 * width) // 4)
    cy = height // 2
    rx = max(3, min(width // 7, int(height * 0.48)))
    ry = max(3, int(height * 0.38))

    for lw, rw, sx in seq:
        img, draw = _new_frame(width, height)
        for wink, cx in ((lw, cx_l), (rw, cx_r)):
            if wink:
                draw.arc([cx - rx, cy - ry // 2, cx + rx, cy + ry], 190, 350, fill=(0, 255, 255), width=2)
            else:
                draw.rounded_rectangle([cx - rx + sx, cy - ry, cx + rx + sx, cy + ry], radius=max(2, ry // 2), fill=(0, 255, 255))
                draw.rectangle([cx - 1 + sx, cy - 1, cx + 1 + sx, cy + 1], fill=(255, 255, 255))
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 3. Rainbow Music Equalizer (Bouncing spectrum bars)
# ---------------------------------------------------------------------------
def gen_music_equalizer(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    n_frames = 16
    bar_w = max(2, width // 16)
    gap = 1
    stride = bar_w + gap
    num_bars = max(4, width // stride)
    x_start = (width - num_bars * stride + gap) // 2

    for f in range(n_frames):
        img, draw = _new_frame(width, height)
        phase = (f / n_frames) * 2.0 * math.pi
        for b in range(num_bars):
            wave = 0.5 + 0.45 * math.sin(phase + b * 0.75) * math.cos(phase * 0.5 - b * 0.35)
            bar_h = max(2, min(height - 1, int(round(wave * (height - 1)))))
            bx = x_start + b * stride
            col = _hsv_rgb((b / num_bars + f / n_frames) % 1.0)
            draw.rectangle([bx, height - bar_h, bx + bar_w - 1, height - 1], fill=col)
            # Peak white cap
            peak_y = max(0, height - bar_h - 1)
            draw.rectangle([bx, peak_y, bx + bar_w - 1, peak_y], fill=(255, 255, 255))
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 4. Neon Heartbeat (Pulsing heart + live EKG pulse line)
# ---------------------------------------------------------------------------
def gen_heartbeat(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    n_frames = 14
    heart_cx = max(7, min(width // 5, 12))
    cy = height // 2

    def _draw_heart(draw: ImageDraw.ImageDraw, cx: int, cy_: int, scale: float, color: tuple[int, int, int]) -> None:
        r = max(2, int(round(min(height * 0.28, 5) * scale)))
        draw.ellipse([cx - 2 * r, cy_ - r, cx, cy_ + r], fill=color)
        draw.ellipse([cx, cy_ - r, cx + 2 * r, cy_ + r], fill=color)
        draw.polygon([(cx - 2 * r, cy_), (cx + 2 * r, cy_), (cx, cy_ + 2 * r + 1)], fill=color)

    ekg_start = heart_cx + max(6, height // 2)
    ekg_len = max(8, width - ekg_start - 2)
    spike_pattern = [0, 0, -1, 0, 1, -4, 3, -1, 0, 0]

    for f in range(n_frames):
        img, draw = _new_frame(width, height)
        pulse = 1.2 if f in (2, 3, 6) else 0.9
        h_col = (255, 0, 255) if f in (2, 3) else (255, 0, 0)
        _draw_heart(draw, heart_cx, cy - 1, pulse, h_col)

        # Scrolling EKG line
        head = int((f / n_frames) * ekg_len)
        prev_pt = None
        for i in range(ekg_len):
            x = ekg_start + i
            dist = (i - head) % ekg_len
            dy = spike_pattern[dist] if dist < len(spike_pattern) else 0
            y = max(1, min(height - 2, cy + dy))
            if prev_pt is not None:
                line_col = (0, 255, 255) if dist < len(spike_pattern) else (0, 255, 0)
                draw.line([prev_pt, (x, y)], fill=line_col)
            prev_pt = (x, y)
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 5. Matrix Digital Rain (Cascading neon green code columns)
# ---------------------------------------------------------------------------
def gen_matrix_rain(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    n_frames = 16
    # Deterministic per-column offset & speed
    col_step = 2 if width >= 48 else 1
    cols = list(range(0, width, col_step))

    for f in range(n_frames):
        img, draw = _new_frame(width, height)
        for idx, x in enumerate(cols):
            speed = 1 + (idx % 3)
            offset = (idx * 7) % (height + 8)
            head_y = (offset + f * speed) % (height + 8) - 4
            tail = 4 + (idx % 4)
            for t in range(tail):
                y = head_y - t
                if 0 <= y < height:
                    col = (255, 255, 255) if t == 0 else (0, 255, 0)
                    draw.point((x, y), fill=col)
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 6. Retro Arcade Chase (Chomping yellow runner + pellets + cyan ghost)
# ---------------------------------------------------------------------------
def gen_arcade_chase(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    n_frames = 16
    cy = height // 2
    r = max(3, min(6, height // 2 - 2))

    for f in range(n_frames):
        img, draw = _new_frame(width, height)
        pac_x = int(((f + 0.5) / n_frames) * (width + r * 2)) - r
        ghost_x = (pac_x - max(12, width // 4)) % (width + r * 2) - r

        # Pellets ahead of runner
        for px in range(4, width - 2, 6):
            if px > pac_x + r:
                draw.rectangle([px, cy - 1, px + 1, cy], fill=(255, 255, 255))

        # Chomping Pac character
        mouth_open = (f % 2) == 0
        start_a, end_a = (35, 325) if mouth_open else (5, 355)
        draw.pieslice([pac_x - r, cy - r, pac_x + r, cy + r], start=start_a, end=end_a, fill=(255, 255, 0))

        # Trailing cyan/magenta ghost
        g_col = (0, 255, 255) if (f // 2) % 2 == 0 else (255, 0, 255)
        draw.ellipse([ghost_x - r, cy - r, ghost_x + r, cy + r // 2], fill=g_col)
        draw.rectangle([ghost_x - r, cy - 1, ghost_x + r, cy + r - 1], fill=g_col)
        draw.point((ghost_x - 1, cy - 1), fill=(255, 255, 255))
        draw.point((ghost_x + 2, cy - 1), fill=(255, 255, 255))
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 7. Neon Fireworks (Multi-color exploding starbursts)
# ---------------------------------------------------------------------------
def gen_fireworks(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    n_frames = 16
    bursts = [
        (width // 4, height // 2, 0, (255, 0, 255)),
        ((3 * width) // 4, height // 2, 5, (0, 255, 255)),
        (width // 2, max(4, height // 2 - 1), 10, (255, 255, 0)),
    ]
    max_r = max(4, min(height // 2, width // 6))

    for f in range(n_frames):
        img, draw = _new_frame(width, height)
        for bx, by, start_f, col in bursts:
            age = (f - start_f) % n_frames
            if age < 3:
                # Rising rocket spark
                ry = height - 1 - int((age / 3.0) * (height - 1 - by))
                draw.point((bx, ry), fill=(255, 255, 255))
            elif age < 10:
                rad = ((age - 2) / 7.0) * max_r
                for k in range(8):
                    ang = k * (math.pi / 4.0) + age * 0.12
                    px = int(round(bx + math.cos(ang) * rad))
                    py = int(round(by + math.sin(ang) * rad))
                    if 0 <= px < width and 0 <= py < height:
                        spark_col = (255, 255, 255) if age == 3 else col
                        draw.point((px, py), fill=spark_col)
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 8. Rainbow Plasma Wave (Smooth diagonal RGB ribbon)
# ---------------------------------------------------------------------------
def gen_rainbow_wave(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    n_frames = 16
    for f in range(n_frames):
        img = Image.new("RGB", (width, height), (0, 0, 0))
        pixels = img.load()
        shift = f / n_frames
        for x in range(width):
            for y in range(height):
                wave_y = height / 2.0 + (height * 0.34) * math.sin((x / max(6, width / 2.5)) * math.pi + shift * 2.0 * math.pi)
                if abs(y - wave_y) <= max(1.8, height * 0.18):
                    pixels[x, y] = _hsv_rgb((x / max(1, width) + shift) % 1.0)
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 9. Cyber Fire / Flames (Animated rising retro pixel flames)
# ---------------------------------------------------------------------------
def gen_neon_flames(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    n_frames = 12
    for f in range(n_frames):
        img = Image.new("RGB", (width, height), (0, 0, 0))
        pixels = img.load()
        phase = (f / n_frames) * 2.0 * math.pi
        for x in range(width):
            flame_h = int(
                round(
                    height * (0.45 + 0.38 * abs(math.sin(x * 0.35 + phase) * math.cos(x * 0.17 - phase * 1.5)))
                )
            )
            flame_h = max(2, min(height, flame_h))
            for dy in range(flame_h):
                y = height - 1 - dy
                ratio = dy / max(1, flame_h - 1)
                if ratio < 0.35:
                    pixels[x, y] = (255, 255, 0)
                elif ratio < 0.78:
                    pixels[x, y] = (255, 0, 0)
                else:
                    pixels[x, y] = (255, 0, 255) if (x + f) % 3 == 0 else (255, 0, 0)
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 10. Police / Emergency Strobe Lightbar
# ---------------------------------------------------------------------------
def gen_strobe_lightbar(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    half = width // 2
    # Alternating triple-flash red left / blue right
    pattern = [
        ("R", ""), ("", ""), ("R", ""), ("", ""),
        ("", "B"), ("", ""), ("", "B"), ("", ""),
        ("R", "B"), ("", ""),
    ]
    for left_c, right_c in pattern:
        img, draw = _new_frame(width, height)
        if left_c == "R":
            draw.rectangle([1, 1, half - 2, height - 2], fill=(255, 0, 0))
            draw.rectangle([3, 3, half - 4, height - 4], outline=(255, 255, 255))
        if right_c == "B":
            draw.rectangle([half + 1, 1, width - 2, height - 2], fill=(0, 0, 255))
            draw.rectangle([half + 3, 3, width - 4, height - 4], outline=(0, 255, 255))
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 11. Animated Neon Chevrons / Turn Signal Arrows
# ---------------------------------------------------------------------------
def gen_neon_arrows(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    n_frames = 12
    cy = height // 2
    arm = max(3, height // 2 - 2)
    spacing = max(8, arm * 2 + 2)

    for f in range(n_frames):
        img, draw = _new_frame(width, height)
        offset = int((f / n_frames) * spacing)
        for base_x in range(-spacing + offset, width + spacing, spacing):
            col = (0, 255, 0) if ((base_x // spacing) % 2 == 0) else (0, 255, 255)
            draw.line([(base_x - arm, cy - arm), (base_x, cy), (base_x - arm, cy + arm)], fill=col, width=2)
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# 12. Neon OPEN Sign (Flashing border + bright OPEN lettering)
# ---------------------------------------------------------------------------
def gen_open_sign(width: int, height: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    font = load_font(None, max(8, height - 5))
    label = "OPEN"
    n_frames = 8

    for f in range(n_frames):
        img, draw = _new_frame(width, height)
        border_col = (255, 0, 255) if (f % 2 == 0) else (0, 255, 255)
        draw.rectangle([0, 0, width - 1, height - 1], outline=border_col)
        # Running corner dots
        for x in range(f % 4, width, 4):
            draw.point((x, 0), fill=(255, 255, 0))
            draw.point((width - 1 - x, height - 1), fill=(255, 255, 0))

        bbox = draw.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx = (width - tw) // 2 - bbox[0]
        ty = (height - th) // 2 - bbox[1]
        text_col = (0, 255, 0) if f != 5 else (255, 255, 255)
        draw.text((tx, ty), label, fill=text_col, font=font)
        frames.append(img)
    return frames


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------
PREMADE_DESIGNS: tuple[PremadeDesignInfo, ...] = (
    PremadeDesignInfo(
        id="devil-eyes",
        name="Devil Eyes",
        category="Eyes & Faces",
        description="Fierce crimson eyes glancing side-to-side with a smooth blink.",
        delay_ms=150,
        frame_count=12,
        generator=gen_devil_eyes,
    ),
    PremadeDesignInfo(
        id="cyber-eyes",
        name="Cyber Wink Eyes",
        category="Eyes & Faces",
        description="Glowing cyan robotic eyes that look around and wink.",
        delay_ms=180,
        frame_count=10,
        generator=gen_cyber_eyes,
    ),
    PremadeDesignInfo(
        id="music-eq",
        name="Rainbow Equalizer",
        category="Effects",
        description="Bouncing full-spectrum music bars with white peak caps.",
        delay_ms=90,
        frame_count=16,
        generator=gen_music_equalizer,
    ),
    PremadeDesignInfo(
        id="heartbeat",
        name="Neon Heartbeat",
        category="Effects",
        description="Pulsing neon heart with a live scrolling EKG trace.",
        delay_ms=100,
        frame_count=14,
        generator=gen_heartbeat,
    ),
    PremadeDesignInfo(
        id="matrix-rain",
        name="Matrix Digital Rain",
        category="Effects",
        description="Cascading emerald green digital rain streaks.",
        delay_ms=95,
        frame_count=16,
        generator=gen_matrix_rain,
    ),
    PremadeDesignInfo(
        id="arcade-chase",
        name="Retro Arcade Chase",
        category="Retro & Fun",
        description="Chomping yellow runner eating pellets chased by a neon ghost.",
        delay_ms=105,
        frame_count=16,
        generator=gen_arcade_chase,
    ),
    PremadeDesignInfo(
        id="fireworks",
        name="Neon Fireworks",
        category="Retro & Fun",
        description="Launching sparks bursting into colorful pixel starbursts.",
        delay_ms=110,
        frame_count=16,
        generator=gen_fireworks,
    ),
    PremadeDesignInfo(
        id="rainbow-wave",
        name="Rainbow Plasma Wave",
        category="Effects",
        description="Flowing rainbow sine ribbon sweeping across the LED strip.",
        delay_ms=85,
        frame_count=16,
        generator=gen_rainbow_wave,
    ),
    PremadeDesignInfo(
        id="neon-flames",
        name="Pixel Flames",
        category="Effects",
        description="Flickering hot yellow-red-magenta arcade fire animation.",
        delay_ms=95,
        frame_count=12,
        generator=gen_neon_flames,
    ),
    PremadeDesignInfo(
        id="strobe-bar",
        name="Red / Blue Strobe",
        category="Signs & Badges",
        description="Alternating dual-zone red & blue emergency lightbar flash.",
        delay_ms=110,
        frame_count=10,
        generator=gen_strobe_lightbar,
    ),
    PremadeDesignInfo(
        id="neon-arrows",
        name="Neon Chevrons",
        category="Signs & Badges",
        description="Scrolling glowing green & cyan directional arrows.",
        delay_ms=90,
        frame_count=12,
        generator=gen_neon_arrows,
    ),
    PremadeDesignInfo(
        id="open-sign",
        name="Neon OPEN Sign",
        category="Signs & Badges",
        description="Flashing marquee border with bright glowing OPEN text.",
        delay_ms=150,
        frame_count=8,
        generator=gen_open_sign,
    ),
)


def get_premade_design(design_id: str) -> PremadeDesignInfo:
    for d in PREMADE_DESIGNS:
        if d.id == design_id:
            return d
    raise KeyError(f"Unknown premade design: {design_id}")


def render_premade_design(
    design_id: str,
    panel_width: int,
    panel_height: int,
) -> tuple[PremadeDesignInfo, list[Image.Image]]:
    """Generate the frames for ``design_id`` sized to ``(panel_width, panel_height)``."""
    info = get_premade_design(design_id)
    frames = info.generator(panel_width, panel_height)
    return info, frames
