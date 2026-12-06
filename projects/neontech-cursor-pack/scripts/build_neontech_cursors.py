"""
JRAltd_Inc // Neon Tech — Windows 11 Multi-DPI Cursor Pack Generator
Renders 512x512 float-RGBA supersampled 3D split-lit cyber-glass cursors with
etched PCB circuitry, downsamples in premultiplied alpha space to multi-DPI
layers (128, 96, 64, 48, 32 for .cur; 64, 48, 32 for 60Hz .ani), and validates
every binary via Win32 LoadCursorFromFileW.
"""

import ctypes
import math
import os
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.ndimage import distance_transform_edt, gaussian_filter

CANVAS = 512

# Signature JRAltd_Inc // Neon Tech Palette (RGB 0..1)
C_CYAN = np.array([0.00, 0.93, 1.00], dtype=np.float32)       # #00EDFF Electric Cyan
C_CYAN_HOT = np.array([0.78, 0.99, 1.00], dtype=np.float32)   # #C7FCFF Hot Cyan Filament
C_LIME = np.array([0.24, 1.00, 0.10], dtype=np.float32)       # #3DFF1A Radioactive Lime
C_LIME_HOT = np.array([0.84, 1.00, 0.72], dtype=np.float32)   # #D6FFB8 Hot Lime Filament
C_RED = np.array([1.00, 0.22, 0.05], dtype=np.float32)        # #FF380D Neon Coral-Red
C_RED_HOT = np.array([1.00, 0.78, 0.68], dtype=np.float32)    # #FFC7AD Hot Coral Core
C_OBS_DARK = np.array([0.024, 0.055, 0.086], dtype=np.float32)  # #060E16 Smoked Obsidian
C_OBS_MID = np.array([0.050, 0.118, 0.168], dtype=np.float32)   # #0D1E2B Cyber Glass Mid
C_SHEATH = np.array([0.010, 0.024, 0.040], dtype=np.float32)    # #03060A High-Contrast Rim


def make_grid(n=CANVAS):
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    return x, y


X_GRID, Y_GRID = make_grid(CANVAS)


def blend_over(dst, src_rgb, src_a):
    """Premultiplied-safe Porter-Duff 'src over dst'. dst is (H,W,4) straight float RGBA."""
    src_a = np.clip(src_a, 0.0, 1.0)[..., None]
    dst_a = dst[..., 3:4]
    dst_rgb = dst[..., :3]

    out_a = src_a + dst_a * (1.0 - src_a)
    out_rgb_pm = src_rgb * src_a + dst_rgb * dst_a * (1.0 - src_a)
    out_rgb = np.where(out_a > 1e-6, out_rgb_pm / np.maximum(out_a, 1e-6), 0.0)
    return np.concatenate([np.clip(out_rgb, 0.0, 1.0), np.clip(out_a, 0.0, 1.0)], axis=-1)


def blend_add_glow(dst, glow_rgb, glow_strength):
    """Adds emissive neon glow that works on both transparent alpha and opaque dark surfaces."""
    ga = np.clip(glow_strength, 0.0, 1.0)[..., None]
    dst_a = dst[..., 3:4]
    dst_rgb = dst[..., :3]

    # Over opaque interior: screen/additive; over exterior: soft alpha aura
    out_a = dst_a + ga * (1.0 - dst_a)
    interior_boost = dst_rgb + glow_rgb * ga * 1.15
    interior_rgb = 1.0 - (1.0 - np.clip(dst_rgb, 0, 1)) * (1.0 - np.clip(glow_rgb * ga * 1.25, 0, 1))
    blended_pm = interior_rgb * dst_a + glow_rgb * ga * (1.0 - dst_a)
    out_rgb = np.where(out_a > 1e-6, blended_pm / np.maximum(out_a, 1e-6), 0.0)
    return np.concatenate([np.clip(out_rgb, 0.0, 1.0), np.clip(out_a, 0.0, 1.0)], axis=-1)


def rasterize_mask(draw_fn, ss=2):
    """Rasterizes anti-aliased float mask [0..1] at CANVAS x CANVAS using supersampled PIL."""
    img = Image.new("L", (CANVAS * ss, CANVAS * ss), 0)
    draw = ImageDraw.Draw(img)
    draw_fn(draw, ss)
    img = img.resize((CANVAS, CANVAS), Image.Resampling.LANCZOS)
    return np.asarray(img, dtype=np.float32) / 255.0


def render_cyber_body(
    mask,
    bevel_px=20.0,
    sheath_px=7.0,
    glow_px=15.0,
    glow_opacity=0.45,
    color_a=C_CYAN,
    color_b=C_LIME,
    hot_a=C_CYAN_HOT,
    hot_b=C_LIME_HOT,
    grad_origin=(60.0, 60.0),
    grad_end=(400.0, 420.0),
    light_dir=(-0.72, -0.69),
    pulse_boost=1.0,
    glass_tint=None,
):
    """
    Transforms a 2D coverage mask [0..1] into a 3D split-lit smoked cyber-glass component
    with dark contrast sheath, chamfered cyan/lime neon bezel, and tight outer aura.
    """
    canvas = np.zeros((CANVAS, CANVAS, 4), dtype=np.float32)
    inside = mask >= 0.5
    if not np.any(inside):
        return canvas

    dist_in = distance_transform_edt(inside).astype(np.float32)
    dist_out = distance_transform_edt(~inside).astype(np.float32)
    signed = dist_in - dist_out

    # Spatial gradient t in [0..1] from grad_origin to grad_end
    vx = grad_end[0] - grad_origin[0]
    vy = grad_end[1] - grad_origin[1]
    vlen2 = max(vx * vx + vy * vy, 1.0)
    t_grad = np.clip(((X_GRID - grad_origin[0]) * vx + (Y_GRID - grad_origin[1]) * vy) / vlen2, 0.0, 1.0)
    t_grad = t_grad * t_grad * (3.0 - 2.0 * t_grad)  # smoothstep

    # Normal map from smooth bevel heightfield
    h_raw = np.clip(dist_in / max(bevel_px, 1.0), 0.0, 1.0)
    h_smooth = gaussian_filter(h_raw, sigma=max(bevel_px * 0.16, 1.5))
    gy, gx = np.gradient(h_smooth)
    # Outward-pointing rim normal
    nx = -gx
    ny = -gy
    n_mag = np.sqrt(nx * nx + ny * ny + 1e-5)
    nx_u = nx / n_mag
    ny_u = ny / n_mag
    slope = np.clip(n_mag * bevel_px * 0.85, 0.0, 1.0)

    lx, ly = light_dir
    ndotl = nx_u * lx + ny_u * ly  # +1 facing key light (Cyan), -1 facing opposite rim (Lime)
    light_mix = np.clip(0.5 - 0.55 * ndotl, 0.0, 1.0)
    split_t = np.clip(0.58 * t_grad + 0.42 * light_mix, 0.0, 1.0)[..., None]

    neon_col = color_a * (1.0 - split_t) + color_b * split_t
    hot_col = hot_a * (1.0 - split_t) + hot_b * split_t

    # 1. Tight outer neon aura (outside sheath)
    if glow_opacity > 0 and glow_px > 0:
        d_aura = np.maximum(dist_out - sheath_px * 0.4, 0.0)
        aura = (
            np.exp(-d_aura / glow_px) * 0.55
            + np.exp(-d_aura / (glow_px * 0.38)) * 0.45
        ) * glow_opacity * pulse_boost
        aura = np.where(dist_out > 0.0, aura, 0.0)
        canvas = blend_over(canvas, neon_col, aura)

    # 2. High-contrast dark obsidian outer sheath (guarantees crispness on pure white #FFFFFF)
    if sheath_px > 0:
        sheath_a = np.clip((sheath_px - dist_out + 1.0) / 2.2, 0.0, 1.0)
        sheath_a = np.maximum(sheath_a, mask) * 0.95
        canvas = blend_over(canvas, np.broadcast_to(C_SHEATH, (CANVAS, CANVAS, 3)), sheath_a)

    # 3. Smoked obsidian cyber-glass core + diagonal specular reflection
    core_base = C_OBS_DARK * (1.0 - t_grad[..., None] * 0.4) + C_OBS_MID * (t_grad[..., None] * 0.4)
    if glass_tint is not None:
        core_base = core_base * 0.65 + glass_tint * 0.35

    diag_band = np.exp(-(((X_GRID * 0.72 + Y_GRID * 0.68) - 235.0) / 52.0) ** 2) * 0.14
    diag_band2 = np.exp(-(((X_GRID * 0.72 + Y_GRID * 0.68) - 325.0) / 22.0) ** 2) * 0.10
    glass_rgb = core_base + neon_col * (diag_band + diag_band2)[..., None]

    # Inner recessed shadow groove just inside the bevel
    groove = np.exp(-((dist_in - bevel_px * 1.05) / (bevel_px * 0.35)) ** 2) * 0.55
    glass_rgb = glass_rgb * (1.0 - groove[..., None])

    # 4. 3D Split-lit Neon Chamfer Bevel + Hot Ridge Filament
    bevel_band = np.clip(1.0 - (dist_in / bevel_px), 0.0, 1.0)
    bevel_band = np.power(bevel_band, 0.75) * np.clip(dist_in / 2.2, 0.0, 1.0)
    directional_gain = (0.68 + 0.52 * np.abs(ndotl)) * (0.65 + 0.35 * slope)
    bevel_intensity = np.clip(bevel_band * directional_gain * 1.25 * pulse_boost, 0.0, 1.35)

    ridge_pos = bevel_px * 0.34
    ridge_w = max(bevel_px * 0.19, 2.4)
    hot_filament = np.exp(-((dist_in - ridge_pos) / ridge_w) ** 2) * (0.62 + 0.38 * np.maximum(ndotl, -ndotl * 0.8)) * pulse_boost

    body_rgb = glass_rgb * (1.0 - np.clip(bevel_intensity, 0, 1)[..., None] * 0.82) + neon_col * bevel_intensity[..., None]
    body_rgb = body_rgb * (1.0 - np.clip(hot_filament, 0, 1)[..., None] * 0.75) + hot_col * np.clip(hot_filament, 0, 1)[..., None]

    # Dark crisp 1.5px outer lip right at dist_in ~ 0..2 so edge never washes out
    outer_lip = np.clip((2.4 - dist_in) / 2.4, 0.0, 1.0) * 0.45
    body_rgb = body_rgb * (1.0 - outer_lip[..., None]) + (neon_col * 0.45) * outer_lip[..., None]

    canvas = blend_over(canvas, np.clip(body_rgb, 0.0, 1.0), mask)
    return canvas, dist_in


