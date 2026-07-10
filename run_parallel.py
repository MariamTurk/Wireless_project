"""
Concurrent demo (satisfies the 'operable independently and concurrently'
requirement): transmit controlled interference on one Pluto while the other
Pluto senses the SAME channel in real time and captures the spectral impact.

Both units run at low power, briefly, on your own gear.

Examples
  python run_parallel.py --center 2457000000 --type noise --bw 20000000 --gain -20
  python run_parallel.py --center 2457000000 --type tone  --gain -20
"""
import argparse
import subprocess
import sys
import time
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import config
from sensor import SpectrumSensor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", type=int, help="2.4 GHz Wi-Fi channel 1-13")
    ap.add_argument("--center", type=float, help="explicit centre freq (Hz)")
    ap.add_argument("--type", choices=["noise", "tone"], default="noise")
    ap.add_argument("--bw", type=float, default=20e6)
    ap.add_argument("--gain", type=float, default=-20)
    ap.add_argument("--duration", type=float, default=20)
    a = ap.parse_args()

    if a.center:
        fc = a.center
    elif a.channel:
        fc = config.channel_to_freq(a.channel)
    else:
        fc = config.channel_to_freq(6)

    sensor = SpectrumSensor(uri=config.SENSE_URI)

    print("sensing baseline (interferer OFF)...")
    fr, _, base = sensor.waterfall(fc, a.duration / 2)

    print("starting interferer subprocess...")
    tx_cmd = [sys.executable, "interferer.py",
              "--uri", config.INTERFERE_URI, "--center", str(int(fc)),
              "--type", a.type, "--gain", str(a.gain),
              "--seconds", str(int(a.duration))]
    if a.type == "noise":
        tx_cmd += ["--bw", str(int(a.bw))]
    proc = subprocess.Popen(tx_cmd)
    time.sleep(1.0)

    print("sensing with interferer ON...")
    fr, _, jam = sensor.waterfall(fc, a.duration / 2)

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

    rows = np.vstack([base, jam])
    plt.figure(figsize=(10, 5))
    plt.imshow(rows, aspect="auto", origin="lower",
               extent=[fr[0] / 1e6, fr[-1] / 1e6, 0, len(rows)], cmap="viridis")
    plt.axhline(len(base), color="w", ls="--", lw=1)
    plt.text(fr[0] / 1e6, len(base) * 1.02, "interferer ON", color="w")
    plt.colorbar(label="PSD (dB)")
    plt.xlabel("Frequency (MHz)")
    plt.ylabel("frame")
    label = f"{a.type}" + (f" {a.bw/1e6:.0f} MHz" if a.type == "noise" else "")
    plt.title(f"Live impact of interference @ {fc/1e6:.1f} MHz ({label})")
    plt.tight_layout()
    plt.savefig("parallel_impact.png", dpi=150)
    print("saved parallel_impact.png")


if __name__ == "__main__":
    main()
