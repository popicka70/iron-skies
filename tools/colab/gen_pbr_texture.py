#!/usr/bin/env python3
"""Seamless PBR map extraction & tiled ortho/texture upscaling on Colab L4/A100.

Submodes (all ADR-0015 permissively licensed):
  * ``from-image``: Depth-Anything-V2 (Apache-2.0) height -> tangent-space normal,
    optional seamless cosine blend, and Godot-packed ORM (R=AO, G=Roughness, B=Metallic).
  * ``upscale``: Real-ESRGAN (BSD-3-Clause) tiled 2x/4x super-resolution for airfield
    ortho patches or texture tiles.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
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

MODELS = {
    "from-image": ("depth-anything/Depth-Anything-V2-Large-hf", "Apache-2.0", "L4"),
    "upscale": ("xinntao/Real-ESRGAN", "BSD-3-Clause", "L4"),
}


def build_remote_script(mode: str, slug: str, image_name: str, *, scale: int = 2, seamless: bool = True) -> str:
    repo, lic, _ = MODELS[mode]
    validate_model_license(lic, repo)
    cfg = {
        "mode": mode,
        "repo": repo,
        "license": lic,
        "slug": slug,
        "image": image_name,
        "scale": scale,
        "seamless": seamless,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return (
        "import json, pathlib, tarfile, numpy as np\n"
        "from PIL import Image\n"
        f"CFG = json.loads({json.dumps(json.dumps(cfg))})\n"
        "in_path = pathlib.Path('/content/input_image')\n"
        "out_dir = pathlib.Path('/content/outputs'); out_dir.mkdir(parents=True, exist_ok=True)\n"
        "img = Image.open(in_path).convert('RGB')\n"
        "if CFG['mode'] == 'from-image':\n"
        "    import torch\n"
        "    from transformers import pipeline\n"
        "    dev = 0 if torch.cuda.is_available() else -1\n"
        "    est = pipeline('depth-estimation', model=CFG['repo'], device=dev)\n"
        "    arr = np.asarray(img, dtype=np.float32) / 255.0\n"
        "    if CFG['seamless']:\n"
        "        h, w, _ = arr.shape\n"
        "        shifted = np.roll(np.roll(arr, h // 2, axis=0), w // 2, axis=1)\n"
        "        wy = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.linspace(0, 1, h, endpoint=False))\n"
        "        wx = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.linspace(0, 1, w, endpoint=False))\n"
        "        mask = np.clip((wy[:, None] * wx[None, :]) ** 0.5, 0.0, 1.0)[..., None]\n"
        "        arr = arr * mask + shifted * (1.0 - mask)\n"
        "        img = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8))\n"
        "    depth = np.asarray(est(img)['depth'], dtype=np.float32)\n"
        "    depth = (depth - depth.min()) / max(1e-6, depth.max() - depth.min())\n"
        "    dy, dx = np.gradient(depth * 4.0)\n"
        "    nx, ny, nz = -dx, dy, np.ones_like(depth)\n"
        "    norm = np.sqrt(nx*nx + ny*ny + nz*nz)\n"
        "    nmap = np.stack([nx/norm*0.5+0.5, ny/norm*0.5+0.5, nz/norm*0.5+0.5], axis=-1)\n"
        "    ao = np.clip(0.65 + 0.35 * depth, 0.0, 1.0)\n"
        "    lum = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]\n"
        "    rough = np.clip(0.45 + 0.45 * (1.0 - lum), 0.15, 0.98)\n"
        "    metal = np.zeros_like(rough)\n"
        "    orm = np.stack([ao, rough, metal], axis=-1)\n"
        "    slug = CFG['slug']\n"
        "    img.save(out_dir / f'{slug}_albedo.png')\n"
        "    Image.fromarray(np.clip(nmap * 255.0, 0, 255).astype(np.uint8)).save(out_dir / f'{slug}_normal.png')\n"
        "    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8)).save(out_dir / f'{slug}_orm.png')\n"
        "else:\n"
        "    from basicsr.archs.rrdbnet_arch import RRDBNet\n"
        "    from realesrgan import RealESRGANer\n"
        "    model = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64, num_block=23, num_grow_ch=32, scale=4)\n"
        "    weight_url = 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth'\n"
        "    upsampler = RealESRGANer(scale=4, model_path=weight_url, model=model, tile=512, tile_pad=16, half=True)\n"
        "    bgr = np.asarray(img)[:, :, ::-1]\n"
        "    out_bgr, _ = upsampler.enhance(bgr, outscale=CFG['scale'])\n"
        "    Image.fromarray(out_bgr[:, :, ::-1]).save(out_dir / f\"{CFG['slug']}_x{CFG['scale']}.png\")\n"
        "prov = {'slug': CFG['slug'], 'mode': CFG['mode'], 'model_repo': CFG['repo'], 'model_license': CFG['license'], 'input': CFG['image'], 'timestamp_utc': CFG['timestamp_utc']}\n"
        "(out_dir / 'provenance.json').write_text(json.dumps(prov, indent=2) + '\\n', encoding='utf-8')\n"
        "with tarfile.open('/content/outputs.tar.gz', 'w:gz') as tf:\n"
        "    for p in sorted(out_dir.rglob('*')):\n"
        "        if p.is_file(): tf.add(p, arcname=p.relative_to(out_dir).as_posix())\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("mode", choices=("from-image", "upscale"))
    parser.add_argument("--image", required=True, help="Local source PNG/JPG")
    parser.add_argument("--slug", required=True, help="Output slug")
    parser.add_argument("--scale", type=int, default=2, choices=(2, 4), help="Upscale factor (upscale mode)")
    parser.add_argument("--no-seamless", action="store_true", help="Disable seamless cosine blend in from-image mode")
    parser.add_argument("--gpu", default=None)
    parser.add_argument("--out-dir", default=None, help="Local staging dir (default: build/colab_pbr/<slug>)")
    parser.add_argument("--min-balance", type=float, default=DEFAULT_MIN_BALANCE)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    src = Path(args.image).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Source image not found: {src}")
    repo, lic, default_gpu = MODELS[args.mode]
    validate_model_license(lic, repo)
    gpu = args.gpu or default_gpu
    out_dir = Path(args.out_dir) if args.out_dir else (REPO_ROOT / "build" / "colab_pbr" / args.slug)
    script = build_remote_script(args.mode, args.slug, src.name, scale=args.scale, seamless=not args.no_seamless)

    if args.dry_run:
        print(
            f"[dry-run] pbr mode={args.mode} slug={args.slug} model={repo} "
            f"license={lic} gpu={gpu} out_dir={out_dir}"
        )
        return 0

    spec = choose_hardware("pbr", gpu_override=gpu)
    out_dir.mkdir(parents=True, exist_ok=True)
    pkgs = ("pillow", "numpy", "transformers", "torch") if args.mode == "from-image" else ("pillow", "numpy", "realesrgan", "basicsr")
    with ColabSession(f"is-pbr-{args.slug}", spec, min_balance=args.min_balance, force=args.force) as sess:
        sess.install(pkgs)
        sess.upload(src, "/content/input_image")
        sess.exec_python(script, timeout=0.0)
        out_tar = out_dir / "outputs.tar.gz"
        sess.download("/content/outputs.tar.gz", out_tar)
    with tarfile.open(out_tar, "r:gz") as tf:
        tf.extractall(out_dir)
    print(f"[gen_pbr_texture] outputs extracted to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
