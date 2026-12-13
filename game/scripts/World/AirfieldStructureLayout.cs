using System;
using System.Collections.Generic;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Seating policy for a 1944 airfield structure or equipment item on sloped terrain.
/// </summary>
public enum AirfieldSeatingMode
{
    /// <summary>Rigid building kept plumb vertical with below-grade foundation footings.</summary>
    PlumbWithFootings = 0,

    /// <summary>Ground-hugging object (revetment, vehicle, tent, stack, ground pad) tilted to local terrain normal.</summary>
    FollowTerrainSlope = 1,
}

/// <summary>
/// Static metric &amp; budget descriptor for one authored airfield GLB under
/// <c>game/assets/airfields/models/&lt;ModelId&gt;.glb</c>.
/// </summary>
public sealed record AirfieldModelSpec(
    string ModelId,
    double HalfWidthMeters,
    double HalfLengthMeters,
    double FootingDepthMeters,
    AirfieldSeatingMode Seating,
    int Triangles,
    int MaterialSurfaces,
    float VisibilityRangeEndMeters,
    bool CastShadows,
    float ContactShadowOpacity,
    bool WallOnlyContactShadow = false);

/// <summary>
/// One placed structure or equipment instance in airfield-local coordinates:
/// <paramref name="EastOffset"/> metres east of <c>Airfield.East</c>,
/// <paramref name="Along"/> metres north of <c>Airfield.SouthThreshold</c>,
/// <paramref name="YawDeg"/> CCW around +Y from North (-Z).
/// </summary>
public readonly record struct AirfieldPlacement(
    string ModelId,
    double EastOffset,
    double Along,
    double YawDeg,
    string Tag);

/// <summary>
/// Computed 3D ground seating transform (in airfield-local ENU/Godot coordinates)
/// produced by <see cref="AirfieldStructureLayout.ComputeSeating"/>.
/// </summary>
public readonly record struct AirfieldSeatingResult(
    double BaseY,
    double NormalX,
    double NormalY,
    double NormalZ,
    double FootprintReliefSpan);

/// <summary>
/// Procedural colour-only airfield prop categories rendered via batched single-material
/// <c>MultiMeshInstance3D</c> meshes (zero external textures, ADR-0015).
/// </summary>
public enum AirfieldPropKind
{
    /// <summary>E-shaped double-bay sod/earth-banked fighter revetment with timber/corrugated inner lining.</summary>
    EpenRevetment = 0,

    /// <summary>PSP Marston-mat or poured concrete dispersal hardstand pad inside each fighter pen.</summary>
    HardstandPad = 1,

    /// <summary>Cluster of stacked 44-gal aviation fuel drums on timber cradles.</summary>
    FuelDrumStack = 2,

    /// <summary>Two-wheeled hand-towed airfield refuelling bowser cart with pump and hose.</summary>
    RefuelBowserCart = 3,

    /// <summary>Whitewashed and striped gable perimeter blast/boundary warning marker.</summary>
    PerimeterMarker = 4,

    /// <summary>Octagonal sandbagged corner AA gun pit with earth berm, ammo boxes, and static light AA mount.</summary>
    SandbagAaPit = 5,

    /// <summary>Hangar apron ground-crew cluster: A-frame towbar, paired wheel chocks, crates, and trestle.</summary>
    ApronSupportCluster = 6,
}

/// <summary>Static metric &amp; LOD descriptor for a procedural colour-only airfield prop type.</summary>
public sealed record AirfieldPropSpec(
    AirfieldPropKind Kind,
    string PropId,
    double HalfWidthMeters,
    double HalfLengthMeters,
    double FootingDepthMeters,
    AirfieldSeatingMode Seating,
    float VisibilityRangeEndMeters,
    float VisibilityRangeEndMarginMeters,
    bool CastShadows,
    bool IsGroundPad = false);

/// <summary>One deterministically planned procedural airfield prop instance in airfield-local coordinates.</summary>
public readonly record struct AirfieldPropPlacement(
    AirfieldPropKind Kind,
    double EastOffset,
    double Along,
    double YawDeg,
    string Tag,
    AirfieldSurfaceType SurfaceStyle);

/// <summary>Per-profile summary of planned procedural props and MultiMesh draw calls.</summary>
public readonly record struct AirfieldPropBudget(
    string ProfileId,
    int PropCount,
    int BatchedDrawCalls,
    int RevetmentBays,
    int HardstandPads,
    int CornerAaPits,
    int PerimeterMarkers);

/// <summary>
/// Per-profile layout summary for budgets and verification.
/// </summary>
public readonly record struct AirfieldProfileBudget(
    string ProfileId,
    int ObjectCount,
    int UniqueModels,
    int TotalTriangles,
    int BatchedDrawCalls,
    int ContactShadowCount);

/// <summary>
/// Pure engine-free catalog and layout definitions for period 1944 airfield buildings
/// and ground equipment across all four <see cref="AirfieldSurfaceProfile"/> profiles.
/// Presentation only: never affects <see cref="AirfieldSurface"/> physics or take-off gates.
/// </summary>
public static class AirfieldStructureLayout
{
    /// <summary>
    /// Minimum clear lateral margin from the active runway edge (x = +-22 m) to the
    /// nearest bounding edge of any placed building or ground equipment.
    /// </summary>
    public const double MinRunwayEdgeClearanceMeters = 10.0;

    public const double RunwayHalfWidthMeters = 22.0;
    public const double RunwayLengthMeters = 1200.0;
    public const double ClearZoneHalfWidthMeters = 152.0;

    /// <summary>Catalog of all 19 authored low-poly airfield GLBs (exact measured tris/mats).</summary>
    public static readonly IReadOnlyDictionary<string, AirfieldModelSpec> Catalog =
        new Dictionary<string, AirfieldModelSpec>(StringComparer.OrdinalIgnoreCase)
        {
            // RAF / 2nd TAF Normandy ALG kit (14 models)
            ["raf-blister-hangar"] = new("raf-blister-hangar", 11.2, 7.1, 1.0, AirfieldSeatingMode.PlumbWithFootings, 1764, 4, 6500f, true, 0.52f),
            ["raf-nissen-hut"] = new("raf-nissen-hut", 2.6, 5.6, 0.9, AirfieldSeatingMode.PlumbWithFootings, 1456, 4, 4500f, true, 0.50f),
            ["raf-bell-tent"] = new("raf-bell-tent", 2.3, 2.3, 0.10, AirfieldSeatingMode.FollowTerrainSlope, 196, 2, 2400f, true, 0.44f),
            ["raf-ridge-tent"] = new("raf-ridge-tent", 2.3, 2.3, 0.10, AirfieldSeatingMode.FollowTerrainSlope, 146, 2, 2400f, true, 0.44f),
            ["raf-control-caravan"] = new("raf-control-caravan", 1.3, 2.9, 0.0, AirfieldSeatingMode.FollowTerrainSlope, 1092, 5, 3200f, true, 0.55f),
            ["raf-signals-square"] = new("raf-signals-square", 6.2, 6.2, 0.15, AirfieldSeatingMode.FollowTerrainSlope, 204, 4, 4200f, false, 0.0f),
            ["raf-fuel-bowser"] = new("raf-fuel-bowser", 1.25, 3.1, 0.0, AirfieldSeatingMode.FollowTerrainSlope, 792, 5, 2400f, true, 0.56f),
            ["raf-service-truck"] = new("raf-service-truck", 1.1, 2.3, 0.0, AirfieldSeatingMode.FollowTerrainSlope, 640, 4, 2400f, true, 0.54f),
            ["raf-tractor"] = new("raf-tractor", 1.0, 2.0, 0.0, AirfieldSeatingMode.FollowTerrainSlope, 520, 3, 2200f, true, 0.52f),
            ["raf-blast-pen"] = new("raf-blast-pen", 10.6, 9.3, 0.35, AirfieldSeatingMode.FollowTerrainSlope, 416, 4, 5500f, true, 0.42f, WallOnlyContactShadow: true),
            ["raf-blast-pen-camo"] = new("raf-blast-pen-camo", 10.6, 9.3, 0.35, AirfieldSeatingMode.FollowTerrainSlope, 1400, 6, 5500f, true, 0.42f, WallOnlyContactShadow: true),
            ["raf-windsock"] = new("raf-windsock", 2.2, 2.2, 0.60, AirfieldSeatingMode.PlumbWithFootings, 220, 2, 2600f, true, 0.28f),
            ["raf-dispersal-hut"] = new("raf-dispersal-hut", 4.1, 2.7, 0.85, AirfieldSeatingMode.PlumbWithFootings, 278, 4, 3800f, true, 0.50f),
            ["raf-supply-stack"] = new("raf-supply-stack", 2.2, 1.6, 0.05, AirfieldSeatingMode.FollowTerrainSlope, 672, 4, 1800f, true, 0.48f),

            // RAF Bomber Command Class-A Concrete Station additions (2 models)
            ["raf-t2-hangar"] = new("raf-t2-hangar", 21.8, 37.2, 1.4, AirfieldSeatingMode.PlumbWithFootings, 922, 5, 8000f, true, 0.56f),
            ["raf-watch-office-12779"] = new("raf-watch-office-12779", 7.0, 7.2, 1.25, AirfieldSeatingMode.PlumbWithFootings, 1512, 5, 6500f, true, 0.54f),

            // Generic Luftwaffe Fliegerhorst / Feldflugplatz additions (3 models; zero insignia)
            ["lw-hangar"] = new("lw-hangar", 23.2, 18.8, 1.4, AirfieldSeatingMode.PlumbWithFootings, 454, 5, 7500f, true, 0.56f),
            ["lw-flak-position"] = new("lw-flak-position", 3.7, 3.7, 0.32, AirfieldSeatingMode.FollowTerrainSlope, 572, 4, 3000f, true, 0.44f),
            ["lw-control-building"] = new("lw-control-building", 6.2, 5.2, 1.2, AirfieldSeatingMode.PlumbWithFootings, 298, 5, 6000f, true, 0.52f),

            // Regional 1940-1945 continental airfield kits (17 models; ADR-0015 colour-only PBR)
            ["raf-e-pen-brick"] = new("raf-e-pen-brick", 9.3, 5.4, 0.80, AirfieldSeatingMode.PlumbWithFootings, 156, 4, 5200f, true, 0.44f),
            ["raf-bellman-hangar"] = new("raf-bellman-hangar", 14.6, 11.1, 1.10, AirfieldSeatingMode.PlumbWithFootings, 260, 4, 7200f, true, 0.54f),
            ["raf-pillbox-fw3"] = new("raf-pillbox-fw3", 2.6, 2.6, 0.65, AirfieldSeatingMode.PlumbWithFootings, 152, 3, 2800f, true, 0.44f),
            ["lw-splitterbox"] = new("lw-splitterbox", 9.4, 7.3, 0.55, AirfieldSeatingMode.FollowTerrainSlope, 96, 3, 5200f, true, 0.42f),
            ["lw-barrack-wood"] = new("lw-barrack-wood", 9.1, 3.7, 0.90, AirfieldSeatingMode.PlumbWithFootings, 296, 5, 4800f, true, 0.50f),
            ["vvs-kaponir"] = new("vvs-kaponir", 9.2, 7.1, 0.50, AirfieldSeatingMode.FollowTerrainSlope, 236, 3, 5000f, true, 0.42f),
            ["vvs-zemlyanka"] = new("vvs-zemlyanka", 3.3, 2.7, 0.90, AirfieldSeatingMode.PlumbWithFootings, 124, 3, 3000f, true, 0.46f),
            ["vvs-hangar-arch"] = new("vvs-hangar-arch", 14.1, 11.1, 1.10, AirfieldSeatingMode.PlumbWithFootings, 164, 3, 7200f, true, 0.54f),
            ["vvs-control-tower"] = new("vvs-control-tower", 3.3, 3.2, 1.00, AirfieldSeatingMode.PlumbWithFootings, 100, 5, 6000f, true, 0.52f),
            ["ita-hangar-nervi"] = new("ita-hangar-nervi", 17.1, 12.1, 1.20, AirfieldSeatingMode.PlumbWithFootings, 648, 3, 7800f, true, 0.56f),
            ["ita-palazzina-comando"] = new("ita-palazzina-comando", 6.9, 4.5, 1.00, AirfieldSeatingMode.PlumbWithFootings, 144, 4, 6200f, true, 0.52f),
            ["med-stone-blast-pen"] = new("med-stone-blast-pen", 9.3, 7.3, 0.50, AirfieldSeatingMode.FollowTerrainSlope, 72, 3, 5200f, true, 0.42f),
            ["desert-sandbag-pen"] = new("desert-sandbag-pen", 8.5, 6.9, 0.40, AirfieldSeatingMode.FollowTerrainSlope, 84, 3, 4800f, true, 0.40f),
            ["desert-tent-camp"] = new("desert-tent-camp", 4.8, 3.3, 0.15, AirfieldSeatingMode.FollowTerrainSlope, 156, 3, 2800f, true, 0.44f),
            ["desert-stone-watchhouse"] = new("desert-stone-watchhouse", 3.4, 3.2, 0.90, AirfieldSeatingMode.PlumbWithFootings, 116, 4, 5800f, true, 0.52f),
            ["nordic-timber-tower"] = new("nordic-timber-tower", 3.4, 3.4, 1.10, AirfieldSeatingMode.PlumbWithFootings, 80, 4, 6000f, true, 0.52f),
            ["nordic-camo-shelter"] = new("nordic-camo-shelter", 8.3, 6.9, 0.60, AirfieldSeatingMode.PlumbWithFootings, 108, 3, 5200f, true, 0.46f),
        };

