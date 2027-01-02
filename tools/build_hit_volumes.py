#!/usr/bin/env python3
"""Measure the hit volumes of an aircraft on its LOD0 and write ``damage.json`` (ADR-0017, ADR-0020, specs 0121, 0122).

    python3 tools/build_hit_volumes.py --write [--aircraft yak9,b17g]
    python3 tools/build_hit_volumes.py --report            # share of the drawn skin inside the volumes in use
    python3 tools/build_hit_volumes.py --sheet out_dir     # pictures: skin by segment, boxes on top

Without ``damage.json`` an aircraft keeps the generic boxes of ``AirframeHitboxLayout.FromDefinition``.
A part that one box cannot hold without much air (twin fins, tail booms, swept or bent wings, two wings)
has several rows with the same ``partId``. Output axes are body axes: x forward, y right, z down, metres.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aerial_wires  # noqa: E402
import check_airframe_skin as glb  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
AIRCRAFT = ROOT / "game/assets/aircraft"
METADATA_PATH = Path(__file__).resolve().parent / "aircraft_damage_metadata.json"
EYES = ROOT / "game/scripts/SpitfireCockpitMotionModel.cs"
MOVING = ("Prop", "Gear", "Fallback", "DamageSmoke", "Needle")
SKIN = re.compile(r"^(Exterior(Static|Skin)|Fuselage(Front|Center|Rear)|Fin|RadiatorBath)$")
GLAZED = re.compile(r"glass|glazing|window|frame|perspex|canopy|windscreen|hood", re.I)
NOT_BODY = re.compile(r"gun|legacy|radar|turret", re.I)
SURFACES = ("Aileron", "Flap", "Elevator", "Rudder")
JOINT = 0.49      # spanwise cut between inner and outer wing: the fracture line of the generic layout
FILL = 0.50       # a wing panel is split until its boxes are at least this full, or it has MAX_PIECES
MAX_PIECES = 3
SURFACE_PIECES = 2
STEP = 0.2        # width of the spanwise slices
FLYING_WING = ("me163-b1a", "ho229-v3")
BIPLANE = ("po2", "albatros-dva", "nieuport-17", "sopwith-camel", "cr42")
TRIPLANE = ("fokker-dr1", "sopwith-triplane")
FINLESS = ("ho229-v3", "fokker-dr1", "nieuport-17")
TWIN_BOOM = ("p38j",)
ENGINE_BEHIND_PILOT = ("p39q",)
TAIL_ON_BODY = ("p51d-25",)  # fin and tailplane belong to the fuselage nodes
BODY_HALF = {"me262-a1a": .85}  # the closed belly of its fuselage node reaches out under the wing
KEEP = ("yak1",)  # measured and accepted in spec 0121: only written when named
Box = tuple[np.ndarray, np.ndarray]  # low corner, high corner


def subdivide(t: np.ndarray, n: np.ndarray, edge: float = 0.2) -> tuple[np.ndarray, np.ndarray]:
    """Halve long triangles, so a centre stands for a small piece of skin."""
    for _ in range(14):
        e = np.linalg.norm(t - np.roll(t, -1, axis=1), axis=2)
        k = e.argmax(1)
        long = e[np.arange(len(t)), k] > edge
        if not long.any():
            break
        i = np.arange(long.sum())
        a, b, c = (t[long][i, (k[long] + j) % 3] for j in range(3))
        m = (a + b) / 2
        t = np.concatenate([t[~long], np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
        n = np.concatenate([n[~long], n[long], n[long]])
    return t, n


class Skin:
    """Centres, areas and normals of small triangles in body axes, with the node each comes from."""

    def __init__(self, aircraft: str) -> None:
        t, _, n = glb.load(AIRCRAFT / aircraft / "model" / f"{aircraft}_lod0.glb", (), MOVING)
        t = np.stack([-t[..., 2], t[..., 0], -t[..., 1]], -1)
        self.t, self.names = t, n.astype(str)
        t, n = subdivide(t, self.names)
        cross = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        size = np.linalg.norm(cross, axis=1)
        ok = size > 1e-10
        self.p, self.a = t[ok].mean(1), size[ok] / 2
        self.normal, self.node = np.abs(cross[ok] / size[ok, None]), n[ok]
        names, back = np.unique(self.node, return_inverse=True)
        pick = lambda f: np.array([bool(f(u)) for u in names])[back]  # noqa: E731
        self.skin = pick(SKIN.match)
        self.body_node = pick(lambda u: u.startswith("Fuselage"))
        self.fin_node = pick(lambda u: u == "Fin")
        self.nose = pick(lambda u: re.match(r"Nose.*(Glazing|Glass)$|TailTurretGlass$", u))
        self.glazed = pick(lambda u: GLAZED.search(u) and not NOT_BODY.search(u))
        y = self.p[:, 1]
        self.surface = {}
        for s in SURFACES:
            m = pick(lambda u, s=s: u.startswith(s) and "Strips" not in u)
            if s == "Rudder":
                self.surface[s] = m
            else:
                self.surface[s + "L"], self.surface[s + "R"] = m & (y < 0), m & (y > 0)
        for side in "LR":  # the flap node of the Mosquito also holds a piece of the tail
            m = self.surface["Flap" + side]
            if m.any():
                m &= self.p[:, 0] > np.median(self.p[m, 0]) - 2.5
        if aircraft == "ho229-v3":  # it steers with drag rudders in the wing tips
            self.surface["Rudder"] = pick(lambda u: u.startswith("DragRudder"))

    def box(self, mask: np.ndarray, cut: float = 0.004) -> Box:
        """Bounds that leave out ``cut`` of the area at each end, so a single sliver does not stretch them."""
        p, a = self.p[mask], self.a[mask]
        lo, hi = np.zeros(3), np.zeros(3)
        for k in range(3):
            order = np.argsort(p[:, k])
            share = np.cumsum(a[order]) / a.sum()
            lo[k], hi[k] = np.interp([cut, 1 - cut], share, p[order, k])
        return lo, hi


def limits(v: np.ndarray, cut: float = 0.01) -> tuple[float, float]:
    return tuple(np.quantile(v, [cut, 1 - cut]))


class Airframe:
    """Splits the skin of any type into wing, tail, fin, body and nacelles by position."""

    def __init__(self, aircraft: str, d: dict, skin: Skin) -> None:
        self.id, self.d, self.s = aircraft, d, skin
        self.half = d["wingSpanM"] * .5
        self.engines = [np.array(e["positionM"], float) for e in d.get("engines") or []]
        self.wing_engines = [e for e in self.engines if abs(e[1]) > 1.2]
        p, self.y = skin.p, np.abs(skin.p[:, 1])
        self.x, self.z = p[:, 0], p[:, 2]
        fixed = skin.skin
        self.split_body = (fixed & skin.body_node).any()
        own = fixed & (~skin.body_node | (aircraft in TAIL_ON_BODY + FLYING_WING))
        self.tailless = aircraft in FLYING_WING
        tail = np.zeros(len(p), bool)
        elevator = skin.surface["ElevatorL"] | skin.surface["ElevatorR"]
        self.tail_front = p[:, 0].min()
        if not self.tailless:
            (ex0, ex1), (ez0, ez1) = limits(self.x[elevator]), limits(self.z[elevator])
            reach = self.y[elevator].max() + (1.3 if aircraft in TWIN_BOOM + TAIL_ON_BODY else .45)
            near = own & (self.y < reach) & (self.z > ez0 - .22) & (self.z < ez1 + .22) & (self.x < ex1 + 2.2 * (ex1 - ex0) + (.8 if aircraft in TAIL_ON_BODY else .3))
            # The leading edge: skin outside the body, forward of the hinge.
            outside = near & (self.y > .55 * self.y[elevator].max()) & (self.y < self.y[elevator].max() - .1)
            self.tail_front = self.x[outside].max() if outside.any() else ex1
            self.tail_root = 0.0 if aircraft in TWIN_BOOM else self._tail_root(near, .55 * self.y[elevator].max())
            tail = near & (self.y > self.tail_root)
            if aircraft in TWIN_BOOM:
                tail &= np.abs(self.y - abs(self.engines[0][1])) > .45
        self.elevator = elevator
        self.body_half = self._body_half(own)
        self.root = self.body_half + .09  # the ragged edge of a lost wing (+-0.08 m) stays clear of the fuselage side
        self.fins = self._fins(own)
        self.tail = tail & ~self.fins
        front = max(self.tail_front, self.x[elevator].max()) + .25 if not self.tailless else -99.
        self.wing = self._wing(own & ~self.tail & ~self.fins & (self.x > front) & (self.y > self.root))
        self.body = self._body(fixed)

    def _body_half(self, own: np.ndarray) -> float:
        """Half width of the fuselage beside the wing."""
        if self.id in BODY_HALF:
            return BODY_HALF[self.id]
        if self.split_body and not self.tailless:
            aileron = self.s.surface["AileronL"] | self.s.surface["AileronR"]
            x1 = self.x[aileron].min()
            m = self.s.skin & self.s.body_node & (self.x > x1) & (self.x < x1 + 1.1 * self.d["meanChordM"] + .6)
            return float(np.quantile(self.y[m], .995))
        if self.tailless:
            return float(self.d.get("_bodyHalf", .55 if self.id == "me163-b1a" else 1.1))
        # One mesh: the fuselage above or below the wing root, clear of the fillets and of the nacelles.
        inner = min((abs(e[1]) for e in self.wing_engines), default=3.0) - .80
        flap = self.s.surface["FlapL"] | self.s.surface["FlapR"]
        x0 = self.x[flap].max()
        chord = own & (self.x > x0) & (self.x < x0 + .8 * self.d["meanChordM"])
        z0, z1 = limits(self.z[chord & (self.y > inner - .3) & (self.y < inner)])
        clear = chord & (self.y < inner) & ((self.z < z0 - .30) | (self.z > z1 + .30))
        return float(np.quantile(self.y[clear], .99))

    def _tail_root(self, near: np.ndarray, start: float) -> float:
        """Walks inboard along the leading edge until it jumps forward: there the fuselage begins."""
        last = np.inf
        for y in np.arange(start, .1, -.1):
            m = near & (self.y > y - .1) & (self.y <= y + .1)
            if not m.any():
                continue
            front = self.x[m].max()
            if front > last + .3:
                return float(y)
            last = front
        return .10

    def tail_body_half(self, tail: np.ndarray) -> float:
        """Half width of the fuselage beside the tailplane, 0 where there is none: the tailplane starts there."""
        if self.id in TWIN_BOOM:
            return 0.0
        (x0, x1), (z0, z1) = limits(self.x[tail]), limits(self.z[tail])
        base = self.s.skin & (self.x > x0) & (self.x < x1) & (self.y < .5 * self.y[tail].max()) & ~self.fins & ~self.tail
        base &= self.s.normal[:, 1] > .7
        # A fin-mounted tailplane (e.g. Ar 234) sits above the wider lower fuselage: do not let skin
        # below the tailplane clip past the fin root when almost no fuselage side overlaps [z0, z1].
        if (base & (self.z > z0) & (self.z < z1)).sum() <= 20:
            return 0.0
        side = base & (self.z > z0 - .5) & (self.z < z1 + .5)
        return float(np.quantile(self.y[side], .98)) if side.sum() > 20 else 0.0

    def _fins(self, own: np.ndarray) -> np.ndarray:
        rudder = self.s.surface["Rudder"]
        self.back = -99.
        if self.id in FINLESS:
            return np.zeros(len(self.x), bool)
        (x0, x1), (z0, z1) = limits(self.x[rudder]), limits(self.z[rudder])
        at = np.median(self.y[rudder])
        self.fin_at = at if at > .8 else 0.0
        upright = self.s.normal[:, 1] > .80
        near = own & (np.abs(self.y - self.fin_at) < .30) & (self.x > x0)
        if self.fin_at:
            fin = near & upright & (self.z > z0 - .3) & (self.z < z1 + .3) & (self.x < x1 + max(5 * (x1 - x0), 1.8))
            top = fin & (self.z < z0 + .3 * (z1 - z0))
            return fin & (self.x < self.x[top].max() + .35)
        # Above the back of the fuselage, as far forward as the fin reaches at half its height: not the long fillet.
        ahead = min(max(self.tail_front, x1 + 1.5 * (x1 - x0)), self.tail_front + 1.0) if not self.tailless else x1 + .3
        beside = .18 * self.body_half  # next to a dorsal fin, not on it
        back = self.s.skin & (self.y > beside) & (self.y < beside + .08) & (self.x > ahead + .3) & (self.x < ahead + 1.8)
        at = np.floor(self.x[back] / .1)
        self.back = float(np.median([self.z[back][at == k].min() for k in np.unique(at)])) if back.any() else z1
        if (own & self.s.fin_node).any():
            near = own & self.s.fin_node
        fin = near & upright & (self.z < self.back + .05) & (self.x < max(self.tail_front, x1) + 1.3)
        thin = fin & (self.y < .16)
        half_up = thin & (self.z < (self.back + self.z[thin].min()) / 2)  # its own top: a horn balance can rise above it
        return fin & (self.x < self.x[half_up].max() + .35)

    def _wing(self, cand: np.ndarray) -> np.ndarray:
        """Skin of the wing: nacelles are cut off at the leading and trailing edge of the wing beside them."""
        slices = np.floor(self.y / STEP).astype(int)
        count = int(self.half / STEP) + 1
        edge = np.full((count, 4), np.nan)
        near = np.zeros(count, bool)
        for e in self.wing_engines:
            at, wide = self.nacelle_at(e, cand)
            near |= np.abs((np.arange(count) + .5) * STEP - at) < wide + .40
        for k in range(count):
            m = cand & (slices == k)
            if m.sum() > 20 and not near[k]:
                edge[k] = *limits(self.x[m], .003), *limits(self.z[m], .003)
        good = ~np.isnan(edge[:, 0])
        k = np.arange(count)
        for c in range(4):
            edge[:, c] = np.interp(k, k[good], edge[good, c])
        first = int((self.root + .45) / STEP)  # further in, a bulge of the fuselage side can pass for wing
        slope = (edge[first + 3] - edge[first]) / 3
        edge[:first] = edge[first] - (first - k[:first, None]) * slope + (-.35, .35, -.15, .15)
        near[:first] = True
        lim = edge[np.minimum(slices, count - 1)]
        pad = .06
        inside = (self.x > lim[:, 0] - pad) & (self.x < lim[:, 1] + pad) & (self.z > lim[:, 2] - pad) & (self.z < lim[:, 3] + pad)
        if self.id in BIPLANE + TRIPLANE:
            cand = cand & (self.s.normal[:, 2] > .6)
        return cand & (~near[np.minimum(slices, count - 1)] | inside)

    def nacelle_at(self, e: np.ndarray, cand: np.ndarray) -> tuple[float, float]:
        """Centre and half width of a nacelle, from its front 0.8 m: the engine position is that of the thrust."""
        m = cand & (np.abs(self.y - abs(e[1])) < 1.2)
        m &= self.x > np.quantile(self.x[m], .998) - .8
        lo, hi = limits(self.y[m], .02)
        return (lo + hi) / 2, min((hi - lo) / 2, .9)

    def nacelle(self, e: np.ndarray) -> np.ndarray:
        skin = self.s.skin & (self.s.p[:, 1] * e[1] > 0) & (self.y > self.root) & ~self.wing & ~self.tail & ~self.fins
        at, wide = self.nacelle_at(e, skin)
        return skin & (np.abs(self.y - at) < wide + .12)

    def _body(self, fixed: np.ndarray) -> np.ndarray:
        ridge = (self.y < .30) & (self.z < self.back - .05) & (self.x < self.tail_front + 3.0)  # fin and its fillet
        if self.split_body and not self.tailless:
            own = self.s.body_node & (self.y <= BODY_HALF.get(self.id, np.inf) + .02)
            return (fixed & own | self.s.nose) & ~ridge & ~self.tail & ~self.fins
        m = ~ridge & (fixed | self.s.glazed | self.s.nose) & (self.y <= self.body_half + .02) & ~self.tail & ~self.fins & ~self.wing
        return m

    def panels(self) -> dict[str, np.ndarray]:
        right, out = self.s.p[:, 1] > 0, {}
        for side, s in (("L", ~right), ("R", right)):
            out["WingInner" + side] = self.wing & s & (self.y < self.half * JOINT)
            out["WingOuter" + side] = self.wing & s & (self.y >= self.half * JOINT)
            if not self.tailless:
                out["Tailplane" + side] = self.tail & s
        if self.fins.any():
            out["Fin"] = self.fins
        return out


def fill(s: Skin, mask: np.ndarray, boxes: list[Box]) -> float:
    """Volume of the panel, as thin slices along the span, over the volume of its boxes."""
    y, p = np.floor(s.p[mask, 1] / STEP), s.p[mask]
    slices = sum(float(np.prod([np.diff(limits(p[y == k, c], .003))[0] for c in (0, 2)])) * STEP
                 for k in np.unique(y) if (y == k).sum() > 8)
    return slices / sum(float(np.prod(hi - lo)) for lo, hi in boxes)


def panel_boxes(s: Skin, mask: np.ndarray, y0: float, y1: float, most: int = MAX_PIECES) -> list[Box]:
    """One box, or as many along the span as it takes to hold little air. The mask may hold both sides, the boxes hold one."""
    ay, best = np.abs(s.p[:, 1]), []
    share = 2 if (s.p[mask, 1] > 0).any() and (s.p[mask, 1] < 0).any() else 1
    for n in range(1, most + 1):
        best = []
        cuts = np.linspace(y0, y1, n + 1)
        for a, b in zip(cuts[:-1], cuts[1:]):
            m = mask & (ay >= a) & (ay <= b)
            if m.sum() < 10:
                continue
            lo, hi = s.box(m)
            lo[1], hi[1] = a, b
            best.append((lo, hi))
        if fill(s, mask, best) / share >= FILL:
            break
    return best


def eye(aircraft: str) -> np.ndarray:
    """Pilot's eye from the hero table; the last arm of that table serves the types it does not name."""
    table = EYES.read_text().split("GetHeroPilotEyeDatum(string? aircraftId) =>", 1)[1].split("};", 1)[0]
    number = r"\((-?[\d.]+)f, (-?[\d.]+)f, (-?[\d.]+)f\)"
    m = re.search(rf'"{re.escape(aircraft)}" => {number}', table) or re.search(rf"_ => {number}", table)
    x, y, z = map(float, m.groups())
    return np.array([-z, x, -y])


