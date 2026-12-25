using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data and multi-engine flight-envelope verification for the Tupolev Tu-2S
/// (2× Shvetsov ASh-82FN 14-cylinder twin-row radial engines, internal clamshell
/// bomb bay, 2× wing-root 20 mm ShVAK cannons, and 3× 12.7 mm UBT defensive stations).
/// </summary>
public sealed class Tu2DataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 10_538.0;
    private const double KmhPerMs = 3.6;
    private readonly ITestOutputHelper _output;

    public Tu2DataTests(ITestOutputHelper output) => _output = output;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "tu2");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_HasTwoShvetsovAsh82FnEnginesOnMeasuredNacelleAxes()
    {
        AircraftDefinition d = Load();

        Assert.Equal("tu2", d.Id);
        Assert.Equal("Tupolev Tu-2S", d.DisplayName);
        Assert.Equal(2, d.EngineCount);
        Assert.Equal("left", d.EngineUnits[0].Id);
        Assert.Equal("right", d.EngineUnits[1].Id);
        Assert.Equal(-2.615, d.EngineUnits[0].PositionBody.Y, 0.02);
        Assert.Equal(2.615, d.EngineUnits[1].PositionBody.Y, 0.02);
        Assert.Equal(3.005, d.EngineUnits[0].PositionBody.X, 0.02);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[1].Rotation);
        Assert.Equal(18.86, d.WingSpanM, 0.05);
        Assert.Equal(48.52, d.WingAreaM2, 0.10);
        Assert.Equal(7601.0, d.EmptyMassKg, 1.0);
        Assert.Equal(1937.0, d.FuelMassKg, 1.0);
        Assert.Equal(10538.0, d.MassKg, 1.0);
        Assert.Equal(2, d.Weapons.Length);
        Assert.All(d.Weapons, w =>
        {
            Assert.Equal("vvs-shvak", w.BeltId);
            Assert.Equal(200, w.Ammo);
        });
    }

    [Fact]
    public void Tu2_HasHistoricalBombBayLoadoutsGunnersAndCrewManifest()
    {
        string dir = Dir();

        BombingSpec? spec = BombingSpecLoader.LoadFromDirectory(dir);
        Assert.NotNull(spec);
        Assert.NotNull(spec!.BombBay);
        Assert.True(spec.BombBay!.HasBay);
        Assert.Equal(BombBayStyle.Clamshell, spec.BombBay.Style);

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(dir);
        Assert.Contains(loadouts, l => l.Name == "4x-fab250sv");
        Assert.Contains(loadouts, l => l.Name == "2x-fab500sv");
        Assert.Contains(loadouts, l => l.Name == "4x-fab500sv");

        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(dir);
        Assert.Equal(3, mounts.Length);
        Assert.Contains(mounts, m => m.Name == "dorsal_fwd" && m.Gun.BeltId == "vvs-ub-127" && m.Gun.Ammo == 250);
        Assert.Contains(mounts, m => m.Name == "dorsal_aft" && m.Gun.BeltId == "vvs-ub-127" && m.Gun.Ammo == 250);
        Assert.Contains(mounts, m => m.Name == "ventral" && m.Gun.BeltId == "vvs-ub-127" && m.Gun.Ammo == 250);

        CrewManifest manifest = CrewManifest.LoadFromDirectory(dir, "tu2", spec, mounts);
        Assert.Equal(4, manifest.StationCount);
        Assert.Equal(3, manifest.GunnerStationCount);
        Assert.False(manifest.HasNonPilotBombardier);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf482Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        _output.WriteLine($"Tu-2S SL Vmax = {speed:F2} km/h (target 482 km/h, err {(speed - 482.0) / 482.0 * 100.0:+0.00;-0.00}%)");
        Assert.InRange(speed, 482.0 * 0.97, 482.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At5400Metres_IsWithinThreePercentOf548Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 5400.0) * KmhPerMs;
        _output.WriteLine($"Tu-2S 5400m Vmax = {speed:F2} km/h (target 548 km/h, err {(speed - 548.0) / 548.0 * 100.0:+0.00;-0.00}%)");
        Assert.InRange(speed, 548.0 * 0.97, 548.0 * 1.03);
    }

    [Fact]
    public void ClimbRate_Nominal_IsWithinFivePercentOf8_2Ms()
    {
        // Tupolev Tu-2S (2× ASh-82FN, 10,538 kg normal loaded): published initial/mean climb ~8.2 m/s
        // (time to 5,000 m ~9.5-10.2 min) at nominal combat climb rating with cowl flaps open.
        AircraftDefinition d = Load();
        double slNominal = ClimbRate(d, 0.0, 82.0, powerFraction: 0.90, propEfficiency: 0.74, radiatorOpen: 1.0);
        double midNominal = ClimbRate(d, 2500.0, 88.0, powerFraction: 0.90, propEfficiency: 0.74, radiatorOpen: 1.0);
        double avgClimb = 0.5 * (slNominal + midNominal);
        _output.WriteLine($"Tu-2S Climb: SL={slNominal:F2} m/s, 2500m={midNominal:F2} m/s, avg={avgClimb:F2} m/s (target 8.2 m/s)");
        Assert.InRange(avgClimb, 8.2 * 0.95, 8.2 * 1.05);
    }

    [Fact]
    public void CleanStall_At10538Kg_IsWithinFivePercentOf160Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        _output.WriteLine($"Tu-2S Clean stall (10,538 kg) = {stall:F2} km/h (target 160 km/h)");
        Assert.InRange(stall, 160.0 * 0.95, 160.0 * 1.05);
    }

    [Fact]
    public void OneEngineOut_HoldsLevelFlightWithBoundedHeadingDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 2000.0, 118.0, 0.0);
        state.MassKg = TestMassKg;
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.SetEngineFailed(1, true);
        sim.SetEngineFeathered(1, true);

        double trimElevator = 0.0;
        double trimAileron = 0.0;
        double trimRudder = 0.0;
        double hdgInt = 0.0;
        double maxAltitudeError = 0.0;
        for (int i = 0; i < 20 * 240; i++)
        {
            Quat q = sim.State.Orientation;
            Vec3 right = q.Rotate(Vec3.UnitY);
            Vec3 fwd = q.Rotate(Vec3.UnitX);
            double bank = System.Math.Asin(System.Math.Clamp(right.Z, -1.0, 1.0));
            double rollRate = sim.State.AngularVelocityBody.X;
            double yawRate = sim.State.AngularVelocityBody.Z;
            double hdgErr = System.Math.Atan2(fwd.X, fwd.Y);
            hdgInt = System.Math.Clamp(hdgInt + hdgErr * Dt, -0.5, 0.5);
            double vz = sim.State.VelocityEnu.Z;
            double altitudeError = sim.State.AltitudeMeters - 2000.0;
            trimElevator = System.Math.Clamp(-(altitudeError * 0.010 + vz * 0.080), -0.25, 0.25);
            trimAileron = System.Math.Clamp(-bank * 0.9 - rollRate * 0.5, -0.35, 0.35);
            trimRudder = System.Math.Clamp(-0.28 - hdgErr * 2.5 - hdgInt * 1.2 - yawRate * 1.2, -1.0, 0.35);
            sim.Step(new Controls(
                Throttle: 1.0, GearDown: 0.0, Mixture: 0.85,
                TrimElevator: trimElevator, TrimAileron: trimAileron,
                TrimRudder: trimRudder), Dt);
            maxAltitudeError = System.Math.Max(
                maxAltitudeError, System.Math.Abs(sim.State.AltitudeMeters - 2000.0));
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double headingDeg = System.Math.Atan2(forward.X, forward.Y) * 180.0 / System.Math.PI;
        _output.WriteLine($"Tu-2S OEO (20s): maxAltErr={maxAltitudeError:F2} m, headingDeg={headingDeg:+0.00;-0.00} deg");

        Assert.True(sim.State.IsFinite);
        Assert.True(sim.EngineFeatheredAt(1));
        Assert.InRange(maxAltitudeError, 0.0, 30.0);
        Assert.InRange(headingDeg, -3.0, 3.0);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altitudeMeters)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double power = TotalPowerWatts(d, altitudeMeters);
        double thrustCap = TotalStaticThrust(d);
        double lo = 30.0;
        double hi = 260.0;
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

    private static double ClimbRate(
        AircraftDefinition d,
        double altitudeMeters,
        double speedMs,
        double powerFraction = 1.0,
        double? propEfficiency = null,
        double radiatorOpen = 0.0)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double alpha = AlphaForLift(d.Table!, cl);
        double cd = d.Table!.CdAt(alpha) + radiatorOpen * d.CdRadiator;
        double drag = qbar * d.WingAreaM2 * cd;
        double power = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            double eta = propEfficiency ?? engine.PropellerEfficiency;
            power += (engine.EnginePower?.PowerWattsAt(altitudeMeters) ?? 0.0) * powerFraction * eta;
        }

        double thrust = DeterministicMath.Clamp(power / speedMs, 0.0, TotalStaticThrust(d));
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
