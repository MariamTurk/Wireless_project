"""Automated interference experiment orchestration and comparison reporting."""

from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import RESULTS_DIR, ReceiverConfig, TransmitterConfig
from interference.transmitter import PlutoInterferenceTransmitter
from network.measurements import LatencyStats, NetworkMeasurements, NetworkStats, ThroughputStats
from spectrum.scanner import SpectrumFrame, SpectrumScanner
from utils.helpers import ensure_directory, export_measurements_csv, export_snapshot_npz
from utils.logger import setup_logger


@dataclass(slots=True)
class ExperimentConfig:
    """Configuration for one controlled interference experiment."""

    name: str
    receiver: ReceiverConfig
    transmitter: TransmitterConfig
    duration_seconds: float = 30.0
    network_target: str = "8.8.8.8"
    ping_count: int = 20
    iperf_server: str | None = None
    run_baseline: bool = True
    simulation_mode: bool = False


@dataclass(slots=True)
class ExperimentResult:
    """Summary of one completed experiment."""

    name: str
    output_dir: str
    interference_center_frequency_hz: float
    interference_bandwidth_hz: float
    output_power_db: float
    signal_type: str
    duration_seconds: float
    frames_recorded: int
    average_throughput_mbps: float | None
    average_latency_ms: float | None
    packet_loss_percent: float | None
    metadata_path: str
    network_path: str
    status: str = "Finished"
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat(timespec="seconds") + "Z")
    created_at: float = field(default_factory=time.time)


