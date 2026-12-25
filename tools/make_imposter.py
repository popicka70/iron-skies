#!/usr/bin/env python3
"""Write ``model/imposter.png``: the grey side silhouette shown from 1.5 to 6 km.

Run it after a change of an aircraft's shape. The propeller is included and the undercarriage is not.

    python3 tools/make_imposter.py --aircraft pe2 [il2m3 ...]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from check_airframe_skin import AIRCRAFT, load

SIZE, WIDTH, GREY, OVERSAMPLE = 951, 880, 110, 4  # AircraftVisual.BuildImposter: length = 0.88 * width
HIDDEN = ("Needle", "Cockpit", "Fallback", "Gear", "PropDisc")


def silhouette(glb: Path) -> Image.Image:
    tri = load(glb, (), HIDDEN)[0]
    pts = tri[:, :, [2, 1]]  # nose left, up is up
    low, high = pts.reshape(-1, 2).min(0), pts.reshape(-1, 2).max(0)
    px = (pts - low) * (WIDTH * OVERSAMPLE / (high[0] - low[0]))
    px[:, :, 0] += (SIZE - WIDTH) / 2 * OVERSAMPLE
    height = (high[1] - low[1]) * WIDTH / (high[0] - low[0])
    px[:, :, 1] = ((SIZE + height) / 2) * OVERSAMPLE - px[:, :, 1]
    mask = Image.new("L", (SIZE * OVERSAMPLE,) * 2)
    draw = ImageDraw.Draw(mask)
    for t in px:
        draw.polygon([tuple(p) for p in t], fill=255)
    out = Image.new("RGBA", (SIZE, SIZE), (GREY, GREY, GREY, 0))
    out.putalpha(mask.resize((SIZE, SIZE), Image.Resampling.BOX))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--aircraft", nargs="+", required=True)
    for a in ap.parse_args().aircraft:
        model = AIRCRAFT / a / "model"
        image = silhouette(model / f"{a}_lod0.glb")
        image.save(model / "imposter.png", optimize=True)
        print(f"{a}: {np.count_nonzero(np.asarray(image)[..., 3] > 127)} px")


if __name__ == "__main__":
    main()
