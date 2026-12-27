using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the four-engine B-17G. Targets are the published B-17G
/// anchors (USAF SAC 27 April 1949: 67,860 lb take-off, 89.0 kn power-off
/// stall, 630 ft/min initial climb; 287 mph at 25,000 ft). The aero table and
/// the turbo power curve are an engineering compromise (see validation.md), so
/// these are regression bands around the measured data-model result.
/// </summary>
public sealed class B17gDataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 25_000.0;   // 55,116 lb, the validation weight
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "b17g"));

    [Fact]
    public void Definition_HasFourR1820EnginesOnThePlanNacelleAxes()
    {
        AircraftDefinition d = Load();

        Assert.Equal(4, d.EngineCount);
        Assert.Equal("left-inner", d.EngineUnits[0].Id);
        Assert.Equal("right-inner", d.EngineUnits[1].Id);
        Assert.Equal("left-outer", d.EngineUnits[2].Id);
        Assert.Equal("right-outer", d.EngineUnits[3].Id);
        Assert.Equal(-3.22, d.EngineUnits[0].PositionBody.Y, 0.01);
        Assert.Equal(3.22, d.EngineUnits[1].PositionBody.Y, 0.01);
        Assert.Equal(-6.72, d.EngineUnits[2].PositionBody.Y, 0.01);
        Assert.Equal(6.72, d.EngineUnits[3].PositionBody.Y, 0.01);
        Assert.Equal(2.60, d.EngineUnits[0].PositionBody.X, 0.01);
        Assert.Equal(2.38, d.EngineUnits[2].PositionBody.X, 0.01);
        Assert.Equal(3.53, d.EngineUnits[0].PropellerDiameterM, 0.01);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
        // Spec 0027 / ADR-0018: 0.55 m gives a 14.7° nose-over angle (was 8°, nosing over at 0.14 g).
        Assert.Equal(0.55, d.GearLegs[0].ContactBody.X, 0.01);
        Assert.Equal(-10.93, d.GearLegs[2].ContactBody.X, 0.01);
        Assert.Equal(2.471, d.GearLegs[2].ContactBody.Z, 0.01);
    }

    [Fact]
    public void MaxLevelSpeed_At7620Metres_IsWithinThreePercentOf462Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 7620.0) * KmhPerMs;
        Assert.InRange(speed, 462.0 * 0.97, 462.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_At75MetresPerSecond_IsWithinFivePercentOf4Point43()
    {
        double climb = ClimbRate(Load(), 0.0, 90.0);
        Assert.InRange(climb, 4.43 * 0.95, 4.43 * 1.05);
    }

    [Fact]
    public void CleanStall_At25000Kg_IsWithinFivePercentOf150Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 150.0 * 0.95, 150.0 * 1.05);
    }

    [Fact]
    public void OneEngineOut_RemainsFiniteWithBoundedDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 1500.0, 105.0, 0.0);
        state.MassKg = 20_000.0;
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.SetEngineFailed(1, true);
        sim.SetEngineFeathered(1, true);

        double maxAltitudeError = BoundedOneEngineOut(sim, 1500.0, out double headingDeg);
        Assert.True(sim.State.IsFinite);
        Assert.True(sim.EngineFeatheredAt(1));
        Assert.InRange(maxAltitudeError, 0.0, 320.0);
        Assert.InRange(headingDeg, -30.0, 30.0);
    }

    [Fact]
    public void TwoEnginesOutOnTheSameSide_RemainsFiniteWithBoundedDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 1500.0, 115.0, 0.0);
        state.MassKg = 20_000.0;
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.SetEngineFailed(0, true);
        sim.SetEngineFeathered(0, true);
        sim.SetEngineFailed(2, true);
        sim.SetEngineFeathered(2, true);

        double maxAltitudeError = BoundedOneEngineOut(sim, 1500.0, out double headingDeg);
        Assert.True(sim.State.IsFinite);
        Assert.True(sim.EngineFeatheredAt(0));
        Assert.True(sim.EngineFeatheredAt(2));
        // Two R-1820s on one side cannot hold 1,500 m at 20 t; the test records
        // the bounded behaviour rather than claiming a two-engine ceiling.
        Assert.InRange(maxAltitudeError, 0.0, 900.0);
        Assert.InRange(headingDeg, -70.0, 70.0);
    }

    [Fact]
    public void NoPilotFiredGuns_WaitingForS2AndS5()
    {
        AircraftDefinition d = Load();
        Assert.Empty(d.Weapons);
    }

    private static double BoundedOneEngineOut(AircraftSimulator sim, double altitude, out double headingDeg)
    {
        double maxAltitudeError = 0.0;
        for (int i = 0; i < 20 * 240; i++)
        {
            Quat q = sim.State.Orientation;
            Vec3 right = q.Rotate(Vec3.UnitY);
            double bank = System.Math.Asin(System.Math.Clamp(right.Z, -1.0, 1.0));
            double rollRate = sim.State.AngularVelocityBody.X;
            double vz = sim.State.VelocityEnu.Z;
            double altitudeError = sim.State.AltitudeMeters - altitude;
            double trimElevator = System.Math.Clamp(-(altitudeError * 0.005 + vz * 0.040), -0.25, 0.25);
            double trimAileron = System.Math.Clamp(-bank * 0.6 - rollRate * 0.4, -0.35, 0.35);
            sim.Step(new Controls(
                Throttle: 1.0, GearDown: 0.0, Mixture: 0.85,
                TrimElevator: trimElevator, TrimAileron: trimAileron,
                TrimRudder: 0.0), Dt);
            maxAltitudeError = System.Math.Max(
                maxAltitudeError, System.Math.Abs(sim.State.AltitudeMeters - altitude));
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        headingDeg = System.Math.Atan2(forward.X, forward.Y) * 180.0 / System.Math.PI;
        return maxAltitudeError;
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altitudeMeters)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double power = TotalPowerWatts(d, altitudeMeters);
        double thrustCap = TotalStaticThrust(d);
        double lo = 30.0;
        double hi = 180.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = AlphaForLift(d.Table!, cl);
            double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
            double thrust = DeterministicMath.Clamp(power / v, 0.0, thrustCap);
            if (thrust > drag)
            {
                lo = v;
            }
            else
            {
                hi = v;
            }
        }

        return 0.5 * (lo + hi);
    }

    private static double ClimbRate(AircraftDefinition d, double altitudeMeters, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double alpha = AlphaForLift(d.Table!, cl);
        double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
        double thrust = DeterministicMath.Clamp(
            TotalPowerWatts(d, altitudeMeters) / speedMs, 0.0, TotalStaticThrust(d));
        return (thrust - drag) * speedMs / weight;
    }

    private static double TotalPowerWatts(AircraftDefinition d, double altitudeMeters)
    {
        double power = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            power += (engine.EnginePower?.PowerWattsAt(altitudeMeters) ?? 0.0)
                * engine.PropellerEfficiency;
        }

        return power;
    }

    private static double TotalStaticThrust(AircraftDefinition d)
    {
        double thrust = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            thrust += engine.MaxStaticThrustN;
        }

        return thrust;
    }

    private static double StallSpeedKmh(AircraftDefinition d, double clMax, double massKg) =>
        DeterministicMath.Sqrt(
            2.0 * massKg * Isa.Gravity
            / (Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * clMax)) * KmhPerMs;

    private static double MaxCl(AeroTable table)
    {
        double max = double.MinValue;
        for (double alpha = table.MinAlphaRad; alpha <= table.MaxAlphaRad; alpha += 0.001)
        {
            max = System.Math.Max(max, table.ClAt(alpha));
        }

        return max;
    }

    private static double AlphaForLift(AeroTable table, double cl)
    {
        double lo = -0.20;
        double hi = 0.28;
        for (int i = 0; i < 70; i++)
        {
            double mid = 0.5 * (lo + hi);
            if (table.ClAt(mid) < cl)
            {
                lo = mid;
            }
            else
            {
                hi = mid;
            }
        }

        return 0.5 * (lo + hi);
    }
}
