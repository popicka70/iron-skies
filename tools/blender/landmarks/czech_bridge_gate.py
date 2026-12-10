"""High Gothic sandstone masonry for the Charles Bridge gate towers, Prague.

Old Town Bridge Tower (*Staromestska mostecka vez*, Peter Parler, 1357-1380):
the sculpted fronts with the heraldic frieze, the three-niche statue gallery
(Charles IV, Wenceslas IV, St Vitus), the pointed gate vault with its
portcullis groove, traceried belfry windows and the corbelled gallery with four
corner bartizans under the steep slate hip.

Lesser Town towers (*Malostranske mostecke veze*): the late-Gothic gate tower
of 1464 with a machicolated gallery and corner turrets, Judith's Tower
(*Juditina vez*, Romanesque core with Renaissance sgraffito bands and gable) and
the low crenellated bridge gate that links them.

Frame: metres, Z up, ground at 0, origin at the OSM placement centre.  +X is
the bridge axis (east toward the Old Town for the east gate), +Y the north
bank.  The envelope, heading, origin and footing depth stay exactly as the
placement set them; the models are only denser inside that frame.

Round 43P (model-only polish): every wall is articulated by proud ashlar
courses, and every applied detail sits on a fixed depth ladder whose steps are
wider than the audited coplanar tolerance, so no two same-facing faces can
share a plane.
"""

import math

from czech_masonry import PragueMasonry, _open_box
from gothic import face
from landmark_mesh import material
from masonry import figure, section

# Bohemian sandstone, linear RGB.  Every light tone stays <= 0.43 so noon sun
# on the sunlit faces never clips; the dark courses carry the weathering.
STONE = (.268, .228, .172)
TRIM = (.352, .302, .232)
ROOF = (.062, .070, .075)

# Applied-detail depth ladder above the wall plane (metres).  Any two rungs are
# more than the 0.03 m coplanar tolerance apart.
P_COURSE = .050
P_PANE = .095
P_HOOD = .140
P_JAMB = .185
P_TRIM = .230
P_CHARGE = .275
P_CANOPY = .320


def _profile(w, h, n):
    """Two-centred pointed arch: left spring -> apex -> right spring."""
    w2 = w / 2
    c = (h * h - w2 * w2) / w
    r = c + w2
    th = math.atan2(h, c)
    left = [(c + r * math.cos(math.pi - th * i / n),
             r * math.sin(math.pi - th * i / n)) for i in range(n + 1)]
    return left + [(-u, z) for u, z in reversed(left[:-1])]


def _window_profile(w, h):
    """Rectangular jambs up to a pointed head, as (u, z) from the sill."""
    rise = min(w * .86, h * .52)
    spring = h - rise
    arch = _profile(w, rise, 6)
    return [(-w / 2, 0.0), (w / 2, 0.0)] + [(u, spring + z)
                                            for u, z in arch[-2::-1]]


def _prism_x(m, x0, x1, prof, mat):
    """Extrude a CCW (y, z) profile along +X with outward normals."""
    m.prism([(x0, u, v) for u, v in prof], [(x1, u, v) for u, v in prof], mat)


def _fprism(m, f, prof, p0, p1, mat):
    """Extrude a CCW (u, z) profile along the face normal, closed."""
    m.prism([f(u, z, p0) for u, z in prof], [f(u, z, p1) for u, z in prof], mat)


def _fplate(m, f, prof, depth, mat, *, back=-.03):
    """Open-backed plate on a wall face (no buried back face)."""
    n = len(prof)
    m.add([f(u, z, back) for u, z in prof] + [f(u, z, depth) for u, z in prof],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(range(n, 2 * n))], mat)


def _hash(i, n):
    return ((i * 1103515245 + 12345) >> 9) % n