    // -------------------------------------------------------------------------
    // Profile 1: RAF / 2nd TAF Normandy Advanced Landing Ground (PSP/SMT, 1944)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] NormandyAlgPlacements =
    {
        // East South Control & Signals Post (frames cleanly behind the Spitfire in 04-airfield-ground.jpg)
        new("raf-control-caravan",   48.5,  70.0,   62.0, "flying-control-caravan"),
        new("raf-windsock",          46.5,  83.0,   25.0, "windsock"),
        new("raf-signals-square",    65.0,  86.0,    0.0, "signals-square"),
        new("raf-dispersal-hut",     68.0,  62.0,   90.0, "east-readiness-hut"),
        new("raf-fuel-bowser",       56.0,  61.0,   42.0, "east-south-bowser"),
        new("raf-service-truck",     64.0,  49.0,   18.0, "east-south-truck"),
        new("raf-supply-stack",      57.5,  54.5,   12.0, "east-south-supply"),
        new("raf-bell-tent",         84.0,  68.0,   60.0, "east-camp-bell-1"),
        new("raf-bell-tent",         92.0,  58.0,  110.0, "east-camp-bell-2"),
        new("raf-bell-tent",         85.0,  47.0,   25.0, "east-camp-bell-3"),
        new("raf-ridge-tent",        82.0,  84.0,   85.0, "east-camp-ridge-1"),
        new("raf-ridge-tent",        92.0,  76.0,   85.0, "east-camp-ridge-2"),

        // Showcase South-East Camouflaged Blast Pen (mouth faces North = yaw 0 for ground-spawned Spitfire!)
        new("raf-blast-pen-camo",    66.0,  28.0,    0.0, "pen-e1-showcase-camo"),
        new("raf-fuel-bowser",       73.5,  42.5,  155.0, "pen-e1-bowser"),
        new("raf-tractor",           58.5,  41.5, -115.0, "pen-e1-tractor"),
        new("raf-supply-stack",      79.5,  36.0,  -22.0, "pen-e1-supply"),

        // East Mid-Field Dispersal Pens along east perimeter
        new("raf-blast-pen",         72.0, 320.0,   90.0, "pen-e2"),
        new("raf-blast-pen",         72.0, 620.0,   90.0, "pen-e3"),
        new("raf-supply-stack",      76.0, 636.0,   80.0, "pen-e3-supply"),

        // West South Marshalling Bay 0 (beside takeoff threshold, flat deck x = -54..-22, along = 76..154)
        new("raf-dispersal-hut",    -79.0, 115.0,  -90.0, "west-bay0-dispersal-hut"),
        new("raf-tractor",          -47.0, 134.0,  -55.0, "west-bay0-tractor"),
        new("raf-supply-stack",     -48.0,  94.0,  -15.0, "west-bay0-supply"),
        new("raf-ridge-tent",       -90.0, 104.0,  -85.0, "west-bay0-ridge"),
        new("raf-bell-tent",        -92.0, 126.0,  -40.0, "west-bay0-bell-1"),
        new("raf-bell-tent",        -94.0,  88.0,   35.0, "west-bay0-bell-2"),

        // West Perimeter Track Dispersal Blast Pens (spaced 115-140 m along perimeter loop)
        new("raf-blast-pen",        -74.0, 235.0,  -90.0, "pen-w1"),
        new("raf-supply-stack",     -80.0, 253.0,  -85.0, "pen-w1-supply"),
        new("raf-blast-pen-camo",   -76.0, 360.0,  -90.0, "pen-w2-camo"),
        new("raf-fuel-bowser",      -58.0, 344.0, -145.0, "pen-w2-bowser"),

        // West Main Servicing Apron (Bay 1 flat deck x = -66..-22, along = 490..570): twin Blister Hangars
        new("raf-blister-hangar",   -58.5, 508.0,  -90.0, "blister-hangar-south"),
        new("raf-blister-hangar",   -58.5, 550.0,  -90.0, "blister-hangar-north"),
        new("raf-service-truck",    -44.0, 498.0,  -28.0, "bay1-truck"),
        new("raf-supply-stack",     -48.0, 564.0,    0.0, "bay1-supply"),
        new("raf-nissen-hut",       -92.0, 486.0,  -90.0, "nissen-ops-1"),
        new("raf-nissen-hut",       -92.0, 502.0,  -90.0, "nissen-ops-2"),
        new("raf-nissen-hut",       -92.0, 524.0,  -90.0, "nissen-armoury-3"),
        new("raf-nissen-hut",       -92.0, 542.0,  -90.0, "nissen-stores-4"),
        new("raf-nissen-hut",      -110.0, 508.0,    0.0, "nissen-mess-5"),
        new("raf-nissen-hut",      -110.0, 534.0,    0.0, "nissen-crew-6"),

        // West North Dispersal Pens along north perimeter loop
        new("raf-blast-pen",        -76.0, 670.0,  -90.0, "pen-w3"),
        new("raf-supply-stack",     -81.0, 688.0,  -90.0, "pen-w3-supply"),
        new("raf-blast-pen",        -76.0, 810.0,  -90.0, "pen-w4"),
        new("raf-blast-pen-camo",   -74.0, 945.0, -102.0, "pen-w5-camo"),
    };

