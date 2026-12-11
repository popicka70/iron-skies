#!/usr/bin/env python3
"""Consolidate opaque untextured materials in authored landmark GLBs (Spec 0029 Step 3).

For every ``game/assets/landmarks/*.glb``, packs per-primitive PBR parameters into
compact vertex attributes so each LOD mesh has at most two surfaces/materials:
  - ``COLOR_0``    (VEC4, UNSIGNED_SHORT normalized): linear ``(r, g, b, 1.0)``
  - ``TEXCOORD_0`` (VEC2, UNSIGNED_SHORT normalized): ``(roughnessFactor, metallicFactor)``
  - Materials: ``LandmarkPackedSingle`` (``doubleSided: false``) and
               ``LandmarkPackedDouble`` (``doubleSided: true``)

Usage:
  python3 tools/optimize_landmark_glbs.py
  python3 tools/optimize_landmark_glbs.py --check
  python3 tools/optimize_landmark_glbs.py --check --verify-against-git
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LANDMARKS_DIR = ROOT / "game" / "assets" / "landmarks"

GLB_MAGIC = 0x46546C67  # "glTF"
GLB_VERSION = 2
CHUNK_JSON = 0x4E4F534A  # "JSON"
CHUNK_BIN = 0x004E4942   # "BIN\0"

FLOAT = 5126
UNSIGNED_BYTE = 5121
UNSIGNED_SHORT = 5123
UNSIGNED_INT = 5125

TYPE_COMPONENTS = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}

COMPONENT_STRUCT = {
    5120: ("b", 1),
    5121: ("B", 1),
    5122: ("h", 2),
    5123: ("H", 2),
    5125: ("I", 4),
    5126: ("f", 4),
}

TEXTURE_KEYS = {
    "baseColorTexture",
    "metallicRoughnessTexture",
    "normalTexture",
    "occlusionTexture",
    "emissiveTexture",
}

PACKED_SINGLE_NAME = "LandmarkPackedSingle"
PACKED_DOUBLE_NAME = "LandmarkPackedDouble"


def parse_glb(raw: bytes) -> tuple[dict[str, Any], bytes]:
    if len(raw) < 12:
        raise ValueError("GLB shorter than 12-byte header")
    magic, version, total_len = struct.unpack_from("<III", raw, 0)
    if magic != GLB_MAGIC or version != GLB_VERSION:
        raise ValueError(f"Invalid GLB header: magic=0x{magic:08x} version={version}")
    if total_len != len(raw):
        raise ValueError(f"GLB length mismatch: header={total_len} actual={len(raw)}")
    if total_len % 4 != 0:
        raise ValueError(f"GLB length {total_len} is not 4-byte aligned")

    offset = 12
    json_bytes: bytes | None = None
    bin_bytes = b""
    while offset < total_len:
        if offset + 8 > total_len:
            raise ValueError("Truncated GLB chunk header")
        clen, ctype = struct.unpack_from("<II", raw, offset)
        offset += 8
        if clen % 4 != 0 or offset + clen > total_len:
            raise ValueError(f"Invalid chunk length {clen} at offset {offset - 8}")
        chunk = raw[offset : offset + clen]
        offset += clen
        if ctype == CHUNK_JSON:
            if json_bytes is not None:
                raise ValueError("Duplicate JSON chunk")
            json_bytes = chunk
        elif ctype == CHUNK_BIN:
            bin_bytes = chunk
        # Ignore other valid custom chunks if any

    if json_bytes is None:
        raise ValueError("Missing JSON chunk")
    gltf = json.loads(json_bytes.decode("utf-8"))
    return gltf, bin_bytes


def build_glb(gltf: dict[str, Any], bin_data: bytes) -> bytes:
    bin_pad = (-len(bin_data)) % 4
    bin_chunk = bin_data + (b"\x00" * bin_pad)
    if bin_chunk:
        gltf["buffers"] = [{"byteLength": len(bin_chunk)}]
    else:
        gltf.pop("buffers", None)

    json_raw = json.dumps(gltf, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    json_pad = (-len(json_raw)) % 4
    json_chunk = json_raw + (b" " * json_pad)

    total_len = 12 + 8 + len(json_chunk) + (8 + len(bin_chunk) if bin_chunk else 0)
    out = bytearray()
    out += struct.pack("<III", GLB_MAGIC, GLB_VERSION, total_len)
    out += struct.pack("<II", len(json_chunk), CHUNK_JSON)
    out += json_chunk
    if bin_chunk:
        out += struct.pack("<II", len(bin_chunk), CHUNK_BIN)
        out += bin_chunk
    return bytes(out)


def read_accessor(gltf: dict[str, Any], bin_data: bytes, acc_idx: int) -> list[tuple[Any, ...]] | list[Any]:
    acc = gltf["accessors"][acc_idx]
    bv_idx = acc.get("bufferView")
    if bv_idx is None:
        raise ValueError(f"Sparse/unbacked accessor {acc_idx} unsupported")
    bv = gltf["bufferViews"][bv_idx]
    base_off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    count = acc["count"]
    comp_type = acc["componentType"]
    acc_type = acc["type"]
    num_comp = TYPE_COMPONENTS[acc_type]
    fmt_char, comp_size = COMPONENT_STRUCT[comp_type]
    elem_size = num_comp * comp_size
    stride = bv.get("byteStride", elem_size)
    if stride == elem_size and num_comp == 1:
        return list(struct.unpack_from(f"<{count}{fmt_char}", bin_data, base_off))
    if stride == elem_size:
        flat = struct.unpack_from(f"<{count * num_comp}{fmt_char}", bin_data, base_off)
        return [flat[i * num_comp : (i + 1) * num_comp] for i in range(count)]
    fmt = f"<{num_comp}{fmt_char}"
    if num_comp == 1:
        return [struct.unpack_from(fmt, bin_data, base_off + i * stride)[0] for i in range(count)]
    return [struct.unpack_from(fmt, bin_data, base_off + i * stride) for i in range(count)]


def has_any_texture(obj: Any) -> bool:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in TEXTURE_KEYS or has_any_texture(v):
                return True
    elif isinstance(obj, list):
        for v in obj:
            if has_any_texture(v):
                return True
    return False


def is_eligible_primitive(gltf: dict[str, Any], prim: dict[str, Any]) -> bool:
    if prim.get("mode", 4) != 4:
        return False
    if "targets" in prim or "extensions" in prim:
        return False
    attrs = prim.get("attributes", {})
    if set(attrs.keys()) != {"POSITION", "NORMAL"}:
        return False
    mat_idx = prim.get("material")
    if mat_idx is None:
        return False
    mat = gltf["materials"][mat_idx]
    if "extensions" in mat:
        return False
    if has_any_texture(mat):
        return False
    if mat.get("alphaMode", "OPAQUE") != "OPAQUE":
        return False
    emissive = mat.get("emissiveFactor", [0.0, 0.0, 0.0])
    if any(abs(c) > 1e-6 for c in emissive):
        return False
    return True


def is_already_packed_material(mat: dict[str, Any]) -> bool:
    return mat.get("name") in (PACKED_SINGLE_NAME, PACKED_DOUBLE_NAME)


def encode_u16_norm(val: float) -> int:
    if not math.isfinite(val):
        raise ValueError(f"Non-finite material factor {val!r}")
    return max(0, min(65535, round(val * 65535.0)))


def extract_material_params(mat: dict[str, Any]) -> tuple[bool, tuple[float, float, float], float, float]:
    double_sided = bool(mat.get("doubleSided", False))
    pbr = mat.get("pbrMetallicRoughness", {})
    bcf = pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0])
    r, g, b = float(bcf[0]), float(bcf[1]), float(bcf[2])
    rough = float(pbr.get("roughnessFactor", 1.0))
    metal = float(pbr.get("metallicFactor", 1.0))
    return double_sided, (r, g, b), rough, metal


def append_buffer_view(
    bin_out: bytearray,
    buffer_views: list[dict[str, Any]],
    payload: bytes,
    target: int,
) -> int:
    pad = (-len(bin_out)) % 4
    if pad:
        bin_out.extend(b"\x00" * pad)
    offset = len(bin_out)
    bin_out.extend(payload)
    bv_idx = len(buffer_views)
    buffer_views.append(
        {
            "buffer": 0,
            "byteOffset": offset,
            "byteLength": len(payload),
            "target": target,
        }
    )
    return bv_idx


def optimize_gltf(gltf: dict[str, Any], bin_data: bytes) -> tuple[dict[str, Any], bytes, int, int]:
    """Return (new_gltf, new_bin, mats_before, mats_after)."""
    old_mats = gltf.get("materials", [])
    mats_before = len(old_mats)

    new_bin = bytearray()
    new_bvs: list[dict[str, Any]] = []
    new_accs: list[dict[str, Any]] = []
    new_mats: list[dict[str, Any]] = []
    packed_mat_indices: dict[bool, int] = {}
    preserved_mat_map: dict[int, int] = {}

    def get_packed_mat_idx(double_sided: bool) -> int:
        if double_sided not in packed_mat_indices:
            packed_mat_indices[double_sided] = len(new_mats)
            new_mats.append(
                {
                    "name": PACKED_DOUBLE_NAME if double_sided else PACKED_SINGLE_NAME,
                    "doubleSided": double_sided,
                    "pbrMetallicRoughness": {
                        "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
                        "roughnessFactor": 1.0,
                        "metallicFactor": 0.0,
                    },
                }
            )
        return packed_mat_indices[double_sided]

    def get_preserved_mat_idx(old_idx: int) -> int:
        if old_idx not in preserved_mat_map:
            preserved_mat_map[old_idx] = len(new_mats)
            new_mats.append(old_mats[old_idx])
        return preserved_mat_map[old_idx]

    new_meshes: list[dict[str, Any]] = []

    for mesh in gltf.get("meshes", []):
        groups: dict[bool, list[dict[str, Any]]] = {False: [], True: []}
        preserved_prims: list[dict[str, Any]] = []

        for prim in mesh.get("primitives", []):
            if is_eligible_primitive(gltf, prim):
                mat = old_mats[prim["material"]]
                double_sided = bool(mat.get("doubleSided", False))
                groups[double_sided].append(prim)
            else:
                preserved_prims.append(prim)

        new_prims: list[dict[str, Any]] = []

        for double_sided in (False, True):
            prims = groups[double_sided]
            if not prims:
                continue

            pos_buf = bytearray()
            norm_buf = bytearray()
            col_buf = bytearray()
            uv_buf = bytearray()
            indices_all: list[int] = []
            vert_offset = 0
            min_xyz = [math.inf, math.inf, math.inf]
            max_xyz = [-math.inf, -math.inf, -math.inf]

            for prim in prims:
                attrs = prim["attributes"]
                pos_acc = gltf["accessors"][attrs["POSITION"]]
                norm_acc = gltf["accessors"][attrs["NORMAL"]]
                vcount = pos_acc["count"]
                if norm_acc["count"] != vcount:
                    raise ValueError("POSITION and NORMAL count mismatch")

                positions = read_accessor(gltf, bin_data, attrs["POSITION"])
                normals = read_accessor(gltf, bin_data, attrs["NORMAL"])
                if "indices" in prim:
                    prim_indices = read_accessor(gltf, bin_data, prim["indices"])
                else:
                    prim_indices = list(range(vcount))

                mat = old_mats[prim["material"]]
                if is_already_packed_material(mat):
                    # If run on an already-packed file without COLOR_0/TEXCOORD_0 check, fail loudly;
                    # eligible check requires exact {"POSITION", "NORMAL"} so already-packed files
                    # won't enter here.
                    raise ValueError("Unexpected packed material without COLOR_0/TEXCOORD_0")

                _, (r, g, b), rough, metal = extract_material_params(mat)

                for px, py, pz in positions:
                    if not (math.isfinite(px) and math.isfinite(py) and math.isfinite(pz)):
                        raise ValueError("Non-finite POSITION vertex")
                    if px < min_xyz[0]: min_xyz[0] = px
                    if py < min_xyz[1]: min_xyz[1] = py
                    if pz < min_xyz[2]: min_xyz[2] = pz
                    if px > max_xyz[0]: max_xyz[0] = px
                    if py > max_xyz[1]: max_xyz[1] = py
                    if pz > max_xyz[2]: max_xyz[2] = pz
                    pos_buf += struct.pack("<3f", px, py, pz)

                for nx, ny, nz in normals:
                    if not (math.isfinite(nx) and math.isfinite(ny) and math.isfinite(nz)):
                        raise ValueError("Non-finite NORMAL vertex")
                    norm_buf += struct.pack("<3f", nx, ny, nz)

                col_bytes = struct.pack(
                    "<4H",
                    encode_u16_norm(r),
                    encode_u16_norm(g),
                    encode_u16_norm(b),
                    65535,
                )
                uv_bytes = struct.pack(
                    "<2H",
                    encode_u16_norm(rough),
                    encode_u16_norm(metal),
                )
                col_buf += col_bytes * vcount
                uv_buf += uv_bytes * vcount

                for idx in prim_indices:
                    if idx < 0 or idx >= vcount:
                        raise ValueError(f"Index {idx} out of bounds [0, {vcount})")
                    indices_all.append(idx + vert_offset)

                vert_offset += vcount

            if len(indices_all) % 3 != 0:
                raise ValueError(f"Triangle index count {len(indices_all)} not divisible by 3")

            if vert_offset <= 65535:
                idx_comp = UNSIGNED_SHORT
                idx_bytes = struct.pack(f"<{len(indices_all)}H", *indices_all)
            else:
                idx_comp = UNSIGNED_INT
                idx_bytes = struct.pack(f"<{len(indices_all)}I", *indices_all)

            pos_bv = append_buffer_view(new_bin, new_bvs, bytes(pos_buf), 34962)
            norm_bv = append_buffer_view(new_bin, new_bvs, bytes(norm_buf), 34962)
            col_bv = append_buffer_view(new_bin, new_bvs, bytes(col_buf), 34962)
            uv_bv = append_buffer_view(new_bin, new_bvs, bytes(uv_buf), 34962)
            idx_bv = append_buffer_view(new_bin, new_bvs, idx_bytes, 34963)

            pos_acc_idx = len(new_accs)
            new_accs.append(
                {
                    "bufferView": pos_bv,
                    "componentType": FLOAT,
                    "count": vert_offset,
                    "type": "VEC3",
                    "min": [float(min_xyz[0]), float(min_xyz[1]), float(min_xyz[2])],
                    "max": [float(max_xyz[0]), float(max_xyz[1]), float(max_xyz[2])],
                }
            )
            norm_acc_idx = len(new_accs)
            new_accs.append(
                {
                    "bufferView": norm_bv,
                    "componentType": FLOAT,
                    "count": vert_offset,
                    "type": "VEC3",
                }
            )
            col_acc_idx = len(new_accs)
            new_accs.append(
                {
                    "bufferView": col_bv,
                    "componentType": UNSIGNED_SHORT,
                    "normalized": True,
                    "count": vert_offset,
                    "type": "VEC4",
                }
            )
            uv_acc_idx = len(new_accs)
            new_accs.append(
                {
                    "bufferView": uv_bv,
                    "componentType": UNSIGNED_SHORT,
                    "normalized": True,
                    "count": vert_offset,
                    "type": "VEC2",
                }
            )
            idx_acc_idx = len(new_accs)
            new_accs.append(
                {
                    "bufferView": idx_bv,
                    "componentType": idx_comp,
                    "count": len(indices_all),
                    "type": "SCALAR",
                }
            )

            new_prims.append(
                {
                    "attributes": {
                        "POSITION": pos_acc_idx,
                        "NORMAL": norm_acc_idx,
                        "COLOR_0": col_acc_idx,
                        "TEXCOORD_0": uv_acc_idx,
                    },
                    "indices": idx_acc_idx,
                    "material": get_packed_mat_idx(double_sided),
                }
            )

        for prim in preserved_prims:
            # Copy preserved ineligible primitive's buffers verbatim
            new_attrs: dict[str, int] = {}
            for attr_name, old_acc_idx in prim.get("attributes", {}).items():
                new_attrs[attr_name] = copy_accessor(
                    gltf, bin_data, old_acc_idx, 34962, new_bin, new_bvs, new_accs
                )
            preserved_prim: dict[str, Any] = {"attributes": new_attrs}
            if "indices" in prim:
                preserved_prim["indices"] = copy_accessor(
                    gltf, bin_data, prim["indices"], 34963, new_bin, new_bvs, new_accs
                )
            if "material" in prim:
                preserved_prim["material"] = get_preserved_mat_idx(prim["material"])
            if "mode" in prim:
                preserved_prim["mode"] = prim["mode"]
            if "targets" in prim:
                preserved_prim["targets"] = prim["targets"]
            new_prims.append(preserved_prim)

        new_mesh = dict(mesh)
        new_mesh["primitives"] = new_prims
        new_meshes.append(new_mesh)

    new_gltf = dict(gltf)
    new_gltf["meshes"] = new_meshes
    new_gltf["materials"] = new_mats
    new_gltf["accessors"] = new_accs
    new_gltf["bufferViews"] = new_bvs

    return new_gltf, bytes(new_bin), mats_before, len(new_mats)


def copy_accessor(
    old_gltf: dict[str, Any],
    old_bin: bytes,
    old_acc_idx: int,
    target: int,
    new_bin: bytearray,
    new_bvs: list[dict[str, Any]],
    new_accs: list[dict[str, Any]],
) -> int:
    acc = old_gltf["accessors"][old_acc_idx]
    bv = old_gltf["bufferViews"][acc["bufferView"]]
    count = acc["count"]
    num_comp = TYPE_COMPONENTS[acc["type"]]
    _, comp_size = COMPONENT_STRUCT[acc["componentType"]]
    elem_size = num_comp * comp_size
    stride = bv.get("byteStride", elem_size)
    base_off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    if stride == elem_size:
        payload = old_bin[base_off : base_off + count * elem_size]
    else:
        buf = bytearray()
        for i in range(count):
            s = base_off + i * stride
            buf += old_bin[s : s + elem_size]
        payload = bytes(buf)
    bv_idx = append_buffer_view(new_bin, new_bvs, payload, target)
    new_acc = dict(acc)
    new_acc["bufferView"] = bv_idx
    new_acc.pop("byteOffset", None)
    idx = len(new_accs)
    new_accs.append(new_acc)
    return idx


def is_packed_glb(gltf: dict[str, Any]) -> bool:
    mats = gltf.get("materials", [])
    if not mats:
        return False
    return all(is_already_packed_material(m) for m in mats)


def compute_mesh_stats(
    gltf: dict[str, Any], bin_data: bytes
) -> list[tuple[int, list[float], list[float]]]:
    stats: list[tuple[int, list[float], list[float]]] = []
    for mesh in gltf.get("meshes", []):
        tris = 0
        mn = [math.inf, math.inf, math.inf]
        mx = [-math.inf, -math.inf, -math.inf]
        for prim in mesh.get("primitives", []):
            pos_acc = gltf["accessors"][prim["attributes"]["POSITION"]]
            if "indices" in prim:
                tris += gltf["accessors"][prim["indices"]]["count"] // 3
            else:
                tris += pos_acc["count"] // 3
            positions = read_accessor(gltf, bin_data, prim["attributes"]["POSITION"])
            for x, y, z in positions:
                if x < mn[0]: mn[0] = x
                if y < mn[1]: mn[1] = y
                if z < mn[2]: mn[2] = z
                if x > mx[0]: mx[0] = x
                if y > mx[1]: mx[1] = y
                if z > mx[2]: mx[2] = z
        stats.append((tris, mn, mx))
    return stats


def read_git_head_glb(rel_path: str, git_ref: str = "HEAD") -> bytes:
    proc = subprocess.run(
        ["git", "show", f"{git_ref}:{rel_path}"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    raw = proc.stdout
    if raw.startswith(b"version https://git-lfs.github.com/spec/v1"):
        smudge = subprocess.run(
            ["git", "lfs", "smudge"],
            cwd=ROOT,
            input=raw,
            capture_output=True,
            check=True,
        )
        return smudge.stdout
    return raw


def check_glb(path: Path, verify_git: bool, git_ref: str = "HEAD") -> list[str]:
    errors: list[str] = []
    raw = path.read_bytes()
    try:
        gltf, bin_data = parse_glb(raw)
    except Exception as exc:
        return [f"{path.name}: GLB parse failed: {exc}"]

    nodes = gltf.get("nodes", [])
    node_names = {n.get("name") for n in nodes}
    if not {"LOD0", "LOD1", "LOD2"}.issubset(node_names):
        errors.append(f"{path.name}: missing LOD0/LOD1/LOD2 nodes (got {sorted(node_names)})")
    extra_nodes = node_names - {"LOD0", "LOD1", "LOD2", "Grade"}
    if extra_nodes:
        errors.append(f"{path.name}: unexpected nodes {sorted(extra_nodes)}")

    mats = gltf.get("materials", [])
    if len(mats) == 0 or len(mats) > 2:
        errors.append(f"{path.name}: expected 1..2 materials, got {len(mats)}")
    for idx, mat in enumerate(mats):
        name = mat.get("name")
        if name not in (PACKED_SINGLE_NAME, PACKED_DOUBLE_NAME):
            errors.append(f"{path.name}: material[{idx}] has unexpected name {name!r}")
            continue
        expected_ds = name == PACKED_DOUBLE_NAME
        if bool(mat.get("doubleSided", False)) != expected_ds:
            errors.append(f"{path.name}: material[{idx}] ({name}) doubleSided mismatch")
        pbr = mat.get("pbrMetallicRoughness", {})
        if pbr.get("baseColorFactor") != [1.0, 1.0, 1.0, 1.0]:
            errors.append(f"{path.name}: material[{idx}] baseColorFactor != [1,1,1,1]")
        if pbr.get("roughnessFactor") != 1.0 or pbr.get("metallicFactor") != 0.0:
            errors.append(f"{path.name}: material[{idx}] roughness/metallic != 1.0/0.0")

    meshes = gltf.get("meshes", [])
    if len(meshes) != 3:
        errors.append(f"{path.name}: expected 3 meshes, got {len(meshes)}")

    for mi, mesh in enumerate(meshes):
        prims = mesh.get("primitives", [])
        if not prims or len(prims) > 2:
            errors.append(f"{path.name}: mesh[{mi}] expected 1..2 primitives, got {len(prims)}")
        for pi, prim in enumerate(prims):
            attrs = prim.get("attributes", {})
            for req in ("POSITION", "NORMAL", "COLOR_0", "TEXCOORD_0"):
                if req not in attrs:
                    errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] missing {req}")
            if "indices" not in prim:
                errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] missing indices")
                continue
            if len(attrs) != 4:
                continue

            pos_acc = gltf["accessors"][attrs["POSITION"]]
            vcount = pos_acc["count"]
            col_acc = gltf["accessors"][attrs["COLOR_0"]]
            uv_acc = gltf["accessors"][attrs["TEXCOORD_0"]]
            idx_acc = gltf["accessors"][prim["indices"]]

            if (
                col_acc["type"] != "VEC4"
                or col_acc["componentType"] != UNSIGNED_SHORT
                or col_acc.get("normalized") is not True
                or col_acc["count"] != vcount
            ):
                errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] invalid COLOR_0 accessor")
            if (
                uv_acc["type"] != "VEC2"
                or uv_acc["componentType"] != UNSIGNED_SHORT
                or uv_acc.get("normalized") is not True
                or uv_acc["count"] != vcount
            ):
                errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] invalid TEXCOORD_0 accessor")

            expected_idx_type = UNSIGNED_SHORT if vcount <= 65535 else UNSIGNED_INT
            if idx_acc["componentType"] != expected_idx_type:
                errors.append(
                    f"{path.name}: mesh[{mi}].prim[{pi}] index componentType={idx_acc['componentType']} "
                    f"expected {expected_idx_type} for vcount={vcount}"
                )

            positions = read_accessor(gltf, bin_data, attrs["POSITION"])
            normals = read_accessor(gltf, bin_data, attrs["NORMAL"])
            colors = read_accessor(gltf, bin_data, attrs["COLOR_0"])
            uvs = read_accessor(gltf, bin_data, attrs["TEXCOORD_0"])
            indices = read_accessor(gltf, bin_data, prim["indices"])

            mn = [math.inf, math.inf, math.inf]
            mx = [-math.inf, -math.inf, -math.inf]
            for x, y, z in positions:
                if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
                    errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] non-finite POSITION")
                    break
                if x < mn[0]: mn[0] = x
                if y < mn[1]: mn[1] = y
                if z < mn[2]: mn[2] = z
                if x > mx[0]: mx[0] = x
                if y > mx[1]: mx[1] = y
                if z > mx[2]: mx[2] = z

            acc_min = pos_acc.get("min")
            acc_max = pos_acc.get("max")
            if acc_min is None or acc_max is None:
                errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] missing POSITION min/max")
            else:
                for k in range(3):
                    if abs(acc_min[k] - mn[k]) > 1e-5 or abs(acc_max[k] - mx[k]) > 1e-5:
                        errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] POSITION min/max mismatch")
                        break

            for nx, ny, nz in normals:
                if not (math.isfinite(nx) and math.isfinite(ny) and math.isfinite(nz)):
                    errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] non-finite NORMAL")
                    break
            for r, g, b, a in colors:
                if not (0 <= r <= 65535 and 0 <= g <= 65535 and 0 <= b <= 65535 and 0 <= a <= 65535):
                    errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] out-of-range COLOR_0")
                    break
            for u, v in uvs:
                if not (0 <= u <= 65535 and 0 <= v <= 65535):
                    errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] out-of-range TEXCOORD_0")
                    break
            if any(idx < 0 or idx >= vcount for idx in indices):
                errors.append(f"{path.name}: mesh[{mi}].prim[{pi}] index out of range")

    if verify_git and not errors:
        rel_path = path.relative_to(ROOT).as_posix()
        try:
            orig_raw = read_git_head_glb(rel_path, git_ref)
            orig_gltf, orig_bin = parse_glb(orig_raw)
        except Exception as exc:
            errors.append(f"{path.name}: failed reading git HEAD GLB: {exc}")
            return errors

        if orig_gltf.get("nodes") != gltf.get("nodes"):
            errors.append(f"{path.name}: nodes differ from HEAD")
        if orig_gltf.get("scenes") != gltf.get("scenes"):
            errors.append(f"{path.name}: scenes differ from HEAD")

        old_stats = compute_mesh_stats(orig_gltf, orig_bin)
        new_stats = compute_mesh_stats(gltf, bin_data)
        if len(old_stats) != len(new_stats):
            errors.append(f"{path.name}: mesh count mismatch vs HEAD")
        else:
            for mi, ((ot, omn, omx), (nt, nmn, nmx)) in enumerate(zip(old_stats, new_stats)):
                if ot != nt:
                    errors.append(f"{path.name}: mesh[{mi}] triangles {nt} != HEAD {ot}")
                for k in range(3):
                    if abs(omn[k] - nmn[k]) > 1e-5 or abs(omx[k] - nmx[k]) > 1e-5:
                        errors.append(f"{path.name}: mesh[{mi}] AABB mismatch vs HEAD")
                        break

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate packed GLBs without modifying")
    parser.add_argument(
        "--verify-against-git",
        action="store_true",
        help="Verify triangle counts, AABBs, nodes, and scenes against HEAD",
    )
    parser.add_argument(
        "--git-ref",
        default="HEAD",
        help="Git ref to compare against when --verify-against-git is set (default HEAD)",
    )
    args = parser.parse_args()

    glb_paths = sorted(LANDMARKS_DIR.glob("*.glb"))
    if not glb_paths:
        print(f"No .glb files found under {LANDMARKS_DIR}", file=sys.stderr)
        return 1

    if args.check or args.verify_against_git:
        all_errors: list[str] = []
        total_mats = 0
        total_bytes = 0
        for path in glb_paths:
            total_bytes += path.stat().st_size
            raw = path.read_bytes()
            gltf, _ = parse_glb(raw)
            total_mats += len(gltf.get("materials", []))
            all_errors.extend(check_glb(path, verify_git=args.verify_against_git, git_ref=args.git_ref))
        if all_errors:
            for err in all_errors[:50]:
                print(f"ERROR: {err}", file=sys.stderr)
            if len(all_errors) > 50:
                print(f"... and {len(all_errors) - 50} more errors", file=sys.stderr)
            return 1
        mode = "check + verify-against-git" if args.verify_against_git else "check"
        print(
            f"OK ({mode}): {len(glb_paths)} GLBs, {total_mats} materials, "
            f"{total_bytes / (1024 * 1024):.2f} MiB"
        )
        return 0

    bytes_before = 0
    bytes_after = 0
    mats_before_total = 0
    mats_after_total = 0
    packed_count = 0
    skipped_already = 0

    for path in glb_paths:
        raw = path.read_bytes()
        bytes_before += len(raw)
        gltf, bin_data = parse_glb(raw)
        if is_packed_glb(gltf):
            skipped_already += 1
            bytes_after += len(raw)
            mats_before_total += len(gltf.get("materials", []))
            mats_after_total += len(gltf.get("materials", []))
            continue

        new_gltf, new_bin, mb, ma = optimize_gltf(gltf, bin_data)
        out_bytes = build_glb(new_gltf, new_bin)
        tmp = path.with_suffix(".glb.tmp")
        tmp.write_bytes(out_bytes)
        os.replace(tmp, path)
        bytes_after += len(out_bytes)
        mats_before_total += mb
        mats_after_total += ma
        packed_count += 1

    print(
        f"Optimized {packed_count} GLBs (skipped {skipped_already} already packed): "
        f"materials {mats_before_total} -> {mats_after_total}, "
        f"size {bytes_before / (1024 * 1024):.2f} MiB -> {bytes_after / (1024 * 1024):.2f} MiB"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
