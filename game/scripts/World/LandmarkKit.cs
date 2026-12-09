using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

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
/// <item><c>tower</c>: four tapered legs on an exponential plan curve, three
/// platforms, a tapering shaft, lantern and antenna mast; a minimal lattice
/// silhouette with a decorative arch per face (spec 0010 R03).</item>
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
        public Params()
        {
        }

        public int Chimneys { get; init; }

        /// <summary>
        /// Castle keep apex above the keep's own highest ground, or null to
        /// derive it from the curtain-wall height (spec 0010 R04).
        /// </summary>
        public float? KeepMeters { get; init; }

        /// <summary>
        /// Works chimney apex above each chimney's ground; null keeps the
        /// steelworks' derived 50–60 m stacks (spec 0010 R04).
        /// </summary>
        public float? ChimneyMeters { get; init; }

        /// <summary>
        /// Belfry shaft width in metres (spec 0010 R05 follow-up); null takes
        /// the footprint's OBB short side, clamped 6–20 m.
        /// </summary>
        public float? WidthMeters { get; init; }

        /// <summary>
        /// Belfry top-of-masonry (eave) above the footprint's highest ground;
        /// null is 0.7 × height (spec 0010 R05 follow-up).
        /// </summary>
        public float? ShaftMeters { get; init; }

        /// <summary>
        /// Belfry crowning shape: "spire" (default), "pyramid", "flat" or
        /// "lantern" (spec 0010 R05 follow-up).
        /// </summary>
        public string Top { get; init; } = "spire";

        /// <summary>
        /// West-façade tower apex above the footprint's highest ground, or null
        /// to derive it from the nave ridge; 0 skips the towers (spec 0009 13e).
        /// </summary>
        public float? WestTowersMeters { get; init; }

        /// <summary>
        /// Crossing-tower apex above the footprint's highest ground; null or 0
        /// means no crossing tower (spec 0009 13e).
        /// </summary>
        public float? CrossingMeters { get; init; }

        /// <summary>Octagonal crossing spire; false is a flat-topped lantern.</summary>
        public bool CrossingSpire { get; init; }

        /// <summary>
        /// Flat-topped west tower(s) with a 1.5 m parapet; true (the default) is
        /// the recipe's spire (spec 0010 R03).
        /// </summary>
        public bool WestSpire { get; init; } = true;

        /// <summary>
        /// "both" (the default), "south" or "north": which tower of a twin west
        /// front to build (spec 0010 R03). Ignored by the single-tower church.
        /// </summary>
        public string WestTowerSide { get; init; } = "both";

        /// <summary>
        /// Crossing dome (drum + dome + lantern) instead of a crossing tower,
        /// with the lantern apex at <see cref="CrossingMeters"/> (spec 0010 R03).
        /// </summary>
        public bool CrossingDome { get; init; }

        /// <summary>
        /// Compass bearing the dam reservoir lies in (0 = north, 90 = east), or
        /// null to let the recipe choose the lower side (spec 0009 step 14).
        /// </summary>
        public float? UpstreamDegrees { get; init; }

        /// <summary>
        /// Number of equal arch spans for a <c>bridge_arch</c> (default 1) or
        /// crest towers for a dam (default 0; spec 0010 R07 follow-up).
        /// </summary>
        public int Spans { get; init; } = 1;

        public int Towers { get; init; }
        /// <summary>
        /// Masonry bridge-tower height above the deck (both ends of a
        /// <c>bridge_arch</c>) or dam crest-tower height above the crest
        /// (default 8 m), or null for neither (spec 0010 R07 follow-up).
        /// </summary>
        public float? TowerMeters { get; init; }

        /// <summary>
        /// U-boat pen roof-band thickness above the wall top (default 0.2 ×
        /// height; spec 0010 R08 follow-up).
        /// </summary>
        public float? RoofMeters { get; init; }

        /// <summary>Number of dark pen openings on the water side (default 0).</summary>
        public int Bays { get; init; }

        /// <summary>
        /// Compass bearing the pen's water side faces (0 = north, 90 = east),
        /// or null to pick the side whose ground is lowest (spec 0010 R08).
        /// </summary>
        public float? WaterDegrees { get; init; }

        /// <summary>
        /// Stable landmark key. The works recipe hashes it for its deterministic
        /// plot grid (no runtime randomness); other recipes ignore it.
        /// </summary>
        public ulong Key { get; init; }
    }

    [ThreadStatic]
    private static bool t_gutted;

    [ThreadStatic]
    private static byte t_breachVariant;

    /// <summary>
    /// Builds one landmark recipe at <see cref="DamageStage.Intact"/>.
    /// </summary>
    public static NetMesh Build(string kind, IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight? ground = null, Dictionary<string, int>? parts = null,
        NetMesh? road = null) =>
        Build(kind, ring, height, style, parameters, palette, coarse, ground, parts, road,
            DamageStage.Intact, breachVariant: 0, rubbleHeightM: 2.6f);

    /// <summary>
    /// Builds one landmark recipe in the requested <paramref name="damageStage"/>
    /// (spec 0022 D5.2). Deferred bridges and dams (<c>bridge_*</c>, <c>dam</c>)
    /// always build intact in v1.
    /// </summary>
    public static NetMesh Build(string kind, IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight? ground, Dictionary<string, int>? parts,
        NetMesh? road, DamageStage damageStage, byte breachVariant = 0, float rubbleHeightM = 2.6f)
    {
        if (ring.Count < 3)
        {
            return new NetMesh();
        }

        ground ??= Flat;
        parts ??= new Dictionary<string, int>();

        if (DestructionConfig.IsDeferredStructureKind(kind))
        {
            damageStage = DamageStage.Intact;
        }

        if (damageStage == DamageStage.Rubble)
        {
            return BuildRubblePlinth(ring, rubbleHeightM, ground, palette, coarse, breachVariant, parts);
        }

        bool prevGutted = t_gutted;
        byte prevBreach = t_breachVariant;
        t_gutted = damageStage == DamageStage.Gutted;
        t_breachVariant = breachVariant;
        try
        {
            NetMesh mesh = kind switch
            {
                "castle" => Castle(ring, height, style, parameters, palette, coarse, ground, parts),
                "chateau" => Chateau(ring, height, style, parameters, palette, coarse, ground, parts),
                "church" => Church(ring, height, style, parameters, palette, coarse, ground, parts),
                "abbey" => Abbey(ring, height, style, parameters, palette, coarse, ground, parts),
                "cathedral" => Cathedral(ring, height, style, parameters, palette, coarse, ground, parts),
                "lighthouse" => Lighthouse(ring, height, style, parameters, palette, coarse, ground, parts),
                "works" => Works(ring, height, style, parameters, palette, coarse, ground, parts),
                "bridge_bascule" => Bascule(ring, height, style, parameters, palette,
                    coarse, ground, parts, road),
                "bridge_arch" => ArchBridge(ring, height, style, parameters, palette,
                    coarse, ground, parts, road),
                "dam" => Dam(ring, height, style, parameters, palette, coarse, ground,
                    parts),
                "tower" => Tower(ring, height, style, parameters, palette, coarse,
                    ground, parts),
                "belfry" => Belfry(ring, height, style, parameters, palette, coarse,
                    ground, parts),
                "pen" => Pen(ring, height, style, parameters, palette, coarse,
                    ground, parts),
                _ => new NetMesh(),
            };

            if (damageStage == DamageStage.Light)
            {
                ApplyScorch(mesh, 0.58f);
            }
            else if (damageStage == DamageStage.Gutted)
            {
                AddGuttedInteriorFloor(mesh, ring, ground, palette, coarse);
            }

            return mesh;
        }
        finally
        {
            t_gutted = prevGutted;
            t_breachVariant = prevBreach;
        }
    }

    public static void ApplyScorch(NetMesh mesh, float scorch)
    {
        float s = Math.Clamp(scorch, 0.0f, 1.0f);
        for (int i = 0; i < mesh.Uv2.Count; i++)
        {
            Vector2 uv2 = mesh.Uv2[i];
            mesh.Uv2[i] = new Vector2(uv2.X, Math.Max(uv2.Y, s));
        }
    }

    /// <summary>
    /// Grounded collapsed masonry plinth and central rubble heap for any destructible
    /// landmark at <see cref="DamageStage.Rubble"/> (spec 0022 D5.2).
    /// </summary>
    public static NetMesh BuildRubblePlinth(
        IReadOnlyList<Vector2> ring,
        float rubbleHeightM,
        GroundHeight ground,
        Color palette,
        bool coarse,
        byte breachVariant,
        Dictionary<string, int>? parts = null)
    {
        parts ??= new Dictionary<string, int>();
        var b = new Builder(512, parts, gutted: false, breachVariant: breachVariant, defaultScorch: 0.88f);
        if (ring.Count < 3)
        {
            return b.Mesh;
        }

        b.Begin("rubble");
        float h = Math.Clamp(rubbleHeightM, 1.8f, 4.5f);
        IReadOnlyList<Vector2> outer;
        if (coarse && ring.Count > 8)
        {
            Obb obb = FitObb(ring);
            outer = BoxRing(obb.Centre, obb.U, obb.V, obb.Length * 0.48f, obb.Width * 0.48f);
        }
        else
        {
            outer = ring;
        }

        Vector2 centre = PolygonCentroid(outer);
        float cGround = ground(centre.X, centre.Y);
        float along = 0.0f;

        // Low broken perimeter wall stubs + inner sloped debris mound to centre peak.
        for (int i = 0; i < outer.Count; i++)
        {
            Vector2 p0 = outer[i];
            Vector2 p1 = outer[(i + 1) % outer.Count];
            float len = p0.DistanceTo(p1);
            if (len < 0.25f)
            {
                continue;
            }

            float g0 = ground(p0.X, p0.Y);
            float g1 = ground(p1.X, p1.Y);
            float base0 = g0 - WallFooting;
            float base1 = g1 - WallFooting;
            float stub0 = g0 + h * (0.45f + 0.45f * (((i + breachVariant) % 3) == 0 ? 1.0f : 0.25f));
            float stub1 = g1 + h * (0.45f + 0.45f * (((i + 1 + breachVariant) % 3) == 0 ? 1.0f : 0.25f));
            float stoneTop = Math.Max(stub0, stub1) + 0.8f;

            Vector3 A0 = Builder.P(p0, base0), B0 = Builder.P(p1, base1);
            Vector3 A1 = Builder.P(p0, stub0), B1 = Builder.P(p1, stub1);
            b.Quad(A0, B0, B1, A1,
                new Vector2(along, 0.0f), new Vector2(along + len, 0.0f),
                new Vector2(along + len, stub1 - base1), new Vector2(along, stub0 - base0),
                stoneTop, palette);

            // Sloped rubble facet from perimeter stub up to central debris mound apex.
            Vector3 apex = Builder.P(centre, cGround + h);
            b.Tri(A1, B1, apex,
                new Vector2(along, stub0 - base0), new Vector2(along + len, stub1 - base1),
                new Vector2(along + len * 0.5f, h), stoneTop + 1.0f, palette);

            along += len;
        }

        return b.Mesh;
    }

    private static void AddGuttedInteriorFloor(
        NetMesh mesh,
        IReadOnlyList<Vector2> ring,
        GroundHeight ground,
        Color palette,
        bool coarse)
    {
        if (ring.Count < 3)
        {
            return;
        }

        Obb obb = FitObb(ring);
        Vector2 centre = PolygonCentroid(ring);
        float cGround = ground(centre.X, centre.Y);
        IReadOnlyList<Vector2> slab = coarse || ring.Count > 12
            ? BoxRing(obb.Centre, obb.U, obb.V, obb.Length * 0.40f, obb.Width * 0.40f)
            : ring;
        float floorY = cGround + 0.90f;
        Vector3 centerPt = Builder.P(centre, floorY + 0.25f);
        float stoneTop = floorY + 2.0f;
        for (int i = 0; i < slab.Count; i++)
        {
            Vector2 a = slab[i], c = slab[(i + 1) % slab.Count];
            float len = a.DistanceTo(c);
            float ga = Math.Max(floorY, ground(a.X, a.Y) + 0.45f);
            float gc = Math.Max(floorY, ground(c.X, c.Y) + 0.45f);
            mesh.Vertices.Add(centerPt);
            mesh.Uv.Add(new Vector2(0.0f, 0.5f));
            mesh.Uv2.Add(new Vector2(stoneTop, 0.94f));
            mesh.Colors.Add(palette);

            mesh.Vertices.Add(Builder.P(a, ga));
            mesh.Uv.Add(new Vector2(0.0f, 0.5f));
            mesh.Uv2.Add(new Vector2(stoneTop, 0.94f));
            mesh.Colors.Add(palette);

            mesh.Vertices.Add(Builder.P(c, gc));
            mesh.Uv.Add(new Vector2(len, 0.5f));
            mesh.Uv2.Add(new Vector2(stoneTop, 0.94f));
            mesh.Colors.Add(palette);
        }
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

    // --------------------------------------------------------------------- pen

    /// <summary>
    /// U-boat pen / concrete shelter (spec 0010 R08 follow-up). Modern OSM maps
    /// the closed pen footprint without a height, so the generic record is a 5 m
    /// slab; this recipe builds the real mass: a flat-roofed concrete block to
    /// <c>height</c> (Keroman K3 ≈ 20 m, the Atlantic bases 18–19 m), a thicker
    /// stepped roof band <c>roof_m</c> above the wall top (default 0.2 × height,
    /// the burster layers) and <c>bays</c> dark openings evenly spaced on the
    /// water side. <c>water_deg</c> names that side; without it the recipe picks
    /// the footprint edge whose ground 60 m out is lowest (nearest water).
    /// </summary>
    public static NetMesh Pen(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts)
    {
        var b = new Builder(2048, parts);
        Obb obb = FitObb(ring);
        Vector2 centre = PolygonCentroid(ring);
        (float groundMin, float groundMax) = FootprintGround(ring, ground);
        float baseY = groundMin - ElementFooting;
        float total = Math.Max(height, 4.0f);
        float roof = Math.Clamp(parameters.RoofMeters ?? total * 0.2f, 1.0f,
            total - 1.0f);
        float wallTop = groundMax + total - roof;
        float apex = groundMax + total;
        float halfU = obb.Length * 0.5f, halfV = obb.Width * 0.5f;

        // The block: the real footprint near, the OBB at the far LOD so a
        // many-node shoreline footprint stays inside the far triangle budget.
        b.Begin("walls");
        IReadOnlyList<Vector2> walls = coarse
            ? BoxRing(centre, obb.U, obb.V, halfU, halfV)
            : ring;
        b.Body(walls, baseY, wallTop, wallTop + 0.5f, palette, cap: false);

        // Burster layers: near gets the wider lower band and the top slab; far
        // keeps the single thick roof mass.
        b.Begin("roof");
        float overhang = coarse ? 0.6f : 0.9f;
        if (coarse)
        {
            Vector2[] cap = BoxRing(centre, obb.U, obb.V, halfU + overhang * 0.6f,
                halfV + overhang * 0.6f);
            b.Body(cap, wallTop, apex, apex + 0.5f, palette, cap: true);
        }
        else
        {
            float bandTop = wallTop + roof * 0.55f;
            Vector2[] band = BoxRing(centre, obb.U, obb.V, halfU + overhang,
                halfV + overhang);
            b.Body(band, wallTop, bandTop, bandTop + 0.5f, palette, cap: false);
            Vector2[] cap = BoxRing(centre, obb.U, obb.V, halfU + overhang * 0.35f,
                halfV + overhang * 0.35f);
            b.Body(cap, bandTop, apex, apex + 0.5f, palette, cap: true);
        }

        // Openings. Pick the footprint edge whose outward normal best matches
        // `water_deg`, else the one whose ground 60 m out is lowest.
        int bays = Math.Max(parameters.Bays, 0);
        int side = -1;
        float best = float.MaxValue;
        Vector2 target = parameters.WaterDegrees is float bearing
            ? new Vector2(Mathf.Sin(Mathf.DegToRad(bearing)),
                Mathf.Cos(Mathf.DegToRad(bearing)))
            : Vector2.Zero;
        for (int i = 0; i < ring.Count; i++)
        {
            Vector2 a = ring[i], c = ring[(i + 1) % ring.Count];
            float length = a.DistanceTo(c);
            if (length < 2.0f)
            {
                continue;
            }

            Vector2 direction = Normalize(c - a);
            Vector2 outward = new(direction.Y, -direction.X);
            float score;
            if (parameters.WaterDegrees is not null)
            {
                // Higher dot = closer to the requested bearing.
                score = -Dot(outward, target);
            }
            else
            {
                Vector2 midpoint = (a + c) * 0.5f;
                score = ground(midpoint.X + outward.X * 60.0f,
                    midpoint.Y + outward.Y * 60.0f);
            }

            if (score < best)
            {
                best = score;
                side = i;
            }
        }

        if (side >= 0 && bays > 0)
        {
            Vector2 a = ring[side], c = ring[(side + 1) % ring.Count];
            float length = a.DistanceTo(c);
            Vector2 direction = Normalize(c - a);
            Vector2 outward = new(direction.Y, -direction.X);
            // One dark quad per bay, separated by concrete piers; the row sits
            // just proud of the wall, which reads as the pen mouths from the air.
            float margin = Math.Min(3.0f, length * 0.06f);
            float usable = Math.Max(length - margin * 2.0f, 1.0f);
            float pitch = usable / bays;
            float width = Math.Min(pitch * 0.62f, 14.0f);
            float bottom = groundMin + 1.5f;
            float top = Math.Max(bottom + 2.0f, wallTop - 1.5f);
            Color opening = new(10f / 15f, palette.G, 0.0f, palette.A);
            b.Begin("bays");
            for (int bay = 0; bay < bays; bay++)
            {
                float along = margin + pitch * (bay + 0.5f);
                Vector2 p = a + direction * (along - width * 0.5f)
                    + outward * 0.08f;
                Vector2 q = a + direction * (along + width * 0.5f)
                    + outward * 0.08f;
                b.Quad(P(p, bottom), P(q, bottom), P(q, top), P(p, top),
                    new Vector2(along - width * 0.5f, bottom),
                    new Vector2(along + width * 0.5f, bottom),
                    new Vector2(along + width * 0.5f, top),
                    new Vector2(along - width * 0.5f, top),
                    wallTop + 0.5f, opening);
            }
        }

        return b.Mesh;
    }

    // ------------------------------------------------------------------- tower

    /// <summary>
    /// Lattice-tower recipe (spec 0010 R03, the 1944 Eiffel Tower), scaled by
    /// <c>height / 330</c> so it is reusable. <paramref name="height"/> is the
    /// total apex above the footprint's highest ground, including the antenna
    /// mast: the structure top is 300 m at a 330 m apex (90.9 %) and the mast
    /// closes the rest. Real plan: 125 m across the leg outer corners at the
    /// ground, the first platform at 57 m (≈70 m side), the second at 116 m
    /// (≈40 m), the legs merging into one shaft just above it, the third at
    /// 276 m (≈17 m) and the structure top at 300 m. Each leg is a tapered
    /// square member (~15 m at the base, ~8 m at the second platform) following
    /// an exponential plan curve in six or more segments, with a thin decorative
    /// arch on each face below the first platform. Shaft, lantern and mast close
    /// the silhouette. It is deliberately not a lattice: no cross-bracing.
    /// Far LOD cuts the legs to three segments, leaves the arches out and keeps
    /// only the platforms and lantern.
    /// </summary>
    public static NetMesh Tower(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts)
    {
        var b = new Builder(4096, parts);
        Obb obb = FitObb(ring);
        Vector2 centre = PolygonCentroid(ring);
        (float groundMin, float groundMax) = FootprintGround(ring, ground);
        float total = Math.Max(height, 30.0f);
        float scale = total / 330.0f;
        float structure = total * (300.0f / 330.0f);
        float mastTop = total;

        float baseHalf = 62.5f * scale;             // 125 m between outer corners
        float level1 = 57.0f * scale;               // first platform
        float level2 = 116.0f * scale;              // second platform (legs merge)
        float level3 = 276.0f * scale;              // third platform
        float platform1Half = 35.0f * scale;        // ≈70 m side
        float platform2Half = 20.0f * scale;        // ≈40 m side
        float platform3Half = 8.5f * scale;         // ≈17 m side
        float legBaseWidth = 15.0f * scale;
        float legTopWidth = 8.0f * scale;
        // Exponential plan curve through (0, 62.5) and (116, 20): the real tower
        // narrows continuously, not in straight-sided stages.
        float curveK = Mathf.Log(platform2Half / baseHalf) / level2;
        float Corner(float y) => baseHalf * Mathf.Exp(curveK * Mathf.Min(y, level2));
        float LegWidth(float y) => Mathf.Lerp(legBaseWidth, legTopWidth,
            Math.Clamp(y / level2, 0.0f, 1.0f));
        Vector2 LegCentre(int su, int sv, float y)
        {
            float half = LegWidth(y) * 0.5f;
            float at = Corner(y) - half;
            return centre + obb.U * (su * at) + obb.V * (sv * at);
        }

        // Legs: a tapered square section per stage, its outer corner on the curve.
        b.Begin("legs");
        int legStages = coarse ? 3 : 6;
        for (int su = -1; su <= 1; su += 2)
        {
            for (int sv = -1; sv <= 1; sv += 2)
            {
                for (int stage = 0; stage < legStages; stage++)
                {
                    float y0 = level2 * stage / legStages;
                    float y1 = level2 * (stage + 1) / legStages;
                    b.TaperedBox(LegCentre(su, sv, y0), obb.U, obb.V,
                        LegWidth(y0) * 0.5f, groundMax + y0,
                        LegCentre(su, sv, y1), LegWidth(y1) * 0.5f,
                        groundMax + y1, palette);
                }
            }
        }

        // The large open arch on each face below the first platform: a thin
        // curved prism springing from the leg inner faces to an apex just under
        // the first platform. One per side is enough to read as the Eiffel arch;
        // the space itself stays open to the sky.
        if (!coarse)
        {
            b.Begin("arches");
            float ySpring = 8.0f * scale;
            float span = Corner(ySpring) - LegWidth(ySpring) * 0.5f;
            float faceOffset = Math.Max(platform1Half - 1.0f * scale,
                platform1Half * 0.5f);
            float yApex = level1 - 4.0f * scale;
            for (int face = 0; face < 4; face++)
            {
                Vector2 normal = face < 2 ? obb.U : obb.V;
                if ((face & 1) != 0)
                {
                    normal = -normal;
                }

                b.ArchBand(centre + normal * faceOffset, new Vector2(-normal.Y, normal.X),
                    normal, span, 1.2f * scale, groundMax + ySpring,
                    groundMax + yApex, 2.5f * scale, 8, palette);
            }
        }

        // Platforms at the first, second and third floors: a slab spanning the
        // legs, with a low parapet (near LOD) that reads as the gallery.
        b.Begin("platforms");
        float[] platformHeights = { level1, level2, level3 };
        float[] platformHalves = { platform1Half, platform2Half, platform3Half };
        for (int index = 0; index < platformHeights.Length; index++)
        {
            float y = platformHeights[index];
            float half = platformHalves[index];
            Vector2[] slab = BoxRing(centre, obb.U, obb.V, half, half);
            b.Body(slab, groundMax + y - 1.2f, groundMax + y + 0.4f,
                groundMax + y + 0.5f, palette, cap: false);
            b.Cap(slab, groundMax + y + 0.4f, groundMax + y + 0.5f, palette);
            if (!coarse)
            {
                Vector2[] rail = BoxRing(centre, obb.U, obb.V,
                    half * 0.94f, half * 0.94f);
                for (int i = 0; i < rail.Length; i++)
                {
                    b.Wall(rail[i], rail[(i + 1) % rail.Length],
                        groundMax + y + 0.4f, groundMax + y + 1.6f,
                        0.0f, groundMax + y + 1.7f, palette);
                }
            }
        }

        // Square shaft from just above the second platform to the third: four
        // tapered stages so the continuous narrowing carries on past the merge.
        b.Begin("shaft");
        int shaftStages = coarse ? 2 : 5;
        for (int stage = 0; stage < shaftStages; stage++)
        {
            float y0 = level2 + (level3 - level2) * stage / shaftStages;
            float y1 = level2 + (level3 - level2) * (stage + 1) / shaftStages;
            float half0 = Mathf.Lerp(platform2Half, platform3Half,
                (y0 - level2) / Math.Max(level3 - level2, 0.01f));
            float half1 = Mathf.Lerp(platform2Half, platform3Half,
                (y1 - level2) / Math.Max(level3 - level2, 0.01f));
            b.TaperedBox(centre, obb.U, obb.V, half0, groundMax + y0,
                centre, half1, groundMax + y1, palette);
        }

        // Thin lantern above the third platform to the structure top, then the
        // antenna mast to the apex.
        b.Begin("lantern");
        float lanternHalf = Math.Max(platform3Half * 0.42f, 1.2f * scale);
        b.TaperedBox(centre, obb.U, obb.V, platform3Half, groundMax + level3,
            centre, lanternHalf, groundMax + structure - 4.0f * scale, palette);
        b.Frustum(centre, lanternHalf * Mathf.Sqrt(2.0f), lanternHalf * 0.7f,
            coarse ? 4 : 8, groundMax + structure - 4.0f * scale,
            groundMax + structure, palette, cap: true);
        b.Begin("mast");
        b.Frustum(centre, Math.Max(lanternHalf * 0.55f, 0.7f), 0.35f, 8,
            groundMax + structure, groundMax + mastTop, palette, cap: true);
        if (!coarse)
        {
            // Three short crossbars make the antenna read at 300 m.
            for (int i = 0; i < 3; i++)
            {
                float y = structure + (mastTop - structure) * (0.30f + i * 0.22f);
                float half = Math.Max(lanternHalf * 0.9f, 1.5f) * (1.0f - i * 0.22f);
                b.Beam(centre - obb.V * half, centre + obb.V * half, groundMax + y,
                    groundMax + y, 0.3f, 0.3f, palette);
            }
        }

        return b.Mesh;
    }

    // ------------------------------------------------------------------- works

    /// <summary>
    /// Industrial works (spec 0009 step 13c, reviewed): a grid of separate plots
    /// on the footprint's OBB. Each plot holds one rolling-mill shed, store,
    /// powerhouse or coke battery; a two-by-two block of empty plots is the
    /// steelworks yard with blast furnaces, gas holders and chimneys. Plots stay
    /// within 220 × 60 m with 25–40 m yards between them, and the layout is
    /// hashed from the landmark key, so it is identical on every run.
    /// </summary>
    public static NetMesh Works(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts)
    {
        var b = new Builder(32768, parts);
        Obb obb = FitObb(ring);
        bool steelworks = style == "steelworks";
        bool powerStation = style == "power_station";
        float nominalHeight = Math.Max(height, 8.0f);

        // 1600 × 1000 m SMN site: six columns by nine rows. A 253.3 × 94.4 m
        // pitch and 214–220 × 55–60 m buildings leave 33–40 m yards each way.
        const float marginU = 40.0f, marginV = 75.0f;
        int cols = Math.Clamp((int)Mathf.Round((obb.Length - 2.0f * marginU) / 253.0f),
            2, 8);
        int rows = Math.Clamp((int)Mathf.Round((obb.Width - 2.0f * marginV) / 95.0f),
            2, 10);
        float pitchU = (obb.Length - 2.0f * marginU) / cols;
        float pitchV = (obb.Width - 2.0f * marginV) / rows;
        float halfUsableU = obb.Length * 0.5f - marginU;
        float halfUsableV = obb.Width * 0.5f - marginV;

        // Two-by-two empty block on the canal (low-U) side: the open yard that
        // keeps every tall element clear of the sheds. Putting it at the near
        // edge also keeps the furnaces and chimneys in front of the grid from
        // the standard side review pose, not buried behind two rows of halls.
        // The coke battery and power house take the plots just beyond it.
        int yardC = 0;
        int yardR = Math.Clamp(rows / 2 - 1, 0, Math.Max(rows - 2, 0));
        int cokeC = Math.Min(yardC + 2, cols - 1);
        int cokeR = Math.Clamp(yardR + 1, 0, rows - 1);
        int powerC = Math.Min(yardC + 2, cols - 1);
        int powerR = yardR;

        Vector2 PlotCentre(int c, int r) => obb.Centre
            + obb.U * (-halfUsableU + pitchU * (c + 0.5f))
            + obb.V * (-halfUsableV + pitchV * (r + 0.5f));

        Color brick = new(3f / 15f, palette.G, 0.0f, palette.A);
        Color brickWindows = new(3f / 15f, palette.G, palette.B, palette.A);
        Color brickPilaster = new(3f / 15f, palette.G, 7f / 15f, palette.A);
        Color roof = new(3f / 15f, palette.G, 0.0f, palette.A);
        Color roofDark = new(3f / 15f, 6f / 15f, 0.0f, palette.A);
        Color steel = new(10f / 15f, palette.G, 0.0f, palette.A);
        Color platform = new(6f / 15f, palette.G, 0.0f, palette.A);
        Color glazing = new(10f / 15f, palette.G, 0.0f, palette.A);

        if (powerStation)
        {
            // One great brick hall on the OBB (Battersea, spec 0010 R04). The
            // seeded plot grid is for multi-building works sites; a power
            // station is a single turbine hall with the stacks at its corners.
            b.Begin("hall");
            float halfL = obb.Length * 0.5f, halfW = obb.Width * 0.5f;
            Vector2[] hall = BoxRing(obb.Centre, obb.U, obb.V, halfL, halfW);
            (float hallMin, float hallMax) = SampleGround(hall, obb.Centre, ground);
            float baseY = hallMin - ElementFooting;
            float eave = hallMax + nominalHeight;
            float bodyTop = eave + 0.5f;
            if (coarse)
            {
                b.Body(hall, baseY, eave, bodyTop, brick, cap: false);
            }
            else
            {
                IndustrialShell(b, obb.Centre, obb.U, obb.V, halfL, halfW,
                    baseY, eave, brickWindows, brick, brickPilaster);
            }

            b.Cap(hall, eave, eave - 0.1f, roof);

            if (parameters.ChimneyMeters is float chimneyMeters)
            {
                b.Begin("chimneys");
                int count = Math.Clamp(parameters.Chimneys, 1, 4);
                (float sx, float sy)[] spots =
                {
                    (-0.32f, -0.22f), (0.32f, 0.22f),
                    (0.32f, -0.22f), (-0.32f, 0.22f),
                };
                for (int i = 0; i < count; i++)
                {
                    Vector2 centre = obb.Centre
                        + obb.U * (spots[i].sx * obb.Length)
                        + obb.V * (spots[i].sy * obb.Width);
                    float localGround = ground(centre.X, centre.Y);
                    StackChimney(b, centre, localGround,
                        localGround + Math.Max(chimneyMeters, nominalHeight + 5.0f),
                        coarse, brick, glazing);
                }
            }

            return b.Mesh;
        }

        for (int r = 0; r < rows; r++)
        {
            for (int c = 0; c < cols; c++)
            {
                if (c >= yardC && c < yardC + 2 && r >= yardR && r < yardR + 2)
                {
                    continue;
                }

                bool isCoke = c == cokeC && r == cokeR;
                bool isPower = c == powerC && r == powerR;
                Vector2 centre = PlotCentre(c, r);
                var rng = new SiteRng(parameters.Key
                    ^ ((ulong)(uint)c * 0x9E3779B97F4A7C15UL)
                    ^ ((ulong)(uint)r * 0xD1B54A32D192ED03UL)
                    ^ 0xA5A5A5A5A5A5A5A5UL);
                float gapU = 33.5f + rng.Float() * 5.5f;
                float gapV = 35.0f + rng.Float() * 4.5f;
                float length = Math.Min(220.0f, Math.Max(20.0f, pitchU - gapU));
                float width = Math.Min(60.0f, Math.Max(10.0f, pitchV - gapV));
                Vector2 across = obb.V * (rng.Next() % 2 == 0 ? 1.0f : -1.0f);

                if (isCoke)
                {
                    BuildCokeBattery(b, centre, obb.U, across, coarse, ground,
                        brick, brickWindows, brickPilaster, roof, glazing);
                    continue;
                }

                if (isPower)
                {
                    float powerHeight = steelworks
                        ? 20.0f
                        : Math.Clamp(nominalHeight, 8.0f, 24.0f);
                    BuildPowerHouse(b, centre, obb.U, across, coarse, ground,
                        powerHeight, brick, brickWindows, brickPilaster, roof);
                    continue;
                }

                float roll = rng.Float();
                bool sawtooth = roll < 0.30f;
                bool store = roll >= 0.55f;
                float eaveHeight;
                if (steelworks)
                {
                    eaveHeight = store
                        ? 8.0f + rng.Float() * 2.0f
                        : sawtooth
                            ? 16.0f + rng.Float() * 4.0f
                            : 14.0f + rng.Float() * 4.0f;
                }
                else
                {
                    eaveHeight = nominalHeight;
                }

                float halfLength = length * 0.5f, halfWidth = width * 0.5f;
                Vector2[] plot = BoxRing(centre, obb.U, across, halfLength, halfWidth);
                (float gMin, float gMax) = SampleGround(plot, centre, ground);
                float baseY = gMin - ElementFooting;
                float eave = gMax + eaveHeight;
                float bodyTop = eave + 0.5f;
                string part = store ? "stores" : "sheds";
                Color plotRoof = (rng.Next() & 3UL) == 0UL ? roofDark : roof;
                b.Begin(part);

                if (coarse)
                {
                    b.Body(plot, baseY, eave, bodyTop, brick, cap: false);
                    b.Cap(plot, eave, eave - 0.1f, plotRoof);
                    continue;
                }

                IndustrialShell(b, centre, obb.U, across, halfLength, halfWidth,
                    baseY, eave, brickWindows, brick, brickPilaster);
                b.Begin("roofs");
                float rise = Math.Clamp(width * (store ? 0.045f : 0.07f), 2.0f, 5.0f);
                if (sawtooth)
                {
                    int teeth = Math.Clamp((int)(width / 10.0f), 4, 8);
                    Sawtooth(b, centre, obb.U, across, halfLength, halfWidth, eave,
                        rise, teeth, plotRoof, glazing);
                }
                else
                {
                    b.HippedRoof(centre, obb.U, across, halfLength, halfWidth, eave,
                        rise, plotRoof, hip: false);
                }
            }
        }

        if (!steelworks)
        {
            // A non-steelworks works (Battersea Power Station, spec 0010 R04):
            // `chimney_m` asks for the tall brick stacks the steelworks layout
            // hard-codes, so a power station reads without a special recipe.
            if (parameters.ChimneyMeters is float chimneyMeters)
            {
                b.Begin("chimneys");
                int count = Math.Clamp(parameters.Chimneys, 1, 4);
                (float sx, float sy)[] spots =
                {
                    (-0.32f, -0.22f), (0.32f, 0.22f),
                    (0.32f, -0.22f), (-0.32f, 0.22f),
                };
                for (int i = 0; i < count; i++)
                {
                    Vector2 centre = obb.Centre
                        + obb.U * (spots[i].sx * obb.Length)
                        + obb.V * (spots[i].sy * obb.Width);
                    float localGround = ground(centre.X, centre.Y);
                    StackChimney(b, centre, localGround,
                        localGround + Math.Max(chimneyMeters, nominalHeight + 5.0f),
                        coarse, brick, glazing);
                }
            }

            return b.Mesh;
        }

        if (cols < 2 || rows < 2)
        {
            return b.Mesh;
        }

        // The open yard: vertical elements stand in the middle of the empty
        // two-by-two block, so they dominate the skyline without touching a shed.
        Vector2 yard = PlotCentre(yardC, yardR) + obb.U * (pitchU * 0.5f)
            + obb.V * (pitchV * 0.5f);
        float yardHalfU = pitchU, yardHalfV = pitchV;
        var yardRng = new SiteRng(parameters.Key ^ 0x51ED270B3B0F9A47UL);

        int furnaceCount = 2 + (int)(yardRng.Next() % 2);
        b.Begin("furnaces");
        for (int i = 0; i < furnaceCount; i++)
        {
            float at = (i - (furnaceCount - 1) * 0.5f)
                * (furnaceCount == 3 ? 0.40f : 0.30f) * yardHalfU;
            Vector2 centre = yard + obb.U * at - obb.V * (yardHalfV * 0.10f);
            float furnaceHeight = 35.0f + yardRng.Float() * 4.0f;
            BlastFurnace(b, centre, -obb.V,
                Math.Clamp(6.0f + yardRng.Float(), 6.0f, 7.0f),
                furnaceHeight, coarse, steel, platform, glazing, ground);
        }

        int holderCount = 1 + (int)(yardRng.Next() % 2);
        b.Begin("gasometers");
        for (int i = 0; i < holderCount; i++)
        {
            float at = (holderCount == 2 ? (i == 0 ? -0.72f : 0.72f) : 0.72f)
                * yardHalfU;
            Vector2 centre = yard + obb.U * at + obb.V * (yardHalfV * 0.45f);
            float radius = 15.0f + yardRng.Float() * 4.0f;
            GasHolder(b, centre, radius, 30.0f, coarse, platform, steel, ground);
        }

        // Exactly two tall brick chimneys for the steelworks (spec 0009 13c).
        b.Begin("chimneys");
        for (int i = 0; i < 2; i++)
        {
            float at = (i == 0 ? -0.55f : 0.55f) * yardHalfU;
            Vector2 centre = yard + obb.U * at - obb.V * (yardHalfV * 0.55f);
            float localGround = ground(centre.X, centre.Y);
            StackChimney(b, centre, localGround, localGround + 52.0f + i * 5.0f,
                coarse, brick, glazing);
        }

        return b.Mesh;
    }

    /// <summary>
    /// Brick shell of one works building: industrial windows on the lower half
    /// of short end walls, plain upper walls, and the style-7 pilaster rhythm
    /// every 8 m (drawn from the facade UV) on walls 120 m or longer.
    /// </summary>
    private static void IndustrialShell(Builder b, Vector2 centre, Vector2 u,
        Vector2 v, float halfU, float halfV, float baseY, float eave,
        Color windowWall, Color plainWall, Color pilasterWall)
    {
        float bodyTop = eave + 0.5f;
        float mid = baseY + (eave - baseY) * 0.5f;
        Vector2[] ring = BoxRing(centre, u, v, halfU, halfV);
        for (int i = 0; i < ring.Length; i++)
        {
            Vector2 a = ring[i], c = ring[(i + 1) % ring.Length];
            float length = a.DistanceTo(c);
            if (length < 1e-3f)
            {
                continue;
            }

            bool longWall = length >= 120.0f;
            b.Wall(a, c, baseY, mid, 0.0f, bodyTop,
                longWall ? pilasterWall : windowWall);
            b.Wall(a, c, mid, eave, 0.0f, bodyTop,
                longWall ? pilasterWall : plainWall);
        }
    }

    private static void BuildPowerHouse(Builder b, Vector2 centre, Vector2 u,
        Vector2 v, bool coarse, GroundHeight ground, float eaveHeight,
        Color brick, Color windowWall, Color pilasterWall, Color roof)
    {
        b.Begin("power");
        float halfLength = 40.0f, halfWidth = 22.5f;
        Vector2[] ring = BoxRing(centre, u, v, halfLength, halfWidth);
        (float gMin, float gMax) = SampleGround(ring, centre, ground);
        float baseY = gMin - ElementFooting;
        float eave = gMax + eaveHeight;
        float bodyTop = eave + 0.5f;
        if (coarse)
        {
            b.Body(ring, baseY, eave, bodyTop, brick, cap: false);
        }
        else
        {
            IndustrialShell(b, centre, u, v, halfLength, halfWidth, baseY, eave,
                windowWall, brick, pilasterWall);
        }

        b.Cap(ring, eave, eave - 0.1f, roof);
    }

    private static void BuildCokeBattery(Builder b, Vector2 centre, Vector2 u,
        Vector2 v, bool coarse, GroundHeight ground, Color brick,
        Color windowWall, Color pilasterWall, Color roof, Color glazing)
    {
        b.Begin("coke");
        float halfLength = 60.0f, halfWidth = 7.5f;
        Vector2[] ring = BoxRing(centre, u, v, halfLength, halfWidth);
        (float gMin, float gMax) = SampleGround(ring, centre, ground);
        float baseY = gMin - ElementFooting;
        float eave = gMax + (coarse ? 9.0f : 10.0f);
        float bodyTop = eave + 0.5f;
        if (coarse)
        {
            b.Body(ring, baseY, eave, bodyTop, brick, cap: false);
        }
        else
        {
            IndustrialShell(b, centre, u, v, halfLength, halfWidth, baseY, eave,
                windowWall, brick, pilasterWall);
        }

        b.Cap(ring, eave, eave - 0.1f, roof);

        // The row of short stacks stays in both LODs: it is part of the site
        // silhouette, not facade detail.
        int stacks = 10;
        int sides = coarse ? 8 : 12;
        for (int i = 0; i < stacks; i++)
        {
            float at = -52.0f + 104.0f * i / (stacks - 1.0f);
            Vector2 stack = centre + u * at;
            b.Frustum(stack, 1.35f, 1.0f, sides, eave, eave + 7.0f, brick);
            if (coarse)
            {
                b.Cap(Circle(stack, 1.0f, sides), eave + 7.0f, eave + 7.1f,
                    glazing);
            }
            else
            {
                b.Frustum(stack, 1.15f, 1.15f, sides, eave + 7.0f, eave + 7.6f,
                    glazing, cap: true);
            }
        }
    }

    /// <summary>
    /// Blast furnace: tapered brick/steel body, a wider working platform near the
    /// top and a short stack, with a slanted charging bridge from the yard floor.
    /// </summary>
    private static void BlastFurnace(Builder b, Vector2 centre, Vector2 outward,
        float radius, float height, bool coarse, Color body, Color platform,
        Color bridge, GroundHeight ground)
    {
        int sides = coarse ? 8 : 16;
        float localGround = ground(centre.X, centre.Y);
        float baseY = localGround - ElementFooting;
        float top = localGround + Math.Max(height, 30.0f);
        float bodyTop = localGround + height * 0.80f;
        float platformTop = localGround + height * 0.88f;

        b.Frustum(centre, radius * 1.25f, radius * 1.15f, sides, baseY,
            localGround + 2.5f, platform);
        b.Frustum(centre, radius, radius * 0.72f, sides, localGround + 2.5f,
            bodyTop, body);
        b.Frustum(centre, radius * 1.15f, radius * 1.15f, sides, bodyTop,
            platformTop, platform, cap: true);
        b.Frustum(centre, radius * 0.42f, radius * 0.32f, sides, platformTop,
            top, body, cap: true);

        if (!coarse)
        {
            // Working-platform railing around the stack.
            b.Frustum(centre, radius * 1.25f, radius * 1.25f, sides, platformTop,
                platformTop + 1.2f, platform);
        }

        Vector2 foot = centre + outward * (radius + 24.0f);
        float footGround = ground(foot.X, foot.Y);
        b.Beam(foot, centre + outward * (radius * 0.9f), footGround + 1.0f,
            localGround + height * 0.76f, 1.5f, 1.1f, bridge);
    }

    /// <summary>Gas holder: wide cylinder with a shallow domed cap.</summary>
    private static void GasHolder(Builder b, Vector2 centre, float radius,
        float height, bool coarse, Color body, Color band, GroundHeight ground)
    {
        int sides = coarse ? 8 : 20;
        float localGround = ground(centre.X, centre.Y);
        float baseY = localGround - ElementFooting;
        float top = localGround + Math.Max(height, 12.0f);
        b.Frustum(centre, radius * 1.04f, radius * 1.04f, sides, baseY,
            localGround + 2.5f, band);
        b.Frustum(centre, radius, radius * 0.96f, sides, localGround + 2.5f,
            top - 2.0f, body);
        b.Frustum(centre, radius * 0.96f, radius * 0.55f, sides, top - 2.0f,
            top, band, cap: true);
    }

    private static void StackChimney(Builder b, Vector2 centre, float localGround,
        float top, bool coarse, Color brick, Color glazing)
    {
        int sides = coarse ? 8 : 12;
        b.Frustum(centre, 3.6f, 2.0f, sides, localGround - ElementFooting,
            top - 3.0f, brick);
        b.Frustum(centre, 2.2f, 2.0f, sides, top - 3.0f, top, glazing);
        b.Frustum(centre, 2.6f, 2.6f, sides, top - 1.8f, top + 0.6f, brick,
            cap: true);
        b.Cap(Circle(centre, 2.0f, sides), top + 0.6f, top + 1.1f, glazing);
    }

    /// <summary>
    /// Small deterministic integer PRNG (SplitMix64). The works layout must be
    /// identical on every run and on every platform, so it never uses
    /// <see cref="System.Random"/> or runtime clocks.
    /// </summary>
    private struct SiteRng
    {
        private ulong _state;

        public SiteRng(ulong seed)
        {
            _state = seed | 1UL;
        }

        public ulong Next()
        {
            _state += 0x9E3779B97F4A7C15UL;
            ulong z = _state;
            z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
            z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
            return z ^ (z >> 31);
        }

        public float Float() => (Next() >> 40) * (1.0f / 16777216.0f);
    }

    /// <summary>Sawtooth roof: repeated slopes rising across the hall's width.</summary>
    private static void Sawtooth(Builder b, Vector2 centre, Vector2 u, Vector2 v,
        float halfU, float halfV, float eave, float rise, int teeth, Color roof,
        Color glazing)
    {
        teeth = Math.Max(teeth, 2);
        float tooth = 2.0f * halfV / teeth;
        float top = eave + rise;
        float length = halfU * 2.0f;
        for (int i = 0; i < teeth; i++)
        {
            float v0 = -halfV + tooth * i, v1 = v0 + tooth;
            Vector2 a = centre - u * halfU + v * v0;
            Vector2 c = centre + u * halfU + v * v0;
            Vector2 d = centre + u * halfU + v * v1;
            Vector2 e = centre - u * halfU + v * v1;
            // Sloping roof plane (painted as roof: above the eave).
            b.Quad(P(a, eave), P(c, eave), P(d, top), P(e, top),
                new Vector2(0.0f, eave), new Vector2(length, eave),
                new Vector2(length, top), new Vector2(0.0f, top), eave, roof);
            // Vertical north-light glazing at the ridge.
            b.Quad(P(d, top), P(e, top), P(e, eave), P(d, eave),
                new Vector2(0.0f, top), new Vector2(length, top),
                new Vector2(length, eave), new Vector2(0.0f, eave), top + 0.5f,
                glazing);
        }
    }

    // ---------------------------------------------------------- bridge bascule

    /// <summary>
    /// Bascule bridge (spec 0009 step 13c): deck between the abutment heights,
    /// steel side girders and parapet railings, two lowered lifting leaves, the
    /// raised counterweight frame at the west bank (Pegasus: 6–8 m triangular
    /// girders), an operator cabin and masonry piers. The road surface goes to
    /// <paramref name="road"/> so the streamer renders it with the network
    /// shader; everything else is structure-shader geometry.
    /// </summary>
    public static NetMesh Bascule(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts, NetMesh? road)
    {
        var b = new Builder(4096, parts);
        Obb obb = FitObb(ring);
        Vector2 u = obb.U, v = obb.V;
        float halfLength = obb.Length * 0.5f;
        float halfWidth = obb.Width * 0.5f;
        // West is the end with the lower east coordinate (Bénouville side).
        float westSign = u.X >= 0.0f ? -1.0f : 1.0f;
        Vector2 westEnd = obb.Centre + u * (westSign * halfLength);
        Vector2 eastEnd = obb.Centre - u * (westSign * halfLength);
        Vector2 dir = Normalize(eastEnd - westEnd);
        Vector2 across = new(-dir.Y, dir.X);
        float along = obb.Length;
        const float roadLift = 0.55f;
        float deckWest = ground(westEnd.X, westEnd.Y) + roadLift;
        float deckEast = ground(eastEnd.X, eastEnd.Y) + roadLift;

        // Hump the deck if the coarse terrain pokes through (as AddBridge does)
        // instead of lifting the abutments.
        float raise = 0.0f;
        const int checks = 8;
        for (int i = 0; i <= checks; i++)
        {
            float t = i / (float)checks;
            Vector2 point = westEnd.Lerp(eastEnd, t);
            raise = Math.Max(raise,
                ground(point.X, point.Y) + 1.0f - Mathf.Lerp(deckWest, deckEast, t));
        }

        raise = Math.Max(raise, 0.0f);
        float DeckAt(float t) => Mathf.Lerp(deckWest, deckEast, t)
            + raise * Mathf.Sin(Mathf.Pi * t);

        Color steel = new(10f / 15f, palette.G, 0.0f, palette.A);
        Color masonry = new(0f / 15f, palette.G, 0.0f, palette.A);
        Vector2 PointAt(float s) => westEnd + dir * s;
        float Fraction(float s) => s / Math.Max(along, 0.01f);

        // Deck: road surface on top, steel box sides and soffit below.
        b.Begin("deck");
        int steps = coarse ? 6 : Math.Clamp((int)(along / 4.0f), 8, 40);
        double deckUv = 0.0;
        for (int i = 0; i < steps; i++)
        {
            float t0 = i / (float)steps, t1 = (i + 1) / (float)steps;
            Vector2 p0 = westEnd.Lerp(eastEnd, t0), p1 = westEnd.Lerp(eastEnd, t1);
            float y0 = DeckAt(t0), y1 = DeckAt(t1);
            Vector2 l0 = p0 + across * halfWidth, r0 = p0 - across * halfWidth;
            Vector2 l1 = p1 + across * halfWidth, r1 = p1 - across * halfWidth;
            double next = deckUv + along / steps;
            if (road != null)
            {
                road.Quad(P(l0, y0), P(r0, y0), P(r1, y1), P(l1, y1),
                    new Vector2(-halfWidth, (float)deckUv),
                    new Vector2(halfWidth, (float)deckUv),
                    new Vector2(halfWidth, (float)next),
                    new Vector2(-halfWidth, (float)next),
                    StructureNetwork.KindColour(StructureCell.LineKind.Primary),
                    halfWidth);
            }

            float u0 = (float)deckUv, u1 = (float)next;
            deckUv = next;
            const float depth = 1.3f;
            b.Quad(P(l0, y0), P(l1, y1), P(l1, y1 - depth), P(l0, y0 - depth),
                new Vector2(u0, y0), new Vector2(u1, y1),
                new Vector2(u1, y1 - depth), new Vector2(u0, y0 - depth),
                y0 + 0.5f, steel);
            b.Quad(P(r0, y0), P(r1, y1), P(r1, y1 - depth), P(r0, y0 - depth),
                new Vector2(u0, y0), new Vector2(u1, y1),
                new Vector2(u1, y1 - depth), new Vector2(u0, y0 - depth),
                y0 + 0.5f, steel);
            b.Quad(P(l0, y0 - depth), P(r0, y0 - depth), P(r1, y1 - depth),
                P(l1, y1 - depth), Vector2.Zero, Vector2.Zero, Vector2.Zero,
                Vector2.Zero, y0 + 0.5f, steel);
        }

        // Lowered leaf girders along both edges (the deck is closed).
        b.Begin("girders");
        float lowDeck = Math.Min(DeckAt(0.0f), DeckAt(1.0f));
        for (int side = -1; side <= 1; side += 2)
        {
            Vector2 centre = obb.Centre + across * (side * (halfWidth - 0.25f));
            b.Body(BoxRing(centre, dir, across, halfLength, 0.3f),
                lowDeck - 1.7f, lowDeck - 0.05f, lowDeck + 0.5f, steel,
                cap: false);
        }

        // Parapet railings: posts and a top rail following the deck.
        b.Begin("parapets");
        float postSpacing = coarse ? 12.0f : 4.0f;
        for (int side = -1; side <= 1; side += 2)
        {
            float offset = side * (halfWidth - 0.2f);
            int posts = Math.Max(2, (int)(along / postSpacing));
            for (int i = 0; i <= posts; i++)
            {
                float s = along * i / posts;
                Vector2 point = PointAt(s) + across * offset;
                float y = DeckAt(Fraction(s));
                b.Body(BoxRing(point, dir, across, 0.07f, 0.07f), y + 0.1f,
                    y + 1.15f, y + 1.7f, steel, cap: false);
            }

            int railSteps = coarse ? 3 : 8;
            for (int i = 0; i < railSteps; i++)
            {
                float s0 = along * i / railSteps, s1 = along * (i + 1) / railSteps;
                Vector2 a = PointAt(s0) + across * offset;
                Vector2 c = PointAt(s1) + across * offset;
                b.Beam(a, c, DeckAt(Fraction(s0)) + 1.1f,
                    DeckAt(Fraction(s1)) + 1.1f, 0.09f, 0.09f, steel);
            }
        }

        // Raised counterweight frame at the west bank: heel, peak (6–8 m above
        // the deck) and toe on both sides, web members and counterweight boxes.
        // A `tower_bridge` landmark (Tower Bridge, spec 0010 R04) has its lifting
        // machinery inside two masonry towers instead, so the frame is skipped.
        if (style != "tower_bridge")
        {
            b.Begin("frame");
        float frameRise = Math.Clamp(height + 3.0f, 6.0f, 8.0f);
        float peakAt = along * 0.18f, toeAt = along * 0.55f;
        for (int side = -1; side <= 1; side += 2)
        {
            float offset = side * (halfWidth + 0.05f);
            Vector2 heel = PointAt(1.5f) + across * offset;
            Vector2 peak = PointAt(peakAt) + across * offset;
            Vector2 toe = PointAt(toeAt) + across * offset;
            float heelY = DeckAt(Fraction(1.5f)) + 0.25f;
            float peakY = DeckAt(Fraction(peakAt)) + frameRise;
            float toeY = DeckAt(Fraction(toeAt)) + 0.25f;
            b.Beam(heel, peak, heelY, peakY, 0.32f, 0.5f, steel);
            b.Beam(peak, toe, peakY, toeY, 0.32f, 0.5f, steel);

            int webs = coarse ? 3 : 6;
            for (int i = 1; i <= webs; i++)
            {
                float s = 1.5f + (toeAt - 1.5f) * i / (webs + 1.0f);
                float chord = s <= peakAt
                    ? Mathf.Lerp(heelY, peakY, (s - 1.5f) / Math.Max(peakAt - 1.5f, 0.1f))
                    : Mathf.Lerp(peakY, toeY, (s - peakAt) / Math.Max(toeAt - peakAt, 0.1f));
                Vector2 at = PointAt(s) + across * offset;
                float deckY = DeckAt(Fraction(s)) + 0.2f;
                b.Body(BoxRing(at, dir, across, 0.18f, 0.18f), deckY, chord,
                    chord + 0.5f, steel, cap: false);
            }

            // Counterweight box beside the heel.
            Vector2 weight = PointAt(1.2f) + across * (offset + side * 1.2f);
            float weightY = DeckAt(Fraction(1.2f));
            b.Body(BoxRing(weight, dir, across, 1.2f, 1.4f), weightY - 2.6f,
                weightY + 1.4f, weightY + 1.9f, steel, cap: false);
        }

        // Operator cabin on the west bank beside the frame.
        b.Begin("cabin");
        Vector2 cabin = PointAt(along * 0.10f) + across * (halfWidth + 3.0f);
        float cabinGround = ground(cabin.X, cabin.Y);
        float cabinBase = Math.Min(cabinGround - ElementFooting,
            DeckAt(Fraction(along * 0.10f)) - 1.0f);
        float cabinTop = Math.Max(cabinGround, deckWest) + 3.2f;
        Vector2[] cabinRing = BoxRing(cabin, dir, across, 2.2f, 1.9f);
        b.Body(cabinRing, cabinBase, cabinTop, cabinTop + 0.5f, palette,
            cap: false);
        b.HippedRoof(cabin, dir, across, 2.5f, 2.2f, cabinTop, 1.1f, palette,
            hip: true);
        }

        // Two masonry towers and the high-level walkways (Tower Bridge, spec
        // 0010 R04). `height` is the tower apex; the deck stays at its ground
        // line. The towers sit either side of the central bascule span, and a
        // pair of box walkways links them above the deck.
        if (style == "tower_bridge")
        {
            b.Begin("towers");
            float apex = Math.Max(height, 24.0f);
            float shaftTop = apex * 0.82f;
            float towerSide = Math.Clamp(halfWidth * 1.15f, 9.0f, 18.0f);
            float separation = Math.Min(30.0f, along * 0.22f);
            float walkY = ground(obb.Centre.X, obb.Centre.Y) + apex * 0.86f;
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2 centre = obb.Centre + dir * (side * separation);
                float localGround = ground(centre.X, centre.Y);
                Vector2[] tower = BoxRing(centre, dir, across,
                    towerSide * 0.5f, towerSide * 0.5f);
                b.Body(tower, localGround - ElementFooting,
                    localGround + shaftTop, localGround + shaftTop + 0.5f,
                    palette, cap: false);
                // Cornice and a low pyramidal cap: the Gothic crown reads at
                // range without a separate pinnacle model.
                Vector2[] cornice = BoxRing(centre, dir, across,
                    towerSide * 0.55f, towerSide * 0.55f);
                b.Body(cornice, localGround + shaftTop - 2.0f,
                    localGround + shaftTop, localGround + shaftTop + 0.5f,
                    palette, cap: true);
                b.ConeRoof(centre, towerSide * 0.58f,
                    localGround + shaftTop, Math.Max(apex - shaftTop, 3.0f),
                    4, palette);
            }

            b.Begin("walkways");
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2 a = obb.Centre - dir * separation
                    + across * (side * (halfWidth - 1.2f));
                Vector2 c = obb.Centre + dir * separation
                    + across * (side * (halfWidth - 1.2f));
                b.Beam(a, c, walkY, walkY, 2.4f, 1.8f, steel);
            }
        }

        // Masonry piers at both banks down to their local ground.
        b.Begin("piers");
        for (int end = 0; end <= 1; end++)
        {
            Vector2 at = end == 0 ? westEnd : eastEnd;
            float localGround = ground(at.X, at.Y);
            float deckY = end == 0 ? DeckAt(0.0f) : DeckAt(1.0f);
            Vector2[] pier = BoxRing(at, dir, across, 2.6f, halfWidth + 0.7f);
            b.Body(pier, localGround - 2.0f, deckY - 1.3f, deckY + 0.5f,
                masonry, cap: false);
        }

        return b.Mesh;
    }

    // ----------------------------------------------------------- bridge arch

    /// <summary>
    /// Steel arch bridge (spec 0010 R07 follow-up): deck at the abutment
    /// heights, two arch ribs and either hangers from the arch to the deck
    /// (<c>style = "through"</c>, Remagen) or a carrying arch below it with
    /// spandrel columns (<c>style = "deck"</c>, Müngsten). <c>height_m</c> is
    /// the arch apex above the deck for a through arch and the deck height above
    /// the arch springing for a deck arch. <c>spans</c> divides the arch into
    /// equal spans; <c>towers_m</c> adds a pair of masonry bridgehead towers at
    /// each end. The road surface goes to <paramref name="road"/> so the
    /// streamer draws it with the network shader.
    /// </summary>
    public static NetMesh ArchBridge(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts, NetMesh? road)
    {
        var b = new Builder(coarse ? 1024 : 4096, parts);
        Obb obb = FitObb(ring);
        Vector2 u = obb.U, v = obb.V;
        float halfLength = obb.Length * 0.5f;
        float halfWidth = obb.Width * 0.5f;
        float westSign = u.X >= 0.0f ? -1.0f : 1.0f;
        Vector2 westEnd = obb.Centre + u * (westSign * halfLength);
        Vector2 eastEnd = obb.Centre - u * (westSign * halfLength);
        Vector2 dir = Normalize(eastEnd - westEnd);
        Vector2 across = new(-dir.Y, dir.X);
        float along = obb.Length;
        const float roadLift = 0.55f;
        float deckWest = ground(westEnd.X, westEnd.Y) + roadLift;
        float deckEast = ground(eastEnd.X, eastEnd.Y) + roadLift;

        float raise = 0.0f;
        const int checks = 8;
        for (int i = 0; i <= checks; i++)
        {
            float t = i / (float)checks;
            Vector2 point = westEnd.Lerp(eastEnd, t);
            raise = Math.Max(raise, ground(point.X, point.Y) + 1.0f
                - Mathf.Lerp(deckWest, deckEast, t));
        }

        raise = Math.Max(raise, 0.0f);
        float DeckAt(float t) => Mathf.Lerp(deckWest, deckEast, t)
            + raise * Mathf.Sin(Mathf.Pi * t);
        Vector2 PointAt(float s) => westEnd + dir * s;

        Color steel = new(10f / 15f, palette.G, 0.0f, palette.A);
        Color masonry = new(0f / 15f, palette.G, 0.0f, palette.A);
        const float deckDepth = 1.25f;

        // Deck: road surface on top, steel sides and soffit below (as Bascule).
        b.Begin("deck");
        int steps = coarse ? 1 : 8;
        double deckUv = 0.0;
        for (int i = 0; i < steps; i++)
        {
            float t0 = i / (float)steps, t1 = (i + 1) / (float)steps;
            Vector2 p0 = westEnd.Lerp(eastEnd, t0), p1 = westEnd.Lerp(eastEnd, t1);
            float y0 = DeckAt(t0), y1 = DeckAt(t1);
            Vector2 l0 = p0 + across * halfWidth, r0 = p0 - across * halfWidth;
            Vector2 l1 = p1 + across * halfWidth, r1 = p1 - across * halfWidth;
            float next = (float)(deckUv + along / steps);
            if (road != null)
            {
                road.Quad(P(l0, y0), P(r0, y0), P(r1, y1), P(l1, y1),
                    new Vector2(-halfWidth, (float)deckUv),
                    new Vector2(halfWidth, (float)deckUv),
                    new Vector2(halfWidth, next), new Vector2(-halfWidth, next),
                    StructureNetwork.KindColour(StructureCell.LineKind.Primary),
                    halfWidth);
            }
            else
            {
                b.Quad(P(l0, y0), P(r0, y0), P(r1, y1), P(l1, y1),
                    new Vector2(0.0f, (float)deckUv), new Vector2(halfWidth * 2.0f,
                        (float)deckUv), new Vector2(halfWidth * 2.0f, next),
                    new Vector2(0.0f, next), y0 + 0.5f, steel);
            }

            float u0 = (float)deckUv;
            deckUv = next;
            b.Quad(P(l0, y0), P(l1, y1), P(l1, y1 - deckDepth), P(l0, y0 - deckDepth),
                new Vector2(u0, y0), new Vector2(next, y1),
                new Vector2(next, y1 - deckDepth), new Vector2(u0, y0 - deckDepth),
                y0 + 0.5f, steel);
            b.Quad(P(r0, y0), P(r1, y1), P(r1, y1 - deckDepth), P(r0, y0 - deckDepth),
                new Vector2(u0, y0), new Vector2(next, y1),
                new Vector2(next, y1 - deckDepth), new Vector2(u0, y0 - deckDepth),
                y0 + 0.5f, steel);
            b.Quad(P(l0, y0 - deckDepth), P(r0, y0 - deckDepth),
                P(r1, y1 - deckDepth), P(l1, y1 - deckDepth), Vector2.Zero,
                Vector2.Zero, Vector2.Zero, Vector2.Zero, y0 + 0.5f, steel);
        }

        // Arch ribs. `through` springs from deck level at each span end and rises
        // `height` above the deck; `deck` springs `height` below the deck at the
        // span ends (clamped to the ground) and carries the deck at the crown.
        bool through = style != "deck";
        int spans = Math.Max(parameters.Spans, 1);
        float ribInset = Math.Max(halfWidth - 0.55f, halfWidth * 0.5f);
        float ribHalf = coarse ? 0.6f : 0.9f;
        int totalSteps = coarse ? 4 : Math.Clamp(spans * 4, 8, 12);

        // Deck-arch springing: `height_m` below the deck (the depth of the valley
        // it clears), clamped to the valley floor so the arch is not buried by a
        // smoothed DEM (the Müngsten gorge is narrower than the 30 m height set).
        float valleyFloor = float.MaxValue;
        for (int i = 0; i <= 20; i++)
        {
            Vector2 point = PointAt(along * i / 20.0f);
            valleyFloor = Math.Min(valleyFloor, ground(point.X, point.Y));
        }

        float springY = Math.Max(DeckAt(0.5f) - height, valleyFloor - 2.0f);

        float ArchY(int span, float u)
        {
            float inset = !through && spans == 1 ? 0.32f : 0.0f;
            float s0 = (span + inset) / spans;
            float s1 = (span + 1.0f - inset) / spans;
            float s = Mathf.Lerp(s0, s1, u);
            if (through)
            {
                return DeckAt(s) + height * Mathf.Sin(Mathf.Pi * u);
            }

            float crown = DeckAt((s0 + s1) * 0.5f) - deckDepth - 0.2f;
            float spring = Math.Min(springY, crown - 2.0f);
            return spring + (crown - spring) * Mathf.Sin(Mathf.Pi * u);
        }

        b.Begin("ribs");
        for (int span = 0; span < spans; span++)
        {
            int count = Math.Max(1, totalSteps / spans + (span < totalSteps % spans ? 1 : 0));
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2 offset = across * (side * ribInset);
                float previousY = ArchY(span, 0.0f);
                Vector2 previous = PointAt((span / (float)spans) * along) + offset;
                for (int k = 1; k <= count; k++)
                {
                    float uAt = k / (float)count;
                    float inset = !through && spans == 1 ? 0.32f : 0.0f;
                    float s = (span + inset + (1.0f - 2.0f * inset) * uAt) / spans;
                    Vector2 point = PointAt(s * along) + offset;
                    float y = ArchY(span, uAt);
                    b.TaperedBox(previous, dir, across, ribHalf, previousY, point,
                        ribHalf, y, steel);
                    previous = point;
                    previousY = y;
                }
            }
        }

        if (!coarse && through)
        {
            // Hangers from the arch down to the deck and crown portal bracing.
            b.Begin("hangers");
            for (int span = 0; span < spans; span++)
            {
                for (int h = 1; h <= 3; h++)
                {
                    float uAt = h / 4.0f;
                    float s = (span + uAt) / spans;
                    float deckY = DeckAt(s);
                    float ribY = ArchY(span, uAt);
                    for (int side = -1; side <= 1; side += 2)
                    {
                        Vector2 point = PointAt(s * along) + across * (side * ribInset);
                        b.TaperedBox(point, dir, across, 0.12f, deckY, point, 0.12f,
                            ribY, steel);
                    }
                }
            }

            b.Begin("bracing");
            for (int span = 0; span < spans; span++)
            {
                for (int h = 0; h < 2; h++)
                {
                    float uAt = h == 0 ? 0.5f : 0.24f;
                    float s = (span + uAt) / spans;
                    float y = ArchY(span, uAt);
                    Vector2 a = PointAt(s * along) + across * ribInset;
                    Vector2 c = PointAt(s * along) - across * ribInset;
                    b.TaperedBox(a, dir, across, 0.22f, y, c, 0.22f, y, steel);
                }
            }
        }
        else if (!coarse)
        {
            // Deck arch: spandrel columns from the rib up to the deck.
            b.Begin("spandrels");
            for (int span = 0; span < spans; span++)
            {
                for (int h = 1; h <= 3; h++)
                {
                    float uAt = h / 4.0f;
                    float inset = spans == 1 ? 0.32f : 0.0f;
                    float s = (span + inset + (1.0f - 2.0f * inset) * uAt) / spans;
                    float deckY = DeckAt(s) - deckDepth;
                    float ribY = ArchY(span, uAt);
                    for (int side = -1; side <= 1; side += 2)
                    {
                        Vector2 point = PointAt(s * along) + across * (side * ribInset);
                        b.TaperedBox(point, dir, across, 0.3f, ribY, point, 0.3f,
                            deckY, steel);
                    }
                }
            }
        }

        // Masonry bridgehead towers at both ends (Remagen's 2 × 2 towers).
        if (parameters.TowerMeters is float towerMeters)
        {
            b.Begin("towers");
            float side = Mathf.Clamp(8.0f + halfWidth * 0.4f, 8.0f, 16.0f);
            for (int end = 0; end <= 1; end++)
            {
                Vector2 endPoint = end == 0 ? westEnd : eastEnd;
                float deckY = end == 0 ? DeckAt(0.0f) : DeckAt(1.0f);
                for (int towerSide = -1; towerSide <= 1; towerSide += 2)
                {
                    Vector2 centre = endPoint
                        + across * (towerSide * (halfWidth + side * 0.5f))
                        + dir * ((end == 0 ? 1.0f : -1.0f) * side * 0.5f);
                    float localGround = ground(centre.X, centre.Y);
                    float top = deckY + towerMeters;
                    b.Body(BoxRing(centre, dir, across, side * 0.5f, side * 0.5f),
                        localGround - ElementFooting, top, top + 0.5f, masonry,
                        cap: !coarse);
                    if (!coarse)
                    {
                        b.Body(BoxRing(centre, dir, across, side * 0.55f,
                            side * 0.55f), top - 1.5f, top, top + 0.5f, masonry,
                            cap: false);
                    }
                }
            }
        }

        // Masonry abutments at both banks (near LOD only: the far LOD stays under
        // 120 triangles and the towers/deck already meet the banks there).
        if (!coarse)
        {
            b.Begin("piers");
            for (int end = 0; end <= 1; end++)
            {
                Vector2 at = end == 0 ? westEnd : eastEnd;
                float localGround = ground(at.X, at.Y);
                float deckY = end == 0 ? DeckAt(0.0f) : DeckAt(1.0f);
                b.Body(BoxRing(at, dir, across, 2.6f, halfWidth + 0.7f),
                    localGround - 2.0f, deckY - deckDepth, deckY + 0.5f, masonry,
                    cap: false);
            }
        }

        return b.Mesh;
    }

    // --------------------------------------------------------------------- dam

    /// <summary>
    /// Dam (spec 0009 step 14): gravity or arch wall along the crest footprint,
    /// crest road and parapets, a spillway notch with a stepped chute and a valve
    /// house. The plan (segment bases, common crest level, upstream side) comes
    /// from <see cref="DamGeometry"/>, which the obstacle hulls share.
    /// </summary>
    public static NetMesh Dam(IReadOnlyList<Vector2> ring, float height, string style,
        in Params parameters, Color palette, bool coarse, GroundHeight ground,
        Dictionary<string, int> parts)
    {
        var b = new Builder(coarse ? 2048 : 16384, parts);
        var ringEastNorth = new double[ring.Count * 2];
        for (int i = 0; i < ring.Count; i++)
        {
            ringEastNorth[i * 2] = ring[i].X;
            ringEastNorth[i * 2 + 1] = ring[i].Y;
        }

        DamGeometry.Plan plan = DamGeometry.Compute(ringEastNorth,
            (east, north) => ground((float)east, (float)north), height,
            style == "arch", parameters.UpstreamDegrees);
        if (plan.Segments.Count == 0)
        {
            return b.Mesh;
        }

        // Wall prisms only for the far LOD; every detail below is near-only.
        Color road = new(6f / 15f, palette.G, 0f, palette.A);
        b.Begin("wall");
        foreach (DamGeometry.Segment segment in plan.Segments)
        {
            var a = new Vector2((float)segment.StartEast, (float)segment.StartNorth);
            var c = new Vector2((float)segment.EndEast, (float)segment.EndNorth);
            var up = new Vector2((float)segment.UpstreamEast, (float)segment.UpstreamNorth);
            float crestHalf = (float)segment.CrestHalfWidth;
            float baseHalf = (float)segment.BaseHalfWidth;
            float baseY = (float)segment.BaseY;
            float topY = (float)segment.TopY;
            float bodyTop = topY + 0.5f;
            float along = a.DistanceTo(c);
            Vector2 aUp = a + up * crestHalf;
            Vector2 aTop = a - up * crestHalf;
            Vector2 aBase = a - up * baseHalf;
            Vector2 cUp = c + up * crestHalf;
            Vector2 cTop = c - up * crestHalf;
            Vector2 cBase = c - up * baseHalf;

            // Upstream face is vertical; the downstream face carries the batter
            // (or is vertical for the arch, whose thickness is in the section).
            b.Wall(aUp, cUp, baseY, topY, 0.0f, bodyTop, palette);
            b.Quad(P(aTop, topY), P(cTop, topY), P(cBase, baseY), P(aBase, baseY),
                new Vector2(0.0f, topY), new Vector2(along, topY),
                new Vector2(along, baseY), new Vector2(0.0f, baseY), bodyTop, palette);
            b.Quad(P(aTop, topY), P(cTop, topY), P(cUp, topY), P(aUp, topY),
                new Vector2(0.0f, topY), new Vector2(along, topY),
                new Vector2(along, topY), new Vector2(0.0f, topY), bodyTop, palette);
            b.Quad(P(aUp, baseY), P(aBase, baseY), P(aTop, topY), P(aUp, topY),
                new Vector2(0.0f, baseY), new Vector2(baseHalf * 2.0f, baseY),
                new Vector2(crestHalf * 2.0f, topY), new Vector2(0.0f, topY),
                bodyTop, palette);
            b.Quad(P(cUp, baseY), P(cBase, baseY), P(cTop, topY), P(cUp, topY),
                new Vector2(0.0f, baseY), new Vector2(baseHalf * 2.0f, baseY),
                new Vector2(crestHalf * 2.0f, topY), new Vector2(0.0f, topY),
                bodyTop, palette);
        }

        if (!coarse)
        {
            b.Begin("crest");
            foreach (DamGeometry.Segment segment in plan.Segments)
            {
                if (segment.Notched)
                {
                    continue;
                }

                var a = new Vector2((float)segment.StartEast, (float)segment.StartNorth);
                var c = new Vector2((float)segment.EndEast, (float)segment.EndNorth);
                var up = new Vector2((float)segment.UpstreamEast,
                    (float)segment.UpstreamNorth);
                var dir = new Vector2((float)segment.DirectionEast,
                    (float)segment.DirectionNorth);
                float crestHalf = (float)segment.CrestHalfWidth;
                float topY = (float)segment.TopY;
                float along = a.DistanceTo(c);
                float roadHalf = Math.Max(crestHalf - 0.8f, 0.35f);
                b.Quad(P(a + up * roadHalf, topY + 0.03f),
                    P(c + up * roadHalf, topY + 0.03f),
                    P(c - up * roadHalf, topY + 0.03f),
                    P(a - up * roadHalf, topY + 0.03f),
                    new Vector2(0.0f, topY), new Vector2(along, topY),
                    new Vector2(along, topY), new Vector2(0.0f, topY), topY + 0.5f, road);
                for (int side = -1; side <= 1; side += 2)
                {
                    Vector2 centre = (a + c) * 0.5f + up * (side * (crestHalf - 0.25f));
                    b.Body(BoxRing(centre, dir, up, along * 0.5f, 0.22f), topY,
                        topY + 0.9f, topY + 1.4f, palette, cap: true);
                }
            }
        }

        if (!coarse)
        {
            SpillwayChute(b, plan, palette);
            ValveHouse(b, plan, palette);
        }

        // Crest towers (spec 0010 R07 follow-up): evenly spaced masonry towers
        // above the crest, e.g. the Möhne dam's two towers. The plan positions
        // come from DamGeometry, which the obstacle hulls share.
        if (parameters.Towers > 0)
        {
            b.Begin("towers");
            float towerMeters = parameters.TowerMeters ?? 8.0f;
            foreach (DamGeometry.CrestTower tower in DamGeometry.CrestTowers(
                plan, parameters.Towers, towerMeters))
            {
                var centre = new Vector2((float)tower.East, (float)tower.North);
                var towerDir = new Vector2((float)tower.DirectionEast,
                    (float)tower.DirectionNorth);
                var up = new Vector2((float)plan.UpstreamEast,
                    (float)plan.UpstreamNorth);
                float half = (float)tower.HalfSide;
                float baseY = (float)tower.BaseY - 0.4f;
                float topY = (float)tower.TopY;
                b.Body(BoxRing(centre, towerDir, up, half, half), baseY, topY,
                    topY + 0.5f, palette, cap: true);
                if (!coarse)
                {
                    b.Body(BoxRing(centre, towerDir, up, half + 0.6f, half + 0.6f),
                        topY - 1.3f, topY, topY + 0.5f, palette, cap: false);
                }
            }
        }

        return b.Mesh;
    }

    /// <summary>Stepped chute down the downstream face under the spillway notch.</summary>
    private static void SpillwayChute(Builder b, DamGeometry.Plan plan, Color palette)
    {
        if (plan.DeepestIndex < 0 || plan.NotchWidth <= 0.0)
        {
            return;
        }

        DamGeometry.Segment deepest = plan.Segments[plan.DeepestIndex];
        float topY = (float)(plan.CrestY - DamGeometry.NotchDepth);
        float baseY = (float)deepest.BaseY;
        if (!(topY > baseY))
        {
            return;
        }

        var centre = new Vector2((float)plan.NotchCentreEast, (float)plan.NotchCentreNorth);
        var dir = new Vector2((float)plan.NotchDirectionEast, (float)plan.NotchDirectionNorth);
        var up = new Vector2((float)plan.NotchUpstreamEast, (float)plan.NotchUpstreamNorth);
        float notchHalf = (float)(plan.NotchWidth * 0.5);
        int steps = 14;
        b.Begin("spillway");
        for (int i = 0; i < steps; i++)
        {
            float y = topY - (topY - baseY) * i / (steps - 1.0f);
            float offset = plan.Segments[0].Arch
                ? (float)plan.NotchBaseHalfWidth
                : (float)(plan.NotchCrestHalfWidth
                    + DamGeometry.DownstreamBatter * (plan.CrestY - y));
            Vector2 at = centre - up * (offset + 0.9f);
            b.Body(BoxRing(at, dir, up, notchHalf, 0.9f), y - 0.35f, y,
                y + 0.5f, palette, cap: true);
        }
    }

    /// <summary>Small valve house on the crest at one end of the wall.</summary>
    private static void ValveHouse(Builder b, DamGeometry.Plan plan, Color palette)
    {
        DamGeometry.Segment? chosen = null;
        foreach (DamGeometry.Segment segment in plan.Segments)
        {
            if (!segment.Notched)
            {
                chosen = segment;
                break;
            }
        }

        if (chosen is not DamGeometry.Segment house)
        {
            return;
        }

        var a = new Vector2((float)house.StartEast, (float)house.StartNorth);
        var c = new Vector2((float)house.EndEast, (float)house.EndNorth);
        var dir = new Vector2((float)house.DirectionEast, (float)house.DirectionNorth);
        var up = new Vector2((float)house.UpstreamEast, (float)house.UpstreamNorth);
        float crestHalf = (float)house.CrestHalfWidth;
        float topY = (float)house.TopY;
        Vector2 centre = (a + c) * 0.5f - up * (crestHalf * 0.25f);
        b.Begin("valve-house");
        b.Body(BoxRing(centre, dir, up, 2.25f, 1.5f), topY, topY + 4.0f,
            topY + 4.5f, palette, cap: true);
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

    /// <summary>
    /// True when the tower at <paramref name="side"/> of the west front should be
    /// built. A tower centre is <c>westEnd + lateral * (across * side)</c>, so the
    /// world-north component of <c>lateral * side</c> says which corner is south.
    /// "both" (or an east-west façade where the choice is meaningless) keeps both.
    /// </summary>
    private static bool TowerOnSide(string want, Vector2 lateral, int side)
    {
        if (string.IsNullOrEmpty(want) || want == "both" || Mathf.Abs(lateral.Y) < 1e-4f)
        {
            return true;
        }

        int southSide = lateral.Y < 0.0f ? 1 : -1;
        return want == "south" ? side == southSide : side != southSide;
    }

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
        private readonly NetMesh _mesh;
        private readonly Dictionary<string, int> _parts;
        private readonly bool _gutted;
        private readonly byte _breach;
        private readonly float _scorch;
        private readonly Vector2 _breachDir;
        private string _part = "misc";
        public bool IsGutted => _gutted;
        private int _partTriangles;

        /// <summary>Flushes the open part's counter, then returns the mesh.</summary>
        public NetMesh Mesh
        {
            get
            {
                FlushPart();
                return _mesh;
            }
        }

        public Builder(int capacity, Dictionary<string, int> parts)
            : this(capacity, parts, t_gutted, t_breachVariant, t_gutted ? 0.84f : 0.0f)
        {
        }

        public Builder(int capacity, Dictionary<string, int> parts, bool gutted, byte breachVariant, float defaultScorch)
        {
            _mesh = new NetMesh(capacity);
            _parts = parts;
            _gutted = gutted;
            _breach = breachVariant;
            _scorch = defaultScorch;
            _breachDir = (breachVariant & 3) switch
            {
                0 => new Vector2(0.0f, 1.0f),
                1 => new Vector2(1.0f, 0.0f),
                2 => new Vector2(0.0f, -1.0f),
                _ => new Vector2(-1.0f, 0.0f),
            };
        }

        public void Begin(string part)
        {
            FlushPart();
            _part = part;
        }

        private void FlushPart()
        {
            if (_partTriangles == 0)
            {
                return;
            }

            _parts.TryGetValue(_part, out int count);
            _parts[_part] = count + _partTriangles;
            _partTriangles = 0;
        }

        public static Vector3 P(Vector2 point, float y) => new(point.X, y, -point.Y);

        public void Tri(Vector3 a, Vector3 b, Vector3 c, Vector2 ua, Vector2 ub, Vector2 uc,
            float bodyTop, Color colour)
        {
            Add(a, ua, bodyTop, colour);
            Add(b, ub, bodyTop, colour);
            Add(c, uc, bodyTop, colour);
            _partTriangles++;
        }

        public void Quad(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
            Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud, float bodyTop, Color colour)
        {
            Tri(a, b, c, ua, ub, uc, bodyTop, colour);
            Tri(a, c, d, ua, uc, ud, bodyTop, colour);
        }

        private void Add(Vector3 position, Vector2 uv, float bodyTop, Color colour)
        {
            _mesh.Vertices.Add(position);
            _mesh.Uv.Add(uv);
            _mesh.Uv2.Add(new Vector2(bodyTop, _scorch));
            _mesh.Colors.Add(colour);
        }

        private float GuttedTop(Vector2 midpoint, float y0, float y1)
        {
            if (!_gutted)
            {
                return y1;
            }

            float h = y1 - y0;
            if (h <= 2.5f)
            {
                return y1;
            }

            float len = midpoint.Length();
            bool breachedSide = len > 0.5f && Dot(midpoint / len, _breachDir) > 0.25f;
            float frac = breachedSide ? 0.48f : 0.83f;
            return y0 + h * frac;
        }

        /// <summary>Vertical wall quad from a to b with facade UVs.</summary>
        public void Wall(Vector2 a, Vector2 b, float y0, float y1, float along,
            float bodyTop, Color colour)
        {
            if (_gutted && (_part == "mast" || _part == "roof"))
            {
                return;
            }

            if (_gutted)
            {
                float gy1 = GuttedTop((a + b) * 0.5f, y0, y1);
                bodyTop = Math.Max(gy1 + 0.5f, bodyTop - (y1 - gy1));
                y1 = gy1;
            }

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
            if (_gutted && _part != "platforms")
            {
                return;
            }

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

        /// <summary>
        /// Lofts between two same-sized rings (a tapered or curved surface such as
        /// the crossing dome) with facade UVs: metres along the ring, metres above
        /// the base.
        /// </summary>
        public void Loft(IReadOnlyList<Vector2> lower, float y0,
            IReadOnlyList<Vector2> upper, float y1, float bodyTop, Color colour)
        {
            int count = Math.Min(lower.Count, upper.Count);
            float along = 0.0f;
            for (int i = 0; i < count; i++)
            {
                int next = (i + 1) % count;
                Vector2 a = lower[i], b = lower[next];
                Vector2 c = upper[next], d = upper[i];
                float length = a.DistanceTo(b);
                Quad(P(a, y0), P(b, y0), P(c, y1), P(d, y1),
                    new Vector2(along, y0), new Vector2(along + length, y0),
                    new Vector2(along + length, y1), new Vector2(along, y1),
                    bodyTop, colour);
                along += length;
            }
        }

        /// <summary>
        /// Square tapered column between two centres (the tower legs and shaft):
        /// 4 side quads, no caps, so the next stage continues exactly.
        /// </summary>
        public void TaperedBox(Vector2 centre0, Vector2 u, Vector2 v, float half0,
            float y0, Vector2 centre1, float half1, float y1, Color colour)
        {
            Vector2[] lower = BoxRing(centre0, u, v, half0, half0);
            Vector2[] upper = BoxRing(centre1, u, v, half1, half1);
            Loft(lower, y0, upper, y1, Math.Max(y0, y1) + 0.5f, colour);
        }

        /// <summary>
        /// One thin curved prism following a decorative arch in a vertical face:
        /// the arch curve rises from <paramref name="ySpring"/> at ±halfSpan to
        /// <paramref name="yApex"/> at the centre. Built as front/back ribbons,
        /// top/bottom bands and two end caps, <paramref name="depth"/> deep.
        /// </summary>
        public void ArchBand(Vector2 centre, Vector2 across, Vector2 normal,
            float halfSpan, float depth, float ySpring, float yApex,
            float thickness, int segments, Color colour)
        {
            segments = Math.Max(segments, 2);
            float halfDepth = depth * 0.5f;
            float span = halfSpan * 2.0f;
            float bodyTop = yApex + thickness + 0.5f;
            Vector2 previous = centre - across * halfSpan;
            float previousY = ySpring;
            Vector2 first = previous;
            for (int i = 1; i <= segments; i++)
            {
                float t = i / (float)segments;
                Vector2 point = centre + across * (-halfSpan + span * t);
                float y = ySpring + (yApex - ySpring) * Mathf.Sin(Mathf.Pi * t);
                Vector2 n = normal * halfDepth;
                Vector3 f0 = P(previous + n, previousY), f1 = P(point + n, y);
                Vector3 b0 = P(previous - n, previousY), b1 = P(point - n, y);
                Vector2 lowerA = new(0.0f, previousY), lowerB = new(span * t, y);
                Quad(f0, f1, P(point + n, y + thickness), P(previous + n, previousY + thickness),
                    lowerA, lowerB, new Vector2(lowerB.X, y + thickness),
                    new Vector2(lowerA.X, previousY + thickness), bodyTop, colour);
                Quad(b1, b0, P(previous - n, previousY + thickness), P(point - n, y + thickness),
                    lowerB, lowerA, new Vector2(lowerA.X, previousY + thickness),
                    new Vector2(lowerB.X, y + thickness), bodyTop, colour);
                Quad(P(previous + n, previousY + thickness),
                    P(point + n, y + thickness), b1, P(previous - n, previousY + thickness),
                    lowerA, lowerB, lowerB, lowerA, bodyTop, colour);
                Quad(b0, P(point - n, y), f1, f0,
                    lowerA, lowerB, lowerB, lowerA, bodyTop, colour);
                previous = point;
                previousY = y;
            }

            // Close the two ends where the band meets the legs.
            Vector2 start = first, end = centre + across * halfSpan;
            Vector2 dn = normal * halfDepth;
            Quad(P(start + dn, ySpring), P(start - dn, ySpring),
                P(start - dn, ySpring + thickness), P(start + dn, ySpring + thickness),
                new Vector2(0.0f, ySpring), new Vector2(depth, ySpring),
                new Vector2(depth, ySpring + thickness),
                new Vector2(0.0f, ySpring + thickness), bodyTop, colour);
            float endY = ySpring + (yApex - ySpring) * Mathf.Sin(Mathf.Pi);
            Quad(P(end - dn, endY), P(end + dn, endY),
                P(end + dn, endY + thickness), P(end - dn, endY + thickness),
                new Vector2(0.0f, endY), new Vector2(depth, endY),
                new Vector2(depth, endY + thickness),
                new Vector2(0.0f, endY + thickness), bodyTop, colour);
        }

        /// <summary>Gable or hip roof over an oriented rectangle.</summary>
        public void HippedRoof(Vector2 centre, Vector2 u, Vector2 v, float halfU, float halfV,
            float eave, float rise, Color colour, bool hip)
        {
            if (_gutted)
            {
                return;
            }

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
            if (_gutted)
            {
                return;
            }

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
            if (_gutted)
            {
                return;
            }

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
            if (_gutted)
            {
                return;
            }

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

            if (_gutted)
            {
                return;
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

        /// <summary>Tapered round tower (radius0 at y0, radius1 at y1).</summary>
        public void Frustum(Vector2 centre, float radius0, float radius1, int sides,
            float y0, float y1, Color colour, bool cap = false)
        {
            if (_gutted && _part == "mast")
            {
                return;
            }

            if (_gutted && y1 - y0 > 3.5f)
            {
                y1 = y0 + (y1 - y0) * 0.83f;
                cap = false;
            }

            sides = Math.Max(sides, 4);
            Vector2[] ring0 = Circle(centre, radius0, sides);
            Vector2[] ring1 = Circle(centre, radius1, sides);
            float bodyTop = Math.Max(y0, y1) + 0.5f;
            float along = 0.0f;
            for (int i = 0; i < sides; i++)
            {
                int next = (i + 1) % sides;
                Vector2 a = ring0[i], b = ring0[next];
                Vector2 c = ring1[next], d = ring1[i];
                float length = a.DistanceTo(b);
                Quad(P(a, y0), P(b, y0), P(c, y1), P(d, y1),
                    new Vector2(along, y0), new Vector2(along + length, y0),
                    new Vector2(along + length, y1), new Vector2(along, y1),
                    bodyTop, colour);
                along += length;
            }

            if (cap)
            {
                Cap(ring1, y1, bodyTop, colour);
            }
        }

        /// <summary>Rectangular member from a to b with vertical sides.</summary>
        public void Beam(Vector2 a, Vector2 b, float ya, float yb, float halfWidth,
            float halfDepth, Color colour)
        {
            Vector2 direction = Normalize(b - a);
            if (direction == Vector2.Zero)
            {
                return;
            }

            Vector2 across = new(-direction.Y, direction.X);
            Vector2 a0 = a - across * halfWidth, a1 = a + across * halfWidth;
            Vector2 b0 = b - across * halfWidth, b1 = b + across * halfWidth;
            float at = ya + halfDepth, ab = ya - halfDepth;
            float bt = yb + halfDepth, bb = yb - halfDepth;
            float top = Math.Max(at, bt) + 0.5f;
            float length = a.DistanceTo(b);
            Quad(P(a0, ab), P(b0, bb), P(b1, bb), P(a1, ab),
                new Vector2(0, ab), new Vector2(length, bb), new Vector2(length, bb),
                new Vector2(0, ab), top, colour);
            Quad(P(a1, ab), P(b1, bb), P(b1, bt), P(a1, at),
                new Vector2(0, ab), new Vector2(length, bb), new Vector2(length, bt),
                new Vector2(0, at), top, colour);
            Quad(P(a1, at), P(b1, bt), P(b0, bt), P(a0, at),
                new Vector2(0, at), new Vector2(length, bt), new Vector2(length, bt),
                new Vector2(0, at), top, colour);
            Quad(P(a0, at), P(b0, bt), P(b0, bb), P(a0, ab),
                new Vector2(0, at), new Vector2(length, bt), new Vector2(length, bb),
                new Vector2(0, ab), top, colour);
            Quad(P(a0, ab), P(a1, ab), P(a1, at), P(a0, at),
                new Vector2(0, ab), new Vector2(halfWidth * 2.0f, ab),
                new Vector2(halfWidth * 2.0f, at), new Vector2(0, at), top, colour);
            Quad(P(b1, bb), P(b0, bb), P(b0, bt), P(b1, bt),
                new Vector2(0, bb), new Vector2(halfWidth * 2.0f, bb),
                new Vector2(halfWidth * 2.0f, bt), new Vector2(0, bt), top, colour);
        }
    }
}
