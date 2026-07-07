"""Network latency, packet-loss, and throughput measurements using OS tools."""

from __future__ import annotations

import json
import platform
import re
import shutil
import statistics
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(slots=True)
class LatencyStats:
    """Summary statistics parsed from a continuous ping sample."""

    target: str
    packets_sent: int
    packets_received: int
    packet_loss_percent: float
    average_ms: float | None
    minimum_ms: float | None
    maximum_ms: float | None
    standard_deviation_ms: float | None


@dataclass(slots=True)
class ThroughputStats:
    """Throughput results detected from speedtest or iperf3."""

    tool: str
    download_mbps: float | None = None
    upload_mbps: float | None = None
    tcp_mbps: float | None = None
    raw_output: str = ""


@dataclass(slots=True)
class NetworkStats:
    """Combined network performance results for an experiment."""

    latency: LatencyStats
    throughput: ThroughputStats


class NetworkMeasurements:
    """Run network measurements using standard tools available on the host."""

    def __init__(self, target: str = "8.8.8.8", ping_count: int = 20, iperf_server: str | None = None) -> None:
        """Initialize network measurements for a target and optional iperf3 server."""

        self.target = target
        self.ping_count = int(ping_count)
        self.iperf_server = iperf_server

    def run_all(self) -> NetworkStats:
        """Run latency, packet-loss, and throughput measurements."""

        return NetworkStats(latency=self.measure_latency(), throughput=self.measure_throughput())

    def measure_latency(self) -> LatencyStats:
        """Run ping and calculate latency and packet-loss statistics."""

        command = self._ping_command()
        completed = subprocess.run(command, capture_output=True, text=True, timeout=max(10, self.ping_count + 5))
        output = completed.stdout + completed.stderr
        samples = self._parse_ping_samples(output)
        sent, received, loss = self._parse_packet_counts(output, len(samples))
        return LatencyStats(
            target=self.target,
            packets_sent=sent,
            packets_received=received,
            packet_loss_percent=loss,
            average_ms=statistics.fmean(samples) if samples else None,
            minimum_ms=min(samples) if samples else None,
            maximum_ms=max(samples) if samples else None,
            standard_deviation_ms=statistics.pstdev(samples) if len(samples) > 1 else 0.0 if samples else None,
        )

    def measure_throughput(self) -> ThroughputStats:
        """Run speedtest when available, otherwise run iperf3 when configured."""

        speedtest = shutil.which("speedtest") or shutil.which("speedtest-cli")
        if speedtest is not None:
            return self._run_speedtest(speedtest)

        iperf3 = shutil.which("iperf3")
        if iperf3 is not None and self.iperf_server:
            return self._run_iperf3(iperf3)

        return ThroughputStats(tool="unavailable", raw_output="No speedtest or configured iperf3 server found.")

    def save_json(self, path: Path, stats: NetworkStats) -> Path:
        """Save network statistics to JSON."""

        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(asdict(stats), file, indent=2)
        return path

    def _ping_command(self) -> list[str]:
        """Build a platform-specific ping command."""

        if platform.system().lower().startswith("win"):
            return ["ping", "-n", str(self.ping_count), self.target]
        return ["ping", "-c", str(self.ping_count), self.target]

    @staticmethod
    def _parse_ping_samples(output: str) -> list[float]:
        """Extract individual ping latency samples in milliseconds."""

        samples: list[float] = []
        for match in re.finditer(r"(?:time[=<]\s*|time=)(\d+(?:\.\d+)?)\s*ms", output, flags=re.IGNORECASE):
            samples.append(float(match.group(1)))
        return samples

    def _parse_packet_counts(self, output: str, received_fallback: int) -> tuple[int, int, float]:
        """Parse packet counts and packet loss from ping output."""

        windows = re.search(r"Sent = (\d+), Received = (\d+), Lost = (\d+) \((\d+)% loss\)", output)
        if windows:
            sent = int(windows.group(1))
            received = int(windows.group(2))
            return sent, received, float(windows.group(4))

        unix = re.search(r"(\d+) packets transmitted, (\d+) (?:packets )?received.*?(\d+(?:\.\d+)?)% packet loss", output)
        if unix:
            return int(unix.group(1)), int(unix.group(2)), float(unix.group(3))

        sent = self.ping_count
        received = received_fallback
        loss = 100.0 * max(sent - received, 0) / max(sent, 1)
        return sent, received, loss

    def _run_speedtest(self, executable: str) -> ThroughputStats:
        """Run Ookla or speedtest-cli and parse throughput values."""

        commands = ([executable, "--format=json"], [executable, "--json"])
        last_output = ""
        for command in commands:
            try:
                completed = subprocess.run(command, capture_output=True, text=True, timeout=120)
            except (OSError, subprocess.SubprocessError):
                continue
            last_output = completed.stdout + completed.stderr
            try:
                data = json.loads(completed.stdout)
                download = self._ookla_bandwidth_to_mbps(data.get("download", {}).get("bandwidth"))
                upload = self._ookla_bandwidth_to_mbps(data.get("upload", {}).get("bandwidth"))
                if download is None:
                    download = self._bps_to_mbps(data.get("download"))
                if upload is None:
                    upload = self._bps_to_mbps(data.get("upload"))
                return ThroughputStats("speedtest", download_mbps=download, upload_mbps=upload, raw_output=last_output)
            except (json.JSONDecodeError, AttributeError):
                continue
        return ThroughputStats("speedtest", raw_output=last_output)

    def _run_iperf3(self, executable: str) -> ThroughputStats:
        """Run iperf3 against the configured server and parse TCP throughput."""

        completed = subprocess.run(
            [executable, "-c", str(self.iperf_server), "-J"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        output = completed.stdout + completed.stderr
        try:
            data = json.loads(completed.stdout)
            bits_per_second = data.get("end", {}).get("sum_received", {}).get("bits_per_second")
            return ThroughputStats("iperf3", tcp_mbps=self._bps_to_mbps(bits_per_second), raw_output=output)
        except json.JSONDecodeError:
            return ThroughputStats("iperf3", raw_output=output)

    @staticmethod
    def _ookla_bandwidth_to_mbps(value: object) -> float | None:
        """Convert Ookla speedtest byte-per-second bandwidth to Mbps."""

        if value is None:
            return None
        return float(value) * 8.0 / 1e6

    @staticmethod
    def _bps_to_mbps(value: object) -> float | None:
        """Convert bits per second to megabits per second."""

        return None if value is None else float(value) / 1e6
