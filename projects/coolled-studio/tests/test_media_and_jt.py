"""Tests for pixel encoders/decoders, text renderer, GIF loader, and .jt codec."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from coolled_studio.media.converter import (
    FitMode,
    decode_mono_1bit,
    decode_rgb444,
    decode_rgb_3plane,
    encode_animation_frames,
    encode_mono_1bit,
    encode_rgb444,
    encode_rgb_3plane,
    prepare_image_for_panel,
)
from coolled_studio.media.gif_loader import load_media_file, save_frames_as_gif
from coolled_studio.media.jt_format import load_jt_file, save_jt_file
from coolled_studio.media.text_renderer import parse_colored_segments, render_text_banner
from coolled_studio.protocol.device_type import ColorMode


def test_rgb_3plane_roundtrip_16x64_and_12x48():
    for width, height in [(64, 16), (48, 12)]:
        img = Image.new("RGB", (width, height), (0, 0, 0))
        img.putpixel((0, 0), (255, 0, 0))
        img.putpixel((1, 7), (0, 255, 0))
        img.putpixel((width - 1, height - 1), (0, 0, 255))
        img.putpixel((10, height // 2), (255, 255, 255))

        r, g, b = encode_rgb_3plane(img)
        bytes_per_col = (height + 7) // 8
        assert len(r) == width * bytes_per_col
        decoded = decode_rgb_3plane(r + g + b, width, height)

        assert decoded.getpixel((0, 0)) == (255, 0, 0)
        assert decoded.getpixel((1, 7)) == (0, 255, 0)
        assert decoded.getpixel((width - 1, height - 1)) == (0, 0, 255)
        assert decoded.getpixel((10, height // 2)) == (255, 255, 255)


def test_mono_1bit_and_rgb444_roundtrip():
    img = Image.new("RGB", (32, 16), (0, 0, 0))
    img.putpixel((2, 3), (255, 255, 255))
    img.putpixel((20, 14), (255, 0, 128))

    mono = encode_mono_1bit(img, threshold=100)
    assert len(mono) == 32 * 2
    mono_dec = decode_mono_1bit(mono, 32, 16)
    assert mono_dec.getpixel((2, 3)) != (0, 0, 0)
    assert mono_dec.getpixel((0, 0)) == (0, 0, 0)

    rgb444 = encode_rgb444(img)
    assert len(rgb444) == 32 * 16 * 2
    rgb444_dec = decode_rgb444(rgb444, 32, 16)
    assert rgb444_dec.getpixel((2, 3)) == (255, 255, 255)
    assert rgb444_dec.getpixel((20, 14))[0] == 255
    assert rgb444_dec.getpixel((20, 14))[1] == 0
    assert rgb444_dec.getpixel((20, 14))[2] > 80


def test_text_color_tags_and_banner_rendering():
    segs = parse_colored_segments("<#FF0000>HI <#00FF00>LED", default_color="#FFFFFF")
    assert segs == [((255, 0, 0), "HI "), ((0, 255, 0), "LED")]

    banner = render_text_banner("HELLO COOLLED STUDIO", 64, 16, rainbow=True)
    assert banner.height == 16
    assert banner.width >= 64
    # Must contain lit pixels
    assert banner.getbbox() is not None


def test_gif_load_and_subsampling(tmp_path: Path):
    frames = []
    for i in range(50):
        f = Image.new("RGB", (32, 16), (0, 0, 0))
        f.putpixel((i % 32, i % 16), (0, 255, 255))
        frames.append(f)

    gif_path = save_frames_as_gif(frames, tmp_path / "anim.gif", delay_ms=60, scale=1)
    loaded = load_media_file(gif_path, panel_width=64, panel_height=16, fit_mode=FitMode.CONTAIN, max_frames=40)
    assert loaded.is_animated is True
    assert loaded.original_frame_count == 50
    assert len(loaded.frames) == 40
    assert loaded.frames[0].size == (64, 16)

    encoded = encode_animation_frames(loaded.frames[:3], ColorMode.RGB_3PLANE)
    assert len(encoded) == 3 * (64 * 2) * 3


def test_jt_static_and_animation_roundtrip(tmp_path: Path):
    f1 = Image.new("RGB", (64, 16), (0, 0, 0))
    f1.putpixel((4, 4), (255, 0, 0))
    f2 = Image.new("RGB", (64, 16), (0, 0, 0))
    f2.putpixel((12, 8), (0, 255, 255))

    static_jt = save_jt_file([f1], tmp_path / "static.jt")
    doc_static = load_jt_file(static_jt)
    assert doc_static.is_animation is False
    assert doc_static.width == 64 and doc_static.height == 16
    assert doc_static.frames[0].getpixel((4, 4)) == (255, 0, 0)

    anim_jt = save_jt_file([f1, f2], tmp_path / "anim.jt", delay_ms=140)
    doc_anim = load_jt_file(anim_jt)
    assert doc_anim.is_animation is True
    assert doc_anim.delay_ms == 140
    assert len(doc_anim.frames) == 2
    assert doc_anim.frames[0].getpixel((4, 4)) == (255, 0, 0)
    assert doc_anim.frames[1].getpixel((12, 8)) == (0, 255, 255)


def test_prepare_image_fit_modes():
    src = Image.new("RGB", (100, 50), (255, 128, 0))
    for fm in FitMode:
        out = prepare_image_for_panel(src, 64, 16, fit_mode=fm)
        assert out.size == (64, 16)
