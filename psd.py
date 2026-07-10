"""PSD estimation and plotting helpers, shared by the sensing tools."""
import numpy as np
from scipy.signal import welch
import matplotlib
matplotlib.use("Agg")            # file output, no display needed
import matplotlib.pyplot as plt
import config


def compute_psd(samples, fs, center_freq, nperseg=4096, blank_dc_bins=4):
    """Welch PSD of complex baseband samples.

    Returns (freqs_hz, psd_db) where freqs_hz is ABSOLUTE RF frequency and
    psd_db = 10*log10(power) + CAL_OFFSET_DB. The residual LO/DC spike at the
    band centre is blanked to NaN so it does not dominate the plot.
    """
    f, pxx = welch(samples, fs=fs, nperseg=nperseg,
                   return_onesided=False, scaling="density", detrend=False)
    f = np.fft.fftshift(f)
    pxx = np.fft.fftshift(pxx)

    if blank_dc_bins > 0:
        c = len(pxx) // 2
        pxx[c - blank_dc_bins: c + blank_dc_bins + 1] = np.nan

    with np.errstate(divide="ignore", invalid="ignore"):
        psd_db = 10.0 * np.log10(pxx) + config.CAL_OFFSET_DB
    freqs_hz = center_freq + f
    return freqs_hz, psd_db


def stitch(segments):
    """Merge (freqs, psd) segments from a sweep onto one sorted frequency axis."""
    freqs = np.concatenate([s[0] for s in segments])
    psd = np.concatenate([s[1] for s in segments])
    order = np.argsort(freqs)
    return freqs[order], psd[order]


def plot_psd(freqs_hz, psd_db, title, ref_level_db=None, out=None):
    plt.figure(figsize=(10, 4.5))
    plt.plot(freqs_hz / 1e6, psd_db, lw=0.7)
    if ref_level_db is not None:
        plt.axhline(ref_level_db, color="r", ls="--", lw=0.8,
                    label=f"noise-floor ref {ref_level_db:.0f} dB")
        plt.legend(loc="upper right")
    ylabel = ("PSD (dB, uncalibrated ref)" if config.CAL_OFFSET_DB == 0
              else "PSD (dBm, approx)")
    plt.xlabel("Frequency (MHz)")
    plt.ylabel(ylabel)
    plt.title(title)
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    if out:
        plt.savefig(out, dpi=150)
        print(f"  saved {out}")
    return plt.gcf()
