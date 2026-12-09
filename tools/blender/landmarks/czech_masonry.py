"""Stonework and timber-roof profiles shared by the Czech landmarks."""

import math

from batch5_masonry import Church
from gothic import face, pinnacle
from landmark_mesh import material
from masonry import silhouette_spire


class CzechMasonry(Church):
    def __init__(self, mesh, lod, *, base=-8, stone=(.29, .258, .211),
                 trim=(.37, .328, .264), roof=(.061, .075, .075)):
        super().__init__(mesh, lod, stone, trim, roof, base=base)
        self.tile = material("Weathered red clay tile", (.245, .083, .039), .92)
        self.copper = material("Patinated copper", (.083, .188, .142), .79, .16)

    def spired_tower(self, x, y, w, d, shoulder, apex, *, bottom=None):
        bottom = self.base if bottom is None else bottom
        self.stage(x, y, w, d, bottom, shoulder*.66,
                   window=(shoulder*.34, shoulder*.24, 1), bands=(shoulder*.30,))
        self.stage(x, y, w*.94, d*.94, shoulder*.66, shoulder,
                   window=(shoulder*.72, shoulder*.21, 2))
        for i in (-1, 1):
            for j in (-1, 1):
                pinnacle(self.m, x+i*w*.401, y+j*d*.401, shoulder-1,
                         min(w, d)*.19, min(9, (apex-shoulder)*.39), self.trim, self.lod)
        radius = min(w, d)*.47
        if self.lod == 2:
            silhouette_spire(self.m, x, y, shoulder, apex, radius, radius*.42, self.roof)
        else:
            self.round_stage(x, y, [(shoulder, radius),
                                     (shoulder+4, radius*.74),
                                     (apex-1.2, .17)], self.roof)
            self.cross(x, y, apex-1.2, 1.2)

    def range(self, x, y, length, width, z, eave, ridge, plaster, *, cross=False,
              roof=None, basement=0, bay_pitch=5.7):
        """One plastered courtyard wing, with evenly spaced window bays."""
        m = self.m
        w, d = (width, length) if cross else (length, width)
        m.block(x, y, z-basement, w, d, eave-z+basement, plaster)
        m.block(x, y, eave-.52, w+.42, d+.42, .44, self.trim)
        long, across = (y, x) if cross else (x, y)
        self.gable(long-length/2-.2, long+length/2+.2, across, width+.6, eave, ridge,
                   cross=cross, hips=min(width*.42, length*.35), mat=roof or self.tile,
                   rolls=length < 40)
        if self.lod == 2 or bay_pitch is None:
            return
        floors = max(1, round((eave-z)/4.7))
        for sign in (-1, 1):
            nx, ny = (sign, 0) if cross else (0, sign)
            f = face(x+nx*w/2, y+ny*d/2, 0, nx, ny)
            bays = max(2, round(length/(bay_pitch if self.lod == 0 else bay_pitch*1.4)))
            for bay in range(bays):
                u = length*.90*((bay+.5)/bays-.5)
                for floor in range(floors):
                    lo = z+1.1+(eave-z)*floor/floors
                    if self.lod == 0:
                        self.arch(f, u, lo, 1.28, 2.0, flat=True)
                    else:
                        m.add([f(u+dx, lo+dz, .06) for dx, dz in
                               ((-.64, 0), (.64, 0), (.64, 2), (-.64, 2))],
                              [(0, 1, 2, 3)], self.glass)

    def onion(self, x, y, start, apex, radius, *, roof=None):
        roof = roof or self.copper
        h = apex-start
        self.round_stage(x, y, [(start, radius*.91), (start+h*.13, radius),
                                 (start+h*.28, radius*.9), (start+h*.44, radius*.53),
                                 (start+h*.64, radius*.26)], roof, (16, 12, 8)[self.lod])
        self.round_stage(x, y, [(start+h*.64, radius*.26), (start+h*.72, radius*.32),
                                 (start+h*.82, radius*.32)], self.dark)
        self.round_stage(x, y, [(start+h*.82, radius*.38), (start+h*.90, radius*.29),
                                 (apex, .10)], roof)


