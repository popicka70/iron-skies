"""The Hradcany palace ranges, open courts and south retaining edge in 1944."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry, rotated
from gothic import face, pinnacle
from landmark_mesh import export, material


SIZE = (569.575, 186.748)
GRADE = (-250, 0)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-35, stone=(.330, .284, .223),
                     trim=(.490, .421, .316), roof=(.070, .078, .072))
    tile = material("Weathered palace clay tiles", (.194, .061, .029), .95)
    plaster = [material("Palace limewash "+name, color, .95) for name, color in (
        ("cream", (.565, .476, .336)), ("warm white", (.640, .572, .441)),
        ("ochre", (.471, .359, .233)), ("rose", (.451, .274, .193)))]
    # The cathedral and St George are independently anchored inside this frame.
    wings = (
        # Hradcany gate, first and second courts, and the Spanish Hall.
        (-249,-26,56,15,87,-3,14,22,0), (-237,-55,54,21,-6,-1,16,24,0),
        (-203,-67,47,19,-9,-1,17,25,1), (-223,17,37,17,88,0,17,23,1),
        (-220,36,66,19,0,0,16,24,0), (-216,60,60,22,4,-.5,17.5,25,1),
        (-195,-11,64,15,91,0,17,25,0), (-192,-32,33,12,96,0,18,23,1),
        (-161,-15,35,19,84,0,15.5,22,1), (-148,-43,68,24,-10,-1,16,24,0),
        # Third court and the Old Royal Palace / Vladislav Hall.
        (-134,-8,21,20,-2,0,16,23,2), (-104,-35,39,18,-4,-1,15,22,0),
        (-97,-62,45,18,-12,-2,17,24,1), (-65,-47,33,20,-6,-2,17.5,24,0),
        (-54,-25,42,15,80,-2,15.5,24,2), (-24,-37,40,29,-3,-4,16.5,26,2),
        (16,-26,37,17,88,-4,16,25,2),
        (7,-7,32,16,0,-3,16,24,2),
        (41,-28,31,20,0,-5,15,24,2), (68,-29,24,14,8,-8,13.5,20,0),
        (-125,73,45,16,-2,-1,14,21,2), (-72,66,19,15,-3,-4,13,19,2),
        (-37,65,43,13,-1,-2,15,21,1), (-2,66,30,19,-2,-2,13,20,0),
        (29,47,36,14,-4,-1,17,25,0), (40,64,27,11,88,-1,15,22,3),
        # Convent, Lobkowicz Palace, Golden Lane and eastern burgrave's residence.
        (50,53,43,11,92,-4,12,17,1), (73,68,46,14,0,-5,12,18,2),
        (96,49,48,12,92,-6,11,17,1), (121,67,51,13,3,-6,10,17,0),
        (139,43,44,16,92,-5,13,20,3), (142,-14,70,20,6,-13,10,18,0),
        (176,-2,42,18,92,-14,9,17,1), (232,11,52,17,-3,-14,9.5,17,3),
        (234,-6,57,13,4,-14,10,18,0), (211,3,27,11,90,-14,9.5,17,0),
        (161,56,18,12,0,-9,4,11,1), (179,38,13,11,90,-10,2,8,0),
        (198,51,31,17,85,-10,4,13,0), (224,57,28,11,-2,-11,3,10,1),
        (251,56,29,13,-1,-12,2.5,10,0), (266,33,24,12,82,-17,8.5,15,2),
    )
    for x, y, length, width, yaw, floor, eave, ridge, finish in wings:
        start = len(m.verts)
        a.range(0, 0, length, width, floor, eave, ridge, plaster[finish],
                roof=tile, basement=12, bay_pitch=6.5)
        rotated(m, start, x, y, yaw)
    for j, (x, y) in enumerate(((154,66),(164,67),(173,67),(184,68),(195,68),
                                 (204,68),(213,69),(225,68),(234,68),(244,68))):
        a.range(x,y,9.4,7.4,-10,-4.4+(.65 if j%3 else 0),1.5+(j%3)*.4,
                plaster[j%4], roof=tile, basement=8)

    for x,y,floor,radius,eave,roof in (
            (-73,84,-12,8.8,20.5,30), (149,73,-8,5.2,11.7,18),
            (275,80,-23,5.5,-.3,7.5)):
        a.round_stage(x,y,[(floor-9,radius*1.04),(floor,radius),(eave,radius*.94)],
                      a.wall, 12 if lod < 2 else 8)
        a.round_stage(x,y,[(eave,radius*.95),(eave+.45,radius*1.06),
                           (roof,radius*.05)],a.roof)
        for sign in (-1,1):
            a.arch(face(x,y+sign*radius*.95,0,0,sign),0,eave-4.8,1.45,3.2,pane=a.dark)
    a.onion(-192, -33, 23.4, 31.4, 2.4)
    a.onion(-104, -46, 23.4, 30.1, 2.0)
    start = len(m.verts)
    a.range(0, 0, 56, 17, -4, 19.2, 30, plaster[2],
            roof=tile, basement=12, bay_pitch=None)
    for x in (-21,-14,-7,0,7,14,21):
        for side in (-1, 1):
            a.window(face(x,side*8.5,0,0,side),0,7.2,2.6,7.4,lights=2)
        a.gable(-8.7,-1.8,x,2.8,19.15,24.5,cross=True,mat=tile)
    rotated(m, start, -6, -45, 3)
    for x, y, z in ((-259,-26,22),(-224,52,24),(-172,-48,24),
                    (19,-34,29),(154,-18,18),(265,31,15)):
        pinnacle(m,x,y,z-.8,1.0,2.4,a.trim,lod)
    a.precinct_wall([(-267,-64,0),(-237,-69,-1),(-198,-75,-1),
                     (-147,-86,-1),(-129,-88,-1.8),(-89,-73,-2),
                     (-65,-59,-3),(-34,-50,-4),(-14,-56,-5),
                     (30,-47,-6),(58,-42,-7),(92,-32,-11),
                     (120,-29,-14),(152,-23,-14),(196,-15,-15),
                     (242,-8,-16),(267,0,-19),(277,13,-18)],
                    bottom=-38,width=2.05)
    a.precinct_wall([(58,68,-4),(97,69,-6),(138,70,-8),(165,72,-9),
                     (211,71,-11),(249,71,-13),(275,77,-17)],
                    bottom=-33,width=1.65)
    # The garden walls step down towards Mala Strana rather than levelling the ridge.
    a.wall = material("Garden retaining stone", (.240, .192, .137), .96)
    for path in (
            [(-196,-82,-2.0),(-164,-89,-3.7),(-136,-97,-5.9),
             (-110,-89,-5.3),(-77,-78,-4.6),(-44,-66,-5.5),
             (-13,-62,-7.8),(15,-57,-8.7),(47,-52,-10.8),
             (82,-48,-16.1),(114,-41,-17.0),(143,-36,-17.8)],
            [(-127,-107,-8.8),(-100,-99,-10.3),(-72,-90,-10.9),
             (-43,-82,-12.0),(-16,-75,-12.9),(12,-71,-14.7),
             (44,-67,-17.9),(77,-62,-22.7),(106,-53,-24.0)]):
        a.precinct_wall(path,bottom=-36,width=1.6)


if __name__ == "__main__":
    export("prague-castle", SIZE, build, grade=GRADE)
