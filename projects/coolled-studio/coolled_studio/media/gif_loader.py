"""Multi-frame image & animated GIF/APNG loader for LED matrix displays."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageSequence

from ..protocol.constants import SAFE_MAX_ANIMATION_FRAMES
from .converter import FitMode, HorizontalAlign, VerticalAlign, prepare_image_for_panel


@dataclass
class LoadedMedia:
    """Loaded static image or multi-frame animation ready for preview & upload."""

    frames: list[Image.Image]
    delay_ms: int
    source_name: str
    is_animated: bool
    original_frame_count: int


def load_media_file(
    path: str | Path,
    panel_width: int,
    panel_height: int,
    fit_mode: FitMode = FitMode.CONTAIN,
    h_align: HorizontalAlign = HorizontalAlign.CENTER,
    v_align: VerticalAlign = VerticalAlign.CENTER,
    brightness: float = 1.0,
    contrast: float = 1.0,
    invert: bool = False,
    max_frames: int = SAFE_MAX_ANIMATION_FRAMES,
) -> LoadedMedia:
    """Load PNG/JPG/BMP/WEBP/GIF/APNG and fit every frame to panel dimensions.

    If a GIF has more frames than ``max_frames`` (default 40 for CoolLED firmware
    safety), frames are evenly subsampled and delay is adjusted to preserve speed.
    """
    file_path = Path(path)
    img = Image.open(file_path)

    raw_frames: list[Image.Image] = []
    durations: list[int] = []

    is_animated = bool(getattr(img, "is_animated", False)) and getattr(img, "n_frames", 1) > 1
    if is_animated:
        for frame in ImageSequence.Iterator(img):
            raw_frames.append(frame.convert("RGBA").copy())
            dur = int(frame.info.get("duration", 100) or 100)
            durations.append(max(20, dur))
    else:
        raw_frames.append(img.convert("RGBA").copy())
        durations.append(120)

    original_count = len(raw_frames)
    avg_delay = int(round(sum(durations) / max(1, len(durations))))

    # Subsample evenly if exceeding hardware frame budget
    if len(raw_frames) > max_frames:
        step = len(raw_frames) / max_frames
        indices = [int(i * step) for i in range(max_frames)]
        raw_frames = [raw_frames[i] for i in indices]
        avg_delay = int(round(avg_delay * step))

    prepared = [
        prepare_image_for_panel(
            f,
            panel_width=panel_width,
            panel_height=panel_height,
            fit_mode=fit_mode,
            h_align=h_align,
            v_align=v_align,
            brightness=brightness,
            contrast=contrast,
            invert=invert,
        )
        for f in raw_frames
    ]

    return LoadedMedia(
        frames=prepared,
        delay_ms=max(20, min(5000, avg_delay)),
        source_name=file_path.name,
        is_animated=len(prepared) > 1,
        original_frame_count=original_count,
    )


def save_frames_as_gif(
    frames: list[Image.Image],
    output_path: str | Path,
    delay_ms: int = 120,
    scale: int = 1,
) -> Path:
    """Export LED frames as an animated GIF (optionally upscaled with nearest-neighbor)."""
    if not frames:
        raise ValueError("Cannot save GIF with zero frames")

    out = Path(output_path)
    export_frames: list[Image.Image] = []
    for frame in frames:
        rgb = frame.convert("RGB")
        if scale > 1:
            rgb = rgb.resize(
                (rgb.width * scale, rgb.height * scale),
                Image.Resampling.NEAREST,
            )
        export_frames.append(rgb)

    export_frames[0].save(
        out,
        save_all=True,
        append_images=export_frames[1:],
        duration=max(20, int(delay_ms)),
        loop=0,
    )
    return out
