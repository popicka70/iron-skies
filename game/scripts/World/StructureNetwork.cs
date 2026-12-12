using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;
using Sample = IronSkies.FlightModel.World.DrapedSample;

namespace IronSkies.Game.World;

/// <summary>Vertex accumulator for one network surface (roads or bridges).</summary>
public sealed class NetMesh
{
    public readonly List<Vector3> Vertices = new();
    public readonly List<Vector2> Uv = new();
    public readonly List<Vector2> Uv2 = new();
    public readonly List<Color> Colors = new();

    public NetMesh()
    {
    }

    /// <summary>Pre-sizes the lists so worker-thread geometry does not regrow them.</summary>
    public NetMesh(int capacity)
    {
        if (capacity > 0)
        {
            Vertices.Capacity = capacity;
            Uv.Capacity = capacity;
            Uv2.Capacity = capacity;
            Colors.Capacity = capacity;
        }
    }

    public int Count => Vertices.Count;

    public void Clear()
    {
        Vertices.Clear();
        Uv.Clear();
        Uv2.Clear();
        Colors.Clear();
    }

    public void EnsureCapacity(int capacity)
    {
        if (capacity <= 0)
        {
            return;
        }

        if (Vertices.Capacity < capacity)
        {
            Vertices.Capacity = capacity;
        }

        if (Uv.Capacity < capacity)
        {
            Uv.Capacity = capacity;
        }

        if (Uv2.Capacity < capacity)
        {
            Uv2.Capacity = capacity;
        }

        if (Colors.Capacity < capacity)
        {
            Colors.Capacity = capacity;
        }
    }

    public void Quad(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
        Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud, Color colour, float halfWidth = 0.0f)
    {
        Add(a, ua, colour, halfWidth);
        Add(b, ub, colour, halfWidth);
        Add(c, uc, colour, halfWidth);
        Add(a, ua, colour, halfWidth);
        Add(c, uc, colour, halfWidth);
        Add(d, ud, colour, halfWidth);
    }

    public void QuadGradient(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
        Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud,
        Color ca, Color cb, Color cc, Color cd, float halfWidth = 0.0f)
    {
        Add(a, ua, ca, halfWidth);
        Add(b, ub, cb, halfWidth);
        Add(c, uc, cc, halfWidth);
        Add(a, ua, ca, halfWidth);
        Add(c, uc, cc, halfWidth);
        Add(d, ud, cd, halfWidth);
    }

    public void Triangle(Vector3 a, Vector3 b, Vector3 c,
        Vector2 ua, Vector2 ub, Vector2 uc, Color colour, float halfWidth = 0.0f)
    {
        Add(a, ua, colour, halfWidth);
        Add(b, ub, colour, halfWidth);
        Add(c, uc, colour, halfWidth);
    }

    /// <summary>
    /// Emits a quad canonicalized to Godot 4 clockwise front-face winding with respect to
    /// <paramref name="outwardNormal"/> so <c>cull_back</c> never hides visible faces.
    /// </summary>
    public void QuadCw(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
        Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud,
        Vector3 outwardNormal, Color colour, float halfWidth = 0.0f)
    {
        TriangleCw(a, b, c, ua, ub, uc, outwardNormal, colour, halfWidth);
        TriangleCw(a, c, d, ua, uc, ud, outwardNormal, colour, halfWidth);
    }

    /// <summary>
    /// Emits a double-sided quad (front and back) for thin planar details rendered under <c>cull_back</c>.
    /// </summary>
    public void QuadDoubleSided(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
        Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud, Color colour, float halfWidth = 0.0f)
    {
        Quad(a, b, c, d, ua, ub, uc, ud, colour, halfWidth);
        Quad(a, d, c, b, ua, ud, uc, ub, colour, halfWidth);
    }

    /// <summary>
    /// Emits a vertex-colour gradient quad canonicalized to Godot 4 clockwise front-face winding.
    /// </summary>
    public void QuadGradientCw(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
        Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud,
        Vector3 outwardNormal, Color ca, Color cb, Color cc, Color cd, float halfWidth = 0.0f)
    {
        TriangleGradientCw(a, b, c, ua, ub, uc, outwardNormal, ca, cb, cc, halfWidth);
        TriangleGradientCw(a, c, d, ua, uc, ud, outwardNormal, ca, cc, cd, halfWidth);
    }

    /// <summary>
    /// Emits a triangle canonicalized to Godot 4 clockwise front-face winding with respect to
    /// <paramref name="outwardNormal"/>.
    /// </summary>
    public void TriangleCw(Vector3 a, Vector3 b, Vector3 c,
        Vector2 ua, Vector2 ub, Vector2 uc,
        Vector3 outwardNormal, Color colour, float halfWidth = 0.0f)
    {
        if (StructureStreamingMath.ShouldFlipToCw(
                a.X, a.Y, a.Z, b.X, b.Y, b.Z, c.X, c.Y, c.Z,
                outwardNormal.X, outwardNormal.Y, outwardNormal.Z))
        {
            (b, c) = (c, b);
            (ub, uc) = (uc, ub);
        }

        Add(a, ua, colour, halfWidth);
        Add(b, ub, colour, halfWidth);
        Add(c, uc, colour, halfWidth);
    }

    private void TriangleGradientCw(Vector3 a, Vector3 b, Vector3 c,
        Vector2 ua, Vector2 ub, Vector2 uc,
        Vector3 outwardNormal, Color ca, Color cb, Color cc, float halfWidth = 0.0f)
    {
        if (StructureStreamingMath.ShouldFlipToCw(
                a.X, a.Y, a.Z, b.X, b.Y, b.Z, c.X, c.Y, c.Z,
                outwardNormal.X, outwardNormal.Y, outwardNormal.Z))
        {
            (b, c) = (c, b);
            (ub, uc) = (uc, ub);
            (cb, cc) = (cc, cb);
        }

        Add(a, ua, ca, halfWidth);
        Add(b, ub, cb, halfWidth);
        Add(c, uc, cc, halfWidth);
    }

    private void Add(Vector3 position, Vector2 uv, Color colour, float halfWidth)
    {
        Vertices.Add(position);
        Uv.Add(uv);
        Uv2.Add(new Vector2(halfWidth, 0.0f));
        Colors.Add(colour);
    }