def measure(f: Airframe) -> dict[str, list[Box]]:
    s, half, right = f.s, f.half, f.s.p[:, 1] > 0
    parts: dict[str, list[Box]] = {}
    panels = f.panels()
    root = f.root
    for name, y0, y1 in (("WingInner", root, half * JOINT), ("WingOuter", half * JOINT, half * .997)):
        m = panels[name + "R"] | panels[name + "L"]
        if f.id in TRIPLANE:
            m = m & (s.normal[:, 2] > .6)  # without the struts
            z0, z3 = float(s.p[m, 2].min()), float(s.p[m, 2].max())
            z_cut1 = z0 + (z3 - z0) / 3.0
            z_cut2 = z0 + 2.0 * (z3 - z0) / 3.0
            got = []
            for m_layer in (m & (f.z < z_cut1), m & (f.z >= z_cut1) & (f.z < z_cut2), m & (f.z >= z_cut2)):
                if m_layer.sum() >= 10:
                    got.extend(panel_boxes(s, m_layer, y0, y1))
        elif f.id in BIPLANE:
            m = m & (s.normal[:, 2] > .6)  # without the struts
            z = (s.p[m, 2].min() + s.p[m, 2].max()) / 2
            z = (s.p[m & (f.z < z), 2].max() + s.p[m & (f.z > z), 2].min()) / 2
            got = panel_boxes(s, m & (f.z < z), y0, y1) + panel_boxes(s, m & (f.z > z), y0, y1)
        else:
            got = panel_boxes(s, m, y0, y1)
        parts[name + "R"] = got
    if f.tailless:  # no such surface: a grain of a box in the tail cone keeps the part list complete
        end = s.box(f.body)
        spot = np.array([end[0][0] + .25, 0., (end[0][2] + end[1][2]) / 2])
        parts["TailplaneR"] = [(spot + (0, .02, 0), spot + (.02, .04, .02))]
        if not f.fins.any():
            parts["Fin"] = [(spot + (0, -.01, .03), spot + (.02, .01, .05))]
    else:
        m = panels["TailplaneR"] | panels["TailplaneL"]
        parts["TailplaneR"] = panel_boxes(s, m, max(float(np.quantile(f.y[m], .002)), f.tail_body_half(m)), float(f.y[m].max()))
    if f.fins.any():
        parts["Fin"] = [s.box(f.fins & right)] if np.median(f.y[f.fins]) > .8 else [s.box(f.fins)]
    elif f.id in FINLESS and "Fin" not in parts:
        end = s.box(f.body)
        spot = np.array([end[0][0] + .15, 0., (end[0][2] + end[1][2]) / 2])
        parts["Fin"] = [(spot + (0, -.01, .03), spot + (.02, .01, .05))]
    for n, m in s.surface.items():
        if n.endswith("L") or not m.any():
            continue
        both = m if n == "Rudder" else m | s.surface[n[:-1] + "L"]
        apart = n == "Rudder" and np.median(f.y[m]) > .8
        if apart:
            parts[n] = [s.box(m & right, .002)]
        elif n == "Rudder":
            parts[n] = [s.box(m, .002)]
        else:
            lo_y, hi_y = float(f.y[both].min()), float(f.y[both].max())
            if f.id in BIPLANE and n == "AileronR":
                z = (f.z[both].min() + f.z[both].max()) / 2
                parts[n] = [b for m2 in (f.z < z, f.z > z) for b in panel_boxes(s, both & m2, lo_y, hi_y, 1)]
            else:
                parts[n] = panel_boxes(s, both, lo_y, hi_y, SURFACE_PIECES)
    if "FlapR" not in parts:  # the Po-2 has none
        lo, hi = parts["WingInnerR"][0]
        spot = np.array([lo[0] + .1, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2])
        parts["FlapR"] = [(spot - .01, spot + .01)]
    for n in ("Fin", "Rudder"):
        if n in parts and parts[n][0][0][1] > .5:  # twin surfaces
            lo, hi = parts[n][0]
            parts[n].append((np.array([lo[0], -hi[1], lo[2]]), np.array([hi[0], -lo[1], hi[2]])))

    body(f, parts)
    for n in [n for n in parts if n.endswith("R") and n != "Rudder" and not n.startswith("Fuselage")]:
        parts[n[:-1] + "L"] = [(np.array([lo[0], -hi[1], lo[2]]), np.array([hi[0], -lo[1], hi[2]])) for lo, hi in parts[n]]
    return parts