class Gate(PragueMasonry):
    """Sandstone gate-tower stonework with a strict no-flush-face discipline."""

    def __init__(self, mesh, lod, *, base, stone=STONE, trim=TRIM, roof=ROOF):
        super().__init__(mesh, lod, base=base, stone=stone, trim=trim, roof=roof)
        self.stone = self.wall
        self.stone_lt = material("Sunlit sandstone ashlar", (.331, .286, .214), .93)
        self.stone_dk = material("Weathered sandstone course", (.194, .162, .121), .95)
        self.sand = material("Fine sandstone dressings", (.386, .330, .250), .90)
        self.shadow = material("Gate passage shadow", (.039, .033, .028), .98,
                               double_sided=True)
        self.heraldry = material("Heraldic relief stone", (.294, .206, .107), .92)
        self.heraldry_lt = material("Heraldic field stone", (.400, .336, .212), .91)

    # ---------------------------------------------------------------- courses
    def courses(self, f, u0, u1, z0, z1, *, ch=.58, gap=.07, plen=2.35,
                skip=(), hole=None):
        """Proud ashlar courses in a running bond; never flush with the wall.

        ``skip`` lists (z0, z1) bands of horizontal mouldings: a course whose
        head would land within 0.06 m of a band edge is left out, so the two
        horizontal faces can never be coplanar.  ``hole`` is a u range (a gate
        opening) that must stay clear.
        """
        m, lod = self.m, self.lod
        if lod == 2:
            return
        step = ch + gap
        rows = int((z1 - z0) / step)
        n = 0
        for row in range(rows):
            z = z0 + row * step
            if any(z < b + .06 and z + ch > a - .06 for a, b in skip):
                continue
            off = -.5 * plen if row % 2 else 0.0
            u = u0 + .09 + off
            while u < u1 - .12:
                a = max(u, u0 + .09)
                b = min(u + plen, u1 - .09)
                clear = hole is None or b < hole[0] or a > hole[1]
                if b - a > .55 and clear:
                    tone = (self.stone, self.stone_lt, self.stone,
                            self.stone_dk)[_hash(n + row, 7) % 4]
                    _open_box(m, f, a, b, z, z + ch, -.03, P_COURSE, tone)
                    n += 1
                u += plen + .08

    def quoins(self, f, u0, z0, z1, *, w=.62, ch=.68, depth=.095):
        """Dressed corner stones in alternating bond, proud of the wall.

        The stones keep one column so the facade programmes can rely on the
        corner band being clear; only their length alternates.
        """
        m, lod = self.m, self.lod
        if lod == 2:
            return
        z = z0
        k = 0
        while z < z1 - .4:
            _open_box(m, f, u0, u0 + (w if k % 2 == 0 else w * .62), z,
                      z + ch, -.03, depth, self.sand)
            z += ch + .06
            k += 1

    # --------------------------------------------------------------- tracery
    def pointed_window(self, f, u, z, w, h, *, lights=2, pane=None,
                       mullions=True, sill=True, cusps=True):
        """Traceried pointed window: dark lights, stone mullions, hood mould."""
        m, lod = self.m, self.lod
        pane = pane or self.glass
        prof = _window_profile(w, h)
        m.add([f(uu + u, zz + z, P_PANE) for uu, zz in prof],
              [tuple(range(len(prof)))], pane)
        if lod == 2:
            return
        r = w / 2
        rise = min(w * .86, h * .52)
        spring = z + h - rise
        head = [(uu + u, zz + spring) for uu, zz in
                _profile(w + .30, rise + .12, 5 if lod == 0 else 3)]
        for a, b in zip(head, head[1:]):
            m.beam(f(a[0], a[1], P_HOOD), f(b[0], b[1], P_HOOD),
                   max(.13, w * .06), self.sand, depth=.10)
        for s in (-1, 1):
            _open_box(m, f, u + s * r - .09, u + s * r + .09, z - .06, spring,
                      -.03, P_JAMB, self.sand)
        if sill:
            _open_box(m, f, u - r - .16, u + r + .16, z - .19, z + .04, -.03,
                      P_TRIM, self.sand)
        if mullions and lights > 1 and lod == 0:
            for i in range(1, lights):
                mu = u + w * (i / lights - .5)
                m.beam(f(mu, z, .160), f(mu, spring - rise * .10, .160),
                       max(.10, w * .035), self.sand, depth=.08)
            m.beam(f(u - r * .92, z + h * .46, .160),
                   f(u + r * .92, z + h * .46, .160), .10, self.sand, depth=.08)
        if cusps and lod == 0 and h > 1.6:
            rr = w / (2.9 * lights)
            for i in range(lights):
                cu = u + w * ((i + .5) / lights - .5)
                cv = spring - rr * 1.15
                for j in range(6):
                    a0, a1 = j * math.tau / 6, (j + 1) * math.tau / 6
                    m.beam(f(cu + rr * math.cos(a0), cv + rr * math.sin(a0), .160),
                           f(cu + rr * math.cos(a1), cv + rr * math.sin(a1), .160),
                           .085, self.sand, depth=.07)

    def blind_lancet(self, f, u, z, w, h, *, lights=1, panel=None):
        """Shallow blind lancet: recessed stone panel with a moulded head."""
        m, lod = self.m, self.lod
        prof = _window_profile(w, h)
        m.add([f(u + uu, z + zz, P_PANE) for uu, zz in prof],
              [tuple(range(len(prof)))], panel or self.dark)
        if lod == 2:
            return
        rise = min(w * .86, h * .52)
        spring = z + h - rise
        head = [(u + uu, zz + spring) for uu, zz in
                _profile(w + .26, rise + .10, 5 if lod == 0 else 3)]
        for a, b in zip(head, head[1:]):
            m.beam(f(a[0], a[1], P_HOOD), f(b[0], b[1], P_HOOD),
                   max(.12, w * .09), self.sand, depth=.09)
        for s in (-1, 1):
            _open_box(m, f, u + s * w / 2 - .08, u + s * w / 2 + .08, z,
                      spring, -.03, P_JAMB, self.sand)
        if lod == 0 and lights > 1:
            for i in range(1, lights):
                mu = u + w * (i / lights - .5)
                m.beam(f(mu, z, .170), f(mu, spring, .170), .075, self.sand,
                       depth=.07)

    def trefoil(self, f, u, z, w, h):
        """Gothic trefoil blind tracery in a pointed panel."""
        m, lod = self.m, self.lod
        rise = min(w * .80, h * .55)
        prof = [(-w / 2, 0.0), (w / 2, 0.0)] + [(uu, zz + h - rise)
                                                for uu, zz in
                                                _profile(w, rise, 6)[-2::-1]]
        m.add([f(u + uu, z + zz, P_PANE) for uu, zz in prof],
              [tuple(range(len(prof)))], self.dark)
        if lod == 2:
            return
        if lod == 0:
            r = w * .215
            for k in range(3):
                a0 = math.pi / 2 + k * math.tau / 3
                cu = u + math.cos(a0) * r * 1.02
                cv = z + h * .46 + math.sin(a0) * r * 1.02
                for j in range(6):
                    t0 = a0 + math.pi + math.pi * j / 6
                    t1 = a0 + math.pi + math.pi * (j + 1) / 6
                    m.beam(f(cu + r * math.cos(t0), cv + r * math.sin(t0), .165),
                           f(cu + r * math.cos(t1), cv + r * math.sin(t1), .165),
                           .085, self.sand, depth=.07)
        head = [(u + uu, zz + z + h - rise) for uu, zz in
                _profile(w + .24, rise + .09, 4)]
        for a, b in zip(head, head[1:]):
            m.beam(f(a[0], a[1], P_HOOD), f(b[0], b[1], P_HOOD), .12,
                   self.sand, depth=.07)

    def heraldic_shield(self, f, u, z, w, h, *, charge=0):
        """Carved heater shield in low relief (stylised, not a coat copy)."""
        m, lod = self.m, self.lod
        half = w / 2
        outline = [(u - half * .92, z), (u, z - h * .10), (u + half * .92, z),
                   (u + half, z + h * .52), (u + half * .78, z + h * .86),
                   (u, z + h), (u - half * .78, z + h * .86),
                   (u - half, z + h * .52)]
        _fprism(m, f, outline, -.03, P_PANE + .01, self.heraldry)
        if lod == 2:
            return
        _fplate(m, f, [(u - half * .70, z + h * .14), (u, z + h * .06),
                       (u + half * .70, z + h * .14),
                       (u + half * .62, z + h * .74), (u, z + h * .87),
                       (u - half * .62, z + h * .74)],
                P_HOOD + .01, self.heraldry_lt)
        if lod == 0:
            style = charge % 4
            if style == 1:
                _open_box(m, f, u - half * .58, u + half * .58,
                          z + h * .40, z + h * .56, P_JAMB, P_JAMB + .03,
                          self.heraldry)
            elif style == 2:
                _open_box(m, f, u - half * .11, u + half * .11,
                          z + h * .12, z + h * .80, P_JAMB, P_JAMB + .03,
                          self.heraldry)
            elif style == 3:
                _open_box(m, f, u - half * .58, u + half * .58,
                          z + h * .40, z + h * .54, P_JAMB, P_JAMB + .03,
                          self.heraldry)
                _open_box(m, f, u - half * .10, u + half * .10,
                          z + h * .16, z + h * .78, P_JAMB, P_JAMB + .03,
                          self.heraldry)
            else:
                for s in (-1, 1):
                    _open_box(m, f, u + s * half * .18 - half * .12,
                              u + s * half * .18 + half * .12,
                              z + h * .30, z + h * .70, P_JAMB, P_JAMB + .03,
                              self.heraldry)

    def statue_niche(self, f, u, z, w, h, *, pose=0):
        """Canopied niche with a carved standing figure."""
        m, lod = self.m, self.lod
        rise = w * .92
        prof = [(-w / 2, 0.0), (w / 2, 0.0)] + [(uu, zz + h - rise)
                                                for uu, zz in
                                                _profile(w, rise, 5)[-2::-1]]
        m.add([f(u + uu, z + zz, P_PANE) for uu, zz in prof],
              [tuple(range(len(prof)))], self.dark)
        if lod == 2:
            return
        _open_box(m, f, u - w * .62, u + w * .62, z - .30, z + .02, -.03,
                  P_CANOPY, self.sand)
        for s in (-1, 1):
            _open_box(m, f, u + s * w * .60 - .09, u + s * w * .60 + .09, z,
                      z + h - w * .30, -.03, P_JAMB, self.sand)
        g = lambda v, zz, p=0.0: f(v, zz, p + .02)
        figure(m, g, u, z + .04, h * .62, self.trim, lod, pose, depth=.24)
        zc = z + h - w * .10
        _fprism(m, f, [(u - w * .70, zc), (u + w * .70, zc),
                       (u, zc + w * .95)], -.03, P_CANOPY + .02, self.sand)
        if lod == 0:
            for s in (-1, 1):
                m.beam(f(u + s * w * .62, zc, P_HOOD),
                       f(u + s * w * .62, zc + w * .80, P_HOOD), .13, self.sand,
                       depth=.13)
            m.beam(f(u, zc + w * .95, P_CANOPY), f(u, zc + w * 1.30, P_CANOPY),
                   .12, self.metal, sides=5)

    def corbel_row(self, f, u0, u1, z, *, step=1.02, w=.24, h=.30, depth=.26):
        m, lod = self.m, self.lod
        if lod == 2:
            return
        t = u0 + step / 2
        while t < u1:
            _open_box(m, f, t - w / 2, t + w / 2, z, z + h, -.03, depth,
                      self.sand)
            _open_box(m, f, t - w * .34, t + w * .34, z + h, z + h + .16, -.03,
                      depth * 1.10, self.sand)
            t += step

    # ---------------------------------------------------------------- massing
    def parapet(self, x, y, w, d, z, *, th=.45, h=1.0, merlon=.72, pitch=1.28,
                coping=.18, mh=.86):
        """Parapet ring with merlons whose heads sit under their own coping.

        The two wall families get copings at different heights and the merlon
        heads stay below the coping tops, so no facing planes coincide.
        """
        m = self.m
        for sy in (-1, 1):
            m.block(x, y + sy * (d / 2 - th / 2), z, w - 2 * th, th, h, self.wall)
            m.block(x, y + sy * (d / 2 - th / 2), z + h - .08,
                    w - 2 * th + .14, th + .14, coping + .02, self.sand)
            n = max(2, int((w - 2 * th) / pitch))
            span = w - 2 * th - 1.2
            for k in range(n):
                cu = x - span / 2 + (k + .5) * span / n
                m.block(cu, y + sy * (d / 2 - th / 2), z + h + .01, merlon,
                        th * .90, mh, self.sand)
        for sy in (-1, 1):
            m.block(x + sy * (w / 2 - th / 2), y, z, th, d - 2 * th, h,
                    self.wall)
            m.block(x + sy * (w / 2 - th / 2), y, z + h - .13,
                    th + .14, d - 2 * th + .14, coping, self.sand)

    def hip_roof(self, x, y, w, d, eave, apex, *, hip=None, mat=None,
                 seams=True, crest=0):
        """Steep hipped slate roof with seams, ridge beam and cresting."""
        m, lod = self.m, self.lod
        mat = mat or self.roof
        hip = min(w * .40, d * .90) if hip is None else hip
        x0, x1, y0, y1 = x - w / 2, x + w / 2, y - d / 2, y + d / 2
        verts = [(x0, y0, eave), (x1, y0, eave), (x1, y1, eave), (x0, y1, eave),
                 (x0 + hip, y, apex), (x1 - hip, y, apex)]
        m.add(verts, [(0, 1, 5, 4), (2, 3, 4, 5), (3, 0, 4), (1, 2, 5)], mat)
        if not seams:
            return
        r0, r1 = verts[4], verts[5]
        m.beam(r0, r1, .24, self.seam, depth=.20)
        # Slope faces are lifted along their own normal so the batten's buried
        # face is never within the coplanar tolerance of the slate plane.
        dy, dz = (y - y0), (apex - eave)
        ln = math.hypot(dy, dz)
        off_s = (0.0, -dz / ln * .085, dy / ln * .085)
        dy, dz = (y - y1), (apex - eave)
        ln = math.hypot(dy, dz)
        off_n = (0.0, -dz / ln * .085, dy / ln * .085)
        n = 3 if lod == 2 else (6, 10)[lod == 0]
        for i in range(1, n):
            px = x0 + hip + (x1 - x0 - 2 * hip) * i / n
            for sy, off in ((y0, off_s), (y1, off_n)):
                m.beam((px + off[0], sy + off[1], eave + off[2]),
                       (px + off[0], y + off[1], apex + off[2]), .09,
                       self.seam, depth=.055)
        for sx in (x0, x1):
            for t in ((.5,) if lod == 2 else (.34, .68)):
                yy = y0 + (y1 - y0) * t
                m.beam((sx, yy, eave),
                       (x0 + hip if sx < x else x1 - hip, y, apex),
                       .09, self.seam, depth=.055)
        if lod == 0:
            for i in range(4):
                cx = r0[0] + (r1[0] - r0[0]) * (i + .5) / 4
                m.block(cx, y, apex - .16, .20, .17, .40, self.seam)
            for sx in (x0, x1):
                for sy in (y0, y1):
                    m.beam((sx, sy, eave), (x0 + hip if sx < x else x1 - hip,
                                            y, apex), .14, self.seam, depth=.10)
        if crest:
            self.finial(x, y, apex, crest)

    def finial(self, x, y, z, h):
        m = self.m
        section(m, x, y, [(z - .30, .26), (z + h * .38, .19),
                          (z + h * .74, .10)], self.metal, 6, math.pi / 6)
        section(m, x, y, [(z + h * .74, .27), (z + h * .88, .24),
                          (z + h, .05)], self.gold, 8)
        m.beam((x, y, z + h - .04), (x, y, z + h + .14), .05, self.metal,
               sides=4)

    def bartizan(self, x, y, z0, z1, *, r=.78, sides=8, cone=5.0):
        """Corbelled corner turret with a stone cone and a finial."""
        m, lod = self.m, self.lod
        section(m, x, y, [(z0, r * .50), (z0 + .50, r * .92), (z0 + 1.0, r)],
                self.sand, sides, math.pi / sides)
        section(m, x, y, [(z0 + 1.0, r), (z1 - .55, r), (z1, r * .96)],
                self.wall, sides, math.pi / sides)
        section(m, x, y, [(z1 - .12, r * 1.10), (z1 + .10, r * 1.12)],
                self.sand, sides, math.pi / sides)
        if lod < 2:
            for i in range(4):
                a = math.pi / 4 + math.tau * i / 4
                _open_box(m, face(x + r * math.cos(a), y + r * math.sin(a), 0,
                                  math.cos(a), math.sin(a)),
                          -.15, .15, z0 + 1.4, z1 - 1.1, -.02, .09, self.sand)
        apex = z1 + cone
        section(m, x, y, [(z1 + .08, r * 1.02), (z1 + cone * .55, r * .50),
                          (apex - .12, .07)], self.slate, sides, math.pi / sides)
        m.beam((x, y, apex - .14), (x, y, apex + .40), .07, self.metal, sides=5)

    # ---------------------------------------------------------------- gateway
    def gate_arch(self, x, y, depth, opening, spring, apex, *, n=8, mat=None,
                  ribs=(), portcullis=True, top=None):
        """Pointed vault through the tower along X, with ribs and its slot."""
        m, lod = self.m, self.lod
        mat = mat or self.wall
        rise = apex - spring
        arch = [(u, v + spring) for u, v in _profile(opening, rise, n)]
        top = apex + 1.2 if top is None else top
        prof = [(u + y, v) for u, v in
                (arch + [(opening / 2, top), (-opening / 2, top)])]
        _prism_x(m, x - depth / 2, x + depth / 2, prof, mat)
        if lod < 2:
            for sx in (-1, 1):
                f = face(x + sx * depth / 2, y, 0, sx, 0)
                for a, b in zip(arch, arch[1:]):
                    m.beam(f(a[0], a[1], P_HOOD), f(b[0], b[1], P_HOOD), .30,
                           self.sand, depth=.12)
                for a, b in zip(arch[::2], arch[1::2]):
                    m.beam(f(a[0], a[1], .120), f(b[0], b[1], .120), .07,
                           self.sand, depth=.06)
                for s in (-1, 1):
                    _open_box(m, f, s * opening / 2 - .17, s * opening / 2 + .17,
                              0, spring - .10, -.03, P_JAMB, self.sand)
        for rx in ribs:
            for a, b in zip(arch, arch[1:]):
                m.beam((rx, y + a[0], a[1]), (rx, y + b[0], b[1]),
                       .34 if lod == 0 else .42, self.sand, depth=.20)
        if portcullis and lod < 2:
            # One vertical portcullis slot in each jamb, just inside the front
            # opening, flanked by dressed stone cheeks.
            xa = x - depth / 2 + .90
            for s in (-1, 1):
                gf = face(x, y + s * opening / 2, 0, 0, -s)
                _open_box(m, gf, xa - .16, xa + .16, .0, spring + rise * .52,
                          -.03, .055, self.shadow)
                for gx in (xa - .36, xa + .36):
                    _open_box(m, gf, gx - .12, gx + .12, .0,
                              spring + rise * .52, -.03, .170, self.sand)


