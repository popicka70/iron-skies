#!/usr/bin/env python3
"""Offload Spec 0036 AI pilot RL curriculum / league training to Google Colab.

Packs only ``src/IronSkies.FlightModel/``, ``tools/ai_training/``, and data-only
``game/assets/aircraft/*/*.{json,csv}`` (zero GLBs/PNGs/terrain/secrets).
Defaults to ``cpu-high-mem`` for the current pure-NumPy C#-physics-bound trainer
and supports ``L4``/``A100`` when running PyTorch CUDA policy experiments.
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

MODE_SCRIPTS = {
    "autonomous": "tools/ai_training/py/train_autonomous.py",
    "league": "tools/ai_training/py/train_league.py",
    "ppo": "tools/ai_training/py/train_ppo.py",
}


def collect_aircraft_data_paths(repo_root: Path = REPO_ROOT) -> list[str]:
    base = repo_root / "game" / "assets" / "aircraft"
    if not base.is_dir():
        return []
    out: list[str] = []
    for ext in ("*.json", "*.csv"):
        for p in sorted(base.rglob(ext)):
            if p.is_file():
                out.append(p.relative_to(repo_root).as_posix())
    return out


def build_remote_script(mode: str, script_args: Sequence[str], run_id: str) -> str:
    cfg = {
        "mode": mode,
        "script": MODE_SCRIPTS[mode],
        "script_args": list(script_args),
        "run_id": run_id,
    }
    return (
        "import json, os, pathlib, shutil, subprocess, tarfile, urllib.request\n"
        f"CFG = json.loads({json.dumps(json.dumps(cfg))})\n"
        "work = pathlib.Path('/content/repo'); work.mkdir(parents=True, exist_ok=True)\n"
        "with tarfile.open('/content/inputs.tar.gz', 'r:gz') as tf:\n"
        "    tf.extractall(work)\n"
        "dotnet_root = pathlib.Path('/content/dotnet')\n"
        "dotnet_bin = shutil.which('dotnet') or str(dotnet_root / 'dotnet')\n"
        "if not pathlib.Path(dotnet_bin).exists():\n"
        "    installer = pathlib.Path('/content/dotnet-install.sh')\n"
        "    req = urllib.request.Request('https://dot.net/v1/dotnet-install.sh', headers={'User-Agent': 'IronSkies-reference-fetch/1.0'})\n"
        "    with urllib.request.urlopen(req) as resp, open(installer, 'wb') as fh:\n"
        "        fh.write(resp.read())\n"
        "    subprocess.run(['bash', str(installer), '--channel', '10.0', '--install-dir', str(dotnet_root)], check=True)\n"
        "env = dict(os.environ)\n"
        "env['DOTNET_ROOT'] = str(dotnet_root)\n"
        "env['PATH'] = f\"{dotnet_root}:{env.get('PATH', '')}\"\n"
        "env['OPENBLAS_NUM_THREADS'] = '1'\n"
        "env['OMP_NUM_THREADS'] = '1'\n"
        "subprocess.run([dotnet_bin, 'build', '-c', 'Release', '--disable-build-servers', 'tools/ai_training/env/TrainingEnv.csproj'], cwd=str(work), env=env, check=True)\n"
        "subprocess.run(['python3', '-u', CFG['script'], *CFG['script_args']], cwd=str(work), env=env, check=True)\n"
        "out_tar = pathlib.Path('/content/ai_outputs.tar.gz')\n"
        "with tarfile.open(out_tar, 'w:gz') as tf:\n"
        "    for sub in ('game/assets/ai/policies', 'build/ai_training', 'build/ai_visual_review'):\n"
        "        root = work / sub\n"
        "        if root.is_dir():\n"
        "            for p in sorted(root.rglob('*')):\n"
        "                if p.is_file() and p.suffix in ('.ispn', '.json', '.png', '.txt'):\n"
        "                    tf.add(p, arcname=p.relative_to(work).as_posix())\n"
        "print('[run_ai_training] packaged ai_outputs.tar.gz')\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", default="autonomous", choices=sorted(MODE_SCRIPTS))
    parser.add_argument("--compute", default="cpu-high-mem", choices=("cpu-high-mem", "L4", "A100", "H100"))
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--out-dir", default=None, help="Staging dir (default: build/colab_ai/<run_id>)")
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--min-balance", type=float, default=DEFAULT_MIN_BALANCE)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("script_args", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)

    forwarded = list(args.script_args)
    if forwarded and forwarded[0] == "--":
        forwarded = forwarded[1:]

    run_id = args.run_id or f"{args.mode}-{int(time.time())}"
    out_dir = Path(args.out_dir) if args.out_dir else (REPO_ROOT / "build" / "colab_ai" / run_id)
    input_paths = ["src/IronSkies.FlightModel", "tools/ai_training", *collect_aircraft_data_paths(REPO_ROOT)]
    spec = choose_hardware("rl-cpu") if args.compute == "cpu-high-mem" else choose_hardware("rl-gpu", gpu_override=args.compute)

    with tempfile.TemporaryDirectory(prefix="is_colab_ai_") as tmp:
        tar_in = Path(tmp) / "inputs.tar.gz"
        packed = pack_inputs_tarball(REPO_ROOT, input_paths, tar_in, exclude_parts=("bin", "obj", "__pycache__"))
        if args.dry_run:
            print(
                f"[dry-run] ai-training run_id={run_id} mode={args.mode} compute={args.compute} "
                f"spec={spec} packed_files={len(packed)} out_dir={out_dir}"
            )
            return 0

        out_dir.mkdir(parents=True, exist_ok=True)
        out_tar = out_dir / "ai_outputs.tar.gz"
        with ColabSession(f"is-ai-{run_id}", spec, keep=args.keep, min_balance=args.min_balance, force=args.force) as sess:
            sess.upload(tar_in, "/content/inputs.tar.gz")
            sess.exec_python(build_remote_script(args.mode, forwarded, run_id), timeout=0.0)
            sess.download("/content/ai_outputs.tar.gz", out_tar)
        with tarfile.open(out_tar, "r:gz") as tf:
            tf.extractall(out_dir)
        print(f"[run_ai_training] staged results in {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
