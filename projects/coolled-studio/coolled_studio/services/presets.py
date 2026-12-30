"""Preset & playlist storage manager (~/.coolled_studio/presets.json)."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ..protocol.constants import MODE_SCROLL_LEFT, MODE_STATIC


@dataclass
class LedPreset:
    """A saved LED display preset (text banner, media file, or pixel-art frames)."""

    id: str
    name: str
    kind: str  # "text", "media", "widget"
    duration_s: int = 8
    payload: dict[str, Any] = field(default_factory=dict)


def default_presets() -> list[LedPreset]:
    """Built-in starter presets so new users have ready-to-send examples."""
    return [
        LedPreset(
            id="starter-welcome",
            name="Neon Welcome",
            kind="text",
            duration_s=8,
            payload={
                "text": "<#00FFFF>JRALTD <#FF00FF>COOLLED <#FFFF00>STUDIO",
                "color": "#00FFFF",
                "bg_color": "#000000",
                "rainbow": False,
                "mode": MODE_SCROLL_LEFT,
                "speed": 180,
                "font_size": 14,
            },
        ),
        LedPreset(
            id="starter-on-air",
            name="ON AIR Badge",
            kind="text",
            duration_s=10,
            payload={
                "text": "<#FF0000>● ON AIR",
                "color": "#FF0000",
                "bg_color": "#000000",
                "rainbow": False,
                "mode": MODE_STATIC,
                "speed": 140,
                "font_size": 14,
            },
        ),
        LedPreset(
            id="starter-rainbow",
            name="Rainbow Ticker",
            kind="text",
            duration_s=8,
            payload={
                "text": "NOW STREAMING LIVE!",
                "color": "#FFFFFF",
                "bg_color": "#000000",
                "rainbow": True,
                "mode": MODE_SCROLL_LEFT,
                "speed": 190,
                "font_size": 14,
            },
        ),
    ]


class PresetStore:
    """Persistent JSON store for user presets and playlists."""

    def __init__(self, path: str | Path | None = None) -> None:
        if path is None:
            self.path = Path.home() / ".coolled_studio" / "presets.json"
        else:
            self.path = Path(path)
        self.presets: list[LedPreset] = []
        self.load()

    def load(self) -> list[LedPreset]:
        if not self.path.exists():
            self.presets = default_presets()
            return self.presets
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("presets", raw) if isinstance(raw, dict) else raw
            loaded: list[LedPreset] = []
            for entry in items:
                loaded.append(
                    LedPreset(
                        id=str(entry.get("id") or uuid.uuid4().hex[:8]),
                        name=str(entry.get("name", "Untitled")),
                        kind=str(entry.get("kind", "text")),
                        duration_s=max(2, int(entry.get("duration_s", 8))),
                        payload=dict(entry.get("payload", {})),
                    )
                )
            self.presets = loaded if loaded else default_presets()
        except (OSError, ValueError, TypeError):
            self.presets = default_presets()
        return self.presets

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": 1, "presets": [asdict(p) for p in self.presets]}
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def add_preset(
        self,
        name: str,
        kind: str,
        payload: dict[str, Any],
        duration_s: int = 8,
    ) -> LedPreset:
        preset = LedPreset(
            id=uuid.uuid4().hex[:8],
            name=name.strip() or "Untitled Preset",
            kind=kind,
            duration_s=max(2, int(duration_s)),
            payload=dict(payload),
        )
        self.presets.append(preset)
        self.save()
        return preset

    def delete_preset(self, preset_id: str) -> bool:
        before = len(self.presets)
        self.presets = [p for p in self.presets if p.id != preset_id]
        if len(self.presets) != before:
            self.save()
            return True
        return False