def body(f: Airframe, parts: dict[str, list[Box]]) -> None:
    """Fuselage, cockpit, engines and wing tanks."""
    s, x = f.s, f.x
    wing_front, wing_aft = parts["WingInnerR"][0][1][0], parts["WingInnerR"][0][0][0]
    look = eye(f.id)
    single = len(f.engines) < 2
    front = min(look[0] + .9, x[f.body].max() - 1.2) if single else wing_front
    whole = s.box(f.body)
    front = min(front, whole[1][0] - .6)
    aft = max(wing_aft, whole[0][0] + (.8 if not f.tailless else .7))
    if front - aft < .8:
        aft = front - .8
    for n, m in (("FuselageFront", x > front), ("FuselageCenter", (x <= front) & (x > aft)), ("FuselageRear", x <= aft)):
        parts[n] = [s.box(f.body & m)]
    centre = parts["FuselageCenter"][0]
    centre[0][1], centre[1][1] = -f.root, f.root  # up to the wing: no gap at the fillet
    if f.id in TWIN_BOOM:
        boom = f.nacelle(f.engines[1]) & (x < wing_aft) & (s.p[:, 1] > 0)
        lo, hi = s.box(boom)
        parts["FuselageRear"] = [(lo, hi), (np.array([lo[0], -hi[1], lo[2]]), np.array([hi[0], -lo[1], hi[2]]))]
    f_lo, f_hi = parts["FuselageFront"][0]
    c_lo, c_hi = parts["FuselageCenter"][0]
    lo = look + (-.35, -.42, -.13)
    hi = look + (.90, .42, .90)
    if abs(look[1]) > .1:  # pilots side by side
        lo[1], hi[1] = -abs(look[1]) - .35, abs(look[1]) + .35
    wide = .92 * max(f_hi[1], c_hi[1])
    lo[1], hi[1] = max(lo[1], -wide), min(hi[1], wide)
    parts["Cockpit"] = [(lo, hi)]

    # Fuel tank zones driven strictly by aircraft.json fuelTanks[] (Spec 0158: no phantom wing tanks on fuselage-only fighters).
    fuel_tanks = f.d.get("fuelTanks") or []
    if fuel_tanks:
        tank_zones = {
            int(t["zoneIndex"]) if "zoneIndex" in t
            else (1 if t["arm"][1] < -f.body_half else (2 if t["arm"][1] > f.body_half else 0))
            for t in fuel_tanks
        }
    else:
        tank_zones = {0, 1, 2}

    if 0 in tank_zones:
        # The main tank keeps its generic size and station; where it would stick out of the body it moves up or down.
        heavy = f.d["emptyMassKg"] >= 10_000
        size = np.array([.70, .65 * (1.15 if heavy else .72 if len(f.engines) > 1 else .48), .35])
        at = np.array([.30, 0., .05])
        top, bottom = c_lo[2] + size[2] + .03, c_hi[2] - size[2] - .03
        z = float(np.clip(at[2], top, bottom)) if top < bottom else (c_lo[2] + c_hi[2]) / 2
        if abs(z - at[2]) > .02:
            at[2] = z
            parts["FuelTankMain"] = [(at - size, at + size)]

    units = f.engines or [np.zeros(3)]
    for i, e in enumerate(units):
        if len(units) == 1 and f.id in ENGINE_BEHIND_PILOT:
            mid = np.array([look[0] - 1.35, 0., (c_lo[2] + c_hi[2]) / 2 - .05])
            box = (mid - (.85, .33, .36), mid + (.85, .33, .36))
        elif len(units) == 1 and e[0] < -1:  # rocket motor in the tail
            r_lo, r_hi = parts["FuselageRear"][0]
            size = r_hi - r_lo
            box = (r_lo + size * (0, .15, .15), r_hi - size * (.1, .15, .15))
        elif abs(e[1]) < .1:  # nose engine: behind the spinner, below the guns and above the cooler
            size = f_hi - f_lo
            box = (f_lo + size * (.12, .12, .15), f_hi - size * (.12, .12, .25))
            box[0][0] = max(box[0][0], box[1][0] - 1.7)
        elif abs(e[1]) < 1.2:  # buried in the wing root
            box = (np.array([e[0] - 1.9, e[1] - .36, e[2] - .1]), np.array([e[0] - .1, e[1] + .36, e[2] + .62]))
        else:
            jet = f.d["engines"][i].get("type") == "jet"
            m = f.nacelle(e)
            cowl = s.box(m & (x > parts["WingInnerR"][0][1][0] + (.4 if jet else .05)), .015)
            lo, hi = s.box(m & (x > parts["WingInnerR"][0][1][0] - .3)) if not jet else s.box(m)
            lo, hi = np.array([lo[0], *cowl[0][1:]]), np.array([hi[0], *cowl[1][1:]])
            box = (lo, hi)
            box[0][0] = max(box[0][0], box[1][0] - (3.6 if jet else 1.7))
        parts[f"Engine{i}"] = [box]

    add_propeller_and_gear_boxes(f.id, f.d, parts)

    if 1 in tank_zones or 2 in tank_zones:
        panel = [b for b in parts["WingInnerR"]]
        arm = next((t["arm"] for t in fuel_tanks if t["arm"][1] > .3), None)
        gy = arm[1] if arm else half_mid(f)
        if not arm:
            for e in f.wing_engines:  # between fuselage and nacelle or outboard of it, not in it
                if e[1] > 0 and abs(gy - e[1]) < .9:
                    gy = e[1] + 1.4 if e[1] + 1.8 < f.half * JOINT else (f.body_half + e[1]) / 2
        reach = .45 if arm else min(.143 * f.half, 1.4)
        if not arm:
            y0, y1 = max(gy - reach, f.body_half + .1), min(gy + reach, f.half * JOINT)
            gy, reach = (y0 + y1) / 2, (y1 - y0) / 2
        lo, hi = next((b for b in panel if b[0][1] <= gy <= b[1][1]), panel[0])
        gx = lo[0] + .58 * (hi[0] - lo[0])  # between the spars
        # The arm counts from the centre of gravity. Where the model is drawn with another origin (p51d-25,
        # hurricane-mk2b, yak3: up to 1.5 m) it falls behind the spars, and the chord decides.
        if arm and arm[0] > lo[0] + .40 * (hi[0] - lo[0]):
            gx = arm[0]
        gx = float(np.clip(gx, lo[0] + .60, hi[0] - .55)) if hi[0] - lo[0] > 1.2 else (lo[0] + hi[0]) / 2  # not behind the wing
        near = f.wing & (f.z >= lo[2]) & (f.z <= hi[2]) & (np.abs(f.y - gy) < reach) & (np.abs(x - gx) < .45)
        if near.sum() >= 4:
            z0, z1 = s.box(near, .05)[0][2], s.box(near, .05)[1][2]
        else:
            z0, z1 = lo[2] + .02, hi[2] - .02
        if z1 - z0 < .06:
            zm = (z0 + z1) / 2
            z0, z1 = zm - .04, zm + .04
        parts["FuelTankWingR"] = [(np.array([gx - .45, gy - reach, z0 + .02]), np.array([gx + .45, gy + reach, z1 - .02]))]