    public ArrayMesh? Commit()
    {
        if (Vertices.Count == 0)
        {
            return null;
        }

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = Vertices.ToArray();
        arrays[(int)Mesh.ArrayType.TexUV] = Uv.ToArray();
        arrays[(int)Mesh.ArrayType.TexUV2] = Uv2.ToArray();
        arrays[(int)Mesh.ArrayType.Color] = Colors.ToArray();
        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        return mesh;
    }
}

/// <summary>
/// Roads, railways and bridges (spec 0009 steps 11–12). Roads and track beds are
/// terrain-draped ribbons with mitred joints; bridge segments get a deck at
/// abutment height and a procedural structure by type (stone arch, masonry
/// viaduct, steel truss, girder, bascule). Vertex colour alpha selects the detail
/// pattern in <c>network.gdshader</c>.
/// </summary>
public static class StructureNetwork
{
    // Material codes carried in COLOR.a (see network.gdshader).
    private const float Plain = 0.0f;
    private const float Road = 0.25f;
    private const float Rail = 0.5f;
    private const float Masonry = 0.75f;
    private const float Steel = 1.0f;
    internal const double DrapeStep = 25.0;
    internal const double DeckStep = 8.0;

    private static readonly Color MasonryColour = new(0.66f, 0.62f, 0.54f, Masonry);
    private static readonly Color PierColour = new(0.58f, 0.55f, 0.49f, Masonry);
    private static readonly Color SteelColour = new(0.25f, 0.28f, 0.26f, Steel);
    private static readonly Color CrossingDeckColour = new(0.38f, 0.31f, 0.23f, Plain);
    private static readonly Color CrossingRampColour = new(0.43f, 0.38f, 0.31f, Plain);
    private static readonly Color CrossingPostColour = new(0.22f, 0.20f, 0.18f, Plain);
    private static readonly Color CrossingCrossColour = new(0.90f, 0.88f, 0.82f, Plain);
    private static readonly Color CrossingRedColour = new(0.74f, 0.18f, 0.15f, Plain);
    private static readonly Color BallastTopColour = new(0.36f, 0.34f, 0.31f, Plain);
    private static readonly Color BallastToeColour = new(0.25f, 0.26f, 0.20f, Plain);

    internal const int JunctionCapVertices = 24;
    internal const int LevelCrossingVertices = 186;
    internal const int EmbankmentVerticesPerSegment = 12;

    [ThreadStatic]
    private static List<Sample>? t_densifySamples;
    [ThreadStatic]
    private static List<Sample>? t_simplifiedSamples;
    [ThreadStatic]
    private static Vector3[]? t_stripLeft;
    [ThreadStatic]
    private static Vector3[]? t_stripRight;
    [ThreadStatic]
    private static double[]? t_bridgeGround;
    [ThreadStatic]
    private static List<Sample>? t_bridgeWalkway;

    public readonly struct Frame
    {
        public readonly double OriginEast;
        public readonly double OriginNorth;
        public readonly double CentreEast;
        public readonly double CentreNorth;

        public Frame(double originEast, double originNorth, double centreEast, double centreNorth)
        {
            OriginEast = originEast;
            OriginNorth = originNorth;
            CentreEast = centreEast;
            CentreNorth = centreNorth;
        }

        public Vector3 Local(double east, double north, double y) =>
            new((float)(east - CentreEast), (float)y, (float)-(north - CentreNorth));
    }

    public static Color KindColour(StructureCell.LineKind kind) => kind switch
    {
        StructureCell.LineKind.Primary => new Color(0.33f, 0.32f, 0.30f, Road),
        StructureCell.LineKind.Secondary => new Color(0.37f, 0.35f, 0.32f, Road),
        StructureCell.LineKind.Tertiary => new Color(0.42f, 0.39f, 0.34f, Road),
        StructureCell.LineKind.Minor => new Color(0.47f, 0.43f, 0.37f, Road),
        StructureCell.LineKind.Lane => new Color(0.52f, 0.46f, 0.36f, Road),
        StructureCell.LineKind.Rail => new Color(0.40f, 0.38f, 0.35f, Rail),
        StructureCell.LineKind.RailService => new Color(0.36f, 0.33f, 0.30f, Rail),
        _ => new Color(0.42f, 0.40f, 0.36f, Rail),
    };

    private static double Lift(StructureCell.LineKind kind) => kind switch
    {
        // Distinct lifts keep overlapping ribbons at junctions from z-fighting;
        // major roads win over minor ones and railways over roads.
        StructureCell.LineKind.Primary => 0.55,
        StructureCell.LineKind.Secondary => 0.52,
        StructureCell.LineKind.Tertiary => 0.49,
        StructureCell.LineKind.Minor => 0.46,
        StructureCell.LineKind.Lane => 0.43,
        StructureCell.LineKind.Rail => 0.60,
        _ => 0.57,
    };

    /// <summary>Adds one network line; returns the number of height samples taken.</summary>
    public static int AddLine(NetMesh roads, NetMesh bridges, StructureCell.Line line,
        in Frame frame, ITerrainSource map, bool isBlock = false)
    {
        if (line.Points.Length < 4)
        {
            return 0;
        }

        if ((line.Flags & StructureCell.LineBridge) != 0
            && line.Bridge != StructureCell.Bridge.None)
        {
            return AddBridge(bridges, line, frame, map);
        }

        List<Sample> samples = Densify(line, frame, DrapeStep);
        double lift = Lift(line.Kind);
        for (int i = 0; i < samples.Count; i++)
        {
            Sample s = samples[i];
            samples[i] = s with { Y = map.HeightAt(s.East, s.North) + lift };
        }

        List<Sample> simplified = t_simplifiedSamples ??= new List<Sample>(256);
        StructureStreamingMath.SimplifyDrapedSamples(
            samples,
            simplified,
            isBlock ? StructureStreamingMath.BlockRoadMaxSpanMeters : StructureStreamingMath.CellRoadMaxSpanMeters,
            StructureStreamingMath.RoadMaxHorizErrorMeters,
            isBlock ? StructureStreamingMath.BlockRoadMaxVertErrorMeters : StructureStreamingMath.CellRoadMaxVertErrorMeters);

        AddStrip(roads, simplified, frame, line.Width * 0.5, KindColour(line.Kind));
        return samples.Count;
    }

    // --------------------------------------------------------- network polish

