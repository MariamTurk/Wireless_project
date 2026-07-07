"""FFT processing utilities for real-time spectrum analysis."""

from __future__ import annotations

import numpy as np
from scipy import signal


class FFTProcessor:
    """Window and transform IQ samples into centered frequency-domain data."""

    def __init__(self, fft_size: int, sample_rate_hz: float, window: str = "hann") -> None:
        """Initialize an FFT processor for a fixed transform size and sample rate."""

        self.fft_size = int(fft_size)
        self.sample_rate_hz = float(sample_rate_hz)
        self.window_name = window
        self.window = signal.get_window(window, self.fft_size, fftbins=True).astype(np.float64)
        self.window_power = np.sum(self.window**2)

    def update(self, fft_size: int, sample_rate_hz: float) -> None:
        """Update transform parameters when scan settings change."""

        self.__init__(fft_size=fft_size, sample_rate_hz=sample_rate_hz, window=self.window_name)

    def frequency_axis(self, center_frequency_hz: float) -> np.ndarray:
        """Return the centered FFT frequency axis in absolute Hz."""

        offsets = np.fft.fftshift(np.fft.fftfreq(self.fft_size, d=1.0 / self.sample_rate_hz))
        return center_frequency_hz + offsets

    def compute_fft(self, iq_samples: np.ndarray) -> np.ndarray:
        """Compute a centered complex FFT from IQ samples."""

        if iq_samples.size < self.fft_size:
            raise ValueError("Not enough samples for the configured FFT size.")

        segment = np.asarray(iq_samples[: self.fft_size], dtype=np.complex64)
        segment = segment - np.mean(segment)
        return np.fft.fftshift(np.fft.fft(segment * self.window, n=self.fft_size))

    def magnitude_db(self, iq_samples: np.ndarray) -> np.ndarray:
        """Return centered FFT magnitude in dB for quick visualization."""

        spectrum = self.compute_fft(iq_samples)
        magnitude = np.abs(spectrum) / max(np.sum(self.window), 1e-12)
        return 20.0 * np.log10(np.maximum(magnitude, 1e-12))