def add_propeller_and_gear_boxes(aircraft_id: str, d: dict, parts: dict[str, list[Box]]) -> None:
    """Emit Propeller0..3 (hub/root-disc) and GearMainR/GearTailOrNose volumes (Spec 0158)."""
    engines_cfg = d.get("engines") or [{}]
    default_cooling = d.get("coolingType", "liquid")
    f_lo, f_hi = parts["FuselageFront"][0]
    w_lo, w_hi = parts["WingInnerR"][0]
    r_lo, r_hi = parts["FuselageRear"][0]

    for i, e_cfg in enumerate(engines_cfg):
        e_type = (e_cfg.get("type") or "piston").lower()
        cooling = (e_cfg.get("coolingType") or default_cooling).lower()
        if e_type in ("jet", "rocket") or cooling in ("jet", "rocket"):
            continue
        eng_key = f"Engine{i}"
        if eng_key not in parts:
            continue
        e_lo, e_hi = parts[eng_key][0]
        prop_dia = float(e_cfg.get("propellerDiameterM") or d.get("propellerDiameterM") or 3.0)
        if prop_dia <= 0.5:
            prop_dia = 3.0
        hub_r = float(np.clip(prop_dia * 0.14, 0.24, 0.42))
        if len(engines_cfg) == 1 and aircraft_id in ENGINE_BEHIND_PILOT:
            cx, cy, cz = float(f_hi[0]) + 0.14, 0.0, float((f_lo[2] + f_hi[2]) * 0.5)
        else:
            cx = float(e_hi[0]) + 0.14
            cy = float((e_lo[1] + e_hi[1]) * 0.5)
            cz = float((e_lo[2] + e_hi[2]) * 0.5)
        parts[f"Propeller{i}"] = [(
            np.array([cx - 0.14, cy - hub_r, cz - hub_r]),
            np.array([cx + 0.14, cy + hub_r, cz + hub_r]),
        )]

    gear_list = d.get("gear") or []
    main_r = next((g for g in gear_list if g["contact"][1] > 0.20), None)
    if main_r is not None:
        retract = main_r.get("retractable", True)
        gx, gy, gz_contact = (float(v) for v in main_r["contact"])
        if retract:
            # Flush with lower wing wheel bay so retracted gear stays inside silhouette.
            gz = float(w_hi[2]) - 0.08
            hz = 0.14
        else:
            gz = gz_contact * 0.65
            hz = 0.34
        parts["GearMainR"] = [(
            np.array([gx - 0.28, gy - 0.22, gz - hz]),
            np.array([gx + 0.28, gy + 0.22, gz + hz]),
        )]

    center_leg = next((g for g in gear_list if abs(g["contact"][1]) <= 0.20), None)
    if center_leg is not None:
        retract = center_leg.get("retractable", True)
        gx, _, gz_contact = (float(v) for v in center_leg["contact"])
        if retract:
            ref_hi_z = float(f_hi[2]) if gx > 0.0 else float(r_hi[2])
            gz = ref_hi_z - 0.06
        else:
            gz = gz_contact * 0.65
        parts["GearTailOrNose"] = [(
            np.array([gx - 0.22, -0.14, gz - 0.16]),
            np.array([gx + 0.22, 0.14, gz + 0.16]),
        )]


