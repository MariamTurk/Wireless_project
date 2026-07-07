"""Main PyQt6 window for the PlutoSDR spectrum sensing application."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QFileDialog,
    QHeaderView,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from config import RESULTS_DIR, ReceiverConfig, TransmitterConfig
from experiment.experiment_manager import ExperimentConfig, ExperimentManager
from gui.controls import ActionPanel, ConfigurationPanel, StatusPanel
from gui.experiments import ExperimentPanel
from gui.plots import PSDPlot, WaterfallPlot
from spectrum.scanner import SpectrumFrame, SpectrumScanner
from utils.helpers import ensure_directory, export_measurements_csv, export_snapshot_npz, timestamp_slug
from utils.logger import QtLogHandler, setup_logger


class ScanWorker(QThread):
    """Background worker that runs the blocking SDR scan loop."""

    frame_ready = pyqtSignal(object)
    status_ready = pyqtSignal(object)
    log_ready = pyqtSignal(str)
    error_ready = pyqtSignal(str)
    stopped = pyqtSignal()

    def __init__(self, config: ReceiverConfig, parent: QWidget | None = None) -> None:
        """Initialize the worker with an immutable scan configuration."""

        super().__init__(parent)
        self.config = config
        self.logger = setup_logger("pluto_spectrum_worker")
        self.logger.addHandler(QtLogHandler(self.log_ready))
        self.scanner = SpectrumScanner(config, self.logger)

    def run(self) -> None:
        """Run the scanner until stopped or an error occurs."""

        try:
            info = self.scanner.connect()
            self.status_ready.emit(info)
            self.scanner.run(self.frame_ready.emit, self._handle_scan_error)
        finally:
            self.stopped.emit()

    def stop(self) -> None:
        """Request scanner shutdown from the GUI thread."""

        self.scanner.stop()

    def _handle_scan_error(self, exc: Exception) -> None:
        """Forward scanner exceptions to the GUI as user-visible messages."""

        self.error_ready.emit(str(exc))


class ExperimentWorker(QThread):
    """Background worker that runs automated interference experiments."""

    progress_ready = pyqtSignal(str, float)
    result_ready = pyqtSignal(object)
    error_ready = pyqtSignal(str)
    stopped = pyqtSignal()

    def __init__(self, experiments: list[ExperimentConfig], parent: QWidget | None = None) -> None:
        """Initialize the worker with a list of experiment configurations."""

        super().__init__(parent)
        self.manager = ExperimentManager(logger=setup_logger("experiment_worker"))
        self.experiments = experiments

    def run(self) -> None:
        """Run all configured experiments and emit result summaries."""

        try:
            results = self.manager.run_experiments(self.experiments, self.progress_ready.emit)
            for result in results:
                self.result_ready.emit(result)
        except Exception as exc:
            self.error_ready.emit(str(exc))
        finally:
            self.stopped.emit()

    def stop(self) -> None:
        """Request experiment shutdown."""

        self.manager.stop()


class MainWindow(QMainWindow):
    """Professional desktop GUI for real-time spectrum sensing."""

    def __init__(self) -> None:
        """Create the full application window and wire user interactions."""

        super().__init__()
        self.setWindowTitle("ADALM-PLUTO Spectrum Sensing Laboratory")
        self.resize(1500, 900)
        self.logger = setup_logger("pluto_spectrum", RESULTS_DIR / "application.log")
        self.worker: ScanWorker | None = None
        self.experiment_worker: ExperimentWorker | None = None
        self.latest_frame: SpectrumFrame | None = None
        self.measurement_rows: list[dict[str, float]] = []

        self.status_panel = StatusPanel()
        self.config_panel = ConfigurationPanel()
        self.action_panel = ActionPanel()
        self.psd_plot = PSDPlot()
        self.waterfall_plot = WaterfallPlot()
        self.peak_table = self._create_peak_table()
        self.log_console = QPlainTextEdit()
        self.log_console.setReadOnly(True)
        self.experiment_panel = ExperimentPanel()

        self._build_layout()
        self._connect_signals()
        self._apply_dark_theme()

    def _build_layout(self) -> None:
        """Assemble the main window layout."""

        left_panel = QWidget()
        left_layout = QVBoxLayout()
        left_layout.addWidget(self.status_panel)
        left_layout.addWidget(self.config_panel)
        left_layout.addWidget(self.action_panel)
        left_layout.addStretch(1)
        left_panel.setLayout(left_layout)

        tabs = QTabWidget()
        tabs.addTab(self.psd_plot, "PSD")
        tabs.addTab(self.waterfall_plot, "Waterfall")

        right_split = QSplitter()
        right_split.setOrientation(Qt.Orientation.Vertical)
        right_split.addWidget(tabs)
        right_split.addWidget(self.peak_table)
        right_split.addWidget(self.log_console)
        right_split.setSizes([560, 180, 160])

        splitter = QSplitter()
        splitter.addWidget(left_panel)
        splitter.addWidget(right_split)
        splitter.setSizes([360, 1140])

        analyzer = QWidget()
        layout = QHBoxLayout()
        layout.addWidget(splitter)
        analyzer.setLayout(layout)

        tabs = QTabWidget()
        tabs.addTab(analyzer, "Spectrum Analyzer")
        tabs.addTab(self.experiment_panel, "Experiments")
        self.setCentralWidget(tabs)

    def _connect_signals(self) -> None:
        """Connect button signals to application actions."""

        self.action_panel.start_button.clicked.connect(self.start_scan)
        self.action_panel.stop_button.clicked.connect(self.stop_scan)
        self.action_panel.save_button.clicked.connect(self.save_results)
        self.experiment_panel.start_button.clicked.connect(self.start_experiments)
        self.experiment_panel.stop_button.clicked.connect(self.stop_experiments)

    def _create_peak_table(self) -> QTableWidget:
        """Create the detected peak table."""

        table = QTableWidget(0, 3)
        table.setHorizontalHeaderLabels(["Frequency (MHz)", "Power (dB)", "Bandwidth (kHz)"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().setVisible(False)
        return table

    def start_scan(self) -> None:
        """Start a responsive background scan using the current configuration."""

        try:
            config = self.config_panel.to_config()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid configuration", str(exc))
            return

        self.measurement_rows.clear()
        self.latest_frame = None
        self.worker = ScanWorker(config)
        self.worker.frame_ready.connect(self.update_frame)
        self.worker.status_ready.connect(self.update_status)
        self.worker.log_ready.connect(self.append_log)
        self.worker.error_ready.connect(self.show_error)
        self.worker.stopped.connect(self.scan_stopped)
        self.worker.start()

        self.action_panel.start_button.setEnabled(False)
        self.action_panel.stop_button.setEnabled(True)
        self.action_panel.save_button.setEnabled(False)
        self.status_panel.connection.setText("Connecting")
        self.status_panel.receiver_state.setText("Receiver: Connecting")
        self.append_log("Scan requested.")

    def stop_scan(self) -> None:
        """Stop the active scan worker."""

        if self.worker is not None:
            self.worker.stop()
            self.action_panel.stop_button.setEnabled(False)
            self.status_panel.connection.setText("Stopping")
            self.status_panel.receiver_state.setText("Receiver: Stopping")

    def scan_stopped(self) -> None:
        """Update GUI state after the worker stops."""

        self.status_panel.connection.setText("Disconnected")
        self.status_panel.receiver_state.setText("Receiver: Idle")
        self.action_panel.start_button.setEnabled(True)
        self.action_panel.stop_button.setEnabled(False)
        self.action_panel.save_button.setEnabled(self.latest_frame is not None)
        self.append_log("Scan stopped.")

    def update_status(self, info: object) -> None:
        """Display receiver connection information."""

        self.status_panel.connection.setText("Connected")
        self.status_panel.device.setText(
            f"{info.hardware} | {info.backend} | {info.sample_rate_hz / 1e6:.3f} MS/s"
        )
        self.status_panel.receiver_sample_rate.setText(f"{info.sample_rate_hz / 1e6:.3f} MS/s")
        self.status_panel.receiver_bandwidth.setText(f"{info.rf_bandwidth_hz / 1e6:.3f} MHz")

    def update_frame(self, frame: SpectrumFrame) -> None:
        """Render a processed spectrum frame in plots and tables."""

        self.latest_frame = frame
        self.measurement_rows.extend(frame.rows())
        if len(self.measurement_rows) > 500_000:
            self.measurement_rows = self.measurement_rows[-500_000:]

        self.psd_plot.update_data(frame.frequencies_hz, frame.power_db, frame.peaks)
        self.waterfall_plot.update_data(frame.frequencies_hz, frame.waterfall)
        self._update_peak_table(frame)
        self.status_panel.occupancy.setText(
            f"Occupied {len(frame.occupancy.occupied_channels)} | "
            f"Free {len(frame.occupancy.free_channels)} | "
            f"{frame.occupancy.percentage:.1f}%"
        )
        if frame.status is not None:
            self.status_panel.current_frequency.setText(f"{frame.status.current_frequency_hz / 1e6:.6f} MHz")
            self.status_panel.sweep_progress.setText(f"{frame.status.sweep_progress * 100.0:.1f}%")
            self.status_panel.frames_per_second.setText(f"{frame.status.frames_per_second:.2f}")
            self.status_panel.receiver_sample_rate.setText(f"{frame.status.sample_rate_hz / 1e6:.3f} MS/s")
            self.status_panel.receiver_bandwidth.setText(f"{frame.status.rf_bandwidth_hz / 1e6:.3f} MHz")
            self.status_panel.receiver_gain.setText(f"{frame.status.gain_db:.1f} dB")
            self.status_panel.receiver_state.setText(frame.status.receiver_state)
            self.status_panel.transmitter_state.setText(frame.status.transmitter_state)
        self.action_panel.save_button.setEnabled(True)

    def start_experiments(self) -> None:
        """Start the default automated interference experiment sequence."""

        try:
            receiver_config = self.config_panel.to_config()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid configuration", str(exc))
            return

        experiments = self._build_default_experiments(receiver_config)
        self.experiment_worker = ExperimentWorker(experiments)
        self.experiment_worker.progress_ready.connect(self.experiment_panel.update_progress)
        self.experiment_worker.result_ready.connect(self.experiment_panel.add_result)
        self.experiment_worker.error_ready.connect(self.show_error)
        self.experiment_worker.stopped.connect(self.experiments_stopped)
        self.experiment_worker.start()
        self.experiment_panel.set_running(True)
        self.status_panel.transmitter_state.setText("Transmitter: Experiment running")
        self.append_log("Experiment sequence requested.")

    def stop_experiments(self) -> None:
        """Stop the active experiment worker."""

        if self.experiment_worker is not None:
            self.experiment_worker.stop()
            self.experiment_panel.set_running(False)
            self.status_panel.transmitter_state.setText("Transmitter: Stopping")

    def experiments_stopped(self) -> None:
        """Update GUI state after experiment worker shutdown."""

        self.experiment_panel.set_running(False)
        self.status_panel.transmitter_state.setText("Transmitter: Idle")
        self.append_log("Experiment sequence stopped.")

    def _build_default_experiments(self, receiver_config: ReceiverConfig) -> list[ExperimentConfig]:
        """Create default university-lab experiment configurations from the current receiver setup."""

        center_hz = (receiver_config.start_frequency_hz + receiver_config.end_frequency_hz) / 2.0
        transmitter_base = {
            "uri": receiver_config.uri,
            "center_frequency_hz": center_hz,
            "sample_rate_hz": receiver_config.sample_rate_hz,
            "buffer_size": 8192,
        }
        return [
            ExperimentConfig(
                name="Experiment_001_CW",
                receiver=receiver_config,
                transmitter=TransmitterConfig(
                    **transmitter_base,
                    rf_bandwidth_hz=250_000.0,
                    output_power_db=-45.0,
                    signal_type="cw",
                ),
                duration_seconds=30.0,
            ),
            ExperimentConfig(
                name="Experiment_002_White_Noise",
                receiver=receiver_config,
                transmitter=TransmitterConfig(
                    **transmitter_base,
                    rf_bandwidth_hz=1_000_000.0,
                    output_power_db=-35.0,
                    signal_type="white_noise",
                ),
                duration_seconds=30.0,
            ),
            ExperimentConfig(
                name="Experiment_003_Wideband_Noise",
                receiver=receiver_config,
                transmitter=TransmitterConfig(
                    **transmitter_base,
                    rf_bandwidth_hz=2_000_000.0,
                    output_power_db=-25.0,
                    signal_type="wideband_noise",
                ),
                duration_seconds=30.0,
            ),
        ]

    def _update_peak_table(self, frame: SpectrumFrame) -> None:
        """Refresh the peak table with detected signal information."""

        self.peak_table.setRowCount(len(frame.peaks))
        for row, peak in enumerate(frame.peaks):
            values = [
                f"{peak.frequency_hz / 1e6:.6f}",
                f"{peak.power_db:.2f}",
                f"{peak.bandwidth_hz / 1e3:.2f}",
            ]
            for col, value in enumerate(values):
                self.peak_table.setItem(row, col, QTableWidgetItem(value))

    def save_results(self) -> None:
        """Export plots, CSV measurements, and the latest spectrum snapshot."""

        if self.latest_frame is None:
            QMessageBox.information(self, "No results", "No spectrum frame is available yet.")
            return

        default_dir = ensure_directory(RESULTS_DIR / timestamp_slug())
        selected_dir = QFileDialog.getExistingDirectory(self, "Select output directory", str(default_dir))
        output_dir = Path(selected_dir) if selected_dir else default_dir
        ensure_directory(output_dir)

        csv_path = export_measurements_csv(output_dir / "measurements.csv", self.measurement_rows)
        snapshot_path = export_snapshot_npz(
            output_dir / "spectrum_snapshot.npz",
            self.latest_frame.frequencies_hz,
            self.latest_frame.power_db,
            {"center_frequency_hz": self.latest_frame.center_frequency_hz},
        )
        self.psd_plot.export_png(str(output_dir / "psd.png"))
        self.waterfall_plot.export_png(str(output_dir / "waterfall.png"))
        self.append_log(f"Saved CSV: {csv_path}")
        self.append_log(f"Saved snapshot: {snapshot_path}")
        QMessageBox.information(self, "Results saved", f"Results exported to:\n{output_dir}")

    def show_error(self, message: str) -> None:
        """Show scanner errors in the GUI and log console."""

        self.append_log(f"ERROR: {message}")
        QMessageBox.critical(self, "Scan error", message)

    def append_log(self, message: str) -> None:
        """Append a line to the logging console."""

        self.log_console.appendPlainText(message)

    def closeEvent(self, event: object) -> None:
        """Stop the scan worker before closing the application."""

        if self.worker is not None and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(2500)
        if self.experiment_worker is not None and self.experiment_worker.isRunning():
            self.experiment_worker.stop()
            self.experiment_worker.wait(2500)
        event.accept()

    def _apply_dark_theme(self) -> None:
        """Apply a modern dark Qt stylesheet."""

        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background-color: #0f172a;
                color: #e5e7eb;
                font-size: 13px;
            }
            QGroupBox {
                border: 1px solid #334155;
                border-radius: 6px;
                margin-top: 10px;
                padding: 10px;
                font-weight: 600;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QLineEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTableWidget {
                background-color: #111827;
                border: 1px solid #374151;
                border-radius: 4px;
                color: #f9fafb;
                padding: 4px;
            }
            QPushButton {
                background-color: #2563eb;
                border: 0;
                border-radius: 5px;
                color: #ffffff;
                font-weight: 600;
                padding: 8px 12px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
            QPushButton:disabled {
                background-color: #475569;
                color: #94a3b8;
            }
            QHeaderView::section {
                background-color: #1f2937;
                color: #f9fafb;
                border: 1px solid #374151;
                padding: 4px;
            }
            QTabWidget::pane {
                border: 1px solid #334155;
            }
            QTabBar::tab {
                background: #1f2937;
                color: #cbd5e1;
                padding: 8px 14px;
            }
            QTabBar::tab:selected {
                background: #334155;
                color: #ffffff;
            }
            """
        )
