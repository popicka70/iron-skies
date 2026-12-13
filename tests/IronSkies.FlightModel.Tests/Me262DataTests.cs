using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the two-Jumo-004 Me 262 A-1a. Targets are the published
/// anchors: 830 km/h at sea level and 870 km/h at 6,000 m (Deutsches Museum
/// 500071 record / Messerschmitt data), 20 m/s initial climb, 11,450 m service
/// ceiling, and the ~200 km/h clean-stall band. The two-parameter jet lapse
/// (k = 0.375, curvature 0.75; effective ~0.72 near 6 km and ~0.97 at the
/// ceiling) and the aero table are an engineering fit (see validation.md), so
/// these are regression bands around the measured data-model result at the
/// stated 6,473 kg normal loaded mass.
/// </summary>
public sealed class Me262DataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 6_473.0;   // normal loaded
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "me262-a1a"));

    [Fact]
    public void Definition_HasTwoJumo004JetsOnTheNacelleAxes()
    {
        AircraftDefinition d = Load();

        Assert.Equal("me262-a1a", d.Id);
        Assert.Equal(2, d.EngineCount);
        Assert.True(d.EngineUnits[0].IsJet);
        Assert.True(d.EngineUnits[1].IsJet);
        Assert.Equal(-2.0, d.EngineUnits[0].PositionBody.Y, 0.01);
        Assert.Equal(2.0, d.EngineUnits[1].PositionBody.Y, 0.01);
        Assert.Equal(8_800.0, d.EngineUnits[0].MaxStaticThrustN, 0.1);
        Assert.Equal(0.375, d.EngineUnits[0].JetThrustAltitudeExponent, 1e-9);
        Assert.Equal(0.75, d.EngineUnits[0].JetThrustAltitudeCurvature, 1e-9);
        Assert.Equal(0.444, d.EngineUnits[0].JetRamThrustSlope, 1e-9);
        Assert.Equal(0.5, d.EngineUnits[0].JetFlameoutThrottleRatePerSec, 1e-9);
        Assert.Equal(3_000.0, d.EngineUnits[0].IdleRpm, 0.1);
        Assert.Equal(8_700.0, d.EngineUnits[0].MaxRpm, 0.1);
        Assert.Equal(12.60, d.WingSpanM, 0.01);
        Assert.Equal(21.7, d.WingAreaM2, 0.01);
        Assert.Equal(6_473.0, d.EmptyMassKg + d.FuelMassKg, 0.1);
    }

    [Fact]
    public void Takeoff_WithNarrowMainTrack_LiftsOffInWendelsSpeedBand()
    {
        AircraftDefinition d = Load();
        GearLeg[] mains = d.GearLegs.Where(leg => leg.Braked).ToArray();
        Assert.Equal(2, mains.Length);
        Assert.Equal(2.32, mains[1].ContactBody.Y - mains[0].ContactBody.Y, 3);

        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0), FlatGround.Instance);
        var pilot = new TakeoffPilot(d);
        int airborneTicks = 0;
        double liftOffKmh = 0;
        for (int tick = 0; tick < 45 * 240; tick++)
        {
            sim.Step(pilot.Compute(sim.State, sim.Telemetry, Dt), Dt);
            if (sim.Telemetry.OnGround || sim.Telemetry.SpeedMs < pilot.RotateSpeedMs)
            {
                airborneTicks = 0;
                continue;
            }

            if (airborneTicks++ == 0)
            {
                liftOffKmh = sim.Telemetry.SpeedMs * KmhPerMs;
            }

            if (airborneTicks == 240)
            {
                Assert.InRange(liftOffKmh, 190, 200);
                return;
            }
        }

        Assert.Fail("The Me 262 did not sustain flight for one second after rotation.");
    }

    [Fact]
    public void Weapons_AreFourMK108WithTheDocumentedRoundsPerGun()
    {
        AircraftDefinition d = Load();
        Assert.Equal(4, d.Weapons.Length);
        Assert.All(d.Weapons, w => Assert.StartsWith("MK 108", w.Name));
        Assert.Equal(100, d.Weapons[0].Ammo);
        Assert.Equal(100, d.Weapons[1].Ammo);
        Assert.Equal(80, d.Weapons[2].Ammo);
        Assert.Equal(80, d.Weapons[3].Ammo);
        Assert.All(d.Weapons, w => Assert.Equal(540.0, w.MuzzleVelocityMs, 0.1));
        Assert.All(d.Weapons, w => Assert.Equal(24.0, w.Damage, 0.1));
    }

    [Fact]
    public void Loadout_CarriesTheChosenAirframesTwentyFourR4mRockets()
    {
        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "me262-a1a"));

        LoadoutDefinition rockets = Assert.Single(loadouts, l => l.Name == "24xr4m");
        Assert.Equal(24, rockets.Stations.Length);
        Assert.All(rockets.Stations, station => Assert.Equal("r4m-orkan", station.StoreId));
        Assert.All(rockets.Stations, station => Assert.False(station.Internal));
        Assert.Contains(loadouts, l => l.Name == "2xsc250");
    }

    [Fact]
    public void MaxLevelSpeed_At6000Metres_IsWithinThreePercentOf870Kmh()
    {
        double speed = JetEquilibriumSpeed(Load(), 6_000.0, TestMassKg) * KmhPerMs;
        Assert.InRange(speed, 870.0 * 0.97, 870.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf830Kmh()
    {
        double speed = JetEquilibriumSpeed(Load(), 0.0, TestMassKg) * KmhPerMs;
        Assert.InRange(speed, 830.0 * 0.97, 830.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_AtSeaLevel_IsWithinFivePercentOf20()
    {
        double climb = JetClimbRate(Load(), 0.0, 140.0, TestMassKg);
        Assert.InRange(climb, 20.0 * 0.95, 20.0 * 1.05);
    }

    [Fact]
    public void ServiceCeiling_IsWithinFivePercentOf11450Metres()
    {
        double ceiling = ServiceCeiling(Load(), TestMassKg);
        Assert.InRange(ceiling, 11_450.0 * 0.95, 11_450.0 * 1.05);
    }

    [Fact]
    public void CleanStall_At6473Kg_IsWithinFivePercentOf200Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        // The published ~175 km/h is the flaps-down landing speed; the clean
        // stall is a few percent higher, which is what the model gives.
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
                TrimRudder: -0.12), Dt);
            maxAltitudeError = System.Math.Max(
                maxAltitudeError, System.Math.Abs(sim.State.AltitudeMeters - 2_000.0));
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double headingDeg = System.Math.Atan2(forward.X, forward.Y) * 180.0 / System.Math.PI;

        Assert.True(sim.State.IsFinite);
        Assert.True(sim.EngineFeatheredAt(1));
        // One Jumo 004 at 6.5 t cannot hold 2,000 m: the aircraft settles into
        // a shallow descent. Bounded behaviour is the test, not a hard target.
        Assert.InRange(maxAltitudeError, 0.0, 1_200.0);
        Assert.InRange(headingDeg, -90.0, 90.0);
    }

    [Fact]
    public void FastThrottleBelowStallRpm_StillFlamesOutAtTheDataLimit()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1_000.0, 80.0, 0.0));
        sim.Step(new Controls(Throttle: 0.0, Mixture: 1.0, GearDown: 0.0), Dt);
        sim.Step(new Controls(Throttle: 1.0, Mixture: 1.0, GearDown: 0.0), Dt);
        Assert.True(sim.EngineFlamedOutAt(0), "a 240/s throttle slam must flame out");
    }

    [Fact]
    public void KeyboardThrottleRamp_DoesNotFlameOut()
    {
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

    private static double JetEquilibriumSpeed(
        AircraftDefinition d, double altitudeMeters, double massKg)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = massKg * Isa.Gravity;
        double lo = 30.0;
        double hi = 300.0;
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

    private static double ServiceCeiling(AircraftDefinition d, double massKg)
    {
        double lo = 2_000.0;
        double hi = 14_000.0;
        for (int i = 0; i < 50; i++)
        {
            double mid = 0.5 * (lo + hi);
            double best = 0.0;
            AtmosphereSample atm = Isa.Sample(mid);
            for (double v = 80.0; v <= 240.0; v += 4.0)
            {
                double weight = massKg * Isa.Gravity;
                double qbar = 0.5 * atm.DensityKgM3 * v * v;
                double cl = weight / (qbar * d.WingAreaM2);
                if (cl > MaxCl(d.Table!))
                {
                    continue;
                }

                double alpha = AlphaForLift(d.Table!, cl);
                double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
                double climb = (JetThrust(d, v, atm) - drag) * v / weight;
                if (climb > best)
                {
                    best = climb;
                }
            }

            if (best > 0.5)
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

    private static double JetThrust(
        AircraftDefinition d, double speedMs, in AtmosphereSample atm)
    {
        double thrust = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            double sigma = atm.DensityRatio;
            double exponent = engine.JetThrustAltitudeExponent
                + engine.JetThrustAltitudeCurvature * (1.0 - sigma);
            double lapse = DeterministicMath.Pow(sigma, exponent);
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