def build_subsystem_rows(d: dict, boxes: dict[str, list[Box]]) -> list[dict]:
    """Build typed propulsion/fluid subsystem hit volumes (Radiator, CoolantHeader, OilCooler, OilTank)."""
    engines_cfg = d.get("engines") or [{}]
    default_cooling = (d.get("coolingType") or "liquid").lower()
    rows: list[dict] = []

    def add_row(part_id: str, sub: str, eng_idx: int, c: np.ndarray, h: np.ndarray, armor: float, hp: float) -> None:
        rows.append({
            "partId": part_id,
            "subSystem": sub,
            "engineIndex": eng_idx,
            "center": [round(float(v), 3) + 0.0 for v in c],
            "halfExtents": [max(0.05, round(float(v), 3)) for v in h],
            "armorMmRha": armor,
            "structuralHp": hp,
        })

    for i, e_cfg in enumerate(engines_cfg):
        eng_key = f"Engine{i}"
        if eng_key not in boxes:
            continue
        e_lo, e_hi = boxes[eng_key][0]
        c = (e_lo + e_hi) * 0.5
        h = (e_hi - e_lo) * 0.5
        cooling = (e_cfg.get("coolingType") or default_cooling).lower()
        if cooling == "liquid":
            add_row(eng_key, "Radiator", i,
                    np.array([c[0] - h[0] * 0.45, c[1], c[2] + h[2] * 0.85]),
                    np.array([max(0.22, h[0] * 0.40), max(0.20, h[1] * 0.72), 0.14]), 1.2, 25.0)
            add_row(eng_key, "CoolantHeader", i,
                    np.array([c[0] + h[0] * 0.35, c[1], c[2] - h[2] * 0.50]),
                    np.array([0.20, max(0.18, h[1] * 0.55), 0.14]), 2.0, 30.0)
            add_row(eng_key, "OilCooler", i,
                    np.array([c[0] + h[0] * 0.15, c[1], c[2] + h[2] * 0.60]),
                    np.array([0.24, max(0.18, h[1] * 0.55), 0.12]), 1.5, 25.0)
            add_row(eng_key, "OilTank", i,
                    np.array([c[0] - h[0] * 0.65, c[1], c[2] + h[2] * 0.08]),
                    np.array([0.22, max(0.20, h[1] * 0.62), max(0.18, h[2] * 0.55)]), 2.5, 35.0)
        elif cooling == "air":
            add_row(eng_key, "OilCooler", i,
                    np.array([c[0] + h[0] * 0.45, c[1], c[2] + h[2] * 0.38]),
                    np.array([0.22, max(0.22, h[1] * 0.65), 0.15]), 1.8, 28.0)
            add_row(eng_key, "OilTank", i,
                    np.array([c[0] - h[0] * 0.60, c[1], c[2] + h[2] * 0.08]),
                    np.array([0.22, max(0.20, h[1] * 0.62), max(0.18, h[2] * 0.55)]), 2.5, 35.0)
        elif cooling == "jet":
            add_row(eng_key, "OilTank", i,
                    np.array([c[0] + h[0] * 0.40, c[1], c[2]]),
                    np.array([0.26, max(0.16, h[1] * 0.50), max(0.16, h[2] * 0.50)]), 1.8, 25.0)
    return rows


