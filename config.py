"""
Central configuration for the ENCS5323 spectrum-sensing / interference project.
Edit the two Pluto URIs and (optionally) the calibration offset for your setup.
"""

# --- Device URIs -----------------------------------------------------------
# Each ADALM-PLUTO must have a UNIQUE uri. Over USB the factory default is
# "ip:192.168.2.1". If you run BOTH units at once you must give the second one
# a different address (e.g. reconfigure it to 192.168.3.1) or use its USB uri.
#   List attached contexts with:   iio_info -s
SENSE_URI     = "ip:192.168.2.1"   # unit used for RX / sensing (Component 1)
INTERFERE_URI = "ip:192.168.3.1"   # unit used for TX / interference (Component 2)

# --- RX front-end defaults -------------------------------------------------
DEFAULT_FS        = 20e6     # sample rate == instantaneous span (Hz).
                             # Stock firmware is reliable up to ~20 MHz.
RX_BW_FRACTION    = 0.90     # analog RX filter BW as fraction of Fs
RX_GAIN_MODE      = "slow_attack"   # "manual" | "slow_attack" | "fast_attack"
RX_MANUAL_GAIN_DB = 40       # used only when RX_GAIN_MODE == "manual"

# Fraction of each capture kept when stitching a sweep. Band edges roll off and
# the LO sits at DC (residual spike), so we keep the flat middle portion.
USABLE_FRACTION   = 0.75

# --- Power calibration -----------------------------------------------------
# The Pluto is NOT power-calibrated. PSD is reported in dB relative to an
# arbitrary reference (effectively dBFS). After calibrating against a known
# source (signal generator at a known dBm), set this offset so the axis reads
# approximate dBm:   power_dBm ~= power_dB + CAL_OFFSET_DB
CAL_OFFSET_DB     = 0.0

# --- Band plan (downlink ranges) -------------------------------------------
# name : (f_start_Hz, f_stop_Hz, human description)
BANDS = {
    "GSM900_DL":   (935e6,  960e6,  "GSM 900 downlink, 200 kHz ARFCN spacing"),
    "GSM1800_DL":  (1805e6, 1880e6, "GSM 1800 (DCS) downlink"),
    "UMTS2100_DL": (2110e6, 2170e6, "UMTS 2100 downlink, 5 MHz WCDMA carriers"),
    "ISM24":       (2400e6, 2500e6, "2.4 GHz ISM band"),
    "WIFI_CH1":    (2401e6, 2423e6, "Wi-Fi channel 1 (centre 2412 MHz)"),
    "WIFI_CH6":    (2426e6, 2448e6, "Wi-Fi channel 6 (centre 2437 MHz)"),
    "WIFI_CH11":   (2451e6, 2473e6, "Wi-Fi channel 11 (centre 2462 MHz)"),
}

# Wi-Fi 2.4 GHz channels. Centre frequency (Hz) from the channel number.
def channel_to_freq(ch):
    """2.4 GHz Wi-Fi channel number -> centre frequency in Hz (channels 1-14)."""
    ch = int(ch)
    if ch == 14:
        return 2484e6
    if 1 <= ch <= 13:
        return 2412e6 + 5e6 * (ch - 1)
    raise ValueError(f"channel {ch} is not a 2.4 GHz Wi-Fi channel (use 1-13)")


# Full table 1-13 (1, 6, 11 are the classic non-overlapping ones).
WIFI_CHANNELS = {ch: channel_to_freq(ch) for ch in range(1, 14)}
