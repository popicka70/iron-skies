using System.Threading;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Engine-free airfield contact surface (ADR-0018, ADR-0022): inside each strip the ground is
/// the graded runway deck (<see cref="RunwayGradeProfile"/> + offset, no crossfall), blending
/// linearly back to the raw terrain across the shoulders. Outside every strip it is the terrain.
/// Uses an O(1) <see cref="AirfieldSpatialIndex"/> and lazy on-demand <see cref="RunwayGradeProfile"/>
/// caching so catalogs with 1,000+ airfields start in &lt; 5 ms without sampling unstreamed DEM tiles.
/// Once warmed, <see cref="HeightAt"/> allocates zero bytes.
/// </summary>
public sealed class GradedAirfieldGround : IGroundSurface, ISurfaceMaterialQuery
{
    /// <summary>Mown landing-ground margin around every strip; open farmland starts beyond it.</summary>
    public const double MownAirfieldMarginMeters = 180.0;

    private readonly IGroundSurface _terrain;
    private readonly AirfieldPlacementSpec[] _airfields;
    private readonly AirfieldSpatialIndex _spatialIndex;
    private readonly RunwayGradeProfile?[][] _grades;
    private readonly GroundSurfaceKind[][] _surfaceKinds;
    private readonly double _groundOffset;
    private readonly double _shoulderMeters;
    private readonly bool _enableSurfaceMaterials;
    private readonly double _wetness;
    private readonly ISurfaceMaterialQuery? _terrainSurface;
    private int _builtProfileCount;

    public GradedAirfieldGround(
        IGroundSurface terrain,
        AirfieldPlacementSpec[] airfields,
        double groundOffset = AirfieldCatalog.GroundOffset,
        double shoulderMeters = AirfieldCatalog.ShoulderMeters,
        AirfieldSpatialIndex? spatialIndex = null,
        bool enableSurfaceMaterials = false,
        double surfaceWetness = 0.0,
        ISurfaceMaterialQuery? terrainSurface = null)
    {
        _terrain = terrain;
        _airfields = airfields;
        _spatialIndex = spatialIndex ?? new AirfieldSpatialIndex(airfields);
        _groundOffset = groundOffset;
        _shoulderMeters = shoulderMeters;
        _enableSurfaceMaterials = enableSurfaceMaterials;
        _wetness = surfaceWetness;
        _terrainSurface = terrainSurface ?? terrain as ISurfaceMaterialQuery;
        _grades = new RunwayGradeProfile?[airfields.Length][];
        _surfaceKinds = new GroundSurfaceKind[airfields.Length][];
        for (int i = 0; i < airfields.Length; i++)
        {
            _grades[i] = new RunwayGradeProfile?[airfields[i].RunwayCount];
            // Resolved once here: the lookup normalises strings, and SurfaceAt runs per wheel at 240 Hz.
            var kinds = new GroundSurfaceKind[airfields[i].RunwayCount];
            for (int r = 0; r < kinds.Length; r++)
            {
                kinds[r] = ResolveRunwaySurfaceKind(airfields[i].ProfileId, airfields[i].GetRunway(r).SurfaceOverride);
            }
            _surfaceKinds[i] = kinds;
        }
    }

    public SurfaceSample SurfaceAt(double eastMeters, double northMeters)
    {
        if (!_enableSurfaceMaterials)
        {
            return new SurfaceSample(GroundSurfaceKind.Default);
        }

        double blend = _spatialIndex.StripBlendAt(
            eastMeters, northMeters, _shoulderMeters,
            out int index, out int runwayIndex, out _);
        if (blend >= 0.35 && (uint)index < (uint)_airfields.Length)
        {
            return new SurfaceSample(_surfaceKinds[index][runwayIndex], _wetness);
        }

        SurfaceSample terrain = _terrainSurface?.SurfaceAt(eastMeters, northMeters)
            ?? new SurfaceSample(GroundSurfaceKind.Grass, _wetness);
        if (terrain.Kind == GroundSurfaceKind.RoughField
            && _spatialIndex.StripBlendAt(
                eastMeters, northMeters, MownAirfieldMarginMeters, out _, out _, out _) > 0.0)
        {
            // The landing ground around the strips is kept mown and rolled.
            return new SurfaceSample(GroundSurfaceKind.Grass, terrain.Wetness);
        }

        return terrain;
    }

