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
        Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud, Color colour, float halfWidth = 0.0f, float surfaceCode = 0.0f)
    {
        Add(a, ua, colour, halfWidth, surfaceCode);
        Add(b, ub, colour, halfWidth, surfaceCode);
        Add(c, uc, colour, halfWidth, surfaceCode);
        Add(a, ua, colour, halfWidth, surfaceCode);
        Add(c, uc, colour, halfWidth, surfaceCode);
        Add(d, ud, colour, halfWidth, surfaceCode);
    }

    public void QuadGradient(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
        Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud,
        Color ca, Color cb, Color cc, Color cd, float halfWidth = 0.0f, float surfaceCode = 0.0f)
    {
        Add(a, ua, ca, halfWidth, surfaceCode);
        Add(b, ub, cb, halfWidth, surfaceCode);
        Add(c, uc, cc, halfWidth, surfaceCode);
        Add(a, ua, ca, halfWidth, surfaceCode);
        Add(c, uc, cc, halfWidth, surfaceCode);
        Add(d, ud, cd, halfWidth, surfaceCode);
    }

    public void Triangle(Vector3 a, Vector3 b, Vector3 c,
        Vector2 ua, Vector2 ub, Vector2 uc, Color colour, float halfWidth = 0.0f, float surfaceCode = 0.0f)
    {
        Add(a, ua, colour, halfWidth, surfaceCode);
        Add(b, ub, colour, halfWidth, surfaceCode);
        Add(c, uc, colour, halfWidth, surfaceCode);
    }

    /// <summary>
    /// Emits a quad canonicalized to Godot 4 clockwise front-face winding with respect to
    /// <paramref name="outwardNormal"/> so <c>cull_back</c> never hides visible faces.
    /// </summary>
    public void QuadCw(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
        Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud,
        Vector3 outwardNormal, Color colour, float halfWidth = 0.0f, float surfaceCode = 0.0f)
    {
        TriangleCw(a, b, c, ua, ub, uc, outwardNormal, colour, halfWidth, surfaceCode);
        TriangleCw(a, c, d, ua, uc, ud, outwardNormal, colour, halfWidth, surfaceCode);
    }

    /// <summary>
    /// Emits a double-sided quad (front and back) for thin planar details rendered under <c>cull_back</c>.
    /// </summary>
    public void QuadDoubleSided(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
        Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud, Color colour, float halfWidth = 0.0f, float surfaceCode = 0.0f)
    {
        Quad(a, b, c, d, ua, ub, uc, ud, colour, halfWidth, surfaceCode);
        Quad(a, d, c, b, ua, ud, uc, ub, colour, halfWidth, surfaceCode);
    }

    /// <summary>
    /// Emits a vertex-colour gradient quad canonicalized to Godot 4 clockwise front-face winding.
    /// </summary>
    public void QuadGradientCw(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
        Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud,
        Vector3 outwardNormal, Color ca, Color cb, Color cc, Color cd, float halfWidth = 0.0f, float surfaceCode = 0.0f)
    {
        TriangleGradientCw(a, b, c, ua, ub, uc, outwardNormal, ca, cb, cc, halfWidth, surfaceCode);
        TriangleGradientCw(a, c, d, ua, uc, ud, outwardNormal, ca, cc, cd, halfWidth, surfaceCode);
    }

    /// <summary>
    /// Emits a triangle canonicalized to Godot 4 clockwise front-face winding with respect to
    /// <paramref name="outwardNormal"/>.
    /// </summary>
    public void TriangleCw(Vector3 a, Vector3 b, Vector3 c,
        Vector2 ua, Vector2 ub, Vector2 uc,
        Vector3 outwardNormal, Color colour, float halfWidth = 0.0f, float surfaceCode = 0.0f)
    {
        if (StructureStreamingMath.ShouldFlipToCw(
                a.X, a.Y, a.Z, b.X, b.Y, b.Z, c.X, c.Y, c.Z,
                outwardNormal.X, outwardNormal.Y, outwardNormal.Z))
        {
            (b, c) = (c, b);
            (ub, uc) = (uc, ub);
        }

        Add(a, ua, colour, halfWidth, surfaceCode);
        Add(b, ub, colour, halfWidth, surfaceCode);
        Add(c, uc, colour, halfWidth, surfaceCode);
    }

    private void TriangleGradientCw(Vector3 a, Vector3 b, Vector3 c,
        Vector2 ua, Vector2 ub, Vector2 uc,
        Vector3 outwardNormal, Color ca, Color cb, Color cc, float halfWidth = 0.0f, float surfaceCode = 0.0f)
    {
        if (StructureStreamingMath.ShouldFlipToCw(
                a.X, a.Y, a.Z, b.X, b.Y, b.Z, c.X, c.Y, c.Z,
                outwardNormal.X, outwardNormal.Y, outwardNormal.Z))
        {
            (b, c) = (c, b);
            (ub, uc) = (uc, ub);
            (cb, cc) = (cc, cb);
        }

        Add(a, ua, ca, halfWidth, surfaceCode);
        Add(b, ub, cb, halfWidth, surfaceCode);
        Add(c, uc, cc, halfWidth, surfaceCode);
    }

    private void Add(Vector3 position, Vector2 uv, Color colour, float halfWidth, float surfaceCode = 0.0f)
    {
        Vertices.Add(position);
        Uv.Add(uv);
        Uv2.Add(new Vector2(halfWidth, surfaceCode));
        Colors.Add(colour);
    }

    public ArrayMesh? Commit()
    {
        if (Vertices.Count == 0)
        {
            return null;
        }

        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Vertex, Vertices.ToArray());
        MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV, Uv.ToArray());
        MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV2, Uv2.ToArray());
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Color, Colors.ToArray());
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
public static partial class StructureNetwork
{
    // Material codes carried in COLOR.a (see network.gdshader).
    private const float Plain = 0.0f;
    private const float Road = 0.25f;
    private const float Rail = 0.5f;
    private const float Masonry = 0.75f;
    private const float Steel = 1.0f;
    /// <summary>Typical spacing of road points after simplification; only sizes mesh buffers.</summary>
    internal const double RoadPointSpacing = 10.0;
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

