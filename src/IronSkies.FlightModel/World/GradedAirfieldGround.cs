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
public sealed class GradedAirfieldGround : IGroundSurface
{
    private readonly IGroundSurface _terrain;
    private readonly AirfieldPlacementSpec[] _airfields;
    private readonly AirfieldSpatialIndex _spatialIndex;
    private readonly RunwayGradeProfile?[][] _grades;
    private readonly double _groundOffset;
    private readonly double _shoulderMeters;
    private int _builtProfileCount;

    public GradedAirfieldGround(
        IGroundSurface terrain,
        AirfieldPlacementSpec[] airfields,
        double groundOffset = AirfieldCatalog.GroundOffset,
        double shoulderMeters = AirfieldCatalog.ShoulderMeters,
        AirfieldSpatialIndex? spatialIndex = null)
    {
        _terrain = terrain;
        _airfields = airfields;
        _spatialIndex = spatialIndex ?? new AirfieldSpatialIndex(airfields);
        _groundOffset = groundOffset;
        _shoulderMeters = shoulderMeters;
        _grades = new RunwayGradeProfile?[airfields.Length][];
        for (int i = 0; i < airfields.Length; i++)
        {
            _grades[i] = new RunwayGradeProfile?[airfields[i].RunwayCount];
        }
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
