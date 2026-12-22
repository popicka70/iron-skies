#!/usr/bin/env python3
"""Offload Blender 4.5 LTS Cycles texture bakes to an NVIDIA Colab GPU (OptiX/CUDA).

Packs ``tools/blender/`` plus caller-provided ``--inputs`` (never local terrain or
``reference-photos/``), runs Blender headless on Colab with ``IRON_SKIES_CYCLES_DEVICE=OPTIX``
(plus a startup hook covering scripts that still hardcode ``scene.cycles.device = "CPU"``),
collects outputs matching ``--collect-glob``, and extracts them under ``build/colab_blender/``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import time
from typing import Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from colab.colab_runner import (  # noqa: E402
    DEFAULT_MIN_BALANCE,
    REPO_ROOT,
    ColabSession,
    choose_hardware,
    pack_inputs_tarball,
)

BLENDER_VERSION = "4.5.17"
BLENDER_URL = f"https://download.blender.org/release/Blender4.5/blender-{BLENDER_VERSION}-linux-x64.tar.xz"

_OPTIX_BOOTSTRAP = r"""
import os, bpy

_TARGET = os.environ.get("IRON_SKIES_CYCLES_DEVICE", "OPTIX").strip().upper()
_REAL_RENDER_SET = None

def _enable_cycles_gpu():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    candidates = ("OPTIX", "CUDA") if _TARGET == "OPTIX" else (_TARGET,)
    for backend in candidates:
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            hit = False
            for d in prefs.devices:
                dt = str(getattr(d, "type", "")).upper()
                d.use = (dt == backend)
                if d.use:
                    hit = True
            if hit:
                scene.cycles.device = "GPU"
                print(f"[optix-hook] enabled Cycles {backend}")
                return
        except Exception:
            continue
    scene.cycles.device = "CPU"
    print("[optix-hook] no GPU backend found, staying on CPU")

_orig_bake = bpy.ops.object.bake
def _optix_bake(*args, **kwargs):
    _enable_cycles_gpu()
    return _orig_bake(*args, **kwargs)

try:
    _enable_cycles_gpu()
except Exception:
    pass
try:
    bpy.ops.object.bake = _optix_bake
except Exception as _exc:
    print(f"[optix-hook] could not wrap bpy.ops.object.bake: {_exc}")
