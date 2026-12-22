#!/usr/bin/env python3
"""Core Google Colab Ultra GPU/TPU offload helper and CLI wrapper.

Wraps the ``colab`` CLI (v0.8.1+) with:
  * Global ``--config <scratch>`` isolation so parallel agents never clobber state.
  * Guaranteed ``colab stop`` teardown via ``ColabSession`` context manager.
  * Compute-unit balance checks before allocating billable VMs.
  * ADR-0015 open-weights license validation (rejects NC/ND/GPL/SA).
  * Safe tarball packing that blocks ``.git``, ``reference-photos``, ``settings.cfg``,
    and git-ignored ``game/assets/terrain/*-1944/`` directories.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import fnmatch
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from typing import Iterable, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]
COLAB_STATE_ROOT = Path.home() / ".cache" / "iron-skies" / "colab" / "sessions"
DEFAULT_MIN_BALANCE = 50.0
GENERIC_USER_AGENT = "IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)"


@dataclass(frozen=True)
class HardwareSpec:
    gpu: str | None = None
    tpu: str | None = None
    high_mem: bool = False
    note: str = ""


GPU_TIERS: dict[str, HardwareSpec] = {
    "smoke": HardwareSpec(gpu="L4", note="24 GB VRAM, low CU burn — quick CUDA probe"),
    "blender-bake": HardwareSpec(gpu="L4", note="24 GB VRAM, OptiX 4K AO/normal/emit bakes"),
    "tts": HardwareSpec(gpu="L4", note="24 GB VRAM, 29-locale radio voice synthesis"),
    "pbr": HardwareSpec(gpu="L4", note="24 GB VRAM, Depth-Anything-V2 & Real-ESRGAN"),
    "blueprint": HardwareSpec(gpu="L4", note="24 GB VRAM, GPU segmentation / blueprint cleanup"),
    "rl-gpu": HardwareSpec(gpu="L4", note="24 GB VRAM, PyTorch CUDA recurrent/large policies"),
    "mesh3d": HardwareSpec(gpu="A100", note="40/80 GB VRAM, TRELLIS/InstantMesh base meshes"),
    "heavy-diffusion": HardwareSpec(gpu="A100", note="40/80 GB VRAM, high-res texture/diffusion jobs"),
    "rl-cpu": HardwareSpec(gpu=None, high_mem=True, note="High-RAM CPU VM for C#-bound NumPy RL runs"),
}

ALLOWED_MODEL_LICENSES: frozenset[str] = frozenset({
    "MIT",
    "Apache-2.0",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "CC0-1.0",
    "CC-BY-4.0",
    "CC-BY-3.0",
    "PD",
})

FORBIDDEN_LICENSE_TOKENS: tuple[str, ...] = (
    "NC",
    "ND",
    "GPL",
    "AGPL",
    "LGPL",
    "SA",
    "SHAREALIKE",
    "NONCOMMERCIAL",
)

FORBIDDEN_UPLOAD_PARTS: frozenset[str] = frozenset({
    ".git",
    "reference-photos",
    "__pycache__",
    ".godot",
})


@dataclass(frozen=True)
class UsageInfo:
    balance: float
    usage_rate: float
    active_assignments: int


def find_colab_bin() -> str:
    found = shutil.which("colab")
    if found:
        return found
    fallback = Path.home() / ".local" / "bin" / "colab"
    if fallback.is_file():
        return str(fallback)
    return "colab"


def choose_hardware(
    task: str,
    gpu_override: str | None = None,
    tpu_override: str | None = None,
    high_mem_override: bool | None = None,
) -> HardwareSpec:
    base = GPU_TIERS.get(task)
    if base is None:
        raise ValueError(f"Unknown Colab task tier {task!r}; expected one of {sorted(GPU_TIERS)}")
    gpu = base.gpu if gpu_override is None else (None if gpu_override.lower() == "none" else gpu_override.upper())
    tpu = base.tpu if tpu_override is None else (None if tpu_override.lower() == "none" else tpu_override.upper())
    if tpu is not None:
        gpu = None
    high_mem = base.high_mem if high_mem_override is None else high_mem_override
    return HardwareSpec(gpu=gpu, tpu=tpu, high_mem=high_mem, note=base.note)


def validate_model_license(license_id: str, model_name: str = "") -> str:
    """Enforce ADR-0015 open-weights license allowlist before running generative models."""
    cleaned = license_id.strip()
    label = f" for {model_name}" if model_name else ""
    if not cleaned:
        raise ValueError(f"Missing model license{label}; refusing to run under ADR-0015")
    tokens = [tok for tok in re.split(r"[^A-Za-z0-9]+", cleaned.upper()) if tok]
    for forbidden in FORBIDDEN_LICENSE_TOKENS:
        if forbidden in tokens:
            raise ValueError(
                f"Disallowed model license {cleaned!r}{label} (contains forbidden token {forbidden!r}; ADR-0015)"
            )
    if cleaned not in ALLOWED_MODEL_LICENSES:
        raise ValueError(
            f"Unapproved model license {cleaned!r}{label}; allowed: {sorted(ALLOWED_MODEL_LICENSES)}"
        )
    return cleaned


def is_forbidden_upload_path(rel_posix: str) -> str | None:
    """Return reason string if ``rel_posix`` must never be uploaded to Colab."""
    norm = rel_posix.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    parts = [p for p in norm.split("/") if p]
    for part in parts:
        if part in FORBIDDEN_UPLOAD_PARTS:
            return f"forbidden path segment {part!r}"
        if part == "settings.cfg":
            return "user settings.cfg must never be uploaded"
    if len(parts) >= 4 and parts[0] == "game" and parts[1] == "assets" and parts[2] == "terrain":
        if fnmatch.fnmatchcase(parts[3], "*-1944"):
            return f"generated local terrain pack {parts[3]!r} must not be uploaded"
    return None


def pack_inputs_tarball(
    repo_root: Path,
    rel_paths: Sequence[str | Path],
    out_tar: Path,
    *,
    exclude_suffixes: Iterable[str] = (".pyc", ".pyo"),
    exclude_parts: Iterable[str] = ("bin", "obj"),
    max_file_bytes: int | None = None,
) -> list[str]:
    """Pack repository-relative files/directories into a gzip tarball safely."""
    root = repo_root.resolve()
    bad_suffixes = {s.lower() for s in exclude_suffixes}
    bad_parts = set(exclude_parts) | set(FORBIDDEN_UPLOAD_PARTS)
    packed: list[str] = []
    seen: set[str] = set()
    out_tar.parent.mkdir(parents=True, exist_ok=True)

    with tarfile.open(out_tar, "w:gz") as tf:
        for raw in rel_paths:
            rel_obj = Path(raw)
            if rel_obj.is_absolute():
                try:
                    rel_obj = rel_obj.resolve().relative_to(root)
                except ValueError as exc:
                    raise ValueError(f"Upload path escapes repo root: {raw}") from exc
            rel_posix = rel_obj.as_posix()
            while rel_posix.startswith("./"):
                rel_posix = rel_posix[2:]
            reason = is_forbidden_upload_path(rel_posix)
            if reason:
                raise ValueError(f"Refusing to upload {rel_posix!r}: {reason}")
            src = (root / rel_posix).resolve()
            try:
                src.relative_to(root)
            except ValueError as exc:
                raise ValueError(f"Upload path escapes repo root: {raw}") from exc
            if not src.exists():
                raise FileNotFoundError(f"Upload input not found: {src}")

            candidates = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.is_file())
            for item in candidates:
                item_rel = item.relative_to(root).as_posix()
                if item_rel in seen:
                    continue
                if any(part in bad_parts for part in item.relative_to(root).parts):
                    continue
                item_reason = is_forbidden_upload_path(item_rel)
                if item_reason:
                    raise ValueError(f"Refusing to upload {item_rel!r}: {item_reason}")
                if item.suffix.lower() in bad_suffixes:
                    continue
                if max_file_bytes is not None and item.stat().st_size > max_file_bytes:
                    continue
                tf.add(item, arcname=item_rel)
                seen.add(item_rel)
                packed.append(item_rel)
    return packed


def build_colab_cmd(
    subcommand: Sequence[str],
    *,
    config_path: Path | None = None,
    colab_bin: str | None = None,
) -> list[str]:
    """Build a ``colab`` CLI command with global ``--config`` placed before subcommands."""
    cmd = [colab_bin or find_colab_bin()]
    if config_path is not None:
        cmd.extend(["--config", str(config_path)])
    cmd.extend(subcommand)
    return cmd


def parse_usage_output(text: str) -> UsageInfo:
    bal = re.search(r"Current balance:\s*([0-9]+(?:\.[0-9]+)?)\s*compute units", text, re.IGNORECASE)
    rate = re.search(r"Usage rate:\s*([0-9]+(?:\.[0-9]+)?)/hr", text, re.IGNORECASE)
    active = re.search(r"Active assignments:\s*([0-9]+)", text, re.IGNORECASE)
    if not bal:
        raise ValueError(f"Could not parse Colab compute-unit balance from output:\n{text}")
    return UsageInfo(
        balance=float(bal.group(1)),
        usage_rate=float(rate.group(1)) if rate else 0.0,
        active_assignments=int(active.group(1)) if active else 0,
    )


def check_usage(
    min_balance: float = DEFAULT_MIN_BALANCE,
    force: bool = False,
    *,
    config_path: Path | None = None,
) -> UsageInfo:
    cmd = build_colab_cmd(["usage"], config_path=config_path)
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True)
    info = parse_usage_output(proc.stdout + "\n" + proc.stderr)
    if info.balance < min_balance and not force:
        raise RuntimeError(
            f"Colab balance {info.balance:.2f} CU is below threshold {min_balance:.2f} CU "
            "(pass --force to override)."
        )
    return info


def make_scratch_config(job_name: str) -> Path:
    COLAB_STATE_ROOT.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^a-zA-Z0-9._-]+", "-", job_name).strip("-") or "job"
    stamp = int(time.time())
    return COLAB_STATE_ROOT / f"{safe}-{stamp}-{os.getpid()}.json"


def _hw_flags(spec: HardwareSpec) -> list[str]:
    flags: list[str] = []
    if spec.tpu:
        flags.extend(["--tpu", spec.tpu])
    elif spec.gpu:
        flags.extend(["--gpu", spec.gpu])
    if spec.high_mem and spec.gpu not in ("L4",) and not spec.tpu:
        flags.append("--high-mem")
    return flags


class ColabSession:
    """Context manager owning an isolated Colab VM session with guaranteed teardown."""

    def __init__(
        self,
        name: str,
        spec: HardwareSpec,
        *,
        config_path: Path | None = None,
        keep: bool = False,
        min_balance: float = DEFAULT_MIN_BALANCE,
        force: bool = False,
        runner=subprocess.run,
    ) -> None:
        self.name = name
        self.spec = spec
        self.config_path = config_path or make_scratch_config(name)
        self.keep = keep
        self.min_balance = min_balance
        self.force = force
        self._runner = runner
        self._started = False

    def _run(self, subcmd: Sequence[str], *, capture_output: bool = False, input_text: str | None = None):
        cmd = build_colab_cmd(subcmd, config_path=self.config_path)
        return self._runner(
            cmd,
            check=True,
            capture_output=capture_output,
            text=True,
            input=input_text,
        )

    def __enter__(self) -> "ColabSession":
        if self._runner is subprocess.run:
            check_usage(self.min_balance, self.force, config_path=self.config_path)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        subcmd = ["new", "-s", self.name, *_hw_flags(self.spec)]
        self._run(subcmd)
        self._started = True
        return self

    def upload(self, local_path: Path, remote_path: str) -> None:
        self._run(["upload", "-s", self.name, str(local_path), remote_path])

    def download(self, remote_path: str, local_path: Path) -> None:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        self._run(["download", "-s", self.name, remote_path, str(local_path)])

    def install(self, packages: Sequence[str]) -> None:
        if packages:
            self._run(["install", "-s", self.name, *packages])

    def exec_python(
        self,
        code: str,
        *,
        timeout: float = 600.0,
        env: Mapping[str, str] | None = None,
    ) -> None:
        subcmd = ["exec", "-s", self.name, "--timeout", str(timeout)]
        for k, v in (env or {}).items():
            subcmd.extend(["--env", f"{k}={v}"])
        self._run(subcmd, input_text=code)

    def exec_file(
        self,
        script_path: Path,
        *,
        timeout: float = 600.0,
        env: Mapping[str, str] | None = None,
    ) -> None:
        subcmd = ["exec", "-s", self.name, "-f", str(script_path), "--timeout", str(timeout)]
        for k, v in (env or {}).items():
            subcmd.extend(["--env", f"{k}={v}"])
        self._run(subcmd)

    def stop(self) -> None:
        if not self._started:
            return
        try:
            self._run(["stop", "-s", self.name])
        except Exception as exc:
            print(f"[colab-runner] warning: failed to stop session {self.name}: {exc}", file=sys.stderr)
        finally:
            self._started = False

    def __exit__(self, exc_type, exc, tb) -> None:
        if not self.keep:
            self.stop()


def run_oneshot(
    script_path: Path,
    script_args: Sequence[str] = (),
    *,
    spec: HardwareSpec | None = None,
    timeout: float = 300.0,
    env: Mapping[str, str] | None = None,
    config_path: Path | None = None,
    min_balance: float = DEFAULT_MIN_BALANCE,
    force: bool = False,
) -> subprocess.CompletedProcess[str]:
    hw = spec or GPU_TIERS["smoke"]
    cfg = config_path or make_scratch_config(f"run-{script_path.stem}")
    check_usage(min_balance, force, config_path=cfg)
    subcmd = ["run", *_hw_flags(hw), "--timeout", str(timeout)]
    for k, v in (env or {}).items():
        subcmd.extend(["--env", f"{k}={v}"])
    subcmd.append(str(script_path))
    subcmd.extend(script_args)
    cmd = build_colab_cmd(subcmd, config_path=cfg)
    return subprocess.run(cmd, check=True, text=True)


_SMOKE_SCRIPT = """
import json, subprocess, sys
smi = subprocess.check_output(
    ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
    text=True,
).strip()
info = {"python": sys.version.split()[0], "nvidia_smi": smi}
try:
    import torch
    info["torch"] = torch.__version__
    info["cuda_available"] = bool(torch.cuda.is_available())
    if torch.cuda.is_available():
        info["device_name"] = torch.cuda.get_device_name(0)
        info["vram_gb"] = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 2)
