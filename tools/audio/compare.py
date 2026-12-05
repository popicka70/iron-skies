#!/usr/bin/env python3
"""Render matched operating points and compare local, openly licensed recordings."""

import argparse
from dataclasses import dataclass
from pathlib import Path
import subprocess
import urllib.request
import wave

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


@dataclass(frozen=True)
class Reference:
    key: str
    title: str
    url: str
    aircraft: str
    start: float
    rpm: int
    load: float
    speed: int
    altitude: int
    anchors: tuple[tuple[str, float], ...]


COMMONS = "https://upload.wikimedia.org/wikipedia/commons/"
REFS = (
    Reference("spitfires", "Merlin / Spitfire IXe",
              "https://cdn.freesound.org/previews/142/142901_2579915-hq.mp3",
              "spitfire-mk9", 20.5, 2850, 0.69, 85, 250,
              (("prop", 90.6), ("fire", 285.0), ("blower", 4400.4))),
    Reference("hahnweide", "DB 605A / Bf 109 G-4",
              COMMONS + "3/37/Hahnweide_Vintage_Air_Show_2011_-_Messerschmitt_Bf-109.ogv",
              "bf109-g6", 49, 2760, 0.75, 85, 100,
              (("prop", 81.8), ("fire", 276.0), ("blower", 3907.0))),
    Reference("bmw801", "BMW 801 / Fw 190 A-5",
              COMMONS + "e/ee/Messerschmitt_BF_109_E-3_(Emil)_and_Focke_Wulf_190_A-5_make_a_fly-by_at_Paine_Field_USA_Aug_2011_with_sound.ogv",
              "fw190-a8", 22, 2175, 0.46, 0, 0,
              (("prop", 58.7), ("fire", 253.8), ("blower", 2573.0))),
    Reference("r2800", "R-2800 / P-47D",
              COMMONS + "c/c8/Republic_Aviation_-_P-47D_Thunderbolt_start-up_and_fly-by_at_Paine_Field_USA_Aug_2011_with_sound.ogv",
              "p47d-25", 37, 2500, 0.8, 60, 0,
              (("prop", 83.3), ("fire", 375.0), ("blower", 4750.0))),
    Reference("r2600", "R-2600 / B-25J",
              COMMONS + "d/d8/B-25_Mitchell_Bomber_start-up_and_fly-by_at_Paine_Field_USA_Sept_2011_with_sound.ogv",
              "b25j", 38, 2650, 0.73, 60, 0,
              (("prop", 74.5), ("fire", 309.2), ("blower", 4365.4))),
    Reference("jet", "Me 262 replica / GE jet (proxy)",
              COMMONS + "d/d8/ILA_2014_-_Messerschmitt_Me-262_Flying_Display.ogv",
              "me262-a1a", 27, 8000, 0.82, 85, 0, ()),
)
RATE = 44_100
DURATION = 4
FFT = 16384


def wav(path, start):
    with wave.open(str(path)) as stream:
        if stream.getframerate() != RATE or stream.getsampwidth() != 2:
            raise ValueError(f"{path}: expected 44.1 kHz PCM16")
        stream.setpos(round(start * RATE))
        raw = stream.readframes(DURATION * RATE)
        data = np.frombuffer(raw, "<i2").reshape(-1, stream.getnchannels()).mean(axis=1)
        if len(data) != DURATION * RATE:
            raise ValueError(f"{path}: incomplete analysis window")
        return data / 32768


def stft(data, length, hop):
    frames = np.lib.stride_tricks.sliding_window_view(data, length)[::hop]
    return abs(np.fft.rfft(frames * np.hanning(length), axis=1)) ** 2