"""


def build_remote_script(
    script_rel: str,
    script_args: Sequence[str],
    collect_globs: Sequence[str],
    *,
    ao_samples: int | None = None,
    device: str = "OPTIX",
) -> str:
    cfg = {
        "script_rel": script_rel,
        "script_args": list(script_args),
        "collect_globs": list(collect_globs),
        "ao_samples": ao_samples,
        "device": device,
        "blender_version": BLENDER_VERSION,
        "blender_url": BLENDER_URL,
        "bootstrap": _OPTIX_BOOTSTRAP,
    }
    return (
        "import glob, json, os, pathlib, subprocess, sys, tarfile, urllib.request\n"
        f"CFG = json.loads({json.dumps(json.dumps(cfg))})\n"
        "work = pathlib.Path('/content/job')\n"
        "work.mkdir(parents=True, exist_ok=True)\n"
        "with tarfile.open('/content/inputs.tar.gz', 'r:gz') as tf:\n"
        "    tf.extractall(work)\n"
        "bdir = pathlib.Path(f'/content/blender-{CFG[\"blender_version\"]}-linux-x64')\n"
        "bbin = bdir / 'blender'\n"
        "if not bbin.exists():\n"
        "    archive = pathlib.Path('/content/blender.tar.xz')\n"
        "    req = urllib.request.Request(CFG['blender_url'], headers={'User-Agent': 'IronSkies-reference-fetch/1.0'})\n"
        "    with urllib.request.urlopen(req) as resp, open(archive, 'wb') as fh:\n"
        "        fh.write(resp.read())\n"
        "    subprocess.run(['tar', '-xf', str(archive), '-C', '/content'], check=True)\n"
        "hook = pathlib.Path('/content/optix_hook.py')\n"
        "hook.write_text(CFG['bootstrap'], encoding='utf-8')\n"
        "env = dict(os.environ)\n"
        "env['IRON_SKIES_CYCLES_DEVICE'] = CFG['device']\n"
        "if CFG['ao_samples']:\n"
        "    env['IRON_SKIES_AO_SAMPLES'] = str(CFG['ao_samples'])\n"
        "cmd = [str(bbin), '--background', '--python', str(hook), '--python', str(work / CFG['script_rel'])]\n"
        "if CFG['script_args']:\n"
        "    cmd.append('--')\n"
        "    cmd.extend(CFG['script_args'])\n"
        "print('RUN:', ' '.join(cmd), flush=True)\n"
        "subprocess.run(cmd, cwd=str(work), env=env, check=True)\n"
        "out_tar = pathlib.Path('/content/outputs.tar.gz')\n"
        "matched = []\n"
        "with tarfile.open(out_tar, 'w:gz') as tf:\n"
        "    for pat in CFG['collect_globs']:\n"
        "        for hit in sorted(glob.glob(str(work / pat), recursive=True)):\n"
        "            p = pathlib.Path(hit)\n"
        "            if p.is_file():\n"
        "                rel = p.relative_to(work).as_posix()\n"
        "                tf.add(p, arcname=rel)\n"
        "                matched.append(rel)\n"
        "print('COLLECTED:', len(matched), matched[:20], flush=True)\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--script", required=True, help="Repo-relative Blender script (e.g. tools/blender/build_spitfire.py)")
    parser.add_argument("--inputs", nargs="*", default=[], help="Extra repo-relative input paths (e.g. art/aircraft/spitfire-mk9)")
    parser.add_argument("--collect-glob", action="append", default=["game/assets/aircraft/**"], help="Output glob relative to repo root")
    parser.add_argument("--out-dir", default=None, help="Local staging dir (default: build/colab_blender/<job>)")
    parser.add_argument("--gpu", default="L4", help="Colab GPU (default: L4)")
    parser.add_argument("--device", default="OPTIX", choices=("OPTIX", "CUDA", "CPU"))
    parser.add_argument("--ao-samples", type=int, default=None, help="Override IRON_SKIES_AO_SAMPLES")
    parser.add_argument("--keep", action="store_true", help="Keep Colab session alive after bake")
    parser.add_argument("--session", default=None, help="Explicit Colab session name")
    parser.add_argument("--min-balance", type=float, default=DEFAULT_MIN_BALANCE)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Validate tarball & script without allocating a VM")
    parser.add_argument("script_args", nargs=argparse.REMAINDER, help="Args forwarded to the Blender script after --")
    args = parser.parse_args(argv)

    script_rel = args.script
    while script_rel.startswith("./"):
        script_rel = script_rel[2:]
    if not (REPO_ROOT / script_rel).is_file():
        raise FileNotFoundError(f"Blender script not found: {REPO_ROOT / script_rel}")

    forwarded = list(args.script_args)
    if forwarded and forwarded[0] == "--":
        forwarded = forwarded[1:]

    job_name = args.session or f"is-bake-{Path(script_rel).stem}-{int(time.time())}"
    out_dir = Path(args.out_dir) if args.out_dir else (REPO_ROOT / "build" / "colab_blender" / job_name)
    upload_paths = ["tools/blender", *args.inputs]
    remote_script = build_remote_script(
        script_rel,
        forwarded,
        args.collect_glob,
        ao_samples=args.ao_samples,
        device=args.device,
    )

    with tempfile.TemporaryDirectory(prefix="is_colab_bake_") as tmp:
        tar_in = Path(tmp) / "inputs.tar.gz"
        packed = pack_inputs_tarball(REPO_ROOT, upload_paths, tar_in)
        if args.dry_run:
            print(
                f"[dry-run] blender-bake job={job_name} gpu={args.gpu} device={args.device} "
                f"ao_samples={args.ao_samples} packed_files={len(packed)} out_dir={out_dir}"
            )
            return 0

        spec = choose_hardware("blender-bake", gpu_override=args.gpu)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_tar = out_dir / "outputs.tar.gz"
        with ColabSession(job_name, spec, keep=args.keep, min_balance=args.min_balance, force=args.force) as sess:
            sess.upload(tar_in, "/content/inputs.tar.gz")
            sess.exec_python(remote_script, timeout=0.0)
            sess.download("/content/outputs.tar.gz", out_tar)
        with tarfile.open(out_tar, "r:gz") as tf:
            tf.extractall(out_dir)
        print(f"[blender-optix] outputs extracted to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
