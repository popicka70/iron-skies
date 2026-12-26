"""Finds the aerial wires of an aircraft model, thin loose pieces that hang free and end on the tail, and their masts.

They are baked into meshes with other hardware, so the game cannot hide them by name. ``build_hit_volumes.py``
writes their path into ``damage.json``; the damage shader drops a wire once the part it ends on has broken off,
and a mast once its foot is lost.
"""

from __future__ import annotations

import numpy as np

MIN_LENGTH = 1.5     # m, of a wire that ends on the tail
MIN_LEAD_IN = 0.3    # m, of a drop from that wire into the body
THICK = 0.013        # m, more than this at an end is a strut, mast or frame
SAG = 0.06           # of the length
TOUCH = 0.12         # m between a lead-in and its wire
MAST = 0.024         # m, radius of the thickest mast the shader can take away (it cuts 0.0245 m round the path)
STRAIGHT = 0.008     # m the written path may miss the wire by
MOST_POINTS = 5      # a wire sags; a line with more corners is something else


def groups(count: int, f: np.ndarray) -> np.ndarray:
    """Label of the connected group of each of ``count`` points; ``f``: triangles or edges as point numbers."""
    label = np.arange(count)
    while True:
        low = label.copy()
        for c in range(f.shape[1]):
            np.minimum.at(low, f[:, c], label[f].min(1))
        low = low[low]
        if (low == label).all():
            return label
        label = low


def loose_pieces(t: np.ndarray) -> list[np.ndarray]:
    """Points of each connected piece of the triangles ``t`` (n, 3, 3); a fork gives one piece per strand."""
    p, f = np.unique(np.round(t.reshape(-1, 3), 4), axis=0, return_inverse=True)
    f = f.reshape(-1, 3)
    label = groups(len(p), f)
    order = np.argsort(label, kind="stable")
    out = []
    for g in np.split(order, np.flatnonzero(np.diff(label[order])) + 1):
        out += strands(p, g, f[label[f[:, 0]] == label[g[0]]]) if len(g) < 400 else [p[g]]
    return out


def strands(p: np.ndarray, g: np.ndarray, f: np.ndarray) -> list[np.ndarray]:
    """Wires can be welded to their mast at the front end: take that out, and give each strand its nearest ring."""
    front = p[g, 0] > p[g, 0].max() - .08
    hub, rest = g[front], g[~front]
    if not len(rest):
        return [p[g]]
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    edges = edges[~np.isin(edges, hub).any(1)]
    label = groups(len(p), edges)[rest]
    parts = [rest[label == u] for u in np.unique(label)]
    if len(parts) > 2:
        return [p[g]]
    near = [p[hub[np.linalg.norm(p[hub][:, None] - p[q], axis=2).min(1).argmin()]] for q in parts]
    return [p[np.concatenate([hub[np.linalg.norm(p[hub] - n, axis=1) < .03], q])] for n, q in zip(near, parts)]


def path_of(q: np.ndarray, length: float, thick: float = THICK) -> np.ndarray | None:
    """Centre line of a wire from front to back, or None when the piece is not a wire."""
    if len(q) < 4 or np.linalg.norm(np.ptp(q, 0)) < length:
        return None
    c = q.mean(0)
    u = np.linalg.svd(q - c, full_matrices=False)[2][0]
    k = 0 if abs(u[0]) > .02 else 2  # an upright piece has no front: its x is rounding noise, so go up from the foot
    u = u if u[k] < 0 else -u  # body x points forward, z down
    s = (q - c) @ u
    span = np.ptp(s)
    if span < length or np.linalg.norm(q - c - np.outer(s, u), axis=1).max() > SAG * span:
        return None
    order = np.argsort(s)
    rings = np.split(q[order], np.flatnonzero(np.diff(s[order]) > .02) + 1)
    if max(np.linalg.norm(r - r.mean(0), axis=1).max() for r in (rings[0], rings[-1])) > thick:
        return None
    line = simplify(np.array([r.mean(0) for r in rings]))
    return line if len(line) <= MOST_POINTS else None


def simplify(line: np.ndarray) -> np.ndarray:
    a, b = line[0], line[-1]
    k = np.clip((line - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
    off = np.linalg.norm(line - a - np.outer(k, b - a), axis=1)
    i = int(off.argmax())
    if off[i] <= STRAIGHT:
        return line[[0, -1]]
    return np.concatenate([simplify(line[:i + 1])[:-1], simplify(line[i:])])


def distance(p: np.ndarray, line: np.ndarray) -> float:
    a, d = line[:-1], np.diff(line, axis=0)
    k = np.clip(((p - a) * d).sum(1) / (d * d).sum(1), 0, 1)
    return float(np.linalg.norm(p - a - k[:, None] * d, axis=1).min())


def find(t: np.ndarray, names: np.ndarray, rear_x: float) -> list[dict]:
    """Wires in body axes; ``rear_x`` is the front end of the rear fuselage."""
    main, short, masts = [], [], []
    tail_x = 0.5 * (rear_x + t[..., 0].min())
    for name in np.unique(names):
        for q in loose_pieces(t[names == name]):
            if len(q) > 400 or (line := path_of(q, MIN_LEAD_IN, MAST)) is None:
                continue
            line = line if line[0][2] > line[-1][2] else line[::-1]  # from the foot up
            if np.ptp(line[:, 2]) > np.ptp(line[:, 0]):
                masts.append(line)
            if (line := path_of(q, MIN_LEAD_IN)) is None:
                continue
            a, b = line[0], line[-1]
            # It runs high above the body to the fin, unlike a rail or frame along it.
            if a[0] - b[0] > MIN_LENGTH and b[0] < tail_x and b[2] < min(-.5, a[2] + .2):
                main.append(line)
            elif abs(b[2] - a[2]) > MIN_LEAD_IN:
                short.append(line)
    rows = [{"path": m, "end": m[-1]} for m in main]
    for s in short:
        for m in main:
            on_it = [distance(q, m) for q in np.linspace(s[0], s[-1], 20)]
            inside = m[0][0] - .15 > s[:, 0].mean() > m[-1][0] + .15  # else it is the mast or the fin post
            if min(on_it) < TOUCH and inside:
                rows.append({"path": s, "end": m[-1]})
                break
    # A mast goes with its foot: a cut between the foot and the top would leave the top in the air.
    return rows + [{"path": p, "end": p[0]} for p in masts if any(np.linalg.norm(p[-1] - m[0]) < TOUCH for m in main)]
