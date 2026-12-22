#!/usr/bin/env python3
"""Generate 3D base meshes (.glb) from open/original photos on Colab A100/L4.

Intended for irregular props, ground vehicles, ships, AAA mounts, rolling stock,
and landmarks (Specs 0063–0065) — NOT for blueprint-lofted hero aircraft exteriors
or hero cockpits (which must pass blueprint_score.py IoU >= 0.93).

All backends are license-verified per ADR-0015 (no NC/ND/GPL/SA weights). Outputs
stage under ``build/colab_3d/<slug>/`` for local Blender decimation and review.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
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


@dataclass(frozen=True)
class MeshBackend:
    repo: str
    license: str
    default_gpu: str
    pip_packages: tuple[str, ...]
    note: str


BACKENDS: dict[str, MeshBackend] = {
    "trellis": MeshBackend(
        repo="microsoft/TRELLIS-image-large",
        license="MIT",
        default_gpu="A100",
        pip_packages=("pillow", "trimesh", "huggingface_hub"),
        note="Image-to-3D textured GLB (MIT weights, best on A100 40/80 GB)",
    ),
    "instantmesh": MeshBackend(
        repo="TencentARC/InstantMesh",
        license="Apache-2.0",
        default_gpu="L4",
        pip_packages=("pillow", "trimesh", "huggingface_hub", "diffusers", "transformers", "accelerate"),
        note="Lightweight image-to-3D base mesh (Apache-2.0, runs on L4)",
    ),
}


def build_remote_script(backend_name: str, slug: str, seed: int, image_names: Sequence[str]) -> str:
    backend = BACKENDS[backend_name]
    validate_model_license(backend.license, backend.repo)
    cfg = {
        "backend": backend_name,
        "repo": backend.repo,
        "license": backend.license,
        "slug": slug,
        "seed": seed,
        "images": list(image_names),
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return (
        "import json, pathlib, subprocess, sys, tarfile\n"
        f"CFG = json.loads({json.dumps(json.dumps(cfg))})\n"
        "job = pathlib.Path('/content/job')\n"
        "in_dir = job / 'inputs'; out_dir = job / 'outputs'\n"
        "in_dir.mkdir(parents=True, exist_ok=True); out_dir.mkdir(parents=True, exist_ok=True)\n"
        "with tarfile.open('/content/inputs.tar.gz', 'r:gz') as tf:\n"
        "    tf.extractall(in_dir)\n"
        "import torch\n"
        "assert torch.cuda.is_available(), 'CUDA GPU required for 3D generation'\n"
        "torch.manual_seed(CFG['seed'])\n"
        "repo_dir = pathlib.Path('/content/backend_repo')\n"
        "if CFG['backend'] == 'trellis':\n"
        "    if not repo_dir.exists():\n"
        "        subprocess.run(['git', 'clone', '--depth', '1', 'https://github.com/microsoft/TRELLIS.git', str(repo_dir)], check=True)\n"
        "    sys.path.insert(0, str(repo_dir))\n"
        "    from PIL import Image\n"
        "    from trellis.pipelines import TrellisImageTo3DPipeline\n"
        "    from trellis.utils import postprocessing_utils\n"
        "    pipe = TrellisImageTo3DPipeline.from_pretrained(CFG['repo'])\n"
        "    pipe.cuda()\n"
        "    img = Image.open(in_dir / CFG['images'][0]).convert('RGB')\n"
        "    outputs = pipe.run(img, seed=CFG['seed'])\n"
        "    glb = postprocessing_utils.to_glb(outputs['gaussian'][0], outputs['mesh'][0], simplify=0.92, texture_size=1024)\n"
        "    glb.export(str(out_dir / 'raw_mesh.glb'))\n"
        "else:\n"
        "    if not repo_dir.exists():\n"
        "        subprocess.run(['git', 'clone', '--depth', '1', 'https://github.com/TencentARC/InstantMesh.git', str(repo_dir)], check=True)\n"
        "    subprocess.run([\n"
        "        sys.executable, str(repo_dir / 'run.py'),\n"
        "        str(repo_dir / 'configs' / 'instant-mesh-large.yaml'),\n"
        "        str(in_dir / CFG['images'][0]),\n"
        "        '--output_path', str(out_dir), '--export_texmap',\n"
        "    ], check=True)\n"
        "prov = {\n"
        "    'slug': CFG['slug'], 'backend': CFG['backend'], 'model_repo': CFG['repo'],\n"
        "    'model_license': CFG['license'], 'seed': CFG['seed'],\n"
        "    'input_files': CFG['images'], 'timestamp_utc': CFG['timestamp_utc'],\n"
        "    'adr_0015_note': 'Stage for local Blender cleanup/decimation; never label output CC BY.',\n"
        "}\n"
        "(out_dir / 'provenance.json').write_text(json.dumps(prov, indent=2) + '\\n', encoding='utf-8')\n"
        "with tarfile.open('/content/outputs.tar.gz', 'w:gz') as tf:\n"
        "    for p in sorted(out_dir.rglob('*')):\n"
        "        if p.is_file(): tf.add(p, arcname=p.relative_to(out_dir).as_posix())\n"
        "print('[gen_3d_mesh] packaged outputs.tar.gz')\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--images", nargs="+", required=True, help="Local image file(s) (first is primary view)")
    parser.add_argument("--slug", required=True, help="Output asset slug (e.g. flak88-shield)")
    parser.add_argument("--backend", default="trellis", choices=sorted(BACKENDS))
    parser.add_argument("--gpu", default=None, help="Override GPU (default from backend)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", default=None, help="Local staging dir (default: build/colab_3d/<slug>)")
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--min-balance", type=float, default=DEFAULT_MIN_BALANCE)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    backend = BACKENDS[args.backend]
    validate_model_license(backend.license, backend.repo)
    img_paths = [Path(p).resolve() for p in args.images]
    for p in img_paths:
        if not p.is_file():
            raise FileNotFoundError(f"Input image not found: {p}")

    gpu = args.gpu or backend.default_gpu
    out_dir = Path(args.out_dir) if args.out_dir else (REPO_ROOT / "build" / "colab_3d" / args.slug)
    img_names = [p.name for p in img_paths]
    _ = build_remote_script(args.backend, args.slug, args.seed, img_names)

    if args.dry_run:
        print(
            f"[dry-run] mesh3d slug={args.slug} backend={args.backend} license={backend.license} "
            f"gpu={gpu} images={img_names} out_dir={out_dir}"
        )
        return 0

    spec = choose_hardware("mesh3d", gpu_override=gpu)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="is_colab_3d_") as tmp:
        tar_in = Path(tmp) / "inputs.tar.gz"
        with tarfile.open(tar_in, "w:gz") as tf:
            for p in img_paths:
                tf.add(p, arcname=p.name)
        out_tar = out_dir / "outputs.tar.gz"
        with ColabSession(f"is-3d-{args.slug}", spec, keep=args.keep, min_balance=args.min_balance, force=args.force) as sess:
            sess.install(backend.pip_packages)
            sess.upload(tar_in, "/content/inputs.tar.gz")
            sess.exec_python(build_remote_script(args.backend, args.slug, args.seed, img_names), timeout=0.0)
            sess.download("/content/outputs.tar.gz", out_tar)
        with tarfile.open(out_tar, "r:gz") as tf:
            tf.extractall(out_dir)
    print(
        f"[gen_3d_mesh] staged in {out_dir}. Next: inspect scale/normals, decimate in Blender under "
        "flock /tmp/iron-skies-blender.lock, and verify ADR-0015 provenance before moving into game/assets/."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
