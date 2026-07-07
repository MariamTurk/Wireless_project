"""Reusable PyQt6 controls for scanner configuration."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from config import ReceiverConfig
from profiles.profile_manager import ProfileManager


class ConfigurationPanel(QGroupBox):
    """Configuration panel for receiver and sweep parameters."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Create all configuration controls with engineering-friendly units."""

        super().__init__("Configuration", parent)
        self.profile_manager = ProfileManager()
        self.uri_edit = QLineEdit("ip:192.168.2.1")
        self.profile_combo = QComboBox()
        self.profile_combo.addItems(self.profile_manager.list_profiles())
        self.profile_combo.setMinimumWidth(220)
        self.load_profile_button = QPushButton("Load")
        self.save_profile_button = QPushButton("Save")
        self.load_profile_button.setMinimumWidth(104)
        self.save_profile_button.setMinimumWidth(104)
        self.load_profile_button.setToolTip("Load the selected receiver profile.")
        self.save_profile_button.setToolTip("Save the current receiver settings as a new profile.")
        self.start_freq = self._mhz_spin(2400.0)
        self.end_freq = self._mhz_spin(2500.0)
        self.sample_rate = self._hz_spin(2.0e6)
        self.bandwidth = self._hz_spin(2.0e6)
        self.fft_size = QSpinBox()
        self.fft_size.setRange(256, 65536)
        self.fft_size.setSingleStep(256)
        self.fft_size.setValue(4096)
        self.gain = QDoubleSpinBox()
        self.gain.setRange(-10.0, 73.0)
        self.gain.setSuffix(" dB")
        self.gain.setValue(30.0)
        self.step = self._hz_spin(1.0e6)
        self.channel_width = self._hz_spin(1.0e6)
        self.threshold = QDoubleSpinBox()
        self.threshold.setRange(-160.0, 20.0)
        self.threshold.setSuffix(" dB")
        self.threshold.setValue(-55.0)
        self.simulation = QCheckBox("Simulation")
        self._apply_control_sizing()

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        form.setContentsMargins(12, 12, 12, 12)
        profile_widget = QWidget()
        profile_layout = QVBoxLayout()
        profile_layout.setContentsMargins(0, 0, 0, 0)
        profile_layout.setSpacing(6)
        profile_buttons = QHBoxLayout()
        profile_buttons.setContentsMargins(0, 0, 0, 0)
        profile_buttons.setSpacing(8)
        profile_buttons.addWidget(self.load_profile_button)
        profile_buttons.addWidget(self.save_profile_button)
        profile_layout.addWidget(self.profile_combo)
        profile_layout.addLayout(profile_buttons)
        profile_widget.setLayout(profile_layout)
        profile_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        profile_widget.setMinimumHeight(72)
        form.addRow("Profile", profile_widget)
        form.addRow("URI", self.uri_edit)
        form.addRow("Start", self.start_freq)
        form.addRow("End", self.end_freq)
        form.addRow("Sample rate", self.sample_rate)
        form.addRow("RF bandwidth", self.bandwidth)
        form.addRow("FFT size", self.fft_size)
        form.addRow("Gain", self.gain)
        form.addRow("Sweep step", self.step)
        form.addRow("Channel width", self.channel_width)
        form.addRow("Peak threshold", self.threshold)
        form.addRow("", self.simulation)
        self.setLayout(form)
        self.load_profile_button.clicked.connect(self.load_selected_profile)
        self.save_profile_button.clicked.connect(self.save_current_profile)
        self.setMinimumWidth(430)

    def to_config(self) -> ReceiverConfig:
        """Return a validated ``ReceiverConfig`` from the current widget values."""

        config = ReceiverConfig(
            uri=self.uri_edit.text().strip(),
            start_frequency_hz=self.start_freq.value() * 1e6,
            end_frequency_hz=self.end_freq.value() * 1e6,
            sample_rate_hz=self.sample_rate.value(),
            rf_bandwidth_hz=self.bandwidth.value(),
            fft_size=self.fft_size.value(),
            gain_db=self.gain.value(),
            sweep_step_hz=self.step.value(),
            samples_per_buffer=max(self.fft_size.value(), 4096),
            channel_width_hz=self.channel_width.value(),
            peak_threshold_db=self.threshold.value(),
            simulation_mode=self.simulation.isChecked(),
        )
        config.validate()
        return config

    def apply_config(self, config: ReceiverConfig) -> None:
        """Apply a receiver configuration to the visible controls."""

        self.uri_edit.setText(config.uri)
        self.start_freq.setValue(config.start_frequency_hz / 1e6)
        self.end_freq.setValue(config.end_frequency_hz / 1e6)
        self.sample_rate.setValue(config.sample_rate_hz)
        self.bandwidth.setValue(config.rf_bandwidth_hz)
        self.fft_size.setValue(config.fft_size)
        self.gain.setValue(config.gain_db)
        self.step.setValue(config.sweep_step_hz)
        self.channel_width.setValue(config.channel_width_hz)
        self.threshold.setValue(config.peak_threshold_db)
        self.simulation.setChecked(config.simulation_mode)

    def load_selected_profile(self) -> None:
        """Load the selected JSON profile into the configuration controls."""

        name = self.profile_combo.currentText()
        if name:
            self.apply_config(self.profile_manager.load_profile(name))

    def save_current_profile(self) -> None:
        """Prompt for a profile name and save the current configuration."""

        name, accepted = QInputDialog.getText(self, "Save Profile", "Profile name")
        if accepted and name.strip():
            self.profile_manager.save_profile(name.strip(), self.to_config())
            self.profile_combo.clear()
            self.profile_combo.addItems(self.profile_manager.list_profiles())
            self.profile_combo.setCurrentText(name.strip().replace(" ", "_"))

    @staticmethod
    def _mhz_spin(value: float) -> QDoubleSpinBox:
        """Create a MHz frequency spin box."""

        spin = QDoubleSpinBox()
        spin.setRange(1.0, 6000.0)
        spin.setDecimals(3)
        spin.setSingleStep(1.0)
        spin.setSuffix(" MHz")
        spin.setValue(value)
        return spin

    @staticmethod
    def _hz_spin(value: float) -> QDoubleSpinBox:
        """Create a generic Hz spin box."""

        spin = QDoubleSpinBox()
        spin.setRange(1_000.0, 61_440_000.0)
        spin.setDecimals(0)
        spin.setSingleStep(100_000.0)
        spin.setSuffix(" Hz")
        spin.setValue(value)
        return spin

    def _apply_control_sizing(self) -> None:
        """Give configuration controls stable dimensions in the narrow sidebar."""

        field_widgets = (
            self.uri_edit,
            self.profile_combo,
            self.start_freq,
            self.end_freq,
            self.sample_rate,
            self.bandwidth,
            self.fft_size,
            self.gain,
            self.step,
            self.channel_width,
            self.threshold,
        )
        for widget in field_widgets:
            widget.setMinimumHeight(28)
            widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        for button in (self.load_profile_button, self.save_profile_button):
            button.setMinimumHeight(30)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


