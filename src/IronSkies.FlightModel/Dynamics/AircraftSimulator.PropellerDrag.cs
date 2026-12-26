using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AircraftSimulator
{
    // Drag coefficient of a feathered propeller on disc area. Engineering estimate
    // (see ADR-0012 and game/assets/aircraft/ju88-a4/validation.md).
    private const double FeatherDragCoefficient = 0.015;

    /// <summary>
    /// Propeller drag against the thrust axis, signed with the axial airspeed. A failed engine's
    /// propeller windmills and feathering reduces that; a throttled engine brakes (spec 0070).
    /// </summary>
    private static double PropellerDragN(
        IEngineModel engine, EngineDefinition config, double axialSpeed, in AtmosphereSample atm,
        bool propellerDetached = false)
    {
        if (propellerDetached)
        {
            return 0.0;
        }

        if (engine.IgnitionEnabled && !engine.Seized && !engine.Feathered)
        {
            return engine.IdlingPropellerDragN(axialSpeed, atm);
        }

        if (config.PropellerDiameterM <= 0.0 || DeterministicMath.Abs(axialSpeed) <= 0.5)
        {
            return 0.0;
        }

        double discArea = DeterministicMath.Pi
            * config.PropellerDiameterM * config.PropellerDiameterM * 0.25;
        double coefficient = engine.Feathered
            ? FeatherDragCoefficient
            : EngineModel.WindmillDragCoefficient;
        return DeterministicMath.Sign(axialSpeed) * (0.5 * atm.DensityKgM3 * axialSpeed * axialSpeed
            * discArea * coefficient);
    }
}