    // -------------------------------------------------------------------------
    // Profile 2: RAF Bomber Command Class-A Concrete Station
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] RafBomberClassAPlacements =
    {
        // East Watch Office (Air Ministry Drawing 12779/41), Signals Square, Windsock & Technical Site
        new("raf-watch-office-12779", 54.0,  86.0,   90.0, "watch-office-12779"),
        new("raf-windsock",           46.5, 108.0,   25.0, "windsock"),
        new("raf-signals-square",     66.0,  64.0,    0.0, "signals-square"),
        new("raf-fuel-bowser",        54.0,  50.0,   35.0, "classa-east-bowser"),
        new("raf-service-truck",      64.0,  46.0,   15.0, "classa-east-truck"),
        new("raf-nissen-hut",         82.0,  62.0,   90.0, "classa-tech-nissen-1"),
        new("raf-nissen-hut",         82.0,  78.0,   90.0, "classa-tech-nissen-2"),
        new("raf-nissen-hut",         82.0,  94.0,   90.0, "classa-tech-nissen-3"),
        new("raf-dispersal-hut",      72.0, 112.0,   90.0, "classa-briefing-hut"),
        new("raf-supply-stack",       72.0,  46.0,    0.0, "classa-east-supply"),

        // West Bay 0 marshalling support
        new("raf-dispersal-hut",     -79.0, 115.0,  -90.0, "classa-west-dispersal"),
        new("raf-tractor",           -48.0, 130.0,  -60.0, "classa-bay0-tractor"),
        new("raf-fuel-bowser",       -48.0,  98.0,  -20.0, "classa-bay0-bowser"),
        new("raf-supply-stack",      -48.0,  84.0,  -10.0, "classa-bay0-supply"),

        // West Bay 1: full-size Type T2 Hangar (34.6 x 73.2 m, open doors facing East onto apron) + Nissen camp
        new("raf-t2-hangar",         -94.0, 530.0,  -90.0, "t2-hangar-main"),
        new("raf-service-truck",     -44.0, 498.0,  -30.0, "classa-bay1-truck"),
        new("raf-tractor",           -46.0, 558.0,  -75.0, "classa-bay1-tractor"),
        new("raf-supply-stack",      -48.0, 566.0,    0.0, "classa-bay1-supply"),
        new("raf-nissen-hut",        -84.0, 456.0,    0.0, "classa-hangar-nissen-1"),
        new("raf-nissen-hut",        -98.0, 456.0,    0.0, "classa-hangar-nissen-2"),
        new("raf-nissen-hut",        -84.0, 604.0,    0.0, "classa-hangar-nissen-3"),
        new("raf-nissen-hut",        -98.0, 604.0,    0.0, "classa-hangar-nissen-4"),
    };

    // -------------------------------------------------------------------------
    // Profile 3: Luftwaffe Fliegerhorst (permanent paved base, zero insignia)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] LuftwaffeFliegerhorstPlacements =
    {
        // East Flugleitung (operations building), Windsock & Flak positions
        new("lw-control-building",    54.0,  88.0,   90.0, "lw-flugleitung"),
        new("raf-windsock",           46.5, 108.0,   25.0, "windsock"),
        new("lw-flak-position",       54.0,  48.0,   45.0, "lw-flak-se"),
        new("lw-flak-position",       58.0, 620.0,   15.0, "lw-flak-ne"),
        new("lw-flak-position",      -60.0, 186.0,  -45.0, "lw-flak-sw"),
        new("lw-flak-position",      -64.0, 780.0,  -20.0, "lw-flak-nw"),
        new("raf-supply-stack",       64.0,  66.0,   20.0, "lw-east-supply"),
        new("raf-fuel-bowser",        56.0,  70.0,   45.0, "lw-east-bowser"),

        // West Bay 1: twin Luftwaffe Flugzeughallen (40 x 32 m, doors facing East onto concrete apron)
        new("lw-hangar",             -80.0, 502.0,  -90.0, "lw-hangar-south"),
        new("lw-hangar",             -80.0, 558.0,  -90.0, "lw-hangar-north"),
        new("raf-fuel-bowser",       -48.0, 530.0,  -40.0, "lw-bay1-bowser"),
        new("raf-supply-stack",      -50.0, 484.0,    0.0, "lw-bay1-supply"),

        // Perimeter blast pens
        new("raf-blast-pen",         -74.0, 290.0,  -90.0, "lw-pen-w1"),
        new("raf-blast-pen-camo",    -74.0, 675.0,  -90.0, "lw-pen-w2-camo"),
        new("raf-blast-pen",          72.0, 340.0,   90.0, "lw-pen-e1"),
    };

    // -------------------------------------------------------------------------
    // Profile 4: Luftwaffe Feldflugplatz / Forward Grass Strip (zero insignia)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] LuftwaffeFeldflugplatzPlacements =
    {
        // East forward field control & flak
        new("raf-dispersal-hut",      56.0,  78.0,   90.0, "feld-ops-hut"),
        new("raf-windsock",           46.5,  98.0,   25.0, "windsock"),
        new("lw-flak-position",       54.0,  46.0,   35.0, "feld-flak-se"),
        new("lw-flak-position",      -60.0, 184.0,  -40.0, "feld-flak-sw"),
        new("lw-flak-position",       62.0, 580.0,   20.0, "feld-flak-ne"),
        new("raf-ridge-tent",         74.0,  66.0,   80.0, "feld-tent-1"),
        new("raf-ridge-tent",         74.0,  84.0,   80.0, "feld-tent-2"),
        new("raf-bell-tent",          84.0,  74.0,   40.0, "feld-bell-1"),
        new("raf-supply-stack",       62.0,  58.0,   15.0, "feld-east-supply"),
        new("raf-fuel-bowser",        55.0,  64.0,   50.0, "feld-east-bowser"),

        // Dispersed camo & sandbagged blast pens along grass strip perimeter
        new("raf-blast-pen-camo",     66.0,  28.0,    0.0, "feld-pen-e1-camo"),
        new("raf-blast-pen",         -72.0, 260.0,  -90.0, "feld-pen-w1"),
        new("raf-blast-pen-camo",    -74.0, 520.0,  -90.0, "feld-pen-w2-camo"),
        new("raf-dispersal-hut",     -62.0, 558.0,  -90.0, "feld-west-hut"),
        new("raf-supply-stack",      -58.0, 545.0,  -15.0, "feld-west-supply"),
        new("raf-blast-pen",         -72.0, 760.0,  -90.0, "feld-pen-w3"),
    };

    // -------------------------------------------------------------------------
    // Profile 5: North Africa Desert ALG (desert-alg)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] DesertAlgPlacements =
    {
        new("desert-stone-watchhouse", 54.0,  84.0,   90.0, "desert-watchhouse"),
        new("raf-windsock",            46.5, 102.0,   25.0, "windsock"),
        new("raf-signals-square",      68.0,  64.0,    0.0, "signals-square"),
        new("desert-tent-camp",        84.0,  66.0,   80.0, "desert-east-camp-1"),
        new("desert-tent-camp",        84.0,  86.0,   95.0, "desert-east-camp-2"),
        new("raf-fuel-bowser",         54.0,  60.0,   40.0, "desert-east-bowser-1"),
        new("raf-fuel-bowser",         62.0,  48.0,   20.0, "desert-east-bowser-2"),
        new("raf-service-truck",       72.0,  46.0,   12.0, "desert-east-truck"),
        new("raf-tractor",             56.0, 114.0,  -45.0, "desert-east-tractor"),
        new("raf-supply-stack",        62.0,  94.0,   10.0, "desert-east-supply"),
        new("desert-sandbag-pen",      72.0, 290.0,   90.0, "desert-pen-e1"),
        new("desert-sandbag-pen",      72.0, 610.0,   90.0, "desert-pen-e2"),

        new("desert-tent-camp",       -84.0, 110.0,  -90.0, "desert-west-camp-1"),
        new("desert-tent-camp",       -84.0, 520.0,  -90.0, "desert-west-camp-2"),
        new("raf-fuel-bowser",        -52.0, 104.0,  -30.0, "desert-bay0-bowser"),
        new("raf-tractor",            -52.0, 134.0,  -50.0, "desert-bay0-tractor"),
        new("raf-supply-stack",       -54.0, 120.0,    0.0, "desert-bay0-supply"),
        new("raf-service-truck",      -54.0, 502.0,  -25.0, "desert-bay1-truck"),
        new("raf-fuel-bowser",        -54.0, 540.0,  -60.0, "desert-bay1-bowser"),
        new("raf-supply-stack",       -62.0, 558.0,   15.0, "desert-bay1-supply"),
        new("desert-sandbag-pen",     -74.0, 240.0,  -90.0, "desert-pen-w1"),
        new("desert-sandbag-pen",     -74.0, 380.0,  -90.0, "desert-pen-w2"),
        new("desert-sandbag-pen",     -74.0, 680.0,  -90.0, "desert-pen-w3"),
        new("raf-supply-stack",       -62.0, 698.0,    0.0, "desert-west-supply"),
    };

    // -------------------------------------------------------------------------
    // Profile 6: RAF Fighter Command Sector Station (raf-fighter-sector)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] RafFighterSectorPlacements =
    {
        new("raf-watch-office-12779",  54.0,  86.0,   90.0, "sector-watch-office"),
        new("raf-windsock",            46.5, 108.0,   25.0, "windsock"),
        new("raf-signals-square",      68.0,  64.0,    0.0, "signals-square"),
        new("raf-pillbox-fw3",         52.0,  42.0,   45.0, "sector-pillbox-se"),
        new("raf-pillbox-fw3",        -58.0, 186.0,  -45.0, "sector-pillbox-sw"),
        new("raf-pillbox-fw3",         62.0, 640.0,   15.0, "sector-pillbox-ne"),
        new("raf-fuel-bowser",         54.0,  60.0,   35.0, "sector-east-bowser"),
        new("raf-service-truck",       64.0,  46.0,   15.0, "sector-east-truck"),
        new("raf-supply-stack",        72.0,  46.0,    0.0, "sector-east-supply"),
        new("raf-e-pen-brick",         72.0, 280.0,   90.0, "sector-epen-e1"),
        new("raf-e-pen-brick",         72.0, 560.0,   90.0, "sector-epen-e2"),

        new("raf-bellman-hangar",     -80.0, 504.0,  -90.0, "sector-bellman-south"),
        new("raf-bellman-hangar",     -80.0, 558.0,  -90.0, "sector-bellman-north"),
        new("raf-nissen-hut",         -88.0, 464.0,    0.0, "sector-nissen-1"),
        new("raf-nissen-hut",        -102.0, 464.0,    0.0, "sector-nissen-2"),
        new("raf-fuel-bowser",        -50.0, 518.0,  -35.0, "sector-bay1-bowser"),
        new("raf-service-truck",      -48.0, 544.0,  -20.0, "sector-bay1-truck"),
        new("raf-tractor",            -50.0, 128.0,  -55.0, "sector-bay0-tractor"),
        new("raf-fuel-bowser",        -50.0,  96.0,  -20.0, "sector-bay0-bowser"),
        new("raf-supply-stack",       -52.0,  82.0,    0.0, "sector-bay0-supply"),
        new("raf-e-pen-brick",        -74.0, 260.0,  -90.0, "sector-epen-w1"),
        new("raf-e-pen-brick",        -74.0, 680.0,  -90.0, "sector-epen-w2"),
        new("raf-supply-stack",       -62.0, 700.0,    0.0, "sector-west-supply"),
    };

    // -------------------------------------------------------------------------
    // Profile 7: Soviet VVS Permanent Base (vvs-permanent)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] VvsPermanentPlacements =
    {
        new("vvs-control-tower",       54.0,  86.0,   90.0, "vvs-skp-tower"),
        new("raf-windsock",            46.5, 106.0,   25.0, "windsock"),
        new("vvs-zemlyanka",           68.0,  62.0,   90.0, "vvs-dugout-se"),
        new("vvs-zemlyanka",          -68.0, 120.0,  -90.0, "vvs-dugout-sw"),
        new("raf-fuel-bowser",         54.0,  60.0,   40.0, "vvs-east-bowser-1"),
        new("raf-fuel-bowser",         64.0,  48.0,   15.0, "vvs-east-bowser-2"),
        new("raf-service-truck",       74.0,  46.0,   10.0, "vvs-east-truck"),
        new("raf-tractor",             58.0, 114.0,  -30.0, "vvs-east-tractor"),
        new("raf-supply-stack",        64.0,  94.0,    0.0, "vvs-east-supply"),
        new("vvs-kaponir",             74.0, 300.0,   90.0, "vvs-kaponir-e1"),
        new("vvs-kaponir",             74.0, 610.0,   90.0, "vvs-kaponir-e2"),

        new("vvs-hangar-arch",        -80.0, 504.0,  -90.0, "vvs-arch-hangar-south"),
        new("vvs-hangar-arch",        -80.0, 558.0,  -90.0, "vvs-arch-hangar-north"),
        new("raf-fuel-bowser",        -50.0, 518.0,  -35.0, "vvs-bay1-bowser"),
        new("raf-service-truck",      -48.0, 544.0,  -20.0, "vvs-bay1-truck"),
        new("raf-tractor",            -50.0, 128.0,  -55.0, "vvs-bay0-tractor"),
        new("raf-fuel-bowser",        -50.0,  96.0,  -20.0, "vvs-bay0-bowser"),
        new("raf-supply-stack",       -52.0,  82.0,    0.0, "vvs-bay0-supply"),
        new("vvs-kaponir",            -74.0, 260.0,  -90.0, "vvs-kaponir-w1"),
        new("vvs-kaponir",            -74.0, 680.0,  -90.0, "vvs-kaponir-w2"),
        new("raf-supply-stack",       -62.0, 700.0,    0.0, "vvs-west-supply"),
    };

    // -------------------------------------------------------------------------
    // Profile 8: Soviet VVS Forward Steppe Strip (vvs-forward-steppe)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] VvsForwardSteppePlacements =
    {
        new("vvs-control-tower",       54.0,  84.0,   90.0, "steppe-skp-tower"),
        new("raf-windsock",            46.5, 102.0,   25.0, "windsock"),
        new("vvs-zemlyanka",           68.0,  62.0,   90.0, "steppe-dugout-e1"),
        new("vvs-zemlyanka",           78.0,  76.0,   90.0, "steppe-dugout-e2"),
        new("vvs-zemlyanka",          -76.0, 118.0,  -90.0, "steppe-dugout-w1"),
        new("vvs-zemlyanka",          -76.0, 530.0,  -90.0, "steppe-dugout-w2"),
        new("raf-fuel-bowser",         54.0,  58.0,   45.0, "steppe-east-bowser-1"),
        new("raf-fuel-bowser",         62.0,  46.0,   15.0, "steppe-east-bowser-2"),
        new("raf-service-truck",       72.0,  46.0,   20.0, "steppe-east-truck"),
        new("raf-tractor",             56.0, 112.0,  -40.0, "steppe-east-tractor"),
        new("raf-supply-stack",        62.0,  94.0,    0.0, "steppe-east-supply"),
        new("vvs-kaponir",             74.0, 280.0,   90.0, "steppe-kaponir-e1"),
        new("vvs-kaponir",             74.0, 590.0,   90.0, "steppe-kaponir-e2"),
        new("vvs-kaponir",            -74.0, 250.0,  -90.0, "steppe-kaponir-w1"),
        new("vvs-kaponir",            -74.0, 390.0,  -90.0, "steppe-kaponir-w2"),
        new("vvs-kaponir",            -74.0, 680.0,  -90.0, "steppe-kaponir-w3"),
        new("raf-fuel-bowser",        -52.0, 102.0,  -25.0, "steppe-bay0-bowser"),
        new("raf-tractor",            -52.0, 134.0,  -55.0, "steppe-bay0-tractor"),
        new("raf-supply-stack",       -54.0,  86.0,    0.0, "steppe-bay0-supply"),
        new("raf-service-truck",      -52.0, 512.0,  -20.0, "steppe-bay1-truck"),
        new("raf-fuel-bowser",        -52.0, 546.0,  -45.0, "steppe-bay1-bowser"),
        new("raf-supply-stack",       -60.0, 700.0,    0.0, "steppe-west-supply"),
    };

    // -------------------------------------------------------------------------
    // Profile 9: Regia Aeronautica / Mediterranean Strip (regia-aeronautica-med)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] RegiaAeronauticaMedPlacements =
    {
        new("ita-palazzina-comando",   54.0,  88.0,   90.0, "med-palazzina-comando"),
        new("raf-windsock",            46.5, 110.0,   25.0, "windsock"),
        new("raf-signals-square",      72.0,  64.0,    0.0, "signals-square"),
        new("raf-fuel-bowser",         54.0,  58.0,   35.0, "med-east-bowser"),
        new("raf-service-truck",       64.0,  46.0,   15.0, "med-east-truck"),
        new("raf-tractor",             58.0, 114.0,  -25.0, "med-east-tractor"),
        new("raf-supply-stack",        72.0,  46.0,    0.0, "med-east-supply"),
        new("med-stone-blast-pen",     74.0, 290.0,   90.0, "med-pen-e1"),
        new("med-stone-blast-pen",     74.0, 610.0,   90.0, "med-pen-e2"),

        new("ita-hangar-nervi",       -84.0, 526.0,  -90.0, "med-nervi-hangar"),
        new("med-stone-blast-pen",    -74.0, 260.0,  -90.0, "med-pen-w1"),
        new("med-stone-blast-pen",    -74.0, 680.0,  -90.0, "med-pen-w2"),
        new("raf-fuel-bowser",        -50.0, 502.0,  -30.0, "med-bay1-bowser"),
        new("raf-service-truck",      -50.0, 550.0,  -20.0, "med-bay1-truck"),
        new("raf-fuel-bowser",        -50.0,  96.0,  -20.0, "med-bay0-bowser"),
        new("raf-tractor",            -50.0, 128.0,  -55.0, "med-bay0-tractor"),
        new("raf-supply-stack",       -52.0,  82.0,    0.0, "med-bay0-supply"),
        new("raf-supply-stack",       -62.0, 700.0,    0.0, "med-west-supply"),
    };

    // -------------------------------------------------------------------------
    // Profile 10: Nordic Forest Airbase (nordic-forest-strip)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] NordicForestStripPlacements =
    {
        new("nordic-timber-tower",     54.0,  86.0,   90.0, "nordic-tower"),
        new("raf-windsock",            46.5, 106.0,   25.0, "windsock"),
        new("lw-barrack-wood",         74.0,  64.0,   90.0, "nordic-barrack-e1"),
        new("raf-fuel-bowser",         54.0,  60.0,   35.0, "nordic-east-bowser-1"),
        new("raf-fuel-bowser",         62.0,  46.0,   15.0, "nordic-east-bowser-2"),
        new("raf-service-truck",       72.0,  46.0,   10.0, "nordic-east-truck"),
        new("raf-tractor",             58.0, 114.0,  -30.0, "nordic-east-tractor"),
        new("raf-supply-stack",        62.0,  96.0,    0.0, "nordic-east-supply"),
        new("nordic-camo-shelter",     74.0, 280.0,   90.0, "nordic-shelter-e1"),
        new("nordic-camo-shelter",     74.0, 590.0,   90.0, "nordic-shelter-e2"),

        new("raf-bellman-hangar",     -80.0, 526.0,  -90.0, "nordic-hangar-west"),
        new("lw-barrack-wood",        -86.0, 476.0,    0.0, "nordic-barrack-w1"),
        new("nordic-camo-shelter",    -74.0, 260.0,  -90.0, "nordic-shelter-w1"),
        new("nordic-camo-shelter",    -74.0, 680.0,  -90.0, "nordic-shelter-w2"),
        new("raf-fuel-bowser",        -50.0, 514.0,  -35.0, "nordic-bay1-bowser"),
        new("raf-service-truck",      -50.0, 540.0,  -20.0, "nordic-bay1-truck"),
        new("raf-fuel-bowser",        -50.0,  96.0,  -20.0, "nordic-bay0-bowser"),
        new("raf-tractor",            -50.0, 128.0,  -55.0, "nordic-bay0-tractor"),
        new("raf-supply-stack",       -52.0,  82.0,    0.0, "nordic-bay0-supply"),
        new("raf-supply-stack",       -62.0, 700.0,    0.0, "nordic-west-supply"),
    };

    // -------------------------------------------------------------------------
    // Profile 11: Alpine Valley Airfield (alpine-valley-base)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] AlpineValleyBasePlacements =
    {
        new("nordic-timber-tower",     54.0,  86.0,   90.0, "alpine-tower"),
        new("raf-windsock",            46.5, 106.0,   25.0, "windsock"),
        new("lw-barrack-wood",         74.0,  64.0,   90.0, "alpine-barrack-e1"),
        new("lw-flak-position",        54.0,  44.0,   35.0, "alpine-flak-se"),
        new("lw-flak-position",       -60.0, 186.0,  -45.0, "alpine-flak-sw"),
        new("raf-fuel-bowser",         54.0,  60.0,   35.0, "alpine-east-bowser"),
        new("raf-service-truck",       72.0,  46.0,   10.0, "alpine-east-truck"),
        new("raf-tractor",             58.0, 114.0,  -30.0, "alpine-east-tractor"),
        new("raf-supply-stack",        62.0,  96.0,    0.0, "alpine-east-supply"),
        new("lw-splitterbox",          74.0, 290.0,   90.0, "alpine-splitter-e1"),
        new("lw-splitterbox",          74.0, 610.0,   90.0, "alpine-splitter-e2"),

        new("lw-hangar",              -80.0, 526.0,  -90.0, "alpine-hangar-west"),
        new("nordic-camo-shelter",    -74.0, 260.0,  -90.0, "alpine-shelter-w1"),
        new("nordic-camo-shelter",    -74.0, 680.0,  -90.0, "alpine-shelter-w2"),
        new("raf-fuel-bowser",        -50.0, 514.0,  -35.0, "alpine-bay1-bowser"),
        new("raf-service-truck",      -50.0, 540.0,  -20.0, "alpine-bay1-truck"),
        new("raf-fuel-bowser",        -50.0,  96.0,  -20.0, "alpine-bay0-bowser"),
        new("raf-tractor",            -50.0, 128.0,  -55.0, "alpine-bay0-tractor"),
        new("raf-supply-stack",       -52.0,  82.0,    0.0, "alpine-bay0-supply"),
        new("raf-supply-stack",       -62.0, 700.0,    0.0, "alpine-west-supply"),
    };

    // -------------------------------------------------------------------------
    // Profile 12: Winter / Arctic Packed-Snow Strip (winter-snow-strip)
    // -------------------------------------------------------------------------
    private static readonly AirfieldPlacement[] WinterSnowStripPlacements =
    {
        new("vvs-control-tower",       54.0,  84.0,   90.0, "winter-skp-tower"),
        new("raf-windsock",            46.5, 102.0,   25.0, "windsock"),
        new("vvs-zemlyanka",           68.0,  62.0,   90.0, "winter-dugout-e1"),
        new("vvs-zemlyanka",          -76.0, 118.0,  -90.0, "winter-dugout-w1"),
        new("raf-fuel-bowser",         54.0,  58.0,   45.0, "winter-east-bowser-1"),
        new("raf-fuel-bowser",         62.0,  46.0,   15.0, "winter-east-bowser-2"),
        new("raf-service-truck",       72.0,  46.0,   20.0, "winter-east-truck"),
        new("raf-tractor",             56.0, 112.0,  -40.0, "winter-east-tractor"),
        new("raf-supply-stack",        62.0,  94.0,    0.0, "winter-east-supply"),
        new("nordic-camo-shelter",     74.0, 280.0,   90.0, "winter-shelter-e1"),
        new("nordic-camo-shelter",     74.0, 590.0,   90.0, "winter-shelter-e2"),
        new("nordic-camo-shelter",    -74.0, 260.0,  -90.0, "winter-shelter-w1"),
        new("nordic-camo-shelter",    -74.0, 526.0,  -90.0, "winter-shelter-w2"),
        new("nordic-camo-shelter",    -74.0, 680.0,  -90.0, "winter-shelter-w3"),
        new("raf-fuel-bowser",        -52.0, 102.0,  -25.0, "winter-bay0-bowser"),
        new("raf-tractor",            -52.0, 134.0,  -55.0, "winter-bay0-tractor"),
        new("raf-supply-stack",       -54.0,  86.0,    0.0, "winter-bay0-supply"),
        new("raf-service-truck",      -52.0, 502.0,  -20.0, "winter-bay1-truck"),
        new("raf-fuel-bowser",        -52.0, 540.0,  -45.0, "winter-bay1-bowser"),
        new("raf-supply-stack",       -62.0, 700.0,    0.0, "winter-west-supply"),
    };

    /// <summary>Returns the period-correct placement list for the active airfield profile.</summary>
    public static IReadOnlyList<AirfieldPlacement> PlacementsFor(AirfieldSurfaceProfile profile)
    {
        if (profile is null)
        {
            return NormandyAlgPlacements;
        }

        string id = profile.Id.Trim().ToLowerInvariant();
        if (id == AirfieldSurfaceProfile.RafBomberClassA.Id) return RafBomberClassAPlacements;
        if (id == AirfieldSurfaceProfile.LuftwaffeFliegerhorst.Id) return LuftwaffeFliegerhorstPlacements;
        if (id == AirfieldSurfaceProfile.LuftwaffeFeldflugplatz.Id) return LuftwaffeFeldflugplatzPlacements;
        if (id == AirfieldSurfaceProfile.NormandyAlg.Id) return NormandyAlgPlacements;
        if (id == AirfieldSurfaceProfile.DesertAlg.Id) return DesertAlgPlacements;
        if (id == AirfieldSurfaceProfile.RafFighterSector.Id) return RafFighterSectorPlacements;
        if (id == AirfieldSurfaceProfile.VvsPermanent.Id) return VvsPermanentPlacements;
        if (id == AirfieldSurfaceProfile.VvsForwardSteppe.Id) return VvsForwardSteppePlacements;
        if (id == AirfieldSurfaceProfile.RegiaAeronauticaMed.Id) return RegiaAeronauticaMedPlacements;
        if (id == AirfieldSurfaceProfile.NordicForestStrip.Id) return NordicForestStripPlacements;
        if (id == AirfieldSurfaceProfile.AlpineValleyBase.Id) return AlpineValleyBasePlacements;
        if (id == AirfieldSurfaceProfile.WinterSnowStrip.Id) return WinterSnowStripPlacements;

        return profile.Surface switch
        {
            AirfieldSurfaceType.Concrete => RafBomberClassAPlacements,
            AirfieldSurfaceType.Tarmac => LuftwaffeFliegerhorstPlacements,
            AirfieldSurfaceType.Grass => LuftwaffeFeldflugplatzPlacements,
            AirfieldSurfaceType.DesertSand => DesertAlgPlacements,
            AirfieldSurfaceType.CrushedLimestone => RegiaAeronauticaMedPlacements,
            AirfieldSurfaceType.CompactedEarth => VvsForwardSteppePlacements,
            AirfieldSurfaceType.WinterSnow => WinterSnowStripPlacements,
            _ => NormandyAlgPlacements,
        };
    }

    /// <summary>
    /// Computes horizontal bounding half-extents in world (East, North) after applying <paramref name="yawDeg"/>.
    /// </summary>
    public static (double HalfEast, double HalfNorth) RotatedHalfExtents(
        double halfWidthX, double halfLengthY, double yawDeg)
    {
        double rad = yawDeg * (Math.PI / 180.0);
        double c = Math.Abs(Math.Cos(rad));
        double s = Math.Abs(Math.Sin(rad));
        return (halfWidthX * c + halfLengthY * s, halfWidthX * s + halfLengthY * c);
    }

    /// <summary>
    /// Computes accurate ground seating (base Y and optional terrain-aligned surface normal)
    /// from an arbitrary visual-ground height sampler <paramref name="heightAt"/>.
    /// </summary>
    public static AirfieldSeatingResult ComputeSeating(
        Func<double, double, double> heightAt,
        double east,
        double north,
        double yawDeg,
        AirfieldModelSpec spec)
    {
        double rad = yawDeg * (Math.PI / 180.0);
        double ca = Math.Cos(rad);
        double sa = Math.Sin(rad);

        // Local +X -> world (cos, sin) in (East, North)?
        // Wait: in Godot, rotation +yaw around +Y sends:
        //   local +X (1,0,0) -> (cos(yaw), 0, -sin(yaw)) -> ENU (+cos, +sin)
        //   local -Z (0,0,-1) -> (-sin(yaw), 0, -cos(yaw)) -> ENU (-sin, +cos)
        double rxE = ca, rxN = sa;
        double fwdE = -sa, fwdN = ca;

        double hw = Math.Max(0.5, spec.HalfWidthMeters);
        double hl = Math.Max(0.5, spec.HalfLengthMeters);
        double hCenter = heightAt(east, north);

        double hMin = hCenter;
        double hMax = hCenter;
        double cornerSum = 0.0;
        for (int sx = -1; sx <= 1; sx += 2)
        {
            for (int sy = -1; sy <= 1; sy += 2)
            {
                double ce = east + sx * hw * rxE + sy * hl * fwdE;
                double cn = north + sx * hw * rxN + sy * hl * fwdN;
                double hc = heightAt(ce, cn);
                if (hc < hMin) hMin = hc;
                if (hc > hMax) hMax = hc;
                cornerSum += hc;
            }
        }

        double span = hMax - hMin;

        if (spec.Seating == AirfieldSeatingMode.PlumbWithFootings)
        {
            // Keep building plumb vertical; seat just below the uphill grade (<= 0.14 m)
            // while guaranteeing footings remain buried below the downhill corner.
            double maxSafeBase = hMin + Math.Max(0.05, spec.FootingDepthMeters - 0.15);
            double desiredBase = Math.Max(hCenter, hMax - 0.14);
            double baseY = Math.Min(desiredBase, maxSafeBase);
            return new AirfieldSeatingResult(baseY, 0.0, 1.0, 0.0, span);
        }

        // FollowTerrainSlope: estimate smooth ground normal across at least 1.5 m span.
        double sampleW = Math.Max(1.5, hw);
        double sampleL = Math.Max(1.5, hl);
        double hEastPlus = heightAt(east + sampleW, north);
        double hEastMinus = heightAt(east - sampleW, north);
        double hNorthPlus = heightAt(east, north + sampleL);
        double hNorthMinus = heightAt(east, north - sampleL);

        double dhDe = (hEastPlus - hEastMinus) / (2.0 * sampleW);
        double dhDn = (hNorthPlus - hNorthMinus) / (2.0 * sampleL);

        // Clamp tilt to <= 8 degrees (tan(8 deg) ~= 0.1405) to avoid exaggerated tipping on DEM steps.
        const double maxSlope = 0.1405;
        double slopeMag = Math.Sqrt(dhDe * dhDe + dhDn * dhDn);
        if (slopeMag > maxSlope)
        {
            double scale = maxSlope / slopeMag;
            dhDe *= scale;
            dhDn *= scale;
        }

        // In Godot (X = East, Y = Up, Z = -North):
        // tangent along +X (East): (1, dhDe, 0)
        // tangent along +Z (South): (0, -dhDn, 1)
        // up normal = cross(tangentZ, tangentX) = (-dhDe, 1, +dhDn)
        double nx = -dhDe;
        double ny = 1.0;
        double nz = dhDn;
        double invLen = 1.0 / Math.Sqrt(nx * nx + ny * ny + nz * nz);

        double avgHeight = 0.5 * (hCenter + 0.25 * cornerSum);
        double bite = spec.FootingDepthMeters >= 0.10 ? -0.02 : 0.0;
        if (spec.ModelId == "raf-signals-square")
        {
            bite = 0.01;
        }

        return new AirfieldSeatingResult(avgHeight + bite, nx * invLen, ny * invLen, nz * invLen, span);
    }

    /// <summary>Computes exact triangle, draw-call, and decal budgets for a profile.</summary>
    public static AirfieldProfileBudget ComputeBudget(AirfieldSurfaceProfile profile)
    {
        IReadOnlyList<AirfieldPlacement> placements = PlacementsFor(profile);
        var uniqueModels = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        int totalTris = 0;
        int batchedDraws = 0;
        int shadows = 0;

        foreach (AirfieldPlacement p in placements)
        {
            if (!Catalog.TryGetValue(p.ModelId, out AirfieldModelSpec? spec))
            {
                continue;
            }

            totalTris += spec.Triangles;
            if (uniqueModels.Add(spec.ModelId))
            {
                batchedDraws += spec.MaterialSurfaces;
            }

            if (spec.ContactShadowOpacity > 0.0f)
            {
                shadows += spec.WallOnlyContactShadow ? 3 : 1;
            }
        }

        return new AirfieldProfileBudget(
            profile.Id,
            placements.Count,
            uniqueModels.Count,
            totalTris,
            batchedDraws,
            shadows);
    }

    /// <summary>Static metric &amp; LOD descriptors for the 7 procedural colour-only airfield prop categories.</summary>
    public static readonly IReadOnlyDictionary<AirfieldPropKind, AirfieldPropSpec> PropCatalog =
        new Dictionary<AirfieldPropKind, AirfieldPropSpec>
        {
            [AirfieldPropKind.EpenRevetment] = new(
                AirfieldPropKind.EpenRevetment, "prop-epen-revetment",
                HalfWidthMeters: 21.0, HalfLengthMeters: 9.2, FootingDepthMeters: 0.45,
                AirfieldSeatingMode.FollowTerrainSlope, 5500f, 250f, CastShadows: true),
            [AirfieldPropKind.HardstandPad] = new(
                AirfieldPropKind.HardstandPad, "prop-hardstand-pad",
                HalfWidthMeters: 7.7, HalfLengthMeters: 6.7, FootingDepthMeters: 0.35,
                AirfieldSeatingMode.FollowTerrainSlope, 4200f, 200f, CastShadows: false, IsGroundPad: true),
            [AirfieldPropKind.FuelDrumStack] = new(
                AirfieldPropKind.FuelDrumStack, "prop-fuel-drum-stack",
                HalfWidthMeters: 1.35, HalfLengthMeters: 0.95, FootingDepthMeters: 0.25,
                AirfieldSeatingMode.FollowTerrainSlope, 1800f, 120f, CastShadows: true),
            [AirfieldPropKind.RefuelBowserCart] = new(
                AirfieldPropKind.RefuelBowserCart, "prop-refuel-bowser-cart",
                HalfWidthMeters: 0.75, HalfLengthMeters: 1.25, FootingDepthMeters: 0.18,
                AirfieldSeatingMode.FollowTerrainSlope, 1800f, 120f, CastShadows: true),
            [AirfieldPropKind.PerimeterMarker] = new(
                AirfieldPropKind.PerimeterMarker, "prop-perimeter-marker",
                HalfWidthMeters: 0.70, HalfLengthMeters: 0.35, FootingDepthMeters: 0.25,
                AirfieldSeatingMode.FollowTerrainSlope, 2200f, 150f, CastShadows: false),
            [AirfieldPropKind.SandbagAaPit] = new(
                AirfieldPropKind.SandbagAaPit, "prop-sandbag-aa-pit",
                HalfWidthMeters: 3.8, HalfLengthMeters: 3.8, FootingDepthMeters: 0.45,
                AirfieldSeatingMode.FollowTerrainSlope, 3200f, 200f, CastShadows: true),
            [AirfieldPropKind.ApronSupportCluster] = new(
                AirfieldPropKind.ApronSupportCluster, "prop-apron-support-cluster",
                HalfWidthMeters: 1.8, HalfLengthMeters: 1.2, FootingDepthMeters: 0.18,
                AirfieldSeatingMode.FollowTerrainSlope, 1500f, 120f, CastShadows: true),
        };

    /// <summary>
    /// Computes accurate ground seating for a procedural airfield prop from <paramref name="heightAt"/>.
    /// </summary>
    public static AirfieldSeatingResult ComputePropSeating(
        Func<double, double, double> heightAt,
        double east,
        double north,
        double yawDeg,
        AirfieldPropSpec spec)
    {
        var proxy = new AirfieldModelSpec(
            spec.PropId,
            spec.HalfWidthMeters,
            spec.HalfLengthMeters,
            spec.FootingDepthMeters,
            spec.Seating,
            Triangles: 100,
            MaterialSurfaces: 1,
            spec.VisibilityRangeEndMeters,
            spec.CastShadows,
            ContactShadowOpacity: 0.0f);
        AirfieldSeatingResult seat = ComputeSeating(heightAt, east, north, yawDeg, proxy);
        if (spec.IsGroundPad)
        {
            return seat with { BaseY = seat.BaseY + 0.10 + 0.55 * seat.FootprintReliefSpan };
        }

        return seat;
    }

    private readonly record struct OccupiedBox(double MinE, double MaxE, double MinN, double MaxN);

    /// <summary>
    /// Deterministically plans dispersed E-pen revetments, hardstand pads, fuel drum stacks,
    /// refuelling bowser carts, perimeter warning markers, corner sandbagged AA pits, and
    /// hangar apron towbar/chock/crate clusters across any airfield profile and strip dimension.
    /// Guarantees zero runway/taxiway/apron encroachment and zero AABB overlaps with existing GLB structures.
    /// </summary>
    /// <summary>
    /// Returns true if an object at primary-strip-local coordinates (<paramref name="localX"/> across,
    /// <paramref name="localAlong"/> from south threshold) with local half-extents and yaw does not
    /// encroach on any secondary runway strip plus <see cref="MinRunwayEdgeClearanceMeters"/>.
    /// </summary>
    public static bool IsClearOfSecondaryRunways(
        in AirfieldPlacementSpec placement,
        double localX,
        double localAlong,
        double halfWidthX,
        double halfLengthY,
        double yawDeg)
    {
        AirfieldRunwayPlacement[]? secondary = placement.SecondaryRunways;
        if (secondary is null || secondary.Length == 0)
        {
            return true;
        }

        double fwd = localAlong - placement.LengthMeters * 0.5;
        double east = placement.CenterEast + localX * placement.RightE + fwd * placement.FwdE;
        double north = placement.CenterNorth + localX * placement.RightN + fwd * placement.FwdN;

        double rad = yawDeg * (Math.PI / 180.0);
        double c = Math.Cos(rad);
        double s = Math.Sin(rad);
        double uxE = c * placement.RightE + s * placement.FwdE;
        double uxN = c * placement.RightN + s * placement.FwdN;
        double uyE = -s * placement.RightE + c * placement.FwdE;
        double uyN = -s * placement.RightN + c * placement.FwdN;

        for (int i = 0; i < secondary.Length; i++)
        {
            ref readonly AirfieldRunwayPlacement sec = ref secondary[i];
            double dE = east - sec.CenterEast;
            double dN = north - sec.CenterNorth;
            double secAcross = dE * sec.RightE + dN * sec.RightN;
            double secFwd = dE * sec.FwdE + dN * sec.FwdN;

            double objHalfAcross = Math.Abs(uxE * sec.RightE + uxN * sec.RightN) * halfWidthX
                + Math.Abs(uyE * sec.RightE + uyN * sec.RightN) * halfLengthY;
            double objHalfFwd = Math.Abs(uxE * sec.FwdE + uxN * sec.FwdN) * halfWidthX
                + Math.Abs(uyE * sec.FwdE + uyN * sec.FwdN) * halfLengthY;

            double limitAcross = sec.HalfWidthMeters + MinRunwayEdgeClearanceMeters + objHalfAcross;
            double limitFwd = sec.LengthMeters * 0.5 + MinRunwayEdgeClearanceMeters + objHalfFwd;

            if (Math.Abs(secAcross) < limitAcross && Math.Abs(secFwd) < limitFwd)
            {
                return false;
            }
        }

        return true;
    }

    public static IReadOnlyList<AirfieldPropPlacement> PlanProps(
        AirfieldSurfaceProfile profile,
        double runwayLengthMeters = RunwayLengthMeters,
        double runwayWidthMeters = RunwayHalfWidthMeters * 2.0,
        string? airfieldId = null,
        AirfieldPlacementSpec? placement = null)
    {
        AirfieldSurfaceProfile activeProfile = profile ?? AirfieldSurfaceProfile.NormandyAlg;
        double length = Math.Max(400.0, runwayLengthMeters);
        double halfW = Math.Max(15.0, runwayWidthMeters * 0.5);
        double minLateralClear = halfW + MinRunwayEdgeClearanceMeters;
        double maxLateralClear = ClearZoneHalfWidthMeters - 2.0;
        string seedId = string.IsNullOrWhiteSpace(airfieldId) ? activeProfile.Id : airfieldId;

        AirfieldSurfaceType padStyle = activeProfile.ApronSurface == AirfieldSurfaceType.Concrete
            || activeProfile.ApronSurface == AirfieldSurfaceType.Tarmac
            ? AirfieldSurfaceType.Concrete
            : AirfieldSurfaceType.SommerfeldTrack;

        var occupied = new List<OccupiedBox>(64);
        IReadOnlyList<AirfieldPlacement> glbPlacements = PlacementsFor(activeProfile);
        foreach (AirfieldPlacement p in glbPlacements)
        {
            if (!Catalog.TryGetValue(p.ModelId, out AirfieldModelSpec? mSpec))
            {
                continue;
            }

            (double he, double hn) = RotatedHalfExtents(mSpec.HalfWidthMeters, mSpec.HalfLengthMeters, p.YawDeg);
            occupied.Add(new OccupiedBox(
                p.EastOffset - he - 0.6, p.EastOffset + he + 0.6,
                p.Along - hn - 0.6, p.Along + hn + 0.6));
        }

        // Protect West perimeter dispersal track corridor ([-63.5, -44.5] between Bay 0 and Bay 1 / north)
        // and open hangar apron doorways so aircraft taxiing never collides with props.
        occupied.Add(new OccupiedBox(-64.0, -44.0, 174.0, 466.0));
        occupied.Add(new OccupiedBox(-64.0, -44.0, 594.0, Math.Max(600.0, length - 55.0)));

        var props = new List<AirfieldPropPlacement>(96);

        bool TryAddProp(AirfieldPropKind kind, double eastOffset, double along, double yawDeg, string tag)
        {
            if (!double.IsFinite(eastOffset) || !double.IsFinite(along) || !double.IsFinite(yawDeg))
            {
                return false;
            }

            AirfieldPropSpec spec = PropCatalog[kind];
            (double he, double hn) = RotatedHalfExtents(spec.HalfWidthMeters, spec.HalfLengthMeters, yawDeg);

            if (along - hn < 2.0 || along + hn > length - 2.0)
            {
                return false;
            }

            if (Math.Abs(eastOffset) - he < minLateralClear)
            {
                return false;
            }

            if (Math.Abs(eastOffset) + he > maxLateralClear)
            {
                return false;
            }

            if (placement is { SecondaryRunways.Length: > 0 } pSpec
                && !IsClearOfSecondaryRunways(in pSpec, eastOffset, along, spec.HalfWidthMeters, spec.HalfLengthMeters, yawDeg))
            {
                return false;
            }

            if (spec.IsGroundPad)
            {
                props.Add(new AirfieldPropPlacement(kind, eastOffset, along, yawDeg, tag, padStyle));
                return true;
            }

            var box = new OccupiedBox(
                eastOffset - he - 0.4, eastOffset + he + 0.4,
                along - hn - 0.4, along + hn + 0.4);
            for (int i = 0; i < occupied.Count; i++)
            {
                OccupiedBox other = occupied[i];
                if (box.MinE < other.MaxE && box.MaxE > other.MinE
                    && box.MinN < other.MaxN && box.MaxN > other.MinN)
                {
                    return false;
                }
            }

            occupied.Add(box);
            props.Add(new AirfieldPropPlacement(kind, eastOffset, along, yawDeg, tag, padStyle));
            return true;
        }

        // 1. PSP / Concrete Hardstand Pads + servicing drums/carts beside existing GLB blast pens.
        int glbPenIdx = 0;
        foreach (AirfieldPlacement p in glbPlacements)
        {
            if (p.ModelId != "raf-blast-pen" && p.ModelId != "raf-blast-pen-camo")
            {
                continue;
            }

            glbPenIdx++;
            double rad = p.YawDeg * (Math.PI / 180.0);
            double sinY = Math.Sin(rad);
            double cosY = Math.Cos(rad);
            // Shift 0.5 m toward local +Z (back wall) so pad sits cleanly inside the pen bay.
            double padE = p.EastOffset + 0.5 * sinY;
            double padN = p.Along - 0.5 * cosY;
            TryAddProp(AirfieldPropKind.HardstandPad, padE, padN, p.YawDeg, $"{p.Tag}-pad");

            // Tuck a fuel drum stack / bowser cart outside one flank berm without crossing the pen mouth.
            double sideSign = (glbPenIdx & 1) == 0 ? 1.0 : -1.0;
            double wingE = p.EastOffset + sideSign * 13.5 * cosY + 1.5 * sinY;
            double wingN = p.Along + sideSign * 13.5 * sinY - 1.5 * cosY;
            double jitterYaw = HashSigned(seedId, p.Tag, 1) * 14.0;
            TryAddProp(AirfieldPropKind.FuelDrumStack, wingE, wingN, p.YawDeg + jitterYaw, $"{p.Tag}-drums");
            if ((glbPenIdx & 1) == 1)
            {
                double cartE = p.EastOffset - sideSign * 13.5 * cosY - 2.0 * sinY;
                double cartN = p.Along - sideSign * 13.5 * sinY + 2.0 * cosY;
                TryAddProp(AirfieldPropKind.RefuelBowserCart, cartE, cartN, p.YawDeg - 22.0 + jitterYaw, $"{p.Tag}-cart");
            }
        }

        // 2. Dispersed E-shaped double fighter revetments along the East dispersal perimeter
        //    (and North-West extension on longer strips >= 1350 m), with twin hardstands & fuel support.
        double[] eastEpenAlongs = { 215.0, 465.0, 775.0, 975.0, 1175.0, 1365.0 };
        for (int i = 0; i < eastEpenAlongs.Length; i++)
        {
            double along = eastEpenAlongs[i];
            if (along + 28.0 > length - 70.0)
            {
                continue;
            }

            double epenEast = Math.Max(minLateralClear + 14.0, 106.0);
            string tag = $"epen-e{i + 1}";
            // Yaw +90 deg: local -Z (open mouth) points West toward the runway.
            if (TryAddProp(AirfieldPropKind.EpenRevetment, epenEast, along, 90.0, tag))
            {
                // Left bay (local -X = +10.0 along North) & Right bay (local +X = -10.0 along South),
                // shifted 0.4 m toward back wall (+Z = +East).
                TryAddProp(AirfieldPropKind.HardstandPad, epenEast + 0.4, along + 10.0, 90.0, $"{tag}-pad-n");
                TryAddProp(AirfieldPropKind.HardstandPad, epenEast + 0.4, along - 10.0, 90.0, $"{tag}-pad-s");

                double jitter = HashSigned(seedId, tag, 2) * 12.0;
                TryAddProp(AirfieldPropKind.FuelDrumStack, epenEast - 12.8, along + 0.2, 18.0 + jitter, $"{tag}-drums");
                TryAddProp(AirfieldPropKind.RefuelBowserCart, epenEast - 12.6, along - 18.8, 115.0 + jitter, $"{tag}-cart");
            }
        }

        if (length >= 1350.0)
        {
            double northWestAlong = Math.Min(length - 125.0, 1160.0);
            double westEpenEast = -Math.Max(minLateralClear + 14.0, 106.0);
            if (TryAddProp(AirfieldPropKind.EpenRevetment, westEpenEast, northWestAlong, -90.0, "epen-nw1"))
            {
                TryAddProp(AirfieldPropKind.HardstandPad, westEpenEast - 0.4, northWestAlong - 10.0, -90.0, "epen-nw1-pad-s");
                TryAddProp(AirfieldPropKind.HardstandPad, westEpenEast - 0.4, northWestAlong + 10.0, -90.0, "epen-nw1-pad-n");
                TryAddProp(AirfieldPropKind.FuelDrumStack, westEpenEast + 5.0, northWestAlong + 23.2, -25.0, "epen-nw1-drums");
            }
        }

        // 3. Outer airfield corner sandbagged AA gun pits (4 corners, clear of strip & camp).
        double cornerEast = Math.Min(maxLateralClear - 8.0, 124.0);
        double southCornerAlong = 52.0;
        double northCornerAlong = length - 52.0;
        TryAddProp(AirfieldPropKind.SandbagAaPit, -cornerEast, southCornerAlong, -45.0, "aa-pit-sw");
        TryAddProp(AirfieldPropKind.SandbagAaPit, +cornerEast, southCornerAlong, +45.0, "aa-pit-se");
        TryAddProp(AirfieldPropKind.SandbagAaPit, -cornerEast, northCornerAlong, -135.0, "aa-pit-nw");
        TryAddProp(AirfieldPropKind.SandbagAaPit, +cornerEast, northCornerAlong, +135.0, "aa-pit-ne");

        // 4. Perimeter blast / warning markers along both runway shoulders (skipping West apron bays).
        double markerEast = halfW + 14.0;
        double thresholdMarkerEast = halfW + 12.0;
        TryAddProp(AirfieldPropKind.PerimeterMarker, -thresholdMarkerEast, 16.0, 90.0, "marker-sw-thresh");
        TryAddProp(AirfieldPropKind.PerimeterMarker, +thresholdMarkerEast, 16.0, -90.0, "marker-se-thresh");
        TryAddProp(AirfieldPropKind.PerimeterMarker, -thresholdMarkerEast, length - 16.0, 90.0, "marker-nw-thresh");
        TryAddProp(AirfieldPropKind.PerimeterMarker, +thresholdMarkerEast, length - 16.0, -90.0, "marker-ne-thresh");

        int markerSeq = 0;
        for (double a = 75.0; a <= length - 75.0; a += 145.0)
        {
            markerSeq++;
            bool insideWestApron = (a >= 52.0 && a <= 178.0) || (a >= 462.0 && a <= 598.0);
            if (!insideWestApron)
            {
                TryAddProp(AirfieldPropKind.PerimeterMarker, -markerEast, a, 90.0, $"marker-w-{markerSeq}");
            }

            TryAddProp(AirfieldPropKind.PerimeterMarker, +markerEast, a, -90.0, $"marker-e-{markerSeq}");
        }

        // 5. Hangar apron & Bay 0 marshalling support clusters (towbar, wheel chocks, crates, drum stacks).
        TryAddProp(AirfieldPropKind.ApronSupportCluster, -(halfW + 19.0), 484.0, -20.0, "apron-bay1-support-s");
        TryAddProp(AirfieldPropKind.ApronSupportCluster, -(halfW + 19.0), 576.0, 15.0, "apron-bay1-support-n");
        TryAddProp(AirfieldPropKind.ApronSupportCluster, -(halfW + 41.0), 482.0, -85.0, "apron-bay1-hangar-s");
        TryAddProp(AirfieldPropKind.ApronSupportCluster, -(halfW + 41.0), 578.0, 95.0, "apron-bay1-hangar-n");
        TryAddProp(AirfieldPropKind.FuelDrumStack, -(halfW + 28.0), 478.0, 12.0, "apron-bay1-drums");
        TryAddProp(AirfieldPropKind.RefuelBowserCart, -(halfW + 28.0), 582.0, -35.0, "apron-bay1-cart");

        TryAddProp(AirfieldPropKind.ApronSupportCluster, -(halfW + 25.0), 144.0, -45.0, "apron-bay0-support");
        TryAddProp(AirfieldPropKind.RefuelBowserCart, -(halfW + 26.0), 108.0, -70.0, "apron-bay0-cart");
        TryAddProp(AirfieldPropKind.FuelDrumStack, -(halfW + 30.0), 84.0, 22.0, "apron-bay0-drums");

        return props;
    }

    /// <summary>Computes batched draw-call and category counts for planned procedural props.</summary>
    public static AirfieldPropBudget ComputePropBudget(
        AirfieldSurfaceProfile profile,
        double runwayLengthMeters = RunwayLengthMeters,
        double runwayWidthMeters = RunwayHalfWidthMeters * 2.0,
        string? airfieldId = null)
    {
        IReadOnlyList<AirfieldPropPlacement> planned = PlanProps(profile, runwayLengthMeters, runwayWidthMeters, airfieldId);
        var kinds = new HashSet<AirfieldPropKind>();
        int revetmentBays = 0;
        int hardstands = 0;
        int aaPits = 0;
        int markers = 0;

        for (int i = 0; i < planned.Count; i++)
        {
            AirfieldPropKind k = planned[i].Kind;
            kinds.Add(k);
            switch (k)
            {
                case AirfieldPropKind.EpenRevetment:
                    revetmentBays += 2;
                    break;
                case AirfieldPropKind.HardstandPad:
                    hardstands++;
                    break;
                case AirfieldPropKind.SandbagAaPit:
                    aaPits++;
                    break;
                case AirfieldPropKind.PerimeterMarker:
                    markers++;
                    break;
            }
        }

        return new AirfieldPropBudget(
            profile.Id,
            planned.Count,
            kinds.Count,
            revetmentBays,
            hardstands,
            aaPits,
            markers);
    }

    private static double HashSigned(string a, string b, int salt)
    {
        unchecked
        {
            uint h = 2166136261u;
            for (int i = 0; i < a.Length; i++) h = (h ^ a[i]) * 16777619u;
            h = (h ^ (uint)salt) * 16777619u;
            for (int i = 0; i < b.Length; i++) h = (h ^ b[i]) * 16777619u;
            h ^= h >> 15;
            h *= 2246822519u;
            h ^= h >> 13;
            // Map to [-1.0, +1.0] deterministically.
            return ((h & 0xFFFFu) / 32767.5) - 1.0;
        }
    }
}