    public static GroundSurfaceKind ResolveRunwaySurfaceKind(string profileId, string? surfaceOverride)
    {
        if (!string.IsNullOrWhiteSpace(surfaceOverride))
        {
            return surfaceOverride.Trim().ToLowerInvariant() switch
            {
                "concrete" => GroundSurfaceKind.Concrete,
                "tarmac" or "asphalt" => GroundSurfaceKind.Tarmac,
                "grass" or "turf" => GroundSurfaceKind.Grass,
                "sommerfeld" or "sommerfeldtrack" or "psp" or "smt" => GroundSurfaceKind.SommerfeldTrack,
                "desert" or "desertsand" or "desert-sand" or "sand" => GroundSurfaceKind.DesertSand,
                "limestone" or "crushedlimestone" or "crushed-limestone" => GroundSurfaceKind.CrushedLimestone,
                "earth" or "compactedearth" or "compacted-earth" => GroundSurfaceKind.CompactedEarth,
                "snow" or "wintersnow" or "winter-snow" => GroundSurfaceKind.WinterSnow,
                "mud" => GroundSurfaceKind.Mud,
                "water" => GroundSurfaceKind.Water,
                _ => GroundSurfaceKind.Grass,
            };
        }

        return profileId.Trim().ToLowerInvariant() switch
        {
            "normandy-alg" or "pacific-psp" => GroundSurfaceKind.SommerfeldTrack,
            "raf-bomber-class-a" or "vvs-permanent" or "alpine-valley-base" => GroundSurfaceKind.Concrete,
            "luftwaffe-fliegerhorst" or "raf-fighter-sector" => GroundSurfaceKind.Tarmac,
            "luftwaffe-feldflugplatz" or "nordic-forest-strip" => GroundSurfaceKind.Grass,
            "desert-alg" => GroundSurfaceKind.DesertSand,
            "regia-aeronautica-med" or "pacific-coral" => GroundSurfaceKind.CrushedLimestone,
            "vvs-forward-steppe" => GroundSurfaceKind.CompactedEarth,
            "winter-snow-strip" => GroundSurfaceKind.WinterSnow,
            _ => GroundSurfaceKind.Grass,
        };
    }

    public AirfieldPlacementSpec[] Airfields => _airfields;

    public AirfieldSpatialIndex SpatialIndex => _spatialIndex;

    /// <summary>Number of runway grade profiles lazily built so far (0 immediately after construction).</summary>
    public int BuiltProfileCount => Volatile.Read(ref _builtProfileCount);

    public RunwayGradeProfile GradeFor(int airfieldIndex, int runwayIndex = 0) =>
        GetOrBuildGrade(airfieldIndex, runwayIndex);

    /// <summary>
    /// Pre-builds all runway grade profiles for <paramref name="airfieldIndex"/> (e.g. when
    /// <c>AirfieldStreamer</c> activates an airfield within 28 km). Idempotent and thread-safe.
    /// </summary>
    public void WarmAirfield(int airfieldIndex)
    {
        if ((uint)airfieldIndex >= (uint)_airfields.Length)
        {
            return;
        }

        int runwayCount = _grades[airfieldIndex].Length;
        for (int r = 0; r < runwayCount; r++)
        {
            _ = GetOrBuildGrade(airfieldIndex, r);
        }
    }

    public double HeightAt(double eastMeters, double northMeters)
    {
        double height = _terrain.HeightAt(eastMeters, northMeters);
        double blend = _spatialIndex.StripBlendAt(
            eastMeters, northMeters, _shoulderMeters,
            out int index, out int runwayIndex, out double along);
        if (blend <= 0.0)
        {
            return height;
        }

        RunwayGradeProfile profile = GetOrBuildGrade(index, runwayIndex);
        double deck = profile.DeckAt(along) + _groundOffset;
        return height + (deck - height) * blend;
    }

    private RunwayGradeProfile GetOrBuildGrade(int airfieldIndex, int runwayIndex)
    {
        RunwayGradeProfile?[] slots = _grades[airfieldIndex];
        RunwayGradeProfile? existing = Volatile.Read(ref slots[runwayIndex]);
        if (existing is not null)
        {
            return existing;
        }

        ref readonly AirfieldPlacementSpec af = ref _airfields[airfieldIndex];
        RunwayGradeProfile built;
        if (runwayIndex == 0)
        {
            built = RunwayGradeProfile.Build(af.PrimaryRunway, _terrain, _groundOffset, _shoulderMeters);
        }
        else
        {
            RunwayGradeProfile primaryGrade = GetOrBuildGrade(airfieldIndex, 0);
            AirfieldRunwayPlacement sec = af.GetRunway(runwayIndex);
            built = RunwayGradeProfile.BuildWithIntersectionTieIn(
                in sec, af.PrimaryRunway, primaryGrade, _terrain, _groundOffset, _shoulderMeters);
        }

        RunwayGradeProfile? prior = Interlocked.CompareExchange(ref slots[runwayIndex], built, null);
        if (prior is not null)
        {
            return prior;
        }

        Interlocked.Increment(ref _builtProfileCount);
        return built;
    }
}