    /// <summary>Regional and local urbanity context for deterministic road surface classification.</summary>
    public readonly struct RoadSurfaceContext
    {
        public readonly RoadRegionStyle Region;
        public readonly RoadUrbanGrid? UrbanGrid;
        internal readonly bool HasValue;

        public RoadSurfaceContext(RoadRegionStyle region, RoadUrbanGrid? urbanGrid = null)
        {
            Region = region;
            UrbanGrid = urbanGrid;
            HasValue = true;
        }

        public float SampleUrbanity(double worldEast, double worldNorth) =>
            UrbanGrid?.SampleUrbanity(worldEast, worldNorth) ?? 0.0f;
    }

    [ThreadStatic]
    private static double t_lastTileOriginEast;
    [ThreadStatic]
    private static double t_lastTileOriginNorth;
    [ThreadStatic]
    private static bool t_lastTileIsBlock;
    [ThreadStatic]
    private static bool t_hasLastTileContext;
    [ThreadStatic]
    private static RoadSurfaceContext t_lastTileContext;

    /// <summary>
    /// Records the current worker thread's tile road-surface context so subsequent bridge calls
    /// for the same tile (e.g. parallel immediate prewarm) reuse the populated urban grid and
    /// regional style with zero extra allocations.
    /// </summary>
    internal static void SetThreadTileSurfaceContext(
        double originEast, double originNorth, bool isBlock, in RoadSurfaceContext context)
    {
        t_lastTileOriginEast = originEast;
        t_lastTileOriginNorth = originNorth;
        t_lastTileIsBlock = isBlock;
        t_lastTileContext = context;
        t_hasLastTileContext = true;
    }

    private static RoadSurfaceContext ResolveContext(
        in Frame frame, bool isBlock, in RoadSurfaceContext surface)
    {
        if (surface.HasValue)
        {
            return surface;
        }

        if (t_hasLastTileContext
            && t_lastTileIsBlock == isBlock
            && t_lastTileOriginEast == frame.OriginEast
            && t_lastTileOriginNorth == frame.OriginNorth)
        {
            return t_lastTileContext;
        }

        return surface;
    }