def render_pcb_traces(canvas, dist_in, min_depth, segments, nodes, grad_origin=(60, 60), grad_end=(400, 420), boost=1.0):
    """Draws glowing etched PCB traces and circular solder pads clipped safely inside the recessed cavity."""
    cavity_mask = np.clip((dist_in - min_depth) / 4.0, 0.0, 1.0)
    if np.max(cavity_mask) <= 0.01:
        return canvas

    def draw_traces(d, ss):
        for p1, p2, w in segments:
            d.line([(p1[0] * ss, p1[1] * ss), (p2[0] * ss, p2[1] * ss)], fill=255, width=max(int(w * ss), 2))
        for cx, cy, r in nodes:
            d.ellipse([(cx - r) * ss, (cy - r) * ss, (cx + r) * ss, (cy + r) * ss], fill=255)

    def draw_cores(d, ss):
        for cx, cy, r in nodes:
            rc = r * 0.48
            d.ellipse([(cx - rc) * ss, (cy - rc) * ss, (cx + rc) * ss, (cy + rc) * ss], fill=255)

    trace_m = rasterize_mask(draw_traces, ss=2) * cavity_mask
    core_m = rasterize_mask(draw_cores, ss=2) * cavity_mask
    trace_glow = gaussian_filter(trace_m, sigma=6.5) * cavity_mask

    vx = grad_end[0] - grad_origin[0]
    vy = grad_end[1] - grad_origin[1]
    t = np.clip(((X_GRID - grad_origin[0]) * vx + (Y_GRID - grad_origin[1]) * vy) / max(vx*vx + vy*vy, 1.0), 0.0, 1.0)[..., None]
    col = C_CYAN * (1.0 - t) + C_LIME * t
    hot = C_CYAN_HOT * (1.0 - t) + C_LIME_HOT * t

    canvas = blend_add_glow(canvas, col, trace_glow * 0.65 * boost)
    canvas = blend_over(canvas, col * 0.92 + hot * 0.25, trace_m * 0.90 * min(boost, 1.15))
    canvas = blend_over(canvas, hot, core_m * 0.95)
    return canvas


def add_hotspot_glint(canvas, hx, hy, color=C_CYAN, hot=C_CYAN_HOT, radius=24.0, strength=0.72):
    """Adds a focused specular pinpoint glint at an active tip without obscuring pixel accuracy."""
    d = np.sqrt((X_GRID - hx) ** 2 + (Y_GRID - hy) ** 2)
    halo = np.exp(-d / radius) * 0.35 * strength
    pin = np.exp(-(d / (radius * 0.28)) ** 2) * 0.78 * strength
    canvas = blend_add_glow(canvas, color, halo)
    canvas = blend_add_glow(canvas, hot, pin)
    return canvas


