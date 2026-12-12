# roblox_manager/storage.py
"""Persistent settings storage for Roblox Multi-Client & RAM Manager."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional


def get_app_data_dir() -> Path:
    """Return a writable persistent user data directory."""
    candidates = []
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        candidates.append(Path(local_app) / "RobloxMultiManager")
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "data")
    else:
        candidates.append(Path(__file__).resolve().parent.parent / "data")
    candidates.append(Path(tempfile.gettempdir()) / "RobloxMultiManager")

    for path in candidates:
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return path
        except OSError:
            continue
    return Path(tempfile.gettempdir())


@dataclass
class AppSettings:
    auto_select_new: bool = True
    auto_disable_singleton: bool = True

    # Auto RAM Saver
    ram_auto_trim: bool = True
    ram_trim_interval_sec: int = 45
    ram_min_mb: float = 120.0
    ram_spawn_grace_sec: float = 15.0
    ram_cooldown_sec: float = 15.0
    ram_skip_foreground: bool = True

    # One-Screen Arrangement & Tab Manager
    layout_mode: str = "Auto Grid"
    monitor_mode: str = "Primary Monitor"
    window_width: int = 800
    window_height: int = 600
    scale_to_fit: bool = True
    restore_minimized_on_arrange: bool = True
    auto_arrange_new_clients: bool = False
    cascade_step: int = 36
    offset_left: int = 0
    offset_right: int = 0
    offset_top: int = 0
    offset_bottom: int = 0

    # Anti-Idle Maintenance
    auto_maintenance: bool = False
    maintenance_interval_min: int = 10
    maintenance_esc_count: int = 2
    preserve_minimized: bool = True
    trim_after_maintenance: bool = True


class SettingsStore:
    """Load and persist AppSettings in settings.json."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or (get_app_data_dir() / "settings.json")
        self.settings = self.load()

    def load(self) -> AppSettings:
        defaults = AppSettings()
        if not self.path.exists():
            return defaults
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return defaults
        for key, default_val in asdict(defaults).items():
            if key in raw:
                try:
                    if isinstance(default_val, bool):
                        setattr(defaults, key, bool(raw[key]))
                    elif isinstance(default_val, int):
                        setattr(defaults, key, int(raw[key]))
                    elif isinstance(default_val, float):
                        setattr(defaults, key, float(raw[key]))
                    else:
                        setattr(defaults, key, str(raw[key]))
                except Exception:
                    pass
        return defaults

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self.settings), indent=2), encoding="utf-8")
        tmp.replace(self.path)