def rotated(mesh, start, x, y, degrees, *, z=0):
    """Place a subassembly drawn around its own plan origin."""
    co, si = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    mesh.verts[start:] = [(x+u*co-v*si, y+u*si+v*co, h+z)
                          for u, v, h in mesh.verts[start:]]


def _open_box(m, f, u0, u1, z0, z1, p0, p1, mat):
    """5-face protruding plate on face f (omits buried back face at p0)."""
    v = [
        f(u0, z0, p0), f(u1, z0, p0), f(u1, z1, p0), f(u0, z1, p0),
        f(u0, z0, p1), f(u1, z0, p1), f(u1, z1, p1), f(u0, z1, p1),
    ]
    m.add(v, (
        (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)
    ), mat)


def _strip(m, a, b, n_dir, half_w, depth, mat):
    """3-face open-back rib along segment a->b projecting along n_dir by depth."""
    dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    nx, ny = n_dir
    # tangent perpendicular to segment in face plane
    lx, ly, lz = ny * dz, -nx * dz, nx * dy - ny * dx
    ll = math.sqrt(lx * lx + ly * ly + lz * lz)
    if ll < 1e-6:
        return
    sx, sy, sz = lx / ll * half_w, ly / ll * half_w, lz / ll * half_w
    px, py = nx * depth, ny * depth
    v = [
        (a[0] - sx, a[1] - sy, a[2] - sz),
        (a[0] + sx, a[1] + sy, a[2] + sz),
        (b[0] + sx, b[1] + sy, b[2] + sz),
        (b[0] - sx, b[1] - sy, b[2] - sz),
        (a[0] - sx + px, a[1] - sy + py, a[2] - sz),
        (a[0] + sx + px, a[1] + sy + py, a[2] + sz),
        (b[0] + sx + px, b[1] + sy + py, b[2] + sz),
        (b[0] - sx + px, b[1] - sy + py, b[2] - sz),
    ]
    m.add(v, ((4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6)), mat)