/// <summary>
/// Instantaneous live-wind kinematics for an airfield windsock swivel &amp; fabric cone.
/// Pure value type (zero allocations per frame).
/// </summary>
public readonly record struct AirfieldWindsockState(
    double YawRad,
    double Fill,
    double SpeedMs,
    double Turbulence);

/// <summary>
/// Pure engine-free windsock aerodynamics model: converts ENU wind velocity (m/s)
/// from <c>WeatherPreset.WindAt(WindsockMastHeightMeters)</c> into downwind swivel yaw
/// (Godot +Y CCW from +X East) and fabric inflation fill (0 = calm limp hang, 1 = taut).
/// </summary>
public static class AirfieldWindsockModel
{
    /// <summary>Height of the windsock swivel bearing above ground (m AGL).</summary>
    public const double MastHeightMeters = 6.55;

    private const double MinDirectionSpeedMs = 0.15;
    private const double ReferenceFillSpeedMs = 5.4;

    /// <summary>
    /// Evaluates downwind swivel yaw and fabric inflation from live ENU wind components.
    /// Zero heap allocations; safe to call every frame.
    /// </summary>
    public static AirfieldWindsockState Evaluate(
        double windEastMs,
        double windNorthMs,
        double turbulence,
        double timeSeconds,
        double defaultYawRad)
    {
        double speed = Math.Sqrt(windEastMs * windEastMs + windNorthMs * windNorthMs);
        double clampedTurb = Math.Clamp(turbulence, 0.0, 1.0);

        if (speed < MinDirectionSpeedMs)
        {
            return new AirfieldWindsockState(defaultYawRad, 0.0, speed, 0.0);
        }

        // Standard 15-knot (~7.7 m/s) aviation windsock inflation curve:
        // 0 m/s -> 0.00, 5 m/s -> 0.59, 7.7 m/s -> 0.82, 9 m/s -> 0.89, 16 m/s -> 0.995.
        double fill = 1.0 - Math.Exp(-Math.Pow(speed / ReferenceFillSpeedMs, 1.55));
        fill = Math.Clamp(fill, 0.0, 1.0);

        // Downwind heading in Godot ENU (+X East, -Z North):
        // local +X rotated by +yaw around +Y maps to (cos(yaw), 0, -sin(yaw)),
        // matching downwind vector (windEast, 0, -windNorth) when yaw = atan2(windNorth, windEast).
        double downwindYaw = Math.Atan2(windNorthMs, windEastMs);
        double wander = clampedTurb * (0.12 * Math.Sin(timeSeconds * 1.15)
            + 0.05 * Math.Sin(timeSeconds * 2.7 + 1.3));

        return new AirfieldWindsockState(downwindYaw + wander, fill, speed, clampedTurb);
    }
}

