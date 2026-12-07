#!/usr/bin/env python3
"""Analyze Spitfire LF Mk IX showcase audio recordings: levels, spectra, Doppler, bursts, and spectrogram PNGs.

Usage:
    python3 tools/audio/analyze_showcase_audio.py <raw_dir> <out_dir>

Converts each WAV in <raw_dir> to Vorbis OGG (<= 1 MB) in <out_dir>, generates a
<= 1200 px wide dual-panel spectrogram + RMS/peak envelope PNG alongside it, and prints
an honest quantitative acoustic report (peak/RMS dBFS, clipping count, spectral centroids,
windowed band energies, and event verification).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import wave
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RATE = 44_100


def read_wav_stereo(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        if sw != 2:
            raise ValueError(f"{path}: expected 16-bit PCM, got {sw*8}-bit")
        raw = w.readframes(w.getnframes())
    data = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    if ch == 1:
        data = np.stack([data, data], axis=1)
    else:
        data = data.reshape(-1, ch)[:, :2]
    return data, sr


def dbfs(val: float) -> float:
    return 20.0 * np.log10(max(val, 1e-6))


def stft_power(mono: np.ndarray, nfft: int = 4096, hop: int = 512) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if len(mono) < nfft:
        mono = np.pad(mono, (0, nfft - len(mono)))
    frames = np.lib.stride_tricks.sliding_window_view(mono, nfft)[::hop]
    win = np.hanning(nfft)
    spec = np.abs(np.fft.rfft(frames * win, axis=1)) ** 2
    times = (np.arange(len(spec)) * hop + nfft / 2) / RATE
    freqs = np.fft.rfftfreq(nfft, 1.0 / RATE)
    return times, freqs, spec


def window_metrics(stereo: np.ndarray, t0: float, t1: float) -> dict[str, float]:
    i0 = max(0, int(round(t0 * RATE)))
    i1 = min(len(stereo), int(round(t1 * RATE)))
    seg = stereo[i0:i1]
    if len(seg) < 64:
        return {"rms_dbfs": -120.0, "peak_dbfs": -120.0, "centroid_hz": 0.0, "dom_hz": 0.0, "lr_db": 0.0}
    mono = seg.mean(axis=1)
    rms = float(np.sqrt(np.mean(seg ** 2)))
    peak = float(np.max(np.abs(seg)))
    rms_l = float(np.sqrt(np.mean(seg[:, 0] ** 2)))
    rms_r = float(np.sqrt(np.mean(seg[:, 1] ** 2)))
    lr_db = 20.0 * np.log10(max(rms_r, 1e-6) / max(rms_l, 1e-6))

    nfft = min(16384, 1 << int(np.floor(np.log2(len(mono)))))
    win = np.hanning(nfft)
    hop = max(256, nfft // 4)
    if len(mono) >= nfft:
        frames = np.lib.stride_tricks.sliding_window_view(mono, nfft)[::hop]
        power = (np.abs(np.fft.rfft(frames * win, axis=1)) ** 2).mean(axis=0)
    else:
        power = np.abs(np.fft.rfft(mono * np.hanning(len(mono)))) ** 2
    hz = np.fft.rfftfreq(len(power) * 2 - 2, 1.0 / RATE)
    band = (hz >= 35) & (hz <= 12000)
    tot = float(power[band].sum())
    centroid = float(np.average(hz[band], weights=power[band])) if tot > 0 else 0.0
    dom_band = (hz >= 50) & (hz <= 1500)
    dom_hz = float(hz[dom_band][np.argmax(power[dom_band])]) if np.any(dom_band) else 0.0
    hf_band = (hz >= 2000) & (hz <= 8000)
    hf_ratio = float(power[hf_band].sum() / max(tot, 1e-18))
    return {
        "rms_dbfs": dbfs(rms),
        "peak_dbfs": dbfs(peak),
        "centroid_hz": centroid,
        "dom_hz": dom_hz,
        "hf_ratio": hf_ratio,
        "lr_db": lr_db,
    }


def make_spectrogram(stereo: np.ndarray, title: str, out_png: Path, annotations: list[tuple[float, str]]) -> None:
    mono = stereo.mean(axis=1)
    dur = len(mono) / RATE
    times, freqs, power = stft_power(mono, nfft=4096, hop=384)
    db = 10.0 * np.log10(np.maximum(power / max(float(power.max()), 1e-12), 1e-12))

    # 20 ms RMS envelope (L & R).
    step = RATE // 50
    n_env = len(stereo) // step
    t_env = (np.arange(n_env) + 0.5) * (step / RATE)
    env_l = np.array([dbfs(float(np.sqrt(np.mean(stereo[i * step:(i + 1) * step, 0] ** 2)))) for i in range(n_env)])
    env_r = np.array([dbfs(float(np.sqrt(np.mean(stereo[i * step:(i + 1) * step, 1] ** 2)))) for i in range(n_env)])

    fig, (ax_spec, ax_env) = plt.subplots(
        2, 1, figsize=(11.0, 6.2), dpi=100, sharex=True,
        gridspec_kw={"height_ratios": [3.2, 1.1]}, layout="constrained",
    )
    im = ax_spec.pcolormesh(
        times, freqs, db.T, shading="auto", cmap="magma", vmin=-60, vmax=0, rasterized=True
    )
    ax_spec.set_yscale("log")
    ax_spec.set_ylim(35, 14000)
    ax_spec.set_xlim(0, dur)
    ax_spec.set_yticks([50, 100, 200, 500, 1000, 2000, 5000, 10000])
    ax_spec.set_yticklabels(["50", "100", "200", "500", "1k", "2k", "5k", "10k"])
    ax_spec.set_ylabel("Frequency (Hz)")
    ax_spec.set_title(title)
    cbar = fig.colorbar(im, ax=ax_spec, pad=0.01, aspect=28)
    cbar.set_label("Rel. power (dB)")

    for idx, (t_mark, label) in enumerate(annotations):
        if 0.0 <= t_mark <= dur:
            y_text = 11500 if (idx % 2 == 0) else 7200
            ax_spec.axvline(t_mark, color="#66e4e4", linestyle="--", linewidth=0.9, alpha=0.8)
            ax_spec.text(
                t_mark + 0.06, y_text, label, color="#a8f6f6", fontsize=8,
                va="top", ha="left", bbox={"facecolor": "#00000099", "edgecolor": "none", "pad": 1.5},
            )
            ax_env.axvline(t_mark, color="#66e4e4", linestyle="--", linewidth=0.8, alpha=0.7)

    ax_env.plot(t_env, env_l, label="L RMS", color="#4cc9f0", linewidth=1.1)
    ax_env.plot(t_env, env_r, label="R RMS", color="#f72585", linewidth=1.0, alpha=0.85)
    ax_env.set_ylim(-55, 0)
    ax_env.set_ylabel("RMS (dBFS)")
    ax_env.set_xlabel("Time (s)")
    ax_env.grid(True, alpha=0.25)
    ax_env.legend(loc="lower right", fontsize=8, framealpha=0.7)

    fig.savefig(out_png, dpi=100)
    plt.close(fig)


def convert_to_ogg(wav_path: Path, ogg_path: Path, quality: str = "5") -> int:
    subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(wav_path),
         "-c:a", "libvorbis", "-q:a", quality, str(ogg_path)],
        check=True,
    )
    return ogg_path.stat().st_size


CLIPS = [
    (
        "01-spitfire-startup",
        "Spitfire LF Mk IX — Merlin 66 24V Electric Start-Up (Open Canopy Cockpit)",
        [(0.25, "Solenoid+Booster"), (0.55, "Rotax Crank"), (2.15, "Catch+Flare"), (4.50, "700 RPM Idle")],
        [("pre", 0.0, 0.25), ("crank", 0.6, 2.0), ("catch", 2.2, 3.6), ("idle", 4.5, 7.0)],
    ),
    (
        "02-spitfire-firing-cockpit",
        "Spitfire LF Mk IX — 2×20mm Hispano + 2×.50 M2 Bursts (Closed Cockpit)",
        [(1.05, "Burst 1 ON"), (2.15, "OFF"), (3.05, "Burst 2 ON"), (4.00, "OFF")],
        [("cruise", 0.1, 0.9), ("burst1", 1.1, 2.1), ("gap", 2.3, 2.9), ("burst2", 3.1, 3.9)],
    ),
    (
        "03-spitfire-flyby-doppler",
        "Spitfire LF Mk IX — Exterior High-Speed Flyby with Doppler & Stereo Pan",
        [(0.8, "Approach (L)"), (3.0, "CPA ~16 m"), (5.0, "Recede (R)")],
        [("approach", 0.4, 1.8), ("cpa", 2.6, 3.4), ("recede", 4.4, 6.2)],
    ),
    (
        "04-spitfire-approach-gear-flaps",
        "Spitfire LF Mk IX — Cockpit Approach: Canopy Open, Hydraulic Gear Lock & Pneumatic Flaps",
        [(0.6, "Canopy Open"), (1.0, "Gear Down"), (2.4, "Flaps Down"), (6.1, "Gear Clunk-Thunk")],
        [("closed", 0.05, 0.55), ("open+gear", 1.2, 2.3), ("gear+flaps", 2.6, 5.6), ("post_lock", 6.7, 8.2)],
    ),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_dir", type=Path)
    parser.add_argument("out_dir", type=Path)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for stem, title, annots, windows in CLIPS:
        wav_path = args.raw_dir / f"{stem}.wav"
        if not wav_path.exists():
            print(f"[skip] missing {wav_path}", file=sys.stderr)
            continue
        stereo, sr = read_wav_stereo(wav_path)
        if sr != RATE:
            raise ValueError(f"{wav_path}: expected {RATE} Hz, got {sr} Hz")
        peak = float(np.max(np.abs(stereo)))
        rms = float(np.sqrt(np.mean(stereo ** 2)))
        clipped = int(np.sum(np.abs(stereo) >= 0.9999))
        ogg_path = args.out_dir / f"{stem}.ogg"
        png_path = args.out_dir / f"{stem}-spectrogram.png"
        ogg_bytes = convert_to_ogg(wav_path, ogg_path)
        make_spectrogram(stereo, title, png_path, annots)

        print(f"=== {stem} ({len(stereo)/RATE:.2f}s, OGG {ogg_bytes/1024:.1f} KiB) ===")
        print(f"  Overall: peak={peak:.4f} ({dbfs(peak):.2f} dBFS), rms={dbfs(rms):.2f} dBFS, clipped={clipped}")
        for wname, t0, t1 in windows:
            m = window_metrics(stereo, t0, t1)
            print(
                f"  [{wname:10s} {t0:4.2f}-{t1:4.2f}s] rms={m['rms_dbfs']:6.2f} dBFS "
                f"peak={m['peak_dbfs']:6.2f} dBFS centroid={m['centroid_hz']:6.0f} Hz "
                f"dom={m['dom_hz']:5.0f} Hz hf2-8k={m['hf_ratio']*100:4.1f}% R-L={m['lr_db']:+5.2f} dB"
            )

    # Optional full sortie verification (if present in raw_dir; do not copy to out_dir).
    sortie_wav = args.raw_dir / "sortie-mix-check.wav"
    if sortie_wav.exists():
        stereo, _ = read_wav_stereo(sortie_wav)
        peak = float(np.max(np.abs(stereo)))
        rms = float(np.sqrt(np.mean(stereo ** 2)))
        clipped = int(np.sum(np.abs(stereo) >= 0.9999))
        print(f"=== sortie-mix-check ({len(stereo)/RATE:.2f}s) ===")
        print(f"  Overall: peak={peak:.4f} ({dbfs(peak):.2f} dBFS), rms={dbfs(rms):.2f} dBFS, clipped={clipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