    private static void ResolveLineSurface(
        StructureCell.Line line,
        in Frame frame,
        bool isBlock,
        in RoadSurfaceContext surface,
        out Color colour,
        out float surfaceCode)
    {
        if (line.IsRail)
        {
            colour = KindColour(line.Kind);
            surfaceCode = 0.0f;
            return;
        }

        RoadSurfaceContext ctx = ResolveContext(in frame, isBlock, in surface);
        RoadSurfaceModel.ComputeLineMidpoint(line, frame.OriginEast, frame.OriginNorth, out double midE, out double midN);
        float urbanity = ctx.SampleUrbanity(midE, midN);
        RoadSurfaceStyle style = RoadSurfaceModel.Classify(line.Kind, midE, midN, line.Width, urbanity, ctx.Region);
        colour = new Color(style.R, style.G, style.B, Road);
        surfaceCode = style.ShaderCode;
    }

    /// <summary>
    /// True when a network mesh vertex colour belongs to a road ribbon/deck (<c>COLOR.a ≈ 0.25</c>)
    /// or railway track bed (<c>COLOR.a ≈ 0.50</c>), independent of surface RGB tinting.
    /// </summary>
    public static bool IsSurfaceDeck(Color color, bool isRail) =>
        isRail
            ? color.A > 0.37f && color.A < 0.62f
            : color.A > 0.12f && color.A < 0.37f;

    public static Color KindColour(StructureCell.LineKind kind)
    {
        if (kind is StructureCell.LineKind.Rail or StructureCell.LineKind.NarrowGauge or StructureCell.LineKind.RailService)
        {
            return kind switch
            {
                StructureCell.LineKind.Rail => new Color(0.40f, 0.38f, 0.35f, Rail),
                StructureCell.LineKind.RailService => new Color(0.36f, 0.33f, 0.30f, Rail),
                _ => new Color(0.42f, 0.40f, 0.36f, Rail),
            };
        }

        RoadSurfaceStyle style = RoadSurfaceModel.ClassifyDefault(kind);
        return new Color(style.R, style.G, style.B, Road);
    }

