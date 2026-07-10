"""
Component 1 - live spectrum sensing with the ADALM-PLUTO.

Capabilities
  * single-span capture + PSD
  * wideband SWEEP across any [f_start, f_stop] (LO stepping + stitch)
  * WATERFALL: time-repeated capture -> spectrogram + per-bin occupancy

Examples
  python sensor.py sweep --band GSM900_DL
  python sensor.py sweep --band UMTS2100_DL
  python sensor.py sweep --start 2400e6 --stop 2500e6 --tag ism
  python sensor.py waterfall --center 2437e6 --duration 20 --tag wifi6
"""
import argparse
import time
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
try:
    import adi                              # pyadi-iio (talks to the Pluto)
except ImportError:
    raise SystemExit("pyadi-iio is not installed. Run:  pip install pyadi-iio\n"
                     "and install libiio (see GUIDE.md, step 2).")
import config
from psd import compute_psd, stitch, plot_psd


class SpectrumSensor:
    def __init__(self, uri=config.SENSE_URI, fs=config.DEFAULT_FS):
        self.fs = float(fs)
        self.sdr = adi.Pluto(uri=uri)
        self.sdr.sample_rate = int(self.fs)
        self.sdr.rx_rf_bandwidth = int(self.fs * config.RX_BW_FRACTION)
        self.sdr.rx_buffer_size = 1 << 15   # 32768 samples / capture
        self.sdr.gain_control_mode_chan0 = config.RX_GAIN_MODE
        if config.RX_GAIN_MODE == "manual":
            self.sdr.rx_hardwaregain_chan0 = config.RX_MANUAL_GAIN_DB

    def capture(self, center_freq, n_avg=8):
        """Tune to center_freq; return averaged (freqs_hz, psd_db)."""
        self.sdr.rx_lo = int(center_freq)
        for _ in range(2):                  # flush buffers so PLL/AGC settle
            self.sdr.rx()
        segs = [compute_psd(self.sdr.rx(), self.fs, center_freq)
                for _ in range(n_avg)]
        freqs = segs[0][0]
        with np.errstate(invalid="ignore"):
            lin = np.nanmean([10 ** (p / 10) for _, p in segs], axis=0)
            psd = 10 * np.log10(lin)
        return freqs, psd

    def sweep(self, f_start, f_stop, n_avg=8):
        """Step the LO across [f_start, f_stop] and stitch the usable centres."""
        usable = self.fs * config.USABLE_FRACTION
        centers = np.arange(f_start + usable / 2, f_stop + usable / 2, usable)
        segments = []
        for fc in centers:
            fr, ps = self.capture(fc, n_avg=n_avg)
            half = usable / 2
            keep = (fr >= fc - half) & (fr <= fc + half)
            segments.append((fr[keep], ps[keep]))
            print(f"  swept centre {fc/1e6:8.2f} MHz")
        return stitch(segments)

    def waterfall(self, center_freq, duration_s, frame_interval=0.15):
        """Repeatedly capture at a fixed centre -> (freqs, times, rows[t,f])."""
        self.sdr.rx_lo = int(center_freq)
        for _ in range(2):
            self.sdr.rx()
        rows, tvec, t0 = [], [], time.time()
        while time.time() - t0 < duration_s:
            fr, ps = compute_psd(self.sdr.rx(), self.fs, center_freq)
            rows.append(ps)
            tvec.append(time.time() - t0)
            time.sleep(frame_interval)
        return fr, np.array(tvec), np.array(rows)


def occupancy(waterfall_rows, threshold_db):
    """Fraction of frames (0..1) each frequency bin exceeds threshold_db."""
    with np.errstate(invalid="ignore"):
        active = np.array(waterfall_rows) > threshold_db
    return np.nanmean(active, axis=0)


# --------------------------------------------------------------------------- #
def _plot_waterfall(fr, t, rows, center, tag):
    plt.figure(figsize=(10, 5))
    plt.imshow(rows, aspect="auto", origin="lower",
               extent=[fr[0] / 1e6, fr[-1] / 1e6, t[0], t[-1]], cmap="viridis")
    plt.colorbar(label="PSD (dB)")
    plt.xlabel("Frequency (MHz)")
    plt.ylabel("Time (s)")
    plt.title(f"Waterfall @ {center/1e6:.1f} MHz")
    plt.tight_layout()
    plt.savefig(f"{tag}_waterfall.png", dpi=150)
    print(f"  saved {tag}_waterfall.png")


def _plot_occupancy(fr, occ, thr, center, tag):
    plt.figure(figsize=(10, 3.5))
    plt.plot(fr / 1e6, occ * 100, lw=0.8)
    plt.xlabel("Frequency (MHz)")
    plt.ylabel("Occupancy (%)")
    plt.title(f"Occupancy (frames > {thr:.0f} dB) @ {center/1e6:.1f} MHz")
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(f"{tag}_occupancy.png", dpi=150)
    print(f"  saved {tag}_occupancy.png")


def main():
    ap = argparse.ArgumentParser(description="ENCS5323 spectrum sensor")
    sub = ap.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("sweep", help="wideband PSD sweep")
    ps.add_argument("--band", choices=config.BANDS.keys())
    ps.add_argument("--start", type=float)
    ps.add_argument("--stop", type=float)
    ps.add_argument("--navg", type=int, default=8)
    ps.add_argument("--uri", default=config.SENSE_URI)
    ps.add_argument("--tag", default="sweep")

    pw = sub.add_parser("waterfall", help="temporal occupancy at fixed centre")
    pw.add_argument("--center", type=float, required=True)
    pw.add_argument("--duration", type=float, default=20)
    pw.add_argument("--uri", default=config.SENSE_URI)
    pw.add_argument("--tag", default="waterfall")

    a = ap.parse_args()

    if a.cmd == "sweep":
        if a.band:
            f0, f1, desc = config.BANDS[a.band]
            title = f"{a.band}: {desc}"
        elif a.start and a.stop:
            f0, f1 = a.start, a.stop
            title = f"Sweep {f0/1e6:.0f}-{f1/1e6:.0f} MHz"
        else:
            ap.error("give --band OR both --start and --stop")
        s = SpectrumSensor(uri=a.uri)
        freqs, psd = s.sweep(f0, f1, n_avg=a.navg)
        noise = np.nanmedian(psd)
        plot_psd(freqs, psd, title, ref_level_db=noise, out=f"{a.tag}.png")
        np.savez(f"{a.tag}.npz", freqs=freqs, psd=psd)
        print(f"  saved {a.tag}.npz")

    elif a.cmd == "waterfall":
        s = SpectrumSensor(uri=a.uri)
        fr, t, rows = s.waterfall(a.center, a.duration)
        thr = np.nanmedian(rows) + 6.0
        occ = occupancy(rows, thr)
        _plot_waterfall(fr, t, rows, a.center, a.tag)
        _plot_occupancy(fr, occ, thr, a.center, a.tag)
        np.savez(f"{a.tag}.npz", freqs=fr, t=t, rows=rows, occupancy=occ)
        print(f"  saved {a.tag}.npz")


if __name__ == "__main__":
    main()
