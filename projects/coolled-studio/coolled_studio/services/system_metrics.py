"""Live Windows/PC telemetry collector & crisp LED widget frame renderer.

Renders live Clock, CPU/RAM/GPU gauges, Network throughput, and custom
notification banners directly to panel-sized RGB PIL Images.
"""

from __future__ import annotations

import shutil
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime

from PIL import Image, ImageDraw

from ..media.text_renderer import load_font


@dataclass
class SystemSnapshot:
    """Instantaneous PC telemetry snapshot."""

    timestamp: datetime
    cpu_percent: float
    ram_percent: float
    ram_used_gb: float
    ram_total_gb: float
    gpu_percent: float | None = None
    gpu_temp_c: float | None = None
    net_down_mbps: float = 0.0
    net_up_mbps: float = 0.0


class SystemMetricsCollector:
    """Cross-platform PC telemetry reader using ``psutil`` and optional ``nvidia-smi``."""

    def __init__(self) -> None:
        self._last_net_ts: float | None = None
        self._last_net_rx: int = 0
        self._last_net_tx: int = 0
        self._has_nvidia_smi: bool = shutil.which("nvidia-smi") is not None

    def sample(self) -> SystemSnapshot:
        now = datetime.now()
        cpu = 0.0
        ram_pct = 0.0
        ram_used_gb = 0.0
        ram_total_gb = 0.0
        down_mbps = 0.0
        up_mbps = 0.0

        try:
            import psutil

            cpu = float(psutil.cpu_percent(interval=None))
            vm = psutil.virtual_memory()
            ram_pct = float(vm.percent)
            ram_used_gb = vm.used / (1024**3)
            ram_total_gb = vm.total / (1024**3)

            net = psutil.net_io_counters()
            ts = time.monotonic()
            if self._last_net_ts is not None:
                dt = max(0.1, ts - self._last_net_ts)
                down_mbps = max(0.0, (net.bytes_recv - self._last_net_rx) * 8.0 / (dt * 1_000_000))
                up_mbps = max(0.0, (net.bytes_sent - self._last_net_tx) * 8.0 / (dt * 1_000_000))
            self._last_net_ts = ts
            self._last_net_rx = net.bytes_recv
            self._last_net_tx = net.bytes_sent
        except Exception:
            pass

        gpu_pct, gpu_temp = self._sample_nvidia_gpu()
        return SystemSnapshot(
            timestamp=now,
            cpu_percent=cpu,
            ram_percent=ram_pct,
            ram_used_gb=ram_used_gb,
            ram_total_gb=ram_total_gb,
            gpu_percent=gpu_pct,
            gpu_temp_c=gpu_temp,
            net_down_mbps=down_mbps,
            net_up_mbps=up_mbps,
        )

    def _sample_nvidia_gpu(self) -> tuple[float | None, float | None]:
        if not self._has_nvidia_smi:
            return None, None
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                timeout=1.5,
                text=True,
                creationflags=creationflags,
            ).strip()
            if not out:
                return None, None
            first_line = out.splitlines()[0]
            parts = [p.strip() for p in first_line.split(",")]
            return float(parts[0]), float(parts[1])
        except Exception:
            return None, None


def _draw_bar(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    w: int,
    h: int,
    percent: float,
    color: tuple[int, int, int],
) -> None:
    clamped = max(0.0, min(100.0, percent))
    fill_w = int(round((w - 2) * (clamped / 100.0)))
    # Subtle dark border using blue/cyan corner ticks
    draw.rectangle([x, y, x + w - 1, y + h - 1], outline=(0, 0, 255))
    if fill_w > 0:
        draw.rectangle([x + 1, y + 1, x + fill_w, y + h - 2], fill=color)


def _metric_color(percent: float) -> tuple[int, int, int]:
    if percent >= 85.0:
        return (255, 0, 0)
    if percent >= 60.0:
        return (255, 255, 0)
    return (0, 255, 0)


