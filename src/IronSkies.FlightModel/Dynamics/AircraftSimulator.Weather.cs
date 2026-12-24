using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AircraftSimulator
{
    private DrydenTurbulence _turbulence;
    private IceEffect _iceEffect;

    /// <summary>
    /// Mean wind velocity in the ENU frame (m/s). The default is calm; the runtime sets
    /// this from the weather. The gust from <see cref="TurbulenceIntensity"/> is added to
    /// it before the air-relative airflow is computed (spec 0012 step 1).
    /// </summary>
    public Vec3 WindVelocityEnu { get; set; }

    /// <summary>
    /// Turbulence intensity, 0 (smooth) … 1 (severe). Default 0 leaves the simulation
    /// byte-identical to the pre-spec behaviour. A three-axis Dryden gust is
    /// added to <see cref="WindVelocityEnu"/>; the noise is seeded, so it is deterministic.
    /// </summary>
    public double TurbulenceIntensity { get; set; }

    /// <summary>
    /// Resets the seeded gust stream (spec 0012 step 7). The multiplayer client calls
    /// this when the server's weather message arrives after the predicted simulator was
    /// created, so its gust stream matches the server's copy from the next step on.
    /// </summary>
    public void SetTurbulenceSeed(ulong seed) =>
        _turbulence = new DrydenTurbulence(seed);

    /// <summary>Grip of the ground under the wheels in this weather; dry by default (spec 0087).</summary>
    public RunwayCondition Runway { get; set; } = RunwayCondition.Dry;

    /// <summary>Cloud water and temperature at the aircraft, set together with the wind. The default grows no ice.</summary>
    public IcingConditions Icing { get; set; }

    /// <summary>False when the session has icing switched off (spec 0087); existing ice then goes at once.</summary>
    public bool IcingEnabled { get; set; } = true;

    /// <summary>Ice on the airframe. Set it only to restore a session or a test.</summary>
    public IceState Ice { get; set; }

    /// <summary>Extra drag as a share of the drag without ice; a measure of how bad the icing is.</summary>
    public double IceDragShare => _iceEffect.DragShare;

    private Vec3 SampleGust(double dt)
    {
        double agl = HeightAboveSurface(State.Position);
        Vec3 relative = State.VelocityEnu - WindVelocityEnu;
        Vec3 axis = new Vec3(WindVelocityEnu.X, WindVelocityEnu.Y, 0.0).NormalizedOrZero();
        if (axis == Vec3.Zero)
            axis = new Vec3(relative.X, relative.Y, 0.0).NormalizedOrZero();
        if (axis == Vec3.Zero)
            axis = Vec3.UnitX;
        Vec3 gust = _turbulence.Step(relative.Length, agl, TurbulenceIntensity, dt);
        return axis * gust.X + Vec3.Cross(Vec3.UnitZ, axis) * gust.Y + Vec3.UnitZ * gust.Z;
    }

    private void StepIcing(double airspeed, double dt)
    {
        if (!IcingEnabled)
        {
            (Ice, _iceEffect) = (default, default);
        }
        else if (Icing.LiquidWaterGm3 > 0.0 || !Ice.None)
        {
            IceState ice = Ice;
            IcingConditions air = Icing;
            IceProtection protection = Definition.IceProtection;
            Ice = IcingModel.Step(in ice, in air, airspeed, Definition.MeanChordM, in protection, dt);
            ice = Ice;
            _iceEffect = IcingModel.Effect(in ice, Definition.MeanChordM, in protection);
        }
        else
        {
            _iceEffect = default;
        }
    }

    // With ice the flow leaves the wing earlier: the usual stall, moved to smaller angles.
    private double IceStallBlend(double alpha) => DeterministicMath.Clamp(
        (DeterministicMath.Abs(alpha) - Definition.AlphaStallRad + _iceEffect.StallShiftRad) / Definition.StallBlendRad,
        0.0, 1.0);

    private void ApplyIceAero(
        double alpha, double elevator, double flaps, double heightOverSpan, double mach, ref double cl, ref double cd)
    {
        double early = IceStallBlend(alpha);
        if (early > 0.0)
        {
            double stalled = alpha + (alpha < 0.0 ? -_iceEffect.StallShiftRad : _iceEffect.StallShiftRad);
            cl = DeterministicMath.Lerp(
                cl, AeroModel.LiftCoefficient(Definition, stalled, elevator, flaps, heightOverSpan, mach), early);
            cd = DeterministicMath.Lerp(
                cd, AeroModel.DragCoefficient(
                    Definition, stalled, elevator, flaps, _gearPosition, 0.0, heightOverSpan, mach), early);
        }

        cl *= 1.0 - _iceEffect.LiftLoss;
        cd *= 1.0 + _iceEffect.DragShare;
    }
}
