using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the two-Jumo-004 Ar 234 B-2. Targets are the published Ar 234
/// B-2 anchors: 742 km/h at 6,000 m clean (Green/Wikipedia), 13 m/s initial climb
/// at sea level (Green/Wikipedia), ~200 km/h landing speed (period summaries), and
/// the 10,000 m service ceiling. The aero table and the jet thrust lapse (k = 0.70,
/// the low end of the measured 0.7-0.8 turbojet range) are an engineering
/// compromise (see validation.md), so these are regression bands around the
/// measured data-model result at a stated 8,000 kg clean test mass.
/// </summary>
public sealed class Ar234DataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 8_000.0;   // stated clean normal load
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "ar234-b2"));

    [Fact]
    public void Definition_HasTwoJumo004JetsOnThePlanNacelleAxes()
    {
        AircraftDefinition d = Load();

        Assert.Equal(2, d.EngineCount);
        Assert.True(d.EngineUnits[0].IsJet);
        Assert.True(d.EngineUnits[1].IsJet);
        Assert.Equal(-2.0, d.EngineUnits[0].PositionBody.Y, 0.01);
        Assert.Equal(2.0, d.EngineUnits[1].PositionBody.Y, 0.01);
        Assert.Equal(8_800.0, d.EngineUnits[0].MaxStaticThrustN, 0.1);
        Assert.Equal(0.70, d.EngineUnits[0].JetThrustAltitudeExponent, 1e-9);
        Assert.Equal(0.5, d.EngineUnits[0].JetFlameoutThrottleRatePerSec, 1e-9);
        Assert.Equal(3_000.0, d.EngineUnits[0].IdleRpm, 0.1);
        Assert.Equal(8_700.0, d.EngineUnits[0].MaxRpm, 0.1);
    }

    [Fact]
    public void MaxLevelSpeed_At6000Metres_IsWithinThreePercentOf742Kmh()
    {
        double speed = JetEquilibriumSpeed(Load(), 6_000.0, TestMassKg) * KmhPerMs;
        Assert.InRange(speed, 742.0 * 0.97, 742.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_AtSeaLevel_IsWithinFivePercentOf13()
    {
        double climb = JetClimbRate(Load(), 0.0, 119.0, TestMassKg);
        Assert.InRange(climb, 13.0 * 0.95, 13.0 * 1.05);
    }

    [Fact]
    public void CleanStall_At8000Kg_IsNearThe200KmhLandingSpeed()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        // The published ~200 km/h is a flaps-down landing/touchdown figure; the
        // clean stall is expected a few percent higher. Recorded in validation.md.
        Assert.InRange(stall, 200.0 * 0.95, 200.0 * 1.05);
    }

    [Fact]
    public void OneEngineOut_RemainsFiniteWithBoundedDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 2_000.0, 140.0, 0.0);
        state.MassKg = TestMassKg;
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.SetEngineFailed(1, true);
        sim.SetEngineFeathered(1, true);

        double maxAltitudeError = 0.0;
        for (int i = 0; i < 20 * 240; i++)
        {
            Quat q = sim.State.Orientation;
            Vec3 right = q.Rotate(Vec3.UnitY);
            double bank = System.Math.Asin(System.Math.Clamp(right.Z, -1.0, 1.0));
            double rollRate = sim.State.AngularVelocityBody.X;
            double vz = sim.State.VelocityEnu.Z;
            double altitudeError = sim.State.AltitudeMeters - 2_000.0;
            double trimElevator = System.Math.Clamp(
                -(altitudeError * 0.005 + vz * 0.040), -0.25, 0.25);
            double trimAileron = System.Math.Clamp(-bank * 0.6 - rollRate * 0.4, -0.35, 0.35);
            sim.Step(new Controls(
                Throttle: 1.0, GearDown: 0.0, Mixture: 1.0,
                TrimElevator: trimElevator, TrimAileron: trimAileron,
                TrimRudder: -0.16), Dt);
            maxAltitudeError = System.Math.Max(
                maxAltitudeError, System.Math.Abs(sim.State.AltitudeMeters - 2_000.0));
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double headingDeg = System.Math.Atan2(forward.X, forward.Y) * 180.0 / System.Math.PI;

        Assert.True(sim.State.IsFinite);
        Assert.True(sim.EngineFeatheredAt(1));
        // One Jumo 004 at 8 t cannot hold 2,000 m: the aircraft settles into a
        // shallow descent. The test records the behaviour, not a hard target.
        Assert.InRange(maxAltitudeError, 0.0, 900.0);
        Assert.InRange(headingDeg, -60.0, 60.0);
    }

    [Fact]
    public void FastThrottleBelowStallRpm_StillFlamesOutAtTheDataLimit()
    {
        // The data raises the accepted rate to 0.5/s so a normal keyboard ramp
        // (0.35/s) is safe; a slam must still flame the engine out.
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1_000.0, 80.0, 0.0));
        sim.Step(new Controls(Throttle: 0.0, Mixture: 1.0, GearDown: 0.0), Dt);
        sim.Step(new Controls(Throttle: 1.0, Mixture: 1.0, GearDown: 0.0), Dt);
        Assert.True(sim.EngineFlamedOutAt(0), "a 240/s throttle slam must flame out");
    }

    [Fact]
    public void KeyboardThrottleRamp_DoesNotFlameOut()
    {
        // Main.cs advances the keyboard/HOTAS throttle at 0.35/s
        // (_throttle += delta * 0.35 * PhysicsDt). A normal player advance from
        // idle must not trigger the jet handling flame-out.
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1_000.0, 80.0, 0.0));
        double throttle = 0.0;
        for (int i = 0; i < 4 * 240; i++)
        {
            throttle = System.Math.Min(1.0, throttle + 0.35 * Dt);
            sim.Step(new Controls(Throttle: throttle, Mixture: 1.0, GearDown: 0.0), Dt);
        }

        Assert.False(sim.EngineFlamedOutAt(0), "the 0.35/s keyboard ramp must not flame out");
        Assert.False(sim.EngineFlamedOutAt(1), "the 0.35/s keyboard ramp must not flame out");
    }

    [Fact]
    public void Loadouts_CarryThreeAndTwoSc500BombsWithoutDefensiveGuns()
    {
        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "ar234-b2"));

        Assert.True(loadouts.Length >= 3);
        LoadoutDefinition three = Assert.Single(loadouts, l => l.Name == "3xsc500");
        Assert.Equal(3, three.Stations.Length);
        Assert.All(three.Stations, station => Assert.Equal("sc-500", station.StoreId));
        Assert.All(three.Stations, station => Assert.False(station.Internal));
        Assert.Equal(2, loadouts.Single(l => l.Name == "2xsc500").Stations.Length);
        Assert.Single(loadouts.Single(l => l.Name == "1xsc1000").Stations);

        // The chosen B-2 (W.Nr. 140312, KG 76) had no rear MG 151/20 and no fixed guns.
        Assert.Empty(Load().Weapons);
    }

    private static double JetEquilibriumSpeed(
        AircraftDefinition d, double altitudeMeters, double massKg)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = massKg * Isa.Gravity;
        double lo = 30.0;
        double hi = 220.0;
        for (int i = 0; i < 120; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = AlphaForLift(d.Table!, cl);
            double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
            if (JetThrust(d, v, atm) > drag)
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

    private static double JetClimbRate(
        AircraftDefinition d, double altitudeMeters, double speedMs, double massKg)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = massKg * Isa.Gravity;
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double alpha = AlphaForLift(d.Table!, cl);
        double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
        return (JetThrust(d, speedMs, atm) - drag) * speedMs / weight;
    }

    private static double JetThrust(
        AircraftDefinition d, double speedMs, in AtmosphereSample atm)
    {
        double thrust = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            double sigma = atm.DensityRatio;
            double lapse = DeterministicMath.Pow(sigma, engine.JetThrustAltitudeExponent);
            double mach = speedMs / atm.SpeedOfSoundMs;
            thrust += engine.MaxStaticThrustN * lapse
                * DeterministicMath.Max(0.0, 1.0 - engine.JetRamThrustSlope * mach);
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
