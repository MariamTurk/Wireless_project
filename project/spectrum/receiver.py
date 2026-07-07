"""ADALM-PLUTO receiver abstraction for IQ sample acquisition."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import numpy as np

from config import ReceiverConfig

try:
    import adi
    ADI_IMPORT_ERROR: Exception | None = None
except Exception as exc:  # pragma: no cover - exercised only on machines without pyadi-iio/libiio
    adi = None
    ADI_IMPORT_ERROR = exc


@dataclass(slots=True)
class DeviceInfo:
    """Basic receiver information shown in the GUI."""

    uri: str
    backend: str
    hardware: str
    sample_rate_hz: float
    rf_bandwidth_hz: float


class PlutoReceiver:
    """Configure and read IQ samples from an ADALM-PLUTO SDR."""

    def __init__(self, config: ReceiverConfig, logger: logging.Logger | None = None) -> None:
        """Create a receiver using a validated configuration."""

        self.config = config
        self.logger = logger or logging.getLogger(__name__)
        self.sdr = None
        self.connected = False
        self._rng = np.random.default_rng()
        self._simulation_t = 0

    def connect(self) -> DeviceInfo:
        """Connect to the PlutoSDR or enter simulation mode when configured."""

        self.config.validate()
        if self.config.simulation_mode:
            self.connected = True
            self.logger.info("Receiver started in simulation mode.")
            return self.device_info()

        if adi is None:
            raise RuntimeError(
                "pyadi-iio or the native libiio runtime could not be loaded. "
                "Install the Analog Devices libiio/IIO runtime, use Python 3.11-3.13 if needed, "
                "or enable simulation mode."
            ) from ADI_IMPORT_ERROR

        self.sdr = adi.Pluto(uri=self.config.uri)
        self.sdr.sample_rate = int(self.config.sample_rate_hz)
        self.sdr.rx_rf_bandwidth = int(self.config.rf_bandwidth_hz)
        self.sdr.rx_buffer_size = int(self.config.samples_per_buffer)
        self.sdr.gain_control_mode_chan0 = "manual"
        self.sdr.rx_hardwaregain_chan0 = float(self.config.gain_db)
        self.connected = True
        self.logger.info("Connected to PlutoSDR receiver at %s.", self.config.uri)
        return self.device_info()

    def disconnect(self) -> None:
        """Release the receiver object and mark the device disconnected."""

        self.connected = False
        self.sdr = None
        self.logger.info("Receiver disconnected.")

    def configure_frequency(self, center_frequency_hz: float) -> None:
        """Tune the receiver local oscillator to an absolute center frequency."""

        if not self.connected:
            raise RuntimeError("Receiver is not connected.")
        if self.config.simulation_mode:
            return
        self.sdr.rx_lo = int(center_frequency_hz)
        time.sleep(0.01)

    def read_samples(self) -> np.ndarray:
        """Read one complex IQ buffer from the receiver."""

        if not self.connected:
            raise RuntimeError("Receiver is not connected.")
        if self.config.simulation_mode:
            return self._simulate_samples()
        samples = self.sdr.rx()
        return np.asarray(samples, dtype=np.complex64)

    def apply_config(self, config: ReceiverConfig) -> None:
        """Apply a new receiver configuration to an already-created receiver."""

        config.validate()
        self.config = config
        if self.connected and not config.simulation_mode and self.sdr is not None:
            self.sdr.sample_rate = int(config.sample_rate_hz)
            self.sdr.rx_rf_bandwidth = int(config.rf_bandwidth_hz)
            self.sdr.rx_buffer_size = int(config.samples_per_buffer)
            self.sdr.rx_hardwaregain_chan0 = float(config.gain_db)

    def device_info(self) -> DeviceInfo:
        """Return basic device information for display."""

        backend = "simulation" if self.config.simulation_mode else "pyadi-iio"
        hardware = "Simulated PlutoSDR" if self.config.simulation_mode else "ADALM-PLUTO"
        return DeviceInfo(
            uri=self.config.uri,
            backend=backend,
            hardware=hardware,
            sample_rate_hz=self.config.sample_rate_hz,
            rf_bandwidth_hz=self.config.rf_bandwidth_hz,
        )

    def _simulate_samples(self) -> np.ndarray:
        """Generate realistic IQ data containing noise and a few synthetic emitters."""

        n = self.config.samples_per_buffer
        sample_rate = self.config.sample_rate_hz
        t = (np.arange(n) + self._simulation_t) / sample_rate
        self._simulation_t += n
        noise = 0.04 * (self._rng.normal(size=n) + 1j * self._rng.normal(size=n))

        tones = (
            0.55 * np.exp(1j * 2 * np.pi * 120_000 * t),
            0.22 * np.exp(1j * 2 * np.pi * -380_000 * t),
            0.12 * np.exp(1j * 2 * np.pi * 710_000 * t),
        )
        return (noise + sum(tones)).astype(np.complex64)