class ExperimentManager:
    """Automate receiver/transmitter experiments and result comparison."""

    def __init__(self, results_dir: Path = RESULTS_DIR, logger: logging.Logger | None = None) -> None:
        """Initialize the experiment manager with output storage."""

        self.results_dir = ensure_directory(results_dir)
        self.logger = logger or setup_logger("experiment_manager")
        self._stop_event = threading.Event()

    def stop(self) -> None:
        """Request the active experiment loop to stop."""

        self._stop_event.set()

    def run_experiments(
        self,
        experiments: list[ExperimentConfig],
        progress_callback: Callable[..., None] | None = None,
    ) -> list[ExperimentResult]:
        """Run multiple experiments and generate comparison outputs."""

        self._stop_event.clear()
        results: list[ExperimentResult] = []
        for index, config in enumerate(experiments, start=1):
            if self._stop_event.is_set():
                break
            result = self.run_experiment(config, index, progress_callback)
            results.append(result)
        if len(results) > 1:
            self.generate_comparison(results)
        return results

    def run_experiment(
        self,
        config: ExperimentConfig,
        index: int,
        progress_callback: Callable[..., None] | None = None,
    ) -> ExperimentResult:
        """Run one complete interference experiment and save all outputs."""

        output_dir = ensure_directory(self.results_dir / f"Experiment_{index:03d}")
        self.logger.info("Starting experiment %s.", config.name)
        transmitter = PlutoInterferenceTransmitter(config.transmitter, self.logger)
        scanner = SpectrumScanner(config.receiver, self.logger)
        frames: list[SpectrumFrame] = []
        rows: list[dict[str, float]] = []
        started_at = time.time()
        latest_frame: SpectrumFrame | None = None
        network_future: Future[NetworkStats] | None = None
        baseline_stats: NetworkStats | None = None
        executor = ThreadPoolExecutor(max_workers=1)

        try:
            self._emit_progress(progress_callback, config.name, 0.03, "Preparing...")
            if config.run_baseline:
                self._emit_progress(progress_callback, config.name, 0.08, "Running baseline...")
                baseline_stats = NetworkMeasurements(
                    target=config.network_target,
                    ping_count=config.ping_count,
                    iperf_server=config.iperf_server,
                ).run_all()
            started_at = time.time()
            self._emit_progress(progress_callback, config.name, 0.18, "Transmitting interference...")
            if not config.simulation_mode:
                transmitter.start()
            else:
                self.logger.info("Experiment %s running in simulation mode; transmitter is not started.", config.name)
            scanner.connect()
            self._emit_progress(progress_callback, config.name, 0.25, "Collecting measurements...")
            network_future = executor.submit(
                NetworkMeasurements(
                    target=config.network_target,
                    ping_count=config.ping_count,
                    iperf_server=config.iperf_server,
                ).run_all
            )
            centers = scanner.center_frequencies()
            while not self._stop_event.is_set() and time.time() - started_at < config.duration_seconds:
                scanner.stitcher.reset()
                for sweep_index, center_hz in enumerate(centers, start=1):
                    if self._stop_event.is_set() or time.time() - started_at >= config.duration_seconds:
                        break
                    latest_frame = scanner.scan_once(float(center_hz), sweep_index / max(len(centers), 1))
                    frames.append(latest_frame)
                    rows.extend(latest_frame.rows())
                    elapsed_fraction = min((time.time() - started_at) / max(config.duration_seconds, 1e-9), 1.0)
                    self._emit_progress(progress_callback, config.name, 0.25 + 0.55 * elapsed_fraction, "Collecting measurements...")
        finally:
            self._emit_progress(progress_callback, config.name, 0.82, "Saving results...")
            network_stats = self._resolve_network_stats(network_future, config)
            if not config.simulation_mode:
                transmitter.stop()
            scanner.receiver.disconnect()
            executor.shutdown(wait=False, cancel_futures=True)

        result = self._save_experiment_outputs(
            config,
            output_dir,
            frames,
            rows,
            latest_frame,
            network_stats,
            baseline_stats,
            started_at,
        )
        self._emit_progress(progress_callback, config.name, 1.0, "Finished.")
        self.logger.info("Experiment %s completed.", config.name)
        return result

    def _save_experiment_outputs(
        self,
        config: ExperimentConfig,
        output_dir: Path,
        frames: list[SpectrumFrame],
        rows: list[dict[str, float]],
        latest_frame: SpectrumFrame | None,
        network_stats: NetworkStats,
        baseline_stats: NetworkStats | None,
        started_at: float,
    ) -> ExperimentResult:
        """Save CSV, JSON, PNG, NPZ, network statistics, and metadata."""

        csv_path = export_measurements_csv(output_dir / "measurements.csv", rows)
        metadata = {
            "receiver_uri": config.receiver.uri,
            "transmitter_uri": config.transmitter.uri,
            "center_frequency_hz": config.transmitter.center_frequency_hz,
            "center_frequency_mhz": config.transmitter.center_frequency_hz / 1e6,
            "bandwidth_hz": config.transmitter.rf_bandwidth_hz,
            "bandwidth_mhz": config.transmitter.rf_bandwidth_hz / 1e6,
            "power_dbm": config.transmitter.output_power_db,
            "signal_type": config.transmitter.signal_type,
            "duration_seconds": config.duration_seconds,
            "target_ip": config.network_target,
            "iperf_server": config.iperf_server,
            "timestamp": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "simulation_mode": config.simulation_mode,
            "baseline_enabled": config.run_baseline,
            "experiment": self._json_safe(asdict(config)),
            "started_at": started_at,
            "finished_at": time.time(),
            "frames_recorded": len(frames),
        }
        metadata_path = output_dir / "metadata.json"
        with metadata_path.open("w", encoding="utf-8") as file:
            json.dump(metadata, file, indent=2)

        network_path = output_dir / "network_statistics.json"
        with network_path.open("w", encoding="utf-8") as file:
            json.dump(asdict(network_stats), file, indent=2)

        if baseline_stats is not None:
            baseline_path = output_dir / "baseline_network_statistics.json"
            with baseline_path.open("w", encoding="utf-8") as file:
                json.dump(asdict(baseline_stats), file, indent=2)

        if latest_frame is not None:
            export_snapshot_npz(
                output_dir / "spectrum_snapshot.npz",
                latest_frame.frequencies_hz,
                latest_frame.power_db,
                metadata,
            )
            self._plot_spectrum(output_dir / "spectrum.png", latest_frame)
            self._plot_waterfall(output_dir / "waterfall.png", latest_frame)
        else:
            np.savez_compressed(output_dir / "spectrum_snapshot.npz", frequencies_hz=np.array([]), power_db=np.array([]))

        summary_path = output_dir / "summary.json"
        result = self._build_result(config, output_dir, network_stats, len(frames), metadata_path, network_path)
        with summary_path.open("w", encoding="utf-8") as file:
            json.dump(asdict(result), file, indent=2)
        self.logger.info("Saved experiment outputs to %s and %s.", output_dir, csv_path)
        return result

    def _build_result(
        self,
        config: ExperimentConfig,
        output_dir: Path,
        network_stats: NetworkStats,
        frames_recorded: int,
        metadata_path: Path,
        network_path: Path,
    ) -> ExperimentResult:
        """Build the experiment summary dataclass from saved measurements."""

        throughput = network_stats.throughput.download_mbps or network_stats.throughput.tcp_mbps
        return ExperimentResult(
            name=config.name,
            output_dir=str(output_dir),
            interference_center_frequency_hz=config.transmitter.center_frequency_hz,
            interference_bandwidth_hz=config.transmitter.rf_bandwidth_hz,
            output_power_db=config.transmitter.output_power_db,
            signal_type=config.transmitter.signal_type,
            duration_seconds=config.duration_seconds,
            frames_recorded=frames_recorded,
            average_throughput_mbps=throughput,
            average_latency_ms=network_stats.latency.average_ms,
            packet_loss_percent=network_stats.latency.packet_loss_percent,
            metadata_path=str(metadata_path),
            network_path=str(network_path),
            status="Simulation Mode" if config.simulation_mode else "Finished",
        )

    def _resolve_network_stats(
        self,
        future: Future[NetworkStats] | None,
        config: ExperimentConfig,
    ) -> NetworkStats:
        """Return network statistics from the measurement thread or a safe fallback."""

        if future is None:
            return self._empty_network_stats(config, "Network measurement did not start.")
        try:
            return future.result(timeout=max(10.0, config.duration_seconds + 120.0))
        except Exception as exc:
            self.logger.exception("Network measurement failed.")
            return self._empty_network_stats(config, str(exc))

    @staticmethod
    def _empty_network_stats(config: ExperimentConfig, message: str) -> NetworkStats:
        """Create an empty network statistics object when measurement tools fail."""

        return NetworkStats(
            latency=LatencyStats(
                target=config.network_target,
                packets_sent=0,
                packets_received=0,
                packet_loss_percent=100.0,
                average_ms=None,
                minimum_ms=None,
                maximum_ms=None,
                standard_deviation_ms=None,
            ),
            throughput=ThroughputStats(tool="unavailable", raw_output=message),
        )

    def _plot_spectrum(self, path: Path, frame: SpectrumFrame) -> None:
        """Save a PNG spectrum plot for one experiment."""

        plt.figure(figsize=(12, 6))
        plt.plot(frame.frequencies_hz / 1e6, frame.power_db, color="#0f766e", linewidth=1.2)
        plt.xlabel("Frequency (MHz)")
        plt.ylabel("Power (dB)")
        plt.title("Stitched Spectrum Snapshot")
        plt.grid(True, alpha=0.35)
        plt.tight_layout()
        plt.savefig(path, dpi=150)
        plt.close()

    def _plot_waterfall(self, path: Path, frame: SpectrumFrame) -> None:
        """Save a PNG waterfall plot for one experiment."""

        if frame.waterfall.size == 0:
            return
        plt.figure(figsize=(12, 6))
        extent = [
            frame.frequencies_hz[0] / 1e6,
            frame.frequencies_hz[-1] / 1e6,
            0,
            frame.waterfall.shape[0],
        ]
        plt.imshow(frame.waterfall, aspect="auto", origin="lower", extent=extent, cmap="viridis")
        plt.colorbar(label="Power (dB)")
        plt.xlabel("Frequency (MHz)")
        plt.ylabel("Time (frames)")
        plt.title("Waterfall Snapshot")
        plt.tight_layout()
        plt.savefig(path, dpi=150)
        plt.close()

    def generate_comparison(self, results: list[ExperimentResult]) -> Path:
        """Generate comparison tables and plots across completed experiments."""

        comparison_dir = ensure_directory(self.results_dir / "comparison")
        data = pd.DataFrame([asdict(result) for result in results])
        data.to_csv(comparison_dir / "comparison_table.csv", index=False)
        with (comparison_dir / "comparison_table.json").open("w", encoding="utf-8") as file:
            json.dump([asdict(result) for result in results], file, indent=2)

        plot_specs = [
            ("interference_bandwidth_hz", "average_throughput_mbps", "Bandwidth vs Throughput"),
            ("interference_bandwidth_hz", "average_latency_ms", "Bandwidth vs Latency"),
            ("interference_bandwidth_hz", "packet_loss_percent", "Bandwidth vs Packet Loss"),
            ("output_power_db", "average_throughput_mbps", "Power vs Throughput"),
            ("output_power_db", "average_latency_ms", "Power vs Latency"),
            ("output_power_db", "packet_loss_percent", "Power vs Packet Loss"),
        ]
        for x_column, y_column, title in plot_specs:
            self._plot_comparison(data, comparison_dir / f"{title.lower().replace(' ', '_')}.png", x_column, y_column, title)
        return comparison_dir

    def _plot_comparison(self, data: pd.DataFrame, path: Path, x_column: str, y_column: str, title: str) -> None:
        """Save one comparison plot from experiment summary columns."""

        x_values = pd.to_numeric(data[x_column], errors="coerce")
        y_values = pd.to_numeric(data[y_column], errors="coerce")
        valid = x_values.notna() & y_values.notna()
        plt.figure(figsize=(8, 5))
        if valid.any():
            plt.plot(x_values[valid], y_values[valid], marker="o", linewidth=1.5)
        else:
            plt.text(0.5, 0.5, "No valid data", ha="center", va="center")
        plt.xlabel(x_column)
        plt.ylabel(y_column)
        plt.title(title)
        plt.grid(True, alpha=0.35)
        plt.tight_layout()
        plt.savefig(path, dpi=150)
        plt.close()

    @staticmethod
    def _emit_progress(callback: Callable[..., None] | None, name: str, progress: float, phase: str) -> None:
        """Emit experiment progress when a callback is available."""

        if callback is not None:
            bounded_progress = float(max(0.0, min(progress, 1.0)))
            try:
                callback(name, bounded_progress, phase)
            except TypeError:
                callback(name, bounded_progress)

    @staticmethod
    def _json_safe(value: object) -> object:
        """Convert nested dataclasses and paths into JSON-safe objects."""

        if is_dataclass(value):
            return ExperimentManager._json_safe(asdict(value))
        if isinstance(value, dict):
            return {key: ExperimentManager._json_safe(item) for key, item in value.items()}
        if isinstance(value, list):
            return [ExperimentManager._json_safe(item) for item in value]
        if isinstance(value, Path):
            return str(value)
        return value
