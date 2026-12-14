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
public static partial class LandmarkKit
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

    /// <summary>
    /// Optional river/lake water surface height in the same local frame as
    /// <see cref="GroundHeight"/>, returning null over dry land.
    /// </summary>
    public delegate float? WaterHeight(float east, float north);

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

        /// <summary>Optional water surface sampler in landmark-local metres.</summary>
        public WaterHeight? Water { get; init; }

        /// <summary>Optional target reservoir waterline override in local metres above baseY.</summary>
        public float? ReservoirWaterLevelMeters { get; init; }

        /// <summary>Optional dam crest altitude override in local metres above baseY.</summary>
        public float? CrestAltitudeMeters { get; init; }

        /// <summary>Optional authored string ID (e.g. "barrage-de-vezins") for dam bay layout lookup.</summary>
        public string LandmarkId { get; init; } = "";

        /// <summary>Optional segmented damage reader for multi-section bridges and dams.</summary>
        public ISegmentedDamageReader? SegmentedDamage { get; init; }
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

        if (DestructionConfig.IsBridgeOrDamKind(kind))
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

}