    internal static double Lift(StructureCell.LineKind kind) => kind switch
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
        in Frame frame, ITerrainSource map, bool isBlock = false,
        int cellX = 0, int cellY = 0, ISegmentedDamageReader? segmentedDamage = null,
        RoadSurfaceContext surface = default)
    {
        if (line.Points.Length < 4)
        {
            return 0;
        }

        ResolveLineSurface(line, in frame, isBlock, in surface, out Color lineColour, out float surfaceCode);

        if ((line.Flags & StructureCell.LineBridge) != 0
            && line.Bridge != StructureCell.Bridge.None)
        {
            return AddBridge(bridges, line, frame, map, cellX, cellY, segmentedDamage,
                cacheLine: true, roadColourOverride: lineColour, roadSurfaceCode: surfaceCode);
        }

        double lift = Lift(line.Kind);
        List<Sample> samples;
        bool nearWater = false;
        if (line.IsRail)
        {
            samples = Densify(line, frame, RailBed.SampleStepM);
            SeatOnRailBed(samples, map, lift);
        }
        else
        {
            samples = t_densifySamples ??= new List<Sample>(256);
            nearWater = RoadBed.Drape(map, line.Points, frame.OriginEast, frame.OriginNorth,
                line.Width * 0.5, lift, samples, t_waterCrossings ??= new List<RoadWaterCrossing>());
        }

        List<Sample> simplified = Simplify(samples, isBlock, line.IsRail);
        AddStrip(roads, simplified, frame, line.Width * 0.5, lineColour, surfaceCode);
        if (nearWater)
        {
            AddRoadWalls(roads, simplified, t_waterCrossings!, frame, map, line.Width * 0.5);
        }

        return samples.Count;
    }

    private static void SeatOnRailBed(List<Sample> samples, ITerrainSource map, double lift)
    {
        var bed = new RailBed();
        for (int i = 0; i < samples.Count; i++)
        {
            Sample s = samples[i];
            samples[i] = s with { Y = bed.HeightAt(map, s.East, s.North) + lift };
        }
    }

    /// <summary>Shared by the rail ribbon and its embankment, so both keep the same points.</summary>
    private static List<Sample> Simplify(List<Sample> samples, bool isBlock, bool isRail)
    {
        List<Sample> simplified = t_simplifiedSamples ??= new List<Sample>(256);
        StructureStreamingMath.SimplifyDrapedSamples(
            samples,
            simplified,
            isBlock ? StructureStreamingMath.BlockRoadMaxSpanMeters : StructureStreamingMath.CellRoadMaxSpanMeters,
            StructureStreamingMath.RoadMaxHorizErrorMeters,
            isBlock ? StructureStreamingMath.BlockRoadMaxVertErrorMeters : StructureStreamingMath.CellRoadMaxVertErrorMeters,
            isRail ? RailBed.MaxChordCutM : RoadBed.MaxChordCutM);
        return simplified;
    }

    // --------------------------------------------------------- network polish

    /// <summary>
    /// Emits an 8-triangle octagonal apron cap at a road junction, seated cleanly
    /// at <see cref="JunctionCapPlan.SurfaceLift"/> below the highest road class.
    /// </summary>
    public static void AddJunctionCap(NetMesh roads, in JunctionCapPlan cap,
        in Frame frame, ITerrainSource map, RoadSurfaceContext surface = default)
    {
        const int sides = 8;
        double r = cap.Radius;
        double lift = cap.SurfaceLift;
        float rf = (float)r;
        Color colour;
        float surfaceCode = 0.0f;
        if (cap.HighestKind is StructureCell.LineKind.Rail
            or StructureCell.LineKind.NarrowGauge
            or StructureCell.LineKind.RailService)
        {
            colour = KindColour(cap.HighestKind);
        }
        else
        {
            RoadSurfaceContext ctx = surface.HasValue ? surface : ResolveContext(in frame, isBlock: false, in surface);
            float urbanity = ctx.SampleUrbanity(cap.East, cap.North);
            RoadSurfaceStyle style = RoadSurfaceModel.Classify(
                cap.HighestKind, cap.East, cap.North, (float)(r * 2.0), urbanity, ctx.Region);
            colour = new Color(style.R, style.G, style.B, Road);
            surfaceCode = style.ShaderCode;
        }

        // Rim and centre sit on the drawn ground; a ridge under a wedge lifts the whole apron.
        var terrain = new DrawnTerrain();
        Span<double> rimE = stackalloc double[sides], rimN = stackalloc double[sides], rimY = stackalloc double[sides];
        double centerY = terrain.HeightAt(map, cap.East, cap.North);
        const double stepAngle = Math.PI * 2.0 / sides;
        for (int k = 0; k < sides; k++)
        {
            rimE[k] = cap.East + r * Math.Cos(k * stepAngle);
            rimN[k] = cap.North + r * Math.Sin(k * stepAngle);
            rimY[k] = terrain.HeightAt(map, rimE[k], rimN[k]);
        }

        double ridge = 0.0;
        for (int k = 0; k < sides; k++)
        {
            int n = (k + 1) % sides;
            ridge = Math.Max(ridge, terrain.HeightAt(map, 0.5 * (cap.East + rimE[k]), 0.5 * (cap.North + rimN[k]))
                - 0.5 * (centerY + rimY[k]));
            ridge = Math.Max(ridge, terrain.HeightAt(map, 0.5 * (rimE[n] + rimE[k]), 0.5 * (rimN[n] + rimN[k]))
                - 0.5 * (rimY[n] + rimY[k]));
        }

        lift += ridge;
        Vector3 center = frame.Local(cap.East, cap.North, centerY + lift);
        Vector2 centerUv = Vector2.Zero;
        Vector3 prev = frame.Local(rimE[0], rimN[0], rimY[0] + lift);

        for (int k = 1; k <= sides; k++)
        {
            int rim = k % sides;
            Vector3 next = frame.Local(rimE[rim], rimN[rim], rimY[rim] + lift);
            Vector2 uvPrev = new(rf * 0.68f, (k - 1) * rf * 0.8f);
            Vector2 uvNext = new(rf * 0.68f, k * rf * 0.8f);
            roads.TriangleCw(center, next, prev, centerUv, uvNext, uvPrev, Vector3.Up, colour, rf, surfaceCode);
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

        // The deck meets the rails, so it can never sit below the rail bed on either side.
        var bed = new RailBed();
        double railBack = bed.HeightAt(map, ce - st * tdx, cn - st * tdy);
        double railFront = bed.HeightAt(map, ce + st * tdx, cn + st * tdy);
        double g0 = Math.Max(RoadBed.HeightAt(map, c0e, c0n), railBack);
        double g1 = Math.Max(RoadBed.HeightAt(map, c1e, c1n), railBack);
        double g2 = Math.Max(RoadBed.HeightAt(map, c2e, c2n), railFront);
        double g3 = Math.Max(RoadBed.HeightAt(map, c3e, c3n), railFront);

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

        Vector3 r0 = frame.Local(m0e, m0n, RoadBed.HeightAt(map, m0e, m0n) + lc.RoadLift);
        Vector3 r3 = frame.Local(m3e, m3n, RoadBed.HeightAt(map, m3e, m3n) + lc.RoadLift);
        Vector3 r1 = frame.Local(p1e, p1n, RoadBed.HeightAt(map, p1e, p1n) + lc.RoadLift);
        Vector3 r2 = frame.Local(p2e, p2n, RoadBed.HeightAt(map, p2e, p2n) + lc.RoadLift);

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
        IReadOnlyList<RailEmbankmentNode> nodes, in Frame frame, ITerrainSource map, bool isBlock = false)
    {
        if (run.NodeCount < 2)
        {
            return;
        }

        Vector3 prevTopL = default, prevTopR = default, prevFootL = default, prevFootR = default;
        float prevAlong = 0.0f;
        double prevE = 0.0, prevN = 0.0;

        // Along carries the node index here: it only selects the matching normal below.
        List<Sample> samples = t_densifySamples ??= new List<Sample>(256);
        samples.Clear();
        for (int i = 0; i < run.NodeCount; i++)
        {
            RailEmbankmentNode n = nodes[run.StartNode + i];
            samples.Add(new Sample(n.East, n.North, i, 0.0));
        }

        SeatOnRailBed(samples, map, run.Lift);
        List<Sample> kept = Simplify(samples, isBlock, isRail: true);
        for (int i = 0; i < kept.Count; i++)
        {
            RailEmbankmentNode n = nodes[run.StartNode + (int)kept[i].Along];
            double centerY = kept[i].Y;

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

    /// <summary>Flat ribbon through samples with mitred joints (UV: across, along; UV2: half-width, surface code).</summary>
    private static void AddStrip(NetMesh mesh, List<Sample> s, in Frame frame, double half,
        Color colour, float surfaceCode = 0.0f)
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
            left[i] = frame.Local(s[i].East + nx * half, s[i].North + ny * half, s[i].Y + s[i].Bank);
            right[i] = frame.Local(s[i].East - nx * half, s[i].North - ny * half, s[i].Y - s[i].Bank);
        }

        float h = (float)half;
        for (int i = 0; i < s.Count - 1; i++)
        {
            float a0 = (float)s[i].Along, a1 = (float)s[i + 1].Along;
            mesh.QuadCw(left[i], left[i + 1], right[i + 1], right[i],
                new Vector2(-h, a0), new Vector2(-h, a1), new Vector2(h, a1), new Vector2(h, a0),
                Vector3.Up, colour, h, surfaceCode);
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

    // Bridge geometry methods live in StructureNetwork.Bridges.cs.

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
        ReadOnlySpan<Vector3> corners = stackalloc Vector3[] { w + h, -w + h, -w - h, w - h };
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
