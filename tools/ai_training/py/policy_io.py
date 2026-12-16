"""Binary I/O for Iron Skies policy files (ISPN v1) and BC datasets (ISBC v1).

Matches ``src/IronSkies.FlightModel/Ai/PolicyNetwork.cs`` byte-for-byte.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
from typing import Iterable

import numpy as np

ISPN_MAGIC = b"ISPN"
ISPN_VERSION = 1
ISBC_MAGIC = 0x43425349  # "ISBC" little-endian
FLAG_HAS_INPUT_NORM = 1

ACT_LINEAR = 0
ACT_TANH = 1
ACT_RELU = 2

FNV64_OFFSET = 0xCBF29CE484222325
FNV64_PRIME = 0x100000001B3
MASK64 = 0xFFFFFFFFFFFFFFFF


def fnv1a64(data: bytes | bytearray | memoryview) -> int:
    """Compute unsigned 64-bit FNV-1a checksum matching C# PolicyNetwork.ComputeFnv1a64."""
    h = FNV64_OFFSET
    for b in data:
        h ^= b
        h = (h * FNV64_PRIME) & MASK64
    return h


@dataclass
class PolicyLayerData:
    in_dim: int
    out_dim: int
    activation: int
    weights: np.ndarray  # shape (out_dim, in_dim), float64 row-major
    biases: np.ndarray   # shape (out_dim,), float64


@dataclass
class PolicyData:
    obs_dim: int
    act_dim: int
    layers: list[PolicyLayerData]
    obs_mean: np.ndarray | None = None
    obs_inv_std: np.ndarray | None = None
    aircraft_data_hash: int = 0


def save_ispn(path: str | Path, policy: PolicyData) -> Path:
    """Serialize PolicyData to an ISPN v1 binary file with trailing FNV-1a64 checksum."""
    has_norm = policy.obs_mean is not None and policy.obs_inv_std is not None
    if (policy.obs_mean is None) != (policy.obs_inv_std is None):
        raise ValueError("obs_mean and obs_inv_std must both be set or both None")
    flags = FLAG_HAS_INPUT_NORM if has_norm else 0

    expected_in = policy.obs_dim
    for i, layer in enumerate(policy.layers):
        if layer.in_dim != expected_in:
            raise ValueError(f"Layer {i} in_dim={layer.in_dim} != expected {expected_in}")
        w = np.asarray(layer.weights, dtype="<f8")
        b = np.asarray(layer.biases, dtype="<f8")
        if w.shape != (layer.out_dim, layer.in_dim):
            raise ValueError(f"Layer {i} weight shape {w.shape} != ({layer.out_dim}, {layer.in_dim})")
        if b.shape != (layer.out_dim,):
            raise ValueError(f"Layer {i} bias shape {b.shape} != ({layer.out_dim},)")
        if not np.all(np.isfinite(w)) or not np.all(np.isfinite(b)):
            raise ValueError(f"Layer {i} contains non-finite weights or biases")
        expected_in = layer.out_dim
    if expected_in != policy.act_dim:
        raise ValueError(f"Final layer out_dim={expected_in} != act_dim={policy.act_dim}")

    chunks: list[bytes] = [
        struct.pack(
            "<4sIIIIIQ",
            ISPN_MAGIC,
            ISPN_VERSION,
            policy.obs_dim,
            policy.act_dim,
            len(policy.layers),
            flags,
            int(policy.aircraft_data_hash) & MASK64,
        )
    ]

    if has_norm:
        mean = np.asarray(policy.obs_mean, dtype="<f8")
        inv_std = np.asarray(policy.obs_inv_std, dtype="<f8")
        if mean.shape != (policy.obs_dim,) or inv_std.shape != (policy.obs_dim,):
            raise ValueError("Normalization vector lengths must equal obs_dim")
        if not np.all(np.isfinite(mean)) or not np.all(np.isfinite(inv_std)):
            raise ValueError("Normalization vectors must be finite")
        chunks.append(mean.tobytes())
        chunks.append(inv_std.tobytes())

    for layer in policy.layers:
        w = np.ascontiguousarray(layer.weights, dtype="<f8")
        b = np.ascontiguousarray(layer.biases, dtype="<f8")
        chunks.append(struct.pack("<III", layer.in_dim, layer.out_dim, layer.activation))
        chunks.append(w.tobytes())
        chunks.append(b.tobytes())

    payload = b"".join(chunks)
    checksum = fnv1a64(payload)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(payload + struct.pack("<Q", checksum))
    return out