    /// <summary>
    /// Emits an 8-triangle octagonal apron cap at a road junction, seated cleanly
    /// at <see cref="JunctionCapPlan.SurfaceLift"/> below the highest road class.
    /// </summary>
    public static void AddJunctionCap(NetMesh roads, in JunctionCapPlan cap,
        in Frame frame, ITerrainSource map)
    {
        const int sides = 8;
        double r = cap.Radius;
        double lift = cap.SurfaceLift;
        float rf = (float)r;
        Color colour = KindColour(cap.HighestKind);

        double centerY = map.HeightAt(cap.East, cap.North) + lift;
        Vector3 center = frame.Local(cap.East, cap.North, centerY);
        Vector2 centerUv = Vector2.Zero;

        const double stepAngle = Math.PI * 2.0 / sides;
        double firstE = cap.East + r;
        double firstN = cap.North;
        Vector3 prev = frame.Local(firstE, firstN, map.HeightAt(firstE, firstN) + lift);
        Vector3 first = prev;

        for (int k = 1; k <= sides; k++)
        {
            Vector3 next;
            if (k == sides)
            {
                next = first;
            }
            else
            {
                double angle = k * stepAngle;
                double pe = cap.East + r * Math.Cos(angle);
                double pn = cap.North + r * Math.Sin(angle);
                next = frame.Local(pe, pn, map.HeightAt(pe, pn) + lift);
            }

            Vector2 uvPrev = new(rf * 0.68f, (k - 1) * rf * 0.8f);
            Vector2 uvNext = new(rf * 0.68f, k * rf * 0.8f);
            roads.TriangleCw(center, next, prev, centerUv, uvNext, uvPrev, Vector3.Up, colour, rf);
            prev = next;
        }
    }

    /// <summary>
    /// Emits a timber/ashlar level-crossing deck, approach ramps, steel rail
    /// strips, and two roadside St Andrew's cross warning posts.
    /// </summary>
    public static void AddLevelCrossing(NetMesh roads, in LevelCrossingPlan lc,
        in Frame frame, ITerrainSource map)
    {
        double ce = lc.CenterEast, cn = lc.CenterNorth;
        double rdx = lc.RoadDirEast, rdy = lc.RoadDirNorth;
        double tdx = lc.RailDirEast, tdy = lc.RailDirNorth;
        double sr = lc.StepAlongRoad, st = lc.StepAlongRail;

        double c0e = ce - sr * rdx - st * tdx, c0n = cn - sr * rdy - st * tdy;
        double c1e = ce + sr * rdx - st * tdx, c1n = cn + sr * rdy - st * tdy;
        double c2e = ce + sr * rdx + st * tdx, c2n = cn + sr * rdy + st * tdy;
        double c3e = ce - sr * rdx + st * tdx, c3n = cn - sr * rdy + st * tdy;

        double g0 = map.HeightAt(c0e, c0n);
        double g1 = map.HeightAt(c1e, c1n);
        double g2 = map.HeightAt(c2e, c2n);
        double g3 = map.HeightAt(c3e, c3n);

        Vector3 c0 = frame.Local(c0e, c0n, g0 + lc.DeckLift);
        Vector3 c1 = frame.Local(c1e, c1n, g1 + lc.DeckLift);
        Vector3 c2 = frame.Local(c2e, c2n, g2 + lc.DeckLift);
        Vector3 c3 = frame.Local(c3e, c3n, g3 + lc.DeckLift);

        // Timber crossing deck.
        roads.QuadCw(c0, c1, c2, c3,
            new Vector2(0f, 0f), new Vector2((float)(2.0 * sr), 0f),
            new Vector2((float)(2.0 * sr), (float)(2.0 * st)), new Vector2(0f, (float)(2.0 * st)),
            Vector3.Up, CrossingDeckColour);

        // Side skirts on the two edges parallel to the road facing along the railway.
        double skirtDrop = lc.DeckLift - lc.RailLift + 0.18;
        Vector3 b0 = c0 - new Vector3(0f, (float)skirtDrop, 0f);
        Vector3 b1 = c1 - new Vector3(0f, (float)skirtDrop, 0f);
        Vector3 b2 = c2 - new Vector3(0f, (float)skirtDrop, 0f);
        Vector3 b3 = c3 - new Vector3(0f, (float)skirtDrop, 0f);
        Vector3 centerLocal = frame.Local(ce, cn, (g0 + g1 + g2 + g3) * 0.25 + lc.DeckLift);
        Vector3 skirt0Out = new((c0.X + c1.X) * 0.5f - centerLocal.X, 0.0f, (c0.Z + c1.Z) * 0.5f - centerLocal.Z);
        Vector3 skirt1Out = new((c3.X + c2.X) * 0.5f - centerLocal.X, 0.0f, (c3.Z + c2.Z) * 0.5f - centerLocal.Z);
        roads.QuadCw(c0, b0, b1, c1, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero,
            skirt0Out, CrossingDeckColour);
        roads.QuadCw(c3, c2, b2, b3, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero,
            skirt1Out, CrossingDeckColour);

        // Approach ramps blending from deck height down to the road surface.
        double ramp = lc.RampLength;
        double m0e = c0e - ramp * rdx, m0n = c0n - ramp * rdy;
        double m3e = c3e - ramp * rdx, m3n = c3n - ramp * rdy;
        double p1e = c1e + ramp * rdx, p1n = c1n + ramp * rdy;
        double p2e = c2e + ramp * rdx, p2n = c2n + ramp * rdy;

        Vector3 r0 = frame.Local(m0e, m0n, map.HeightAt(m0e, m0n) + lc.RoadLift);
        Vector3 r3 = frame.Local(m3e, m3n, map.HeightAt(m3e, m3n) + lc.RoadLift);
        Vector3 r1 = frame.Local(p1e, p1n, map.HeightAt(p1e, p1n) + lc.RoadLift);
        Vector3 r2 = frame.Local(p2e, p2n, map.HeightAt(p2e, p2n) + lc.RoadLift);

        roads.QuadCw(r0, c0, c3, r3, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero,
            Vector3.Up, CrossingRampColour);
        roads.QuadCw(c1, r1, r2, c2, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero,
            Vector3.Up, CrossingRampColour);

        // Two steel rail strips flush above the timber crossing deck.
        // Interpolate height from the deck corners g0..g3 so terrain curvature
        // between corners never buries the rails under the deck quad.
        double nRailE = -tdy, nRailN = tdx;
        const double railHalfStrip = 0.10;
        double railTopOffset = lc.DeckLift + 0.022;
        Color railStripColour = new(0.18f, 0.20f, 0.21f, Steel);
        double cross = rdx * tdy - rdy * tdx;
        double denomSr = Math.Max(Math.Abs(sr * cross), 0.1) * (cross >= 0.0 ? 1.0 : -1.0);
        for (int railSide = -1; railSide <= 1; railSide += 2)
        {
            double offset = railSide * lc.RailGaugeHalf;
            double uFrac = Math.Clamp(0.5 - 0.5 * offset / denomSr, 0.0, 1.0);
            double gStart = g0 + (g1 - g0) * uFrac;
            double gEnd = g3 + (g2 - g3) * uFrac;

            double ax = ce - st * tdx + offset * nRailE;
            double an = cn - st * tdy + offset * nRailN;
            double bx = ce + st * tdx + offset * nRailE;
            double bn = cn + st * tdy + offset * nRailN;
            double ya = gStart + railTopOffset;
            double yb = gEnd + railTopOffset;

            Vector3 ra0 = frame.Local(ax + nRailE * railHalfStrip, an + nRailN * railHalfStrip, ya);
            Vector3 ra1 = frame.Local(ax - nRailE * railHalfStrip, an - nRailN * railHalfStrip, ya);
            Vector3 rb1 = frame.Local(bx - nRailE * railHalfStrip, bn - nRailN * railHalfStrip, yb);
            Vector3 rb0 = frame.Local(bx + nRailE * railHalfStrip, bn + nRailN * railHalfStrip, yb);
            roads.QuadCw(ra0, ra1, rb1, rb0, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero,
                Vector3.Up, railStripColour);
        }

        // Two roadside St Andrew's cross + barrier posts facing oncoming road traffic.
        AddCrossingPost(roads, lc.Post1East, lc.Post1North, rdx, rdy, tdx, tdy, frame, map);
        AddCrossingPost(roads, lc.Post2East, lc.Post2North, -rdx, -rdy, -tdx, -tdy, frame, map);
    }