def half_mid(f: Airframe) -> float:
    return .28 * f.half


def generic(d: dict) -> dict[str, list[Box]]:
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
            boxes[name + side] = [(np.subtract(c, h), np.add(c, h))]
    boxes["Fin"] = [(np.array([tail - chord * .34, -.10, -1.55]), np.array([tail + chord * .34, .10, -.15]))]
    return boxes


def coverage(f: Airframe, boxes: dict[str, list[Box]]) -> dict[str, float]:
    result = {}
    for name, mask in f.panels().items():
        if not mask.any():
            continue
        p, inside = f.s.p[mask], np.zeros(mask.sum(), bool)
        for lo, hi in (b for v in boxes.values() for b in v):  # a control surface has its own box
            inside |= ((p >= lo - .01) & (p <= hi + .01)).all(axis=1)
        result[name] = float(f.s.a[mask][inside].sum() / f.s.a[mask].sum())
    return result


def load_damage_metadata() -> dict[str, dict]:
    if not METADATA_PATH.is_file():
        return {}
    return json.loads(METADATA_PATH.read_text(encoding="utf-8"))


def format_damage_json(
    source: str,
    rows: list[dict],
    meta: dict | None,
    wires: list[dict] | None = None,
    sub_systems: list[dict] | None = None,
) -> str:
    """Format a damage.json document with Spec 0157 structural archetype & Spec 0158 subsystem volumes."""
    overrides = (meta or {}).get("damageOverrides", {})
    seen_parts: set[str] = set()
    enriched: list[dict] = []
    for raw in rows:
        part_id = raw["partId"]
        seen_parts.add(part_id)
        row = {"partId": part_id}
        if "center" in raw and "halfExtents" in raw:
            row["center"] = raw["center"]
            row["halfExtents"] = raw["halfExtents"]
        ovr = overrides.get(part_id)
        if ovr:
            for key in ("armorMmRha", "structuralHp", "selfSealing"):
                if key in ovr:
                    row[key] = ovr[key]
        enriched.append(row)

    for part_id, ovr in overrides.items():
        if part_id not in seen_parts:
            row = {"partId": part_id}
            for key in ("armorMmRha", "structuralHp", "selfSealing"):
                if key in ovr:
                    row[key] = ovr[key]
            enriched.append(row)

    lines = [f'  "source": {json.dumps(source)},']
    if meta:
        if "structuralArchetype" in meta:
            lines.append(f'  "structuralArchetype": {json.dumps(meta["structuralArchetype"])},')
        if meta.get("davisWingOverride"):
            lines.append('  "davisWingOverride": true,')
        if "cableRedundancy" in meta:
            lines.append(f'  "cableRedundancy": {json.dumps(meta["cableRedundancy"])},')
        if "controlLinkageType" in meta:
            lines.append(f'  "controlLinkageType": {json.dumps(meta["controlLinkageType"])},')
    vol_text = ",\n    ".join(json.dumps(r) for r in enriched)
    has_trailing = bool(sub_systems or wires)
    lines.append(f'  "volumes": [\n    {vol_text}\n  ]' + ("," if has_trailing else ""))
    if sub_systems:
        sub_text = ",\n    ".join(json.dumps(r) for r in sub_systems)
        lines.append(f'  "subSystemVolumes": [\n    {sub_text}\n  ]' + ("," if wires else ""))
    if wires:
        wire_text = ",\n    ".join(json.dumps(w) for w in wires)
        lines.append(f'  "wires": [\n    {wire_text}\n  ]')
    return "{\n" + "\n".join(lines) + "\n}\n"


