#!/usr/bin/env python3
"""Render the Spec 0168 Major Target Destruction demo video (oil refinery, ammo depot & fuel train).

Captures 3 deterministic showcase chapters using Godot Movie Maker under isolated
``XDG_DATA_HOME`` and ``/tmp/iron-skies-gpu.lock``:
  1. Oil Refinery & Ammo Depot Strike — Changing Distance Pullback (230 m -> 12.5 km)
  2. Fuel & Munitions Train Interdiction — Derailment, Tank-Car BLEVEs & Wind-Carried Plume
  3. Long-Range Reconnaissance View (21.5 km) — Smoke Cloud Developing & Drifting in Wind

Transcodes to H.264/AAC MP4 (via ``ffmpeg`` if installed, or native GStreamer ``x264enc`` +
``avenc_aac`` + ``mp4mux``), generates <= 1200 px wide 4x2 contact sheets and key still frames
for visual inspection, and stitches all 3 chapters with smooth fades into:
  ``build/youtube-clips/major-target-destruction-demo.mp4``

Usage:
    python3 tools/render_major_target_demo.py --calibration
    python3 tools/render_major_target_demo.py --only 1,3 --calibration
    python3 tools/render_major_target_demo.py
"""
from __future__ import annotations

import argparse
import io
import os
import shutil
import struct
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "build" / "youtube-clips" / "major-target-destruction"
FINAL_MP4 = ROOT / "build" / "youtube-clips" / "major-target-destruction-demo.mp4"
PROFILE_DIR = ROOT / "build" / "tool-profiles" / "major_target_demo"


@dataclass(frozen=True)
class DemoChapter:
    index: int
    slug: str
    caption: str
    seconds: int
    extra_args: tuple[str, ...]
    key_stills: tuple[float, ...]


CHAPTERS: tuple[DemoChapter, ...] = (
    DemoChapter(
        index=1,
        slug="01-refinery-ammo-pullback",
        caption="OIL REFINERY & AMMO DEPOT — EXPLOSION, FIRE & DEVELOPING SMOKE (230 m to 11.5 km)",
        seconds=28,
        extra_args=(
            "--theatre", "europe-1944",
            "--aircraft", "lancaster-b1",
            "--weather", "calm",
            "--bandits", "0",
            "--wingmen", "0",
            "--spawn-east", "-5080",
            "--spawn-north", "-6020",
            "--altitude-agl", "420",
            "--heading", "0",
            "--sun-elevation", "21",
            "--camera", "chase",
            "--living-world-showcase", "major-target-pullback",
        ),
        key_stills=(2.2, 5.8, 15.0, 26.5),
    ),
    DemoChapter(
        index=2,
        slug="02-fuel-train-bleve",
        caption="FUEL & MUNITIONS TRAIN — DERAILMENT, TANK-CAR BLEVES & WIND-DRIFTED PLUME",
        seconds=24,
        extra_args=(
            "--theatre", "europe-1944",
            "--aircraft", "mosquito-fb6",
            "--weather", "calm",
            "--bandits", "0",
            "--wingmen", "0",
            "--spawn-east", "-4200",
            "--spawn-north", "2500",
            "--altitude-agl", "360",
            "--heading", "0",
            "--sun-elevation", "22",
            "--camera", "chase",
            "--living-world-showcase", "fuel-train-destruction",
        ),
        key_stills=(2.2, 5.2, 14.0, 22.5),
    ),
    DemoChapter(
        index=3,
        slug="03-long-range-20km-developing",
        caption="LONG-RANGE VIEW (20 km) — SMOKE CLOUD DEVELOPING & BLOWING WITH WIND",
        seconds=36,
        extra_args=(
            "--theatre", "europe-1944",
            "--aircraft", "p51d-25",
            "--weather", "calm",
            "--bandits", "0",
            "--wingmen", "0",
            "--spawn-east", "-5080",
            "--spawn-north", "-15300",
            "--altitude-agl", "220",
            "--heading", "90",
            "--sun-elevation", "21",
            "--camera", "chase",
            "--living-world-showcase", "major-target-long-range",
        ),
        key_stills=(2.0, 12.0, 24.0, 35.0),
    ),
)


@dataclass
class AviIndex:
    width: int
    height: int
    fps: int
    audio_rate: int
    audio_channels: int
    audio_bits: int
    video_chunks: list[tuple[int, int]]
    audio_chunks: list[tuple[int, int]]


