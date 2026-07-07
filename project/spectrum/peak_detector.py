"""Signal peak detection and channel occupancy estimation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import find_peaks, peak_widths


@dataclass(slots=True)
class Peak:
    """Description of a detected active signal."""

    frequency_hz: float
    power_db: float
    bandwidth_hz: float
    left_edge_hz: float
    right_edge_hz: float


@dataclass(slots=True)
class ChannelOccupancy:
    """Summary of channel occupancy across a configured sensing band."""

    occupied_channels: list[tuple[float, float]]
    free_channels: list[tuple[float, float]]
    percentage: float


class PeakDetector:
    """Detect active RF signals and estimate occupied channels."""

    def __init__(self, threshold_db: float = -55.0, noise_margin_db: float = 8.0) -> None:
        """Initialize the detector with an absolute threshold and adaptive margin."""

        self.threshold_db = float(threshold_db)
        self.noise_margin_db = float(noise_margin_db)

    def detect(self, frequencies_hz: np.ndarray, power_db: np.ndarray) -> list[Peak]:
        """Detect spectral peaks and estimate each peak bandwidth."""

        if frequencies_hz.size == 0 or power_db.size == 0:
            return []

        noise_floor = float(np.median(power_db))
        threshold = max(self.threshold_db, noise_floor + self.noise_margin_db)
        spacing_hz = float(np.mean(np.diff(frequencies_hz))) if frequencies_hz.size > 1 else 1.0
        min_distance_bins = max(1, int(50_000 / max(abs(spacing_hz), 1.0)))
        peak_indices, properties = find_peaks(power_db, height=threshold, distance=min_distance_bins)

        if peak_indices.size == 0:
            return []

        widths, _, left_ips, right_ips = peak_widths(power_db, peak_indices, rel_height=0.5)
        peaks: list[Peak] = []
        for idx, width, left_ip, right_ip in zip(peak_indices, widths, left_ips, right_ips):
            left_idx = int(np.clip(np.floor(left_ip), 0, frequencies_hz.size - 1))
            right_idx = int(np.clip(np.ceil(right_ip), 0, frequencies_hz.size - 1))
            bandwidth_hz = max(float(width * abs(spacing_hz)), abs(spacing_hz))
            peaks.append(
                Peak(
                    frequency_hz=float(frequencies_hz[idx]),
                    power_db=float(power_db[idx]),
                    bandwidth_hz=bandwidth_hz,
                    left_edge_hz=float(frequencies_hz[left_idx]),
                    right_edge_hz=float(frequencies_hz[right_idx]),
                )
            )
        return peaks

    def channel_occupancy(
        self,
        start_frequency_hz: float,
        end_frequency_hz: float,
        channel_width_hz: float,
        peaks: list[Peak],
    ) -> ChannelOccupancy:
        """Calculate occupied and free channels from detected peaks."""

        channels: list[tuple[float, float]] = []
        current = start_frequency_hz
        while current < end_frequency_hz:
            channels.append((current, min(current + channel_width_hz, end_frequency_hz)))
            current += channel_width_hz

        occupied: list[tuple[float, float]] = []
        free: list[tuple[float, float]] = []

        for low_hz, high_hz in channels:
            is_occupied = any(peak.left_edge_hz <= high_hz and peak.right_edge_hz >= low_hz for peak in peaks)
            (occupied if is_occupied else free).append((low_hz, high_hz))

        percentage = 100.0 * len(occupied) / max(len(channels), 1)
        return ChannelOccupancy(occupied_channels=occupied, free_channels=free, percentage=percentage)
