#!/usr/bin/env python3
"""Analyze procedural detonation WAV renders: shock transient, band balance, and spectrograms.

Usage:
    python3 tools/audio/analyze_detonation_audio.py <wav_dir> [--baseline <before_dir>] [--plot <out.png>]
"""

from __future__ import annotations

import argparse
import json
import math
import wave
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


BANDS = [
    ("sub_boom", 20.0, 120.0),
    ("punch", 120.0, 350.0),
    ("low_mid", 350.0, 1000.0),
    ("presence", 1000.0, 2500.0),
    ("hiss", 2500.0, 10000.0),
]


def read_wav_stereo(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        if sw != 2:
            raise ValueError(f"{path}: expected 16-bit PCM, got {sw * 8}-bit")
        raw = w.readframes(w.getnframes())
    data = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    if ch == 1:
        return np.stack([data, data], axis=1), sr
    return data.reshape(-1, ch)[:, :2], sr


def db_amp(val: float) -> float:
    return 20.0 * math.log10(max(val, 1e-9))


def db_pow(val: float) -> float:
    return 10.0 * math.log10(max(val, 1e-18))


def find_onset(mono: np.ndarray, sr: int) -> int:
    peak = float(np.max(np.abs(mono)))
    if peak <= 1e-6:
        return int(0.05 * sr)
    thresh = max(peak * 0.02, 5e-4)
    idx = int(np.argmax(np.abs(mono) >= thresh))
    return idx


def band_spectrum(seg: np.ndarray, sr: int) -> tuple[dict[str, float], float]:
    if len(seg) < 64:
        return {name: -180.0 for name, _, _ in BANDS} | {"low_20_350": -180.0}, 0.0
    nfft = max(4096, 1 << int(math.ceil(math.log2(len(seg)))))
    win = np.hanning(len(seg))
    pad = np.zeros(nfft, dtype=np.float64)
    pad[: len(seg)] = seg * win
    spec = np.abs(np.fft.rfft(pad)) ** 2
    # Normalize mean-square power independent of FFT length / window energy
    win_pow = float(np.sum(win ** 2))
    spec_norm = spec * (2.0 / max(win_pow, 1e-18)) / max(len(seg), 1)
    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
    out: dict[str, float] = {}
    for name, f0, f1 in BANDS:
        hi = min(f1, sr * 0.48)
        mask = (freqs >= f0) & (freqs < hi)
        out[name] = float(np.sum(spec_norm[mask])) if np.any(mask) else 0.0
    low_mask = (freqs >= 20.0) & (freqs < 350.0)
    out["low_20_350"] = float(np.sum(spec_norm[low_mask]))
    full_mask = (freqs >= 20.0) & (freqs < min(10000.0, sr * 0.48))
    tot = float(np.sum(spec_norm[full_mask]))
    centroid = float(np.average(freqs[full_mask], weights=spec_norm[full_mask])) if tot > 1e-18 else 0.0
    return {k: db_pow(v) for k, v in out.items()}, centroid


def analyze_clip(path: Path) -> dict[str, float | int | str]:
    stereo, sr = read_wav_stereo(path)
    mono = stereo.mean(axis=1)
    peak = float(np.max(np.abs(stereo)))
    clipped = int(np.sum(np.abs(stereo) >= 0.999))
    onset = find_onset(mono, sr)

    i_end_60 = min(len(mono), onset + int(0.060 * sr))
    i_end_100 = min(len(mono), onset + int(0.100 * sr))
    i_end_150 = min(len(mono), onset + int(0.150 * sr))
    i_tail_0 = min(len(mono), onset + int(0.250 * sr))
    i_tail_1 = min(len(mono), onset + int(2.000 * sr))

    seg_60 = mono[onset:i_end_60]
    seg_100 = mono[onset:i_end_100]
    seg_150 = mono[onset:i_end_150]
    seg_tail = mono[i_tail_0:i_tail_1]

    pos_peak = float(np.max(seg_60)) if len(seg_60) else 0.0
    neg_peak = float(np.min(seg_60)) if len(seg_60) else 0.0
    # Time from onset to overall peak (within first 500 ms so fuel whoomp shows real peak)
    i_end_500 = min(len(mono), onset + int(0.500 * sr))
    seg_500 = mono[onset:i_end_500]
    t_peak_ms = (float(np.argmax(np.abs(seg_500))) / sr) * 1000.0 if len(seg_500) else 0.0

    rms_100 = float(np.sqrt(np.mean(seg_100 ** 2))) if len(seg_100) else 1e-9
    peak_100 = float(np.max(np.abs(seg_100))) if len(seg_100) else 0.0
    crest_100 = peak_100 / max(rms_100, 1e-9)

    rms_early = float(np.sqrt(np.mean(seg_150 ** 2))) if len(seg_150) else 1e-9
    rms_tail = float(np.sqrt(np.mean(seg_tail ** 2))) if len(seg_tail) else 1e-9
    shock_vs_tail_db = db_amp(rms_early) - db_amp(rms_tail)

    early_bands, early_centroid = band_spectrum(seg_150, sr)
    tail_bands, tail_centroid = band_spectrum(seg_tail, sr)

    return {
        "file": path.name,
        "sr": sr,
        "peak_dbfs": round(db_amp(peak), 2),
        "clipped": clipped,
        "t_peak_ms": round(t_peak_ms, 2),
        "crest_100ms": round(crest_100, 2),
        "pos_peak": round(pos_peak, 4),
        "neg_peak": round(neg_peak, 4),
        "asym_ratio": round(pos_peak / max(abs(neg_peak), 1e-6), 2),
        "shock_vs_tail_db": round(shock_vs_tail_db, 2),
        "early_sub_db": round(early_bands["sub_boom"], 2),
        "early_punch_db": round(early_bands["punch"], 2),
        "early_hiss_db": round(early_bands["hiss"], 2),
        "early_low_vs_hiss_db": round(early_bands["low_20_350"] - early_bands["hiss"], 2),
        "early_centroid_hz": round(early_centroid, 1),
        "tail_sub_db": round(tail_bands["sub_boom"], 2),
        "tail_punch_db": round(tail_bands["punch"], 2),
        "tail_hiss_db": round(tail_bands["hiss"], 2),
        "tail_low_vs_hiss_db": round(tail_bands["low_20_350"] - tail_bands["hiss"], 2),
        "tail_centroid_hz": round(tail_centroid, 1),
        "full_low_vs_hiss_db": round(
            band_spectrum(mono[onset : min(len(mono), onset + int(2.5 * sr))], sr)[0]["low_20_350"]
            - band_spectrum(mono[onset : min(len(mono), onset + int(2.5 * sr))], sr)[0]["hiss"],
            2,
        ),
    }


def print_table(rows: list[dict], title: str) -> None:
    print(f"\n=== {title} ===")
    hdr = (
        f"{'Clip':<31} {'SR':>5} {'Peak':>6} {'Clip':>4} {'tPkMs':>6} {'Crest':>5} "
        f"{'E:L-H':>7} {'T:L-H':>7} {'E:Cent':>7} {'T:Cent':>7} {'E-T':>6}"
    )
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        print(
            f"{r['file']:<31} {r['sr']:>5} {r['peak_dbfs']:>6.1f} {r['clipped']:>4} "
            f"{r['t_peak_ms']:>6.1f} {r['crest_100ms']:>5.2f} "
            f"{r['early_low_vs_hiss_db']:>+7.1f} {r['tail_low_vs_hiss_db']:>+7.1f} "
            f"{r['early_centroid_hz']:>7.0f} {r['tail_centroid_hz']:>7.0f} {r['shock_vs_tail_db']:>+6.1f}"
        )


def plot_comparison(after_dir: Path, before_dir: Path | None, out_png: Path) -> None:
    clips = ["gp500-300m.wav", "hc4000-300m.wav"]
    avail = [c for c in clips if (after_dir / c).exists()]
    if not avail:
        return
    has_before = before_dir is not None and all((before_dir / c).exists() for c in avail)
    cols = 2 if has_before else 1
    fig, axes = plt.subplots(len(avail) * 2, cols, figsize=(11.6, 3.0 * len(avail) * 2), dpi=100)
    if axes.ndim == 1:
        axes = axes.reshape(-1, 1)

    for ci, name in enumerate(avail):
        sources = ([(f"BEFORE: {name}", before_dir / name)] if has_before else []) + [(f"AFTER: {name}", after_dir / name)]
        for col, (label, path) in enumerate(sources):
            stereo, sr = read_wav_stereo(path)
            mono = stereo.mean(axis=1)
            onset = find_onset(mono, sr)
            t0 = max(0, onset - int(0.01 * sr))

            # Zoomed shock waveform (0..220 ms)
            ax_w = axes[ci * 2, col]
            seg = mono[t0 : min(len(mono), t0 + int(0.23 * sr))]
            t_ms = (np.arange(len(seg)) / sr) * 1000.0 - ((onset - t0) / sr) * 1000.0
            ax_w.plot(t_ms, seg, linewidth=0.9, color="#c0392b" if "BEFORE" in label else "#1f618d")
            ax_w.axhline(0.0, color="#888", linewidth=0.5)
            ax_w.set_ylim(-1.05, 1.05)
            ax_w.set_title(f"{label} — Shock Waveform (0–220 ms)", fontsize=9.5)
            ax_w.set_xlabel("Time since arrival (ms)", fontsize=8)
            ax_w.set_ylabel("Amplitude", fontsize=8)
            ax_w.grid(alpha=0.25)

            # Log-frequency spectrogram (0..3.0 s)
            ax_s = axes[ci * 2 + 1, col]
            spec_seg = mono[t0 : min(len(mono), t0 + int(3.0 * sr))]
            nfft = 2048 if sr >= 40000 else 1024
            hop = nfft // 4
            if len(spec_seg) < nfft:
                spec_seg = np.pad(spec_seg, (0, nfft - len(spec_seg)))
            frames = np.lib.stride_tricks.sliding_window_view(spec_seg, nfft)[::hop]
            win = np.hanning(nfft)
            power = np.abs(np.fft.rfft(frames * win, axis=1)) ** 2
            db = 10.0 * np.log10(np.maximum(power / max(np.sum(win ** 2), 1e-18), 1e-12))
            times = (np.arange(len(frames)) * hop + nfft / 2) / sr
            freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
            fmask = (freqs >= 20.0) & (freqs <= 10000.0)
            mesh = ax_s.pcolormesh(times, freqs[fmask], db[:, fmask].T, shading="auto", cmap="magma", vmin=-85, vmax=-10)
            ax_s.set_yscale("log")
            ax_s.set_ylim(20.0, 10000.0)
            ax_s.set_title(f"{label} — Spectrogram (20 Hz–10 kHz, dB)", fontsize=9.5)
            ax_s.set_xlabel("Time (s)", fontsize=8)
            ax_s.set_ylabel("Frequency (Hz)", fontsize=8)
            if col == cols - 1:
                fig.colorbar(mesh, ax=ax_s, fraction=0.03, pad=0.02, label="dB")

    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=100)
    plt.close(fig)
    print(f"\nSaved comparison plot: {out_png}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("wav_dir", type=Path)
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--plot", type=Path, default=None)
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args()

    after_wavs = sorted(args.wav_dir.glob("*.wav"))
    if not after_wavs:
        raise SystemExit(f"No WAV files found in {args.wav_dir}")

    after_rows = [analyze_clip(p) for p in after_wavs]
    before_rows = None
    if args.baseline is not None and args.baseline.is_dir():
        before_wavs = sorted(args.baseline.glob("*.wav"))
        before_rows = [analyze_clip(p) for p in before_wavs]
        print_table(before_rows, f"BEFORE ({args.baseline})")

    print_table(after_rows, f"AFTER ({args.wav_dir})")

    if before_rows is not None:
        bmap = {r["file"]: r for r in before_rows}
        print("\n=== DELTA (AFTER - BEFORE) on key anti-hiss metrics ===")
        print(f"{'Clip':<31} {'dE:L-H':>8} {'dT:L-H':>8} {'dE:Cent':>9} {'dT:Cent':>9} {'dPkMs':>7}")
        for r in after_rows:
            b = bmap.get(r["file"])
            if b is None:
                continue
            print(
                f"{r['file']:<31} "
                f"{r['early_low_vs_hiss_db'] - b['early_low_vs_hiss_db']:>+8.1f} "
                f"{r['tail_low_vs_hiss_db'] - b['tail_low_vs_hiss_db']:>+8.1f} "
                f"{r['early_centroid_hz'] - b['early_centroid_hz']:>+9.0f} "
                f"{r['tail_centroid_hz'] - b['tail_centroid_hz']:>+9.0f} "
                f"{r['t_peak_ms'] - b['t_peak_ms']:>+7.1f}"
            )

    if args.plot is not None:
        plot_comparison(args.wav_dir, args.baseline, args.plot)

    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"before": before_rows, "after": after_rows}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