/// <summary>
/// Categories of historically authentic 1944 WW2 night airfield lighting elements rendered
/// via batched <c>MultiMeshInstance3D</c> flare/lamp draws (zero per-lamp scene lights).
/// </summary>
public enum AirfieldNightLightKind
{
    /// <summary>Warm flickering amber-orange gooseneck paraffin flare pot along both runway edges.</summary>
    RunwayGooseneckFlare = 0,

    /// <summary>Emerald-green approach-threshold flares marking the entry end of the active runway.</summary>
    ApproachThresholdGreen = 1,

    /// <summary>Ruby-red stop-bar flares marking the far overshoot end of the active runway.</summary>
    StopBarRed = 2,

    /// <summary>Dim blackout-shielded blue dispersal and perimeter taxiway guide markers.</summary>
    TaxiDispersalBlue = 3,

    /// <summary>Slow-pulsing ruby-red aviation obstruction beacon on the Watch Office / control roof.</summary>
    ControlObstructionBeacon = 4,

    /// <summary>Subtle warm blackout-curtained tungsten interior glow at the Watch Office balcony/windows.</summary>
    ControlWindowGlow = 5,

    /// <summary>Dim downward-shielded warm tungsten lamp illuminating the windsock / readiness hut.</summary>
    WindsockAccent = 6,
}