def spectrum(data):
    return np.fft.rfftfreq(FFT, 1 / RATE), stft(data, FFT, FFT // 4).mean(axis=0)


def centroid(hz, power):
    band = (hz >= 35) & (hz <= 12_000)
    return np.average(hz[band], weights=power[band])


def distance(hz, ref, synth, maximum):
    bins = np.append(35 * np.exp2(np.arange(0, np.ceil(6 * np.log2(maximum / 35))) / 6), maximum)
    histograms = [np.histogram(hz, bins, weights=x)[0] for x in (ref, synth)]
    a, b = (np.sqrt(x / x.sum()) for x in histograms)
    return np.linalg.norm(a - b) / np.sqrt(2)


def envelope(data):
    # 5 ms RMS envelope, with a 35 Hz zero-phase high-pass to remove mic rumble.
    bins = np.fft.rfftfreq(len(data), 1 / RATE)
    filtered = np.fft.irfft(np.fft.rfft(data) * (bins >= 35), len(data))
    width = RATE // 200
    rms = np.sqrt(np.mean(filtered[:len(data) // width * width].reshape(-1, width) ** 2, axis=1))
    hz = np.fft.rfftfreq(len(rms), width / RATE)
    mag = abs(np.fft.rfft((rms - rms.mean()) * np.hanning(len(rms))))
    band = (hz >= 2) & (hz <= 45)
    return rms.std() / rms.mean(), hz[band][np.argmax(mag[band])]


def peak(hz, power, expected):
    centers = np.arange(1, len(power) - 1)
    local = centers[(power[centers] > power[centers - 1]) & (power[centers] > power[centers + 1])]
    candidates = local[abs(hz[local] - expected) <= max(5, expected * 0.035)]
    if not len(candidates):
        return "—"
    i = candidates[np.argmax(power[candidates])]
    floor = (abs(hz - hz[i]) >= 8) & (abs(hz - hz[i]) <= max(25, hz[i] * 0.055))
    band = (hz >= 35) & (hz <= 12_000)
    if power[i] < max(8 * np.median(power[floor]), max(power[band]) / 1000):
        return "—"
    return f"{hz[i]:.0f}"


def lines(ref):
    for name, freq in ref.anchors:
        yield name, freq
        if name == "prop":
            yield "2×prop", 2 * freq


def plot(rows, path):
    titles = ("Recording", "Legacy", "0020", "With roar")
    fig, axes = plt.subplots(len(titles), len(rows), figsize=(11.8, 8.7), layout="constrained")
    for i, (ref, clips) in enumerate(rows):
        for j, (title, data) in enumerate(zip(titles, clips, strict=True)):
            size, hop = 8192, 512
            mag = stft(data, size, hop)
            db = 10 * np.log10(np.maximum(mag / mag.max(), 1e-12))
            ax = axes[j][i]
            ax.pcolormesh((np.arange(len(db)) * hop + size / 2) / RATE,
                          np.fft.rfftfreq(size, 1 / RATE), db.T, shading="auto",
                          cmap="magma", vmin=-55, vmax=0, rasterized=True)
            for _, freq in lines(ref):
                ax.axhline(freq, color="#66e4e4", alpha=0.5, linewidth=0.6)
            ax.set(title=ref.title if j == 0 else None, yscale="log",
                   ylim=(35, 12000), xlim=(0, DURATION))
            ax.set_yticks([50, 100, 300, 1000, 3000, 10000], ["50", "100", "300", "1k", "3k", "10k"])
            if i == 0:
                ax.set_ylabel(f"{title}\nHz")
            if j == len(titles) - 1:
                ax.set_xlabel("Seconds into window")
    fig.savefig(path, dpi=92)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path, help="lane scratch dir; WAVs and figures go here")
    parser.add_argument("--fetch", action="store_true", help="download a missing reference")
    parser.add_argument("--refs", type=Path, help="read existing reference WAVs here instead of CACHE/refs")
    parser.add_argument("--tag", default="comparison", help="subdir for this run")
    args = parser.parse_args()
    refs, out = args.refs or args.cache / "refs", args.cache / args.tag
    if args.fetch:
        refs.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    repo = Path(__file__).resolve().parents[2]
    project = repo / "tools/audio/RenderEngine.csproj"
    subprocess.run(["dotnet", "build", "-c", "Release", "--nologo", "-v", "quiet", project], check=True, cwd=repo)
    runner = project.parent / "bin/Release/net10.0/RenderEngine.dll"
    rows = []
    print("reference | 35–1600 Hz distance legacy/0020/roar | 35–12000 Hz distance legacy/0020/roar | "
          "centroid Hz real/legacy/0020/roar | envelope CV@Hz real/legacy/0020/roar | "
          "predicted: measured (real/legacy/0020/roar)")
    for ref in REFS:
        src = refs / f"{ref.key}.wav"
        if not src.exists() and args.fetch:
            raw = refs / f"{ref.key}.media"
            req = urllib.request.Request(ref.url, headers={"User-Agent": "IronSkiesAudioResearch/1.0"})
            with urllib.request.urlopen(req, timeout=90) as response, raw.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
            subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", raw,
                            "-vn", "-ac", "1", "-ar", str(RATE), src], check=True)
        prefix = out / ref.key
        subprocess.run(["dotnet", runner, "tone", ref.aircraft, prefix, str(ref.rpm),
                        str(ref.load), str(ref.speed), str(ref.altitude)], cwd=repo, check=True)
        clips = (wav(src, ref.start), *(wav(out / f"{ref.key}-{mode}.wav", 0)
                                       for mode in ("legacy", "0020", "physical")))
        rows.append((ref, clips))
        hz, actual = spectrum(clips[0])
        powers = [actual, *(spectrum(c)[1] for c in clips[1:])]
        distances = [" / ".join(f"{distance(hz, actual, x, band):.3f}" for x in powers[1:])
                     for band in (1600, 12_000)]
        centroids = " / ".join(f"{centroid(hz, x):.0f}" for x in powers)
        envelopes = " / ".join(f"{cv:.2f}@{f:.1f}" for cv, f in map(envelope, clips))
        peaks = "; ".join(f"{name} {f:.1f}: " + "/".join(peak(hz, x, f) for x in powers)
                          for name, f in lines(ref)) or "different engine; not scored"
        print(" | ".join([ref.key, *distances, centroids, envelopes, peaks]))
    plot(rows[:3], out / "piston-fighters.png")
    plot(rows[3:], out / "radials-and-jet.png")


if __name__ == "__main__":
    main()
