"""CoolLED1248 / JT-Edit ``.jt`` JSON animation & graffiti file codec.

Compatible with CoolLED1248 mobile app exports and browser-based JT-Edit files:
- Static graffiti JSON:
    [{"data": {"pixelWidth": W, "pixelHeight": H, "graffitiData": [...], ...}, "dataType": 1}]
- Multi-frame animation JSON:
    [{"data": {"pixelWidth": W, "pixelHeight": H, "frameNum": N, "delays": ms, "aniData": [...]}, "dataType": 2}]
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .converter import decode_rgb_3plane, encode_rgb_3plane


@dataclass
class JtDocument:
    """Decoded CoolLED1248 .jt file containing 1+ RGB frames."""

    width: int
    height: int
    frames: list[Image.Image]
    delay_ms: int
    is_animation: bool
    raw_bytes: bytes


def load_jt_file(path: str | Path) -> JtDocument:
    """Read and decode a CoolLED1248 ``.jt`` file into PIL RGB frames."""
    file_path = Path(path)
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    entry = raw[0] if isinstance(raw, list) else raw
    data = entry.get("data", entry)

    width = int(data["pixelWidth"])
    height = int(data["pixelHeight"])
    bytes_per_col = (height + 7) // 8
    plane_len = width * bytes_per_col

    if "aniData" in data and data["aniData"] is not None:
        raw_bytes = bytes(int(b) & 0xFF for b in data["aniData"])
        frame_count = max(1, int(data.get("frameNum", 1)))
        delay_ms = max(20, int(data.get("delays", 120)))

        # CoolLED aniData stores all R frames, then all G frames, then all B frames
        total_r = frame_count * plane_len
        r_all = raw_bytes[:total_r]
        g_all = raw_bytes[total_r : 2 * total_r]
        b_all = raw_bytes[2 * total_r : 3 * total_r]

        frames: list[Image.Image] = []
        for idx in range(frame_count):
            start = idx * plane_len
            end = start + plane_len
            frame_bits = (
                r_all[start:end].ljust(plane_len, b"\x00")
                + g_all[start:end].ljust(plane_len, b"\x00")
                + b_all[start:end].ljust(plane_len, b"\x00")
            )
            frames.append(decode_rgb_3plane(frame_bits, width, height))

        return JtDocument(
            width=width,
            height=height,
            frames=frames,
            delay_ms=delay_ms,
            is_animation=len(frames) > 1,
            raw_bytes=raw_bytes,
        )

    if "graffitiData" in data and data["graffitiData"] is not None:
        raw_bytes = bytes(int(b) & 0xFF for b in data["graffitiData"])
        frame = decode_rgb_3plane(raw_bytes, width, height)
        return JtDocument(
            width=width,
            height=height,
            frames=[frame],
            delay_ms=120,
            is_animation=False,
            raw_bytes=raw_bytes,
        )

    raise ValueError(f"Unsupported .jt structure in {file_path.name}: missing aniData/graffitiData")


def save_jt_file(
    frames: list[Image.Image],
    output_path: str | Path,
    delay_ms: int = 120,
    threshold: int = 127,
) -> Path:
    """Export one or more LED frames as a CoolLED1248 / JT-Edit compatible ``.jt`` file."""
    if not frames:
        raise ValueError("At least one frame is required to save a .jt file")

    out = Path(output_path)
    width, height = frames[0].size

    if len(frames) == 1:
        r, g, b = encode_rgb_3plane(frames[0], threshold=threshold)
        payload = [
            {
                "data": {
                    "pixelWidth": width,
                    "pixelHeight": height,
                    "graffitiData": list(r + g + b),
                },
                "dataType": 1,
            }
        ]
    else:
        all_r = bytearray()
        all_g = bytearray()
        all_b = bytearray()
        for frame in frames:
            if frame.size != (width, height):
                frame = frame.resize((width, height), Image.Resampling.NEAREST)
            r, g, b = encode_rgb_3plane(frame, threshold=threshold)
            all_r.extend(r)
            all_g.extend(g)
            all_b.extend(b)
        payload = [
            {
                "data": {
                    "pixelWidth": width,
                    "pixelHeight": height,
                    "frameNum": len(frames),
                    "delays": max(20, int(delay_ms)),
                    "aniData": list(bytes(all_r) + bytes(all_g) + bytes(all_b)),
                },
                "dataType": 2,
            }
        ]

    out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return out