class ActionPanel(QGroupBox):
    """Button group for scan control and result export actions."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Create scan action buttons."""

        super().__init__("Actions", parent)
        self.start_button = QPushButton("Start Scan")
        self.stop_button = QPushButton("Stop Scan")
        self.save_button = QPushButton("Save Results")
        self.stop_button.setEnabled(False)
        self.save_button.setEnabled(False)
        layout = QHBoxLayout()
        layout.addWidget(self.start_button)
        layout.addWidget(self.stop_button)
        layout.addWidget(self.save_button)
        self.setLayout(layout)


class StatusPanel(QGroupBox):
    """Connection and device status display."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Create status labels shown at the top of the GUI."""

        super().__init__("Status", parent)
        self.connection = QLabel("Disconnected")
        self.device = QLabel("No device")
        self.occupancy = QLabel("Occupancy: 0.0%")
        self.current_frequency = QLabel("Current frequency: -- MHz")
        self.sweep_progress = QLabel("Sweep progress: 0%")
        self.frames_per_second = QLabel("FPS: 0.0")
        self.receiver_sample_rate = QLabel("Sample rate: -- MS/s")
        self.receiver_bandwidth = QLabel("Bandwidth: -- MHz")
        self.receiver_gain = QLabel("Gain: -- dB")
        self.receiver_state = QLabel("Receiver: Idle")
        self.transmitter_state = QLabel("Transmitter: Idle")
        for label in (
            self.connection,
            self.device,
            self.occupancy,
            self.current_frequency,
            self.sweep_progress,
            self.frames_per_second,
            self.receiver_sample_rate,
            self.receiver_bandwidth,
            self.receiver_gain,
            self.receiver_state,
            self.transmitter_state,
        ):
            label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form = QFormLayout()
        form.addRow("Connection", self.connection)
        form.addRow("Device", self.device)
        form.addRow("Channels", self.occupancy)
        form.addRow("Tuned", self.current_frequency)
        form.addRow("Sweep", self.sweep_progress)
        form.addRow("Rate", self.frames_per_second)
        form.addRow("Sample rate", self.receiver_sample_rate)
        form.addRow("Bandwidth", self.receiver_bandwidth)
        form.addRow("Gain", self.receiver_gain)
        form.addRow("Receiver", self.receiver_state)
        form.addRow("Transmitter", self.transmitter_state)
        self.setLayout(form)
