#!/usr/bin/env python3
"""
Interactive runner for the ENCS5323 project - no commands to memorise.

    python run.py

Menu:
  1  Sense a PREDEFINED band (GSM900 / GSM1800 / UMTS2100 / ISM ...)
  2  Sense a CUSTOM band (type start/stop in MHz)
  3  Watch a channel over time (waterfall + occupancy)
  4  Measure Wi-Fi performance (one condition)
  5  Transmit PREDEFINED interference (full20 / half10 / quarter5 / tone)
  6  Transmit CUSTOM interference (type centre / bandwidth / waveform / gain)
  7  Compare all measurements (bar chart)
  0  quit
"""
import os
import sys
import time
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PY = sys.executable
import config


# ----------------------------- helpers ------------------------------------ #
def run(cmd):
    print("\n>>> running:", " ".join(str(c) for c in cmd), "\n")
    return subprocess.run([str(c) for c in cmd], cwd=HERE).returncode


def ask(prompt, default=None):
    d = f" [{default}]" if default is not None else ""
    a = input(f"{prompt}{d}: ").strip()
    return a if a else ("" if default is None else str(default))


def pick(prompt, options):
    print(prompt)
    for i, o in enumerate(options, 1):
        print(f"  {i}) {o}")
    while True:
        s = input("choose a number: ").strip()
        if s.isdigit() and 1 <= int(s) <= len(options):
            return int(s) - 1
        print("  ...enter a number from the list")


def ask_center(default="10"):
    """Accept a Wi-Fi channel (1-13) OR a frequency in MHz (e.g. 2457).
    Returns centre frequency in Hz."""
    while True:
        v = ask("Wi-Fi channel (1-13), or a frequency in MHz (e.g. 2457)", default)
        try:
            x = float(v)
        except ValueError:
            print("  ...enter a number"); continue
        return config.channel_to_freq(int(x)) if x <= 14 else x * 1e6


# ----------------------------- Component 1 -------------------------------- #
def sense_predefined():
    bands = list(config.BANDS.keys())
    labels = [f"{b}  ({config.BANDS[b][2]})" for b in bands]
    band = bands[pick("\nWhich band?", labels)]
    tag = ask("output file name", band.lower())
    run([PY, "sensor.py", "sweep", "--band", band, "--tag", tag])
    print(f"\nDone -> {tag}.png  (raw data {tag}.npz)")


def sense_custom():
    print("\nEnter the frequency range to scan, in MHz.")
    f0 = float(ask("start MHz (e.g. 935)")) * 1e6
    f1 = float(ask("stop  MHz (e.g. 960)")) * 1e6
    tag = ask("output file name", "custom")
    run([PY, "sensor.py", "sweep", "--start", int(f0), "--stop", int(f1),
         "--tag", tag])
    print(f"\nDone -> {tag}.png  (raw data {tag}.npz)")


def waterfall():
    print("\nWatch ONE spot over time -> waterfall + occupancy.")
    center = ask_center("10")
    dur = ask("seconds to watch", "20")
    tag = ask("output file name", f"wifi{int(center/1e6)}")
    run([PY, "sensor.py", "waterfall", "--center", int(center),
         "--duration", dur, "--tag", tag])
    print(f"\nDone -> {tag}_waterfall.png  and  {tag}_occupancy.png")


# ----------------------------- measurement -------------------------------- #
def measure():
    print("\nOn a SECOND laptop on the same Wi-Fi, first run:   iperf3 -s")
    host = ask("that laptop's IP (iperf3 server)")
    if not host:
        print("need the server IP - going back."); return
    ping_host = ask("router/AP IP to ping", host)
    label = ask("label (baseline / jam_full20 / jam_half10 / ...)", "baseline")
    secs = ask("measurement seconds", "30")
    reps = ask("how many times to repeat (averaged)", "1")
    run([PY, "link_metrics.py", "--host", host, "--ping-host", ping_host,
         "--label", label, "--seconds", secs, "--repeat", reps])
    print(f"\nDone -> metrics_{label}.json")


# ----------------------------- Component 2 -------------------------------- #
# name : (waveform, bandwidth_Hz_or_None, suggested measurement label)
PRESETS = {
    "full 20 MHz noise":    ("noise", 20e6, "jam_full20"),
    "half 10 MHz noise":    ("noise", 10e6, "jam_half10"),
    "single CW tone":       ("tone",  None, "jam_tone"),
}


def _tx_common(center, wtype, bw, gain, secs, meas_label):
    cmd = [PY, "interferer.py", "--center", int(center), "--type", wtype,
           "--gain", gain, "--seconds", secs]
    if wtype == "noise" and bw:
        cmd += ["--bw", int(bw)]
    print(f"\nWhile this transmits, run option 4 and label it '{meas_label}'.")
    run(cmd)


