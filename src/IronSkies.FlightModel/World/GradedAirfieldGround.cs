using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Engine-free airfield contact surface: inside each strip the ground is the graded runway deck
/// (<see cref="RunwayGradeProfile"/> + offset, no crossfall), blending linearly back to the raw
/// terrain across the shoulders. Outside every strip it is the terrain. The game's
/// <c>AirfieldSurface</c> delegates to this type, so tests exercise the production arithmetic.
/// <see cref="HeightAt"/> allocates nothing.
/// </summary>
public sealed class GradedAirfieldGround : IGroundSurface
{
    private readonly IGroundSurface _terrain;
    private readonly AirfieldPlacementSpec[] _airfields;
    private readonly RunwayGradeProfile[] _grades;
    private readonly double _groundOffset;
    private readonly double _shoulderMeters;

    public GradedAirfieldGround(
        IGroundSurface terrain,
        AirfieldPlacementSpec[] airfields,
        double groundOffset = AirfieldCatalog.GroundOffset,
        double shoulderMeters = AirfieldCatalog.ShoulderMeters)
    {
        _terrain = terrain;
        _airfields = airfields;
        _groundOffset = groundOffset;
        _shoulderMeters = shoulderMeters;
        _grades = new RunwayGradeProfile[airfields.Length];
        for (int i = 0; i < airfields.Length; i++)
        {
            _grades[i] = RunwayGradeProfile.Build(airfields[i], terrain, groundOffset, shoulderMeters);
        }
    }

    public AirfieldPlacementSpec[] Airfields => _airfields;

    public RunwayGradeProfile GradeFor(int airfieldIndex) => _grades[airfieldIndex];

    public double HeightAt(double eastMeters, double northMeters)
    {
        double height = _terrain.HeightAt(eastMeters, northMeters);
        double blend = AirfieldCatalog.StripBlendAt(
            _airfields, eastMeters, northMeters, _shoulderMeters, out int index, out double along);
        if (blend <= 0.0)
        {
            return height;
        }

        double deck = _grades[index].DeckAt(along) + _groundOffset;
        return height + (deck - height) * blend;
    }
}
