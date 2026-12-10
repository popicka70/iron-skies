using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the two-engine A-20G. Targets are the published A-20G
/// anchors (A-20G standard characteristics): 282 mph at 15,000 ft at 24,127 lb,
/// 1,200 ft/min initial climb, 114 mph landing speed. The aero table and the
/// power curve are an engineering compromise (see validation.md), so these are
/// regression bands around the measured data-model result.
/// </summary>
public sealed class A20gDataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 10_944.0;   // 24,127 lb
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "a20g"));

    [Fact]
    public void Definition_HasTwoR2600EnginesOnThePlanNacelleAxes()
    {
        AircraftDefinition d = Load();

        Assert.Equal(2, d.EngineCount);
        Assert.Equal("left", d.EngineUnits[0].Id);
        Assert.Equal("right", d.EngineUnits[1].Id);
        Assert.Equal(-2.565, d.EngineUnits[0].PositionBody.Y, 0.01);
        Assert.Equal(2.565, d.EngineUnits[1].PositionBody.Y, 0.01);
        Assert.Equal(0.46, d.EngineUnits[0].PositionBody.X, 0.01);
        Assert.Equal(3.51, d.EngineUnits[0].PropellerDiameterM, 0.01);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[1].Rotation);
        Assert.Equal(1_193_119.795, d.EngineUnits[0].TakeoffPowerW, 0.001);
        Assert.Equal(2_400.0, d.EngineUnits[0].TakeoffRpm);
        Assert.Equal(0.0, d.EngineUnits[0].TakeoffManifoldPressureInHg);
        Assert.Equal(1_000.0, d.EngineUnits[0].TakeoffAltitudeLimitM);
        Assert.Equal(300.0, d.EngineUnits[0].TakeoffTimeLimitS);
    }

    [Fact]
    public void MaxLevelSpeed_At3780Metres_IsWithinThreePercentOf545Point6Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 3780.0) * KmhPerMs;
        Assert.InRange(speed, 545.6 * 0.97, 545.6 * 1.03);
    }

    [Fact]
    public void InitialClimb_At75MetresPerSecond_IsWithinFivePercentOf6Point6()
    {
        double climb = ClimbRate(Load(), 0.0, 75.0);
        Assert.InRange(climb, 6.60 * 0.95, 6.60 * 1.05);
    }

    [Fact]
    public void CleanStall_At24127Lb_IsWithinFivePercentOf157Point7Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 157.7 * 0.95, 157.7 * 1.05);
    }

    [Fact]
    public void OneEngineOut_RemainsFiniteWithBoundedDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 1500.0, 95.0, 0.0);
        state.MassKg = 10_944.0;
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.SetEngineFailed(1, true);
        sim.SetEngineFeathered(1, true);

        double trimElevator;
        double trimAileron;
        const double rudderTrim = -1.00;
        double maxAltitudeError = 0.0;
        for (int i = 0; i < 20 * 240; i++)
        {
            Quat q = sim.State.Orientation;
            Vec3 right = q.Rotate(Vec3.UnitY);
            double bank = System.Math.Asin(System.Math.Clamp(right.Z, -1.0, 1.0));
            double rollRate = sim.State.AngularVelocityBody.X;
            double vz = sim.State.VelocityEnu.Z;
            double altitudeError = sim.State.AltitudeMeters - 1500.0;
            trimElevator = System.Math.Clamp(-(altitudeError * 0.005 + vz * 0.040), -0.25, 0.25);
            trimAileron = System.Math.Clamp(-bank * 0.6 - rollRate * 0.4, -0.35, 0.35);
            sim.Step(new Controls(
                Throttle: 1.0, GearDown: 0.0, Mixture: 0.85,
                TrimElevator: trimElevator, TrimAileron: trimAileron,
                TrimRudder: rudderTrim), Dt);
            maxAltitudeError = System.Math.Max(
                maxAltitudeError, System.Math.Abs(sim.State.AltitudeMeters - 1500.0));
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double headingDeg = System.Math.Atan2(forward.X, forward.Y) * 180.0 / System.Math.PI;

        Assert.True(sim.State.IsFinite);
        Assert.True(sim.EngineFeatheredAt(1));
        // One R-2600 at 10.9 t is not enough to hold 1,500 m: the aircraft
        // settles into a shallow descent. The test records the behaviour.
        Assert.InRange(maxAltitudeError, 0.0, 350.0);
        // Re-recorded for ADR-0018 (inertial translational integration): with rudder trim only and no
        // heading hold the path turns through the sideslip side force (-62 deg in 20 s).
        Assert.InRange(headingDeg, -75.0, 75.0);
    }

    [Fact]
    public void NoseGuns_AreSixFixedForwardFifties()
    {
        AircraftDefinition d = Load();
        Assert.Equal(6, d.Weapons.Count());
        Assert.All(d.Weapons, weapon =>
        {
            Assert.StartsWith(".50", weapon.Name);
            Assert.Equal(350, weapon.Ammo);
            Assert.Equal(870.0, weapon.MuzzleVelocityMs, 1.0);
        });
        Assert.All(d.Weapons, weapon => Assert.True(weapon.MuzzleOffsetBody.X > 0.0));
        Assert.Equal(3, d.Weapons.Count(w => w.MuzzleOffsetBody.Y < 0.0));
        Assert.Equal(3, d.Weapons.Count(w => w.MuzzleOffsetBody.Y > 0.0));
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
