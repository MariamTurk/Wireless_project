"""Power spectral density estimation routines."""

from __future__ import annotations

import numpy as np

from spectrum.fft_processor import FFTProcessor


class PSDProcessor:
    """Estimate power spectral density from complex IQ samples."""

    def __init__(self, fft_processor: FFTProcessor) -> None:
        """Initialize the PSD processor with a reusable FFT processor."""

        self.fft_processor = fft_processor

    def compute(self, iq_samples: np.ndarray, center_frequency_hz: float) -> tuple[np.ndarray, np.ndarray]:
        """Return absolute frequency bins in Hz and PSD values in dB/Hz."""

        fft_values = self.fft_processor.compute_fft(iq_samples)
        fs = self.fft_processor.sample_rate_hz
        window_power = max(self.fft_processor.window_power, 1e-12)
        psd_linear = (np.abs(fft_values) ** 2) / (fs * window_power)
        psd_db = 10.0 * np.log10(np.maximum(psd_linear, 1e-20))
        return self.fft_processor.frequency_axis(center_frequency_hz), psd_db

    @staticmethod
    def smooth(power_db: np.ndarray, alpha: float = 0.25, previous: np.ndarray | None = None) -> np.ndarray:
        """Apply exponential smoothing to PSD values for a stable display."""

        if previous is None or previous.shape != power_db.shape:
            return power_db
        alpha = float(np.clip(alpha, 0.0, 1.0))
        return alpha * power_db + (1.0 - alpha) * previous
