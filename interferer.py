"""
Component 2 - controlled interference generator (2.4 GHz ISM band).

  ! RESPONSIBLE-USE NOTICE !
  Operate indoors only, aimed at YOUR OWN receiver, at the lowest TX gain that
  produces a measurable effect, and only for the seconds needed to record a
  measurement. Do not transmit toward equipment or people outside your own
  experiment. This mirrors the safety notice in the project brief and the
  rules governing experimental use of the unlicensed 2.4 GHz ISM band.
  The script defaults to low gain + a short duration and ALWAYS stops the TX
  buffer when it exits.

Waveform types
  tone   - single CW carrier at the centre (narrowband)
  noise  - band-limited Gaussian noise of a chosen bandwidth (jams OFDM)

Examples
  python interferer.py --channel 6 --type noise --bw 20e6 --gain -30 --seconds 45
  python interferer.py --channel 6 --type noise --bw 10e6 --gain -30 --seconds 45
  python interferer.py --channel 6 --type tone            --gain -30 --seconds 45
"""
import argparse
import time
import numpy as np
from scipy.signal import firwin, lfilter
try:
    import adi
except ImportError:
    raise SystemExit("pyadi-iio is not installed. Run:  pip install pyadi-iio\n"
                     "and install libiio (see GUIDE.md, step 2).")
import config


def make_noise(n, fs, bw):
    """Complex Gaussian noise low-pass filtered to +/- bw/2 (baseband)."""
    x = (np.random.randn(n) + 1j * np.random.randn(n)) / np.sqrt(2)
    taps = firwin(129, cutoff=bw / 2, fs=fs)
    return lfilter(taps, 1.0, x)


def make_tone(n, fs, offset_hz=0.0):
    t = np.arange(n) / fs
    return np.exp(2j * np.pi * offset_hz * t)


def scale_to_pluto(x):
    """Normalise and scale to the Pluto's expected full-scale int16 range."""
    x = x / np.max(np.abs(x))
    return (x * (2 ** 14)).astype(np.complex64)


def main():
    ap = argparse.ArgumentParser(description="Controlled ISM interferer")
    ap.add_argument("--uri", default=config.INTERFERE_URI)
    ap.add_argument("--channel", type=int,
                    help="2.4 GHz Wi-Fi channel 1-13")
    ap.add_argument("--center", type=float, help="explicit centre freq (Hz)")
    ap.add_argument("--type", choices=["tone", "noise"], default="noise")
    ap.add_argument("--bw", type=float, default=20e6, help="noise bandwidth (Hz)")
    ap.add_argument("--fs", type=float, default=config.DEFAULT_FS)
    ap.add_argument("--gain", type=float, default=-30,
                    help="TX hardware gain dB (-89..0). START LOW.")
    ap.add_argument("--seconds", type=float, default=45)
    a = ap.parse_args()

    if a.center:
        fc = a.center
    elif a.channel:
        fc = config.channel_to_freq(a.channel)
    else:
        ap.error("give --channel or --center")
    if a.gain > 0:
        ap.error("TX gain must be <= 0 dB (start around -30 and raise slowly)")

    fs = float(a.fs)
    n = 1 << 15
    iq = (make_noise(n, fs, min(a.bw, fs * 0.95)) if a.type == "noise"
          else make_tone(n, fs))
    iq = scale_to_pluto(iq)

    sdr = adi.Pluto(uri=a.uri)
    sdr.sample_rate = int(fs)
    sdr.tx_lo = int(fc)
    sdr.tx_rf_bandwidth = int(min(a.bw * 1.2, fs * 0.95))
    sdr.tx_hardwaregain_chan0 = float(a.gain)
    sdr.tx_cyclic_buffer = True

    print(f"TX {a.type} @ {fc/1e6:.1f} MHz | bw~{a.bw/1e6:.1f} MHz | "
          f"gain {a.gain} dB | {a.seconds:.0f}s   (Ctrl-C stops early)")
    try:
        sdr.tx(iq)                               # begins cyclic transmission
    except Exception as e:
        raise SystemExit(f"tx() failed: {e}")

    t0 = time.time()
    try:
        while time.time() - t0 < a.seconds:
            left = a.seconds - (time.time() - t0)
            print(f"  transmitting... {left:4.0f}s left ", end="\r", flush=True)
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        sdr.tx_destroy_buffer()                  # STOP transmitting
        print(f"\nTX stopped after {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