def load_ispn(path: str | Path) -> PolicyData:
    """Load and checksum-verify an ISPN v1 binary file."""
    raw = Path(path).read_bytes()
    if len(raw) < 40:
        raise ValueError("ISPN file too short")
    magic, version, obs_dim, act_dim, layer_count, flags, data_hash = struct.unpack_from("<4sIIIIIQ", raw, 0)
    if magic != ISPN_MAGIC:
        raise ValueError(f"Bad ISPN magic: {magic!r}")
    if version != ISPN_VERSION:
        raise ValueError(f"Unsupported ISPN version: {version}")
    if flags & ~FLAG_HAS_INPUT_NORM:
        raise ValueError(f"Unsupported ISPN flags: {flags:#x}")

    payload_end = len(raw) - 8
    stored_sum = struct.unpack_from("<Q", raw, payload_end)[0]
    computed_sum = fnv1a64(memoryview(raw)[:payload_end])
    if stored_sum != computed_sum:
        raise ValueError(f"ISPN checksum mismatch: {stored_sum:#018x} != {computed_sum:#018x}")

    offset = 32
    obs_mean = None
    obs_inv_std = None
    if flags & FLAG_HAS_INPUT_NORM:
        nbytes = obs_dim * 8
        obs_mean = np.frombuffer(raw, dtype="<f8", count=obs_dim, offset=offset).copy()
        offset += nbytes
        obs_inv_std = np.frombuffer(raw, dtype="<f8", count=obs_dim, offset=offset).copy()
        offset += nbytes

    layers: list[PolicyLayerData] = []
    for _ in range(layer_count):
        in_dim, out_dim, act = struct.unpack_from("<III", raw, offset)
        offset += 12
        w_count = out_dim * in_dim
        w = np.frombuffer(raw, dtype="<f8", count=w_count, offset=offset).reshape(out_dim, in_dim).copy()
        offset += w_count * 8
        b = np.frombuffer(raw, dtype="<f8", count=out_dim, offset=offset).copy()
        offset += out_dim * 8
        layers.append(PolicyLayerData(in_dim=in_dim, out_dim=out_dim, activation=act, weights=w, biases=b))

    if offset != payload_end:
        raise ValueError(f"Trailing bytes in ISPN payload: {payload_end - offset}")

    return PolicyData(
        obs_dim=obs_dim,
        act_dim=act_dim,
        layers=layers,
        obs_mean=obs_mean,
        obs_inv_std=obs_inv_std,
        aircraft_data_hash=data_hash,
    )


def forward_ispn(policy: PolicyData, obs: np.ndarray) -> np.ndarray:
    """Pure-NumPy float64 forward pass matching PolicyNetwork.Evaluate."""
    x = np.asarray(obs, dtype=np.float64)
    squeeze = x.ndim == 1
    if squeeze:
        x = x[None, :]
    x = np.where(np.isfinite(x), x, 0.0)
    if policy.obs_mean is not None and policy.obs_inv_std is not None:
        x = np.clip((x - policy.obs_mean) * policy.obs_inv_std, -10.0, 10.0)

    for layer in policy.layers:
        x = x @ layer.weights.T + layer.biases
        if layer.activation == ACT_TANH:
            x = np.tanh(x)
        elif layer.activation == ACT_RELU:
            x = np.maximum(x, 0.0)
    return x[0] if squeeze else x


def load_bc_dataset(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    """Load an ISBC v1 behavioral-cloning dataset written by TrainingEnv --export-bc."""
    raw = Path(path).read_bytes()
    if len(raw) < 16:
        raise ValueError("ISBC file too small")
    magic, count, obs_dim, act_dim = struct.unpack_from("<IIII", raw, 0)
    if magic != ISBC_MAGIC:
        raise ValueError(f"Bad ISBC magic: {magic:#x}")
    obs_bytes = count * obs_dim * 4
    act_bytes = count * act_dim * 4
    expected = 16 + obs_bytes + act_bytes
    if len(raw) != expected:
        raise ValueError(f"ISBC byte length mismatch: {len(raw)} != {expected}")
    obs = np.frombuffer(raw, dtype="<f4", count=count * obs_dim, offset=16).reshape(count, obs_dim).copy()
    act = np.frombuffer(raw, dtype="<f4", count=count * act_dim, offset=16 + obs_bytes).reshape(count, act_dim).copy()
    return obs, act
