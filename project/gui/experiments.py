"""Experiment tab widgets for automated interference testing."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import ReceiverConfig, TransmitterConfig
from experiment.experiment_manager import ExperimentConfig, ExperimentResult


class ExperimentPanel(QWidget):
    """GUI panel for configuring, launching, and reviewing interference experiments."""

    SIGNAL_LABELS = {
        "Continuous Wave (CW)": "cw",
        "White Noise": "white_noise",
        "Wideband Noise": "wideband_noise",
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        """Create the experiment configuration, status, result table, and plot list."""

        super().__init__(parent)
        self.receiver_uri = QLineEdit("ip:192.168.2.1")
        self.transmitter_uri = QLineEdit("ip:192.168.3.1")
        self.center_frequency = self._mhz_spin(2450.0, 2400.0, 2500.0, 0.1)
        self.bandwidth = self._mhz_spin(2.0, 0.001, 40.0, 0.5)
        self.output_power = QDoubleSpinBox()
        self.output_power.setRange(-89.0, 0.0)
        self.output_power.setSingleStep(1.0)
        self.output_power.setDecimals(1)
        self.output_power.setSuffix(" dBm")
        self.output_power.setValue(-35.0)
        self.signal_type = QComboBox()
        self.signal_type.addItems(self.SIGNAL_LABELS.keys())
        self.duration = QSpinBox()
        self.duration.setRange(5, 600)
        self.duration.setSuffix(" s")
        self.duration.setValue(30)
        self.target_ip = QLineEdit("8.8.8.8")
        self.iperf_server = QLineEdit()
        self.baseline_enabled = QCheckBox("Run Baseline Measurement Before Interference")
        self.baseline_enabled.setChecked(True)
        self.simulation_mode = QCheckBox("Simulation Mode")

        self.experiment_list = QListWidget()
        self.status_label = QLabel("Idle")
        self.phase_label = QLabel("Current phase: Idle")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setFormat("%p% - Idle")
        self.start_button = QPushButton("Start Experiment")
        self.stop_button = QPushButton("Stop Experiment")
        self.stop_button.setEnabled(False)
        self.results_table = QTableWidget(0, 10)
        self.results_table.setHorizontalHeaderLabels(
            [
                "Experiment ID",
                "Frequency (MHz)",
                "Bandwidth (MHz)",
                "Power (dBm)",
                "Signal Type",
                "Latency (ms)",
                "Packet Loss (%)",
                "Throughput (Mbps)",
                "Status",
                "Timestamp",
            ]
        )
        self.results_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.results_table.verticalHeader().setVisible(False)
        self.plots_list = QListWidget()
        self._set_tooltips()
        self._build_layout()

    def to_experiment_config(self, receiver_defaults: ReceiverConfig) -> ExperimentConfig:
        """Build an ``ExperimentConfig`` from user-entered experiment settings."""

        receiver = ReceiverConfig(
            uri=self.receiver_uri.text().strip(),
            start_frequency_hz=receiver_defaults.start_frequency_hz,
            end_frequency_hz=receiver_defaults.end_frequency_hz,
            sample_rate_hz=receiver_defaults.sample_rate_hz,
            rf_bandwidth_hz=receiver_defaults.rf_bandwidth_hz,
            fft_size=receiver_defaults.fft_size,
            gain_db=receiver_defaults.gain_db,
            sweep_step_hz=receiver_defaults.sweep_step_hz,
            samples_per_buffer=receiver_defaults.samples_per_buffer,
            channel_width_hz=receiver_defaults.channel_width_hz,
            peak_threshold_db=receiver_defaults.peak_threshold_db,
            noise_margin_db=receiver_defaults.noise_margin_db,
            simulation_mode=self.simulation_mode.isChecked() or receiver_defaults.simulation_mode,
        )
        transmitter = TransmitterConfig(
            uri=self.transmitter_uri.text().strip(),
            center_frequency_hz=self.center_frequency.value() * 1e6,
            sample_rate_hz=receiver_defaults.sample_rate_hz,
            rf_bandwidth_hz=self.bandwidth.value() * 1e6,
            output_power_db=self.output_power.value(),
            signal_type=self.SIGNAL_LABELS[self.signal_type.currentText()],
            buffer_size=max(receiver_defaults.samples_per_buffer, 8192),
        )
        return ExperimentConfig(
            name=self._next_experiment_id(),
            receiver=receiver,
            transmitter=transmitter,
            duration_seconds=float(self.duration.value()),
            network_target=self.target_ip.text().strip() or "8.8.8.8",
            ping_count=max(5, min(int(self.duration.value()), 60)),
            iperf_server=self.iperf_server.text().strip() or None,
            run_baseline=self.baseline_enabled.isChecked(),
            simulation_mode=self.simulation_mode.isChecked() or receiver_defaults.simulation_mode,
        )

    def set_running(self, running: bool, simulation: bool = False) -> None:
        """Update controls for running or idle experiment state."""

        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)
        if running and simulation:
            self.status_label.setText("Simulation Mode")
        elif running:
            self.status_label.setText("Running")
        elif self.progress.value() < 100:
            self.status_label.setText("Stopped")

    def update_progress(self, name: str, progress: float, phase: str = "Running") -> None:
        """Update the experiment status text, phase label, and progress bar."""

        percentage = int(progress * 100.0)
        self.status_label.setText(f"{name}: {percentage}%")
        self.phase_label.setText(f"Current phase: {phase}")
        self.progress.setFormat(f"%p% - {phase}")
        self.progress.setValue(percentage)

    def add_result(self, result: ExperimentResult) -> None:
        """Append one experiment result to the dynamic list and results table."""

        self.experiment_list.addItem(f"{result.name} - {result.signal_type} - {result.status}")
        row = self.results_table.rowCount()
        self.results_table.insertRow(row)
        values = [
            result.name,
            f"{result.interference_center_frequency_hz / 1e6:.3f}",
            f"{result.interference_bandwidth_hz / 1e6:.3f}",
            f"{result.output_power_db:.1f}",
            result.signal_type,
            self._format_optional(result.average_latency_ms),
            self._format_optional(result.packet_loss_percent),
            self._format_optional(result.average_throughput_mbps),
            result.status,
            result.timestamp,
        ]
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.results_table.setItem(row, column, item)

        self._add_generated_plots(Path(result.output_dir))
        comparison_dir = Path(result.output_dir).parent / "comparison"
        self._add_generated_plots(comparison_dir)

    def _build_layout(self) -> None:
        """Assemble the experiment tab layout."""

        configuration_group = QGroupBox("Experiment Configuration")
        configuration_layout = QFormLayout()
        configuration_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        configuration_layout.addRow("Receiver Pluto URI", self.receiver_uri)
        configuration_layout.addRow("Transmitter Pluto URI", self.transmitter_uri)
        configuration_layout.addRow("Interference Center Frequency", self.center_frequency)
        configuration_layout.addRow("Interference Bandwidth", self.bandwidth)
        configuration_layout.addRow("Output Power", self.output_power)
        configuration_layout.addRow("Signal Type", self.signal_type)
        configuration_layout.addRow("Experiment Duration", self.duration)
        configuration_layout.addRow("Target IP Address", self.target_ip)
        configuration_layout.addRow("iperf3 Server Address", self.iperf_server)
        configuration_layout.addRow("", self.baseline_enabled)
        configuration_layout.addRow("", self.simulation_mode)
        configuration_group.setLayout(configuration_layout)

        status_group = QGroupBox("Live Experiment Status")
        status_layout = QVBoxLayout()
        status_layout.addWidget(self.status_label)
        status_layout.addWidget(self.phase_label)
        status_layout.addWidget(self.progress)
        button_grid = QGridLayout()
        button_grid.addWidget(self.start_button, 0, 0)
        button_grid.addWidget(self.stop_button, 0, 1)
        status_layout.addLayout(button_grid)
        status_group.setLayout(status_layout)

        experiments_group = QGroupBox("Executed Experiments")
        experiments_layout = QVBoxLayout()
        experiments_layout.addWidget(self.experiment_list)
        experiments_group.setLayout(experiments_layout)

        results_group = QGroupBox("Results Table")
        results_layout = QVBoxLayout()
        results_layout.addWidget(self.results_table)
        results_group.setLayout(results_layout)

        plots_group = QGroupBox("Generated Plots")
        plots_layout = QVBoxLayout()
        plots_layout.addWidget(self.plots_list)
        plots_group.setLayout(plots_layout)

        layout = QGridLayout()
        layout.setHorizontalSpacing(14)
        layout.setVerticalSpacing(12)
        layout.addWidget(configuration_group, 0, 0)
        layout.addWidget(status_group, 0, 1)
        layout.addWidget(experiments_group, 1, 0)
        layout.addWidget(plots_group, 1, 1)
        layout.addWidget(results_group, 2, 0, 1, 2)
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)
        layout.setRowStretch(2, 2)
        self.setLayout(layout)

    def _set_tooltips(self) -> None:
        """Assign engineering-focused tooltips to all experiment fields."""

        self.receiver_uri.setToolTip("URI of the PlutoSDR used for spectrum sensing, for example ip:192.168.2.1.")
        self.transmitter_uri.setToolTip("URI of the second PlutoSDR used as the interference transmitter.")
        self.center_frequency.setToolTip("Interference center frequency in the 2.4 GHz ISM band, restricted to 2400-2500 MHz.")
        self.bandwidth.setToolTip("Configured RF bandwidth of the generated interference waveform in MHz.")
        self.output_power.setToolTip("Transmit hardware gain/output level in dBm-style lab notation. Use low power indoors.")
        self.signal_type.setToolTip("Interference waveform type used for the controlled experiment.")
        self.duration.setToolTip("Experiment duration in seconds. The assignment recommends short 30-60 second runs.")
        self.target_ip.setToolTip("Network host used for latency and packet-loss measurements.")
        self.iperf_server.setToolTip("Optional iperf3 server for TCP throughput measurement. Leave empty to use speedtest when available.")
        self.baseline_enabled.setToolTip("Run network measurements with no interference before transmitting.")
        self.simulation_mode.setToolTip("Run the receiver side in simulation and skip real RF transmission when hardware is unavailable.")

    def _next_experiment_id(self) -> str:
        """Return the next dynamic experiment identifier."""

        return f"Experiment_{self.results_table.rowCount() + 1:03d}"

    def _add_generated_plots(self, directory: Path) -> None:
        """Display generated PNG plot paths from an experiment directory."""

        if not directory.exists():
            return
        existing = {self.plots_list.item(index).text() for index in range(self.plots_list.count())}
        for path in sorted(directory.glob("*.png")):
            text = str(path)
            if text not in existing:
                self.plots_list.addItem(text)

    @staticmethod
    def _mhz_spin(value: float, minimum: float, maximum: float, step: float) -> QDoubleSpinBox:
        """Create a MHz spin box with consistent formatting."""

        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(3)
        spin.setSingleStep(step)
        spin.setSuffix(" MHz")
        spin.setValue(value)
        return spin

    @staticmethod
    def _format_optional(value: float | None) -> str:
        """Format optional numeric results for table cells."""

        return "--" if value is None else f"{value:.3f}"