/// <summary>
/// One deterministically planned 1944 night airfield lighting point in airfield-local coordinates
/// (<paramref name="EastOffset"/> m across from centerline, <paramref name="Along"/> m from south threshold,
/// <paramref name="HeightAboveGroundMeters"/> m above local visual ground).
/// </summary>
public readonly record struct AirfieldNightLightPlacement(
    AirfieldNightLightKind Kind,
    double EastOffset,
    double Along,
    double HeightAboveGroundMeters,
    float SizeMeters,
    float Intensity,
    float PhaseSeed,
    bool HasGroundPot,
    string Tag);

/// <summary>Per-profile count summary for night airfield flare-path verification and budgets.</summary>
public readonly record struct AirfieldNightLightSummary(
    string ProfileId,
    int TotalLights,
    int RunwayFlares,
    int ThresholdGreen,
    int StopBarRed,
    int TaxiBlue,
    int ControlBeacons,
    int WindowGlows,
    int WindsockAccents,
    int GroundPots);

/// <summary>
/// Per-frame night airfield illumination state computed with zero heap allocations.
/// </summary>
public readonly record struct AirfieldNightLightFrame(
    bool Active,
    float NightFactor,
    float TowerWindowEnergy,
    float HutWindowEnergy,
    float BalconyLightEnergy);

