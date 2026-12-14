using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public static partial class LandmarkKit
{
    // ------------------------------------------------------------------ castle

    public static NetMesh Castle(IReadOnlyList<Vector2> ring, float height, string style,
        in Params parameters, Color palette, bool coarse, GroundHeight ground,
        Dictionary<string, int> parts)
    {
        var b = new Builder(8192, parts);
        float wallHeight = Math.Max(height, 4.0f);
        // Stone: keep the body top just above every stone surface so the shader
        // treats it as a wall (is_roof needs facade.y > bodyTop - 0.05).

        // Curtain wall: a mitered inner ring keeps the 2.5 m thickness continuous
        // at corners (a per-segment offset would leave wedge-shaped holes).
        const float thickness = 2.5f;
        var inner = new Vector2[ring.Count];
        for (int i = 0; i < ring.Count; i++)
        {
            Vector2 d0 = Normalize(ring[i] - ring[(i - 1 + ring.Count) % ring.Count]);
            Vector2 d1 = Normalize(ring[(i + 1) % ring.Count] - ring[i]);
            if (d0 == Vector2.Zero || d1 == Vector2.Zero)
            {
                inner[i] = ring[i] + new Vector2(-d1.Y, d1.X) * thickness;
                continue;
            }

            Vector2 n0 = new(-d0.Y, d0.X), n1 = new(-d1.Y, d1.X);
            Vector2 miter = Normalize(n0 + n1);
            float denominator = Dot(miter, n0);
            inner[i] = denominator < 0.25f
                ? ring[i] + n0 * thickness
                : ring[i] + miter * (thickness / denominator);
        }

        // The wall follows the terrain in pieces of at most 10 m: each piece spans
        // its own ground range, so the base sits 1.5 m under the lowest point and
        // the walkway is height_m above the highest. Real curtain walls step down
        // a promontory like this rather than floating on one global base.
        b.Begin("wall");
        float perimeter = 0.0f;
        float previousTop = float.NaN;
        for (int i = 0; i < ring.Count; i++)
        {
            int next = (i + 1) % ring.Count;
            Vector2 a = ring[i], c = ring[next];
            Vector2 ai = inner[i], ci = inner[next];
            float length = a.DistanceTo(c);
            if (length < 1e-3f)
            {
                continue;
            }

            Vector2 direction = Normalize(c - a);
            Vector2 inward = new(-direction.Y, direction.X);
            int pieces = Math.Max(1, (int)Mathf.Ceil(length / 10.0f));
            for (int k = 0; k < pieces; k++)
            {
                float t0 = k / (float)pieces, t1 = (k + 1) / (float)pieces;
                Vector2 p0 = a.Lerp(c, t0), p1 = a.Lerp(c, t1);
                Vector2 q0 = ai.Lerp(ci, t0), q1 = ai.Lerp(ci, t1);
                float g0 = ground(p0.X, p0.Y), g1 = ground(p1.X, p1.Y);
                float y0 = Math.Min(g0, g1) - WallFooting;
                float y1 = Math.Max(g0, g1) + wallHeight;
                float pieceLength = p0.DistanceTo(p1);
                float stoneTop = y1 + 0.5f;

                b.Wall(p0, p1, y0, y1, perimeter, stoneTop, palette);
                b.Wall(q1, q0, y0, y1, perimeter, stoneTop, palette);
                // Walkway band (stone, not slate).
                b.Quad(P(p0, y1), P(p1, y1), P(q1, y1), P(q0, y1),
                    new Vector2(perimeter, y1), new Vector2(perimeter + pieceLength, y1),
                    new Vector2(perimeter + pieceLength, y1), new Vector2(perimeter, y1),
                    stoneTop, palette);

                // Close the walkway step between two pieces of different height
                // (including across a corner, where the wall turns).
                if (!float.IsNaN(previousTop) && Math.Abs(y1 - previousTop) > 0.01f)
                {
                    float low = Math.Min(previousTop, y1), high = Math.Max(previousTop, y1);
                    b.Quad(P(p0, low), P(q0, low), P(q0, high), P(p0, high),
                        new Vector2(0.0f, low), new Vector2(thickness, low),
                        new Vector2(thickness, high), new Vector2(0.0f, high),
                        high + 0.5f, palette);
                }

                if (!coarse)
                {
                    CrenellateWall(b, p0, direction, inward, pieceLength, y1, stoneTop, palette);
                }

                previousTop = y1;
                perimeter += pieceLength;
            }
        }

        // Round towers where the outline turns by more than 35°, deduplicated so
        // a rounded bastion does not become a pile of overlapping cylinders.
        b.Begin("towers");
        int sides = coarse ? 8 : 16;
        float towerRadius = Math.Clamp(wallHeight * 0.55f, 3.0f, 7.5f);
        float towerHeight = wallHeight * 1.3f;
        var towers = new List<Vector2>();
        for (int i = 0; i < ring.Count; i++)
        {
            Vector2 previous = ring[(i - 1 + ring.Count) % ring.Count];
            Vector2 vertex = ring[i];
            Vector2 next = ring[(i + 1) % ring.Count];
            Vector2 d0 = Normalize(vertex - previous);
            Vector2 d1 = Normalize(next - vertex);
            if (d0 == Vector2.Zero || d1 == Vector2.Zero)
            {
                continue;
            }

            float turn = Mathf.RadToDeg(Mathf.Atan2(Mathf.Abs(Cross(d0, d1)), Dot(d0, d1)));
            if (turn < TurnThresholdDegrees)
            {
                continue;
            }

            bool tooClose = false;
            foreach (Vector2 tower in towers)
            {
                if (tower.DistanceTo(vertex) < towerRadius * 1.6f)
                {
                    tooClose = true;
                    break;
                }
            }

            if (tooClose)
            {
                continue;
            }

            towers.Add(vertex);

            // Each tower stands on the lowest ground under its own drum and rises
            // towerHeight above the highest point of that drum.
            Vector2[] drum = Circle(vertex, towerRadius, sides);
            (float groundMin, float groundMax) = SampleGround(drum, vertex, ground);
            float towerBase = groundMin - ElementFooting;
            float towerTop = groundMax + towerHeight;
            float stoneTop = towerTop + 0.5f;
            b.Prism(vertex, towerRadius, sides, towerBase, towerTop, stoneTop, palette, cap: true);

            if (!coarse)
            {
                // A light crenellated crown reads as a castle tower from the air.
                for (int k = 0; k < sides; k++)
                {
                    float angle = Mathf.Tau * (k + 0.5f) / sides;
                    Vector2 outward = new(Mathf.Cos(angle), Mathf.Sin(angle));
                    Vector2 centre = vertex + outward * (towerRadius - 0.35f);
                    var baseRing = new[]
                    {
                        centre - outward * 0.5f - Tangent(outward) * 0.7f,
                        centre - outward * 0.5f + Tangent(outward) * 0.7f,
                        centre + outward * 0.5f + Tangent(outward) * 0.7f,
                        centre + outward * 0.5f - Tangent(outward) * 0.7f,
                    };
                    b.Body(baseRing, towerTop, towerTop + 0.9f, stoneTop + 0.9f,
                        palette, cap: true);
                }
            }
        }

        // Square keep at the ring's (area) centroid, oriented with the OBB.
        b.Begin("keep");
        Obb obb = FitObb(ring);
        float keepSide = Math.Max(0.18f * Math.Min(obb.Length, obb.Width), 5.0f);
        float keepHeight = parameters.KeepMeters is float keepMeters
            ? Math.Max(keepMeters, wallHeight + 1.0f)
            : wallHeight * 1.8f;
        Vector2 keepCentre = PolygonCentroid(ring);
        Vector2[] keep = BoxRing(keepCentre, obb.U, obb.V, keepSide * 0.5f, keepSide * 0.5f);
        (float keepGroundMin, float keepGroundMax) = SampleGround(keep, keepCentre, ground);
        float keepBase = keepGroundMin - ElementFooting;
        float keepTop = keepGroundMax + keepHeight;
        b.Body(keep, keepBase, keepTop, keepTop + 0.5f, palette, cap: true);
        if (!coarse)
        {
            CrenellateRect(b, keep, keepTop, keepTop + 0.5f, palette);
        }

        return b.Mesh;
    }

    private static void CrenellateWall(Builder b, Vector2 start, Vector2 direction,
        Vector2 inward, float length, float top, float bodyTop, Color palette)
    {
        if (b.IsGutted)
        {
            return;
        }

        const float spacing = 2.6f, width = 1.3f, depth = 0.75f, rise = 1.0f;
        for (float at = width * 0.5f; at + width * 0.5f <= length; at += spacing)
        {
            Vector2 p0 = start + direction * (at - width * 0.5f);
            Vector2 p1 = start + direction * (at + width * 0.5f);
            var merlon = new[]
            {
                p0, p1, p1 + inward * depth, p0 + inward * depth,
            };
            b.Body(merlon, top, top + rise, bodyTop + rise, palette, cap: true);
        }
    }

    private static void CrenellateRect(Builder b, IReadOnlyList<Vector2> rect, float top,
        float bodyTop, Color palette)
    {
        if (b.IsGutted)
        {
            return;
        }

        const float spacing = 2.8f, width = 1.3f, depth = 0.6f, rise = 0.9f;
        for (int i = 0; i < rect.Count; i++)
        {
            Vector2 a = rect[i], c = rect[(i + 1) % rect.Count];
            Vector2 direction = Normalize(c - a);
            if (direction == Vector2.Zero)
            {
                continue;
            }

            // Rectangles from BoxRing are counter-clockwise, so this points in.
            Vector2 inward = new(-direction.Y, direction.X);
            float length = a.DistanceTo(c);
            for (float at = width * 0.5f; at + width * 0.5f <= length; at += spacing)
            {
                Vector2 p0 = a + direction * (at - width * 0.5f);
                Vector2 p1 = a + direction * (at + width * 0.5f);
                var merlon = new[]
                {
                    p0, p1, p1 + inward * depth, p0 + inward * depth,
                };
                b.Body(merlon, top, top + rise, bodyTop + rise, palette, cap: true);
            }
        }
    }

    // ----------------------------------------------------------------- chateau

    public static NetMesh Chateau(IReadOnlyList<Vector2> ring, float height, string style,
        in Params parameters, Color palette, bool coarse, GroundHeight ground,
        Dictionary<string, int> parts)
    {
        var b = new Builder(2048, parts);
        Obb obb = FitObb(ring);
        (float groundMin, float groundMax) = FootprintGround(ring, ground);
        float baseY = groundMin - ElementFooting;
        float eave = groundMax + Math.Max(height, 5.0f);
        float bodyTop = eave + 0.5f;
        float halfL = obb.Length * 0.43f;
        float halfW = Math.Max(obb.Width * 0.28f, 5.0f);

        b.Begin("logis");
        Vector2[] logis = BoxRing(obb.Centre, obb.U, obb.V, halfL, halfW);
        b.Body(logis, baseY, eave, bodyTop, palette, cap: false);
        if (coarse)
        {
            b.HippedRoof(obb.Centre, obb.U, obb.V, halfL, halfW, eave,
                Math.Min(halfW * 0.9f, (eave - baseY) * 0.55f), palette, hip: true);
        }
        else
        {
            b.MansardRoof(obb.Centre, obb.U, obb.V, halfL, halfW, eave,
                Math.Min(halfW * 1.0f, (eave - baseY) * 0.6f), palette);
        }

        // Corner pavilions: square towers projecting from the four corners with
        // pyramid roofs (the classic French château silhouette).
        b.Begin("pavilions");
        float pavilion = Math.Clamp(halfW * 0.75f, 4.5f, 9.0f);
        float pavilionTop = eave * 1.12f;
        float roofRise = Math.Min(pavilion * 1.15f, pavilionTop * 0.65f);
        for (int sx = -1; sx <= 1; sx += 2)
        {
            for (int sz = -1; sz <= 1; sz += 2)
            {
                Vector2 centre = obb.Centre
                    + obb.U * (sx * (halfL - pavilion * 0.15f))
                    + obb.V * (sz * (halfW + pavilion * 0.15f));
                Vector2[] pavilionRing = BoxRing(centre, obb.U, obb.V,
                    pavilion * 0.55f, pavilion * 0.55f);
                b.Body(pavilionRing, baseY, pavilionTop, pavilionTop + 0.5f, palette, cap: false);
                b.PyramidRoof(centre, obb.U, obb.V, pavilion * 0.55f, pavilion * 0.55f,
                    pavilionTop, roofRise, palette);
            }
        }

        return b.Mesh;
    }

    // ------------------------------------------------------------------ church

    public static NetMesh Church(IReadOnlyList<Vector2> ring, float height, string style,
        in Params parameters, Color palette, bool coarse, GroundHeight ground,
        Dictionary<string, int> parts)
    {
        var b = new Builder(3072, parts);
        Obb obb = FitObb(ring);
        (float groundMin, float groundMax) = FootprintGround(ring, ground);
        float baseY = groundMin - ElementFooting;
        float ridge = groundMax + Math.Max(height, 5.0f);
        float width = Math.Clamp(obb.Width * 0.55f, 6.0f, 20.0f);
        float naveLength = obb.Length * 0.82f;
        float towerSide = Math.Clamp(obb.Width * 0.42f, 4.0f, 10.0f);
        float roofRise = Math.Clamp(width * 0.42f, 2.5f, 9.0f);
        float eave = ridge - roofRise;

        // West is the end of the long axis with the lower east coordinate.
        float westSign = obb.U.X >= 0.0f ? -1.0f : 1.0f;
        Vector2 westEnd = obb.Centre + obb.U * (westSign * obb.Length * 0.5f);
        Vector2 eastEnd = obb.Centre - obb.U * (westSign * obb.Length * 0.5f);
        Vector2 naveCentre = (westEnd + eastEnd) * 0.5f
            + obb.U * (westSign * towerSide * 0.35f);

        b.Begin("nave");
        Vector2[] nave = BoxRing(naveCentre, obb.U, obb.V, naveLength * 0.5f, width * 0.5f);
        b.Body(nave, baseY, eave, eave + 0.5f, palette, cap: false);
        b.Begin("roof");
        b.HippedRoof(naveCentre, obb.U, obb.V, naveLength * 0.5f, width * 0.5f, eave,
            roofRise, palette, hip: true);

        // West tower on the axis, grounded with the nave. `west_towers_m` sets
        // the apex and 0 removes the tower; `west_spire = false` gives a flat
        // top with a 1.5 m parapet band (spec 0009 step 13e, spec 0010 R03).
        float? west = parameters.WestTowersMeters;
        if (west is null || west.Value > 0.0f)
        {
            b.Begin("towers");
            Vector2 towerCentre = westEnd + obb.U * (westSign * towerSide * 0.45f);
            Vector2[] tower = BoxRing(towerCentre, obb.U, obb.V, towerSide * 0.5f,
                towerSide * 0.5f);
            if (parameters.WestSpire)
            {
                float towerTop = groundMax + Math.Max(height, 5.0f) * 1.7f;
                float spireRise = Math.Clamp(towerSide * 2.6f, 8.0f, 40.0f);
                if (west is float apexMeters)
                {
                    float apex = groundMax + apexMeters;
                    towerTop = Math.Min(towerTop, apex - 1.0f);
                    spireRise = Math.Max(apex - towerTop, 1.0f);
                }

                b.Body(tower, baseY, towerTop, towerTop + 0.5f, palette, cap: false);
                b.ConeRoof(towerCentre, towerSide * 0.55f, towerTop, spireRise,
                    coarse ? 4 : 8, palette);
            }
            else
            {
                float apex = groundMax + (west is float meters
                    ? meters
                    : Math.Max(height, 5.0f) * 1.7f);
                const float parapet = 1.5f;
                float top = Math.Max(apex - parapet, baseY + 3.0f);
                b.Body(tower, baseY, top, top + 0.5f, palette, cap: false);
                Vector2[] band = BoxRing(towerCentre, obb.U, obb.V,
                    towerSide * 0.5f + 0.18f, towerSide * 0.5f + 0.18f);
                b.Body(band, top, apex, apex + 0.5f, palette, cap: true);
            }
        }

        // Optional crossing tower/dome (spec 0009 step 13e, spec 0010 R03); the
        // church recipe had accepted `crossing_m` in the schema but never built it.
        Crossing(b, parameters, obb, style, westEnd.Lerp(eastEnd, 0.62f), width,
            eave, groundMax, baseY, palette, coarse);

        return b.Mesh;
    }

    // ------------------------------------------------------- abbey, cathedral

    public static NetMesh Abbey(IReadOnlyList<Vector2> ring, float height, string style,
        in Params parameters, Color palette, bool coarse, GroundHeight ground,
        Dictionary<string, int> parts) =>
        ConventualChurch(ring, height, style, parameters, palette, coarse,
            cathedral: false, ground, parts);

    public static NetMesh Cathedral(IReadOnlyList<Vector2> ring, float height, string style,
        in Params parameters, Color palette, bool coarse, GroundHeight ground,
        Dictionary<string, int> parts) =>
        ConventualChurch(ring, height, style, parameters, palette, coarse,
            cathedral: true, ground, parts);

    /// <summary>
    /// Conventual church recipe: aisled nave, buttresses, crossing at 2/3 length,
    /// half-octagon apse and the west twin towers. <paramref name="height"/> is the
    /// nave ridge above the footprint's highest ground (what reads in silhouette);
    /// the towers derive their shaft and spire from it unless the optional
    /// <see cref="Params.WestTowersMeters"/> / <see cref="Params.CrossingMeters"/>
    /// overrides are set (spec 0009 step 13e).
    /// </summary>
    private static NetMesh ConventualChurch(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse, bool cathedral,
        GroundHeight ground, Dictionary<string, int> parts)
    {
        var b = new Builder(8192, parts);
        Obb obb = FitObb(ring);
        (float groundMin, float groundMax) = FootprintGround(ring, ground);
        float baseY = groundMin - ElementFooting;
        float ridge = Math.Max(height, 10.0f);
        bool gothic = style == "gothic";

        // Nave width from the OBB. The footprint width includes the transept arms,
        // so the nave itself is a little over half of it.
        float width = Math.Clamp(obb.Width * (cathedral ? 0.6f : 0.58f), 8.0f, 34.0f);
        float length = obb.Length * 0.94f;
        float roofRise = Math.Clamp(width * 0.36f, 4.0f, 12.0f);
        float eave = groundMax + ridge - roofRise;
        float bodyTop = eave + 0.5f;

        // Local frame: s runs west → east along the OBB long axis.
        float westSign = obb.U.X >= 0.0f ? -1.0f : 1.0f;
        Vector2 westEnd = obb.Centre + obb.U * (westSign * obb.Length * 0.5f);
        Vector2 East(float s) => westEnd - obb.U * (westSign * s);

        float towerSide = Math.Clamp(width * 0.42f, 7.0f, 10.5f);
        float apseRadius = Math.Clamp(width * 0.45f, 4.0f, 14.0f);
        float naveLength = Math.Max(length - apseRadius * 1.4f, length * 0.6f);
        float naveHalf = width * 0.5f;

        // Transept at 2/3 length when the footprint is wide enough for a real
        // crossing rather than a side chapel.
        bool transept = obb.Width >= width * 1.4f && obb.Length >= 1.6f * obb.Width;
        float transeptS = length * 0.66f;
        float transeptHalfDepth = Math.Clamp(obb.Width * 0.3f, 6.0f, 16.0f) * 0.5f;

        // Nave + choir body (one box; the transept crosses it) and its roof.
        b.Begin("nave");
        Vector2 naveCentre = (westEnd + East(naveLength)) * 0.5f;
        Vector2[] nave = BoxRing(naveCentre, obb.U, obb.V, naveLength * 0.5f, naveHalf);
        b.Body(nave, baseY, eave, bodyTop, palette, cap: false);
        b.Begin("roof");
        b.HippedRoof(naveCentre, obb.U, obb.V, naveLength * 0.5f, naveHalf, eave,
            roofRise, palette, hip: true);

        // Buttresses: the repeating vertical rhythm that makes a romanesque nave
        // read as masonry rather than a shed. Two stages, the lower one deeper.
        if (!coarse)
        {
            b.Begin("buttresses");
            float buttressTop = eave - roofRise * 0.25f;
            float lowerTop = baseY + (buttressTop - baseY) * 0.55f;
            for (int side = -1; side <= 1; side += 2)
            {
                float offset = naveHalf + 0.55f;
                for (float s = 4.0f; s <= naveLength - 4.0f; s += 6.5f)
                {
                    // Leave the crossing clear: buttresses are interrupted there.
                    if (transept && Math.Abs(s - transeptS) < transeptHalfDepth + 1.5f)
                    {
                        continue;
                    }

                    Vector2 at = East(s);
                    Vector2 outward = obb.V * side;
                    Vector2 foot = at + outward * offset;
                    Vector2[] lower = BoxRing(foot, obb.U, outward, 0.85f, 0.95f);
                    Vector2[] upper = BoxRing(foot, obb.U, outward, 0.6f, 0.7f);
                    b.Body(lower, baseY, lowerTop, lowerTop + 0.5f, palette, cap: true);
                    b.Body(upper, lowerTop, buttressTop, buttressTop + 0.5f, palette, cap: true);
                }
            }
        }

        if (transept)
        {
            b.Begin("transept");
            float acrossHalf = Math.Min(obb.Width * 0.5f, 26.0f);
            Vector2 centre = East(transeptS);
            Vector2[] arm = BoxRing(centre, obb.V, obb.U, acrossHalf, transeptHalfDepth);
            b.Body(arm, baseY, eave, bodyTop, palette, cap: false);
            b.Begin("roof");
            b.HippedRoof(centre, obb.V, obb.U, acrossHalf, transeptHalfDepth, eave,
                Math.Min(transeptHalfDepth * 1.2f, roofRise), palette, hip: true);
        }

        // Half-octagon apse at the east end.
        b.Begin("apse");
        b.Apse(East(naveLength), obb.U * (-westSign), obb.V, apseRadius, baseY, eave,
            Math.Min(apseRadius * 0.85f, roofRise * 1.2f), coarse ? 3 : 4, palette);

        // West-front twin towers on the façade corners: flush with the nave side
        // walls, a square shaft to ~2.1 × the ridge and an octagonal spire to
        // ~3.3 × the ridge (Saint-Étienne's 80 m spires). `west_towers_m`
        // overrides the apex with the same shaft-to-apex proportion and 0
        // removes the towers (spec 0009 step 13e). `west_spire = false` gives a
        // flat top with a 1.5 m parapet and `west_tower_side` keeps one façade
        // corner (spec 0010 R03).
        float? west = parameters.WestTowersMeters;
        if (west is null || west.Value > 0.0f)
        {
            b.Begin("towers");
            float total;
            float shaft;
            if (west is float westMeters)
            {
                total = groundMax + westMeters;
                float shaftRatio = gothic ? 2.6f / 3.9f : 2.1f / 3.3f;
                shaft = groundMax + westMeters * shaftRatio;
            }
            else
            {
                total = groundMax + ridge * (gothic ? 3.9f : 3.3f);
                shaft = groundMax + ridge * (gothic ? 2.6f : 2.1f);
            }

            float spireRise = total - shaft;
            float across = naveHalf - towerSide * 0.5f;
            for (int side = -1; side <= 1; side += 2)
            {
                if (!TowerOnSide(parameters.WestTowerSide, obb.V, side))
                {
                    continue;
                }

                Vector2 centre = westEnd + obb.V * (across * side);
                Vector2[] tower = BoxRing(centre, obb.U, obb.V, towerSide * 0.5f, towerSide * 0.5f);
                if (parameters.WestSpire)
                {
                    b.Body(tower, baseY, shaft, shaft + 0.5f, palette, cap: false);

                    // Belfry cornice: a shallow projecting band under the spire.
                    Vector2[] cornice = BoxRing(centre, obb.U, obb.V,
                        towerSide * 0.5f + 0.45f, towerSide * 0.5f + 0.45f);
                    b.Body(cornice, shaft - 1.4f, shaft, shaft + 0.5f, palette, cap: true);

                    b.ConeRoof(centre, towerSide * 0.55f, shaft, spireRise,
                        coarse ? 4 : 8, palette);

                    if (!coarse)
                    {
                        for (int corner = -1; corner <= 1; corner += 2)
                        {
                            for (int second = -1; second <= 1; second += 2)
                            {
                                Vector2 pinnacle = centre
                                    + obb.U * (corner * (towerSide * 0.5f - 0.3f))
                                    + obb.V * (second * (towerSide * 0.5f - 0.3f));
                                b.ConeRoof(pinnacle, 0.85f, shaft, spireRise * 0.16f, 4, palette);
                            }
                        }
                    }
                }
                else
                {
                    // Flat top: the body rises to just under the apex and a 1.5 m
                    // parapet band closes the last metres (no pinnacles/cornice).
                    const float parapet = 1.5f;
                    float top = Math.Max(total - parapet, baseY + 3.0f);
                    b.Body(tower, baseY, top, top + 0.5f, palette, cap: false);
                    Vector2[] band = BoxRing(centre, obb.U, obb.V,
                        towerSide * 0.5f + 0.18f, towerSide * 0.5f + 0.18f);
                    b.Body(band, top, total, total + 0.5f, palette, cap: true);
                }
            }
        }

        Crossing(b, parameters, obb, style, East(length * 0.60f), width, eave,
            groundMax, baseY, palette, coarse);

        return b.Mesh;
    }

    /// <summary>
    /// Crossing dome or tower (spec 0010 R03): shared by the cathedral/abbey and
    /// church recipes so `crossing_m`/`crossing_dome` build the same silhouette on
    /// both. <paramref name="centre"/> is the crossing point at ~60 % of the nave.
    /// </summary>
    private static void Crossing(Builder b, in Params parameters, Obb obb,
        string style, Vector2 centre, float width, float eave, float groundMax,
        float baseY, Color palette, bool coarse)
    {
            // Crossing dome (spec 0010 R03): a cylindrical drum on the crossing roof,
            // an ogival dome and a lantern to `crossing_m`. Sacré-Cœur and the
            // Invalides Dôme are domes, not square lantern towers. A romanesque dome
            // is stone (white travertine); other styles use the palette roof
            // (lead/grey), because one landmark mesh has one vertex colour.
            if (parameters.CrossingDome && parameters.CrossingMeters is float domeMeters
                && domeMeters > 0.0f)
            {
                b.Begin("dome");
                float apex = groundMax + domeMeters;
                float radius = Math.Clamp(width * 0.5f, 4.0f, 16.0f);
                int sides = coarse ? 8 : 16;
                float drumBase = eave;
                float drumHeight = Math.Clamp(domeMeters * 0.40f, 4.0f,
                    Math.Max(domeMeters * 0.55f, 4.0f));
                float drumTop = Math.Min(drumBase + drumHeight,
                    apex - (apex - drumBase) * 0.35f);
                drumTop = Math.Max(drumTop, drumBase + 2.0f);
                float lantern = Math.Clamp(domeMeters * 0.09f, 3.0f, 12.0f);
                float domeTop = Math.Max(apex - lantern, drumTop + 1.0f);
                float domeRise = domeTop - drumTop;
                bool stone = style == "romanesque" || style == "byzantine";
                float domeBodyTop = stone ? apex + 0.5f : drumBase;

                b.Frustum(centre, radius, radius, sides, drumBase, drumTop, palette);
                // Cornice between the drum and the dome: a slight projecting band so
                // the two read as separate volumes rather than one white silo.
                b.Frustum(centre, radius * 1.08f, radius * 1.06f, sides,
                    drumTop - 1.4f, drumTop + 0.4f, palette);
                int rings = coarse ? 4 : 5;
                float lanternRadius = Math.Max(radius * 0.20f, 1.2f);
                Vector2[] previousRing = Circle(centre, radius, sides);
                float previousY = drumTop;
                for (int step = 1; step <= rings; step++)
                {
                    float t = step / (float)rings;
                    float angle = t * Mathf.Pi * 0.5f;
                    float ringRadius = step == rings
                        ? lanternRadius
                        : Math.Max(radius * Mathf.Pow(Mathf.Cos(angle), 0.75f),
                            lanternRadius);
                    float y = step == rings ? domeTop : drumTop + domeRise * Mathf.Sin(angle);
                    Vector2[] nextRing = Circle(centre, ringRadius, sides);
                    b.Loft(previousRing, previousY, nextRing, y, domeBodyTop, palette);
                    previousRing = nextRing;
                    previousY = y;
                }

                // Lantern: a short open drum and a cap to the exact apex.
                b.Frustum(centre, lanternRadius, lanternRadius * 0.72f,
                    coarse ? 4 : 8, domeTop, apex - 1.2f, palette);
                b.ConeRoof(centre, lanternRadius * 0.92f, apex - 1.2f, 1.2f,
                    coarse ? 4 : 8, palette);
            }
            // Crossing tower at ~60 % of the length from the west end: a square
            // shaft (0.9 × nave width, clamped) to ~55 % of the apex and an
            // octagonal spire to the apex. `crossing_spire = false` is a flat-topped
            // lantern tower (Saint-Ouen). Near/far LOD matches the west towers.
            else if (parameters.CrossingMeters is float crossing && crossing > 0.0f)
            {
                b.Begin("crossing");
                float apex = groundMax + crossing;
                float side = Math.Clamp(width * 0.9f, 6.0f, 16.0f);
                float half = side * 0.5f;
                Vector2[] shaftRing = BoxRing(centre, obb.U, obb.V, half, half);
                float shaftTop = parameters.CrossingSpire
                    ? groundMax + crossing * 0.55f
                    : apex;
                float spireRise = apex - shaftTop;
                b.Body(shaftRing, baseY, shaftTop, shaftTop + 0.5f, palette,
                    cap: !parameters.CrossingSpire);

                if (parameters.CrossingSpire)
                {
                    // Belfry cornice: a shallow projecting band under the spire.
                    Vector2[] cornice = BoxRing(centre, obb.U, obb.V,
                        half + 0.45f, half + 0.45f);
                    b.Body(cornice, shaftTop - 1.4f, shaftTop, shaftTop + 0.5f,
                        palette, cap: true);
                    b.ConeRoof(centre, side * 0.55f, shaftTop, spireRise,
                        coarse ? 4 : 8, palette);

                    if (!coarse)
                    {
                        for (int corner = -1; corner <= 1; corner += 2)
                        {
                            for (int second = -1; second <= 1; second += 2)
                            {
                                Vector2 pinnacle = centre
                                    + obb.U * (corner * (half - 0.3f))
                                    + obb.V * (second * (half - 0.3f));
                                b.ConeRoof(pinnacle, 0.85f, shaftTop,
                                    spireRise * 0.16f, 4, palette);
                            }
                        }
                    }
                }
            }

    }

    // -------------------------------------------------------------- lighthouse

    /// <summary>
    /// Tapered round tower, gallery ring and lantern (spec 0009 step 13c).
    /// <paramref name="height"/> is the focal height above the footprint's
    /// highest ground: the tower reaches 90 % of it and the lantern sits on top.
    /// White with one dark band; 16 sides near, 8 coarse.
    /// </summary>
    public static NetMesh Lighthouse(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts)
    {
        var b = new Builder(1024, parts);
        Obb obb = FitObb(ring);
        Vector2 centre = PolygonCentroid(ring);
        (float groundMin, float groundMax) = FootprintGround(ring, ground);
        float focal = Math.Max(height, 6.0f);
        float baseY = groundMin - ElementFooting;
        float galleryY = groundMax + focal * 0.90f;
        float lanternY = groundMax + focal * 0.97f;
        float apexY = groundMax + focal;
        float radius = Math.Clamp(Math.Min(obb.Length, obb.Width) * 0.36f, 2.2f, 7.0f);
        float topRadius = radius * 0.62f;
        int sides = coarse ? 8 : 16;

        // Palette wall 1 is whitewash and wall 10 is the landmark black added
        // to the region palettes (spec 0009 step 13c). Keep the roof/style/seed
        // channels from the lighthouse palette entry.
        Color white = new(1f / 15f, palette.G, palette.B, palette.A);
        Color dark = new(10f / 15f, palette.G, 0.0f, palette.A);
        float bandFrom = groundMax + focal * 0.42f;
        float bandTo = groundMax + focal * 0.56f;
        float RadiusAt(float y)
        {
            float t = Math.Clamp((y - groundMax) / Math.Max(galleryY - groundMax, 0.1f),
                0.0f, 1.0f);
            return Mathf.Lerp(radius, topRadius, t);
        }

        b.Begin("tower");
        b.Frustum(centre, radius, RadiusAt(bandFrom), sides, baseY, bandFrom, white);
        b.Frustum(centre, RadiusAt(bandFrom), RadiusAt(bandTo), sides, bandFrom,
            bandTo, dark);
        b.Frustum(centre, RadiusAt(bandTo), topRadius, sides, bandTo, galleryY,
            white, cap: true);

        // Gallery ring at 90 % with a shallow railing parapet.
        b.Begin("gallery");
        float galleryBase = galleryY - Math.Max(focal * 0.018f, 0.7f);
        b.Frustum(centre, topRadius * 1.45f, topRadius * 1.45f, sides, galleryBase,
            galleryY + 0.3f, dark, cap: true);
        if (!coarse)
        {
            b.Frustum(centre, topRadius * 1.5f, topRadius * 1.5f, sides,
                galleryY + 0.3f, galleryY + 1.1f, dark);
        }

        // Lantern: a dark glazed drum and a shallow dome cap.
        b.Begin("lantern");
        b.Frustum(centre, topRadius * 0.58f, topRadius * 0.52f, sides,
            galleryY + 0.2f, lanternY, dark);
        b.ConeRoof(centre, topRadius * 0.68f, lanternY,
            Math.Max(apexY - lanternY, 0.8f), sides, palette);
        return b.Mesh;
    }

    // ------------------------------------------------------------------ belfry

    /// <summary>
    /// Free-standing civic belfry (spec 0010 R05 follow-up): a square masonry
    /// shaft whose eave is <c>shaft_m</c> (default 0.7 × height), a slightly set
    /// back belfry stage with a dark opening band at the top of the shaft, and a
    /// spire (default), pyramid, flat parapet or baroque lantern to
    /// <c>height_m</c>. <c>width_m</c> sets the shaft side (6–20 m; the default
    /// is the footprint's shorter OBB side). It is deliberately small: a few
    /// dozen near triangles, fewer at the far LOD.
    /// </summary>
    public static NetMesh Belfry(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts)
    {
        var b = new Builder(1024, parts);
        Obb obb = FitObb(ring);
        Vector2 centre = PolygonCentroid(ring);
        (float groundMin, float groundMax) = FootprintGround(ring, ground);
        float baseY = groundMin - ElementFooting;

        float width = parameters.WidthMeters is float given
            ? given
            : Math.Min(obb.Length, obb.Width);
        width = Math.Clamp(width, 6.0f, 20.0f);
        float half = width * 0.5f;
        float total = Math.Max(height, 8.0f);
        float apex = groundMax + total;
        float eave = groundMax + Math.Clamp(
            parameters.ShaftMeters ?? total * 0.7f, 2.0f, total - 1.0f);
        string top = parameters.Top;

        // A flat top has no roof volume: the masonry rises to just below the
        // parapet so `height_m` is the top of the parapet, not a 30 % blank.
        float masonryTop = eave;
        if (top == "flat")
        {
            masonryTop = Math.Max(masonryTop, apex - 1.2f);
        }

        float stageHeight = Math.Clamp((masonryTop - groundMax) * 0.18f, 3.0f, 12.0f);
        float stageBase = Math.Max(masonryTop - stageHeight, baseY + 1.0f);

        // Shaft. A shallow plinth at the foot reads as the civic base without a
        // separate plinth part; the far LOD skips it.
        b.Begin("shaft");
        Vector2[] shaft = BoxRing(centre, obb.U, obb.V, half, half);
        b.Body(shaft, baseY, stageBase, stageBase + 0.5f, palette, cap: false);
        if (!coarse)
        {
            float plinthTop = Math.Min(baseY + 2.4f, stageBase);
            Vector2[] plinth = BoxRing(centre, obb.U, obb.V, half + 0.35f,
                half + 0.35f);
            b.Body(plinth, baseY, plinthTop, plinthTop + 0.5f, palette, cap: false);
            b.Cap(plinth, plinthTop, plinthTop + 0.5f, palette);
        }

        // Projecting string course under the belfry stage; the stage itself is
        // slightly set back and dark, so the openings read from the air.
        b.Begin("belfry");
        if (!coarse)
        {
            Vector2[] cornice = BoxRing(centre, obb.U, obb.V, half + 0.3f,
                half + 0.3f);
            b.Body(cornice, stageBase - 0.7f, stageBase, stageBase + 0.5f, palette,
                cap: true);
        }

        Color opening = new(10f / 15f, palette.G, 0.0f, palette.A);
        Vector2[] stage = BoxRing(centre, obb.U, obb.V, half * 0.90f,
            half * 0.90f);
        b.Body(stage, stageBase, masonryTop, masonryTop + 0.5f, opening,
            cap: false);
        b.Cap(stage, masonryTop, masonryTop + 0.5f, palette);

        // Crown.
        b.Begin("top");
        float rise = Math.Max(apex - masonryTop, 0.8f);
        switch (top)
        {
            case "pyramid":
                b.PyramidRoof(centre, obb.U, obb.V, half * 0.90f, half * 0.90f,
                    masonryTop, rise, palette);
                break;
            case "flat":
            {
                float band = half * 0.94f + 0.18f;
                Vector2[] parapet = BoxRing(centre, obb.U, obb.V, band, band);
                b.Body(parapet, masonryTop - 0.8f, apex, apex + 0.5f, palette,
                    cap: true);
                break;
            }
            case "lantern":
            {
                // A baroque Flemish crown: a short open drum, a bulbous dome
                // and a small finial. Rises are fractions of the crown's rise,
                // so a 58 m Saint-Éloi and a 104 m Lille belfry share a shape.
                int sides = coarse ? 8 : 12;
                float drumTop = masonryTop + rise * 0.40f;
                float drumRadius = Math.Max(width * 0.24f, 1.6f);
                b.Frustum(centre, drumRadius, drumRadius * 0.92f, sides,
                    masonryTop, drumTop, palette);
                Vector2[] r0 = Circle(centre, drumRadius * 0.92f, sides);
                Vector2[] r1 = Circle(centre, drumRadius * 1.06f, sides);
                Vector2[] r2 = Circle(centre, drumRadius * 0.62f, sides);
                Vector2[] r3 = Circle(centre, drumRadius * 0.20f, sides);
                float y1 = drumTop + rise * 0.16f;
                float y2 = drumTop + rise * 0.42f;
                float y3 = apex - Math.Max(rise * 0.12f, 0.8f);
                if (coarse)
                {
                    // Two rings, eight sides: the whole far crown stays under
                    // 80 triangles including the shaft and stage.
                    b.Loft(r0, drumTop, r1, y2, drumTop, palette);
                    b.Loft(r1, y2, r3, y3, drumTop, palette);
                }
                else
                {
                    b.Loft(r0, drumTop, r1, y1, drumTop, palette);
                    b.Loft(r1, y1, r2, y2, drumTop, palette);
                    b.Loft(r2, y2, r3, y3, drumTop, palette);
                }

                b.ConeRoof(centre, drumRadius * 0.22f, y3, apex - y3,
                    coarse ? 4 : 8, palette);
                break;
            }
            default:
                // Octagonal spire (the default). The broad base overlaps the
                // square stage corners so no sky shows through at the eave.
                b.ConeRoof(centre, half * 0.98f, masonryTop, rise,
                    coarse ? 4 : 8, palette);
                break;
        }

        return b.Mesh;
    }

}
