"""CoolLED Studio entry point (PySide6 + qasync desktop app & CLI BLE scanner)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from coolled_studio import __app_name__, __version__


async def _run_cli_scan(timeout: float, include_all: bool) -> int:
    from coolled_studio.ble.scanner import scan_ble_devices

    print(f"{__app_name__} v{__version__} — Scanning BLE devices for {timeout:.1f}s...")
    devices = await scan_ble_devices(timeout=timeout, include_all=include_all)
    if not devices:
        print("No matching BLE devices found. Try --all to list every nearby BLE device.")
        return 0

    print(f"{'Name':24s} {'MAC Address':20s} {'RSSI':>6s}  {'Protocol Family':30s} {'Size':10s}")
    print("-" * 96)
    for d in devices:
        size = d.scan_info.matrix_size if d.scan_info else "unknown"
        print(
            f"{d.name[:24]:24s} {d.address:20s} {d.rssi:4d}dB  "
            f"{d.device_family.display_name[:30]:30s} {size:10s}"
        )
        if d.raw_manufacturer_data:
            print(f"    Manufacturer Data: {d.manufacturer_hex}")
    return 0


def _launch_gui(demo_mode: bool = False) -> int:
    from pathlib import Path

    import qasync
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from coolled_studio.ui.main_window import MainWindow
    from coolled_studio.ui.theme import DARK_STYLESHEET

    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setStyleSheet(DARK_STYLESHEET)

    # Load bundled or local app icon if available
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for candidate in (base_dir / "coolled_icon.ico", Path(__file__).resolve().parent / "coolled_icon.ico"):
        if candidate.exists():
            app.setWindowIcon(QIcon(str(candidate)))
            break

    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)

    window = MainWindow(demo_mode=demo_mode)
    window.show()

    with loop:
        return int(loop.run_forever())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="coolled-studio",
        description="Windows Desktop Controller for CoolLED1248-compatible BLE LED displays.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Launch with the Virtual LED Simulator connected automatically.",
    )
    parser.add_argument(
        "--scan-only",
        action="store_true",
        help="Run a quick command-line BLE scan and print detected signs without launching the GUI.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="With --scan-only, include all named BLE devices for diagnostics.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=6.0,
        help="BLE scan duration in seconds for --scan-only (default: 6.0).",
    )
    parser.add_argument(
        "--make-icon",
        action="store_true",
        help="Generate coolled_icon.ico for Windows EXE/installer packaging and exit.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable verbose debug logging.",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if args.make_icon:
        from pathlib import Path

        from coolled_studio.ui.icon_gen import generate_app_icon

        icon_path = generate_app_icon(Path(__file__).resolve().parent / "coolled_icon.ico")
        print(f"Generated icon: {icon_path}")
        return 0

    if args.scan_only:
        return asyncio.run(_run_cli_scan(timeout=args.timeout, include_all=args.all))

    return _launch_gui(demo_mode=args.demo)


if __name__ == "__main__":
    raise SystemExit(main())
