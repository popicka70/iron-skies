"""Regression tests for aircraft model registry and Godot extracted sidecar texture sync.

Guards against two systemic fleet-audit defects:
1. Aircraft missing from ``tools/blender/validate_aircraft.py`` ``REQUIRED_NODES``
   (or missing declared contract nodes in ``*_lod0.glb``).
2. Stale committed Godot extracted sidecar PNGs (``model/<id>_lod0_*.png`` when
   ``gltf/embedded_image_handling=1``) diverging from the embedded textures inside
   ``<id>_lod0.glb`` after a GLB rebuild/re-bake.

Run: python3 -m unittest tests/python/test_aircraft_model_integrity.py
"""

from __future__ import annotations

import ast
import io
import json
import struct
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import aircraft_texture_import  # noqa: E402

AIRCRAFT_ROOT = ROOT / "game" / "assets" / "aircraft"
VALIDATE_SCRIPT = ROOT / "tools" / "blender" / "validate_aircraft.py"

# Benign PNG re-encode rounding across clean bombers stays <= 0.08 MAD / <= 0.2% px > 4,
# while stale UV-atlas sidecars diverge by 0.39..32+ MAD and 6%..86% px > 4.
MAX_BENIGN_MAD = 1.0
MAX_BENIGN_PCT_DIFF_GT_4 = 1.0


def _load_required_nodes() -> dict[str, list[str]]:
    """Parse REQUIRED_NODES from validate_aircraft.py without importing bpy."""
    tree = ast.parse(VALIDATE_SCRIPT.read_text(encoding="utf-8"), filename=str(VALIDATE_SCRIPT))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "REQUIRED_NODES":
                    value = ast.literal_eval(node.value)
                    if isinstance(value, dict):
                        return value
    raise AssertionError(f"REQUIRED_NODES dict not found in {VALIDATE_SCRIPT}")


def _read_glb_chunks(glb_path: Path) -> tuple[dict, bytes]:
    data = glb_path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise AssertionError(f"Invalid GLB header: {glb_path}")
    json_len, json_type = struct.unpack_from("<II", data, 12)
    if json_type != 0x4E4F534A:  # "JSON"
        raise AssertionError(f"Missing JSON chunk in {glb_path}")
    gltf = json.loads(data[20 : 20 + json_len].decode("utf-8"))
    bin_offset = 20 + json_len
    bin_data = b""
    if bin_offset + 8 <= len(data):
        bin_len, bin_type = struct.unpack_from("<II", data, bin_offset)
        if bin_type == 0x004E4942:  # "BIN\0"
            bin_data = data[bin_offset + 8 : bin_offset + 8 + bin_len]
    return gltf, bin_data


def _read_embedded_image_handling(import_path: Path) -> str | None:
    if not import_path.is_file():
        return None
    for line in import_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("gltf/embedded_image_handling="):
            return line.split("=", 1)[1].strip()
    return None


def _shipped_aircraft_ids() -> list[str]:
    return sorted(
        path.parent.name
        for path in AIRCRAFT_ROOT.glob("*/aircraft.json")
        if path.is_file()
    )


