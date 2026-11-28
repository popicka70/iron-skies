using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Code-assembled named landmarks (spec 0009 steps 13b/13c, ADR-0011): castle,
/// chateau, church and abbey/cathedral. Input is the OSM footprint ring in local
/// metres (east/north, counter-clockwise, relative to the landmark centre);
/// output is a <see cref="NetMesh"/> in Godot-local metres (x = east, z = −north,
/// y = above the node's base) with facade UVs (metres along the wall, metres above
/// base) and UV2.x = body top, exactly like the baked cell meshes, so
/// <c>structure.gdshader</c> paints walls, windows and roofs.
///
/// Vertex COLOR is the encoded palette lookup (wall index, roof index, style,
/// seed)/15 produced by <see cref="StructureStreamer"/>; the shader decides
/// wall vs roof from UV2 and the face normal, so one colour serves both. Stone
/// surfaces (curtain walls, tower tops, keeps, gables) are given a body top just
/// above their surface so the shader never paints them as slate.
///
/// <b>Grounding</b> (spec 0009 step 13b fix): the caller supplies a
/// <see cref="GroundHeight"/> sampler in the same local frame. Every element is
/// grounded where it stands rather than on one base for the whole landmark —
/// curtain walls follow the slope in ≤10 m pieces, towers and keeps stand on the
/// lowest ground under their own footprint and rise above their own highest
/// ground, and churches/châteaux are grounded on the lowest point of the footprint
/// and measured from the highest. This is what keeps the Caen castle's north wall
/// and keep out of the promontory.
///
/// Recipes are the table in docs/architecture/structures.md "Landmarks":
/// <list type="bullet">
/// <item><c>castle</c>: 2.5 m curtain wall with a crenellated top, round towers at
/// outline vertices turning more than 35°, and a square keep at the centroid.</item>
/// <item><c>chateau</c>: corps de logis on the OBB with a mansard (or steep hip)
/// roof and corner pavilions with pyramid roofs.</item>
/// <item><c>church</c>: nave on the OBB long axis with its ridge at
/// <c>height</c> plus a west tower and spire.</item>
/// <item><c>abbey</c>/<c>cathedral</c>: aisled nave whose ridge is at
/// <c>height</c>, buttresses, transept at 2/3 length when the OBB width allows,
/// west-front twin towers on the façade corners (square shaft, octagonal spire —
/// taller for gothic) and a half-octagon apse at the east end.</item>
/// </list>
///
/// The <c>coarse</c> flag is the same recipe at far-LOD settings: no crenellation,
/// no buttresses or pinnacles, 8-sided (or 4-sided spires) towers, hip instead of
/// mansard roofs.
/// </summary>
public static class LandmarkKit
{
    /// <summary>Wall bases sit this far below the local ground (open ground gap).</summary>
    public const float WallFooting = 1.5f;

    /// <summary>Free-standing element bases sit this far below their local ground.</summary>
    public const float ElementFooting = 1.0f;

    private const float TurnThresholdDegrees = 35.0f;

    /// <summary>
    /// Terrain height at a landmark-local east/north position, in the same metres
    /// as the mesh (above the node origin). StructureStreamer binds it to the
    /// composited terrain and subtracts the node's base elevation.
    /// </summary>
    public delegate float GroundHeight(float east, float north);

    /// <summary>Optional per-kind parameters carried by <c>landmarks.json</c>.</summary>
    public readonly struct Params
    {
        public int Chimneys { get; init; }
    }

    public static NetMesh Build(string kind, IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight? ground = null, Dictionary<string, int>? parts = null)
    {
        if (ring.Count < 3)
        {
            return new NetMesh();
        }

        ground ??= Flat;
        parts ??= new Dictionary<string, int>();
        return kind switch
        {
            "castle" => Castle(ring, height, style, parameters, palette, coarse, ground, parts),
            "chateau" => Chateau(ring, height, style, parameters, palette, coarse, ground, parts),
            "church" => Church(ring, height, style, parameters, palette, coarse, ground, parts),
            "abbey" => Abbey(ring, height, style, parameters, palette, coarse, ground, parts),
            "cathedral" => Cathedral(ring, height, style, parameters, palette, coarse, ground, parts),
            _ => new NetMesh(),
        };
    }