# --------------------------------------------------------------------- towers
def _old_town(a):
    """Peter Parler's Old Town Bridge Tower (47 m apex over a 33 m shaft)."""
    m, lod = a.m, a.lod
    base, y0 = a.base, 1.32
    D, W = 11.0, 11.35
    GT, SH, AP = 12.45, 33.0, 46.28
    opening, spring, vault = 4.75, 6.60, 11.55

    # Footing, plinth and the bridge abutment stub south of the gate.
    m.block(0, y0, base, 11.3, 11.6, -0.55 - base, a.wall)
    m.block(0, y0, -0.55, 11.1, 11.45, 1.35, a.wall)
    m.block(0, -5.49, base + .45, 2.65, 3.05, 13.30 - base - .45, a.wall)
    m.block(0, -5.49, 13.30, 2.95, 3.35, .38, a.trim)

    # Gate piers and the pointed vault through the bridge axis.
    pier = (W - opening) / 2
    for s in (-1, 1):
        m.block(0, y0 + s * (opening / 2 + pier / 2), base + .30, D, pier,
                GT + .35 - base - .30, a.wall)
    a.gate_arch(0, y0, D, opening, spring, vault, n=9,
                ribs=(-3.30, 0.0, 3.30), top=GT + .35)
    for s in (-1, 1):
        m.block(0, y0 + s * (opening / 2 + .02), spring - .30, D, .26, .40,
                a.sand)
        for rx in (-3.30, 0.0, 3.30):
            m.block(rx, y0 + s * (opening / 2 - .10), spring - .34, .44, .34,
                    .52, a.sand)

    # String course over the gate block, then the shaft.
    m.block(0, y0, GT - .30, D + .55, W + .55, .70, a.trim)
    sw, sd = W - .14, D - .14
    m.block(0, y0, GT - .05, sd, sw, SH - .55 - (GT - .05), a.wall)
    m.block(0, y0, 20.55, sd + .26, sw + .26, .34, a.trim)
    m.block(0, y0, 26.85, sd + .26, sw + .26, .34, a.trim)
    m.block(0, y0, SH - .85, sd + .50, sw + .50, .90, a.trim)

    # Facades: ashlar courses and quoins everywhere, then the programmes.
    bands = ((15.56, 15.98), (18.56, 19.08), (20.49, 20.95), (24.56, 25.02),
             (26.79, 27.25), (31.78, 33.10))
    for nx, ny, half in ((1, 0, sd / 2), (-1, 0, sd / 2),
                         (0, 1, sw / 2), (0, -1, sw / 2)):
        f = face(nx * half, y0 + ny * half, 0, nx, ny)
        span = sw if nx else sd
        a.courses(f, -span / 2, span / 2, GT + .50, SH - .95, skip=bands)
        a.quoins(f, -span / 2 + .02, GT + .42, SH - .90)
        a.corbel_row(f, -span / 2 + .4, span / 2 - .4, SH - 1.18, step=1.12,
                     w=.26, h=.30, depth=.26)

    # Gate-block courses below the string course, on their own wider planes.
    for nx, ny, half in ((1, 0, D / 2), (-1, 0, D / 2),
                         (0, 1, W / 2), (0, -1, W / 2)):
        f = face(nx * half, y0 + ny * half, 0, nx, ny)
        span = W if nx else D
        a.courses(f, -span / 2, span / 2, 1.60, 11.95, ch=.74, plen=3.10,
                  skip=((11.1, 12.9),),
                  hole=(-opening / 2 - .2, opening / 2 + .2) if nx else None)

    xe = -sd / 2
    fe = face(xe, y0, 0, -1, 0)
    fw = face(-xe, y0, 0, 1, 0)
    fn = face(0, y0 + sw / 2, 0, 0, 1)
    fs = face(0, y0 - sw / 2, 0, 0, -1)

    # East front: trefoil band, heraldic frieze, statue gallery, belfry windows.
    for u in (-3.86, -1.93, 0.0, 1.93, 3.86):
        a.trefoil(fe, u, 13.35, 1.66, 1.92)
    m.block(0, y0, 15.62, sd + .34, sw + .34, .30, a.trim)
    for i, u in enumerate((-3.60, -2.40, -1.20, 0.0, 1.20, 2.40, 3.60)):
        a.heraldic_shield(fe, u, 16.30, 1.05, 1.92, charge=i)
    m.block(0, y0, 18.62, sd + .46, sw + .46, .40, a.trim)
    for i, u in enumerate((-3.15, 0.0, 3.15)):
        a.statue_niche(fe, u, 19.18, 1.52, 4.42, pose=i + 1)
    m.block(0, y0, 24.62, sd + .38, sw + .38, .34, a.trim)
    a.pointed_window(fe, 0.0, 27.10, 3.30, 4.55, lights=3)
    a.pointed_window(fe, -3.72, 27.55, 1.95, 3.85, lights=2)
    a.pointed_window(fe, 3.72, 27.55, 1.95, 3.85, lights=2)

    # West front: blind arcade, two window tiers.
    for u in (-3.72, -1.86, 0.0, 1.86, 3.72):
        a.blind_lancet(fw, u, 13.55, 1.52, 3.30)
    for u in (-2.10, 2.10):
        a.pointed_window(fw, u, 21.55, 1.98, 4.05, lights=2)
    for u in (-3.70, 3.70):
        a.blind_lancet(fw, u, 27.55, 1.30, 3.60)
    a.pointed_window(fw, 0.0, 27.22, 3.10, 4.60, lights=3)

    # North and south flanks: a tall window over a pair of blind lancets.
    for f, sgn in ((fn, 1), (fs, -1)):
        for u in (-2.20, 2.20):
            a.blind_lancet(f, u, 20.60, 1.44, 3.60)
        a.trefoil(f, sgn * 3.55, 13.45, 1.60, 1.86)
        a.pointed_window(f, 0.0, 26.85, 2.55, 4.35, lights=2)

    # Corbelled gallery, battlements and four corner bartizans.
    a.parapet(0, y0, sw + .62, sd + .62, SH - .10, th=.44, h=.95,
              merlon=.72, pitch=1.24, mh=.84)
    for sx in (-1, 1):
        for sy in (-1, 1):
            a.bartizan(sx * (sw / 2 - .10), y0 + sy * (sd / 2 - .18),
                       SH - .50, SH + 2.55, r=.72, cone=2.60)

    # Steep slate hip, ridge cresting and the gilded finial.
    a.hip_roof(0, y0, 10.30, 10.75, SH - .05, AP, hip=1.30, crest=.68)


