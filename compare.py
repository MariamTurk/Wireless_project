"""Bar-chart comparison across measurement conditions.
Reads every metrics_*.json in the current directory (produced by link_metrics.py).
  python compare.py
"""
import glob
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

files = sorted(glob.glob("metrics_*.json"))
if not files:
    raise SystemExit("no metrics_*.json found - run link_metrics.py first")

rows = [json.load(open(f)) for f in files]
labels = [r["label"] for r in rows]
tput = [r.get("throughput_mbps") or 0 for r in rows]
rtt = [r.get("rtt_mean_ms") or 0 for r in rows]
loss = [r.get("loss_pct") or 0 for r in rows]

fig, ax = plt.subplots(1, 3, figsize=(12, 3.8))
ax[0].bar(labels, tput);  ax[0].set_ylabel("Throughput (Mbps)")
ax[1].bar(labels, rtt);   ax[1].set_ylabel("Mean RTT (ms)")
ax[2].bar(labels, loss);  ax[2].set_ylabel("Packet loss (%)")
for a in ax:
    a.tick_params(axis="x", rotation=30)
    a.grid(True, axis="y", alpha=0.3)
fig.suptitle("Receiver performance vs interference condition")
fig.tight_layout()
fig.savefig("comparison.png", dpi=150)
print("saved comparison.png")
