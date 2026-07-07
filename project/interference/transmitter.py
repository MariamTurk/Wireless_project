"""Independent ADALM-PLUTO interference generator.

Run directly, for example:

    python -m interference.transmitter --frequency-mhz 2450 --signal-type wideband_noise
"""

from __future__ import annotations

import argparse
import logging
import signal
import time

import numpy as np
from scipy import signal as scipy_signal

from config import TransmitterConfig
from utils.logger import setup_logger

try:
    import adi
    ADI_IMPORT_ERROR: Exception | None = None
except Exception as exc:  # pragma: no cover - depends on host environment
    adi = None
    ADI_IMPORT_ERROR = exc


class PlutoInterferenceTransmitter:
    """Generate controlled RF interference with an ADALM-PLUTO transmitter."""

    def __init__(self, config: TransmitterConfig, logger: logging.Logger | None = None) -> None:
        """Initialize a transmitter from a validated configuration."""

        self.config = config
        self.logger = logger or logging.getLogger(__name__)
        self.sdr = None
        self.running = False

    def connect(self) -> None:
        """Connect to PlutoSDR and configure transmit parameters."""

        self.config.validate()
        if adi is None:
            raise RuntimeError(
                "pyadi-iio or the native libiio runtime could not be loaded. "
                "Install the Analog Devices libiio/IIO runtime before transmitting."
            ) from ADI_IMPORT_ERROR

        self.sdr = adi.Pluto(uri=self.config.uri)
        self.sdr.sample_rate = int(self.config.sample_rate_hz)
        self.sdr.tx_rf_bandwidth = int(self.config.rf_bandwidth_hz)
        self.sdr.tx_lo = int(self.config.center_frequency_hz)
        self.sdr.tx_hardwaregain_chan0 = float(self.config.output_power_db)
        self.sdr.tx_cyclic_buffer = bool(self.config.cyclic)
        self.logger.info("Connected transmitter to PlutoSDR at %s.", self.config.uri)

    def generate_iq(self) -> np.ndarray:
        """Generate complex IQ samples for the configured interference type."""

        signal_type = self.config.signal_type.lower()
        n = self.config.buffer_size
        t = np.arange(n) / self.config.sample_rate_hz

        if signal_type == "cw":
            iq = np.exp(1j * 2 * np.pi * self.config.tone_frequency_hz * t)
        elif signal_type == "white_noise":
            rng = np.random.default_rng()
            iq = rng.normal(size=n) + 1j * rng.normal(size=n)
        elif signal_type == "wideband_noise":
            rng = np.random.default_rng()
            raw = rng.normal(size=n) + 1j * rng.normal(size=n)
            cutoff = min(0.45, self.config.rf_bandwidth_hz / self.config.sample_rate_hz / 2.0)
            taps = scipy_signal.firwin(numtaps=129, cutoff=cutoff, window="hann")
            iq = scipy_signal.lfilter(taps, 1.0, raw)
        else:
            raise ValueError(f"Unsupported signal type: {self.config.signal_type}")

        iq = iq / max(np.max(np.abs(iq)), 1e-12)
        return (0.7 * iq).astype(np.complex64)

    def start(self) -> None:
        """Begin transmitting the configured interference waveform."""

        if self.sdr is None:
            self.connect()
        iq = self.generate_iq()
        self.sdr.tx(iq)
        self.running = True
        self.logger.info(
            "Transmitting %s at %.3f MHz, bandwidth %.3f MHz, gain %.1f dB.",
            self.config.signal_type,
            self.config.center_frequency_hz / 1e6,
            self.config.rf_bandwidth_hz / 1e6,
            self.config.output_power_db,
        )

    def stop(self) -> None:
        """Stop transmission and destroy the cyclic buffer if present."""

        if self.sdr is not None:
            try:
                self.sdr.tx_destroy_buffer()
            except Exception:
                self.logger.debug("TX buffer was already destroyed.", exc_info=True)
        self.running = False
        self.logger.info("Interference transmitter stopped.")

    def run_forever(self) -> None:
        """Transmit until interrupted by Ctrl+C or a termination signal."""

        stop_requested = False

        def _handle_stop(_signum: int, _frame: object) -> None:
            """Mark the transmitter loop for shutdown after an OS signal."""

            nonlocal stop_requested
            stop_requested = True

        signal.signal(signal.SIGINT, _handle_stop)
        signal.signal(signal.SIGTERM, _handle_stop)
        self.start()
        while not stop_requested:
            time.sleep(0.25)
        self.stop()


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line parser for the interference transmitter."""

    parser = argparse.ArgumentParser(description="ADALM-PLUTO controlled interference generator")
    parser.add_argument("--uri", default="ip:192.168.2.1", help="PlutoSDR URI")
    parser.add_argument("--frequency-mhz", type=float, default=2450.0, help="TX center frequency in MHz")
    parser.add_argument("--sample-rate", type=float, default=2.0e6, help="Sample rate in samples per second")
    parser.add_argument("--bandwidth", type=float, default=2.0e6, help="TX RF bandwidth in Hz")
    parser.add_argument("--power-db", type=float, default=-30.0, help="TX hardware gain in dB")
    parser.add_argument("--signal-type", choices=["cw", "white_noise", "wideband_noise"], default="cw")
    parser.add_argument("--tone-hz", type=float, default=100e3, help="CW baseband tone offset in Hz")
    parser.add_argument("--buffer-size", type=int, default=8192, help="Transmit buffer size")
    return parser


def main() -> None:
    """Parse arguments and run the interference transmitter."""

    args = build_arg_parser().parse_args()
    logger = setup_logger("pluto_interference")
    config = TransmitterConfig(
        uri=args.uri,
        center_frequency_hz=args.frequency_mhz * 1e6,
        sample_rate_hz=args.sample_rate,
        rf_bandwidth_hz=args.bandwidth,
        output_power_db=args.power_db,
        signal_type=args.signal_type,
        tone_frequency_hz=args.tone_hz,
        buffer_size=args.buffer_size,
    )
    transmitter = PlutoInterferenceTransmitter(config, logger)
    transmitter.run_forever()


if __name__ == "__main__":
    main()
