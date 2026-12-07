using System;
using System.Collections.Generic;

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
            ["raf-nissen-hut"] = new("raf-nissen-hut", 2.6, 5.6, 0.9, AirfieldSeatingMode.PlumbWithFootings, 1148, 4, 4500f, true, 0.50f),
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
            ["raf-watch-office-12779"] = new("raf-watch-office-12779", 7.0, 7.2, 1.25, AirfieldSeatingMode.PlumbWithFootings, 1284, 5, 6500f, true, 0.54f),

            // Generic Luftwaffe Fliegerhorst / Feldflugplatz additions (3 models; zero insignia)
            ["lw-hangar"] = new("lw-hangar", 23.2, 18.8, 1.4, AirfieldSeatingMode.PlumbWithFootings, 454, 5, 7500f, true, 0.56f),
            ["lw-flak-position"] = new("lw-flak-position", 3.7, 3.7, 0.32, AirfieldSeatingMode.FollowTerrainSlope, 572, 4, 3000f, true, 0.44f),
            ["lw-control-building"] = new("lw-control-building", 6.2, 5.2, 1.2, AirfieldSeatingMode.PlumbWithFootings, 298, 5, 6000f, true, 0.52f),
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

    /// <summary>Returns the period-correct placement list for the active airfield profile.</summary>
    public static IReadOnlyList<AirfieldPlacement> PlacementsFor(AirfieldSurfaceProfile profile)
    {
        if (profile is null)
        {
            return NormandyAlgPlacements;
        }

        string id = profile.Id.Trim().ToLowerInvariant();
        if (id == AirfieldSurfaceProfile.RafBomberClassA.Id)
        {
            return RafBomberClassAPlacements;
        }

        if (id == AirfieldSurfaceProfile.LuftwaffeFliegerhorst.Id)
        {
            return LuftwaffeFliegerhorstPlacements;
        }

        if (id == AirfieldSurfaceProfile.LuftwaffeFeldflugplatz.Id)
        {
            return LuftwaffeFeldflugplatzPlacements;
        }

        if (id == AirfieldSurfaceProfile.NormandyAlg.Id)
        {
            return NormandyAlgPlacements;
        }

        return profile.Surface switch
        {
            AirfieldSurfaceType.Concrete => RafBomberClassAPlacements,
            AirfieldSurfaceType.Tarmac => LuftwaffeFliegerhorstPlacements,
            AirfieldSurfaceType.Grass => LuftwaffeFeldflugplatzPlacements,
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