/// <summary>
/// Pure engine-free 1944 WW2 night airfield flare-path planner and twilight activation model.
/// Guarantees exact midday (<c>sunElevationDegrees &gt;= +5°</c>) zero-activation invariance,
/// smooth C1 twilight ramp down to <c>-5°</c>, runway-edge clearance, and zero per-frame allocations.
/// </summary>
public static class AirfieldNightLightingModel
{
    /// <summary>Solar elevation (deg) at or above which all airfield night lights remain strictly off.</summary>
    public const float TwilightStartElevationDeg = 5.0f;

    /// <summary>Solar elevation (deg) at or below which airfield night lights reach full intensity.</summary>
    public const float FullNightElevationDeg = -5.0f;

    /// <summary>Nominal longitudinal spacing between runway edge gooseneck paraffin flares (m).</summary>
    public const double RunwayFlareSpacingMeters = 60.0;

    /// <summary>Lateral clearance from the active runway edge to the gooseneck flare line (m).</summary>
    public const double RunwayEdgeFlareClearanceMeters = 2.8;

    /// <summary>
    /// Smooth C1 twilight-to-night activation factor in <c>[0, 1]</c>:
    /// exact <c>0.0</c> for <c>sunElevationDegrees &gt;= +5°</c> (100% midday invariant),
    /// smooth Hermite ramp across <c>+5° → -5°</c>, exact <c>1.0</c> at and below <c>-5°</c>.
    /// </summary>
    public static float ComputeNightFactor(float sunElevationDegrees)
    {
        if (!float.IsFinite(sunElevationDegrees) || sunElevationDegrees >= TwilightStartElevationDeg)
        {
            return 0.0f;
        }

        if (sunElevationDegrees <= FullNightElevationDeg)
        {
            return 1.0f;
        }

        float t = (TwilightStartElevationDeg - sunElevationDegrees)
            / (TwilightStartElevationDeg - FullNightElevationDeg);
        return t * t * (3.0f - 2.0f * t);
    }

    /// <summary>
    /// Evaluates per-frame airfield night lighting energies with zero heap allocations.
    /// </summary>
    public static AirfieldNightLightFrame EvaluateFrame(float sunElevationDegrees)
    {
        float factor = ComputeNightFactor(sunElevationDegrees);
        if (factor <= 0.0f)
        {
            return new AirfieldNightLightFrame(false, 0.0f, 0.0f, 0.0f, 0.0f);
        }

        // Restrained, blackout-respecting 1944 Watch Office / caravan interior tungsten glow.
        return new AirfieldNightLightFrame(
            Active: true,
            NightFactor: factor,
            TowerWindowEnergy: 1.35f * factor,
            HutWindowEnergy: 0.42f * factor,
            BalconyLightEnergy: 0.58f * factor);
    }

