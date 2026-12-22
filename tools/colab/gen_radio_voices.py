#!/usr/bin/env python3
"""Synthesize WW2 VHF radio & ATC voice packs for the 29 locales (Spec 0060).

Parses exact ``RadioMessageId -> localeKey -> slug`` mappings from
``src/IronSkies.FlightModel/Control/RadioCommsModel.cs`` so output clips match
``RadioCommsCatalog.VoiceClipRelativePath`` (``assets/audio/radio/{locale}/{slug}.ogg``).
Runs permissively licensed TTS backends (ADR-0015) on Colab L4, applies an
authentic WW2 VHF bandpass/compression/static ffmpeg chain, and stages packs
under ``build/colab_radio/<locale>/`` (use ``--install`` to copy into ``game/assets/audio/radio/``).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import sys
import tarfile
import tempfile
from typing import Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from colab.colab_runner import (  # noqa: E402
    DEFAULT_MIN_BALANCE,
    REPO_ROOT,
    ColabSession,
    choose_hardware,
    validate_model_license,
)

RADIO_MODEL_CS = REPO_ROOT / "src" / "IronSkies.FlightModel" / "Control" / "RadioCommsModel.cs"
LOCALE_DIR = REPO_ROOT / "game" / "assets" / "locale"

_LOCALE_KEY_RE = re.compile(r'RadioMessageId\.([A-Za-z0-9_]+)\s*=>\s*"([^"]+)"')
_PLACEHOLDER_RE = re.compile(r"\{(\d+)\}")

DEFAULT_SPOKEN_ARGS: dict[str, str] = {
    "0": "Red One",
    "1": "27",
    "2": "two seven zero at eight",
}

VHF_FILTER_CHAIN = (
    "highpass=f=320,lowpass=f=3100,"
    "acompressor=threshold=-20dB:ratio=4:attack=5:release=60,"
    "alimiter=limit=0.92,"
    "loudnorm=I=-16:TP=-1.5:LRA=7"
)


@dataclass(frozen=True)
class VoiceSpec:
    backend: str
    voice: str
    license: str
    model_repo: str


# ADR-0015 allowlisted open-weights TTS catalog (zero NC/ND/GPL/SA voices).
VOICE_CATALOG: dict[str, VoiceSpec] = {
    "en": VoiceSpec("kokoro", "bm_george", "Apache-2.0", "hexgrad/Kokoro-82M"),
    "fr": VoiceSpec("kokoro", "ff_siwis", "Apache-2.0", "hexgrad/Kokoro-82M"),
    "it": VoiceSpec("kokoro", "im_nicola", "Apache-2.0", "hexgrad/Kokoro-82M"),
    "es": VoiceSpec("kokoro", "em_alex", "Apache-2.0", "hexgrad/Kokoro-82M"),
    "pt": VoiceSpec("kokoro", "pm_alex", "Apache-2.0", "hexgrad/Kokoro-82M"),
    "de": VoiceSpec("piper", "de_DE-thorsten-high", "CC0-1.0", "rhasspy/piper-voices"),
    "pl": VoiceSpec("piper", "pl_PL-darkman-medium", "MIT", "rhasspy/piper-voices"),
    "cs": VoiceSpec("piper", "cs_CZ-jirka-medium", "MIT", "rhasspy/piper-voices"),
    "ru": VoiceSpec("piper", "ru_RU-dmitri-medium", "MIT", "rhasspy/piper-voices"),
    "nl": VoiceSpec("piper", "nl_NL-mls-medium", "CC-BY-4.0", "rhasspy/piper-voices"),
    "sv": VoiceSpec("piper", "sv_SE-nst-medium", "CC0-1.0", "rhasspy/piper-voices"),
    "da": VoiceSpec("piper", "da_DK-talesyntese-medium", "MIT", "rhasspy/piper-voices"),
    "fi": VoiceSpec("piper", "fi_FI-harri-medium", "MIT", "rhasspy/piper-voices"),
    "hu": VoiceSpec("piper", "hu_HU-imre-medium", "MIT", "rhasspy/piper-voices"),
    "ro": VoiceSpec("piper", "ro_RO-mihai-medium", "MIT", "rhasspy/piper-voices"),
    "el": VoiceSpec("piper", "el_GR-rapunzelina-medium", "MIT", "rhasspy/piper-voices"),
    "uk": VoiceSpec("piper", "uk_UA-lada-x_low", "MIT", "rhasspy/piper-voices"),
    "sk": VoiceSpec("piper", "sk_SK-lili-medium", "MIT", "rhasspy/piper-voices"),
    "sl": VoiceSpec("piper", "sl_SI-artur-medium", "MIT", "rhasspy/piper-voices"),
    "bg": VoiceSpec("piper", "bg_BG-dimitar-medium", "MIT", "rhasspy/piper-voices"),
    "nb": VoiceSpec("piper", "no_NO-talesyntese-medium", "MIT", "rhasspy/piper-voices"),
    "is": VoiceSpec("piper", "is_IS-bui-medium", "MIT", "rhasspy/piper-voices"),
    "lv": VoiceSpec("piper", "lv_LV-aivars-medium", "MIT", "rhasspy/piper-voices"),
    "lt": VoiceSpec("piper", "lt_LT-matas-medium", "MIT", "rhasspy/piper-voices"),
    "et": VoiceSpec("piper", "et_EE-tont-medium", "MIT", "rhasspy/piper-voices"),
    "hr": VoiceSpec("piper", "hr_HR-ivo-medium", "MIT", "rhasspy/piper-voices"),
    "sr": VoiceSpec("piper", "sr_RS-serbski_institut-medium", "MIT", "rhasspy/piper-voices"),
    "be": VoiceSpec("piper", "ru_RU-dmitri-medium", "MIT", "rhasspy/piper-voices"),
    "sq": VoiceSpec("piper", "it_IT-riccardo-x_low", "MIT", "rhasspy/piper-voices"),
}


def parse_radio_message_keys(cs_path: Path = RADIO_MODEL_CS) -> list[tuple[str, str, str]]:
    """Return ``(enum_name, locale_key, slug)`` tuples from ``RadioCommsModel.cs``."""
    text = cs_path.read_text(encoding="utf-8")
    start = text.index("public static string GetLocaleKey(RadioMessageId id)")
    end = text.index("};", start)
    block = text[start:end]
    out: list[tuple[str, str, str]] = []
    for enum_name, locale_key in _LOCALE_KEY_RE.findall(block):
        out.append((enum_name, locale_key, locale_key.replace(".", "_")))
    return out


def render_spoken_text(template: str) -> str:
    return _PLACEHOLDER_RE.sub(lambda m: DEFAULT_SPOKEN_ARGS.get(m.group(1), ""), template).replace("  ", " ").strip()


def build_locale_plan(locale: str, locale_dir: Path = LOCALE_DIR, cs_path: Path = RADIO_MODEL_CS) -> dict[str, object]:
    norm = locale.strip().lower()
    if norm not in VOICE_CATALOG:
        raise ValueError(f"No verified ADR-0015 voice mapping for locale {locale!r}")
    voice = VOICE_CATALOG[norm]
    validate_model_license(voice.license, f"{voice.model_repo}:{voice.voice}")
    loc_file = locale_dir / f"{norm}.json"
    if not loc_file.is_file():
        raise FileNotFoundError(f"Locale file missing: {loc_file}")
    strings = json.loads(loc_file.read_text(encoding="utf-8")).get("strings", {})
    clips: list[dict[str, str]] = []
    for enum_name, locale_key, slug in parse_radio_message_keys(cs_path):
        if locale_key not in strings:
            raise KeyError(f"Locale {norm!r} missing radio key {locale_key!r}")
        clips.append({
            "id": enum_name,
            "key": locale_key,
            "slug": slug,
            "rel_path": f"assets/audio/radio/{norm}/{slug}.ogg",
            "text": render_spoken_text(str(strings[locale_key])),
        })
    return {
        "locale": norm,
        "backend": voice.backend,
        "voice": voice.voice,
        "license": voice.license,
        "model_repo": voice.model_repo,
        "clips": clips,
    }


def build_remote_script(plans: Sequence[dict[str, object]]) -> str:
    cfg = {
        "plans": list(plans),
        "vhf_filter": VHF_FILTER_CHAIN,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return (
        "import json, pathlib, subprocess, tarfile, soundfile as sf\n"
        f"CFG = json.loads({json.dumps(json.dumps(cfg))})\n"
        "subprocess.run(['apt-get', '-qq', 'update'], check=True)\n"
        "subprocess.run(['apt-get', '-qq', '-y', 'install', 'ffmpeg'], check=True)\n"
        "out_root = pathlib.Path('/content/radio_out'); out_root.mkdir(parents=True, exist_ok=True)\n"
        "kokoro_pipe = None\n"
        "for plan in CFG['plans']:\n"
        "    loc = plan['locale']; loc_dir = out_root / loc; loc_dir.mkdir(parents=True, exist_ok=True)\n"
        "    if plan['backend'] == 'kokoro':\n"
        "        from kokoro import KPipeline\n"
        "        lang_map = {'en': 'b', 'fr': 'f', 'it': 'i', 'es': 'e', 'pt': 'p'}\n"
        "        kokoro_pipe = KPipeline(lang_code=lang_map.get(loc, 'a'))\n"
        "        for clip in plan['clips']:\n"
        "            wav = loc_dir / (clip['slug'] + '.wav')\n"
        "            ogg = loc_dir / (clip['slug'] + '.ogg')\n"
        "            chunks = [audio for _, _, audio in kokoro_pipe(clip['text'], voice=plan['voice'])]\n"
        "            import numpy as np\n"
        "            sf.write(str(wav), np.concatenate(chunks), 24000)\n"
        "            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(wav), '-af', CFG['vhf_filter'], '-ac', '1', '-ar', '24000', '-c:a', 'libvorbis', '-q:a', '4', str(ogg)], check=True)\n"
        "            wav.unlink(missing_ok=True)\n"
        "    else:\n"
        "        for clip in plan['clips']:\n"
        "            wav = loc_dir / (clip['slug'] + '.wav')\n"
        "            ogg = loc_dir / (clip['slug'] + '.ogg')\n"
        "            subprocess.run(['piper', '--model', plan['voice'], '--output_file', str(wav)], input=clip['text'], text=True, check=True)\n"
        "            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(wav), '-af', CFG['vhf_filter'], '-ac', '1', '-ar', '24000', '-c:a', 'libvorbis', '-q:a', '4', str(ogg)], check=True)\n"
        "            wav.unlink(missing_ok=True)\n"
        "    prov = {k: plan[k] for k in ('locale', 'backend', 'voice', 'license', 'model_repo')}\n"
        "    prov['clip_count'] = len(plan['clips']); prov['timestamp_utc'] = CFG['timestamp_utc']\n"
        "    (loc_dir / 'provenance.json').write_text(json.dumps(prov, indent=2) + '\\n', encoding='utf-8')\n"
        "with tarfile.open('/content/radio_outputs.tar.gz', 'w:gz') as tf:\n"
        "    for p in sorted(out_root.rglob('*')):\n"
        "        if p.is_file(): tf.add(p, arcname=p.relative_to(out_root).as_posix())\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--locales", help="Comma-separated locale codes (e.g. en,de,fr)")
    group.add_argument("--all", action="store_true", help="Synthesize all 29 European WW2 locales")
    parser.add_argument("--gpu", default="L4")
    parser.add_argument("--out-dir", default=None, help="Staging dir (default: build/colab_radio)")
    parser.add_argument("--install", action="store_true", help="Copy staged packs into game/assets/audio/radio/")
    parser.add_argument("--min-balance", type=float, default=DEFAULT_MIN_BALANCE)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--plan-only", "--dry-run", dest="dry_run", action="store_true")
    args = parser.parse_args(argv)

    locales = sorted(VOICE_CATALOG) if args.all else [s.strip().lower() for s in args.locales.split(",") if s.strip()]
    plans = [build_locale_plan(loc) for loc in locales]
    total_clips = sum(len(p["clips"]) for p in plans)
    out_dir = Path(args.out_dir) if args.out_dir else (REPO_ROOT / "build" / "colab_radio")

    if args.dry_run:
        print(f"[dry-run] radio-voices locales={len(plans)} total_clips={total_clips} gpu={args.gpu} out_dir={out_dir}")
        for p in plans:
            print(f"  {p['locale']:4s} backend={p['backend']:6s} license={p['license']:9s} voice={p['voice']} clips={len(p['clips'])}")
        return 0

    spec = choose_hardware("tts", gpu_override=args.gpu)
    out_dir.mkdir(parents=True, exist_ok=True)
    with ColabSession("is-radio-voices", spec, min_balance=args.min_balance, force=args.force) as sess:
        pkgs = ["soundfile", "numpy"]
        if any(p["backend"] == "kokoro" for p in plans):
            pkgs.append("kokoro>=0.9")
        if any(p["backend"] == "piper" for p in plans):
            pkgs.append("piper-tts")
        sess.install(pkgs)
        sess.exec_python(build_remote_script(plans), timeout=0.0)
        out_tar = out_dir / "radio_outputs.tar.gz"
        sess.download("/content/radio_outputs.tar.gz", out_tar)
    with tarfile.open(out_tar, "r:gz") as tf:
        tf.extractall(out_dir)
    if args.install:
        for p in plans:
            loc = str(p["locale"])
            dst = REPO_ROOT / "game" / "assets" / "audio" / "radio" / loc
            dst.mkdir(parents=True, exist_ok=True)
            for ogg in (out_dir / loc).glob("*.ogg"):
                shutil.copy2(ogg, dst / ogg.name)
        print("[gen_radio_voices] installed into game/assets/audio/radio/ (remember ADR-0015 LICENSE & check_licenses.py)")
    else:
        print(f"[gen_radio_voices] staged {total_clips} clips in {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