def render_widget_frame(
    widget_type: str,
    panel_width: int,
    panel_height: int,
    snapshot: SystemSnapshot,
    use_24h: bool = False,
    show_seconds: bool = True,
    accent_rgb: tuple[int, int, int] = (0, 255, 255),
    notification_text: str = "",
) -> Image.Image:
    """Render a live PC widget directly into a crisp ``(panel_width, panel_height)`` image."""
    img = Image.new("RGB", (panel_width, panel_height), (0, 0, 0))
    draw = ImageDraw.Draw(img)

    if widget_type == "clock":
        fmt = "%H:%M:%S" if (use_24h and show_seconds) else (
            "%H:%M" if use_24h else ("%I:%M:%S" if show_seconds else "%I:%M %p")
        )
        clock_str = snapshot.timestamp.strftime(fmt)
        font_size = max(8, panel_height - 3)
        font = load_font(None, font_size)
        bbox = draw.textbbox((0, 0), clock_str, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if tw > panel_width - 2:
            font = load_font(None, max(7, int(font_size * (panel_width - 2) / max(1, tw))))
            bbox = draw.textbbox((0, 0), clock_str, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (panel_width - tw) // 2 - bbox[0]
        y = (panel_height - th) // 2 - bbox[1]
        draw.text((x, y), clock_str, fill=accent_rgb, font=font)
        return img

    if widget_type == "cpu_ram":
        if panel_height >= 24:
            font = load_font(None, 10)
            cpu_col = _metric_color(snapshot.cpu_percent)
            ram_col = _metric_color(snapshot.ram_percent)
            draw.text((1, 0), f"CPU {snapshot.cpu_percent:2.0f}%", fill=cpu_col, font=font)
            _draw_bar(draw, 1, 11, panel_width - 2, 4, snapshot.cpu_percent, cpu_col)
            draw.text((1, 16), f"RAM {snapshot.ram_percent:2.0f}%", fill=ram_col, font=font)
            _draw_bar(draw, 1, 27, panel_width - 2, 4, snapshot.ram_percent, ram_col)
        else:
            font = load_font(None, max(8, panel_height - 5))
            cpu_col = _metric_color(snapshot.cpu_percent)
            ram_col = _metric_color(snapshot.ram_percent)
            text_cpu = f"C{snapshot.cpu_percent:02.0f}"
            text_ram = f"R{snapshot.ram_percent:02.0f}"
            draw.text((1, 0), text_cpu, fill=cpu_col, font=font)
            draw.text((panel_width // 2 + 1, 0), text_ram, fill=ram_col, font=font)
            bar_y = max(panel_height - 4, 8)
            half_w = max(8, panel_width // 2 - 2)
            _draw_bar(draw, 1, bar_y, half_w, 4, snapshot.cpu_percent, cpu_col)
            _draw_bar(draw, panel_width // 2 + 1, bar_y, half_w, 4, snapshot.ram_percent, ram_col)
        return img

    if widget_type == "gpu":
        font = load_font(None, max(8, panel_height - 5))
        if snapshot.gpu_percent is not None:
            gpu_col = _metric_color(snapshot.gpu_percent)
            temp_str = f" {snapshot.gpu_temp_c:.0f}C" if snapshot.gpu_temp_c is not None else ""
            label = f"GPU {snapshot.gpu_percent:.0f}%{temp_str}"
            draw.text((1, 0), label, fill=gpu_col, font=font)
            _draw_bar(draw, 1, max(panel_height - 4, 8), panel_width - 2, 4, snapshot.gpu_percent, gpu_col)
        else:
            draw.text((1, max(0, (panel_height - 10) // 2)), "GPU N/A", fill=(255, 255, 0), font=font)
        return img

    if widget_type == "network":
        font = load_font(None, max(8, panel_height - 4))
        label = f"D:{snapshot.net_down_mbps:.1f} U:{snapshot.net_up_mbps:.1f}"
        draw.text((1, max(0, (panel_height - 11) // 2)), label, fill=(0, 255, 255), font=font)
        return img

    # Custom notification / alert banner
    msg = (notification_text or "ALERT!").strip()
    font = load_font(None, max(8, panel_height - 4))
    bbox = draw.textbbox((0, 0), msg, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = max(2, (panel_width - tw) // 2) - bbox[0]
    y = (panel_height - th) // 2 - bbox[1]
    draw.rectangle([0, 0, panel_width - 1, panel_height - 1], outline=(255, 0, 255))
    draw.text((x, y), msg, fill=accent_rgb, font=font)
    return img
