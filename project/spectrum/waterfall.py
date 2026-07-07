"""Waterfall history buffer for spectrum analyzer displays."""

from __future__ import annotations

from collections import deque

import numpy as np


class WaterfallBuffer:
    """Maintain a fixed-length rolling buffer of PSD rows."""

    def __init__(self, max_rows: int = 250) -> None:
        """Initialize a waterfall buffer with a maximum row count."""

        self.max_rows = int(max_rows)
        self._rows: deque[np.ndarray] = deque(maxlen=self.max_rows)
        self.frequency_hz: np.ndarray | None = None

    def clear(self) -> None:
        """Remove all waterfall rows and reset the associated frequency axis."""

        self._rows.clear()
        self.frequency_hz = None

    def add_row(self, frequency_hz: np.ndarray, power_db: np.ndarray) -> np.ndarray:
        """Add one PSD row and return the full waterfall matrix."""

        self.frequency_hz = np.asarray(frequency_hz)
        row = np.asarray(power_db, dtype=np.float64)
        if self._rows and self._rows[-1].shape != row.shape:
            self._rows.clear()
        self._rows.append(row)
        return self.matrix()

    def matrix(self) -> np.ndarray:
        """Return waterfall rows as a two-dimensional array ordered oldest to newest."""

        if not self._rows:
            return np.empty((0, 0), dtype=np.float64)
        return np.vstack(self._rows)
