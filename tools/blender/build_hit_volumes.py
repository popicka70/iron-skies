"""Measure the hit volumes of an aircraft on its LOD0 and write ``damage.json`` (ADR-0017, ADR-0020, spec 0121).

    blender -b --python tools/blender/build_hit_volumes.py -- --aircraft yak1 --write
    blender -b --python tools/blender/build_hit_volumes.py -- --report [--aircraft a,b]

Without ``damage.json`` an aircraft keeps the generic boxes of ``AirframeHitboxLayout.FromDefinition``.
``--report`` prints how much of the drawn skin lies in the boxes that are in use. ``--write`` measures
the airframe only for single-engined fighters: the segmentation below assumes one fuselage and one wing.
Output axes are body axes: x forward, y right, z down, metres.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
AIRCRAFT = ROOT / "game/assets/aircraft"
SKIP = ("Prop", "Gear", "Canopy", "Cockpit", "Windscreen", "Needle", "Rear", "Fallback", "DamageSmoke")
SURFACES = ("AileronL", "AileronR", "FlapL", "FlapR", "ElevatorL", "ElevatorR", "Rudder")
Box = tuple[np.ndarray, np.ndarray]  # low corner, high corner


class Skin:
    """Triangle centres and areas of the exterior skin, in body axes, with the node each comes from."""

    def __init__(self, aircraft: str) -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(AIRCRAFT / aircraft / "model" / f"{aircraft}_lod0.glb"))
        centre, area, node = [], [], []
        for o in bpy.data.objects:
            if o.type != "MESH" or (o.name.startswith(SKIP) and o.name != "FuselageRear"):
                continue
            if o.name == "ExteriorHardware":
                continue
            for p in o.data.polygons:
                c = o.matrix_world @ p.center
                centre.append((c.y, c.x, -c.z))
                area.append(p.area)
                node.append(o.name)
        self.p, self.a, self.node = np.array(centre), np.array(area), np.array(node)
        glass = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(("CanopyHood", "Windscreen"))]
        glass = glass or [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("Canopy")]
        self.canopy = [o.matrix_world @ v.co for o in glass for v in o.data.vertices]

    def box(self, mask: np.ndarray, cut: float = 0.01) -> Box:
        """Bounds that leave out ``cut`` of the area at each end, so a single sliver does not stretch them."""
        p, a = self.p[mask], self.a[mask]
        lo, hi = np.zeros(3), np.zeros(3)
        for k in range(3):
            order = np.argsort(p[:, k])
            share = np.cumsum(a[order]) / a.sum()
            lo[k], hi[k] = np.interp([cut, 1 - cut], share, p[order, k])
        return lo, hi


def generic(d: dict) -> dict[str, Box]:
    """The wing and tail boxes with their control surfaces, as in ``AirframeHitboxLayout.FromDefinition``."""
    half, chord = max(4.0, d["wingSpanM"] * .5), max(1.2, d["meanChordM"])
    length = d.get("fuselageLengthM", 0) if d.get("fuselageLengthM", 0) > 1 else chord * 4.5
    thick = .28 if d["emptyMassKg"] >= 10_000 else .14
    tail, tp = -length * .5, half * .28
    boxes = {}
    for side, s in (("L", -1), ("R", 1)):
        for name, c, h in (
                ("WingInner", (.10, s * half * .28, .05), (chord * .52, half * .22, thick)),
                ("WingOuter", (-.05, s * half * .72, -.05), (chord * .38, half * .24, thick * .75)),
                ("Aileron", (-chord * .42, s * half * .72, -.05), (chord * .14, half * .204, thick * .55)),
                ("Flap", (-chord * .42, s * half * .28, .06), (chord * .15, half * .187, thick * .55)),
                ("Tailplane", (tail, s * tp * .5, -.15), (chord * .30, tp * .5, .09)),
                ("Elevator", (tail - chord * .30, s * tp * .5, -.15), (chord * .13, tp * .45, .07))):
            boxes[name + side] = (np.subtract(c, h), np.add(c, h))
    boxes["Fin"] = (np.array([tail - chord * .34, -.10, -1.55]), np.array([tail + chord * .34, .10, -.15]))
    return boxes


def segments(skin: Skin, half: float) -> dict[str, np.ndarray]:
    """Skin of the wing panels and the tail, by position: the nodes differ from model to model."""
    x, y = skin.p[:, 0], skin.p[:, 1]
    nose, stern = x.max(), x.min()
    aft = nose - .68 * (nose - stern)
    own = ~np.char.startswith(skin.node.astype(str), "Fuselage")
    out = {}
    for side, s in (("L", -1), ("R", 1)):
        out["WingInner" + side] = own & (x > aft) & (s * y > half * .12) & (s * y < half * .49)
        out["WingOuter" + side] = own & (x > aft) & (s * y >= half * .49)
        out["Tailplane" + side] = own & (x < aft) & (s * y > half * .06)
    out["Fin"] = (x < aft) & (skin.node == "Fin")
    return out


def coverage(skin: Skin, boxes: dict[str, Box], half: float) -> dict[str, float]:
    result = {}
    for name, mask in segments(skin, half).items():
        if not mask.any() or name not in boxes:
            continue
        inside = np.zeros(mask.sum(), bool)
        for lo, hi in boxes.values():  # a control surface has its own box
            inside |= ((skin.p[mask] >= lo - .01) & (skin.p[mask] <= hi + .01)).all(axis=1)
        result[name] = float(skin.a[mask][inside].sum() / skin.a[mask].sum())
    return result


def measure(skin: Skin, d: dict) -> dict[str, Box]:
    """Boxes of a single-engined fighter."""
    half = d["wingSpanM"] * .5
    seg = segments(skin, half)
    fixed = ~np.isin(skin.node, SURFACES)
    boxes = {n: skin.box(m & fixed) for n, m in seg.items()}
    in_wing = np.char.startswith(skin.node.astype(str), "Fuselage") & (skin.p[:, 0] > boxes["WingInnerR"][0][0])
    body = float(np.abs(skin.p[in_wing, 1]).max())
    for s in "LR":  # the spanwise cut stays at the joint of the generic layout: it is also the fracture line
        sign = -1 if s == "L" else 1
        for n, a, b in (("WingInner", None, .49), ("WingOuter", .49, .995)):
            lo, hi = boxes[n + s]
            # Inboard, the ragged edge of a lost wing (+-0.08 m) must stay clear of the fuselage side.
            root = body + .09 if a is None else half * a
            lo[1], hi[1] = sorted((sign * root, sign * half * b))
    for n in SURFACES:
        if (m := skin.node == n).any():
            boxes[n] = skin.box(m, .002)

    fuse = np.char.startswith(skin.node.astype(str), "Fuselage")
    x = skin.p[:, 0]
    wing_aft = min(boxes["WingInnerL"][0][0], boxes["WingInnerR"][0][0])
    canopy = np.array([(v.y, v.x, -v.z) for v in skin.canopy])
    front = canopy[:, 0].max()  # foot of the windscreen
    for n, m in (("FuselageFront", fuse & (x > front)), ("FuselageCenter", fuse & (x <= front) & (x > wing_aft)),
                 ("FuselageRear", fuse & (x <= wing_aft))):
        boxes[n] = skin.box(m)
    f_lo, f_hi = boxes["FuselageFront"]
    c_lo, c_hi = boxes["FuselageCenter"]
    boxes["Cockpit"] = (np.array([canopy[:, 0].min(), c_lo[1] * .9, canopy[:, 2].min()]),
                        np.array([front, c_hi[1] * .9, c_hi[2] - .45 * (c_hi[2] - c_lo[2])]))
    size = f_hi - f_lo  # the engine fills the cowling behind the spinner, below the guns and above the cooler
    boxes["Engine0"] = (f_lo + size * (.12, .12, .15), f_hi - size * (.12, .12, .25))

    for tank in d.get("fuelTanks") or []:
        bx, by, _ = tank["arm"]
        if abs(by) < .3:
            continue
        side = "L" if by < 0 else "R"
        near = seg["WingInner" + side] & (abs(skin.p[:, 1] - by) < .45) & (abs(x - bx) < .45)
        lo, hi = skin.box(near, .05)
        boxes["FuelTankWing" + side] = (np.array([bx - .45, by - .45, lo[2] + .02]), np.array([bx + .45, by + .45, hi[2] - .02]))
    return boxes


def mirror(boxes: dict[str, Box]) -> None:
    """The model is symmetric; the measurement is not to the last millimetre."""
    for n in [n for n in boxes if n.endswith("L")]:
        (a, b), (c, e) = boxes[n], boxes[n[:-1] + "R"]
        lo = np.array([(a[0] + c[0]) / 2, (c[1] - b[1]) / 2, (a[2] + c[2]) / 2])
        hi = np.array([(b[0] + e[0]) / 2, (e[1] - a[1]) / 2, (b[2] + e[2]) / 2])
        boxes[n[:-1] + "R"] = (lo, hi)
        boxes[n] = (np.array([lo[0], -hi[1], lo[2]]), np.array([hi[0], -lo[1], hi[2]]))


def read_boxes(path: Path) -> dict[str, Box]:
    if not path.exists():
        return {}
    return {v["partId"]: (np.subtract(v["center"], v["halfExtents"]), np.add(v["center"], v["halfExtents"]))
            for v in json.loads(path.read_text())["volumes"] if "center" in v and "halfExtents" in v}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--aircraft", default="")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    ids = [i for i in args.aircraft.split(",") if i] or sorted(p.parent.name for p in AIRCRAFT.glob("*/aircraft.json"))
    for i in ids:
        d = json.loads((AIRCRAFT / i / "aircraft.json").read_text())
        skin, path = Skin(i), AIRCRAFT / i / "damage.json"
        half = d["wingSpanM"] * .5
        if args.write:
            if d.get("engines") and len(d["engines"]) > 1:
                sys.exit(f"{i}: --write measures single-engined fighters only")
            boxes = measure(skin, d)
            mirror(boxes)
            rows = [{"partId": n, "center": [round(float(v), 3) for v in (lo + hi) / 2],
                     "halfExtents": [round(float(v), 3) for v in (hi - lo) / 2]} for n, (lo, hi) in boxes.items()]
            text = ",\n    ".join(json.dumps(r) for r in rows)
            path.write_text('{\n  "source": "tools/blender/build_hit_volumes.py, measured on LOD0; body axes, metres",\n'
                            f'  "volumes": [\n    {text}\n  ]\n}}\n')
            for r in rows:
                print("[hit]", i, r["partId"], r["center"], r["halfExtents"])
        cover = coverage(skin, generic(d) | read_boxes(path), half)
        worst = min(cover.values()) if cover else math.nan
        print(f"[cover] {i:16s} worst {worst:4.0%} ", " ".join(f"{n}={v:.0%}" for n, v in cover.items() if not n.endswith("L")))


if __name__ == "__main__":
    main()
