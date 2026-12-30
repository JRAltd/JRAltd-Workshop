"""Programmatic multi-resolution Neon Tech LED matrix .ico generator for CoolLED Studio."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def generate_app_icon(output_path: str | Path = "coolled_icon.ico") -> Path:
    """Generate a crisp multi-size Windows .ico featuring a glowing LED matrix emblem."""
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded dark slate housing with cyan neon rim
    draw.rounded_rectangle(
        [10, 10, size - 11, size - 11],
        radius=44,
        fill=(13, 17, 23, 255),
        outline=(0, 229, 255, 255),
        width=8,
    )
    # Inner LED matrix bezel
    draw.rounded_rectangle(
        [30, 52, size - 31, size - 53],
        radius=20,
        fill=(5, 7, 11, 255),
        outline=(38, 48, 64, 255),
        width=4,
    )

    # 8x5 LED dot-matrix pattern spelling stylized neon "LED" / cyber wave
    cols, rows = 8, 5
    grid = [
        "10011011",
        "10010010",
        "10011010",
        "10010010",
        "11011011",
    ]
    row_colors = [
        (0, 229, 255, 255),    # Cyan
        (0, 229, 255, 255),
        (167, 139, 250, 255),  # Neon Violet
        (255, 0, 255, 255),    # Magenta
        (255, 0, 255, 255),
    ]

    pad_x, pad_y = 48, 72
    step_x = (size - 2 * pad_x) / (cols - 1)
    step_y = (size - 2 * pad_y) / (rows - 1)
    r_dot = 9

    for r in range(rows):
        for c in range(cols):
            cx = int(round(pad_x + c * step_x))
            cy = int(round(pad_y + r * step_y))
            lit = grid[r][c] == "1"
            if lit:
                col = row_colors[r]
                glow = (col[0], col[1], col[2], 70)
                draw.ellipse([cx - r_dot - 4, cy - r_dot - 4, cx + r_dot + 4, cy + r_dot + 4], fill=glow)
                draw.ellipse([cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot], fill=col)
            else:
                draw.ellipse([cx - r_dot + 2, cy - r_dot + 2, cx + r_dot - 2, cy + r_dot - 2], fill=(24, 31, 44, 255))

    out = Path(output_path)
    img.save(
        out,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return out
