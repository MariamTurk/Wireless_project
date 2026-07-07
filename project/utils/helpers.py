"""General helper functions for frequency formatting, channels, and exports."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def hz_to_mhz(frequency_hz: np.ndarray | float) -> np.ndarray | float:
    """Convert a frequency value or array from Hz to MHz."""

    return np.asarray(frequency_hz) / 1e6 if not np.isscalar(frequency_hz) else frequency_hz / 1e6


def mhz_to_hz(frequency_mhz: float) -> float:
    """Convert a frequency value from MHz to Hz."""

    return frequency_mhz * 1e6


def dbfs(power: np.ndarray, floor: float = 1e-20) -> np.ndarray:
    """Convert linear power values to decibels with a numerical safety floor."""

    return 10.0 * np.log10(np.maximum(power, floor))


def timestamp_slug() -> str:
    """Return a filesystem-friendly UTC timestamp used in result filenames."""

    return datetime.utcnow().strftime("%Y%m%d_%H%M%S")


def ensure_directory(path: Path) -> Path:
    """Create a directory when needed and return the same path."""

    path.mkdir(parents=True, exist_ok=True)
    return path


def export_measurements_csv(path: Path, rows: list[dict[str, Any]]) -> Path:
    """Export measurement dictionaries to a CSV file and return the output path."""

    ensure_directory(path.parent)
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def export_snapshot_npz(path: Path, frequencies_hz: np.ndarray, power_db: np.ndarray, metadata: Any) -> Path:
    """Export a spectrum snapshot as a compressed NumPy archive."""

    ensure_directory(path.parent)
    meta = asdict(metadata) if is_dataclass(metadata) else dict(metadata or {})
    np.savez_compressed(path, frequencies_hz=frequencies_hz, power_db=power_db, metadata=meta)
    return path
