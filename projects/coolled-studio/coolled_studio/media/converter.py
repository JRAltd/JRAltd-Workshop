"""Pixel-buffer encoders, decoders, and image fit/alignment utilities.

Supports all three CoolLED1248 hardware pixel encodings:
1. RGB_3PLANE: Separate column-major R, G, B 1-bit bitplanes (CoolLEDX / 7-color)
2. MONO_1BIT:  Single column-major 1-bit bitplane (monochrome CoolLED1248)
3. RGB444:     Column-major 12-bit color [R4, (G4 << 4) | B4] (CoolLEDUX)
"""

from __future__ import annotations

from enum import Enum
from typing import Sequence

from PIL import Image, ImageEnhance, ImageOps

from ..protocol.device_type import ColorMode


class FitMode(str, Enum):
    """How source images are fitted onto the target LED matrix dimensions."""

    CONTAIN = "contain"   # Preserve aspect ratio, center on background
    COVER = "cover"       # Preserve aspect ratio, crop to fill entire matrix
    STRETCH = "stretch"   # Stretch to exact matrix width x height
    CROP = "crop"         # Keep native pixel scale, crop/pad with alignment


class HorizontalAlign(str, Enum):
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class VerticalAlign(str, Enum):
    TOP = "top"
    CENTER = "center"
    BOTTOM = "bottom"