def read_boxes(path: Path) -> dict[str, list[Box]]:
    boxes: dict[str, list[Box]] = {}
    for v in json.loads(path.read_text())["volumes"] if path.exists() else []:
        if "center" not in v or "halfExtents" not in v:
            continue
        c, h = v["center"], v["halfExtents"]
        boxes.setdefault(v["partId"], []).append((np.subtract(c, h), np.add(c, h)))
    return boxes


def write_boxes(path: Path, parts: dict[str, list[Box]], aircraft_id: str | None = None, d: dict | None = None) -> None:
    rows = [{"partId": n, "center": [round(float(v), 3) + 0.0 for v in (lo + hi) / 2],
             "halfExtents": [max(.005, round(float(v), 3)) for v in (hi - lo) / 2]} for n, b in parts.items() for lo, hi in b]
    aid = aircraft_id or path.parent.name
    meta = load_damage_metadata().get(aid)
    ac_doc = d if d is not None else json.loads((AIRCRAFT / aid / "aircraft.json").read_text(encoding="utf-8"))
    sub_rows = build_subsystem_rows(ac_doc, parts)
    source = "tools/build_hit_volumes.py, measured on LOD0; body axes, metres"
    path.write_text(format_damage_json(source, rows, meta, sub_systems=sub_rows), encoding="utf-8")


def apply_metadata_in_place(aircraft_ids: list[str]) -> int:
    metadata = load_damage_metadata()
    updated = 0
    for aid in aircraft_ids:
        path = AIRCRAFT / aid / "damage.json"
        if not path.is_file():
            continue
        meta = metadata.get(aid)
        if not meta:
            raise ValueError(f"Missing damage metadata entry for '{aid}' in {METADATA_PATH}")
        doc = json.loads(path.read_text(encoding="utf-8"))
        ac_doc = json.loads((AIRCRAFT / aid / "aircraft.json").read_text(encoding="utf-8"))
        # Preserve measured boxes only (override-only rows & generated prop/gear are refreshed cleanly).
        base_rows = [
            v for v in doc.get("volumes", [])
            if "center" in v and "halfExtents" in v
            and not v["partId"].startswith(("Propeller", "Gear"))
        ]
        boxes = {}
        for v in base_rows:
            c, h = v["center"], v["halfExtents"]
            boxes.setdefault(v["partId"], []).append((np.subtract(c, h), np.add(c, h)))
        extra_parts: dict[str, list[Box]] = {k: v for k, v in boxes.items() if k in ("FuselageFront", "WingInnerR", "FuselageRear") or k.startswith("Engine")}
        add_propeller_and_gear_boxes(aid, ac_doc, extra_parts)
        if "GearMainR" in extra_parts:
            extra_parts["GearMainL"] = [
                (np.array([lo[0], -hi[1], lo[2]]), np.array([hi[0], -lo[1], hi[2]]))
                for lo, hi in extra_parts["GearMainR"]
            ]
        for k, blist in extra_parts.items():
            if k.startswith(("Propeller", "Gear")):
                for lo, hi in blist:
                    base_rows.append({
                        "partId": k,
                        "center": [round(float(v), 3) + 0.0 for v in (lo + hi) / 2],
                        "halfExtents": [max(.005, round(float(v), 3)) for v in (hi - lo) / 2],
                    })
                boxes[k] = blist
        sub_rows = build_subsystem_rows(ac_doc, boxes)
        text = format_damage_json(
            doc.get("source", "tools/build_hit_volumes.py, measured on LOD0; body axes, metres"),
            base_rows,
            meta,
            doc.get("wires"),
            sub_systems=sub_rows,
        )
        path.write_text(text, encoding="utf-8")
        updated += 1
    return updated


