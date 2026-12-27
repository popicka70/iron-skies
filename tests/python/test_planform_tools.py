"""The outline tools of spec 0138 on shapes with known answers."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import measure_planform as mp  # noqa: E402
import overlay_drawing as od  # noqa: E402


def test_ripple_sees_a_wave_and_not_a_taper():
    x = np.arange(0, 8, mp.STEP)
    assert mp.ripple(0.2 * x) < 0.002
    assert mp.ripple(0.2 * x + 0.05 * np.sin(x * 2 * np.pi / 0.8)) > 0.04


def test_hinge_gap_belongs_to_the_wing_and_a_wide_gap_does_not():
    mask = np.zeros((200, 4), bool)
    mask[50:100] = mask[103:120] = True  # 3 px = 7.5 cm hinge gap
    mask[160:170] = True
    le, te = mp.edges(mask, np.zeros(2), 80 / mp.SCALE, np.array([0.05]))[0]
    assert (round(le * mp.SCALE), round(te * mp.SCALE)) == (50, 120)


def test_area_is_carried_over_a_nacelle_and_into_the_fuselage():
    x = np.arange(0.0125, 10, mp.STEP)
    straight = 1 + 0.1 * x
    seen = np.where((x < 1.2) | ((x > 3) & (x < 4)), -2.0, straight)
    out = mp.inside(x, seen, seen > 0)
    assert np.abs(out - straight).max() < 0.01


def test_fit_finds_a_turned_drawing():
    model = Image.new("1", (300, 200))
    a = np.array(model)
    a[80:110, 5:295] = a[10:190, 140:160] = a[165:180, 100:200] = True
    model = Image.fromarray(a)
    true = np.array([np.radians(40), 0.1, 230.0, 220.0, 1.0])
    drawing = od.warp(model, (460, 440), true)
    found, score = od.fit(model, drawing, [float(v) for v in range(-180, 180, 15)], (1,))
    assert score > 0.95
    assert abs(np.degrees(found[0]) - 40) < 1.5 and abs(found[1] - 0.1) < 0.02
