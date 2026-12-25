"""What stands in the pilot's view through and around the reflector glass.

The window is the reflector glass seen from the pilot's eye, widened to each side, from the top of the
sight body up. Every opaque thing in it except the ordinary view limits (cowling, windscreen frame) is
clutter: glass clips, knobs, a cap on the cowling. Two numbers are compared with a photo of the real
sight, because less is not automatically better - the clips have to be there:

* ``excess``: clutter area / glass area, above ``reference_ratio``;
* ``high``: clutter above ``reference_height`` of the glass (0 = foot, 1 = top) / glass area.
"""

from __future__ import annotations

from collections import Counter
import math

import numpy as np

from .mesh import Mesh
from .see_through import _named, opaque_part

WIDEN = 0.25  # of the glass width, to each side


def measure(parts: list[Mesh], exterior: list[Mesh], config: dict, bvh_factory, step_deg: float = 0.05) -> dict:
    settings = config["sight_view"]
    eye = np.asarray(config["pilot"]["eye_m"], dtype=float)
    glass = [m for m in parts if _named(m.name, settings.get("glass_objects", ["ReflectorPane"]))]
    body = [m for m in parts if _named(m.name, settings["body_objects"])]
    if not glass or not body:
        return {"available": False, "reason": "no part matches glass_objects or body_objects"}

    def angles(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        d = points - eye
        return np.degrees(np.arctan2(d[:, 0], d[:, 1])), np.degrees(np.arctan2(d[:, 2], np.hypot(d[:, 0], d[:, 1])))

    glass_yaw, glass_pitch = angles(np.concatenate([m.vertices for m in glass]))
    _, body_pitch = angles(np.concatenate([m.vertices for m in body]))
    foot, top = max(float(body_pitch.max()), float(glass_pitch.min())), float(glass_pitch.max())
    widen = (glass_yaw.max() - glass_yaw.min()) * WIDEN
    limits = settings.get("view_limits", [])
    solids = []
    for mesh in [*(p for p in map(opaque_part, parts) if p is not None),
                 *(m for m in exterior if _named(m.name, settings.get("exterior_objects", [])))]:
        yaw, pitch = angles(mesh.vertices)
        ahead = mesh.vertices[:, 1] > eye[1]
        if ahead.any() and pitch[ahead].max() >= foot and yaw[ahead].min() <= glass_yaw.max() + widen \
                and yaw[ahead].max() >= glass_yaw.min() - widen:
            solids.append((mesh.name, bvh_factory(mesh)))
    pane = bvh_factory(glass)
    glass_rays, high, blocked = 0, 0, Counter()
    limit_height = foot + settings["reference_height"] * (top - foot)
    for pitch in np.arange(foot + step_deg / 2, top, step_deg):
        for yaw in np.arange(glass_yaw.min() - widen, glass_yaw.max() + widen, step_deg):
            c = math.cos(math.radians(pitch))
            direction = np.array((math.sin(math.radians(yaw)) * c, math.cos(math.radians(yaw)) * c,
                                  math.sin(math.radians(pitch))))
            glass_rays += math.isfinite(pane.ray_distance(eye, direction))
            reach, name = min(((tree.ray_distance(eye, direction), name) for name, tree in solids),
                              default=(math.inf, ""))
            if math.isfinite(reach) and not _named(name, limits):
                blocked[name.split(".")[0]] += 1
                high += pitch > limit_height
    if not glass_rays:
        return {"available": False, "reason": "the glass is not visible from the eye"}
    ratio = sum(blocked.values()) / glass_rays
    return {"available": True, "ratio": round(ratio, 4),
            "excess": round(max(0.0, ratio - settings["reference_ratio"]), 4), "high": round(high / glass_rays, 4),
            "glass_deg": [round(foot, 2), round(top, 2)],
            "parts": {name: round(count / glass_rays, 4) for name, count in blocked.most_common()}}