    private static float Flat(float east, float north) => 0.0f;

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
        float keepHeight = wallHeight * 1.8f;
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

        // West tower on the axis, grounded with the nave.
        b.Begin("towers");
        float towerTop = groundMax + Math.Max(height, 5.0f) * 1.7f;
        Vector2 towerCentre = westEnd + obb.U * (westSign * towerSide * 0.45f);
        Vector2[] tower = BoxRing(towerCentre, obb.U, obb.V, towerSide * 0.5f, towerSide * 0.5f);
        b.Body(tower, baseY, towerTop, towerTop + 0.5f, palette, cap: false);
        float spireRise = Math.Clamp(towerSide * 2.6f, 8.0f, 40.0f);
        b.ConeRoof(towerCentre, towerSide * 0.55f, towerTop, spireRise,
            coarse ? 4 : 8, palette);

        return b.Mesh;
    }

    // ------------------------------------------------------- abbey, cathedral

    public static NetMesh Abbey(IReadOnlyList<Vector2> ring, float height, string style,
        in Params parameters, Color palette, bool coarse, GroundHeight ground,
        Dictionary<string, int> parts) =>
        ConventualChurch(ring, height, style, palette, coarse, cathedral: false, ground, parts);

    public static NetMesh Cathedral(IReadOnlyList<Vector2> ring, float height, string style,
        in Params parameters, Color palette, bool coarse, GroundHeight ground,
        Dictionary<string, int> parts) =>
        ConventualChurch(ring, height, style, palette, coarse, cathedral: true, ground, parts);

    /// <summary>
    /// Conventual church recipe: aisled nave, buttresses, crossing at 2/3 length,
    /// half-octagon apse and the west twin towers. <paramref name="height"/> is the
    /// nave ridge above the footprint's highest ground (what reads in silhouette);
    /// the towers derive their shaft and spire from it.
    /// </summary>
    private static NetMesh ConventualChurch(IReadOnlyList<Vector2> ring, float height,
        string style, Color palette, bool coarse, bool cathedral, GroundHeight ground,
        Dictionary<string, int> parts)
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
        // ~3.3 × the ridge (Saint-Étienne's 80 m spires).
        b.Begin("towers");
        float total = groundMax + ridge * (gothic ? 3.9f : 3.3f);
        float shaft = groundMax + ridge * (gothic ? 2.6f : 2.1f);
        float spireRise = total - shaft;
        float across = naveHalf - towerSide * 0.5f;
        for (int side = -1; side <= 1; side += 2)
        {
            Vector2 centre = westEnd + obb.V * (across * side);
            Vector2[] tower = BoxRing(centre, obb.U, obb.V, towerSide * 0.5f, towerSide * 0.5f);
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

        return b.Mesh;
    }

    // ----------------------------------------------------------------- helpers

    private static Vector3 P(Vector2 point, float y) => new(point.X, y, -point.Y);

    private static Vector2 Normalize(Vector2 value)
    {
        float lengthSquared = value.X * value.X + value.Y * value.Y;
        return lengthSquared < 1e-10f
            ? Vector2.Zero
            : new Vector2(value.X / Mathf.Sqrt(lengthSquared), value.Y / Mathf.Sqrt(lengthSquared));
    }

    private static float Cross(Vector2 a, Vector2 b) => a.X * b.Y - a.Y * b.X;

    private static float Dot(Vector2 a, Vector2 b) => a.X * b.X + a.Y * b.Y;

    private static Vector2 Tangent(Vector2 outward) => new(-outward.Y, outward.X);

    private static Vector2[] BoxRing(Vector2 centre, Vector2 u, Vector2 v, float halfU,
        float halfV) => new[]
    {
        centre - u * halfU - v * halfV,
        centre + u * halfU - v * halfV,
        centre + u * halfU + v * halfV,
        centre - u * halfU + v * halfV,
    };

    private static Vector2[] Circle(Vector2 centre, float radius, int sides)
    {
        sides = Math.Max(sides, 4);
        var ring = new Vector2[sides];
        for (int i = 0; i < sides; i++)
        {
            float angle = Mathf.Tau * i / sides;
            ring[i] = centre + new Vector2(Mathf.Cos(angle), Mathf.Sin(angle)) * radius;
        }

        return ring;
    }

    /// <summary>
    /// Ground range over a footprint, sampled at every vertex and at most every
    /// 10 m along each edge so a long façade never misses a ridge under it.
    /// </summary>
    private static (float Min, float Max) FootprintGround(IReadOnlyList<Vector2> ring,
        GroundHeight ground)
    {
        float min = float.MaxValue, max = float.MinValue;
        for (int i = 0; i < ring.Count; i++)
        {
            Vector2 a = ring[i], c = ring[(i + 1) % ring.Count];
            float length = a.DistanceTo(c);
            int steps = Math.Max(1, (int)Mathf.Ceil(length / 10.0f));
            for (int k = 0; k < steps; k++)
            {
                Vector2 point = a.Lerp(c, k / (float)steps);
                float elevation = ground(point.X, point.Y);
                min = Math.Min(min, elevation);
                max = Math.Max(max, elevation);
            }
        }

        return (min, max);
    }

    /// <summary>Ground range under a single element (drum, keep, pavilion).</summary>
    private static (float Min, float Max) SampleGround(IReadOnlyList<Vector2> points,
        Vector2 centre, GroundHeight ground)
    {
        float min = ground(centre.X, centre.Y), max = min;
        for (int i = 0; i < points.Count; i++)
        {
            float elevation = ground(points[i].X, points[i].Y);
            min = Math.Min(min, elevation);
            max = Math.Max(max, elevation);
        }

        return (min, max);
    }

    private static Vector2 Average(IReadOnlyList<Vector2> ring)
    {
        Vector2 sum = Vector2.Zero;
        for (int i = 0; i < ring.Count; i++)
        {
            sum += ring[i];
        }

        return sum / Math.Max(ring.Count, 1);
    }

    private static Vector2 PolygonCentroid(IReadOnlyList<Vector2> ring)
    {
        double area = 0.0, cx = 0.0, cy = 0.0;
        for (int i = 0; i < ring.Count; i++)
        {
            Vector2 a = ring[i], b = ring[(i + 1) % ring.Count];
            double cross = (double)a.X * b.Y - (double)b.X * a.Y;
            area += cross;
            cx += (a.X + b.X) * cross;
            cy += (a.Y + b.Y) * cross;
        }

        if (Math.Abs(area) < 1e-6)
        {
            return Average(ring);
        }

        double scale = 1.0 / (3.0 * area);
        return new Vector2((float)(cx * scale), (float)(cy * scale));
    }

    private readonly struct Obb
    {
        public readonly Vector2 Centre;
        public readonly Vector2 U;       // long axis, east/north
        public readonly Vector2 V;       // short axis
        public readonly float Length;
        public readonly float Width;

        public Obb(Vector2 centre, Vector2 u, Vector2 v, float length, float width)
        {
            Centre = centre;
            U = u;
            V = v;
            Length = length;
            Width = width;
        }
    }

    /// <summary>Minimum-area rectangle over all footprint edge directions.</summary>
    private static Obb FitObb(IReadOnlyList<Vector2> ring)
    {
        Vector2 bestCentre = Average(ring);
        Vector2 bestU = Vector2.Right, bestV = Vector2.Up;
        float bestLength = 0.0f, bestWidth = 0.0f, bestArea = float.MaxValue;
        for (int i = 0; i < ring.Count; i++)
        {
            Vector2 edge = ring[(i + 1) % ring.Count] - ring[i];
            Vector2 u = Normalize(edge);
            if (u == Vector2.Zero)
            {
                continue;
            }

            Vector2 v = new(-u.Y, u.X);
            float minU = float.MaxValue, maxU = float.MinValue;
            float minV = float.MaxValue, maxV = float.MinValue;
            for (int k = 0; k < ring.Count; k++)
            {
                float du = Dot(ring[k], u), dv = Dot(ring[k], v);
                minU = Math.Min(minU, du);
                maxU = Math.Max(maxU, du);
                minV = Math.Min(minV, dv);
                maxV = Math.Max(maxV, dv);
            }

            float length = maxU - minU, width = maxV - minV;
            float area = length * width;
            if (area >= bestArea)
            {
                continue;
            }

            bestArea = area;
            bestU = u;
            bestV = v;
            bestLength = length;
            bestWidth = width;
            bestCentre = u * ((minU + maxU) * 0.5f) + v * ((minV + maxV) * 0.5f);
        }

        if (bestWidth > bestLength)
        {
            (bestU, bestV) = (bestV, bestU);
            (bestLength, bestWidth) = (bestWidth, bestLength);
        }

        return new Obb(bestCentre, bestU, bestV, bestLength, bestWidth);
    }

    /// <summary>
    /// Vertex accumulator with the baked-mesh facade layout. Triangles are also
    /// counted per recipe part (nave, towers, …) so the build log shows what a
    /// landmark is actually made of.
    /// </summary>
    private sealed class Builder
    {
        public NetMesh Mesh { get; }

        private readonly Dictionary<string, int> _parts;
        private string _part = "misc";

        public Builder(int capacity, Dictionary<string, int> parts)
        {
            Mesh = new NetMesh(capacity);
            _parts = parts;
        }

        public void Begin(string part) => _part = part;

        public static Vector3 P(Vector2 point, float y) => new(point.X, y, -point.Y);

        public void Tri(Vector3 a, Vector3 b, Vector3 c, Vector2 ua, Vector2 ub, Vector2 uc,
            float bodyTop, Color colour)
        {
            Add(a, ua, bodyTop, colour);
            Add(b, ub, bodyTop, colour);
            Add(c, uc, bodyTop, colour);
            _parts.TryGetValue(_part, out int count);
            _parts[_part] = count + 1;
        }

        public void Quad(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
            Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud, float bodyTop, Color colour)
        {
            Tri(a, b, c, ua, ub, uc, bodyTop, colour);
            Tri(a, c, d, ua, uc, ud, bodyTop, colour);
        }

        private void Add(Vector3 position, Vector2 uv, float bodyTop, Color colour)
        {
            Mesh.Vertices.Add(position);
            Mesh.Uv.Add(uv);
            Mesh.Uv2.Add(new Vector2(bodyTop, 0.0f));
            Mesh.Colors.Add(colour);
        }

        /// <summary>Vertical wall quad from a to b with facade UVs.</summary>
        public void Wall(Vector2 a, Vector2 b, float y0, float y1, float along,
            float bodyTop, Color colour)
        {
            float length = a.DistanceTo(b);
            Quad(P(a, y0), P(b, y0), P(b, y1), P(a, y1),
                new Vector2(along, y0), new Vector2(along + length, y0),
                new Vector2(along + length, y1), new Vector2(along, y1), bodyTop, colour);
        }

        /// <summary>Extrudes a convex ring from y0 to y1, optionally capping the top.</summary>
        public void Body(IReadOnlyList<Vector2> ring, float y0, float y1, float bodyTop,
            Color colour, bool cap)
        {
            float along = 0.0f;
            for (int i = 0; i < ring.Count; i++)
            {
                Vector2 a = ring[i], b = ring[(i + 1) % ring.Count];
                Wall(a, b, y0, y1, along, bodyTop, colour);
                along += a.DistanceTo(b);
            }

            if (cap)
            {
                Cap(ring, y1, bodyTop, colour);
            }
        }

        public void Cap(IReadOnlyList<Vector2> ring, float y, float bodyTop, Color colour)
        {
            Vector2 centre = Average(ring);
            float along = 0.0f;
            for (int i = 0; i < ring.Count; i++)
            {
                Vector2 a = ring[i], b = ring[(i + 1) % ring.Count];
                float length = a.DistanceTo(b);
                Tri(P(centre, y), P(a, y), P(b, y),
                    new Vector2(along, y), new Vector2(along, y), new Vector2(along + length, y),
                    bodyTop, colour);
                along += length;
            }
        }

        /// <summary>Gable or hip roof over an oriented rectangle.</summary>
        public void HippedRoof(Vector2 centre, Vector2 u, Vector2 v, float halfU, float halfV,
            float eave, float rise, Color colour, bool hip)
        {
            rise = Math.Max(rise, 0.2f);
            Vector2 a2 = centre - u * halfU - v * halfV;
            Vector2 b2 = centre + u * halfU - v * halfV;
            Vector2 c2 = centre + u * halfU + v * halfV;
            Vector2 d2 = centre - u * halfU + v * halfV;
            float ridgeHalf = hip
                ? Math.Max(halfU - halfV * 0.9f, halfU * 0.12f)
                : halfU;
            Vector2 r0 = centre - u * ridgeHalf;
            Vector2 r1 = centre + u * ridgeHalf;
            float top = eave + rise;

            Vector3 A = P(a2, eave), B = P(b2, eave), C = P(c2, eave), D = P(d2, eave);
            Vector3 R0 = P(r0, top), R1 = P(r1, top);
            float span = Math.Max(halfU * 2.0f, 1.0f);
            Vector2 EaveA = new(0.0f, eave), EaveB = new(span, eave);
            Vector2 RidgeL = new(0.0f, top), RidgeR = new(span, top);

            // Two slopes (+v and −v).
            Quad(D, C, R1, R0, EaveA, EaveB, RidgeR, RidgeL, eave, colour);
            Quad(B, A, R0, R1, EaveA, EaveB, RidgeL, RidgeR, eave, colour);

            if (hip)
            {
                // Sloping hips at both ends.
                Tri(A, D, R0, new Vector2(0.0f, eave), new Vector2(halfV, eave),
                    new Vector2(halfV * 0.5f, top), eave, colour);
                Tri(C, B, R1, new Vector2(0.0f, eave), new Vector2(halfV, eave),
                    new Vector2(halfV * 0.5f, top), eave, colour);
            }
            else
            {
                // Vertical gable ends are masonry, not roof. Body top = eave so
                // the shader paints no slate and no windows on the triangle.
                Tri(A, D, R0, new Vector2(0.0f, eave), new Vector2(halfV * 2.0f, eave),
                    new Vector2(halfV, top), eave + 0.5f, colour);
                Tri(C, B, R1, new Vector2(0.0f, eave), new Vector2(halfV * 2.0f, eave),
                    new Vector2(halfV, top), eave + 0.5f, colour);
            }
        }

        public void PyramidRoof(Vector2 centre, Vector2 u, Vector2 v, float halfU, float halfV,
            float eave, float rise, Color colour)
        {
            rise = Math.Max(rise, 0.2f);
            Vector2 a2 = centre - u * halfU - v * halfV;
            Vector2 b2 = centre + u * halfU - v * halfV;
            Vector2 c2 = centre + u * halfU + v * halfV;
            Vector2 d2 = centre - u * halfU + v * halfV;
            Vector3 apex = P(centre, eave + rise);
            Vector2 eave2 = new(0.0f, eave), ridge = new(0.0f, eave + rise);
            Tri(P(a2, eave), P(b2, eave), apex, eave2, new Vector2(halfU, eave), ridge,
                eave, colour);
            Tri(P(b2, eave), P(c2, eave), apex, eave2, new Vector2(halfV, eave), ridge,
                eave, colour);
            Tri(P(c2, eave), P(d2, eave), apex, eave2, new Vector2(halfU, eave), ridge,
                eave, colour);
            Tri(P(d2, eave), P(a2, eave), apex, eave2, new Vector2(halfV, eave), ridge,
                eave, colour);
        }

        public void MansardRoof(Vector2 centre, Vector2 u, Vector2 v, float halfU, float halfV,
            float eave, float rise, Color colour)
        {
            float lower = Math.Min(rise * 0.55f, 4.0f);
            float top = eave + lower;
            float insetU = halfU * 0.06f, insetV = halfV * 0.24f;
            Vector2 a2 = centre - u * halfU - v * halfV;
            Vector2 b2 = centre + u * halfU - v * halfV;
            Vector2 c2 = centre + u * halfU + v * halfV;
            Vector2 d2 = centre - u * halfU + v * halfV;
            Vector2 a3 = centre - u * (halfU - insetU) - v * (halfV - insetV);
            Vector2 b3 = centre + u * (halfU - insetU) - v * (halfV - insetV);
            Vector2 c3 = centre + u * (halfU - insetU) + v * (halfV - insetV);
            Vector2 d3 = centre - u * (halfU - insetU) + v * (halfV - insetV);
            Vector2 eaveUV = new(0.0f, eave), topUV = new(0.0f, top);

            Quad(P(a2, eave), P(b2, eave), P(b3, top), P(a3, top),
                eaveUV, new Vector2(1.0f, eave), new Vector2(1.0f, top), topUV, eave, colour);
            Quad(P(b2, eave), P(c2, eave), P(c3, top), P(b3, top),
                eaveUV, new Vector2(1.0f, eave), new Vector2(1.0f, top), topUV, eave, colour);
            Quad(P(c2, eave), P(d2, eave), P(d3, top), P(c3, top),
                eaveUV, new Vector2(1.0f, eave), new Vector2(1.0f, top), topUV, eave, colour);
            Quad(P(d2, eave), P(a2, eave), P(a3, top), P(d3, top),
                eaveUV, new Vector2(1.0f, eave), new Vector2(1.0f, top), topUV, eave, colour);
            HippedRoof(centre, u, v, halfU - insetU, halfV - insetV, top,
                Math.Max(rise - lower, 0.4f), colour, hip: true);
        }

        /// <summary>Octagonal/square cone over a tower (spire).</summary>
        public void ConeRoof(Vector2 centre, float radius, float eave, float rise, int sides,
            Color colour)
        {
            sides = Math.Max(sides, 4);
            rise = Math.Max(rise, 0.5f);
            Vector3 apex = P(centre, eave + rise);
            Vector2 previous = new(Mathf.Cos(0.0f), Mathf.Sin(0.0f));
            for (int i = 1; i <= sides; i++)
            {
                float angle = Mathf.Tau * i / sides;
                Vector2 current = new(Mathf.Cos(angle), Mathf.Sin(angle));
                Vector2 pa = centre + previous * radius;
                Vector2 pb = centre + current * radius;
                Tri(P(pa, eave), P(pb, eave), apex,
                    new Vector2(i * 2.0f, eave), new Vector2((i + 1) * 2.0f, eave),
                    new Vector2(i * 2.0f + 1.0f, eave + rise), eave, colour);
                previous = current;
            }
        }

        /// <summary>Half-octagon apse bulging along +outward with a fan roof.</summary>
        public void Apse(Vector2 centre, Vector2 outward, Vector2 across, float radius,
            float y0, float eave, float rise, int segments, Color colour)
        {
            segments = Math.Max(segments, 2);
            var points = new List<Vector2>(segments + 1);
            for (int i = 0; i <= segments; i++)
            {
                float angle = Mathf.Pi * i / segments - Mathf.Pi * 0.5f;
                points.Add(centre + outward * (Mathf.Cos(angle) * radius)
                    + across * (Mathf.Sin(angle) * radius));
            }

            float along = 0.0f;
            for (int i = 1; i < points.Count; i++)
            {
                Wall(points[i - 1], points[i], y0, eave, along, eave + 0.5f, colour);
                along += points[i - 1].DistanceTo(points[i]);
            }

            Vector2 apex = centre + outward * (radius * 0.35f);
            Vector3 top = P(apex, eave + rise);
            for (int i = 1; i < points.Count; i++)
            {
                Tri(P(points[i - 1], eave), P(points[i], eave), top,
                    new Vector2(i * 2.0f, eave), new Vector2((i + 1) * 2.0f, eave),
                    new Vector2(i * 2.0f + 1.0f, eave + rise), eave, colour);
            }
        }

        /// <summary>Round tower prism.</summary>
        public void Prism(Vector2 centre, float radius, int sides, float y0, float y1,
            float bodyTop, Color colour, bool cap)
        {
            Body(Circle(centre, radius, sides), y0, y1, bodyTop, colour, cap);
        }
    }
}
