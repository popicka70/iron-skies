using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the two-engine B-25J. Targets are the published B-25J
/// anchors: 272 mph (438 km/h) at 13,000 ft (3,960 m) at 33,510 lb,
/// 1,110 ft/min (5.64 m/s) initial climb, 104 mph clean stall at 23,000 lb
/// (scaling to 124.6 mph at 33,510 lb). The aero table and the power curve are
/// an engineering compromise (see validation.md), so these are regression bands
/// around the measured data-model result.
/// </summary>
public sealed class B25jDataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 15_200.0;   // 33,510 lb
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "b25j"));

    [Fact]
    public void Definition_HasTwoR2600EnginesOnThePlanNacelleAxes()
    {
        AircraftDefinition d = Load();

        Assert.Equal(2, d.EngineCount);
        Assert.Equal("left", d.EngineUnits[0].Id);
        Assert.Equal("right", d.EngineUnits[1].Id);
        Assert.Equal(-2.85, d.EngineUnits[0].PositionBody.Y, 0.01);
        Assert.Equal(2.85, d.EngineUnits[1].PositionBody.Y, 0.01);
        Assert.Equal(1.99, d.EngineUnits[0].PositionBody.X, 0.01);
        Assert.Equal(3.84, d.EngineUnits[0].PropellerDiameterM, 0.01);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[1].Rotation);
    }

    [Fact]
    public void MaxLevelSpeed_At3960Metres_IsWithinThreePercentOf438Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 3960.0) * KmhPerMs;
        Assert.InRange(speed, 438.0 * 0.97, 438.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_At88MetresPerSecond_IsWithinFivePercentOf5Point64()
    {
        double climb = ClimbRate(Load(), 0.0, 88.0);
        Assert.InRange(climb, 5.64 * 0.95, 5.64 * 1.05);
    }

    [Fact]
    public void CleanStall_At33510Lb_IsWithinFivePercentOf200Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 200.5 * 0.95, 200.5 * 1.05);
    }

    [Fact]
    public void OneEngineOut_RemainsFiniteWithBoundedDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 1500.0, 95.0, 0.0);
        state.MassKg = 13_500.0;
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
        // One R-2600 at 13.5 t: the aircraft settles into a shallow descent,
        // not a single-engine ceiling. The test records the behaviour.
        Assert.InRange(maxAltitudeError, 0.0, 400.0);
        Assert.InRange(headingDeg, -15.0, 15.0);
    }

    [Fact]
    public void PilotGuns_AreFourPackageGunsAndOneFixedNoseGun()
    {
        AircraftDefinition d = Load();
        Assert.Equal(5, d.Weapons.Count());
        Assert.All(d.Weapons, weapon =>
        {
            Assert.StartsWith(".50", weapon.Name);
            Assert.Equal(300, weapon.Ammo);
            Assert.Equal(870.0, weapon.MuzzleVelocityMs, 1.0);
        });
        Assert.All(d.Weapons, weapon => Assert.True(weapon.MuzzleOffsetBody.X > 0.0));
        Assert.Equal(2, d.Weapons.Count(w => w.MuzzleOffsetBody.Y < 0.0));
        Assert.Equal(2, d.Weapons.Count(w => w.MuzzleOffsetBody.Y > 0.0));
        Assert.Equal(1, d.Weapons.Count(w => System.Math.Abs(w.MuzzleOffsetBody.Y) < 0.01));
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
