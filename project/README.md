# ADALM-PLUTO Real-Time Spectrum Sensing System

This project is a complete Python 3.11+ laboratory application for real-time spectrum sensing with the Analog Devices ADALM-PLUTO SDR. It includes receiver-side spectrum scanning, PSD visualization, waterfall display, active-signal peak detection, channel occupancy estimation, result export, and an independently executable interference generator for controlled experiments.

## Features

- Real ADALM-PLUTO SDR receiver support through `pyadi-iio`
- Optional simulation mode for development without hardware
- Configurable start frequency, end frequency, sample rate, RF bandwidth, FFT size, gain, and sweep step
- Automatic frequency sweeping
- Real-time FFT and power spectral density calculation
- Professional PSD plot with frequency in MHz and power in dB
- Real-time waterfall display with power represented by color
- Peak detection with frequency, power, and estimated bandwidth
- Channel occupancy summary with occupied channels, free channels, and occupancy percentage
- PNG plot export, CSV measurement export, and compressed spectrum snapshot export
- Independent PlutoSDR interference transmitter supporting CW, white noise, and wideband noise
- Dark PyQt6 desktop GUI with a responsive scanning worker thread
- Full-band stitched spectrum display across automatic sweeps
- Automated interference experiment manager with per-experiment folders
- Network latency, packet-loss, and throughput measurements using available OS tools
- Automatic comparison tables and plots across multiple experiments
- JSON configuration profiles for WiFi 2.4 GHz, GSM900, GSM1800, and UMTS2100
- Rotating logs stored in `results/logs`

## Project Structure

```text
project/
    app.py
    config.py
    spectrum/
        receiver.py
        scanner.py
        fft_processor.py
        psd.py
        waterfall.py
        peak_detector.py
        stitcher.py
    interference/
        transmitter.py
    experiment/
        experiment_manager.py
    network/
        measurements.py
    profiles/
        profile_manager.py
    gui/
        main_window.py
        plots.py
        controls.py
        experiments.py
    utils/
        logger.py
        helpers.py
    data/
    results/
    README.md
    requirements.txt
```

## Installation

Create and activate a Python 3.11+ virtual environment:

```bash
python -m venv .venv
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r project/requirements.txt
```

For real PlutoSDR hardware, install the Analog Devices IIO drivers and verify that the PlutoSDR is reachable before launching the application.

## Connecting PlutoSDR

The default PlutoSDR URI is:

```text
ip:192.168.2.1
```

Typical setup:

1. Connect the ADALM-PLUTO to the computer by USB.
2. Confirm the host network adapter can reach `192.168.2.1`.
3. Keep the receiver and transmitter on separate PlutoSDR devices when generating interference.
4. Use attenuators, shielding, or cabled RF test setups when transmitting in a lab.

## Running the Spectrum Sensing GUI

From the repository root:

```bash
python project/app.py
```

To run without hardware, enable the **Simulation** checkbox in the configuration panel. Simulation mode generates synthetic IQ samples with noise and several active tones so the PSD, waterfall, peak detector, and export functions can be tested.

The PSD display shows a stitched full-band spectrum during sweeps, so the selected start-to-end frequency span appears as one continuous trace.

## Running the Interference Generator

The transmitter is independent from the GUI:

```bash
cd project
python -m interference.transmitter --frequency-mhz 2450 --signal-type cw --power-db -30
```

Available signal types:

- `cw`
- `white_noise`
- `wideband_noise`

Example wideband noise transmission:

```bash
cd project
python -m interference.transmitter --frequency-mhz 2450 --signal-type wideband_noise --bandwidth 2000000 --sample-rate 2000000 --power-db -40
```

## Exported Results

The GUI can save:

- `psd.png`
- `waterfall.png`
- `measurements.csv`
- `spectrum_snapshot.npz`

Exports are written under `project/results/` by default.

## Automated Experiments

The GUI includes an **Experiments** tab. It runs a default sequence of controlled interference tests and saves each experiment in its own folder:

```text
project/results/Experiment_001/
project/results/Experiment_002/
project/results/Experiment_003/
```

Each folder contains CSV measurements, JSON metadata, network statistics, PNG plots, and an NPZ spectrum snapshot. After multiple experiments, comparison tables and plots are generated in `project/results/comparison/`.

## Network Measurements

Network statistics are measured with host operating-system tools:

- `ping` for latency, standard deviation, and packet loss
- `speedtest` or `speedtest-cli` when available
- `iperf3` when installed and an iperf server is configured

## Configuration Profiles

Profiles are stored as JSON files under `project/profiles/`. The GUI can save and load profiles, and default profiles are created automatically for WiFi 2.4 GHz, GSM900, GSM1800, and UMTS2100.

## Example Screenshots

Place project screenshots in this section after running the laboratory demo.

### Main Spectrum Sensing Window

![Main GUI screenshot placeholder](data/main_gui_placeholder.png)

### PSD With Detected Peaks

![PSD screenshot placeholder](data/psd_placeholder.png)

### Waterfall Display

![Waterfall screenshot placeholder](data/waterfall_placeholder.png)

## Notes For University Laboratory Use

- Use simulation mode during software demonstrations when PlutoSDR hardware is unavailable.
- Use two separate PlutoSDR devices for receiver and interference experiments.
- Verify local RF regulations and laboratory safety rules before transmitting.
- Prefer conducted tests with RF cables and attenuators for repeatable measurements.
