"""PyQtGraph plotting widgets for PSD and waterfall visualization."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
import pyqtgraph.exporters
from PyQt6.QtWidgets import QWidget, QVBoxLayout

from spectrum.peak_detector import Peak
from utils.helpers import hz_to_mhz


class PSDPlot(QWidget):
    """Real-time PSD plot with peak markers."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize the PSD plotting widget."""

        super().__init__(parent)
        self.plot = pg.PlotWidget()
        self.plot.setBackground("#111827")
        self.plot.showGrid(x=True, y=True, alpha=0.35)
        self.plot.setLabel("bottom", "Frequency", units="MHz")
        self.plot.setLabel("left", "Power", units="dB")
        self.curve = self.plot.plot(pen=pg.mkPen("#22d3ee", width=1.6))
        self.peak_scatter = pg.ScatterPlotItem(size=10, brush=pg.mkBrush("#f97316"), pen=pg.mkPen("#fed7aa"))
        self.plot.addItem(self.peak_scatter)
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.plot)
        self.setLayout(layout)

    def update_data(self, frequencies_hz: np.ndarray, power_db: np.ndarray, peaks: list[Peak]) -> None:
        """Update PSD trace and peak markers."""

        frequencies_mhz = hz_to_mhz(frequencies_hz)
        self.curve.setData(frequencies_mhz, power_db)
        spots = [
            {"pos": (peak.frequency_hz / 1e6, peak.power_db), "data": peak, "symbol": "t"}
            for peak in peaks
        ]
        self.peak_scatter.setData(spots)
        if power_db.size:
            self.plot.setYRange(float(np.nanmin(power_db)) - 5.0, float(np.nanmax(power_db)) + 5.0, padding=0.0)

    def export_png(self, path: str) -> None:
        """Export the PSD plot as a PNG file."""

        exporter = pg.exporters.ImageExporter(self.plot.plotItem)
        exporter.export(path)


class WaterfallPlot(QWidget):
    """Waterfall spectrum display using image color mapping."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize the waterfall display."""

        super().__init__(parent)
        self.plot = pg.PlotWidget()
        self.plot.setBackground("#111827")
        self.plot.setLabel("bottom", "Frequency", units="MHz")
        self.plot.setLabel("left", "Time", units="frames")
        self.image = pg.ImageItem(axisOrder="row-major")
        self.plot.addItem(self.image)
        cmap = pg.colormap.get("viridis")
        self.image.setLookupTable(cmap.getLookupTable(0.0, 1.0, 256))
        self.image.setLevels([-120.0, -30.0])
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.plot)
        self.setLayout(layout)

    def update_data(self, frequencies_hz: np.ndarray, waterfall: np.ndarray) -> None:
        """Update the waterfall image and axes."""

        if waterfall.size == 0 or frequencies_hz.size == 0:
            return
        self.image.setImage(waterfall, autoLevels=False)
        x0 = frequencies_hz[0] / 1e6
        width = (frequencies_hz[-1] - frequencies_hz[0]) / 1e6
        self.image.setRect(x0, 0, width, waterfall.shape[0])
        self.plot.setXRange(x0, x0 + width, padding=0.0)
        self.plot.setYRange(0, max(waterfall.shape[0], 1), padding=0.0)

    def export_png(self, path: str) -> None:
        """Export the waterfall plot as a PNG file."""

        exporter = pg.exporters.ImageExporter(self.plot.plotItem)
        exporter.export(path)
