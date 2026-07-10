"""
Measure receiver performance so you can quantify the interference impact.

  Latency + loss : continuous ping to a host on your own network.
  Throughput     : iperf3 against your OWN iperf3 server. On a second laptop
                   joined to the same Wi-Fi, run:   iperf3 -s

Procedure: run one condition per invocation with a --label. Do the baseline
(interferer OFF) first, then repeat with the interferer ON for each config,
then run compare.py to chart them together.

Example
  # laptop B (on the Wi-Fi):   iperf3 -s
  # this machine:
  python link_metrics.py --host 192.168.1.10 --ping-host 192.168.1.1 \
         --label baseline --seconds 30
"""
import os
import argparse
import subprocess
import json
import re
import platform
import numpy as np


def run_ping(host, seconds):
    """Return (list_of_rtt_ms, loss_pct). Works on Windows / macOS / Linux."""
    system = platform.system().lower()
    if system == "windows":
        cmd = ["ping", "-n", str(int(seconds)), host]        # ~1 ping/sec
    elif system == "darwin":
        cmd = ["ping", "-c", str(int(seconds)), host]        # macOS
    else:
        cmd = ["ping", "-i", "0.2", "-w", str(int(seconds)), host]  # Linux
    p = subprocess.run(cmd, capture_output=True, text=True)
    out = p.stdout
    # matches 'time=12.3 ms', 'time=12ms', 'time<1ms'
    rtts = [float(m) for m in re.findall(r"time[=<]([\d.]+)", out)]
    # matches '0% packet loss' (Linux/mac) and '0% loss' (Windows)
    m = re.search(r"([\d.]+)%\s*(?:packet )?loss", out)
    return rtts, (float(m.group(1)) if m else float("nan"))


def _find_iperf3():
    """Locate iperf3: PATH, this folder, or common Windows install spots."""
    import shutil
    exe = shutil.which("iperf3")
    if exe:
        return exe
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in [os.path.join(here, "iperf3.exe"),
                 os.path.join(here, "iperf3"),
                 r"C:\iperf3\iperf3.exe"]:
        if os.path.isfile(cand):
            return cand
    return None


def run_iperf(host, seconds):
    """Return downlink throughput (Mbit/s) via iperf3 reverse test."""
    exe = _find_iperf3()
    if exe is None:
        print("  [iperf3 NOT FOUND] Install it, or drop iperf3.exe (+its DLLs)")
        print("  into this project folder, then re-run. Skipping throughput.")
        return float("nan")
    try:
        p = subprocess.run([exe, "-c", host, "-t", str(int(seconds)),
                            "-R", "-J"], capture_output=True, text=True)
    except Exception as e:
        print(f"  [iperf3 failed to launch] {e}. Skipping throughput.")
        return float("nan")
    try:
        d = json.loads(p.stdout)
        return d["end"]["sum_received"]["bits_per_second"] / 1e6
    except Exception:
        msg = (p.stderr or p.stdout or "").strip()[:200]
        print(f"  [iperf3 could not connect] Is 'iperf3 -s' running on {host}?")
        if msg:
            print("  server said:", msg)
        return float("nan")


def _one_run(host, ping_host, seconds):
    """Run one measurement, return dict of throughput/rtt/loss."""
    rtts, loss = run_ping(ping_host, seconds)
    tput = run_iperf(host, seconds)
    rtts = np.array(rtts)
    return {
        "throughput_mbps": None if np.isnan(tput) else round(tput, 2),
        "rtt_mean_ms": round(float(np.nanmean(rtts)), 2) if rtts.size else None,
        "rtt_p95_ms": round(float(np.nanpercentile(rtts, 95)), 2) if rtts.size else None,
        "loss_pct": loss,
        "n_pings": int(rtts.size),
    }


def _mean_std(values):
    """Mean and sample std of a list, ignoring None. Returns (mean, std, n)."""
    v = [x for x in values if x is not None]
    if not v:
        return None, None, 0
    m = round(float(np.mean(v)), 2)
    s = round(float(np.std(v, ddof=1)), 2) if len(v) > 1 else 0.0
    return m, s, len(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True, help="your iperf3 server IP")
    ap.add_argument("--ping-host", required=True, help="ping target (e.g. your AP)")
    ap.add_argument("--label", required=True, help="condition name (no spaces)")
    ap.add_argument("--seconds", type=int, default=30)
    ap.add_argument("--repeat", type=int, default=1,
                    help="run N times and report mean +/- spread")
    a = ap.parse_args()

    runs = []
    for i in range(a.repeat):
        tag = f" (run {i + 1}/{a.repeat})" if a.repeat > 1 else ""
        print(f"[{a.label}]{tag} measuring for {a.seconds}s ...")
        r = _one_run(a.host, a.ping_host, a.seconds)
        print("  ", json.dumps(r))
        runs.append(r)

    if a.repeat == 1:
        summary = {"label": a.label, **runs[0]}
    else:
        tput_m, tput_s, tput_n = _mean_std([r["throughput_mbps"] for r in runs])
        rtt_m, rtt_s, _ = _mean_std([r["rtt_mean_ms"] for r in runs])
        loss_m, loss_s, _ = _mean_std([r["loss_pct"] for r in runs])
        summary = {
            "label": a.label,
            "repeats": a.repeat,
            "throughput_mbps": tput_m,          # mean (keeps compare.py working)
            "throughput_std": tput_s,
            "throughput_runs_used": tput_n,
            "rtt_mean_ms": rtt_m,
            "rtt_std_ms": rtt_s,
            "loss_pct": loss_m,
            "loss_std": loss_s,
            "runs": runs,
        }
        print("\n=== AVERAGE over", a.repeat, "runs ===")
        print(f"  throughput: {tput_m} +/- {tput_s} Mbps  (from {tput_n} good runs)")
        print(f"  mean RTT:   {rtt_m} +/- {rtt_s} ms")
        print(f"  loss:       {loss_m} +/- {loss_s} %")

    with open(f"metrics_{a.label}.json", "w") as f:
        json.dump(summary, f, indent=2)
    print(f"saved metrics_{a.label}.json")


if __name__ == "__main__":
    main()