class AircraftModelIntegrityTests(unittest.TestCase):
    def test_all_shipped_aircraft_registered_in_validate_aircraft_required_nodes(self) -> None:
        aircraft_ids = _shipped_aircraft_ids()
        self.assertGreaterEqual(len(aircraft_ids), 33)

        required_nodes = _load_required_nodes()
        missing_ids = [aid for aid in aircraft_ids if aid not in required_nodes]
        self.assertEqual(
            missing_ids,
            [],
            f"Aircraft missing from REQUIRED_NODES in {VALIDATE_SCRIPT.relative_to(ROOT)}: {missing_ids}",
        )

        missing_contract_nodes: list[str] = []
        for aid in aircraft_ids:
            req = required_nodes[aid]
            self.assertTrue(req, f"REQUIRED_NODES[{aid!r}] must not be empty")
            glb_path = AIRCRAFT_ROOT / aid / "model" / f"{aid}_lod0.glb"
            self.assertTrue(glb_path.is_file(), f"Missing LOD0 GLB: {glb_path}")
            gltf, _ = _read_glb_chunks(glb_path)
            glb_names = {node.get("name", "") for node in gltf.get("nodes", [])}
            absent = [name for name in req if name not in glb_names]
            if absent:
                missing_contract_nodes.append(f"{aid}: missing {absent}")

        self.assertEqual(
            missing_contract_nodes,
            [],
            "LOD0 GLB contract-node mismatches:\n  " + "\n  ".join(missing_contract_nodes),
        )

    def test_every_lod0_sidecar_import_has_its_texture(self) -> None:
        """Godot never restores a deleted sidecar while the md5 in its .import still matches.

        The scene then carries that texture uncompressed instead of the BPTC import.
        """
        orphans = [
            str(path.relative_to(AIRCRAFT_ROOT))
            for path in sorted(AIRCRAFT_ROOT.glob("*/model/*_lod0_*.png.import"))
            if not path.with_suffix("").exists()
        ]
        self.assertEqual(orphans, [], "extracted textures missing next to their .import files")

    def test_no_committed_lod0_sidecar_textures_diverge_from_embedded_glb(self) -> None:
        aircraft_ids = _shipped_aircraft_ids()
        stale_reports: list[str] = []

        for aid in aircraft_ids:
            model_dir = AIRCRAFT_ROOT / aid / "model"
            glb_path = model_dir / f"{aid}_lod0.glb"
            import_path = model_dir / f"{aid}_lod0.glb.import"
            handling = _read_embedded_image_handling(import_path)
            if handling != "1":
                continue

            prefix = f"{aid}_lod0_"
            sidecars = sorted(model_dir.glob(f"{prefix}*.png"))
            if not sidecars:
                continue

            gltf, bin_data = _read_glb_chunks(glb_path)
            buffer_views = gltf.get("bufferViews", [])
            embedded_by_name: dict[str, bytes] = {}
            for img in gltf.get("images", []):
                name = img.get("name", "")
                bv_idx = img.get("bufferView")
                if not name or bv_idx is None:
                    continue
                bv = buffer_views[bv_idx]
                offset = bv.get("byteOffset", 0)
                length = bv["byteLength"]
                embedded_by_name[name] = bin_data[offset : offset + length]

            for sidecar_path in sidecars:
                key = sidecar_path.name[len(prefix) : -4]
                embedded_bytes = embedded_by_name.get(key)
                if embedded_bytes is None:
                    stale_reports.append(
                        f"{aid}/{sidecar_path.name}: no embedded image named {key!r} in {glb_path.name} "
                        f"(available: {sorted(embedded_by_name)})"
                    )
                    continue

                sidecar_bytes = sidecar_path.read_bytes()
                if sidecar_bytes == embedded_bytes:
                    continue

                sc_arr = np.asarray(Image.open(io.BytesIO(sidecar_bytes)).convert("RGBA"), dtype=np.int16)
                em_arr = np.asarray(Image.open(io.BytesIO(embedded_bytes)).convert("RGBA"), dtype=np.int16)
                if sc_arr.shape != em_arr.shape:
                    stale_reports.append(
                        f"{aid}/{sidecar_path.name}: shape mismatch sidecar={sc_arr.shape} vs glb={em_arr.shape}"
                    )
                    continue

                abs_diff = np.abs(sc_arr - em_arr)
                mad = float(abs_diff.mean())
                pct_gt_4 = float((abs_diff.max(axis=2) > 4).mean() * 100.0)
                if mad > MAX_BENIGN_MAD or pct_gt_4 > MAX_BENIGN_PCT_DIFF_GT_4:
                    stale_reports.append(
                        f"{aid}/{sidecar_path.name}: STALE vs embedded GLB texture "
                        f"(mad={mad:.2f}, px>4={pct_gt_4:.1f}%)"
                    )

        self.assertEqual(
            stale_reports,
            [],
            "Stale Godot extracted sidecar PNG(s) detected (delete model/<id>_lod0_*.png{,.import} "
            "and run `godot --headless --path game --import`):\n  " + "\n  ".join(stale_reports),
        )

    def test_exterior_textures_are_gpu_compressed(self) -> None:
        self.assertEqual(
            [path.name for path in aircraft_texture_import.wrong_files()],
            [],
            "run python3 tools/aircraft_texture_import.py, then import again",
        )

    def test_all_aircraft_lods_preserve_propeller_contract_and_blade_nodes(self) -> None:
        """LOD1 and LOD2 must carry the same Propeller* nodes and blade children as LOD0 so
        AircraftVisual can hide blades and spin hubs across all LODs without frozen distant props."""
        prop_names = {
            "Propeller", "PropellerL", "PropellerR",
            "PropellerL1", "PropellerR1", "PropellerL2", "PropellerR2",
        }
        direct_thrust = {"ar234-b2", "ho229-v3", "me262-a1a", "me163-b1a"}

        def extract_props(glb_path: Path) -> dict[str, tuple[list[float], list[str]]]:
            gltf, _ = _read_glb_chunks(glb_path)
            nodes = gltf.get("nodes", [])
            out: dict[str, tuple[list[float], list[str]]] = {}
            for node in nodes:
                name = node.get("name", "")
                if name in prop_names:
                    children = sorted(nodes[c].get("name", "") for c in node.get("children", []))
                    out[name] = (node.get("translation", [0.0, 0.0, 0.0]), children)
            return out

        def is_blade_name(name: str) -> bool:
            low = name.lower()
            return "blade" in low or "tip" in low

        failures: list[str] = []
        for aid in _shipped_aircraft_ids():
            model_dir = AIRCRAFT_ROOT / aid / "model"
            lod0_path = model_dir / f"{aid}_lod0.glb"
            lod0_props = extract_props(lod0_path)
            if not lod0_props:
                failures.append(f"{aid}: LOD0 has no Propeller* nodes")
                continue

            for lod in (1, 2):
                lod_path = model_dir / f"{aid}_lod{lod}.glb"
                if not lod_path.is_file():
                    failures.append(f"{aid}: missing {lod_path.name}")
                    continue
                lod_props = extract_props(lod_path)
                if set(lod_props.keys()) != set(lod0_props.keys()):
                    failures.append(
                        f"{aid} LOD{lod}: Propeller* mismatch {sorted(lod_props)} vs LOD0 {sorted(lod0_props)}"
                    )
                    continue
                for pname, (t0, ch0) in lod0_props.items():
                    t_lod, ch_lod = lod_props[pname]
                    if ch_lod != ch0:
                        failures.append(f"{aid} LOD{lod} {pname}: children {ch_lod} != LOD0 {ch0}")
                    if any(abs(a - b) > 1e-3 for a, b in zip(t0, t_lod)):
                        failures.append(f"{aid} LOD{lod} {pname}: translation {t_lod} != LOD0 {t0}")
                    if aid not in direct_thrust and aid != "spitfire-mk9":
                        if not any(is_blade_name(c) for c in ch_lod):
                            failures.append(
                                f"{aid} LOD{lod} {pname}: no blade child matched by blade/tip in {ch_lod}"
                            )

        self.assertEqual(failures, [], "Multi-LOD propeller parity failures:\n  " + "\n  ".join(failures))

    def test_all_shipped_aircraft_have_exterior_pilot(self) -> None:
        """All 54 shipped aircraft must provide an exterior pilot (either separate
        `<id>_pilot.glb` + `<id>_pilot_lod1.glb` registered in `ShowcasePilotAircraft`
        within triangle budgets, or embedded pilot geometry in `<id>_lod0.glb`), and
        `a6m2`/`he177` must not carry legacy cylinder-stub pilots."""
        av_text = (ROOT / "game" / "scripts" / "AircraftVisual.cs").read_text(encoding="utf-8")
        marker = "ShowcasePilotAircraft = new(StringComparer.Ordinal)"
        pos = av_text.index(marker)
        block = av_text[av_text.index("{", pos) + 1 : av_text.index("};", pos)]
        showcase_ids = set(ast.literal_eval("[" + block + "]"))

        def glb_tris(path: Path) -> int:
            gltf, _ = _read_glb_chunks(path)
            total = 0
            for mesh in gltf.get("meshes", []):
                for prim in mesh.get("primitives", []):
                    if "indices" in prim:
                        total += gltf["accessors"][prim["indices"]]["count"] // 3
                    else:
                        total += gltf["accessors"][prim["attributes"]["POSITION"]]["count"] // 3
            return total

        failures: list[str] = []
        for aid in _shipped_aircraft_ids():
            model_dir = AIRCRAFT_ROOT / aid / "model"
            p0 = model_dir / f"{aid}_pilot.glb"
            p1 = model_dir / f"{aid}_pilot_lod1.glb"
            if aid in showcase_ids:
                if not p0.is_file() or not p1.is_file():
                    failures.append(f"{aid}: in ShowcasePilotAircraft but missing pilot GLB(s)")
                    continue
                t0 = glb_tris(p0)
                t1 = glb_tris(p1)
                if t0 <= 0 or t0 > 8000:
                    failures.append(f"{aid}: {p0.name} tris={t0} outside 1..8000")
                if t1 <= 0 or t1 > 2500:
                    failures.append(f"{aid}: {p1.name} tris={t1} outside 1..2500")
            else:
                if p0.is_file() or p1.is_file():
                    failures.append(f"{aid}: has separate pilot GLB but missing from ShowcasePilotAircraft")
                gltf, _ = _read_glb_chunks(model_dir / f"{aid}_lod0.glb")
                names = [n.get("name", "").lower() for n in gltf.get("nodes", [])]
                mats = [m.get("name", "").lower() for m in gltf.get("materials", [])]
                has_pilot = any("pilot" in x or "extcrew" in x for x in names) or any(
                    any(tok in m for tok in ("pilot", "pilotskin", "pilotflightsuit")) for m in mats
                )
                if not has_pilot:
                    failures.append(f"{aid}: no separate pilot GLB and no embedded pilot in {aid}_lod0.glb")

        # Verify legacy cylinder stubs were removed from builders and LOD0/1/2 GLBs.
        for aid in ("a6m2", "he177"):
            builder_src = (ROOT / "tools" / "blender" / f"build_{aid}.py").read_text(encoding="utf-8")
            for stub in ("LegacyPilotTorso", "LegacyPilotHead", "LegacyObsTorso", "LegacyObsHead"):
                if stub in builder_src:
                    failures.append(f"build_{aid}.py still contains {stub}")
            for lod in (0, 1, 2):
                gltf, bin_data = _read_glb_chunks(AIRCRAFT_ROOT / aid / "model" / f"{aid}_lod{lod}.glb")
                mats = [m.get("name", "") for m in gltf.get("materials", [])]
                for mat_name in ("pilot_suit", "pilot_helmet"):
                    if mat_name in mats:
                        failures.append(f"{aid}_lod{lod}.glb still contains material {mat_name}")
                for node in gltf.get("nodes", []):
                    if node.get("name") == "CanopyFrameLegacy":
                        mesh = gltf["meshes"][node["mesh"]]
                        if not mesh["primitives"]:
                            failures.append(f"{aid}_lod{lod}.glb CanopyFrameLegacy has no primitives")
                        if lod > 0:
                            pr = mesh["primitives"][0]
                            acc = gltf["accessors"][pr["attributes"]["POSITION"]]
                            idx_acc = gltf["accessors"][pr["indices"]]
                            bv = gltf["bufferViews"][acc["bufferView"]]
                            ibv = gltf["bufferViews"][idx_acc["bufferView"]]
                            off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
                            ioff = ibv.get("byteOffset", 0) + idx_acc.get("byteOffset", 0)
                            pos = np.frombuffer(bin_data, dtype=np.float32, count=acc["count"] * 3, offset=off).reshape((-1, 3))
                            idx = np.frombuffer(bin_data, dtype=np.uint16, count=idx_acc["count"], offset=ioff).reshape((-1, 3))
                            used_pos = pos[idx.reshape(-1)]
                            if aid == "a6m2" and used_pos[:, 1].max() > 0.30:
                                failures.append(f"a6m2_lod{lod}.glb CanopyFrameLegacy still has pilot cylinder stub (max_y={used_pos[:,1].max():.3f})")
                            if aid == "he177" and ((used_pos[:, 1] >= 0.40) & (used_pos[:, 2] >= -0.35)).any():
                                failures.append(f"he177_lod{lod}.glb CanopyFrameLegacy still has pilot/obs cylinder stub")

        self.assertEqual(failures, [], "Exterior pilot coverage/stub failures:\n  " + "\n  ".join(failures))


if __name__ == "__main__":
    unittest.main()