    private static void AddCrossingPost(NetMesh roads, double postE, double postN,
        double faceDirE, double faceDirN, double inwardE, double inwardN,
        in Frame frame, ITerrainSource map)
    {
        double ground = map.HeightAt(postE, postN);
        double acrossE = -faceDirN, acrossN = faceDirE;
        const double postHalf = 0.08;

        // Crossed vertical post planes (24 vertices, double-sided for cull_back).
        Vector3 pA0 = frame.Local(postE - acrossE * postHalf, postN - acrossN * postHalf, ground - 0.3);
        Vector3 pA1 = frame.Local(postE + acrossE * postHalf, postN + acrossN * postHalf, ground - 0.3);
        Vector3 pA2 = frame.Local(postE + acrossE * postHalf, postN + acrossN * postHalf, ground + 2.75);
        Vector3 pA3 = frame.Local(postE - acrossE * postHalf, postN - acrossN * postHalf, ground + 2.75);
        roads.QuadDoubleSided(pA0, pA1, pA2, pA3, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, CrossingPostColour);

        Vector3 pB0 = frame.Local(postE - faceDirE * postHalf, postN - faceDirN * postHalf, ground - 0.3);
        Vector3 pB1 = frame.Local(postE + faceDirE * postHalf, postN + faceDirN * postHalf, ground - 0.3);
        Vector3 pB2 = frame.Local(postE + faceDirE * postHalf, postN + faceDirN * postHalf, ground + 2.75);
        Vector3 pB3 = frame.Local(postE - faceDirE * postHalf, postN - faceDirN * postHalf, ground + 2.75);
        roads.QuadDoubleSided(pB0, pB1, pB2, pB3, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, CrossingPostColour);

        // St Andrew's Cross (X) facing oncoming traffic (24 vertices, double-sided).
        double cx = postE - faceDirE * 0.10;
        double cz = postN - faceDirN * 0.10;
        double cy = ground + 2.20;
        const double arm = 0.42;
        const double bladeHalf = 0.09;
        for (int diag = -1; diag <= 1; diag += 2)
        {
            double ux = acrossE * 0.70710678;
            double uz = acrossN * 0.70710678;
            double uy = diag * 0.70710678;
            double px = -acrossE * diag * 0.70710678;
            double pz = -acrossN * diag * 0.70710678;
            double py = 0.70710678;

            Vector3 q0 = frame.Local(cx - ux * arm - px * bladeHalf, cz - uz * arm - pz * bladeHalf, cy - uy * arm - py * bladeHalf);
            Vector3 q1 = frame.Local(cx + ux * arm - px * bladeHalf, cz + uz * arm - pz * bladeHalf, cy + uy * arm - py * bladeHalf);
            Vector3 q2 = frame.Local(cx + ux * arm + px * bladeHalf, cz + uz * arm + pz * bladeHalf, cy + uy * arm + py * bladeHalf);
            Vector3 q3 = frame.Local(cx - ux * arm + px * bladeHalf, cz - uz * arm + pz * bladeHalf, cy - uy * arm + py * bladeHalf);
            roads.QuadDoubleSided(q0, q1, q2, q3, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, CrossingCrossColour);
        }

        // Raised red/white barrier arm angled toward the road shoulder (24 vertices, double-sided).
        double armBaseY = ground + 1.05;
        double hx = inwardE * 0.55;
        double hz = inwardN * 0.55;
        const double hy = 0.85;
        const double armThick = 0.08;

        Vector3 bStart = frame.Local(postE, postN, armBaseY);
        Vector3 bMid = frame.Local(postE + hx * 0.9, postN + hz * 0.9, armBaseY + hy * 0.9);
        Vector3 bTip = frame.Local(postE + hx * 1.8, postN + hz * 1.8, armBaseY + hy * 1.8);
        Vector3 upOff = new(0f, (float)armThick, 0f);
        roads.QuadDoubleSided(bStart - upOff, bMid - upOff, bMid + upOff, bStart + upOff,
            Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, CrossingRedColour);
        roads.QuadDoubleSided(bMid - upOff, bTip - upOff, bTip + upOff, bMid + upOff,
            Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, CrossingCrossColour);
    }

