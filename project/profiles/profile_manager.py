"""JSON profile management for receiver configurations."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from config import PROFILES_DIR, ReceiverConfig
from utils.helpers import ensure_directory


class ProfileManager:
    """Save and load named receiver configuration profiles as JSON files."""

    def __init__(self, profiles_dir: Path = PROFILES_DIR) -> None:
        """Initialize the profile store and create default profiles if needed."""

        self.profiles_dir = ensure_directory(profiles_dir)
        self.ensure_default_profiles()

    def ensure_default_profiles(self) -> None:
        """Create standard laboratory profiles when they do not already exist."""

        defaults = {
            "WiFi_2_4_GHz": ReceiverConfig(start_frequency_hz=2.400e9, end_frequency_hz=2.500e9),
            "GSM900": ReceiverConfig(start_frequency_hz=890e6, end_frequency_hz=960e6, sweep_step_hz=1e6),
            "GSM1800": ReceiverConfig(start_frequency_hz=1.710e9, end_frequency_hz=1.880e9, sweep_step_hz=1e6),
            "UMTS2100": ReceiverConfig(start_frequency_hz=1.920e9, end_frequency_hz=2.170e9, sweep_step_hz=2e6),
        }
        for name, config in defaults.items():
            path = self.profile_path(name)
            if not path.exists():
                self.save_profile(name, config)

    def profile_path(self, name: str) -> Path:
        """Return the JSON path for a profile name."""

        safe_name = name.replace(" ", "_")
        return self.profiles_dir / f"{safe_name}.json"

    def list_profiles(self) -> list[str]:
        """Return available profile names sorted alphabetically."""

        return sorted(path.stem for path in self.profiles_dir.glob("*.json"))

    def save_profile(self, name: str, config: ReceiverConfig) -> Path:
        """Save a receiver configuration under the given profile name."""

        config.validate()
        path = self.profile_path(name)
        with path.open("w", encoding="utf-8") as file:
            json.dump(asdict(config), file, indent=2)
        return path

    def load_profile(self, name: str) -> ReceiverConfig:
        """Load a receiver configuration from a named JSON profile."""

        with self.profile_path(name).open("r", encoding="utf-8") as file:
            data = json.load(file)
        config = ReceiverConfig(**data)
        config.validate()
        return config