class PragueMasonry(CzechMasonry):
    """Lean, high-detail Baroque/Renaissance/Gothic helpers for Prague landmarks."""

    def __init__(self, mesh, lod, *, base=-8, stone=(.29, .258, .211),
                 trim=(.37, .328, .264), roof=(.061, .075, .075)):
        super().__init__(mesh, lod, stone=stone, trim=trim, roof=roof, base=base)
        self.brick = material("Prague chimney brick", (.265, .088, .048), .95)
        self.slate = material("Prague dark slate", (.062, .068, .072), .86, .06)
        self.iron = material("Wrought iron", (.045, .048, .052), .55, .65)
        self.gold = material("Gilded mosaic and dials", (.420, .275, .065), .55, .45)
        self.timber = material("Dark weathered timber", (.115, .078, .048), .92)

    def wall_plate(self, f, u, z, w, h, depth, mat, *, p0=-0.02):
        _open_box(self.m, f, u - w / 2, u + w / 2, z, z + h, p0, depth, mat)

    def pediment_cap(self, f, u, z, w, rise, depth, mat, *, style="tri"):
        m, lod = self.m, self.lod
        hw = w / 2
        if style == "seg" and lod == 0:
            n = 2
            pts = [(u - hw + w * i / n, z + rise * math.sin(math.pi * i / n))
                   for i in range(n + 1)]
            back = [f(uu, zz, -0.02) for uu, zz in pts]
            front = [f(uu, zz, depth) for uu, zz in pts]
            faces = [tuple(range(n + 1, 2 * (n + 1)))]
            for i in range(n):
                faces.append((i, i + 1, n + 2 + i, n + 1 + i))
            faces.append((n, 0, n + 1, 2 * n + 1))
            m.add([*back, *front], faces, mat)
        else:
            back = [f(u - hw, z, -0.02), f(u + hw, z, -0.02), f(u, z + rise, -0.02)]
            front = [f(u - hw, z, depth), f(u + hw, z, depth), f(u, z + rise, depth)]
            m.add([*back, *front], ((3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)), mat)

    def recessed_window(self, f, u, z, w, h, *, pediment_kind="none",
                        mullions=True, pane=None, trim=None, sill=True,
                        keystone=False, apron=False):
        lod = self.lod
        if lod == 2:
            return
        pane = pane or self.glass
        trim = trim or self.trim
        m = self.m
        hw = w / 2
        if lod == 1:
            m.add([f(u - hw, z, .05), f(u + hw, z, .05),
                   f(u + hw, z + h, .05), f(u - hw, z + h, .05)],
                  [(0, 1, 2, 3)], pane)
            return
        jw = max(.11, min(.17, w * .10))
        # Compact 2-tri stone surround + recessed dark pane for secondary/attic windows
        if (h < 1.65 or not mullions) and pediment_kind == "none" and not sill and not keystone:
            m.add([f(u - hw - jw, z - .06, .035), f(u + hw + jw, z - .06, .035),
                   f(u + hw + jw, z + h + .10, .035), f(u - hw - jw, z + h + .10, .035)],
                  [(0, 1, 2, 3)], trim)
            m.add([f(u - hw, z, .062), f(u + hw, z, .062),
                   f(u + hw, z + h, .062), f(u - hw, z + h, .062)],
                  [(0, 1, 2, 3)], pane)
            return
        # Extruded stone casing backing plate + glass inset on front + optional sill
        z_bot = z - (.22 if apron else .0)
        _open_box(m, f, u - hw - jw, u + hw + jw, z_bot, z + h + .12, -0.02, .09, trim)
        m.add([f(u - hw, z + .02, .105), f(u + hw, z + .02, .105),
               f(u + hw, z + h, .105), f(u - hw, z + h, .105)],
              [(0, 1, 2, 3)], pane)
        if sill:
            _open_box(m, f, u - hw - jw * 1.3, u + hw + jw * 1.3, z - .14, z + .02, -0.02, .16, trim)
        if keystone and pediment_kind == "none":
            _open_box(m, f, u - .13, u + .13, z + h - .02, z + h + .22, -0.02, .13, trim)
        if mullions and h >= 1.75:
            m.add([f(u - .04, z + .02, .118), f(u + .04, z + .02, .118),
                   f(u + .04, z + h, .118), f(u - .04, z + h, .118)], [(0, 1, 2, 3)], trim)
            tz = z + h * .55
            m.add([f(u - hw, tz - .04, .118), f(u + hw, tz - .04, .118),
                   f(u + hw, tz + .04, .118), f(u - hw, tz + .04, .118)], [(0, 1, 2, 3)], trim)
        if pediment_kind != "none":
            self.pediment_cap(f, u, z + h + .12, w + jw * 2.4, min(.54, w * .34), .16,
                              trim, style=pediment_kind)

    def arched_opening(self, f, u, z, w, h, *, trim=None, pane=None, depth=.18,
                       arch_h=None, n_seg=4, keystone=True):
        """Framed semicircular/segmental arched portal or ground-floor blind arcade."""
        m, lod = self.m, self.lod
        trim = trim or self.trim
        pane = pane or self.dark
        hw = w / 2
        ah = arch_h if arch_h is not None else min(hw * .85, h * .35)
        spring = z + h - ah
        if lod == 2:
            return
        if lod == 1:
            m.add([f(u - hw, z, .05), f(u + hw, z, .05),
                   f(u + hw, spring, .05), f(u, z + h, .05), f(u - hw, spring, .05)],
                  [(0, 1, 2, 3, 4)], pane)
            return
        jw = max(.15, w * .11)
        if depth <= .15 and not keystone:
            m.add([f(u - hw - jw, z, .035), f(u + hw + jw, z, .035),
                   f(u + hw + jw, z + h + .16, .035), f(u - hw - jw, z + h + .16, .035)],
                  [(0, 1, 2, 3)], trim)
            p_pane = .065
        else:
            _open_box(m, f, u - hw - jw, u + hw + jw, z, z + h + .22, -0.04, depth * .6, trim)
            p_pane = depth * .6 + .02
        pts = [(u - hw, z), (u + hw, z), (u + hw, spring)]
        pts += [(u + hw * math.cos(math.pi * i / n_seg),
                 spring + ah * math.sin(math.pi * i / n_seg))
                for i in range(1, n_seg)]
        pts.append((u - hw, spring))
        m.add([f(uu, zz, p_pane) for uu, zz in pts], [tuple(range(len(pts)))], pane)
        if keystone:
            _open_box(m, f, u - .16, u + .16, z + h - .06, z + h + .28, -0.02, depth, trim)

    def arcade_gallery(self, x, y, length, depth, yaw, z0, z_top, bays, plaster,
                       trim=None, *, back_mat=None, second_tier=False):
        """Renaissance/Baroque open-feeling arcaded courtyard loggia gallery."""
        m, lod = self.m, self.lod
        trim = trim or self.trim
        back = back_mat or self.dark
        start = len(m.verts)
        # Solid structural backing core + recessed shadow backing
        m.block(0, 0, z0 - 2.0, length, depth, z_top - z0 + 2.0, plaster)
        bay_w = (length - 1.2) / max(1, bays)
        f = face(0, -depth / 2, 0, 0, -1)
        if lod < 2:
            # Ground floor arcade
            t1_h = (z_top - z0) * (.48 if second_tier else .85)
            # Impost cornice band
            _open_box(m, f, -length / 2 - .1, length / 2 + .1, z0 + t1_h - .22, z0 + t1_h + .14,
                      -0.04, .28, trim)
            for bi in range(bays):
                u = -length / 2 + .6 + (bi + .5) * bay_w
                self.arched_opening(f, u, z0 + .1, bay_w * .68, t1_h - .55,
                                    trim=trim, pane=back, depth=.24)
            # Piers between bays
            if lod == 0:
                for bi in range(bays + 1):
                    pu = -length / 2 + .6 + bi * bay_w
                    _open_box(m, f, pu - .24, pu + .24, z0, z0 + t1_h, -0.04, .22, trim)
            if second_tier:
                z1 = z0 + t1_h + .14
                t2_h = z_top - z1 - .3
                _open_box(m, f, -length / 2 - .1, length / 2 + .1, z_top - .35, z_top + .05,
                          -0.04, .28, trim)
                for bi in range(bays):
                    u = -length / 2 + .6 + (bi + .5) * bay_w
                    self.arched_opening(f, u, z1 + .45, bay_w * .62, max(1.6, t2_h - .75),
                                        trim=trim, pane=back, depth=.20)
                    if lod == 0:
                        _open_box(m, f, u - bay_w * .36, u + bay_w * .36, z1, z1 + .55,
                                  -0.04, .18, trim)
        rotated(m, start, x, y, yaw)

    def hip_or_mansard_roof(self, x, y, length, width, eave, ridge, mat, *,
                            style="hip", dormers=0, chimneys=0, brick_mat=None):
        m, lod = self.m, self.lod
        hl, hw = length / 2, width / 2
        if style == "mansard" and ridge > eave + 2.5:
            mid_z = eave + (ridge - eave) * .58
            inset = min(hw * .26, hl * .18, 2.2)
            hips = min((hw - inset) * .78, (hl - inset) * .45)
            lo = [(x - hl, y - hw, eave), (x + hl, y - hw, eave),
                  (x + hl, y + hw, eave), (x - hl, y + hw, eave)]
            mid = [(x - hl + inset, y - hw + inset, mid_z),
                   (x + hl - inset, y - hw + inset, mid_z),
                   (x + hl - inset, y + hw - inset, mid_z),
                   (x - hl + inset, y + hw - inset, mid_z)]
            ra = (x - hl + inset + hips, y, ridge)
            rb = (x + hl - inset - hips, y, ridge)
            m.add([*lo, *mid, ra, rb], [
                (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
                (4, 5, 9, 8), (5, 6, 9), (6, 7, 8, 9), (7, 4, 8),
            ], mat)
            if lod < 2:
                m.beam(ra, rb, .16, self.seam)
            dormer_z = eave + (mid_z - eave) * .25
            dormer_in = inset * .24
        else:
            hips = min(hw * .88, hl * .44) if style == "hip" else 0.0
            lo = [(x - hl, y - hw, eave), (x + hl, y - hw, eave),
                  (x + hl, y + hw, eave), (x - hl, y + hw, eave)]
            ra, rb = (x - hl + hips, y, ridge), (x + hl - hips, y, ridge)
            m.add([*lo, ra, rb], [(0, 1, 5, 4), (2, 3, 4, 5)], mat)
            m.add([*lo, ra, rb], [(1, 2, 5), (3, 0, 4)], mat if hips > .1 else self.wall)
            if lod < 2:
                m.beam(ra, rb, .18, self.seam)
            dormer_z = eave + (ridge - eave) * .24
            dormer_in = hw * .24

        if lod == 0 and dormers > 0 and length > 14:
            for k in range(dormers):
                dx = x + (length - 8) * ((k + .5) / dormers - .5)
                for side in (-1, 1):
                    dy = y + side * (hw - dormer_in)
                    m.block(dx, dy, dormer_z - .35, 1.32, 1.55, 1.45, self.trim)
                    m.block(dx, dy, dormer_z + 1.10, 1.56, 1.85, .88, mat, top=(.18, 1.55))
                    fd = face(dx, dy + side * .79, 0, 0, side)
                    m.add([fd(-.42, dormer_z + .14, .04), fd(.42, dormer_z + .14, .04),
                           fd(.42, dormer_z + .92, .04), fd(-.42, dormer_z + .92, .04)],
                          [(0, 1, 2, 3)], self.dark)

        if lod == 0 and chimneys > 0 and length > 12:
            bmat = brick_mat or self.brick
            for k in range(chimneys):
                cx = x + (length * .58) * ((k + .5) / chimneys - .5)
                cy = y + (.9 if k % 2 == 0 else -.9)
                m.block(cx, cy, ridge - 1.4, 1.15, .90, 3.0, bmat)
                m.block(cx, cy, ridge + 1.6, 1.38, 1.12, .24, self.trim)
                m.block(cx, cy, ridge + 1.84, .82, .42, .36, bmat)

    def palace_wing(self, x, y, length, width, yaw, floor, eave, ridge, plaster, *,
                    roof=None, basement=12, plinth_h=3.0, floors=3, bay_pitch=7.2,
                    sides="NSEW", roof_style="mansard", pediments="alt",
                    pilasters=True, dormers=0, chimneys=0, dormer_density=14.0,
                    rustication=False, frieze=False, attic_windows=False, risalit=False):
        """Articulated Baroque/Renaissance palace wing placed around (x, y) rotated by yaw."""
        m, lod = self.m, self.lod
        start = len(m.verts)
        roof_mat = roof or self.tile
        plinth_top = floor + min(plinth_h, max(1.0, (eave - floor) * .60))
        if lod == 2:
            m.block(0, 0, floor - basement, length, width, eave - (floor - basement), plaster)
        else:
            m.block(0, 0, floor - basement, length, width, plinth_top - (floor - basement), self.wall)
            m.block(0, 0, plinth_top, length, width, eave - plinth_top, plaster)
            m.block(0, 0, eave - .48, length + .46, width + .46, .48, self.trim)
            if lod == 0:
                m.block(0, 0, plinth_top - .18, length + .34, width + .34, .30, self.trim)
                if floors >= 3:
                    belt_z = plinth_top + (eave - plinth_top) * .54
                    m.block(0, 0, belt_z - .12, length + .24, width + .24, .22, self.trim)
                if frieze and eave - plinth_top > 5.0:
                    m.block(0, 0, eave - 1.05, length + .20, width + .20, .57, self.trim)
                if rustication:
                    # Horizontal banded stone ashlar courses on ground-floor plinth
                    rz = floor + .85
                    while rz < plinth_top - .35:
                        m.block(0, 0, rz, length + .16, width + .16, .16, self.trim)
                        rz += 1.05

        if dormers is True:
            dormers = max(0, int(length / dormer_density))
        self.hip_or_mansard_roof(0, 0, length + .5, width + .5, eave, ridge, roof_mat,
                                 style=roof_style, dormers=dormers, chimneys=chimneys)

        if lod < 2 and bay_pitch is not None:
            side_defs = {
                "N": (0, width / 2, 0, 1, length),
                "S": (0, -width / 2, 0, -1, length),
                "E": (length / 2, 0, 1, 0, width),
                "W": (-length / 2, 0, -1, 0, width),
            }
            for key in sides:
                px, py, nx, ny, span = side_defs[key]
                if span < 5.0:
                    continue
                f = face(px, py, 0, nx, ny)
                bays = max(2 if span > 9.0 else 1,
                           round((span - 2.0) / (bay_pitch if lod == 0 else bay_pitch * 1.8)))
                has_ris = risalit and lod == 0 and span >= 28.0 and bays >= 7
                rw = min(span * .28, 13.5) if has_ris else 0.0
                if has_ris:
                    _open_box(m, f, -rw / 2, rw / 2, plinth_top, eave - .45, -0.02, .32, plaster)
                    _open_box(m, f, -rw / 2 - .15, rw / 2 + .15, eave - .48, eave, -0.02, .46, self.trim)
                    self.pediment_cap(f, 0, eave, rw + .4, min(2.6, rw * .20), .46, self.trim, style="tri")
                if pilasters and lod == 0:
                    pil_step = 1 if bays <= 4 else 2
                    pil_top = eave - (1.05 if frieze else .45)
                    for bi in range(0, bays + 1, pil_step):
                        pu = (span - 1.2) * (bi / bays - .5)
                        p_off = .32 if (has_ris and abs(pu) <= rw * .52) else 0.0
                        _strip(m, f(pu, plinth_top, p_off), f(pu, pil_top, p_off),
                               (nx, ny), .22, .11, self.trim)
                for bi in range(bays):
                    u = (span - 2.2) * ((bi + .5) / bays - .5) if bays > 1 else 0.0
                    in_ris = has_ris and abs(u) <= rw * .46
                    fr = face(px + nx * (.32 if in_ris else 0.0),
                              py + ny * (.32 if in_ris else 0.0), 0, nx, ny)
                    if lod == 0 and pediments != "none" and plinth_top - floor >= 2.2:
                        gh = min(1.65, plinth_top - floor - 1.05)
                        if rustication:
                            self.arched_opening(f, u, floor + .55, 1.30, gh + .35,
                                                trim=self.trim, pane=self.dark,
                                                depth=.13, n_seg=2, keystone=False)
                        else:
                            m.add([f(u - .64, floor + .80, .035), f(u + .64, floor + .80, .035),
                                   f(u + .64, floor + .88 + gh, .035), f(u - .64, floor + .88 + gh, .035)],
                                  [(0, 1, 2, 3)], self.trim)
                            m.add([f(u - .52, floor + .85, .065), f(u + .52, floor + .85, .065),
                                   f(u + .52, floor + .82 + gh, .065), f(u - .52, floor + .82 + gh, .065)],
                                  [(0, 1, 2, 3)], self.dark)
                    upper_floors = max(1, floors - 1)
                    top_lim = eave - (1.45 if attic_windows and floors >= 3 else .6)
                    avail = top_lim - plinth_top
                    for uf in range(upper_floors):
                        fz = plinth_top + .62 + avail * (uf / upper_floors)
                        wh = min(2.35 if uf == 0 else 1.55, avail / upper_floors - .88)
                        if wh < .75:
                            continue
                        ped = "none"
                        if lod == 0 and uf == 0 and pediments != "none":
                            ped = ("tri", "seg")[bi % 2] if pediments == "alt" else pediments
                        hero_bay = (uf == 0 and pediments != "none")
                        self.recessed_window(fr, u, fz, 1.28, wh, pediment_kind=ped,
                                             mullions=(hero_bay and wh >= 1.85),
                                             sill=hero_bay, keystone=(lod == 0 and hero_bay),
                                             apron=(lod == 0 and hero_bay and wh >= 2.0))
                    if lod == 0 and attic_windows and floors >= 3 and eave - plinth_top > 6.5:
                        self.recessed_window(fr, u, eave - 1.48, 1.05, .62, pediment_kind="none",
                                             mullions=False, sill=False)

        rotated(m, start, x, y, yaw)

    def lean_lancet(self, f, u, z, w, h, *, lights=3, pane=None):
        m, lod = self.m, self.lod
        pane = pane or self.glass
        r = w / 2
        spring = h - min(r * .85, h * .29)
        n = (4, 2, 1)[lod]
        prof = [(-r, 0), (r, 0), (r, spring)]
        prof += [(r * (1 - t * t), spring + (h - spring) * t)
                 for t in (i / n for i in range(1, n))]
        prof += [(0, h), *((-uu, zz) for uu, zz in reversed(prof[2:]))]
        m.add([f(u + uu, z + zz, .04) for uu, zz in prof], [tuple(range(len(prof)))], pane)
        # Normal direction of face f
        p0, p1 = f(0, 0, 0), f(0, 0, 1)
        n_dir = (p1[0] - p0[0], p1[1] - p0[1])
        hw = max(.08, w * .045)
        for a, b in zip(prof, prof[1:] + prof[:1]):
            _strip(m, f(u + a[0], z + a[1], .03), f(u + b[0], z + b[1], .03), n_dir, hw, .11, self.trim)
        if lod < 2 and lights > 1:
            for i in range(1, lights):
                mu = u + w * (i / lights - .5)
                _strip(m, f(mu, z, .03), f(mu, z + h - w * .18, .03), n_dir, .065, .09, self.trim)
            _strip(m, f(u - r, z + h * .55, .03), f(u + r, z + h * .55, .03), n_dir, .065, .09, self.trim)

    def lean_rose(self, f, u, z, r):
        m, lod = self.m, self.lod
        n = (36, 18, 10)[lod]
        p0, p1 = f(0, 0, 0), f(0, 0, 1)
        n_dir = (p1[0] - p0[0], p1[1] - p0[1])

        def pt(rad, i, depth):
            a = math.tau * i / n
            return f(u + rad * math.cos(a), z + rad * math.sin(a), depth)

        for i in range(n):
            m.add([f(u, z, .045), pt(r, i, .045), pt(r, i + 1, .045)], [(0, 1, 2)],
                  self.blue if (i // 2) % 3 else self.glass)
            for t in (1.0, .78, .44, .18)[:(4, 3, 2)[lod]]:
                _strip(m, pt(t * r, i, .05), pt(t * r, i + 1, .05), n_dir, .035 * r, .14, self.trim)
            if i % (3 if lod == 0 else 2) == 0:
                _strip(m, pt(r * .16, i, .05), pt(r * .97, i, .05), n_dir, .032 * r, .15, self.trim)

    def lean_pinnacle(self, x, y, z, w, h, *, ornate=True):
        m, lod = self.m, self.lod
        m.block(x, y, z, w, w, h * .40, self.trim, top=(w * .74, w * .74))
        self.round_stage(x, y, [
            (z + h * .40, w * .48), (z + h * .52, w * .46),
            (z + h * .88, w * .12), (z + h, .04),
        ], self.trim, sides=(6, 5, 4)[lod], phase=math.pi / 4)
        if lod == 0 and ornate:
            for k in range(4):
                a = math.tau * k / 4 + math.pi / 4
                ux, uy = math.cos(a), math.sin(a)
                for lv in (.58, .72):
                    rr = w * (.95 - lv)
                    m.block(x + ux * rr, y + uy * rr, z + h * lv, w * .18, w * .18, w * .26, self.trim,
                            top=(w * .06, w * .06))

    def lean_flyers(self, start, end, outer, *, h1, h2, width=2.2):
        m, lod = self.m, self.lod
        x, y = end
        m.block(x, y, self.base, width, width * 1.22, outer - self.base, self.wall,
                top=(width * .72, width * .80))
        m.block(x, y, outer - .5, width * .84, width * .94, .60, self.trim)
        self.lean_pinnacle(x, y, outer, width * .72, 5.4, ornate=(lod == 0))
        n = (7, 4, 2)[lod]
        for low, high in ((outer * .62, h1), (outer - .9, h2)):
            pts = [(x + (start[0] - x) * t, y + (start[1] - y) * t, low + (high - low) * t ** .65)
                   for t in (i / n for i in range(n + 1))]
            for a, b in zip(pts, pts[1:]):
                m.beam(a, b, width * .36, self.wall, depth=1.25)
