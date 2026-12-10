"""Biosignal analysis engine: filter, detect R-peaks, compute HRV metrics, plot."""
import io, base64
import numpy as np
import pandas as pd
from scipy.signal import butter, filtfilt, find_peaks
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def load_signal(file_obj, column=None):
    df = pd.read_csv(file_obj)
    num = df.select_dtypes(include=[np.number])
    if num.empty:
        raise ValueError("No numeric columns found in the CSV.")
    col = column if column in num.columns else num.columns[-1]
    return num[col].to_numpy(dtype=float), col


def bandpass(x, fs, lo=0.5, hi=40.0):
    nyq = fs / 2
    hi = min(hi, nyq * 0.95)
    b, a = butter(3, [lo / nyq, hi / nyq], btype="band")
    return filtfilt(b, a, x)


def detect_r_peaks(x, fs):
    if np.abs(x.min()) > np.abs(x.max()):  # inverted lead
        x = -x
    thresh = np.mean(x) + 1.0 * np.std(x)
    peaks, _ = find_peaks(x, height=thresh, distance=int(0.3 * fs))
    return peaks


def hrv_metrics(peaks, fs):
    rr = np.diff(peaks) / fs * 1000.0  # ms
    valid = rr[(rr > 300) & (rr < 2000)]
    if len(valid) < 3:
        raise ValueError("Too few valid heartbeats detected. Check sampling rate and signal.")
    d = np.diff(valid)
    return {
        "Beats detected": int(len(peaks)),
        "Mean HR (bpm)": round(60000 / valid.mean(), 1),
        "Mean RR (ms)": round(valid.mean(), 1),
        "SDNN (ms)": round(valid.std(ddof=1), 1),
        "RMSSD (ms)": round(np.sqrt(np.mean(d ** 2)), 1),
        "pNN50 (%)": round(100 * np.mean(np.abs(d) > 50), 1),
        "Signal quality (% valid RR)": round(100 * len(valid) / len(rr), 1),
    }


def make_plot(raw, filt, peaks, fs, seconds=10):
    n = int(seconds * fs)
    t = np.arange(len(filt))[:n] / fs
    fig, ax = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
    ax[0].plot(t, raw[:n], lw=0.9, color="#8a99a0"); ax[0].set_title("Raw signal", loc="left")
    ax[1].plot(t, filt[:n], lw=1.1, color="#0f6b66")
    p = peaks[peaks < n]
    ax[1].plot(p / fs, filt[p], "o", color="#c8203f", ms=5, label="R-peaks")
    ax[1].set_title("Filtered with detected beats", loc="left"); ax[1].set_xlabel("Time (s)"); ax[1].legend()
    for a in ax:
        a.grid(color="#f0c9d0", lw=0.6); a.spines[["top","right"]].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=110); plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def analyze(file_obj, fs, column=None):
    raw, col = load_signal(file_obj, column)
    filt = bandpass(raw - raw.mean(), fs)
    peaks = detect_r_peaks(filt, fs)
    metrics = hrv_metrics(peaks, fs)
    return metrics, make_plot(raw, filt, peaks, fs), col