except Exception as exc:
    info["torch_error"] = str(exc)
    info["cuda_available"] = False
print("IRON_SKIES_SMOKE=" + json.dumps(info))
if not info.get("cuda_available"):
    sys.exit(2)
"""


def cmd_status(_args: argparse.Namespace) -> int:
    colab = find_colab_bin()
    print("=== Colab Usage ===")
    subprocess.run([colab, "usage"], check=True)
    print("\n=== Active Sessions ===")
    subprocess.run([colab, "sessions"], check=True)
    print("\n=== Iron Skies Task -> Hardware Tier Matrix ===")
    for name, spec in sorted(GPU_TIERS.items()):
        accel = f"TPU {spec.tpu}" if spec.tpu else (f"GPU {spec.gpu}" if spec.gpu else "CPU")
        mem = " --high-mem" if spec.high_mem else ""
        print(f"  {name:16s} -> {accel}{mem:11s} | {spec.note}")
    return 0


def cmd_smoke(args: argparse.Namespace) -> int:
    spec = choose_hardware("smoke", gpu_override=args.gpu, tpu_override=args.tpu)
    with tempfile.NamedTemporaryFile("w", suffix=".py", prefix="is_colab_smoke_", delete=False) as tf:
        tf.write(_SMOKE_SCRIPT)
        script_path = Path(tf.name)
    try:
        run_oneshot(script_path, spec=spec, timeout=180.0, min_balance=args.min_balance, force=args.force)
    finally:
        script_path.unlink(missing_ok=True)
    print("\n=== Post-smoke active sessions check ===")
    subprocess.run([find_colab_bin(), "sessions"], check=True)
    return 0


def cmd_run_job(args: argparse.Namespace) -> int:
    spec = choose_hardware(args.task, gpu_override=args.gpu, tpu_override=args.tpu, high_mem_override=args.high_mem)
    script_path = Path(args.script).resolve()
    if not script_path.is_file():
        raise FileNotFoundError(f"Remote script not found: {script_path}")
    out_dir = Path(args.local_out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    job_name = args.session or f"is-{args.task}-{int(time.time())}"
    with tempfile.TemporaryDirectory(prefix="is_colab_job_") as tmp:
        tar_in = Path(tmp) / "inputs.tar.gz"
        packed = pack_inputs_tarball(REPO_ROOT, args.inputs, tar_in) if args.inputs else []
        if args.dry_run:
            print(f"[dry-run] session={job_name} spec={spec} files={len(packed)} script={script_path}")
            return 0
        with ColabSession(job_name, spec, keep=args.keep, min_balance=args.min_balance, force=args.force) as sess:
            if packed:
                sess.upload(tar_in, "/content/inputs.tar.gz")
                sess.exec_python(
                    "import pathlib, tarfile\n"
                    "p = pathlib.Path('/content/job'); p.mkdir(parents=True, exist_ok=True)\n"
                    "with tarfile.open('/content/inputs.tar.gz', 'r:gz') as tf: tf.extractall(p)\n"
                )
            sess.exec_file(script_path, timeout=args.timeout)
            sess.download(args.remote_out, out_dir / Path(args.remote_out).name)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_status = sub.add_parser("status", help="Show Colab balance, active sessions, and task tier table")
    p_status.set_defaults(func=cmd_status)

    p_smoke = sub.add_parser("smoke", help="Run ephemeral GPU CUDA smoke test and verify teardown")
    p_smoke.add_argument("--gpu", default="L4", help="GPU variant (default: L4)")
    p_smoke.add_argument("--tpu", default=None, help="Optional TPU variant")
    p_smoke.add_argument("--min-balance", type=float, default=DEFAULT_MIN_BALANCE)
    p_smoke.add_argument("--force", action="store_true")
    p_smoke.set_defaults(func=cmd_smoke)

    p_job = sub.add_parser("run-job", help="Pack inputs, run a remote script, download output, stop VM")
    p_job.add_argument("--task", required=True, choices=sorted(GPU_TIERS))
    p_job.add_argument("--script", required=True, help="Local Python script executed on the VM")
    p_job.add_argument("--inputs", nargs="*", default=[], help="Repo-relative paths to pack and upload")
    p_job.add_argument("--remote-out", required=True, help="Remote output file path to download")
    p_job.add_argument("--local-out", required=True, help="Local destination directory")
    p_job.add_argument("--gpu", default=None)
    p_job.add_argument("--tpu", default=None)
    p_job.add_argument("--high-mem", action="store_true", default=None)
    p_job.add_argument("--session", default=None)
    p_job.add_argument("--timeout", type=float, default=0.0)
    p_job.add_argument("--keep", action="store_true")
    p_job.add_argument("--min-balance", type=float, default=DEFAULT_MIN_BALANCE)
    p_job.add_argument("--force", action="store_true")
    p_job.add_argument("--dry-run", action="store_true")
    p_job.set_defaults(func=cmd_run_job)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