    /// <summary>
    /// Deterministically plans the 1944 gooseneck paraffin flare path, green approach threshold bar,
    /// red far-end stop bar, dim blue dispersal/taxiway markers, Watch Office / control tower
    /// red obstruction beacon + blackout-filtered interior window glow, and windsock masthead lamp.
    /// </summary>
    public static IReadOnlyList<AirfieldNightLightPlacement> PlanNightLights(
        AirfieldSurfaceProfile? profile,
        double runwayLengthMeters = AirfieldStructureLayout.RunwayLengthMeters,
        double runwayWidthMeters = AirfieldStructureLayout.RunwayHalfWidthMeters * 2.0,
        string? airfieldId = null)
    {
        AirfieldSurfaceProfile activeProfile = profile ?? AirfieldSurfaceProfile.NormandyAlg;
        double length = Math.Max(400.0, runwayLengthMeters);
        double halfW = Math.Max(15.0, runwayWidthMeters * 0.5);
        double flareX = halfW + RunwayEdgeFlareClearanceMeters;
        string seedId = string.IsNullOrWhiteSpace(airfieldId) ? activeProfile.Id : airfieldId;

        var lights = new List<AirfieldNightLightPlacement>(112);

        void Add(
            AirfieldNightLightKind kind,
            double eastOffset,
            double along,
            double heightM,
            float sizeM,
            float intensity,
            bool hasPot,
            string tag)
        {
            if (!double.IsFinite(eastOffset) || !double.IsFinite(along) || !double.IsFinite(heightM))
            {
                return;
            }

            float seed = HashUnit(seedId, tag);
            lights.Add(new AirfieldNightLightPlacement(
                kind, eastOffset, along, heightM, sizeM, intensity, seed, hasPot, tag));
        }

        // 1. Gooseneck paraffin flare pots lining both edges of the runway every ~60 m.
        //    Placed at +-(halfW + 2.8 m) so they stay strictly outside the active deck while
        //    framing a crisp, unmistakable amber-orange flare corridor on approach and takeoff.
        int flareIdx = 0;
        for (double a = 60.0; a <= length - 55.0; a += RunwayFlareSpacingMeters)
        {
            flareIdx++;
            // Slight organic hand-placed stagger (+-0.35 m) like real ground-crew paraffin pots.
            double jitterW = (HashUnit(seedId, $"fw-{flareIdx}") - 0.5) * 0.65;
            double jitterE = (HashUnit(seedId, $"fe-{flareIdx}") - 0.5) * 0.65;
            Add(AirfieldNightLightKind.RunwayGooseneckFlare, -flareX + jitterW, a, 0.34,
                sizeM: 1.55f, intensity: 1.25f, hasPot: true, tag: $"flare-w-{flareIdx}");
            Add(AirfieldNightLightKind.RunwayGooseneckFlare, +flareX + jitterE, a, 0.34,
                sizeM: 1.55f, intensity: 1.25f, hasPot: true, tag: $"flare-e-{flareIdx}");
        }

        // 2. Green approach-threshold bar at the south entry end (along = -2.0 m)
        //    and two flanking green lead-in flares at along = -28.0 m.
        double[] barOffsets = { -flareX, -halfW * 0.72, -halfW * 0.34, +halfW * 0.34, +halfW * 0.72, +flareX };
        for (int i = 0; i < barOffsets.Length; i++)
        {
            Add(AirfieldNightLightKind.ApproachThresholdGreen, barOffsets[i], -2.0, 0.32,
                sizeM: 1.48f, intensity: 1.30f, hasPot: true, tag: $"thresh-green-{i + 1}");
        }

        Add(AirfieldNightLightKind.ApproachThresholdGreen, -flareX, -28.0, 0.32,
            sizeM: 1.42f, intensity: 1.15f, hasPot: true, tag: "thresh-leadin-w");
        Add(AirfieldNightLightKind.ApproachThresholdGreen, +flareX, -28.0, 0.32,
            sizeM: 1.42f, intensity: 1.15f, hasPot: true, tag: "thresh-leadin-e");

        // 3. Red stop-bar flares across the far overshoot end (along = length, slightly elevated
        //    on tripod markers so the crimson stop bar stays visible over runway crown & globe curvature).
        for (int i = 0; i < barOffsets.Length; i++)
        {
            Add(AirfieldNightLightKind.StopBarRed, barOffsets[i], length, 0.72,
                sizeM: 2.25f, intensity: 1.85f, hasPot: true, tag: $"stopbar-red-{i + 1}");
        }

        // 4. Dim wartime blue dispersal/taxiway guide markers along West Bay 0, Bay 1 aprons,
        //    and the west perimeter dispersal track (low-intensity, blackout-respecting).
        double apronEntryX = -(halfW + 9.0);
        Add(AirfieldNightLightKind.TaxiDispersalBlue, apronEntryX, 64.0, 0.28, 0.85f, 0.78f, true, "taxi-bay0-s");
        Add(AirfieldNightLightKind.TaxiDispersalBlue, apronEntryX, 166.0, 0.28, 0.85f, 0.78f, true, "taxi-bay0-n");
        Add(AirfieldNightLightKind.TaxiDispersalBlue, -53.0, 82.0, 0.28, 0.80f, 0.72f, true, "taxi-bay0-deck-s");
        Add(AirfieldNightLightKind.TaxiDispersalBlue, -53.0, 148.0, 0.28, 0.80f, 0.72f, true, "taxi-bay0-deck-n");

        Add(AirfieldNightLightKind.TaxiDispersalBlue, apronEntryX, 474.0, 0.28, 0.85f, 0.78f, true, "taxi-bay1-s");
        Add(AirfieldNightLightKind.TaxiDispersalBlue, apronEntryX, 586.0, 0.28, 0.85f, 0.78f, true, "taxi-bay1-n");

        int trackSeq = 0;
        double trackEnd = Math.Min(940.0, length - 80.0);
        for (double a = 210.0; a <= trackEnd; a += 95.0)
        {
            if (a > 455.0 && a < 605.0)
            {
                continue;
            }

            trackSeq++;
            Add(AirfieldNightLightKind.TaxiDispersalBlue, -46.5, a, 0.28, 0.78f, 0.68f, true, $"taxi-track-e-{trackSeq}");
            Add(AirfieldNightLightKind.TaxiDispersalBlue, -61.5, a, 0.28, 0.78f, 0.68f, true, $"taxi-track-w-{trackSeq}");
        }

        // 5. Control building (Watch Office 12779 / Control Caravan / Luftwaffe Flugleitung / Forward Ops Hut):
        //    red aviation roof obstruction beacon + subtle warm interior balcony/window glow.
        IReadOnlyList<AirfieldPlacement> structures = AirfieldStructureLayout.PlacementsFor(activeProfile);
        bool controlPlaced = false;
        bool windsockPlaced = false;

        for (int i = 0; i < structures.Count; i++)
        {
            AirfieldPlacement p = structures[i];
            if (string.Equals(p.ModelId, "raf-watch-office-12779", StringComparison.OrdinalIgnoreCase))
            {
                // Roof steel mast tops out at Y = 12.30 m; upper control room glass wrap sits at Y = 7.4..9.4 m.
                Add(AirfieldNightLightKind.ControlObstructionBeacon, p.EastOffset, p.Along, 12.45,
                    sizeM: 1.85f, intensity: 1.55f, hasPot: false, tag: "beacon-watch-office");
                Add(AirfieldNightLightKind.ControlWindowGlow, p.EastOffset - 4.4, p.Along, 8.2,
                    sizeM: 2.35f, intensity: 0.72f, hasPot: false, tag: "window-watch-office-balcony");
                controlPlaced = true;
            }
            else if (string.Equals(p.ModelId, "raf-control-caravan", StringComparison.OrdinalIgnoreCase))
            {
                // Caravan roof mast tops out at Y = 3.85 m; glazed observation bay sits around Y = 2.45 m.
                Add(AirfieldNightLightKind.ControlObstructionBeacon, p.EastOffset, p.Along, 4.05,
                    sizeM: 1.65f, intensity: 1.48f, hasPot: false, tag: "beacon-control-caravan");
                Add(AirfieldNightLightKind.ControlWindowGlow, p.EastOffset - 0.9, p.Along - 0.4, 2.45,
                    sizeM: 1.65f, intensity: 0.68f, hasPot: false, tag: "window-control-caravan");
                controlPlaced = true;
            }
            else if (string.Equals(p.ModelId, "lw-control-building", StringComparison.OrdinalIgnoreCase))
            {
                // Luftwaffe Flugleitung roof mast tops out at Y = 10.50 m; control room glass at Y = 4.4 m.
                Add(AirfieldNightLightKind.ControlObstructionBeacon, p.EastOffset, p.Along, 10.65,
                    sizeM: 1.85f, intensity: 1.55f, hasPot: false, tag: "beacon-lw-flugleitung");
                Add(AirfieldNightLightKind.ControlWindowGlow, p.EastOffset - 4.2, p.Along, 4.6,
                    sizeM: 2.15f, intensity: 0.70f, hasPot: false, tag: "window-lw-flugleitung");
                controlPlaced = true;
            }
            else if (string.Equals(p.ModelId, "desert-stone-watchhouse", StringComparison.OrdinalIgnoreCase))
            {
                Add(AirfieldNightLightKind.ControlObstructionBeacon, p.EastOffset, p.Along, 8.45,
                    sizeM: 1.70f, intensity: 1.48f, hasPot: false, tag: "beacon-desert-watchhouse");
                Add(AirfieldNightLightKind.ControlWindowGlow, p.EastOffset - 3.2, p.Along, 2.35,
                    sizeM: 1.75f, intensity: 0.68f, hasPot: false, tag: "window-desert-watchhouse");
                controlPlaced = true;
            }
            else if (string.Equals(p.ModelId, "vvs-control-tower", StringComparison.OrdinalIgnoreCase))
            {
                Add(AirfieldNightLightKind.ControlObstructionBeacon, p.EastOffset, p.Along, 10.35,
                    sizeM: 1.75f, intensity: 1.50f, hasPot: false, tag: "beacon-vvs-tower");
                Add(AirfieldNightLightKind.ControlWindowGlow, p.EastOffset - 2.8, p.Along, 5.40,
                    sizeM: 1.85f, intensity: 0.68f, hasPot: false, tag: "window-vvs-tower");
                controlPlaced = true;
            }
            else if (string.Equals(p.ModelId, "ita-palazzina-comando", StringComparison.OrdinalIgnoreCase))
            {
                Add(AirfieldNightLightKind.ControlObstructionBeacon, p.EastOffset, p.Along, 8.55,
                    sizeM: 1.80f, intensity: 1.52f, hasPot: false, tag: "beacon-ita-palazzina");
                Add(AirfieldNightLightKind.ControlWindowGlow, p.EastOffset - 4.4, p.Along, 4.90,
                    sizeM: 2.05f, intensity: 0.70f, hasPot: false, tag: "window-ita-palazzina");
                controlPlaced = true;
            }
            else if (string.Equals(p.ModelId, "nordic-timber-tower", StringComparison.OrdinalIgnoreCase))
            {
                Add(AirfieldNightLightKind.ControlObstructionBeacon, p.EastOffset, p.Along, 8.85,
                    sizeM: 1.75f, intensity: 1.50f, hasPot: false, tag: "beacon-nordic-tower");
                Add(AirfieldNightLightKind.ControlWindowGlow, p.EastOffset - 2.8, p.Along, 5.85,
                    sizeM: 1.85f, intensity: 0.68f, hasPot: false, tag: "window-nordic-tower");
                controlPlaced = true;
            }
            else if (!controlPlaced && string.Equals(p.Tag, "feld-ops-hut", StringComparison.OrdinalIgnoreCase))
            {
                Add(AirfieldNightLightKind.ControlObstructionBeacon, p.EastOffset, p.Along, 4.55,
                    sizeM: 1.65f, intensity: 1.45f, hasPot: false, tag: "beacon-feld-ops");
                Add(AirfieldNightLightKind.ControlWindowGlow, p.EastOffset - 2.6, p.Along, 1.55,
                    sizeM: 1.55f, intensity: 0.62f, hasPot: false, tag: "window-feld-ops");
                controlPlaced = true;
            }
            else if (string.Equals(p.ModelId, "raf-windsock", StringComparison.OrdinalIgnoreCase))
            {
                // Dim downward-shielded warm tungsten lamp at the top of the windsock mast (Y = 6.95 m).
                Add(AirfieldNightLightKind.WindsockAccent, p.EastOffset, p.Along, 6.95,
                    sizeM: 1.35f, intensity: 0.72f, hasPot: false, tag: "windsock-masthead-lamp");
                windsockPlaced = true;
            }
            else if (string.Equals(p.ModelId, "raf-dispersal-hut", StringComparison.OrdinalIgnoreCase)
                && p.Along < 200.0)
            {
                // Dim shielded doorway lantern beside readiness / dispersal hut.
                double doorSign = p.EastOffset >= 0.0 ? -1.0 : 1.0;
                Add(AirfieldNightLightKind.WindsockAccent, p.EastOffset + doorSign * 2.8, p.Along, 2.25,
                    sizeM: 1.15f, intensity: 0.52f, hasPot: false, tag: $"hut-lantern-{p.Tag}");
            }
        }

        if (!controlPlaced)
        {
            Add(AirfieldNightLightKind.ControlObstructionBeacon, halfW + 30.0, 86.0, 6.0,
                sizeM: 1.70f, intensity: 1.45f, hasPot: false, tag: "beacon-fallback");
        }

        if (!windsockPlaced)
        {
            Add(AirfieldNightLightKind.WindsockAccent, halfW + 24.5, 92.0, 6.95,
                sizeM: 1.35f, intensity: 0.70f, hasPot: false, tag: "windsock-fallback");
        }

        return lights;
    }

    /// <summary>Computes category counts for tests and verification.</summary>
    public static AirfieldNightLightSummary SummarizeNightLights(
        AirfieldSurfaceProfile? profile,
        double runwayLengthMeters = AirfieldStructureLayout.RunwayLengthMeters,
        double runwayWidthMeters = AirfieldStructureLayout.RunwayHalfWidthMeters * 2.0,
        string? airfieldId = null)
    {
        AirfieldSurfaceProfile active = profile ?? AirfieldSurfaceProfile.NormandyAlg;
        IReadOnlyList<AirfieldNightLightPlacement> planned =
            PlanNightLights(active, runwayLengthMeters, runwayWidthMeters, airfieldId);

        int flares = 0, green = 0, red = 0, blue = 0, beacons = 0, windows = 0, windsocks = 0, pots = 0;
        for (int i = 0; i < planned.Count; i++)
        {
            AirfieldNightLightPlacement item = planned[i];
            if (item.HasGroundPot)
            {
                pots++;
            }

            switch (item.Kind)
            {
                case AirfieldNightLightKind.RunwayGooseneckFlare: flares++; break;
                case AirfieldNightLightKind.ApproachThresholdGreen: green++; break;
                case AirfieldNightLightKind.StopBarRed: red++; break;
                case AirfieldNightLightKind.TaxiDispersalBlue: blue++; break;
                case AirfieldNightLightKind.ControlObstructionBeacon: beacons++; break;
                case AirfieldNightLightKind.ControlWindowGlow: windows++; break;
                case AirfieldNightLightKind.WindsockAccent: windsocks++; break;
            }
        }

        return new AirfieldNightLightSummary(
            active.Id, planned.Count, flares, green, red, blue, beacons, windows, windsocks, pots);
    }

    private static float HashUnit(string a, string b)
    {
        unchecked
        {
            uint h = 2166136261u;
            for (int i = 0; i < a.Length; i++) h = (h ^ a[i]) * 16777619u;
            h = (h ^ 0x9E3779B9u) * 16777619u;
            for (int i = 0; i < b.Length; i++) h = (h ^ b[i]) * 16777619u;
            h ^= h >> 15;
            h *= 2246822519u;
            h ^= h >> 13;
            return (h & 0xFFFFu) / 65535.0f;
        }
    }
}
