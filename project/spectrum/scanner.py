"""High-level spectrum scanning orchestration."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from config import ReceiverConfig
from spectrum.fft_processor import FFTProcessor
from spectrum.peak_detector import ChannelOccupancy, Peak, PeakDetector
from spectrum.psd import PSDProcessor
from spectrum.receiver import PlutoReceiver
from spectrum.stitcher import SpectrumStitcher
from spectrum.waterfall import WaterfallBuffer


@dataclass(slots=True)
class ScannerStatus:
    """Runtime status for GUI telemetry during scanning."""

    current_frequency_hz: float
    sweep_progress: float
    frames_per_second: float
    sample_rate_hz: float
    rf_bandwidth_hz: float
    gain_db: float
    receiver_state: str
    transmitter_state: str = "Idle"


@dataclass(slots=True)
class SpectrumFrame:
    """One processed spectrum frame emitted by the scanner."""

    center_frequency_hz: float
    frequencies_hz: np.ndarray
    power_db: np.ndarray
    waterfall: np.ndarray
    peaks: list[Peak]
    occupancy: ChannelOccupancy
    timestamp: float = field(default_factory=time.time)
    status: ScannerStatus | None = None

    def rows(self) -> list[dict[str, float]]:
        """Convert frame measurements into CSV-ready row dictionaries."""

        return [
            {
                "timestamp": self.timestamp,
                "center_frequency_hz": self.center_frequency_hz,
                "frequency_hz": float(freq),
                "power_db": float(power),
            }
            for freq, power in zip(self.frequencies_hz, self.power_db)
        ]


class SpectrumScanner:
    """Perform automatic frequency sweeps and process IQ into spectrum frames."""

    def __init__(self, config: ReceiverConfig, logger: logging.Logger | None = None) -> None:
        """Initialize scanner dependencies from a receiver configuration."""

        self.config = config
        self.logger = logger or logging.getLogger(__name__)
        self.receiver = PlutoReceiver(config, self.logger)
        self.fft_processor = FFTProcessor(config.fft_size, config.sample_rate_hz)
        self.psd_processor = PSDProcessor(self.fft_processor)
        self.peak_detector = PeakDetector(config.peak_threshold_db, config.noise_margin_db)
        self.waterfall = WaterfallBuffer(max_rows=250)
        self.stitcher = SpectrumStitcher(config.start_frequency_hz, config.end_frequency_hz)
        self._stop_event = threading.Event()
        self._previous_power: np.ndarray | None = None
        self._last_frame_time = time.monotonic()
        self._last_fps = 0.0

    def connect(self) -> object:
        """Connect the underlying receiver and return device information."""

        return self.receiver.connect()

    def stop(self) -> None:
        """Request the scan loop to stop."""

        self._stop_event.set()

    def reset(self) -> None:
        """Reset stop state, smoothing history, and waterfall history."""

        self._stop_event.clear()
        self._previous_power = None
        self.waterfall.clear()
        self.stitcher.reset()

    def update_config(self, config: ReceiverConfig) -> None:
        """Update scanner settings and dependent DSP components."""

        config.validate()
        self.config = config
        self.receiver.apply_config(config)
        self.fft_processor.update(config.fft_size, config.sample_rate_hz)
        self.peak_detector = PeakDetector(config.peak_threshold_db, config.noise_margin_db)
        self.stitcher.update_band(config.start_frequency_hz, config.end_frequency_hz)
        self.reset()

    def center_frequencies(self) -> np.ndarray:
        """Return sweep center frequencies that cover the requested band."""

        return np.arange(
            self.config.start_frequency_hz,
            self.config.end_frequency_hz + self.config.sweep_step_hz,
            self.config.sweep_step_hz,
        )

    def scan_once(self, center_frequency_hz: float, sweep_progress: float = 0.0) -> SpectrumFrame:
        """Tune, acquire, process, and return a single spectrum frame."""

        self.receiver.configure_frequency(center_frequency_hz)
        samples = self.receiver.read_samples()
        frequencies_hz, power_db = self.psd_processor.compute(samples, center_frequency_hz)
        power_db = self.psd_processor.smooth(power_db, previous=self._previous_power)
        self._previous_power = power_db

        stitched_frequencies_hz, stitched_power_db = self.stitcher.add_segment(frequencies_hz, power_db)
        peaks = self.peak_detector.detect(stitched_frequencies_hz, stitched_power_db)
        occupancy = self.peak_detector.channel_occupancy(
            self.config.start_frequency_hz,
            self.config.end_frequency_hz,
            self.config.channel_width_hz,
            peaks,
        )
        waterfall = self.waterfall.add_row(stitched_frequencies_hz, stitched_power_db)
        now = time.monotonic()
        elapsed = max(now - self._last_frame_time, 1e-9)
        self._last_frame_time = now
        self._last_fps = 0.2 * (1.0 / elapsed) + 0.8 * self._last_fps if self._last_fps else 1.0 / elapsed
        status = ScannerStatus(
            current_frequency_hz=center_frequency_hz,
            sweep_progress=sweep_progress,
            frames_per_second=self._last_fps,
            sample_rate_hz=self.config.sample_rate_hz,
            rf_bandwidth_hz=self.config.rf_bandwidth_hz,
            gain_db=self.config.gain_db,
            receiver_state="Scanning",
        )
        return SpectrumFrame(
            center_frequency_hz,
            stitched_frequencies_hz,
            stitched_power_db,
            waterfall,
            peaks,
            occupancy,
            status=status,
        )

    def reconnect(self, retries: int = 3, delay_seconds: float = 1.0) -> bool:
        """Attempt to reconnect the receiver after a hardware failure."""

        self.receiver.disconnect()
        for attempt in range(1, retries + 1):
            if self._stop_event.is_set():
                return False
            try:
                self.logger.warning("Attempting PlutoSDR reconnection %d/%d.", attempt, retries)
                self.connect()
                self.logger.info("PlutoSDR reconnection succeeded.")
                return True
            except Exception:
                self.logger.exception("PlutoSDR reconnection attempt failed.")
                time.sleep(delay_seconds)
        return False

    def run(self, callback: callable, error_callback: callable | None = None) -> None:
        """Run a continuous scan loop and invoke ``callback`` for every frame."""

        self.reset()
        try:
            if not self.receiver.connected:
                self.connect()
            while not self._stop_event.is_set():
                centers = self.center_frequencies()
                self.stitcher.reset()
                for index, center_frequency_hz in enumerate(centers, start=1):
                    if self._stop_event.is_set():
                        break
                    try:
                        frame = self.scan_once(float(center_frequency_hz), index / max(len(centers), 1))
                    except Exception:
                        self.logger.exception("Scan frame failed; attempting automatic reconnection.")
                        if not self.reconnect():
                            raise
                        continue
                    callback(frame)
        except Exception as exc:  # pragma: no cover - integration behavior
            self.logger.exception("Spectrum scan failed.")
            if error_callback is not None:
                error_callback(exc)
            else:
                raise
        finally:
            self.receiver.disconnect()