COLORS = {"WingInner": (70, 130, 220), "WingOuter": (60, 190, 200), "Tailplane": (230, 140, 40), "Fin": (200, 60, 160),
          "body": (170, 170, 170), "surface": (90, 170, 70), "rest": (222, 222, 222)}


def sheet(f: Airframe, boxes: dict[str, list[Box]], path: Path, wide: int = 1500) -> None:
    """Top, side and front view: skin by segment, the volumes as outlines."""
    from PIL import Image, ImageDraw

    s = f.s
    group = np.full(len(s.p), "rest", dtype=object)
    group[f.body] = "body"
    for m in s.surface.values():
        group[m] = "surface"
    for n, m in f.panels().items():
        group[m] = n.rstrip("LR") if n != "Fin" else n
    lo, hi = s.p.min(0) - .3, s.p.max(0) + .3
    k = wide / (2 * (hi[1] - lo[1]))
    img = Image.new("RGB", (wide, int(k * max(hi[0] - lo[0], 2 * (hi[2] - lo[2]) + .5)) + 10), "white")
    draw, px = ImageDraw.Draw(img), np.array(img)
    views = ((1, 0, 0, 0, 1, -1), (0, 2, k * (hi[1] - lo[1]) + 8, 0, -1, 1),
             (1, 2, k * (hi[1] - lo[1]) + 8, k * (hi[2] - lo[2] + .4), 1, 1))

    def at(p: np.ndarray, v: tuple) -> tuple[np.ndarray, np.ndarray]:
        a, b, ox, oy, sa, sb = v
        u = p[..., a] - lo[a] if sa > 0 else hi[a] - p[..., a]
        w = p[..., b] - lo[b] if sb > 0 else hi[b] - p[..., b]
        return ox + u * k, oy + w * k

    order = np.argsort([list(COLORS)[::-1].index(g) for g in group])
    rgb = np.array([COLORS[g] for g in group])
    for v in views:
        u, w = (np.round(c[order]).astype(int) for c in at(s.p, v))
        for du in (0, 1):
            ok = (u + du < px.shape[1]) & (w < px.shape[0]) & (u >= 0) & (w >= 0)
            px[w[ok], u[ok] + du] = rgb[order][ok]
    img = Image.fromarray(px)
    draw = ImageDraw.Draw(img)
    for n, b in boxes.items():
        key = n.rstrip("LR") if n != "Rudder" else n
        color = (tuple(int(c * .6) for c in COLORS[key]) if key in COLORS else (210, 30, 30) if n.startswith(("Engine", "Fuel"))
                 else (0, 0, 0) if n.startswith(("Fus", "Cock")) else (40, 100, 30))
        for lo_b, hi_b in b:
            for v in views:
                (u0, w0), (u1, w1) = at(lo_b, v), at(hi_b, v)
                draw.rectangle([min(u0, u1), min(w0, w1), max(u0, u1), max(w0, w1)], outline=color)
    draw.text((6, 6), f.id, fill=(0, 0, 0))
    img.save(path)


def write_wires(path: Path, s: Skin, parts: dict[str, list[Box]]) -> None:
    """Replaces the aerial wires in a written file and leaves its volumes alone."""
    text = re.sub(r',\n  "wires": \[.*?\n  \]', "", path.read_text(), flags=re.S)
    numbers = lambda v: [round(float(x), 3) + 0.0 for x in v]  # noqa: E731
    rows = [json.dumps({"end": numbers(w["end"]), "path": [numbers(p) for p in w["path"]]})
            for w in aerial_wires.find(s.t, s.names, max(hi[0] for _, hi in parts["FuselageRear"]))]
    if rows:
        text = text.rstrip().removesuffix("}").rstrip() + ',\n  "wires": [\n    ' + ",\n    ".join(rows) + "\n  ]\n}\n"
    path.write_text(text)


def work(job: tuple[str, str, str]) -> str:
    aircraft, write, pictures = job
    d = json.loads((AIRCRAFT / aircraft / "aircraft.json").read_text())
    f, path = Airframe(aircraft, d, Skin(aircraft)), AIRCRAFT / aircraft / "damage.json"
    if write == "all":
        write_boxes(path, measure(f), aircraft, d)
    elif write == "wires":
        apply_metadata_in_place([aircraft])
    boxes = generic(d) | read_boxes(path)
    if write:
        write_wires(path, f.s, boxes)
    if pictures:
        sheet(f, boxes, Path(pictures) / f"{aircraft}.png")
    cover = coverage(f, boxes)
    full = {n: fill(f.s, m, boxes[n]) for n, m in f.panels().items()
            if n.endswith("R") and n in boxes and aircraft not in BIPLANE + TRIPLANE}
    return (f"[cover] {aircraft:16s} worst {min(cover.values()):4.0%}  "
            + " ".join(f"{n}={v:.0%}" + (f"(x{len(boxes[n])}, full {full[n]:.0%})" if n in full else "")
                       for n, v in cover.items() if not n.endswith("L")) + f"  body {f.body_half:.2f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aircraft", default="", help="comma-separated; default: all (--write then only renews the wires of " + ", ".join(KEEP) + ")")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--apply-metadata", action="store_true", help="stamp Spec 0157 archetype/redundancy/armor/HP metadata onto existing damage.json files without re-measuring LOD0")
    ap.add_argument("--report", action="store_true", help="only print the coverage (also printed after --write)")
    ap.add_argument("--sheet", default="", metavar="DIR")
    args = ap.parse_args()
    ids = [i for i in args.aircraft.split(",") if i]
    if not ids:
        ids = sorted(p.parent.name for p in AIRCRAFT.glob("*/aircraft.json"))
    if args.apply_metadata:
        count = apply_metadata_in_place(ids)
        print(f"[metadata] updated {count} damage.json files from {METADATA_PATH.name}")
        return
    if args.sheet:
        Path(args.sheet).mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(6) as pool:
        for line in pool.map(work, [(i, ("wires" if i in KEEP and not args.aircraft else "all") if args.write else "", args.sheet) for i in ids]):
            print(line)


if __name__ == "__main__":
    main()
