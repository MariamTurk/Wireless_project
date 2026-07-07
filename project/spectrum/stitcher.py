"""Spectrum stitching utilities for full-band sweep displays."""

from __future__ import annotations

import numpy as np


class SpectrumStitcher:
    """Merge PSD segments from a sweep into one continuous spectrum."""

    def __init__(self, start_frequency_hz: float, end_frequency_hz: float) -> None:
        """Initialize a stitcher for the requested display band."""

        self.start_frequency_hz = float(start_frequency_hz)
        self.end_frequency_hz = float(end_frequency_hz)
        self._frequencies: list[np.ndarray] = []
        self._powers: list[np.ndarray] = []

    def reset(self) -> None:
        """Remove all accumulated PSD segments for the current sweep."""

        self._frequencies.clear()
        self._powers.clear()

    def update_band(self, start_frequency_hz: float, end_frequency_hz: float) -> None:
        """Change the stitched output band and clear old sweep data."""

        self.start_frequency_hz = float(start_frequency_hz)
        self.end_frequency_hz = float(end_frequency_hz)
        self.reset()

    def add_segment(self, frequencies_hz: np.ndarray, power_db: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Add one PSD segment and return the de-duplicated stitched spectrum."""

        frequencies = np.asarray(frequencies_hz, dtype=np.float64)
        powers = np.asarray(power_db, dtype=np.float64)
        mask = (frequencies >= self.start_frequency_hz) & (frequencies <= self.end_frequency_hz)
        if np.any(mask):
            self._frequencies.append(frequencies[mask])
            self._powers.append(powers[mask])
        return self.stitched()

    def stitched(self) -> tuple[np.ndarray, np.ndarray]:
        """Return all accumulated segments as a sorted continuous PSD."""

        if not self._frequencies:
            return np.empty(0, dtype=np.float64), np.empty(0, dtype=np.float64)

        frequencies = np.concatenate(self._frequencies)
        powers = np.concatenate(self._powers)
        order = np.argsort(frequencies)
        frequencies = frequencies[order]
        powers = powers[order]

        rounded_hz = np.rint(frequencies).astype(np.int64)
        unique_hz, inverse = np.unique(rounded_hz, return_inverse=True)
        stitched_power = np.full(unique_hz.shape, -np.inf, dtype=np.float64)
        np.maximum.at(stitched_power, inverse, powers)
        return unique_hz.astype(np.float64), stitched_power
