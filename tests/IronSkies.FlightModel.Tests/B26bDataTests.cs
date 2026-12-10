using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the two-engine B-26B. Targets are the published B-26B
/// anchors (B-26B standard characteristics): 282 mph at 15,000 ft at 37,000 lb,
/// 1,200 ft/min initial climb, 114 mph landing speed. The aero table and the
/// power curve are an engineering compromise (see validation.md), so these are
/// regression bands around the measured data-model result.
/// </summary>
public sealed class B26bDataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 16_783.0;   // 37,000 lb
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "b26b"));

    [Fact]
    public void Definition_HasTwoR2800EnginesOnThePlanNacelleAxes()
    {
        AircraftDefinition d = Load();

        Assert.Equal(2, d.EngineCount);
        Assert.Equal("left", d.EngineUnits[0].Id);
        Assert.Equal("right", d.EngineUnits[1].Id);
        Assert.Equal(-3.55, d.EngineUnits[0].PositionBody.Y, 0.01);
        Assert.Equal(3.55, d.EngineUnits[1].PositionBody.Y, 0.01);
        Assert.Equal(2.65, d.EngineUnits[0].PositionBody.X, 0.01);
        Assert.Equal(4.11, d.EngineUnits[0].PropellerDiameterM, 0.01);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[1].Rotation);
    }

    [Fact]
    public void MaxLevelSpeed_At4572Metres_IsWithinThreePercentOf454Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4572.0) * KmhPerMs;
        Assert.InRange(speed, 454.0 * 0.97, 454.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_At75MetresPerSecond_IsWithinFivePercentOf6Point1()
    {
        double climb = ClimbRate(Load(), 0.0, 75.0);
        Assert.InRange(climb, 6.10 * 0.95, 6.10 * 1.05);
    }

    [Fact]
    public void CleanStall_At37000Lb_IsWithinFivePercentOf183Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 183.5 * 0.95, 183.5 * 1.05);
    }

    [Fact]
    public void OneEngineOut_RemainsFiniteWithBoundedDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 1500.0, 95.0, 0.0);
        state.MassKg = 14_500.0;
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.SetEngineFailed(1, true);
        sim.SetEngineFeathered(1, true);

        double trimElevator;
        double trimAileron;
        const double rudderTrim = -0.5;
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
        // One R-2800 at 14.5 t is not enough to hold 1,500 m: the aircraft
        // settles into a shallow descent. The test records the behaviour.
        Assert.InRange(maxAltitudeError, 0.0, 260.0);
        // Re-recorded for ADR-0018 (inertial translational integration): -12.1 deg in 20 s.
        Assert.InRange(headingDeg, -15.0, 15.0);
    }

    [Fact]
    public void PackageGuns_AreFourFixedForwardFifties()
    {
        AircraftDefinition d = Load();
        Assert.Equal(4, d.Weapons.Count());
        Assert.All(d.Weapons, weapon =>
        {
            Assert.StartsWith(".50", weapon.Name);
            Assert.Equal(200, weapon.Ammo);
            Assert.Equal(870.0, weapon.MuzzleVelocityMs, 1.0);
        });
        Assert.All(d.Weapons, weapon => Assert.True(weapon.MuzzleOffsetBody.X > 0.0));
        Assert.Equal(2, d.Weapons.Count(w => w.MuzzleOffsetBody.Y < 0.0));
        Assert.Equal(2, d.Weapons.Count(w => w.MuzzleOffsetBody.Y > 0.0));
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