def render_rotated_text_badge(canvas, dist_in, min_depth, text, center, angle_deg, size_px=36):
    """Renders crisp glowing 'JR' monogram rotated along the pointer stem."""
    cavity = np.clip((dist_in - min_depth) / 3.5, 0.0, 1.0)
    layer = Image.new("L", (CANVAS * 2, CANVAS * 2), 0)
    tmp = Image.new("L", (320, 180), 0)
    td = ImageDraw.Draw(tmp)
    font = None
    for fname in ["bahnschrift.ttf", "consolab.ttf", "arialbd.ttf", "segoeuib.ttf"]:
        fpath = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / fname
        if fpath.exists():
            try:
                font = ImageFont.truetype(str(fpath), size_px * 2)
                break
            except Exception:
                pass
    if font is None:
        font = ImageFont.load_default()

    bbox = td.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    td.text((160 - tw // 2 - bbox[0], 90 - th // 2 - bbox[1]), text, fill=255, font=font)
    rot = tmp.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)
    px = int(center[0] * 2 - rot.width // 2)
    py = int(center[1] * 2 - rot.height // 2)
    layer.paste(rot, (px, py))
    mask = (np.asarray(layer.resize((CANVAS, CANVAS), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0) * cavity
    glow = gaussian_filter(mask, sigma=5.0) * cavity
    col = np.broadcast_to(C_CYAN * 0.55 + C_LIME * 0.45, (CANVAS, CANVAS, 3))
    hot = np.broadcast_to(C_CYAN_HOT * 0.6 + C_LIME_HOT * 0.4, (CANVAS, CANVAS, 3))
    canvas = blend_add_glow(canvas, col, glow * 0.65)
    canvas = blend_over(canvas, hot, mask * 0.92)
    return canvas


# ==============================================================================
# CURSOR GEOMETRY GENERATORS (512 x 512)
# ==============================================================================

ARROW_POLY = [
    (32, 32),     # Exact hotspot (1/16, 1/16) -> (2,2)@32, (3,3)@48, (4,4)@64
    (356, 266),   # Right wing tip
    (242, 294),   # Right inner notch
    (314, 420),   # Stem bottom-right
    (252, 456),   # Stem bottom-left
    (180, 330),   # Left inner notch
    (132, 410),   # Left wing tip
]


def scale_poly(poly, scale, origin=(32.0, 32.0)):
    ox, oy = origin
    return [(ox + (px - ox) * scale, oy + (py - oy) * scale) for px, py in poly]


def build_normal_arrow(with_jr=True, scale=1.0, pulse=1.0):
    poly = scale_poly(ARROW_POLY, scale, (32.0, 32.0))
    mask = rasterize_mask(lambda d, ss: d.polygon([(x * ss, y * ss) for x, y in poly], fill=255))
    canvas, dist_in = render_cyber_body(
        mask,
        bevel_px=20.0 * scale,
        sheath_px=7.5,
        glow_px=15.0,
        glow_opacity=0.44,
        grad_origin=(32, 32),
        grad_end=(310 * scale, 430 * scale),
        pulse_boost=pulse,
    )

    s = scale
    ox, oy = 32.0, 32.0
    def sp(x, y):
        return (ox + (x - ox) * s, oy + (y - oy) * s)

    if with_jr and scale >= 0.95:
        segs = [
            (sp(98, 118), sp(168, 218), 4.8),
            (sp(168, 218), sp(242, 236), 4.4),
            (sp(168, 218), sp(216, 308), 4.6),
            (sp(122, 175), sp(142, 304), 4.4),
            (sp(264, 398), sp(280, 426), 4.4),
        ]
        nodes = [
            (*sp(98, 118), 7.8),
            (*sp(242, 236), 8.5),
            (*sp(142, 304), 8.5),
            (*sp(216, 308), 7.2),
            (*sp(280, 426), 7.5),
        ]
        canvas = render_pcb_traces(canvas, dist_in, 21.0 * s, segs, nodes, boost=pulse)
        canvas = render_rotated_text_badge(canvas, dist_in, 15.0 * s, "JR", sp(247, 368), angle_deg=30, size_px=27)
    else:
        segs = [
            (sp(96, 116), sp(166, 218), 4.5 * s),
            (sp(166, 218), sp(242, 236), 4.2 * s),
            (sp(166, 218), sp(272, 404), 4.5 * s),
            (sp(120, 172), sp(142, 306), 4.2 * s),
        ]
        nodes = [
            (*sp(96, 116), 7.5 * s),
            (*sp(242, 236), 8.5 * s),
            (*sp(142, 306), 8.5 * s),
            (*sp(272, 404), 8.5 * s),
        ]
        canvas = render_pcb_traces(canvas, dist_in, 21.0 * s, segs, nodes, boost=pulse)

    canvas = add_hotspot_glint(canvas, 36, 36, C_CYAN, C_CYAN_HOT, radius=24.0 * s, strength=0.72 * pulse)
    return canvas


def build_help_cursor():
    base = build_normal_arrow(with_jr=False, scale=0.82)
    cx, cy, r = 382.0, 376.0, 98.0
    disc_m = rasterize_mask(lambda d, ss: d.ellipse([(cx - r) * ss, (cy - r) * ss, (cx + r) * ss, (cy + r) * ss], fill=255))
    disc, dist_in = render_cyber_body(
        disc_m,
        bevel_px=17.0,
        sheath_px=7.5,
        glow_px=14.0,
        glow_opacity=0.45,
        grad_origin=(cx - r, cy - r),
        grad_end=(cx + r, cy + r),
    )

    # Crisp '?' glyph + side circuit ticks inside badge
    def draw_q(d, ss):
        # Top arc of '?'
        d.arc([(cx - 34) * ss, (cy - 54) * ss, (cx + 34) * ss, (cy + 8) * ss], start=195, end=42, fill=255, width=int(15 * ss))
        d.line([(cx + 23) * ss, (cy - 3) * ss, cx * ss, (cy + 16) * ss], fill=255, width=int(15 * ss))
        d.line([cx * ss, (cy + 14) * ss, cx * ss, (cy + 27) * ss], fill=255, width=int(15 * ss))
        d.ellipse([(cx - 10) * ss, (cy + 40) * ss, (cx + 10) * ss, (cy + 60) * ss], fill=255)

    qm = rasterize_mask(draw_q, ss=2) * np.clip((dist_in - 18.0) / 3.0, 0.0, 1.0)
    qglow = gaussian_filter(qm, sigma=6.5)
    disc = blend_add_glow(disc, np.broadcast_to(C_CYAN * 0.7 + C_LIME * 0.3, (CANVAS, CANVAS, 3)), qglow * 0.75)
    disc = blend_over(disc, np.broadcast_to(C_CYAN_HOT, (CANVAS, CANVAS, 3)), qm * 0.96)
    return blend_over(base, disc[..., :3], disc[..., 3])


def render_reactor_spinner(cx, cy, outer_r, phase_deg, full_detail=True):
    """Renders a sleek concentric segmented dual-arc Cyan/Lime cyber-reactor ring at phase_deg."""
    dx = X_GRID - cx
    dy = Y_GRID - cy
    r = np.sqrt(dx * dx + dy * dy)
    ang = (np.degrees(np.arctan2(dy, dx)) + 360.0) % 360.0

    def ang_diff(a, b):
        return np.abs((a - b + 180.0) % 360.0 - 180.0)

    # Base dark cyber-ring housing with clean central reactor aperture
    r_in = outer_r * (0.32 if full_detail else 0.40)
    ring_m = np.clip((outer_r - r + 1.0) / 2.0, 0.0, 1.0) * np.clip((r - r_in + 1.0) / 2.0, 0.0, 1.0)

    canvas, _ = render_cyber_body(
        ring_m,
        bevel_px=outer_r * 0.11,
        sheath_px=7.5,
        glow_px=14.0,
        glow_opacity=0.40,
        grad_origin=(cx - outer_r, cy - outer_r),
        grad_end=(cx + outer_r, cy + outer_r),
    )

    # Dark concentric track separator groove between outer & inner rings
    sep_r = outer_r * 0.63
    sep_groove = np.exp(-((r - sep_r) / (outer_r * 0.045)) ** 2) * ring_m
    canvas = blend_over(canvas, np.broadcast_to(C_SHEATH, (CANVAS, CANVAS, 3)), sep_groove * 0.88)

    # Crisp segmented outer plasma arcs (+phase_deg clockwise) with comet-bright leading heads
    r_mid1 = outer_r * 0.79
    w1 = outer_r * 0.072
    band1 = np.clip(1.0 - np.abs(r - r_mid1) / w1, 0.0, 1.0)
    band1_soft = np.exp(-((r - r_mid1) / (w1 * 1.15)) ** 2)

    # Cyan arc (span 110 deg) & opposing Lime arc (span 110 deg)
    d_cyan = ang_diff(ang, (phase_deg + 45.0) % 360.0)
    d_lime = ang_diff(ang, (phase_deg + 225.0) % 360.0)
    arc_cyan = np.clip((58.0 - d_cyan) / 8.0, 0.0, 1.0)
    arc_lime = np.clip((58.0 - d_lime) / 8.0, 0.0, 1.0)

    # Radial tech tick notches cutting cleanly across the outer plasma arcs
    tick_mod = np.abs(((ang - phase_deg) % 30.0) - 15.0)
    tick_keep = np.clip((12.5 - tick_mod) / 2.0, 0.35, 1.0)

    c_seg = band1 * arc_cyan * tick_keep
    l_seg = band1 * arc_lime * tick_keep

    canvas = blend_add_glow(canvas, np.broadcast_to(C_CYAN, (CANVAS, CANVAS, 3)), gaussian_filter(band1_soft * arc_cyan, 5.0) * 0.80)
    canvas = blend_over(canvas, np.broadcast_to(C_CYAN * 0.35 + C_CYAN_HOT * 0.65, (CANVAS, CANVAS, 3)), c_seg * 0.95)

    canvas = blend_add_glow(canvas, np.broadcast_to(C_LIME, (CANVAS, CANVAS, 3)), gaussian_filter(band1_soft * arc_lime, 5.0) * 0.80)
    canvas = blend_over(canvas, np.broadcast_to(C_LIME * 0.35 + C_LIME_HOT * 0.65, (CANVAS, CANVAS, 3)), l_seg * 0.95)

    if full_detail:
        # Counter-rotating inner segmented cyber-ring (-phase_deg)
        r_mid2 = outer_r * 0.47
        w2 = outer_r * 0.055
        band2 = np.clip(1.0 - np.abs(r - r_mid2) / w2, 0.0, 1.0)
        d_in1 = ang_diff(ang, (-phase_deg + 135.0) % 360.0)
        d_in2 = ang_diff(ang, (-phase_deg + 315.0) % 360.0)
        in_arc1 = np.clip((52.0 - d_in1) / 8.0, 0.0, 1.0)
        in_arc2 = np.clip((52.0 - d_in2) / 8.0, 0.0, 1.0)

        canvas = blend_add_glow(canvas, np.broadcast_to(C_LIME, (CANVAS, CANVAS, 3)), gaussian_filter(band2 * in_arc1, 3.8) * 0.75)
        canvas = blend_over(canvas, np.broadcast_to(C_LIME_HOT, (CANVAS, CANVAS, 3)), band2 * in_arc1 * 0.92)
        canvas = blend_add_glow(canvas, np.broadcast_to(C_CYAN, (CANVAS, CANVAS, 3)), gaussian_filter(band2 * in_arc2, 3.8) * 0.75)
        canvas = blend_over(canvas, np.broadcast_to(C_CYAN_HOT, (CANVAS, CANVAS, 3)), band2 * in_arc2 * 0.92)

        # 4 Cardinal orbiting energy nodes on outer bezel
        for k in range(4):
            na = math.radians(phase_deg + k * 90.0)
            nx = cx + math.cos(na) * (outer_r * 0.94)
            ny = cy + math.sin(na) * (outer_r * 0.94)
            c_node = C_CYAN if (k % 2 == 0) else C_LIME
            h_node = C_CYAN_HOT if (k % 2 == 0) else C_LIME_HOT
            canvas = add_hotspot_glint(canvas, nx, ny, c_node, h_node, radius=outer_r * 0.13, strength=0.92)

    return canvas


def build_working_frames(n_frames=24):
    base = build_normal_arrow(with_jr=False, scale=0.80)
    frames = []
    for i in range(n_frames):
        phase = (360.0 * i) / n_frames
        spin = render_reactor_spinner(378.0, 374.0, 102.0, phase, full_detail=True)
        frames.append(blend_over(base, spin[..., :3], spin[..., 3]))
    return frames


def build_busy_frames(n_frames=24):
    frames = []
    for i in range(n_frames):
        phase = (360.0 * i) / n_frames
        frames.append(render_reactor_spinner(256.0, 256.0, 206.0, phase, full_detail=True))
    return frames


def build_precision_cursor():
    cx, cy = 256.0, 256.0
    dx = X_GRID - cx
    dy = Y_GRID - cy
    r = np.sqrt(dx * dx + dy * dy)

    # Outer tactical dark-beveled ring + 4 razor-sharp crosshair blades
    def draw_reticle(d, ss):
        # Outer ring
        ro, ri = 152, 128
        d.ellipse([(cx - ro) * ss, (cy - ro) * ss, (cx + ro) * ss, (cy + ro) * ss], fill=255)
        d.ellipse([(cx - ri) * ss, (cy - ri) * ss, (cx + ri) * ss, (cy + ri) * ss], fill=0)
        # 4 laser crosshair arms leaving a clean open targeting center (gap radius 38)
        bw = 11
        gap = 40
        arm = 224
        d.rectangle([(cx - bw) * ss, (cy - arm) * ss, (cx + bw) * ss, (cy - gap) * ss], fill=255)
        d.rectangle([(cx - bw) * ss, (cy + gap) * ss, (cx + bw) * ss, (cy + arm) * ss], fill=255)
        d.rectangle([(cx - arm) * ss, (cy - bw) * ss, (cx - gap) * ss, (cy + bw) * ss], fill=255)
        d.rectangle([(cx + gap) * ss, (cy - bw) * ss, (cx + arm) * ss, (cy + bw) * ss], fill=255)

    mask = rasterize_mask(draw_reticle, ss=2)
    canvas, _ = render_cyber_body(
        mask,
        bevel_px=10.5,
        sheath_px=7.0,
        glow_px=12.0,
        glow_opacity=0.40,
        grad_origin=(64, 64),
        grad_end=(448, 448),
    )

    # Inner subtle neon-lime circle (broken at crosshair arms) + crisp 1px center reticle ring
    inner_ring = np.exp(-((r - 82.0) / 4.2) ** 2) * np.clip((np.minimum(np.abs(dx), np.abs(dy)) - 18.0) / 8.0, 0.0, 1.0)
    canvas = blend_add_glow(canvas, np.broadcast_to(C_LIME, (CANVAS, CANVAS, 3)), gaussian_filter(inner_ring, 3.0) * 0.65)
    canvas = blend_over(canvas, np.broadcast_to(C_LIME_HOT, (CANVAS, CANVAS, 3)), inner_ring * 0.85)

    # Tiny pinpoint center crosshair ring (open center pixel at (256,256) + dark contrast rim)
    c_sheath = np.clip((26.0 - r) / 2.0, 0.0, 1.0) * np.clip((r - 12.0) / 2.0, 0.0, 1.0)
    c_cyan = np.exp(-((r - 19.0) / 3.2) ** 2)
    canvas = blend_over(canvas, np.broadcast_to(C_SHEATH, (CANVAS, CANVAS, 3)), c_sheath * 0.90)
    canvas = blend_over(canvas, np.broadcast_to(C_CYAN_HOT, (CANVAS, CANVAS, 3)), c_cyan * 0.95)
    return canvas


def build_text_ibeam():
    cx, cy = 256.0, 256.0

    def draw_ibeam(d, ss):
        # Top & bottom split cyber-brackets + central stem
        sw = 24
        bw, bh = 82, 26
        top_y, bot_y = 58, 454
        d.rounded_rectangle([(cx - bw) * ss, top_y * ss, (cx + bw) * ss, (top_y + bh) * ss], radius=int(10 * ss), fill=255)
        d.rounded_rectangle([(cx - bw) * ss, (bot_y - bh) * ss, (cx + bw) * ss, bot_y * ss], radius=int(10 * ss), fill=255)
        d.rectangle([(cx - sw) * ss, (top_y + bh - 6) * ss, (cx + sw) * ss, (bot_y - bh + 6) * ss], fill=255)
        # Small center horizontal tick tabs
        d.rounded_rectangle([(cx - 46) * ss, (cy - 8) * ss, (cx - sw - 6) * ss, (cy + 8) * ss], radius=int(4 * ss), fill=255)
        d.rounded_rectangle([(cx + sw + 6) * ss, (cy - 8) * ss, (cx + 46) * ss, (cy + 8) * ss], radius=int(4 * ss), fill=255)

    mask = rasterize_mask(draw_ibeam, ss=2)
    canvas, dist_in = render_cyber_body(
        mask,
        bevel_px=12.0,
        sheath_px=7.5,
        glow_px=13.0,
        glow_opacity=0.42,
        grad_origin=(256, 58),
        grad_end=(256, 454),
    )

    # Glowing central laser filament down the vertical spine
    segs = [((cx, 92), (cx, 420), 6.0)]
    nodes = [(cx, 92, 8.0), (cx, 256, 8.5), (cx, 420, 8.0)]
    canvas = render_pcb_traces(canvas, dist_in, 10.0, segs, nodes, grad_origin=(cx, 60), grad_end=(cx, 450))
    return canvas


def build_handwriting_stylus():
    # Cyber-stylus angled at 45 deg pointing to exact tip (32, 32)
    u = np.array([1.0, 1.0]) / math.sqrt(2.0)
    v = np.array([1.0, -1.0]) / math.sqrt(2.0)
    tip = np.array([32.0, 32.0])

    def pt(along, perp):
        p = tip + u * along + v * perp
        return (float(p[0]), float(p[1]))

    poly = [
        pt(0, 0),        # Laser nib at (32, 32)
        pt(92, 34),      # Nib shoulder right
        pt(470, 38),     # Barrel tail right
        pt(505, 0),      # Tail cap apex
        pt(470, -38),    # Barrel tail left
        pt(92, -34),     # Nib shoulder left
    ]
    mask = rasterize_mask(lambda d, ss: d.polygon([(x * ss, y * ss) for x, y in poly], fill=255))
    canvas, dist_in = render_cyber_body(
        mask,
        bevel_px=18.0,
        sheath_px=7.5,
        glow_px=14.0,
        glow_opacity=0.44,
        grad_origin=(32, 32),
        grad_end=(420, 420),
    )
    segs = [
        (pt(115, 0), pt(445, 0), 5.0),
        (pt(195, 0), pt(225, 16), 4.0),
        (pt(295, 0), pt(325, -16), 4.0),
    ]
    nodes = [(*pt(115, 0), 8.0), (*pt(225, 16), 7.0), (*pt(325, -16), 7.0), (*pt(445, 0), 9.0)]
    canvas = render_pcb_traces(canvas, dist_in, 18.0, segs, nodes, grad_origin=(32, 32), grad_end=(430, 430))
    canvas = add_hotspot_glint(canvas, 36, 36, C_CYAN, C_CYAN_HOT, radius=26.0, strength=0.85)
    return canvas


def build_unavailable_cursor():
    cx, cy = 256.0, 256.0
    ro, ri = 208.0, 152.0

    # 1. Outer Cyan/Lime Cyber Bezel Ring
    def draw_outer(d, ss):
        d.ellipse([(cx - ro) * ss, (cy - ro) * ss, (cx + ro) * ss, (cy + ro) * ss], fill=255)
        d.ellipse([(cx - ri) * ss, (cy - ri) * ss, (cx + ri) * ss, (cy + ri) * ss], fill=0)

    outer_m = rasterize_mask(draw_outer, ss=2)
    # Dark smoked interior backdrop so inner red slash pops cleanly
    disc_m = rasterize_mask(lambda d, ss: d.ellipse([(cx - ro) * ss, (cy - ro) * ss, (cx + ro) * ss, (cy + ro) * ss], fill=255), ss=2)
    canvas, _ = render_cyber_body(
        disc_m,
        bevel_px=22.0,
        sheath_px=8.0,
        glow_px=15.0,
        glow_opacity=0.44,
        grad_origin=(64, 64),
        grad_end=(448, 448),
    )

    # 2. Inner Neon Coral-Red (#FF380D) Prohibition Ring + Slash (matching 35_Status_Error.ico)
    def draw_red_no(d, ss):
        rr_o, rr_i = 136, 104
        d.ellipse([(cx - rr_o) * ss, (cy - rr_o) * ss, (cx + rr_o) * ss, (cy + rr_o) * ss], fill=255)
        d.ellipse([(cx - rr_i) * ss, (cy - rr_i) * ss, (cx + rr_i) * ss, (cy + rr_i) * ss], fill=0)
        # 45-degree slash
        ang = math.radians(-45)
        ux, uy = math.cos(ang), math.sin(ang)
        vx, vy = -uy, ux
        L, W = 122, 18
        pts = [
            ((cx + ux * L + vx * W) * ss, (cy + uy * L + vy * W) * ss),
            ((cx - ux * L + vx * W) * ss, (cy - uy * L + vy * W) * ss),
            ((cx - ux * L - vx * W) * ss, (cy - uy * L - vy * W) * ss),
            ((cx + ux * L - vx * W) * ss, (cy + uy * L - vy * W) * ss),
        ]
        d.polygon(pts, fill=255)

    red_m = rasterize_mask(draw_red_no, ss=2)
    red_dist = distance_transform_edt(red_m >= 0.5).astype(np.float32)
    red_glow = gaussian_filter(red_m, sigma=10.0)
    red_core = np.exp(-((red_dist - 10.0) / 6.5) ** 2) * red_m

    canvas = blend_add_glow(canvas, np.broadcast_to(C_RED, (CANVAS, CANVAS, 3)), red_glow * 0.85)
    canvas = blend_over(canvas, np.broadcast_to(C_RED, (CANVAS, CANVAS, 3)), red_m * 0.95)
    canvas = blend_over(canvas, np.broadcast_to(C_RED_HOT, (CANVAS, CANVAS, 3)), red_core * 0.90)
    return canvas


def build_dual_resize(angle_deg):
    """Master dual-headed cyber-resize arrow centered at (256, 256) rotated to angle_deg."""
    cx, cy = 256.0, 256.0
    rad = math.radians(angle_deg)
    ux, uy = math.cos(rad), math.sin(rad)
    vx, vy = -uy, ux

    def pt(a, p):
        return (cx + ux * a + vx * p, cy + uy * a + vy * p)

    # Opposing arrowheads + central diamond hub
    def draw_shape(d, ss):
        for sign in (-1.0, 1.0):
            head = [
                pt(sign * 224, 0),
                pt(sign * 108, 86),
                pt(sign * 124, 26),
                pt(0, 26),
                pt(0, -26),
                pt(sign * 124, -26),
                pt(sign * 108, -86),
            ]
            d.polygon([(x * ss, y * ss) for x, y in head], fill=255)
        hub = [pt(48, 0), pt(0, 48), pt(-48, 0), pt(0, -48)]
        d.polygon([(x * ss, y * ss) for x, y in hub], fill=255)

    mask = rasterize_mask(draw_shape, ss=2)
    g0 = pt(-220, -40)
    g1 = pt(220, 40)
    canvas, dist_in = render_cyber_body(
        mask,
        bevel_px=15.0,
        sheath_px=7.5,
        glow_px=14.0,
        glow_opacity=0.42,
        grad_origin=g0,
        grad_end=g1,
    )
    segs = [(pt(-162, 0), pt(162, 0), 5.0)]
    nodes = [(*pt(-162, 0), 8.0), (*pt(0, 0), 11.0), (*pt(162, 0), 8.0)]
    canvas = render_pcb_traces(canvas, dist_in, 14.0, segs, nodes, grad_origin=g0, grad_end=g1)
    return canvas


def build_move_cursor():
    cx, cy = 256.0, 256.0

    def draw_move(d, ss):
        for ang in (0, 90, 180, 270):
            rad = math.radians(ang)
            ux, uy = math.cos(rad), math.sin(rad)
            vx, vy = -uy, ux
            def pt(a, p):
                return ((cx + ux * a + vx * p) * ss, (cy + uy * a + vy * p) * ss)
            arm = [
                pt(228, 0),
                pt(122, 76),
                pt(136, 24),
                pt(22, 24),
                pt(22, -24),
                pt(136, -24),
                pt(122, -76),
            ]
            d.polygon(arm, fill=255)
        hub = [
            ((cx) * ss, (cy - 58) * ss),
            ((cx + 58) * ss, (cy) * ss),
            ((cx) * ss, (cy + 58) * ss),
            ((cx - 58) * ss, (cy) * ss),
        ]
        d.polygon(hub, fill=255)

    mask = rasterize_mask(draw_move, ss=2)
    canvas, dist_in = render_cyber_body(
        mask,
        bevel_px=14.0,
        sheath_px=7.5,
        glow_px=14.0,
        glow_opacity=0.42,
        grad_origin=(64, 64),
        grad_end=(448, 448),
    )
    segs = [
        ((cx - 170, cy), (cx + 170, cy), 4.5),
        ((cx, cy - 170), (cx, cy + 170), 4.5),
        ((cx, cy - 32), (cx + 32, cy), 4.0),
        ((cx + 32, cy), (cx, cy + 32), 4.0),
        ((cx, cy + 32), (cx - 32, cy), 4.0),
        ((cx - 32, cy), (cx, cy - 32), 4.0),
    ]
    nodes = [
        (cx - 170, cy, 7.5), (cx + 170, cy, 7.5),
        (cx, cy - 170, 7.5), (cx, cy + 170, 7.5),
        (cx, cy, 10.0),
    ]
    canvas = render_pcb_traces(canvas, dist_in, 13.0, segs, nodes, grad_origin=(64, 64), grad_end=(448, 448))
    return canvas


def build_alternate_uparrow():
    # Vertical upward precision cyber-arrow with tip at (256, 32) -> (S//2, S//16)
    cx = 256.0
    poly = [
        (cx, 32),
        (cx + 148, 236),
        (cx + 42, 214),
        (cx + 42, 448),
        (cx - 42, 448),
        (cx - 42, 214),
        (cx - 148, 236),
    ]
    mask = rasterize_mask(lambda d, ss: d.polygon([(x * ss, y * ss) for x, y in poly], fill=255))
    canvas, dist_in = render_cyber_body(
        mask,
        bevel_px=18.0,
        sheath_px=7.5,
        glow_px=14.0,
        glow_opacity=0.43,
        grad_origin=(cx, 32),
        grad_end=(cx, 448),
    )
    segs = [
        ((cx, 102), (cx, 408), 5.0),
        ((cx, 168), (cx - 72, 198), 4.2),
        ((cx, 168), (cx + 72, 198), 4.2),
    ]
    nodes = [(cx, 102, 8.0), (cx - 72, 198, 7.5), (cx + 72, 198, 7.5), (cx, 408, 9.0)]
    canvas = render_pcb_traces(canvas, dist_in, 18.0, segs, nodes, grad_origin=(cx, 32), grad_end=(cx, 448))
    canvas = add_hotspot_glint(canvas, cx, 36, C_CYAN, C_CYAN_HOT, radius=24.0, strength=0.75)
    return canvas


def build_cyber_gauntlet_link(pulse=1.0):
    """
    Futuristic articulated Cyber-Gauntlet pointing hand matching the approved concept!
    Index fingertip hotspot at (160, 64) -> exact integer (10,4)@32, (15,6)@48, (20,8)@64, (30,12)@96, (40,16)@128.
    """
    # Tilted local coordinate frame centered near palm (262, 286), rotated -18 degrees
    ang = math.radians(-18.0)
    ca, sa = math.cos(ang), math.sin(ang)

    # Index tip at (160, 64): let's build plates in screen coords directly so (160, 64) is exact!
    def draw_capsule(d, ss, p1, p2, w):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        L = math.hypot(dx, dy)
        nx, ny = -dy / L * w, dx / L * w
        pts = [
            ((p1[0] + nx) * ss, (p1[1] + ny) * ss),
            ((p2[0] + nx) * ss, (p2[1] + ny) * ss),
            ((p2[0] - nx) * ss, (p2[1] - ny) * ss),
            ((p1[0] - nx) * ss, (p1[1] - ny) * ss),
        ]
        d.polygon(pts, fill=255)
        d.ellipse([(p1[0] - w) * ss, (p1[1] - w) * ss, (p1[0] + w) * ss, (p1[1] + w) * ss], fill=255)
        d.ellipse([(p2[0] - w) * ss, (p2[1] - w) * ss, (p2[0] + w) * ss, (p2[1] + w) * ss], fill=255)

    def draw_hand_silhouette(d, ss):
        # Index finger reaching (160, 64)
        draw_capsule(d, ss, (162, 68), (214, 224), 30)
        # Curled middle, ring, pinky armor knuckles
        draw_capsule(d, ss, (254, 174), (274, 246), 29)
        draw_capsule(d, ss, (312, 188), (328, 258), 28)
        draw_capsule(d, ss, (366, 214), (378, 278), 26)
        # Angled cyber-thumb on left
        draw_capsule(d, ss, (124, 266), (196, 338), 31)
        # Dorsal gauntlet palm & armored wrist cuff
        palm = [
            (184, 218), (394, 248), (408, 344), (368, 444), (236, 466), (176, 358)
        ]
        d.polygon([(x * ss, y * ss) for x, y in palm], fill=255)

    mask = rasterize_mask(draw_hand_silhouette, ss=2)
    canvas, dist_in = render_cyber_body(
        mask,
        bevel_px=17.0,
        sheath_px=7.5,
        glow_px=15.0,
        glow_opacity=0.45,
        grad_origin=(150, 60),
        grad_end=(370, 455),
        pulse_boost=pulse,
    )

    # Articulated dark armor seam grooves + cyan/lime plate edge highlights across knuckles & cuff
    def draw_seams(d, ss):
        seams = [
            [(146, 128), (204, 110)],
            [(164, 178), (222, 160)],
            [(224, 232), (242, 152)],
            [(284, 244), (300, 168)],
            [(340, 258), (354, 192)],
            [(202, 234), (398, 272)],
            [(218, 392), (384, 364)],
            [(174, 294), (210, 352)],
        ]
        for p1, p2 in seams:
            d.line([(p1[0] * ss, p1[1] * ss), (p2[0] * ss, p2[1] * ss)], fill=255, width=int(7.5 * ss))

    seam_m = rasterize_mask(draw_seams, ss=2) * np.clip((dist_in - 6.0) / 3.5, 0.0, 1.0)
    seam_rim = gaussian_filter(seam_m, 3.0) * np.clip((dist_in - 10.0) / 4.0, 0.0, 1.0)
    canvas = blend_add_glow(canvas, np.broadcast_to(C_CYAN * 0.5 + C_LIME * 0.5, (CANVAS, CANVAS, 3)), seam_rim * 0.35)
    canvas = blend_over(canvas, np.broadcast_to(C_SHEATH, (CANVAS, CANVAS, 3)), seam_m * 0.92)

    # Radiant Electric Cyan Index Fingertip Pad right around (160, 64)
    def draw_tip_pad(d, ss):
        draw_capsule(d, ss, (161, 67), (173, 102), 18)

    pad_m = rasterize_mask(draw_tip_pad, ss=2) * np.clip((dist_in - 6.0) / 3.0, 0.0, 1.0)
    pad_glow = gaussian_filter(pad_m, sigma=9.0)
    canvas = blend_add_glow(canvas, np.broadcast_to(C_CYAN, (CANVAS, CANVAS, 3)), pad_glow * 0.90 * pulse)
    canvas = blend_over(canvas, np.broadcast_to(C_CYAN * 0.45 + C_CYAN_HOT * 0.55, (CANVAS, CANVAS, 3)), pad_m * 0.92)

    # Glowing Neon Lime Y-branching PCB veins on back of gauntlet
    segs = [
        ((212, 246), (254, 316), 5.0),
        ((274, 256), (286, 314), 5.0),
        ((334, 268), (318, 318), 5.0),
        ((254, 316), (286, 366), 5.5),
        ((286, 314), (286, 366), 5.5),
        ((318, 318), (286, 366), 5.5),
        ((286, 366), (298, 424), 5.5),
    ]
    nodes = [
        (212, 246, 7.5), (274, 256, 7.5), (334, 268, 7.5),
        (286, 366, 9.5), (298, 424, 8.5),
    ]
    canvas = render_pcb_traces(canvas, dist_in, 18.0, segs, nodes, grad_origin=(180, 150), grad_end=(350, 440), boost=pulse)
    canvas = add_hotspot_glint(canvas, 160, 64, C_CYAN, C_CYAN_HOT, radius=22.0, strength=0.78 * pulse)
    return canvas


def build_tactical_chevron_link():
    """Bonus sleek split-chevron futuristic Link pointer (hotspot at 32, 32)."""
    def draw_chev(d, ss):
        outer = [(32, 32), (376, 218), (242, 244), (218, 378)]
        d.polygon([(x * ss, y * ss) for x, y in outer], fill=255)
        tail = [(258, 260), (414, 338), (338, 414)]
        d.polygon([(x * ss, y * ss) for x, y in tail], fill=255)

    mask = rasterize_mask(draw_chev, ss=2)
    canvas, dist_in = render_cyber_body(
        mask,
        bevel_px=18.0,
        sheath_px=7.5,
        glow_px=15.0,
        glow_opacity=0.45,
        grad_origin=(32, 32),
        grad_end=(390, 390),
    )
    segs = [((96, 96), (206, 206), 5.0), ((206, 206), (312, 212), 4.5), ((206, 206), (212, 312), 4.5)]
    nodes = [(96, 96, 8.0), (206, 206, 9.5), (312, 212, 7.5), (212, 312, 7.5)]
    canvas = render_pcb_traces(canvas, dist_in, 18.0, segs, nodes)
    canvas = add_hotspot_glint(canvas, 36, 36, C_CYAN, C_CYAN_HOT, radius=26.0, strength=0.82)
    return canvas


def build_pin_cursor():
    """16_Pin.cur — Windows 11 Location Select."""
    base = build_normal_arrow(with_jr=False, scale=0.82)
    cx, cy = 382.0, 356.0

    def draw_pin(d, ss):
        r = 76
        d.ellipse([(cx - r) * ss, (cy - r) * ss, (cx + r) * ss, (cy + r) * ss], fill=255)
        tri = [(cx - 66, cy + 34), (cx + 66, cy + 34), (cx, cy + 128)]
        d.polygon([(x * ss, y * ss) for x, y in tri], fill=255)

    pin_m = rasterize_mask(draw_pin, ss=2)
    pin, dist_in = render_cyber_body(
        pin_m,
        bevel_px=15.0,
        sheath_px=7.5,
        glow_px=14.0,
        glow_opacity=0.45,
        grad_origin=(cx - 76, cy - 76),
        grad_end=(cx + 76, cy + 128),
    )
    # Glowing cyan-lime target ring inside map pin head
    d_head = np.sqrt((X_GRID - cx) ** 2 + (Y_GRID - cy) ** 2)
    ring = np.exp(-((d_head - 30.0) / 5.0) ** 2) * np.clip((dist_in - 14.0) / 3.0, 0.0, 1.0)
    dot = np.clip((13.0 - d_head) / 2.0, 0.0, 1.0)
    pin = blend_add_glow(pin, np.broadcast_to(C_CYAN, (CANVAS, CANVAS, 3)), gaussian_filter(ring, 4.0) * 0.80)
    pin = blend_over(pin, np.broadcast_to(C_CYAN_HOT, (CANVAS, CANVAS, 3)), ring * 0.94)
    pin = blend_over(pin, np.broadcast_to(C_LIME_HOT, (CANVAS, CANVAS, 3)), dot * 0.95)
    return blend_over(base, pin[..., :3], pin[..., 3])


def build_person_cursor():
    """17_Person.cur — Windows 11 Person Select (matching 18_User_Profile.ico)."""
    base = build_normal_arrow(with_jr=False, scale=0.82)
    cx, cy = 382.0, 376.0

    def draw_person(d, ss):
        # Head + contoured cyber-shoulders inside circular badge or clean contoured silhouette
        hr = 42
        hcy = cy - 48
        d.ellipse([(cx - hr) * ss, (hcy - hr) * ss, (cx + hr) * ss, (hcy + hr) * ss], fill=255)
        d.pieslice([(cx - 88) * ss, (cy + 2) * ss, (cx + 88) * ss, (cy + 168) * ss], start=180, end=360, fill=255)
        d.rounded_rectangle([(cx - 88) * ss, (cy + 58) * ss, (cx + 88) * ss, (cy + 94) * ss], radius=int(16 * ss), fill=255)

    pm = rasterize_mask(draw_person, ss=2)
    person, dist_in = render_cyber_body(
        pm,
        bevel_px=14.0,
        sheath_px=7.5,
        glow_px=14.0,
        glow_opacity=0.45,
        grad_origin=(cx - 88, cy - 90),
        grad_end=(cx + 88, cy + 94),
    )
    segs = [
        ((cx, cy + 28), (cx, cy + 74), 4.5),
        ((cx - 38, cy + 46), (cx - 38, cy + 74), 4.0),
        ((cx + 38, cy + 46), (cx + 38, cy + 74), 4.0),
    ]
    nodes = [(cx, cy - 48, 9.0), (cx, cy + 28, 7.5), (cx - 38, cy + 46, 6.5), (cx + 38, cy + 46, 6.5)]
    person = render_pcb_traces(person, dist_in, 13.0, segs, nodes, grad_origin=(cx - 80, cy - 90), grad_end=(cx + 80, cy + 90))
    return blend_over(base, person[..., :3], person[..., 3])


# ==============================================================================
# MULTI-DPI DOWNSCALING & NATIVE WINDOWS 11 .CUR / .ANI BINARY ENCODERS
# ==============================================================================

def downsample_premultiplied(rgba_float, size):
    """Downsamples 512x512 float RGBA to size x size in premultiplied space to preserve glowing neon fringes."""
    rgb = rgba_float[..., :3]
    a = rgba_float[..., 3:4]
    pm = np.concatenate([rgb * a, a], axis=-1)
    pm_u8 = np.clip(np.round(pm * 255.0), 0, 255).astype(np.uint8)
    pil_pm = Image.fromarray(pm_u8, mode="RGBA").resize((size, size), Image.Resampling.LANCZOS)
    pm_s = np.asarray(pil_pm, dtype=np.float32) / 255.0

    a_s = pm_s[..., 3:4]
    rgb_s = np.where(a_s > (1.0 / 255.0), pm_s[..., :3] / np.maximum(a_s, 1e-6), 0.0)
    out = np.concatenate([np.clip(rgb_s, 0.0, 1.0), np.clip(a_s, 0.0, 1.0)], axis=-1)
    return np.clip(np.round(out * 255.0), 0, 255).astype(np.uint8)


def encode_dib_bgra_and_mask(rgba_u8):
    """Encodes an (S, S, 4) uint8 RGBA image into bottom-up 32-bit BGRA DIB + 1-bit padded AND mask."""
    h, w, _ = rgba_u8.shape
    flipped = rgba_u8[::-1, :, :]  # Bottom-up scanlines for Windows DIB
    bgra = np.empty_like(flipped)
    bgra[..., 0] = flipped[..., 2]  # B
    bgra[..., 1] = flipped[..., 1]  # G
    bgra[..., 2] = flipped[..., 0]  # R
    bgra[..., 3] = flipped[..., 3]  # A
    xor_bytes = bgra.tobytes()

    # 1-bit AND mask: 1 where alpha == 0 (transparent), 0 where alpha > 0, rows padded to 32-bit DWORDs
    row_bytes = ((w + 31) // 32) * 4
    and_buf = bytearray(row_bytes * h)
    alpha = flipped[..., 3]
    for y in range(h):
        for x in range(w):
            if alpha[y, x] == 0:
                byte_idx = y * row_bytes + (x >> 3)
                bit_idx = 7 - (x & 7)
                and_buf[byte_idx] |= (1 << bit_idx)

    bi_size_image = len(xor_bytes) + len(and_buf)
    bih = struct.pack(
        "<IIIHHIIIIII",
        40,             # biSize
        w,              # biWidth
        h * 2,          # biHeight (XOR + AND combined height per ICO/CUR spec)
        1,              # biPlanes
        32,             # biBitCount
        0,              # biCompression (BI_RGB)
        bi_size_image,  # biSizeImage
        0, 0, 0, 0
    )
    return bih + xor_bytes + bytes(and_buf)


def build_cur_bytes(rgba_512, hotspot_512, sizes=(128, 96, 64, 48, 32)):
    """Builds a multi-DPI Windows 11 .cur file matching C:\\Windows\\Cursors\\aero_arrow.cur layout."""
    hx_512, hy_512 = hotspot_512
    blobs = []
    entries = []
    offset = 6 + 16 * len(sizes)

    for s in sizes:
        rgba_s = downsample_premultiplied(rgba_512, s)
        dib = encode_dib_bgra_and_mask(rgba_s)
        hx = int(round(hx_512 * s / CANVAS))
        hy = int(round(hy_512 * s / CANVAS))
        w_byte = 0 if s >= 256 else s
        h_byte = 0 if s >= 256 else s
        entries.append(struct.pack("<BBBBHHII", w_byte, h_byte, 0, 0, hx, hy, len(dib), offset))
        blobs.append(dib)
        offset += len(dib)

    header = struct.pack("<HHH", 0, 2, len(sizes))  # idReserved=0, idType=2 (CURSOR), idCount
    return header + b"".join(entries) + b"".join(blobs)


def build_ani_bytes(frames_512, hotspot_512, jif_rate=2, sizes=(64, 48, 32), title="JRAltd Neon Tech", author="JRAltd_Inc"):
    """Builds a standard RIFF ACON .ani animated cursor matching C:\\Windows\\Cursors\\aero_busy.ani."""
    n_frames = len(frames_512)

    def riff_chunk(fourcc, payload):
        pad = b"\x00" if (len(payload) % 2 == 1) else b""
        return fourcc + struct.pack("<I", len(payload)) + payload + pad

    # INFO metadata list
    inam = riff_chunk(b"INAM", title.encode("ascii") + b"\x00")
    iart = riff_chunk(b"IART", author.encode("ascii") + b"\x00")
    info_list = riff_chunk(b"LIST", b"INFO" + inam + iart)

    # anih header (cbSize=36, nFrames, nSteps, iWidth=0, iHeight=0, iBitCount=32, nPlanes=1, iDispRate, bfAttributes=1 AF_ICON)
    anih_payload = struct.pack("<9I", 36, n_frames, n_frames, 0, 0, 32, 1, jif_rate, 1)
    anih_chunk = riff_chunk(b"anih", anih_payload)

    # fram list of 'icon' chunks (each chunk is a complete multi-DPI .cur binary!)
    icon_chunks = []
    for frame in frames_512:
        cur_bin = build_cur_bytes(frame, hotspot_512, sizes=sizes)
        icon_chunks.append(riff_chunk(b"icon", cur_bin))
    fram_list = riff_chunk(b"LIST", b"fram" + b"".join(icon_chunks))

    acon_body = info_list + anih_chunk + fram_list
    return b"RIFF" + struct.pack("<I", len(acon_body) + 4) + b"ACON" + acon_body


def verify_windows_cursor(path):
    """Uses Win32 user32.LoadCursorFromFileW to verify Windows 11 loads the cursor natively."""
    user32 = ctypes.windll.user32
    user32.LoadCursorFromFileW.argtypes = [ctypes.c_wchar_p]
    user32.LoadCursorFromFileW.restype = ctypes.c_void_p
    user32.DestroyCursor.argtypes = [ctypes.c_void_p]
    hcur = user32.LoadCursorFromFileW(str(path))
    if not hcur:
        raise RuntimeError(f"Win32 LoadCursorFromFileW FAILED for {path}")
    user32.DestroyCursor(hcur)
    return True


# ==============================================================================
# QA & SHOWCASE POSTER GENERATOR
# ==============================================================================

def render_qa_and_preview_sheets(rendered_items, out_dir, preview_path):
    """
    Generates:
    1) High-res 17-cursor Dark Showcase Poster (Preview.png)
    2) Dual Light (#F8FAFC) + Dark (#0B0F14) 1:1 64px & 32px + Hotspot Crosshair QA Sheet
    """
    # 1. Official Pack Preview Poster (1920 x 1220)
    pw, ph = 1920, 1240
    poster = Image.new("RGBA", (pw, ph), (11, 15, 20, 255))
    pd = ImageDraw.Draw(poster)

    # Subtle cyber grid lines
    for gx in range(0, pw, 60):
        pd.line([(gx, 0), (gx, ph)], fill=(18, 28, 38, 255), width=1)
    for gy in range(0, ph, 60):
        pd.line([(0, gy), (pw, gy)], fill=(18, 28, 38, 255), width=1)

    font_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    try:
        f_title = ImageFont.truetype(str(font_dir / "segoeuib.ttf"), 44)
        f_sub = ImageFont.truetype(str(font_dir / "segoeui.ttf"), 22)
        f_lbl = ImageFont.truetype(str(font_dir / "segoeuib.ttf"), 18)
        f_role = ImageFont.truetype(str(font_dir / "segoeui.ttf"), 14)
    except Exception:
        f_title = f_sub = f_lbl = f_role = ImageFont.load_default()

    pd.text((64, 38), "JRAltd_Inc  //  NEON TECH CURSOR PACK", fill=(57, 255, 20, 255), font=f_title)
    pd.text((64, 94), "Complete Windows 11 Edition  •  All 17 Native System Roles + Bonus Alternates  •  True Multi-DPI (32px–128px) & 60Hz Animated .ANI", fill=(0, 229, 255, 255), font=f_sub)

    # 6 columns x 3 rows (17 main + 1 Bonus Tactical Link = 18 cards!)
    cols, rows = 6, 3
    cw, ch = 282, 316
    gap_x, gap_y = 22, 24
    start_x, start_y = 64, 156

    for idx, (label, sublabel, rgba_512, hotspot) in enumerate(rendered_items[:18]):
        r_idx = idx // cols
        c_idx = idx % cols
        x0 = start_x + c_idx * (cw + gap_x)
        y0 = start_y + r_idx * (ch + gap_y)

        # Card box
        pd.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=16, fill=(15, 22, 30, 255), outline=(28, 56, 72, 255), width=2)
        # Paste 176x176 crisp render + actual 32px 1:1 badge in corner!
        icon_176 = Image.fromarray(downsample_premultiplied(rgba_512, 176), mode="RGBA")
        icon_32 = Image.fromarray(downsample_premultiplied(rgba_512, 32), mode="RGBA")

        poster.alpha_composite(icon_176, (x0 + (cw - 176) // 2, y0 + 26))
        # Mini 1:1 32px preview pill at top-right of card
        pd.rounded_rectangle([x0 + cw - 52, y0 + 12, x0 + cw - 12, y0 + 52], radius=8, fill=(8, 12, 18, 255), outline=(40, 80, 95, 255), width=1)
        poster.alpha_composite(icon_32, (x0 + cw - 48, y0 + 16))

        bb1 = pd.textbbox((0, 0), label, font=f_lbl)
        pd.text((x0 + (cw - (bb1[2] - bb1[0])) // 2, y0 + 232), label, fill=(235, 248, 255, 255), font=f_lbl)
        bb2 = pd.textbbox((0, 0), sublabel, font=f_role)
        pd.text((x0 + (cw - (bb2[2] - bb2[0])) // 2, y0 + 262), sublabel, fill=(120, 185, 205, 255), font=f_role)

    poster.convert("RGB").save(preview_path, quality=95)

    # 2. QA Light vs Dark + Hotspot Verification Sheet
    qw, qh = 1800, 760
    qa = Image.new("RGBA", (qw, qh), (15, 20, 26, 255))
    qd = ImageDraw.Draw(qa)
    qd.rectangle([0, 380, qw, qh], fill=(245, 248, 252, 255))
    qd.text((30, 14), "DARK MODE QA (64px + 32px + Magenta Hotspot Pixel)", fill=(0, 235, 255, 255), font=f_lbl)
    qd.text((30, 394), "LIGHT MODE (#F5F8FC) CONTRAST QA (64px + 32px + Magenta Hotspot Pixel)", fill=(15, 30, 45, 255), font=f_lbl)

    for idx, (label, _, rgba_512, (hx, hy)) in enumerate(rendered_items[:18]):
        col = idx % 9
        row = idx // 9
        bx = 30 + col * 195
        for mode_idx, base_y in enumerate((56, 436)):
            by = base_y + row * 155
            im64 = Image.fromarray(downsample_premultiplied(rgba_512, 64), mode="RGBA")
            im32 = Image.fromarray(downsample_premultiplied(rgba_512, 32), mode="RGBA")
            qa.alpha_composite(im64, (bx, by))
            qa.alpha_composite(im32, (bx + 80, by + 16))
            # Plot exact magenta hotspot dot on 64px preview
            hx64 = int(round(hx * 64 / CANVAS))
            hy64 = int(round(hy * 64 / CANVAS))
            qd.ellipse([bx + hx64 - 2, by + hy64 - 2, bx + hx64 + 2, by + hy64 + 2], fill=(255, 0, 200, 255))
            txt_col = (210, 230, 240, 255) if mode_idx == 0 else (20, 35, 50, 255)
            qd.text((bx, by + 74), label[:18], fill=txt_col, font=f_role)

    qa_path = out_dir / "qa_light_dark_hotspots.png"
    qa.convert("RGB").save(qa_path)
    return qa_path


def main():
    scratch_out = Path(r"C:\Users\jralt\.gemini\antigravity\brain\0f707785-f44d-4fdb-a429-10a3a8273f01\scratch\pack_build")
    pack_dir = scratch_out / "JRAltd_NeonTech_Cursors"
    bonus_dir = pack_dir / "Bonus"
    pack_dir.mkdir(parents=True, exist_ok=True)
    bonus_dir.mkdir(parents=True, exist_ok=True)

    print("Rendering 17 primary Windows 11 Neon Tech cursors + Bonus variants...")

    # Static & Animated definitions
    c01 = build_normal_arrow(with_jr=True, scale=1.0)
    c02 = build_help_cursor()
    f03 = build_working_frames(24)
    f04 = build_busy_frames(24)
    c05 = build_precision_cursor()
    c06 = build_text_ibeam()
    c07 = build_handwriting_stylus()
    c08 = build_unavailable_cursor()
    c09 = build_dual_resize(90.0)    # NS
    c10 = build_dual_resize(0.0)     # WE
    c11 = build_dual_resize(45.0)    # NWSE
    c12 = build_dual_resize(135.0)   # NESW
    c13 = build_move_cursor()
    c14 = build_alternate_uparrow()
    c15 = build_cyber_gauntlet_link(pulse=1.0)
    c16 = build_pin_cursor()
    c17 = build_person_cursor()

    # Bonus variants
    b_normal_clean = build_normal_arrow(with_jr=False, scale=1.0)
    b_link_chevron = build_tactical_chevron_link()
    b_busy_static = f04[0]

    # Subtle 20-frame breathing neon pulse for Bonus Normal & Link .ani
    b_normal_pulse_frames = [
        build_normal_arrow(with_jr=True, scale=1.0, pulse=0.88 + 0.26 * (0.5 + 0.5 * math.sin(2 * math.pi * i / 20)))
        for i in range(20)
    ]
    b_link_pulse_frames = [
        build_cyber_gauntlet_link(pulse=0.88 + 0.28 * (0.5 + 0.5 * math.sin(2 * math.pi * i / 20)))
        for i in range(20)
    ]

    # Write main 17 cursors
    static_specs = [
        ("01_Normal.cur", c01, (32, 32)),
        ("02_Help.cur", c02, (32, 32)),
        ("05_Precision.cur", c05, (256, 256)),
        ("06_Text.cur", c06, (256, 256)),
        ("07_Handwriting.cur", c07, (32, 32)),
        ("08_Unavailable.cur", c08, (256, 256)),
        ("09_Resize_NS.cur", c09, (256, 256)),
        ("10_Resize_WE.cur", c10, (256, 256)),
        ("11_Resize_NWSE.cur", c11, (256, 256)),
        ("12_Resize_NESW.cur", c12, (256, 256)),
        ("13_Move.cur", c13, (256, 256)),
        ("14_Alternate.cur", c14, (256, 32)),
        ("15_Link.cur", c15, (160, 64)),
        ("16_Pin.cur", c16, (32, 32)),
        ("17_Person.cur", c17, (32, 32)),
    ]

    for fname, img, hs in static_specs:
        out_p = pack_dir / fname
        out_p.write_bytes(build_cur_bytes(img, hs, sizes=(128, 96, 64, 48, 32)))
        verify_windows_cursor(out_p)
        print(f"  [OK] {fname} ({out_p.stat().st_size:,} bytes) - Win32 verified")

    ani_specs = [
        (pack_dir / "03_Working.ani", f03, (32, 32), 2, "JRAltd Neon Tech - Working"),
        (pack_dir / "04_Busy.ani", f04, (256, 256), 2, "JRAltd Neon Tech - Busy"),
        (bonus_dir / "01_Normal_Pulse.ani", b_normal_pulse_frames, (32, 32), 3, "JRAltd Neon Tech - Normal Pulse"),
        (bonus_dir / "15_Link_Pulse.ani", b_link_pulse_frames, (160, 64), 3, "JRAltd Neon Tech - Link Pulse"),
    ]
    for out_p, frames, hs, rate, title in ani_specs:
        out_p.write_bytes(build_ani_bytes(frames, hs, jif_rate=rate, sizes=(64, 48, 32), title=title))
        verify_windows_cursor(out_p)
        print(f"  [OK] {out_p.relative_to(pack_dir)} ({out_p.stat().st_size:,} bytes) - Win32 verified")

    bonus_statics = [
        ("01_Normal_Unbranded.cur", b_normal_clean, (32, 32)),
        ("04_Busy_Static.cur", b_busy_static, (256, 256)),
        ("15_Link_Tactical_Chevron.cur", b_link_chevron, (32, 32)),
    ]
    for fname, img, hs in bonus_statics:
        out_p = bonus_dir / fname
        out_p.write_bytes(build_cur_bytes(img, hs, sizes=(128, 96, 64, 48, 32)))
        verify_windows_cursor(out_p)
        print(f"  [OK] Bonus/{fname} ({out_p.stat().st_size:,} bytes) - Win32 verified")

    showcase_items = [
        ("Normal Select", "01_Normal.cur (JR)", c01, (32, 32)),
        ("Help Select", "02_Help.cur", c02, (32, 32)),
        ("Working (60Hz)", "03_Working.ani", f03[3], (32, 32)),
        ("Busy (60Hz)", "04_Busy.ani", f04[3], (256, 256)),
        ("Precision Select", "05_Precision.cur", c05, (256, 256)),
        ("Text Select", "06_Text.cur", c06, (256, 256)),
        ("Handwriting", "07_Handwriting.cur", c07, (32, 32)),
        ("Unavailable", "08_Unavailable.cur", c08, (256, 256)),
        ("Vertical Resize", "09_Resize_NS.cur", c09, (256, 256)),
        ("Horizontal Resize", "10_Resize_WE.cur", c10, (256, 256)),
        ("Diagonal Resize 1", "11_Resize_NWSE.cur", c11, (256, 256)),
        ("Diagonal Resize 2", "12_Resize_NESW.cur", c12, (256, 256)),
        ("Move", "13_Move.cur", c13, (256, 256)),
        ("Alternate Select", "14_Alternate.cur", c14, (256, 32)),
        ("Link Select", "15_Link.cur", c15, (160, 64)),
        ("Location (Win11)", "16_Pin.cur", c16, (32, 32)),
        ("Person (Win11)", "17_Person.cur", c17, (32, 32)),
        ("Bonus Tactical Link", "Bonus/Chevron", b_link_chevron, (32, 32)),
    ]

    preview_p = pack_dir / "Preview.png"
    qa_p = render_qa_and_preview_sheets(showcase_items, scratch_out, preview_p)
    print(f"Saved Preview: {preview_p}")
    print(f"Saved QA Sheet: {qa_p}")


if __name__ == "__main__":
    main()