    /// <summary>
    /// Emits sloped ballast/earth embankment skirts along both sides of a
    /// non-bridge railway run so track beds seat cleanly onto sloped terrain.
    /// </summary>
    public static void AddRailEmbankment(NetMesh roads, in RailEmbankmentRun run,
        IReadOnlyList<RailEmbankmentNode> nodes, in Frame frame, ITerrainSource map)
    {
        if (run.NodeCount < 2)
        {
            return;
        }

        Vector3 prevTopL = default, prevTopR = default, prevFootL = default, prevFootR = default;
        float prevAlong = 0.0f;
        double prevE = 0.0, prevN = 0.0;

        for (int i = 0; i < run.NodeCount; i++)
        {
            RailEmbankmentNode n = nodes[run.StartNode + i];
            double centerY = map.HeightAt(n.East, n.North) + run.Lift;

            Vector3 topL = frame.Local(
                n.East + n.NormalEast * run.HalfTop,
                n.North + n.NormalNorth * run.HalfTop,
                centerY);
            Vector3 topR = frame.Local(
                n.East - n.NormalEast * run.HalfTop,
                n.North - n.NormalNorth * run.HalfTop,
                centerY);

            double footLE = n.East + n.NormalEast * run.HalfFoot;
            double footLN = n.North + n.NormalNorth * run.HalfFoot;
            double footRE = n.East - n.NormalEast * run.HalfFoot;
            double footRN = n.North - n.NormalNorth * run.HalfFoot;

            double footLY = Math.Min(
                map.HeightAt(footLE, footLN) - NetworkPolishPlanner.EmbankmentFootDepthMeters,
                centerY - 0.25);
            double footRY = Math.Min(
                map.HeightAt(footRE, footRN) - NetworkPolishPlanner.EmbankmentFootDepthMeters,
                centerY - 0.25);

            Vector3 footL = frame.Local(footLE, footLN, footLY);
            Vector3 footR = frame.Local(footRE, footRN, footRY);

            float along = i == 0
                ? 0.0f
                : prevAlong + (float)Math.Sqrt((n.East - prevE) * (n.East - prevE)
                    + (n.North - prevN) * (n.North - prevN));

            if (i > 0)
            {
                Vector3 outL = new((float)n.NormalEast, 0.5f, (float)-n.NormalNorth);
                Vector3 outR = new((float)-n.NormalEast, 0.5f, (float)n.NormalNorth);
                roads.QuadGradientCw(
                    prevTopL, prevFootL, footL, topL,
                    new Vector2(0f, prevAlong), new Vector2(1f, prevAlong),
                    new Vector2(1f, along), new Vector2(0f, along),
                    outL,
                    BallastTopColour, BallastToeColour, BallastToeColour, BallastTopColour);

                roads.QuadGradientCw(
                    prevTopR, topR, footR, prevFootR,
                    new Vector2(0f, prevAlong), new Vector2(0f, along),
                    new Vector2(1f, along), new Vector2(1f, prevAlong),
                    outR,
                    BallastTopColour, BallastTopColour, BallastToeColour, BallastToeColour);
            }

            prevTopL = topL;
            prevTopR = topR;
            prevFootL = footL;
            prevFootR = footR;
            prevAlong = along;
            prevE = n.East;
            prevN = n.North;
        }
    }

    private static List<Sample> Densify(StructureCell.Line line, in Frame frame, double step)
    {
        List<Sample> samples = t_densifySamples ??= new List<Sample>(256);
        samples.Clear();
        int count = line.Points.Length / 2;
        double along = 0.0;
        for (int i = 0; i < count - 1; i++)
        {
            double e0 = frame.OriginEast + line.Points[i * 2];
            double n0 = frame.OriginNorth + line.Points[i * 2 + 1];
            double e1 = frame.OriginEast + line.Points[i * 2 + 2];
            double n1 = frame.OriginNorth + line.Points[i * 2 + 3];
            double length = Math.Sqrt((e1 - e0) * (e1 - e0) + (n1 - n0) * (n1 - n0));
            if (length < 0.05)
            {
                continue;
            }

            int steps = Math.Clamp((int)Math.Ceiling(length / step), 1, 200);
            for (int k = samples.Count == 0 ? 0 : 1; k <= steps; k++)
            {
                double t = (double)k / steps;
                samples.Add(new Sample(
                    e0 + (e1 - e0) * t,
                    n0 + (n1 - n0) * t,
                    along + length * t,
                    0.0));
            }

            along += length;
        }

        return samples;
    }

    /// <summary>Flat ribbon through samples with mitred joints (UV: across, along).</summary>
    private static void AddStrip(NetMesh mesh, List<Sample> s, in Frame frame, double half,
        Color colour)
    {
        if (s.Count < 2)
        {
            return;
        }

        Vector3[] left = t_stripLeft ??= new Vector3[Math.Max(s.Count, 128)];
        Vector3[] right = t_stripRight ??= new Vector3[Math.Max(s.Count, 128)];
        if (left.Length < s.Count)
        {
            int cap = Math.Max(s.Count, left.Length * 2);
            left = t_stripLeft = new Vector3[cap];
            right = t_stripRight = new Vector3[cap];
        }

        for (int i = 0; i < s.Count; i++)
        {
            (double nx, double ny) = Normal(s, i);
            left[i] = frame.Local(s[i].East + nx * half, s[i].North + ny * half, s[i].Y);
            right[i] = frame.Local(s[i].East - nx * half, s[i].North - ny * half, s[i].Y);
        }

        float h = (float)half;
        for (int i = 0; i < s.Count - 1; i++)
        {
            float a0 = (float)s[i].Along, a1 = (float)s[i + 1].Along;
            mesh.QuadCw(left[i], left[i + 1], right[i + 1], right[i],
                new Vector2(-h, a0), new Vector2(-h, a1), new Vector2(h, a1), new Vector2(h, a0),
                Vector3.Up, colour, h);
        }
    }

    /// <summary>Unit left normal at sample i, mitred and scaled (≤ 2×) at bends.</summary>
    private static (double X, double Y) Normal(List<Sample> s, int i)
    {
        (double dx, double dy) Dir(int a, int b)
        {
            double x = s[b].East - s[a].East, y = s[b].North - s[a].North;
            double l = Math.Sqrt(x * x + y * y);
            return l < 1e-6 ? (1.0, 0.0) : (x / l, y / l);
        }

        (double px, double py) = i > 0 ? Dir(i - 1, i) : Dir(i, i + 1);
        (double qx, double qy) = i < s.Count - 1 ? Dir(i, i + 1) : (px, py);
        double ax = px + qx, ay = py + qy;
        double al = Math.Sqrt(ax * ax + ay * ay);
        if (al < 1e-6)
        {
            return (-py, px);
        }

        ax /= al;
        ay /= al;
        double scale = 1.0 / Math.Max(ax * px + ay * py, 0.5);
        return (-ay * scale, ax * scale);
    }