def interfere_predefined():
    print("\n" + "=" * 60)
    print(" SAFETY: indoors, your OWN Wi-Fi, low power, short bursts only.")
    print("=" * 60)
    if ask("type 'yes' to confirm", "no").lower() != "yes":
        print("cancelled."); return
    names = list(PRESETS.keys())
    wtype, bw, meas = PRESETS[names[pick("\nWhich interference?", names)]]
    center = ask_center("10")
    gain = ask("TX gain dB (-89..0, e.g. -20)", "-20")
    secs = ask("seconds to transmit", "120")
    _tx_common(center, wtype, bw, gain, secs, meas)


def interfere_custom():
    print("\n" + "=" * 60)
    print(" SAFETY: indoors, your OWN Wi-Fi, low power, short bursts only.")
    print("=" * 60)
    if ask("type 'yes' to confirm", "no").lower() != "yes":
        print("cancelled."); return
    center = ask_center("10")
    wtype = ["noise", "tone"][pick("waveform:",
             ["band-limited noise", "single CW tone"])]
    bw = None
    if wtype == "noise":
        bw = float(ask("bandwidth MHz (e.g. 20, 10, 5)", "20")) * 1e6
    gain = ask("TX gain dB (-89..0)", "-20")
    secs = ask("seconds to transmit", "120")
    _tx_common(center, wtype, bw, gain, secs, "jam_custom")


# -------------------- concurrent: interfere WHILE measuring --------------- #
def concurrent_measure():
    print("\n" + "=" * 60)
    print(" Transmit interference AND measure the Wi-Fi at the same time.")
    print(" SAFETY: indoors, your OWN Wi-Fi, low power, short bursts only.")
    print("=" * 60)
    if ask("type 'yes' to confirm", "no").lower() != "yes":
        print("cancelled."); return

    # pick the interference
    names = list(PRESETS.keys()) + ["custom bandwidth"]
    idx = pick("\nWhich interference?", names)
    if idx < len(PRESETS):
        wtype, bw, meas = PRESETS[names[idx]]
    else:
        wtype = ["noise", "tone"][pick("waveform:",
                 ["band-limited noise", "single CW tone"])]
        bw = float(ask("bandwidth MHz", "20")) * 1e6 if wtype == "noise" else None
        meas = "jam_custom"
    center = ask_center("10")
    gain = ask("TX gain dB", "-20")

    # measurement details (needs the 2nd laptop running: iperf3 -s)
    print("\nOn a SECOND laptop on the same Wi-Fi, first run:   iperf3 -s")
    host = ask("that laptop's IP (iperf3 server)")
    if not host:
        print("need the server IP - going back."); return
    ping_host = ask("router/AP IP to ping", host)
    label = ask("label for this run", meas)
    secs = ask("measurement seconds", "30")
    reps = ask("how many times to repeat (averaged)", "1")

    # transmit long enough to cover the whole measurement
    tx_secs = int(secs) * int(reps) + 140
    tx_cmd = [PY, "interferer.py", "--center", int(center), "--type", wtype,
              "--gain", gain, "--seconds", tx_secs]
    if wtype == "noise" and bw:
        tx_cmd += ["--bw", int(bw)]

    print("\n>>> starting interference in the background...")
    proc = subprocess.Popen([str(c) for c in tx_cmd], cwd=HERE)
    time.sleep(2)                       # let the transmitter ramp up
    print(">>> now measuring the Wi-Fi WHILE interference is active...\n")
    run([PY, "link_metrics.py", "--host", host, "--ping-host", ping_host,
         "--label", label, "--seconds", secs, "--repeat", reps])

    proc.terminate()                    # stop transmitting
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    print(f"\nDone -> metrics_{label}.json  (measured while interfering)")


# ----------------------------- compare ------------------------------------ #
def compare():
    run([PY, "compare.py"])
    print("\nDone -> comparison.png")


# ----------------------------- menu --------------------------------------- #
MENU = [
    ("Sense a PREDEFINED band", sense_predefined),
    ("Sense a CUSTOM band (type start/stop MHz)", sense_custom),
    ("Watch a channel over time (waterfall + occupancy)", waterfall),
    ("Measure Wi-Fi performance", measure),
    ("Transmit PREDEFINED interference", interfere_predefined),
    ("Transmit CUSTOM interference", interfere_custom),
    ("Interfere + measure Wi-Fi together (concurrent)", concurrent_measure),
    ("Compare all measurements", compare),
]


def main():
    while True:
        print("\n" + "=" * 50)
        print(" ENCS5323 Project - main menu")
        print("=" * 50)
        for i, (label, _) in enumerate(MENU, 1):
            print(f"  {i}) {label}")
        print("  0) quit")
        c = input("\nchoose: ").strip()
        if c == "0":
            print("bye"); return
        if c.isdigit() and 1 <= int(c) <= len(MENU):
            try:
                MENU[int(c) - 1][1]()
            except KeyboardInterrupt:
                print("\n(interrupted - back to menu)")
            except Exception as e:
                print(f"\nerror: {e}")
        else:
            print("enter a number from the menu")


if __name__ == "__main__":
    main()