def parse_only(raw: str | None) -> set[int] | None:
    if not raw:
        return None
    picked: set[int] = set()
    for part in raw.split(","):
        p = part.strip()
        if not p:
            continue
        if "-" in p:
            lo, hi = p.split("-", 1)
            picked.update(range(int(lo), int(hi) + 1))
        else:
            picked.add(int(p))
    return picked


def scan_avi_chunks(avi_path: Path, default_fps: int) -> AviIndex:
    """Scan RIFF/OpenDML AVI container for video (00dc/00db) & audio (01wb) chunk offsets."""
    size = avi_path.stat().st_size
    width, height, fps = 0, 0, default_fps
    audio_rate, audio_channels, audio_bits = 48000, 2, 16
    video_chunks: list[tuple[int, int]] = []
    audio_chunks: list[tuple[int, int]] = []

    with avi_path.open("rb") as f:
        def walk(end_pos: int, stream_type: bytes = b"") -> None:
            nonlocal width, height, fps, audio_rate, audio_channels, audio_bits
            cur_stream = stream_type
            while f.tell() + 8 <= end_pos:
                hdr = f.read(8)
                if len(hdr) < 8:
                    break
                fourcc, chunk_size = struct.unpack("<4sI", hdr)
                data_pos = f.tell()
                padded_end = data_pos + chunk_size + (chunk_size & 1)
                if fourcc in (b"RIFF", b"LIST"):
                    form = f.read(4)
                    if len(form) < 4:
                        break
                    child_end = min(data_pos + chunk_size, end_pos)
                    walk(child_end, cur_stream)
                    f.seek(min(padded_end, size))
                elif fourcc == b"avih" and chunk_size >= 40:
                    avih = f.read(40)
                    us_per_frame = struct.unpack_from("<I", avih, 0)[0]
                    w, h = struct.unpack_from("<II", avih, 32)
                    if w > 0 and h > 0:
                        width, height = w, h
                    if us_per_frame > 0:
                        fps = max(1, round(1_000_000.0 / us_per_frame))
                    f.seek(min(padded_end, size))
                elif fourcc == b"strh" and chunk_size >= 8:
                    cur_stream = f.read(4)
                    f.seek(min(padded_end, size))
                elif fourcc == b"strf":
                    if cur_stream == b"auds" and chunk_size >= 16:
                        fmt = f.read(16)
                        _, ch, rate, _, _, bits = struct.unpack("<HHIIHH", fmt)
                        if rate > 0 and ch > 0 and bits > 0:
                            audio_channels, audio_rate, audio_bits = ch, rate, bits
                    f.seek(min(padded_end, size))
                elif fourcc in (b"00dc", b"00db") and chunk_size > 0:
                    video_chunks.append((data_pos, chunk_size))
                    f.seek(min(padded_end, size))
                elif fourcc == b"01wb" and chunk_size > 0:
                    audio_chunks.append((data_pos, chunk_size))
                    f.seek(min(padded_end, size))
                else:
                    f.seek(min(padded_end, size))

        walk(size)

    return AviIndex(width, height, fps, audio_rate, audio_channels, audio_bits, video_chunks, audio_chunks)


def read_avi_frame(f, offset: int, length: int) -> Image.Image:
    f.seek(offset)
    data = f.read(length)
    return Image.open(io.BytesIO(data)).convert("RGB")


