"""Battersea Power Station at its documented mid-1944 operating stage."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from london_common import gable_roof, hip_roof


SIZE = (169.798, 160.416)


def build(mesh, lod):
    brick = material("Battersea red-brown brick", (.31, .18, .12), .89)
    pale = material("Limestone dressings", (.68, .64, .54), .86)
    dark = material("Turbine-house industrial glazing", (.035, .05, .055), .40, .18)
    roof = material("Slate and tar roofs", (.13, .15, .16), .76, .08)
    stack = material("Cream fluted concrete chimneys", (.72, .68, .56), .89)
    stack_edge = material("Chimney shadow bands", (.31, .29, .25), .92)

    # Station A is complete. Station B is operating but incomplete in June 1944:
    # the western pair and one of the eastern pair stand; the fourth chimney and
    # full second stage complete in 1955.
    mesh.block(-43, 0, -6, 74, 145, 29, brick)
    mesh.block(32, -28, -6, 74, 92, 29, brick)
    mesh.block(-42, -83, -6, 72, 18, 23, brick)
    mesh.block(29, -83, -6, 68, 18, 23, brick)
    gable_roof(mesh, -80, -6, 0, 72.5, 29, 38, roof)
    gable_roof(mesh, -5, 69, -28, 46, 29, 37.5, roof)
    hip_roof(mesh, -43, -81, 17, 74, 19, 10, roof)
    hip_roof(mesh, 31, -81, 17, 70, 19, 10, roof)

    # Stepped Art Deco boiler-house masses around the three 101 m stacks.
    chimney_positions = ((-53, -43), (-53, 43), (42, -31))
    for x, y in chimney_positions:
        for level, (w, h) in enumerate(((25, 51), (21, 7), (17, 6))):
            base = -6+level*48 if level == 0 else 44+(level-1)*7
            mesh.block(x, y, base, w, w, h, stack if level else brick)
        sides = 24 if lod == 0 else 16 if lod == 1 else 10
        mesh.beam((x, y, 45), (x, y, 101), 10.8, stack,
                  sides=sides, end_width=7.4)
        if lod < 2:
            for z in (50, 57, 64, 72, 80, 88, 96):
                radius = 5.4-(z-45)*.014
                mesh.beam((x, y, z), (x, y, z+.35), radius*2.0,
                          stack_edge, sides=sides)
            for i in range(12 if lod == 0 else 8):
                a = math.tau*i/(12 if lod == 0 else 8)
                mesh.beam((x+5.0*math.cos(a), y+5.0*math.sin(a), 49),
                          (x+3.8*math.cos(a), y+3.8*math.sin(a), 100),
                          .11, stack_edge, sides=6)

    # Tall industrial windows and pilasters on the boiler and turbine halls.
    stride = 8 if lod == 0 else 14 if lod == 1 else 28
    for y in range(-67, 69, stride):
        mesh.block(-81.0, y, 3, .8, 4.5, 20, pale)
        mesh.block(-81.7, y, 4.0, .5, 2.8, 12, dark)
        mesh.block(-6.0, y, 3, .8, 4.5, 20, pale)
        mesh.block(-5.3, y, 4.0, .5, 2.8, 12, dark)
    for y in range(-63, 18, stride):
        mesh.block(70.0, y, 3, .8, 4.5, 20, pale)
        mesh.block(70.7, y, 4.0, .5, 2.8, 12, dark)
    for z in (6, 14, 23):
        mesh.block(-43, 0, z, 77, 147, .45, pale)
        mesh.block(32, -28, z, 76, 94, .45, pale)
    # The north and river-facing turbine halls retain their low hipped roofs.
    mesh.block(-43, 76, -4, 74, 13, 18, brick)
    hip_roof(mesh, -43, 76, 14, 76, 15, 7.5, roof)
    mesh.block(31, 27, -4, 75, 18, 19, brick)
    hip_roof(mesh, 31, 27, 15, 77, 20, 8.0, roof)

    if lod < 2:
        # Freight annexes and cooling ducts imply the full 1944 industrial
        # riverbank without importing a modern redevelopment silhouette.
        mesh.block(-72, -66, -6, 18, 23, 13, brick)
        mesh.block(-75, -39, -6, 22, 25, 10, brick)
        hip_roof(mesh, -72, -66, 7, 20, 25, 5.5, roof)
        for x in range(-78, 80, 24):
            mesh.beam((x, -91, 3), (x, -103, 3), 2.2, pale, sides=8)


if __name__ == "__main__":
    export("battersea-power-station", SIZE, build, grade=(0, -96))