def rgb444_quantize(channel: int) -> int:
    """Quantize an 8-bit channel (0..255) into CoolLEDUX's 4-bit curve (0..15)."""
    if channel >= 238:
        return 15
    if channel <= 47:
        return 0
    return ((channel - 47) // 14) + 1


def rgb444_expand(nibble: int) -> int:
    """Expand a 4-bit RGB444 value back to 0..255 for LED preview rendering."""
    n = max(0, min(15, int(nibble)))
    if n == 0:
        return 0
    if n == 15:
        return 255
    return min(255, 47 + (n - 1) * 14 + 7)


def prepare_image_for_panel(
    image: Image.Image,
    panel_width: int,
    panel_height: int,
    fit_mode: FitMode = FitMode.CONTAIN,
    h_align: HorizontalAlign = HorizontalAlign.CENTER,
    v_align: VerticalAlign = VerticalAlign.CENTER,
    bg_rgb: tuple[int, int, int] = (0, 0, 0),
    brightness: float = 1.0,
    contrast: float = 1.0,
    invert: bool = False,
    allow_wider_width: bool = False,
) -> Image.Image:
    """Resize, align, and color-adjust an image for LED panel output.

    When ``allow_wider_width`` is True (used for scrolling text banners), the
    output width may exceed ``panel_width`` while height is fixed to ``panel_height``.
    """
    src = image.convert("RGBA")
    # Flatten transparency over bg_rgb
    bg_layer = Image.new("RGBA", src.size, (*bg_rgb, 255))
    rgb = Image.alpha_composite(bg_layer, src).convert("RGB")

    if invert:
        rgb = ImageOps.invert(rgb)
    if abs(brightness - 1.0) > 1e-3:
        rgb = ImageEnhance.Brightness(rgb).enhance(brightness)
    if abs(contrast - 1.0) > 1e-3:
        rgb = ImageEnhance.Contrast(rgb).enhance(contrast)

    src_w, src_h = rgb.size
    if src_w == 0 or src_h == 0:
        return Image.new("RGB", (panel_width, panel_height), bg_rgb)

    if fit_mode == FitMode.STRETCH:
        return rgb.resize((panel_width, panel_height), Image.Resampling.BILINEAR)

    if fit_mode == FitMode.COVER:
        scale = max(panel_width / src_w, panel_height / src_h)
        new_w = max(1, round(src_w * scale))
        new_h = max(1, round(src_h * scale))
        resized = rgb.resize((new_w, new_h), Image.Resampling.BILINEAR)
        left = (new_w - panel_width) // 2
        top = (new_h - panel_height) // 2
        return resized.crop((left, top, left + panel_width, top + panel_height))

    if fit_mode == FitMode.CONTAIN:
        scale = min(panel_width / src_w, panel_height / src_h)
        new_w = max(1, round(src_w * scale))
        new_h = max(1, round(src_h * scale))
        resample = Image.Resampling.NEAREST if (new_w <= 64 and new_h <= 32) else Image.Resampling.BILINEAR
        resized = rgb.resize((new_w, new_h), resample)
    else:
        resized = rgb

    out_w = max(panel_width, resized.width) if allow_wider_width else panel_width
    out_h = panel_height
    canvas = Image.new("RGB", (out_w, out_h), bg_rgb)

    if h_align == HorizontalAlign.LEFT:
        x_off = 0
    elif h_align == HorizontalAlign.RIGHT:
        x_off = out_w - resized.width
    else:
        x_off = (out_w - resized.width) // 2

    if v_align == VerticalAlign.TOP:
        y_off = 0
    elif v_align == VerticalAlign.BOTTOM:
        y_off = out_h - resized.height
    else:
        y_off = (out_h - resized.height) // 2

    canvas.paste(resized, (x_off, y_off))
    return canvas


def encode_rgb_3plane(
    image: Image.Image,
    threshold: int = 127,
) -> tuple[bytes, bytes, bytes]:
    """Encode an RGB image into separate (R, G, B) column-major 1-bit bitplanes.

    For each column x in [0, width), height rows are packed into ceil(height/8)
    bytes with MSB = top pixel of each 8-row group. Matches CoolLEDX / CoolLED1248.
    """
    rgb = image.convert("RGB")
    width, height = rgb.size
    pixels = rgb.load()
    bytes_per_col = (height + 7) // 8

    plane_r = bytearray()
    plane_g = bytearray()
    plane_b = bytearray()

    for x in range(width):
        for byte_idx in range(bytes_per_col):
            start_y = byte_idx * 8
            bits_in_byte = min(8, height - start_y)
            byte_r = 0
            byte_g = 0
            byte_b = 0
            for bit in range(bits_in_byte):
                r, g, b = pixels[x, start_y + bit]
                shift = 7 - bit
                if r > threshold:
                    byte_r |= 1 << shift
                if g > threshold:
                    byte_g |= 1 << shift
                if b > threshold:
                    byte_b |= 1 << shift
            plane_r.append(byte_r)
            plane_g.append(byte_g)
            plane_b.append(byte_b)

    return bytes(plane_r), bytes(plane_g), bytes(plane_b)


def decode_rgb_3plane(
    data: bytes,
    width: int,
    height: int,
) -> Image.Image:
    """Decode concatenated R+G+B 3-bitplane bytes back into an RGB PIL Image."""
    bytes_per_col = (height + 7) // 8
    plane_len = width * bytes_per_col
    plane_r = data[:plane_len]
    plane_g = data[plane_len : 2 * plane_len]
    plane_b = data[2 * plane_len : 3 * plane_len]

    img = Image.new("RGB", (width, height), (0, 0, 0))
    pixels = img.load()

    for x in range(width):
        for byte_idx in range(bytes_per_col):
            idx = x * bytes_per_col + byte_idx
            br = plane_r[idx] if idx < len(plane_r) else 0
            bg = plane_g[idx] if idx < len(plane_g) else 0
            bb = plane_b[idx] if idx < len(plane_b) else 0
            start_y = byte_idx * 8
            bits_in_byte = min(8, height - start_y)
            for bit in range(bits_in_byte):
                mask = 1 << (7 - bit)
                pixels[x, start_y + bit] = (
                    255 if (br & mask) else 0,
                    255 if (bg & mask) else 0,
                    255 if (bb & mask) else 0,
                )
    return img


def encode_mono_1bit(image: Image.Image, threshold: int = 127) -> bytes:
    """Encode an image into a single column-major 1-bit bitplane (LED on if luma > threshold)."""
    gray = image.convert("L")
    width, height = gray.size
    pixels = gray.load()
    bytes_per_col = (height + 7) // 8

    out = bytearray()
    for x in range(width):
        for byte_idx in range(bytes_per_col):
            start_y = byte_idx * 8
            bits_in_byte = min(8, height - start_y)
            byte_val = 0
            for bit in range(bits_in_byte):
                if pixels[x, start_y + bit] > threshold:
                    byte_val |= 1 << (7 - bit)
            out.append(byte_val)
    return bytes(out)


def decode_mono_1bit(
    data: bytes,
    width: int,
    height: int,
    led_color: tuple[int, int, int] = (255, 64, 64),
) -> Image.Image:
    """Decode a monochrome 1-bit column-major bitplane into an RGB preview image."""
    bytes_per_col = (height + 7) // 8
    img = Image.new("RGB", (width, height), (0, 0, 0))
    pixels = img.load()

    for x in range(width):
        for byte_idx in range(bytes_per_col):
            idx = x * bytes_per_col + byte_idx
            if idx >= len(data):
                break
            byte_val = data[idx]
            start_y = byte_idx * 8
            bits_in_byte = min(8, height - start_y)
            for bit in range(bits_in_byte):
                if byte_val & (1 << (7 - bit)):
                    pixels[x, start_y + bit] = led_color
    return img


def encode_rgb444(image: Image.Image) -> bytes:
    """Encode an RGB image into CoolLEDUX column-major RGB444 bytes."""
    rgb = image.convert("RGB")
    width, height = rgb.size
    pixels = rgb.load()
    out = bytearray(width * height * 2)
    pos = 0
    for x in range(width):
        for y in range(height):
            r, g, b = pixels[x, y]
            out[pos] = rgb444_quantize(r)
            out[pos + 1] = (rgb444_quantize(g) << 4) | rgb444_quantize(b)
            pos += 2
    return bytes(out)


def decode_rgb444(data: bytes, width: int, height: int) -> Image.Image:
    """Decode CoolLEDUX RGB444 column-major bytes back into an RGB PIL Image."""
    img = Image.new("RGB", (width, height), (0, 0, 0))
    pixels = img.load()
    pos = 0
    total = len(data)
    for x in range(width):
        for y in range(height):
            if pos + 1 >= total:
                return img
            r4 = data[pos] & 0x0F
            gb = data[pos + 1]
            g4 = (gb >> 4) & 0x0F
            b4 = gb & 0x0F
            pixels[x, y] = (rgb444_expand(r4), rgb444_expand(g4), rgb444_expand(b4))
            pos += 2
    return img


def encode_frame(
    image: Image.Image,
    color_mode: ColorMode,
    threshold: int = 127,
) -> bytes:
    """Encode a single panel-sized image according to ``color_mode``."""
    if color_mode == ColorMode.RGB444:
        return encode_rgb444(image)
    if color_mode == ColorMode.MONO_1BIT:
        return encode_mono_1bit(image, threshold=threshold)
    r, g, b = encode_rgb_3plane(image, threshold=threshold)
    return r + g + b


def encode_animation_frames(
    frames: Sequence[Image.Image],
    color_mode: ColorMode,
    threshold: int = 127,
) -> bytes:
    """Encode multiple equal-sized animation frames for wire transmission.

    For RGB_3PLANE (CoolLEDX / CoolLED1248), hardware expects all Red frames
    concatenated, followed by all Green frames, followed by all Blue frames.
    For MONO_1BIT and RGB444, frames are concatenated sequentially.
    """
    if color_mode == ColorMode.RGB_3PLANE:
        all_r = bytearray()
        all_g = bytearray()
        all_b = bytearray()
        for frame in frames:
            r, g, b = encode_rgb_3plane(frame, threshold=threshold)
            all_r.extend(r)
            all_g.extend(g)
            all_b.extend(b)
        return bytes(all_r) + bytes(all_g) + bytes(all_b)

    out = bytearray()
    for frame in frames:
        out.extend(encode_frame(frame, color_mode=color_mode, threshold=threshold))
    return bytes(out)


def simulate_hardware_quantization(
    image: Image.Image,
    color_mode: ColorMode,
    threshold: int = 127,
) -> Image.Image:
    """Round-trip an image through the selected hardware encoding for accurate preview."""
    w, h = image.size
    encoded = encode_frame(image, color_mode=color_mode, threshold=threshold)
    if color_mode == ColorMode.RGB444:
        return decode_rgb444(encoded, w, h)
    if color_mode == ColorMode.MONO_1BIT:
        return decode_mono_1bit(encoded, w, h)
    return decode_rgb_3plane(encoded, w, h)