def load_font(size: int) -> ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def apply_frame_fx(
    jpeg_bytes: bytes,
    fade_gain: float,
    caption: str | None,
    caption_alpha: float,
) -> bytes:
    if fade_gain >= 0.999 and (not caption or caption_alpha <= 0.01):
        return jpeg_bytes

    img = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB")
    if fade_gain < 0.999:
        img = ImageEnhance.Brightness(img).enhance(max(0.0, fade_gain))

    if caption and caption_alpha > 0.01:
        w, h = img.size
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        font_sz = max(16, int(h * 0.025))
        font = load_font(font_sz)
        bbox = draw.textbbox((0, 0), caption, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad_x, pad_y = int(font_sz * 0.75), int(font_sz * 0.42)
        bar_w = tw + pad_x * 2
        bar_h = th + pad_y * 2
        x0 = max(16, (w - bar_w) // 2)
        y0 = h - bar_h - max(20, int(h * 0.04))
        bg_a = int(165 * caption_alpha)
        fg_a = int(245 * caption_alpha)
        draw.rounded_rectangle(
            [x0, y0, x0 + bar_w, y0 + bar_h],
            radius=6,
            fill=(12, 14, 18, bg_a),
            outline=(220, 170, 95, int(130 * caption_alpha)),
            width=1,
        )
        draw.text((x0 + pad_x, y0 + pad_y - bbox[1]), caption, font=font, fill=(248, 245, 238, fg_a))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=93)
    return buf.getvalue()


def scale_pcm16_gain(pcm: bytes, gain: float) -> bytes:
    if gain >= 0.999 or not pcm:
        return pcm
    if gain <= 0.001:
        return b"\x00" * len(pcm)
    import array
    samples = array.array("h")
    samples.frombytes(pcm)
    for i in range(len(samples)):
        samples[i] = max(-32768, min(32767, int(samples[i] * gain)))
    return samples.tobytes()


def make_contact_sheet_from_avi(avi_path: Path, idx: AviIndex, out_jpg: Path) -> None:
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    n = len(idx.video_chunks)
    if n == 0:
        return
    tile_w, tile_h = 296, 166
    cols, rows = 4, 2
    pad = 4
    sheet = Image.new("RGB", (cols * (tile_w + pad) + pad, rows * (tile_h + pad) + pad), (0, 0, 0))
    font = load_font(14)
    with avi_path.open("rb") as f:
        for slot in range(cols * rows):
            fi = min(n - 1, int(round((slot + 0.5) * n / (cols * rows))))
            off, length = idx.video_chunks[fi]
            frame = read_avi_frame(f, off, length).resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            draw = ImageDraw.Draw(frame)
            ts = f"t={fi / max(1, idx.fps):.1f}s"
            draw.rectangle([4, 4, 72, 23], fill=(0, 0, 0))
            draw.text((8, 6), ts, font=font, fill=(255, 235, 175))
            c = slot % cols
            r = slot // cols
            sheet.paste(frame, (pad + c * (tile_w + pad), pad + r * (tile_h + pad)))
    sheet.save(out_jpg, format="JPEG", quality=88)


def extract_key_stills_from_avi(
    avi_path: Path, idx: AviIndex, out_dir: Path, slug: str, times: tuple[float, ...]
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    n = len(idx.video_chunks)
    if n == 0:
        return
    with avi_path.open("rb") as f:
        for i, t in enumerate(times, start=1):
            fi = max(0, min(n - 1, int(round(t * idx.fps))))
            off, length = idx.video_chunks[fi]
            img = read_avi_frame(f, off, length)
            if img.width > 1200:
                new_h = int(round(img.height * 1200 / img.width))
                img = img.resize((1200, new_h), Image.Resampling.LANCZOS)
            img.save(out_dir / f"{slug}-still-{i}-t{t:.1f}s.jpg", format="JPEG", quality=90)


def encode_avi_segments_to_mp4_gst(
    segments: list[tuple[DemoChapter, Path, AviIndex]],
    out_mp4: Path,
    quantizer: int,
    with_captions: bool,
    target_size: tuple[int, int] | None = None,
) -> None:
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    first = segments[0][2]
    fps = first.fps
    has_audio = all(len(seg[2].audio_chunks) > 0 for seg in segments)
    a_rate = first.audio_rate
    a_ch = first.audio_channels

    v_caps = f"image/jpeg,framerate={fps}/1,width={first.width},height={first.height}"
    scale_stage = ""
    if target_size is not None and (first.width, first.height) != target_size:
        scale_stage = f"videoscale method=lanczos ! video/x-raw,width={target_size[0]},height={target_size[1]} ! "
    if has_audio:
        a_caps = f"audio/x-raw,format=S16LE,layout=interleaved,rate={a_rate},channels={a_ch}"
        desc = (
            f"appsrc name=vsrc format=time is-live=false caps={v_caps} ! "
            f"jpegdec ! {scale_stage}videoconvert ! video/x-raw,format=I420 ! "
            f"x264enc pass=qual quantizer={quantizer} speed-preset=medium ! h264parse ! queue ! mux.video_0 "
            f"appsrc name=asrc format=time is-live=false caps={a_caps} ! "
            f"audioconvert ! audioresample ! avenc_aac bitrate=192000 ! aacparse ! queue ! mux.audio_0 "
            f"mp4mux name=mux faststart=true ! filesink location={out_mp4}"
        )
    else:
        desc = (
            f"appsrc name=vsrc format=time is-live=false caps={v_caps} ! "
            f"jpegdec ! {scale_stage}videoconvert ! video/x-raw,format=I420 ! "
            f"x264enc pass=qual quantizer={quantizer} speed-preset=medium ! h264parse ! "
            f"mp4mux faststart=true ! filesink location={out_mp4}"
        )

    pipeline = Gst.parse_launch(desc)
    vsrc = pipeline.get_by_name("vsrc")
    asrc = pipeline.get_by_name("asrc") if has_audio else None
    bus = pipeline.get_bus()

    ret = pipeline.set_state(Gst.State.PLAYING)
    if ret == Gst.StateChangeReturn.FAILURE:
        raise RuntimeError(f"GStreamer pipeline failed to enter PLAYING state: {desc}")

    frame_dur_ns = Gst.SECOND // max(1, fps)
    bytes_per_sec = a_rate * a_ch * 2
    v_pts_ns = 0
    a_pts_ns = 0
    fade_frames = max(1, int(round(fps * 0.55)))

    try:
        for ch, avi_path, idx in segments:
            n_frames = len(idx.video_chunks)
            n_audio = len(idx.audio_chunks)
            with avi_path.open("rb") as f:
                a_cursor = 0
                for fi, (off, length) in enumerate(idx.video_chunks):
                    f.seek(off)
                    raw_jpg = f.read(length)

                    fade_in = min(1.0, fi / fade_frames)
                    fade_out = min(1.0, (n_frames - 1 - fi) / fade_frames)
                    fade_gain = min(fade_in, fade_out)

                    t_sec = fi / max(1, fps)
                    cap_alpha = 0.0
                    if with_captions and t_sec < 6.2:
                        cap_alpha = min(1.0, t_sec / 0.6) * min(1.0, max(0.0, (6.2 - t_sec) / 0.7))

                    jpg = apply_frame_fx(raw_jpg, fade_gain, ch.caption if with_captions else None, cap_alpha)
                    vbuf = Gst.Buffer.new_wrapped(jpg)
                    vbuf.pts = v_pts_ns
                    vbuf.dts = v_pts_ns
                    vbuf.duration = frame_dur_ns
                    v_pts_ns += frame_dur_ns
                    if vsrc.emit("push-buffer", vbuf) != Gst.FlowReturn.OK:
                        raise RuntimeError("GStreamer vsrc push-buffer failed")

                    if has_audio and asrc is not None and n_audio > 0:
                        target_a = min(n_audio, int(((fi + 1) * n_audio) // n_frames))
                        while a_cursor < target_a:
                            a_off, a_len = idx.audio_chunks[a_cursor]
                            f.seek(a_off)
                            pcm = f.read(a_len)
                            pcm = scale_pcm16_gain(pcm, fade_gain)
                            abuf = Gst.Buffer.new_wrapped(pcm)
                            dur_ns = int(len(pcm) * Gst.SECOND // max(1, bytes_per_sec))
                            abuf.pts = a_pts_ns
                            abuf.duration = dur_ns
                            a_pts_ns += dur_ns
                            if asrc.emit("push-buffer", abuf) != Gst.FlowReturn.OK:
                                raise RuntimeError("GStreamer asrc push-buffer failed")
                            a_cursor += 1

        vsrc.emit("end-of-stream")
        if asrc is not None:
            asrc.emit("end-of-stream")

        msg = bus.timed_pop_filtered(
            Gst.CLOCK_TIME_NONE,
            Gst.MessageType.EOS | Gst.MessageType.ERROR,
        )
        if msg is not None and msg.type == Gst.MessageType.ERROR:
            err, dbg = msg.parse_error()
            raise RuntimeError(f"GStreamer encode error: {err} ({dbg})")
    finally:
        pipeline.set_state(Gst.State.NULL)


def record_chapter_avi(ch: DemoChapter, raw_avi: Path, resolution: str, fps: int) -> None:
    raw_avi.parent.mkdir(parents=True, exist_ok=True)
    if raw_avi.exists():
        raw_avi.unlink()

    frames = ch.seconds * fps
    timeout_s = ch.seconds * 12 + 240
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.setdefault("XDG_DATA_HOME", str(PROFILE_DIR))

    stray_rock = ROOT / "game" / "assets" / "terrain" / "rock" / "rock"
    if stray_rock.exists():
        stray_rock.unlink()

    cmd = [
        "flock", "--no-fork", "-w", "300", "/tmp/iron-skies-gpu.lock",
        "timeout", str(timeout_s),
        "godot", "--path", "game",
        "--windowed",
        "--resolution", resolution,
        "--fixed-fps", str(fps),
        "--write-movie", str(raw_avi),
        "--quit-after", str(frames),
        "scenes/Main.tscn",
        "--",
        "--no-fullscreen", "--no-hud", "--lock-cockpit-look",
        "--air-start", "--autopilot",
        *ch.extra_args,
    ]
    subprocess.run(cmd, cwd=ROOT, env=env, check=True)
    if not raw_avi.exists() or raw_avi.stat().st_size == 0:
        raise RuntimeError(f"Godot did not produce movie file: {raw_avi}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration", action="store_true", help="Fast 1280x720@30fps inspection render")
    parser.add_argument("--resolution", default="1920x1080")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--crf", type=int, default=18)
    parser.add_argument("--only", default="", help="Comma list / range of chapters (e.g. 1,3)")
    parser.add_argument("--skip-stitch", action="store_true")
    parser.add_argument("--keep-raw", action="store_true")
    args = parser.parse_args()

    res = "1280x720" if args.calibration else args.resolution
    tw, th = (int(x) for x in res.split("x", 1))
    fps = 30 if args.calibration else args.fps
    crf = 22 if args.calibration else args.crf
    selected = parse_only(args.only)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    segments: list[tuple[DemoChapter, Path, AviIndex]] = []

    try:
        for ch in CHAPTERS:
            if selected is not None and ch.index not in selected:
                continue
            suffix = "-cal" if args.calibration else ""
            raw_avi = OUT_DIR / f"{ch.slug}{suffix}.raw.avi"
            mp4 = OUT_DIR / f"{ch.slug}{suffix}.mp4"
            sheet = OUT_DIR / "sheets" / f"{ch.slug}{suffix}-sheet.jpg"
            stills_dir = OUT_DIR / "stills"

            print(f"\n=== [{ch.index}/{len(CHAPTERS)}] {ch.caption} ({res}@{fps}, {ch.seconds}s) ===", flush=True)
            record_chapter_avi(ch, raw_avi, res, fps)
            idx = scan_avi_chunks(raw_avi, fps)
            print(
                f"[major-target-demo] captured {raw_avi.name}: {idx.width}x{idx.height}@{idx.fps} "
                f"frames={len(idx.video_chunks)} audio_chunks={len(idx.audio_chunks)}",
                flush=True,
            )
            make_contact_sheet_from_avi(raw_avi, idx, sheet)
            extract_key_stills_from_avi(raw_avi, idx, stills_dir, f"{ch.slug}{suffix}", ch.key_stills)
            encode_avi_segments_to_mp4_gst(
                [(ch, raw_avi, idx)], mp4, quantizer=crf, with_captions=True, target_size=(tw, th)
            )
            mb = mp4.stat().st_size / (1024.0 * 1024.0)
            print(f"[major-target-demo] wrote {mp4.name} ({mb:.1f} MB)", flush=True)
            segments.append((ch, raw_avi, idx))

        if not args.skip_stitch and len(segments) == len(CHAPTERS):
            out_mp4 = OUT_DIR / "major-target-destruction-demo-cal.mp4" if args.calibration else FINAL_MP4
            print(f"\n=== Stitching combined demo video -> {out_mp4} ===", flush=True)
            encode_avi_segments_to_mp4_gst(
                segments, out_mp4, quantizer=crf, with_captions=True, target_size=(tw, th)
            )
            mb = out_mp4.stat().st_size / (1024.0 * 1024.0)
            total_frames = sum(len(s[2].video_chunks) for s in segments)
            total_sec = total_frames / max(1, fps)
            print(
                f"[major-target-demo] COMBINED {out_mp4}: {segments[0][2].width}x{segments[0][2].height}@{fps} "
                f"{total_sec:.1f}s ({mb:.1f} MB)",
                flush=True,
            )
    finally:
        if not args.keep_raw:
            for _, raw_avi, _ in segments:
                if raw_avi.exists():
                    raw_avi.unlink()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
