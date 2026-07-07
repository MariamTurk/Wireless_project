"""Application configuration models for the PlutoSDR spectrum sensing system."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"
LOG_DIR = RESULTS_DIR / "logs"
PROFILES_DIR = PROJECT_ROOT / "profiles"
DEFAULT_PLUTO_URI = "ip:192.168.2.1"


@dataclass(slots=True)
class ReceiverConfig:
    """Runtime configuration for an ADALM-PLUTO receiver sweep."""

    uri: str = DEFAULT_PLUTO_URI
    start_frequency_hz: float = 2.400e9
    end_frequency_hz: float = 2.500e9
    sample_rate_hz: float = 2.0e6
    rf_bandwidth_hz: float = 2.0e6
    fft_size: int = 4096
    gain_db: float = 30.0
    sweep_step_hz: float = 1.0e6
    samples_per_buffer: int = 4096
    channel_width_hz: float = 1.0e6
    peak_threshold_db: float = -55.0
    noise_margin_db: float = 8.0
    simulation_mode: bool = False

    def validate(self) -> None:
        """Validate the receiver configuration and raise ``ValueError`` on errors."""

        if self.start_frequency_hz <= 0 or self.end_frequency_hz <= 0:
            raise ValueError("Frequencies must be positive.")
        if self.end_frequency_hz <= self.start_frequency_hz:
            raise ValueError("End frequency must be higher than start frequency.")
        if self.sample_rate_hz <= 0:
            raise ValueError("Sample rate must be positive.")
        if self.rf_bandwidth_hz <= 0:
            raise ValueError("RF bandwidth must be positive.")
        if self.fft_size < 256 or self.fft_size & (self.fft_size - 1):
            raise ValueError("FFT size must be a power of two and at least 256.")
        if self.sweep_step_hz <= 0:
            raise ValueError("Sweep step must be positive.")
        if self.samples_per_buffer < self.fft_size:
            raise ValueError("Samples per buffer must be greater than or equal to FFT size.")
        if self.channel_width_hz <= 0:
            raise ValueError("Channel width must be positive.")


@dataclass(slots=True)
class TransmitterConfig:
    """Runtime configuration for an ADALM-PLUTO interference transmitter."""

    uri: str = DEFAULT_PLUTO_URI
    center_frequency_hz: float = 2.450e9
    sample_rate_hz: float = 2.0e6
    rf_bandwidth_hz: float = 2.0e6
    output_power_db: float = -30.0
    signal_type: str = "cw"
    tone_frequency_hz: float = 100e3
    buffer_size: int = 8192
    cyclic: bool = True

    def validate(self) -> None:
        """Validate the transmitter configuration and raise ``ValueError`` on errors."""

        if self.center_frequency_hz <= 0:
            raise ValueError("Center frequency must be positive.")
        if self.sample_rate_hz <= 0:
            raise ValueError("Sample rate must be positive.")
        if self.rf_bandwidth_hz <= 0:
            raise ValueError("RF bandwidth must be positive.")
        if self.buffer_size < 1024:
            raise ValueError("Buffer size must be at least 1024 samples.")
        if self.signal_type.lower() not in {"cw", "white_noise", "wideband_noise"}:
            raise ValueError("Signal type must be cw, white_noise, or wideband_noise.")
