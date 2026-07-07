"""Experiment tab widgets for automated interference testing."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QGroupBox,
    QHeaderView,
    QLabel,
    QListWidget,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from experiment.experiment_manager import ExperimentResult


class ExperimentPanel(QWidget):
    """GUI panel for launching experiments and viewing generated outputs."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Create experiment controls, status, result table, and plot list."""

        super().__init__(parent)
        self.experiment_list = QListWidget()
        self.experiment_list.addItems(
            [
                "Experiment 001 - CW, narrow bandwidth",
                "Experiment 002 - White noise, medium bandwidth",
                "Experiment 003 - Wideband noise, high power",
            ]
        )
        self.status_label = QLabel("Idle")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.start_button = QPushButton("Start Experiment")
        self.stop_button = QPushButton("Stop Experiment")
        self.stop_button.setEnabled(False)
        self.results_table = QTableWidget(0, 6)
        self.results_table.setHorizontalHeaderLabels(
            ["Name", "Bandwidth (MHz)", "Power (dB)", "Throughput (Mbps)", "Latency (ms)", "Loss (%)"]
        )
        self.results_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.plots_list = QListWidget()
        self._build_layout()

    def _build_layout(self) -> None:
        """Assemble the experiment tab layout."""

        experiments_group = QGroupBox("Experiment List")
        experiments_layout = QVBoxLayout()
        experiments_layout.addWidget(self.experiment_list)
        experiments_group.setLayout(experiments_layout)

        status_group = QGroupBox("Current Experiment Status")
        status_layout = QVBoxLayout()
        status_layout.addWidget(self.status_label)
        status_layout.addWidget(self.progress)
        status_layout.addWidget(self.start_button)
        status_layout.addWidget(self.stop_button)
        status_group.setLayout(status_layout)

        results_group = QGroupBox("Results Table")
        results_layout = QVBoxLayout()
        results_layout.addWidget(self.results_table)
        results_group.setLayout(results_layout)

        plots_group = QGroupBox("Generated Plots")
        plots_layout = QVBoxLayout()
        plots_layout.addWidget(self.plots_list)
        plots_group.setLayout(plots_layout)

        layout = QVBoxLayout()
        layout.addWidget(experiments_group)
        layout.addWidget(status_group)
        layout.addWidget(results_group)
        layout.addWidget(plots_group)
        self.setLayout(layout)

    def set_running(self, running: bool) -> None:
        """Update controls for running or idle experiment state."""

        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)
        if not running and self.progress.value() < 100:
            self.status_label.setText("Stopped")

    def update_progress(self, name: str, progress: float) -> None:
        """Update the experiment status text and progress bar."""

        self.status_label.setText(f"{name}: {progress * 100.0:.1f}%")
        self.progress.setValue(int(progress * 100.0))

    def add_result(self, result: ExperimentResult) -> None:
        """Append one experiment result to the results table."""

        row = self.results_table.rowCount()
        self.results_table.insertRow(row)
        values = [
            result.name,
            f"{result.interference_bandwidth_hz / 1e6:.3f}",
            f"{result.output_power_db:.1f}",
            self._format_optional(result.average_throughput_mbps),
            self._format_optional(result.average_latency_ms),
            self._format_optional(result.packet_loss_percent),
        ]
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.results_table.setItem(row, column, item)

        for path in sorted(Path(result.output_dir).glob("*.png")):
            self.plots_list.addItem(str(path))

    @staticmethod
    def _format_optional(value: float | None) -> str:
        """Format optional numeric results for table cells."""

        return "--" if value is None else f"{value:.3f}"
