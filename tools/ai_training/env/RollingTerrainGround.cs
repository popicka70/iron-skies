using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.AiTrainingEnv;

/// <summary>
/// Deterministic, allocation-free procedural rolling-hill <see cref="IGroundSurface"/>
/// parameterized per episode in <see cref="EnvSlot"/> for terrain-aware flight training.
/// </summary>
public sealed class RollingTerrainGround : IGroundSurface
{
    private double _baseElevationM;
    private double _reliefM;
    private double _phase1;
    private double _phase2;
    private double _phase3;
    private double _phase4;

    public void Configure(ref DeterministicRandom rng, double baseElevationM, double reliefM)
    {
        _baseElevationM = DeterministicMath.Max(0.0, baseElevationM);
        _reliefM = DeterministicMath.Max(0.0, reliefM);
        _phase1 = rng.NextDouble() * DeterministicMath.TwoPi;
        _phase2 = rng.NextDouble() * DeterministicMath.TwoPi;
        _phase3 = rng.NextDouble() * DeterministicMath.TwoPi;
        _phase4 = rng.NextDouble() * DeterministicMath.TwoPi;
    }

    public double HeightAt(double eastMeters, double northMeters)
    {
        if (_reliefM <= 1e-6)
        {
            return _baseElevationM;
        }

        double wave1 = DeterministicMath.Sin(eastMeters * (1.0 / 1100.0) + _phase1)
            * DeterministicMath.Cos(northMeters * (1.0 / 1250.0) + _phase2);
        double wave2 = DeterministicMath.Sin((eastMeters + northMeters) * (1.0 / 750.0) + _phase3);
        double wave3 = DeterministicMath.Cos((eastMeters - northMeters) * (1.0 / 520.0) + _phase4);
        double h = _baseElevationM + _reliefM * (0.55 * wave1 + 0.30 * wave2 + 0.15 * wave3);
        return h > 0.0 ? h : 0.0;
    }
}
