"""Modern dark Neon Tech Qt stylesheet for CoolLED Studio."""

from __future__ import annotations

DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0d1117;
    color: #e6edf3;
    font-family: "Segoe UI", "Inter", "DejaVu Sans", sans-serif;
    font-size: 13px;
}

QFrame#TopBar, QFrame#PreviewCard, QGroupBox {
    background-color: #161b22;
    border: 1px solid #263040;
    border-radius: 10px;
}

QGroupBox {
    margin-top: 12px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
    color: #8be9fd;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    background-color: #161b22;
}

QTabWidget::pane {
    border: 1px solid #263040;
    border-radius: 10px;
    background-color: #11161d;
    top: -1px;
}

QTabBar::tab {
    background-color: #161b22;
    color: #8b949e;
    border: 1px solid #263040;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 8px 16px;
    margin-right: 4px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #1f2937;
    color: #00e5ff;
    border-color: #00e5ff;
}

QTabBar::tab:hover:!selected {
    color: #e6edf3;
    background-color: #1b222c;
}

QPushButton {
    background-color: #21262d;
    color: #e6edf3;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #2b3340;
    border-color: #00e5ff;
}

QPushButton:pressed {
    background-color: #161b22;
}

QPushButton:disabled {
    background-color: #161b22;
    color: #56606b;
    border-color: #21262d;
}

QPushButton#PrimaryButton {
    background-color: #008ca8;
    color: #ffffff;
    border: 1px solid #00e5ff;
}

QPushButton#PrimaryButton:hover {
    background-color: #00a8c8;
}

QPushButton#AccentButton {
    background-color: #7c3aed;
    color: #ffffff;
    border: 1px solid #a78bfa;
}

QPushButton#AccentButton:hover {
    background-color: #8b5cf6;
}

QPushButton#DangerButton {
    background-color: #7f1d1d;
    color: #fecaca;
    border: 1px solid #ef4444;
}

QPushButton#DangerButton:hover {
    background-color: #991b1b;
}

QPushButton[checked="true"] {
    background-color: #0e4a5a;
    border: 1px solid #00e5ff;
    color: #00e5ff;
}

QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {
    background-color: #0b0f14;
    color: #e6edf3;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 5px 8px;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: #00e5ff;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #161b22;
    color: #e6edf3;
    selection-background-color: #0e4a5a;
    selection-color: #00e5ff;
    border: 1px solid #30363d;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #21262d;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #00e5ff;
    border: 1px solid #0b0f14;
    width: 14px;
    height: 14px;
    margin: -4px 0;
    border-radius: 7px;
}

QSlider::sub-page:horizontal {
    background: #008ca8;
    border-radius: 3px;
}

QTableWidget, QListWidget {
    background-color: #0b0f14;
    alternate-background-color: #11161d;
    border: 1px solid #263040;
    border-radius: 8px;
    gridline-color: #1f2630;
    selection-background-color: #0e4a5a;
    selection-color: #ffffff;
}

QHeaderView::section {
    background-color: #161b22;
    color: #8be9fd;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #263040;
    font-weight: 600;
}

QProgressBar {
    background-color: #0b0f14;
    border: 1px solid #263040;
    border-radius: 5px;
    text-align: center;
    color: #e6edf3;
    height: 16px;
}

QProgressBar::chunk {
    background-color: #00c4de;
    border-radius: 4px;
}

QLabel#StatusPillConnected {
    background-color: #064e3b;
    color: #6ee7b7;
    border: 1px solid #10b981;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 700;
}

QLabel#StatusPillDisconnected {
    background-color: #2c1618;
    color: #fca5a5;
    border: 1px solid #ef4444;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 700;
}

QLabel#MutedLabel {
    color: #8b949e;
    font-size: 12px;
}

QCheckBox {
    spacing: 6px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #30363d;
    background-color: #0b0f14;
}

QCheckBox::indicator:checked {
    background-color: #00a8c8;
    border-color: #00e5ff;
}

QScrollBar:vertical, QScrollBar:horizontal {
    background: #0d1117;
    width: 10px;
    height: 10px;
}

QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: #30363d;
    border-radius: 5px;
    min-height: 24px;
    min-width: 24px;
}

QScrollBar::handle:hover {
    background: #00a8c8;
}

QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}
"""