def _lesser_town(a):
    """The 1464 Lesser Town gate tower with Judith's Tower and the low gate."""
    m, lod = a.m, a.lod
    base, y0 = a.base, None
    y0 = .10
    D, W = 11.40, 10.10
    GT, SH, AP = 12.45, 30.0, 44.85
    opening, spring, vault = 4.55, 6.90, 11.90

    # Footing, plinth and the low bridge-gate abutment wings.
    m.block(0, y0, base, 11.6, 11.5, -0.55 - base, a.wall)
    m.block(0, y0, -0.55, 12.20, 11.90, 1.30, a.wall)
    for sx in (-1, 1):
        m.block(sx * 2.70, -5.70, base + .45, 1.60, 3.10,
                6.10 - base - .45, a.wall)

    pier = (W - opening) / 2
    for s in (-1, 1):
        m.block(0, y0 + s * (opening / 2 + pier / 2), base + .30, D, pier,
                GT + .35 - base - .30, a.wall)
    a.gate_arch(0, y0, D, opening, spring, vault, n=9,
                ribs=(-3.40, 0.0, 3.40), top=GT + .35)
    for s in (-1, 1):
        m.block(0, y0 + s * (opening / 2 + .02), spring - .30, D, .26, .40,
                a.sand)
        for rx in (-3.40, 0.0, 3.40):
            m.block(rx, y0 + s * (opening / 2 - .10), spring - .34, .44, .34,
                    .52, a.sand)

    m.block(0, y0, GT - .30, D + .55, W + .55, .70, a.trim)
    sw, sd = W - .14, D - .14
    m.block(0, y0, GT - .05, sd, sw, SH - .55 - (GT - .05), a.wall)
    m.block(0, y0, 18.95, sd + .26, sw + .26, .32, a.trim)
    m.block(0, y0, 24.35, sd + .26, sw + .26, .32, a.trim)
    m.block(0, y0, SH - .85, sd + .50, sw + .50, .90, a.trim)

    bands = ((18.89, 19.33), (24.29, 24.73), (28.60, 30.95))
    for nx, ny, half in ((1, 0, sd / 2), (-1, 0, sd / 2),
                         (0, 1, sw / 2), (0, -1, sw / 2)):
        f = face(nx * half, y0 + ny * half, 0, nx, ny)
        span = sw if nx else sd
        a.courses(f, -span / 2, span / 2, GT + .50, SH - .95, skip=bands)
        a.quoins(f, -span / 2 + .02, GT + .42, SH - .90)
        a.corbel_row(f, -span / 2 + .4, span / 2 - .4, SH - 1.16, step=1.06,
                     w=.25, h=.28, depth=.30)

    xe = -sd / 2
    fe = face(xe, y0, 0, -1, 0)
    fw = face(-xe, y0, 0, 1, 0)
    fn = face(0, y0 + sw / 2, 0, 0, 1)
    fs = face(0, y0 - sw / 2, 0, 0, -1)

    # Gate fronts: blind tracery niches, a shield band and two window tiers.
    for f in (fe, fw):
        for u in (-3.30, -1.10, 1.10, 3.30):
            a.blind_lancet(f, u, 13.45, 1.42, 2.85)
        for i, u in enumerate((-2.55, 0.0, 2.55)):
            a.heraldic_shield(f, u, 16.95, .96, 1.58, charge=i + 1)
        for u in (-2.45, 2.45):
            a.pointed_window(f, u, 20.20, 1.90, 4.05, lights=2)
        a.pointed_window(f, 0.0, 24.95, 2.35, 3.55, lights=2)
    for f in (fn, fs):
        for u in (-1.90, 1.90):
            a.blind_lancet(f, u, 14.10, 1.30, 2.90)
        a.pointed_window(f, 0.0, 20.90, 1.95, 3.60, lights=2)

    # Machicolated gallery, battlements and four corner turrets.
    a.parapet(0, y0, sw + .60, sd + .60, SH - .08, th=.42, h=.90,
              merlon=.70, pitch=1.20, mh=.80)
    for sx in (-1, 1):
        for sy in (-1, 1):
            a.bartizan(sx * (sw / 2 - .08), y0 + sy * (sd / 2 - .16),
                       SH - .50, SH + 2.35, r=.70, cone=2.45)

    a.hip_roof(0, y0, 9.35, 9.75, SH - .05, AP, hip=1.20, crest=.11)

    # ---- Judith's Tower: Romanesque core, Renaissance sgraffito and gable ----
    jx, jy, jw, jd = .15, -18.55, 10.1, 11.5
    jw0, jd0 = jw - .30, jd - .30
    m.block(jx, jy, base, jw, jd, 1.10 - base, a.wall)
    m.block(jx, jy, 1.10, jw0, jd0, 17.40 - 1.10, a.wall)
    jfe = face(jx - jw0 / 2, jy, 0, -1, 0)
    jfw = face(jx + jw0 / 2, jy, 0, 1, 0)
    jfs = face(jx, jy - jd0 / 2, 0, 0, -1)
    jfn = face(jx, jy + jd0 / 2, 0, 0, 1)
    jbands = ((5.30, 5.80), (8.75, 9.25), (12.80, 13.70), (16.50, 17.05))
    for f, span in ((jfe, jd0), (jfw, jd0), (jfs, jw0), (jfn, jw0)):
        a.courses(f, -span / 2, span / 2, 1.60, 16.95, skip=jbands)
        a.quoins(f, -span / 2 + .02, 1.50, 17.00)
    # Rusticated plinth, sgraffito bands and the Romanesque openings.
    for f, span in ((jfe, jd0), (jfw, jd0), (jfs, jw0), (jfn, jw0)):
        for z in (5.40, 8.85, 16.85):
            _open_box(m, f, -span / 2 + .14, span / 2 - .14, z, z + .26, -.03,
                      P_HOOD, a.sand)
    for f in (jfs,):
        for u in (-2.55, 0.0, 2.55):
            a.blind_lancet(f, u, 9.55, 1.35, 3.15)
        for u in (-1.95, 0.0, 1.95):
            a.pointed_window(f, u, 13.30, 1.30, 3.00, lights=1, cusps=False)
    a.pointed_window(jfn, 0.0, 12.90, 1.30, 2.90, lights=1, cusps=False)
    for f in (jfe, jfw):
        for u in (-2.65, 0.0, 2.65):
            a.pointed_window(f, u, 13.10, 1.30, 3.10, lights=1, cusps=False)
        # Stepped Renaissance gable over the long face.
        for k in range(3):
            m.block(jx + (1 if f is jfw else -1) * (jw0 / 2 - .28), jy,
                    17.30 + k * .72, .70, jd0 - 1.0 - k * 1.8, .66, a.wall)
            m.block(jx + (1 if f is jfw else -1) * (jw0 / 2 - .28), jy,
                    17.30 + k * .72 + .60, .84, jd0 - .96 - k * 1.8, .14,
                    a.sand)
        for sy in (-1, 1):
            m.block(jx + (1 if f is jfw else -1) * (jw0 / 2 - .95),
                    jy + sy * (jd0 / 2 - 1.05), 17.25, .58, .58, 2.30, a.sand,
                    top=(.08, .08))
    a.hip_roof(jx, jy, jw0 - .05, jd0 - .05, 17.15, 25.40, hip=1.05, mat=a.tile)
    a.finial(jx, jy, 25.40, .55)

    # ---- the low crenellated gate linking the towers ----
    gy0, gy1 = -5.35, -13.20
    gyc = (gy0 + gy1) / 2
    m.block(0, gyc, base + .65, 4.10, abs(gy1 - gy0), 10.55 - base - .65,
            a.wall)
    a.gate_arch(0, gyc, 4.30, 6.60, 3.90, 7.35, n=7, portcullis=False,
                top=10.45)
    m.block(0, gyc, 10.45, 4.36, abs(gy1 - gy0) + .10, .34, a.trim)
    a.parapet(0, gyc, 4.52, abs(gy1 - gy0) - .20, 10.60, th=.44, h=.80,
              merlon=.68, pitch=1.16, mh=.72)
    for sx in (-1, 1):
        a.bartizan(sx * 2.24, gy0 - 1.60, 9.00, 11.55, r=.56, cone=2.30)


def gate_tower(m, lod, *, old_town):
    a = Gate(m, lod, base=-9)
    if old_town:
        _old_town(a)
    else:
        _lesser_town(a)
