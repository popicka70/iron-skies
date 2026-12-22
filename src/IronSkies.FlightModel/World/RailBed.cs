using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Formation level of a railway (spec 0069). The terrain is drawn as triangles between 25 m
/// lattice points, so the height at the track centre says nothing about the triangle edge two
/// metres beside it. This samples that same triangle surface and takes the highest point under
/// the whole track width. Tracks, embankments, level crossings and trains all use it, so rails
/// stay above the ground and wheels stay on the rails.
/// Depends on position only: neighbouring cells and joined lines always meet at one height.
/// Holds a small lattice cache; keep one instance per line or per call. Never allocates.
/// </summary>
public struct RailBed
{
    /// <summary>Along-track sampling: short enough that no triangle edge hides between samples.</summary>
    public const double SampleStepM = 6.25;

    /// <summary>Half the ballast width that must clear the ground.</summary>
    public const double HalfWidthM = 2.6;

    /// <summary>A simplified track chord may cut at most this far into the sampled bed.</summary>
    public const double MaxChordCutM = 0.05;

    private const double DiagonalM = HalfWidthM * 0.70710678118654752;

    /// <summary>Lowest rail bed above a stream without a mapped bridge.</summary>
    private const double WaterClearanceM = 0.4;

    private DrawnTerrain _terrain;
    private bool _dry;

    /// <summary>A bed for ground known to hold no water within <see cref="WaterReachM"/> of any sample.</summary>
    public static RailBed OnDryGround => new() { _dry = true };

    /// <summary>Farthest a sample looks for water: the ballast edge plus one lattice cell.</summary>
    public const double WaterReachM = HalfWidthM + DrawnTerrain.LatticeM;

    /// <summary>
    /// A bed for several samples within <paramref name="reachM"/> of a point. Asks once whether
    /// water is near instead of at every sample; trains sample thousands of points a second.
    /// </summary>
    public static RailBed Around(IGroundSurface ground, double east, double north, double reachM)
    {
        double reach = reachM + WaterReachM;
        return new RailBed
        {
            _dry = ground is not IMappedWater water
                || !water.MayHoldMappedWater(east - reach, north - reach, east + reach, north + reach),
        };
    }

    /// <summary>Highest drawn ground under the track at a point (without any mesh lift).</summary>
    public double HeightAt(IGroundSurface ground, double east, double north)
    {
        _terrain.Water = _dry ? null : ground as IMappedWater;
        double h = _terrain.HeightAt(ground, east, north);
        if (_terrain.Water is not null && _terrain.Water.TryGetMappedWater(east, north, out double water))
        {
            h = DeterministicMath.Max(h, water + WaterClearanceM);
        }

        h = DeterministicMath.Max(h, _terrain.HeightAt(ground, east + HalfWidthM, north));
        h = DeterministicMath.Max(h, _terrain.HeightAt(ground, east - HalfWidthM, north));
        h = DeterministicMath.Max(h, _terrain.HeightAt(ground, east, north + HalfWidthM));
        h = DeterministicMath.Max(h, _terrain.HeightAt(ground, east, north - HalfWidthM));
        h = DeterministicMath.Max(h, _terrain.HeightAt(ground, east + DiagonalM, north + DiagonalM));
        h = DeterministicMath.Max(h, _terrain.HeightAt(ground, east + DiagonalM, north - DiagonalM));
        h = DeterministicMath.Max(h, _terrain.HeightAt(ground, east - DiagonalM, north + DiagonalM));
        return DeterministicMath.Max(h, _terrain.HeightAt(ground, east - DiagonalM, north - DiagonalM));
    }
}