    // ------------------------------------------------------------------ bridges

    private static int AddBridge(NetMesh mesh, StructureCell.Line line, in Frame frame,
        ITerrainSource map)
    {
        List<Sample> s = Densify(line, frame, DeckStep);
        if (s.Count < 2)
        {
            return 0;
        }

        double length = s[^1].Along;
        double lift = Lift(line.Kind);
        double startY = map.HeightAt(s[0].East, s[0].North) + lift;
        double endY = map.HeightAt(s[^1].East, s[^1].North) + lift;
        double[] ground = t_bridgeGround ??= new double[Math.Max(s.Count, 128)];
        if (ground.Length < s.Count)
        {
            ground = t_bridgeGround = new double[Math.Max(s.Count, ground.Length * 2)];
        }
        double raise = 0.0;
        for (int i = 0; i < s.Count; i++)
        {
            ground[i] = map.HeightAt(s[i].East, s[i].North);
            double deck = startY + (endY - startY) * s[i].Along / length;
            raise = Math.Max(raise, ground[i] + 1.0 - deck);
        }

        for (int i = 0; i < s.Count; i++)
        {
            Sample sample = s[i];
            double t = sample.Along / length;
            // If the coarse terrain pokes through the deck, hump it (a humpback
            // arch reads naturally) instead of lifting the abutments.
            s[i] = sample with { Y = startY + (endY - startY) * t + raise * Math.Sin(Math.PI * t) };
        }

        StructureCell.Bridge type = line.Bridge;
        bool masonry = type is StructureCell.Bridge.StoneArch or StructureCell.Bridge.Viaduct;
        double half = line.Width * 0.5 + (line.IsRail ? 0.8 : 0.7);
        double thickness = type switch
        {
            StructureCell.Bridge.StoneArch => 0.9,
            StructureCell.Bridge.Viaduct => 1.0,
            StructureCell.Bridge.Truss => 1.0,
            _ => 1.7,
        };

        // Deck top (carried surface), deck sides and underside, parapets.
        AddStrip(mesh, s, frame, line.Width * 0.5, KindColour(line.Kind));
        List<Sample> walkway = t_bridgeWalkway ??= new List<Sample>(s.Count);
        walkway.Clear();
        if (walkway.Capacity < s.Count)
        {
            walkway.Capacity = s.Count;
        }
        for (int i = 0; i < s.Count; i++)
        {
            Sample w = s[i];
            walkway.Add(w with { Y = w.Y - 0.02 });
        }

        AddStrip(mesh, walkway, frame, half, masonry ? MasonryColour : PierColour);
        Color sideColour = masonry ? MasonryColour : SteelColour;
        AddSides(mesh, s, frame, half, thickness, sideColour);
        AddParapets(mesh, s, frame, half, masonry);

        double spanTarget = type switch
        {
            StructureCell.Bridge.StoneArch => 14.0,
            StructureCell.Bridge.Viaduct => 20.0,
            StructureCell.Bridge.Truss => 50.0,
            StructureCell.Bridge.Bascule => 30.0,
            _ => 25.0,
        };
        int spans = Math.Max(1, (int)Math.Round(length / spanTarget));
        double pierAlong = type switch
        {
            StructureCell.Bridge.Viaduct => 3.0,
            StructureCell.Bridge.StoneArch => 2.4,
            _ => 2.2,
        };

        for (int j = 0; j <= spans; j++)
        {
            // Same Clamp hazard for a line shorter than 3 m: keep the pier inside the line.
            double at = length >= 3.0
                ? Math.Clamp(length * j / spans, 1.5, length - 1.5)
                : length * 0.5;
            Sample p = At(s, at);
            double groundY = map.HeightAt(p.East, p.North);
            double top = p.Y - thickness;
            if (top - groundY < 0.4)
            {
                continue;
            }

            AddPier(mesh, s, at, frame, p, groundY - 2.0, top,
                j == 0 || j == spans ? 3.0 : pierAlong, half + 0.4);
        }

        if (masonry)
        {
            AddArches(mesh, s, frame, map, spans, half, thickness, pierAlong,
                type == StructureCell.Bridge.Viaduct);
        }
        else if (type == StructureCell.Bridge.Truss)
        {
            AddTrusses(mesh, s, frame, spans, half - 0.2);
        }
        else if (type == StructureCell.Bridge.Bascule)
        {
            AddBasculeFrame(mesh, s, frame, half - 0.2);
        }

        return s.Count + spans + 3;
    }

    private static Sample At(List<Sample> s, double along)
    {
        for (int i = 0; i < s.Count - 1; i++)
        {
            if (along <= s[i + 1].Along)
            {
                double span = Math.Max(s[i + 1].Along - s[i].Along, 1e-6);
                double t = Math.Clamp((along - s[i].Along) / span, 0.0, 1.0);
                return new Sample(
                    s[i].East + (s[i + 1].East - s[i].East) * t,
                    s[i].North + (s[i + 1].North - s[i].North) * t,
                    along,
                    s[i].Y + (s[i + 1].Y - s[i].Y) * t);
            }
        }

        return s[^1];
    }

    private static (double X, double Y) Direction(List<Sample> s, double along)
    {
        Sample a = At(s, Math.Max(along - 1.0, 0.0));
        Sample b = At(s, Math.Min(along + 1.0, s[^1].Along));
        double x = b.East - a.East, y = b.North - a.North;
        double l = Math.Sqrt(x * x + y * y);
        return l < 1e-6 ? (1.0, 0.0) : (x / l, y / l);
    }

