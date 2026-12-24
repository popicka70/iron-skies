using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// The last place where a pilot saw a target. After the target goes into cloud the pilot follows its last
/// known course for a while and then gives up (spec 0087).
/// </summary>
public struct TargetMemory
{
    /// <summary>How long a pilot searches. An estimate: 20 s is 2 to 3 km of flight.</summary>
    public const double SearchSec = 20.0;

    private Vec3 _position;
    private Vec3 _velocity;
    private double _timeSec;
    private bool _known;

    public void See(Vec3 position, Vec3 velocity, double timeSec) =>
        (_position, _velocity, _timeSec, _known) = (position, velocity, timeSec, true);

    /// <summary>Where the target should be now. False when it was never seen or the search is over.</summary>
    public bool TryGuess(double timeSec, out Vec3 position, out Vec3 velocity)
    {
        double age = timeSec - _timeSec;
        _known &= age is >= 0.0 and <= SearchSec;
        (position, velocity) = (_position + _velocity * age, _velocity);
        return _known;
    }
}
