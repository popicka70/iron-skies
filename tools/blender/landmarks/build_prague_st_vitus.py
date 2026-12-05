"""The 1929-completed cathedral: twin west spires and the capped south tower."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export, material


SIZE = (127.786, 60.560)
GRADE = (-63, 3.4)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-11, stone=(.277, .238, .184),
                     trim=(.355, .307, .237), roof=(.061, .075, .081))
    a.body(-61.8, 45.0, 3.2, 43.8, 19.5)
    a.body(-62.9, 45.4, 3.7, 16.7, 36.8)
    a.gable(-63.0, 46.0, 3.7, 17.4, 36.8, 47.1)
    a.apse(44.5, 3.5, 18.0, 21.2, 19.5, 27)
    a.apse(45.0, 3.7, 13.6, 8.5, 36.8, 47.1, bottom=19)
    for side in (-1, 1):
        a.gable(-48.8, 45, 3.3+side*15.1, 13.7, 19.5, 24.1)
    a.bays((-45, -36, -26.6, -18, 15.1, 23.4, 31.2, 39.5),
           (-18.8, 25.1), 8.4, 36.8, aisle=19.5, window=4.1, centre=3.6)

    # Transept, Golden Gate and the roof over the south chapel.
    a.body(-10, 6.8, 0, 58, 21.7)
    a.body(-9.2, 5.6, 3, 52.9, 35.7, bottom=19)
    a.gable(-23.6, 29.6, -1.8, 15, 35.7, 46.8, cross=True)
    for side in (-1, 1):
        f = face(-1.8, side*29, 0, 0, side)
        a.portal(f, 0, 5.4, 10.1)
        a.window(f, 0, 20, 9.5, 13.4, lights=5, pane=a.blue)
        for x in (-8.5, 5.1):
            pinnacle(m, x, side*28.5, 33, 1.65, 8.5, a.trim, lod)
    gold = material("Golden Gate mosaic, tonal approximation", (.255, .145, .043), .85)
    gate = face(8.2, -24.4, 0, 0, -1)
    for u in (-4.4, 0, 4.4):
        a.arch(gate, u, 2.0, 3.8, 8.7, pane=a.dark)
        a.arch(gate, u, 11.2, 3.8, 3.1, pane=gold)
    a.gable(5.8, 15.0, -20.5, 8.5, 16.0, 21.0, mat=a.copper)

    for y in (-12.1, 17.4):
        a.spired_tower(-55.9, y, 14.0, 14.5, 54.8, 82.0)
    a.front(-63.05, 3.0, 18.5, 37, 48, rose=(28, 4.6))
    west = face(-63.0, 3.0, 0, -1, 0)
    for u in (-10.3, 10.3):
        a.portal(west, u, 4.3, 8.0)
    for x, y in ((-28, -22), (-18.6, -23.4), (27, -18.3), (43, -15.4),
                 (49.8, 18), (37, 24.1), (23.5, 24.8), (-22.8, 24.4)):
        pinnacle(m, x, y, 22, 1.7, 7.0, a.trim, lod)

    x, y = -16.7, -21.3
    a.stage(x, y, 15.4, 17.5, a.base, 49.7, window=(29, 15.5, 2),
            bands=(9.1, 22.1, 39.6))
    a.stage(x, y, 14.0, 15.6, 49.7, 67.7, window=(51.5, 12.3, 2),
            bands=(56.3, 62.8))
    a.parapet(x, y, 14.8, 16.1, 67.0, merlons=False)
    for dx in (-6.2, 6.2):
        for dy in (-6.8, 6.8):
            pinnacle(m, x+dx, y+dy, 65, 1.7, 7.2, a.trim, lod)
    a.round_stage(x, y, [(68, 6.3), (73.5, 5.4), (76.0, 5.1)], a.trim)
    a.onion(x, y, 76.0, 96.6, 6.3)


if __name__ == "__main__":
    export("prague-st-vitus", SIZE, build, grade=GRADE)