    private static void AddSides(NetMesh mesh, List<Sample> s, in Frame frame, double half,
        double thickness, Color colour)
    {
        for (int i = 0; i < s.Count - 1; i++)
        {
            (double nx0, double ny0) = Normal(s, i);
            (double nx1, double ny1) = Normal(s, i + 1);
            float a0 = (float)s[i].Along, a1 = (float)s[i + 1].Along;
            foreach (double side in stackalloc[] { 1.0, -1.0 })
            {
                double h = half * side;
                Vector3 t0 = frame.Local(s[i].East + nx0 * h, s[i].North + ny0 * h, s[i].Y);
                Vector3 t1 = frame.Local(s[i + 1].East + nx1 * h, s[i + 1].North + ny1 * h, s[i + 1].Y);
                Vector3 b0 = t0 - new Vector3(0, (float)thickness, 0);
                Vector3 b1 = t1 - new Vector3(0, (float)thickness, 0);
                mesh.Quad(t0, t1, b1, b0, new Vector2(a0, t0.Y), new Vector2(a1, t1.Y),
                    new Vector2(a1, b1.Y), new Vector2(a0, b0.Y), colour);
            }

            // Underside.
            Vector3 l0 = frame.Local(s[i].East + nx0 * half, s[i].North + ny0 * half, s[i].Y - thickness);
            Vector3 r0 = frame.Local(s[i].East - nx0 * half, s[i].North - ny0 * half, s[i].Y - thickness);
            Vector3 l1 = frame.Local(s[i + 1].East + nx1 * half, s[i + 1].North + ny1 * half, s[i + 1].Y - thickness);
            Vector3 r1 = frame.Local(s[i + 1].East - nx1 * half, s[i + 1].North - ny1 * half, s[i + 1].Y - thickness);
            mesh.Quad(l0, r0, r1, l1, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, colour);
        }
    }

    private static void AddParapets(NetMesh mesh, List<Sample> s, in Frame frame, double half,
        bool masonry)
    {
        double height = masonry ? 1.0 : 1.1;
        double thick = masonry ? 0.45 : 0.12;
        Color colour = masonry ? MasonryColour : SteelColour;
        for (int i = 0; i < s.Count - 1; i++)
        {
            (double nx0, double ny0) = Normal(s, i);
            (double nx1, double ny1) = Normal(s, i + 1);
            foreach (double side in stackalloc[] { 1.0, -1.0 })
            {
                double c = (half - thick * 0.5) * side;
                Vector3 a = frame.Local(s[i].East + nx0 * c, s[i].North + ny0 * c, s[i].Y + height * 0.5);
                Vector3 b = frame.Local(s[i + 1].East + nx1 * c, s[i + 1].North + ny1 * c,
                    s[i + 1].Y + height * 0.5);
                AddPrism(mesh, a, b, (float)(thick * 0.5), (float)(height * 0.5), colour,
                    Vector3.Zero);
            }
        }
    }

    private static void AddPier(NetMesh mesh, List<Sample> s, double along, in Frame frame,
        Sample p, double bottom, double top, double alongSize, double acrossHalf)
    {
        (double dx, double dy) = Direction(s, along);
        Vector3 across = new Vector3((float)-dy, 0.0f, (float)-dx).Normalized();
        Vector3 a = frame.Local(p.East, p.North, bottom);
        Vector3 b = frame.Local(p.East, p.North, top);
        AddPrism(mesh, a, b, (float)acrossHalf, (float)(alongSize * 0.5), PierColour, across);
    }

    /// <summary>Spandrel walls and arch soffits between piers (masonry bridges).</summary>
    private static void AddArches(NetMesh mesh, List<Sample> s, in Frame frame,
        ITerrainSource map, int spans, double half, double thickness, double pierAlong,
        bool viaduct)
    {
        double length = s[^1].Along;
        const int segments = 10;
        for (int j = 0; j < spans; j++)
        {
            double s0 = length * j / spans + (j == 0 ? 3.0 : pierAlong * 0.5);
            double s1 = length * (j + 1) / spans - (j == spans - 1 ? 3.0 : pierAlong * 0.5);
            if (s1 - s0 < 2.0)
            {
                continue;
            }

            double groundMin = double.MaxValue, deckBottom = double.MaxValue;
            for (int k = 0; k <= 4; k++)
            {
                Sample p = At(s, s0 + (s1 - s0) * k / 4.0);
                groundMin = Math.Min(groundMin, map.HeightAt(p.East, p.North));
                deckBottom = Math.Min(deckBottom, p.Y - thickness);
            }

            double clearance = deckBottom - groundMin;
            if (clearance < 1.0)
            {
                continue;
            }

            double span = s1 - s0;
            // Math.Clamp throws when the span cap falls below the 0.8 m floor (spans of
            // 2.0-2.1 m with the 0.38 ratio); min(max()) is identical whenever the bounds are
            // valid and lets the cap win on very short spans instead of aborting the bridge.
            double rise = Math.Min(
                Math.Max(clearance - 0.4, 0.8), span * (viaduct ? 0.5 : 0.38));
            double crown = deckBottom - 0.35;
            double spring = crown - rise;
            Vector3 prevL = default, prevR = default, prevTopL = default, prevTopR = default;
            float prevAlong = 0;
            for (int k = 0; k <= segments; k++)
            {
                double t = (double)k / segments;
                Sample p = At(s, s0 + span * t);
                (double nx, double ny) = Direction(s, p.Along);
                (nx, ny) = (-ny, nx);
                double archY = spring + rise * Math.Sin(Math.PI * t);
                double topY = p.Y - thickness;
                Vector3 l = frame.Local(p.East + nx * half, p.North + ny * half, archY);
                Vector3 r = frame.Local(p.East - nx * half, p.North - ny * half, archY);
                Vector3 topL = frame.Local(p.East + nx * half, p.North + ny * half, topY);
                Vector3 topR = frame.Local(p.East - nx * half, p.North - ny * half, topY);
                float a = (float)p.Along;
                if (k > 0)
                {
                    // Spandrel walls (both faces) and the intrados.
                    mesh.Quad(prevTopL, topL, l, prevL, new Vector2(prevAlong, prevTopL.Y),
                        new Vector2(a, topL.Y), new Vector2(a, l.Y), new Vector2(prevAlong, prevL.Y),
                        MasonryColour);
                    mesh.Quad(prevTopR, topR, r, prevR, new Vector2(prevAlong, prevTopR.Y),
                        new Vector2(a, topR.Y), new Vector2(a, r.Y), new Vector2(prevAlong, prevR.Y),
                        MasonryColour);
                    mesh.Quad(prevL, l, r, prevR, new Vector2(prevAlong, 0), new Vector2(a, 0),
                        new Vector2(a, 2), new Vector2(prevAlong, 2), PierColour * new Color(0.8f, 0.8f, 0.8f, 1.0f));
                }

                prevL = l;
                prevR = r;
                prevTopL = topL;
                prevTopR = topR;
                prevAlong = a;
            }
        }
    }

    /// <summary>Pratt through-trusses on both sides of each span, with top bracing.</summary>
    private static void AddTrusses(NetMesh mesh, List<Sample> s, in Frame frame, int spans,
        double half)
    {
        double length = s[^1].Along;
        const float member = 0.18f;
        for (int j = 0; j < spans; j++)
        {
            double s0 = length * j / spans + 1.0, s1 = length * (j + 1) / spans - 1.0;
            double span = s1 - s0;
            double height = Math.Clamp(span * 0.15, 5.0, 9.0);
            int panels = Math.Max(3, (int)Math.Round(span / 7.0));
            var bottomL = new Vector3[panels + 1];
            var bottomR = new Vector3[panels + 1];
            var topL = new Vector3[panels + 1];
            var topR = new Vector3[panels + 1];
            for (int k = 0; k <= panels; k++)
            {
                Sample p = At(s, s0 + span * k / panels);
                (double dx, double dy) = Direction(s, p.Along);
                double nx = -dy, ny = dx;
                bottomL[k] = frame.Local(p.East + nx * half, p.North + ny * half, p.Y + 0.2);
                bottomR[k] = frame.Local(p.East - nx * half, p.North - ny * half, p.Y + 0.2);
                topL[k] = bottomL[k] + new Vector3(0, (float)height, 0);
                topR[k] = bottomR[k] + new Vector3(0, (float)height, 0);
            }

            for (int side = 0; side < 2; side++)
            {
                Vector3[] b = side == 0 ? bottomL : bottomR;
                Vector3[] t = side == 0 ? topL : topR;
                Vector3 across = (bottomL[0] - bottomR[0]).Normalized();
                AddPrism(mesh, b[0], b[panels], member, member, SteelColour, across);
                AddPrism(mesh, b[0], t[1], member, member, SteelColour, across);
                AddPrism(mesh, t[1], t[panels - 1], member, member, SteelColour, across);
                AddPrism(mesh, t[panels - 1], b[panels], member, member, SteelColour, across);
                for (int k = 1; k < panels; k++)
                {
                    AddPrism(mesh, b[k], t[k], member * 0.8f, member * 0.8f, SteelColour, across);
                }

                int middle = panels / 2;
                for (int k = 1; k < panels - 1; k++)
                {
                    // Diagonals slope down toward mid-span (Pratt).
                    if (k < middle)
                    {
                        AddPrism(mesh, t[k], b[k + 1], member * 0.7f, member * 0.7f, SteelColour, across);
                    }
                    else
                    {
                        AddPrism(mesh, b[k], t[k + 1], member * 0.7f, member * 0.7f, SteelColour, across);
                    }
                }
            }

            for (int k = 1; k < panels; k++)
            {
                AddPrism(mesh, topL[k], topR[k], member * 0.7f, member * 0.7f, SteelColour, Vector3.Up);
            }
        }
    }

    /// <summary>Raised lifting-leaf frame and counterweight (Pegasus Bridge style).</summary>
    private static void AddBasculeFrame(NetMesh mesh, List<Sample> s, in Frame frame, double half)
    {
        double length = s[^1].Along;
        double peakAt = length * 0.22, footAt = length * 0.72;
        const double height = 6.5;
        const float member = 0.3f;
        Frame f = frame;   // local functions cannot capture 'in' parameters
        for (int side = 0; side < 2; side++)
        {
            double sign = side == 0 ? 1.0 : -1.0;
            Vector3 Point(double along, double up)
            {
                Sample p = At(s, along);
                (double dx, double dy) = Direction(s, along);
                double nx = -dy * half * sign, ny = dx * half * sign;
                return f.Local(p.East + nx, p.North + ny, p.Y + up);
            }

            Vector3 heel = Point(1.0, 0.3), peak = Point(peakAt, height), toe = Point(footAt, 0.3);
            (double dx0, double dy0) = Direction(s, 1.0);
            var across = new Vector3((float)-dy0, 0.0f, (float)-dx0);
            AddPrism(mesh, heel, peak, member, member * 1.6f, SteelColour, Vector3.Up);
            AddPrism(mesh, peak, toe, member, member * 1.6f, SteelColour, Vector3.Up);
            for (int k = 1; k <= 4; k++)
            {
                double along = 1.0 + (footAt - 1.0) * k / 5.0;
                double up = along <= peakAt
                    ? 0.3 + (height - 0.3) * (along - 1.0) / (peakAt - 1.0)
                    : 0.3 + (height - 0.3) * (footAt - along) / (footAt - peakAt);
                AddPrism(mesh, Point(along, 0.3), Point(along, up), member * 0.6f, member * 0.6f,
                    SteelColour, across);
            }

            // Counterweight box beside the heel.
            AddPrism(mesh, Point(0.5, -2.5), Point(0.5, 2.0), member * 2.5f, 1.6f, SteelColour, across);
        }
    }

    /// <summary>
    /// Rectangular prism along a → b (cross-section halfWidth × halfHeight). For
    /// vertical members pass the horizontal axis as <paramref name="sideHint"/>.
    /// </summary>
    private static void AddPrism(NetMesh mesh, Vector3 a, Vector3 b, float halfWidth,
        float halfHeight, Color colour, Vector3 sideHint)
    {
        Vector3 dir = b - a;
        float length = dir.Length();
        if (length < 1e-3f)
        {
            return;
        }

        dir /= length;
        Vector3 side = Math.Abs(dir.Y) > 0.95f
            ? (sideHint.LengthSquared() > 1e-6f ? sideHint.Normalized() : Vector3.Right)
            : dir.Cross(Vector3.Up).Normalized();
        Vector3 up = side.Cross(dir).Normalized();
        Vector3 w = side * halfWidth, h = up * halfHeight;
        Vector3[] corners = { w + h, -w + h, -w - h, w - h };
        for (int k = 0; k < 4; k++)
        {
            Vector3 c0 = corners[k], c1 = corners[(k + 1) % 4];
            mesh.Quad(a + c0, b + c0, b + c1, a + c1,
                new Vector2(0, (a + c0).Y), new Vector2(length, (b + c0).Y),
                new Vector2(length, (b + c1).Y), new Vector2(0, (a + c1).Y), colour);
        }

        // End caps (piers and parapet ends are visible).
        mesh.Quad(b + corners[0], b + corners[1], b + corners[2], b + corners[3],
            Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, colour);
        mesh.Quad(a + corners[0], a + corners[1], a + corners[2], a + corners[3],
            Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, colour);
    }
}
