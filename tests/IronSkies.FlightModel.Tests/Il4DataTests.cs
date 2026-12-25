using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data and multi-engine flight-envelope verification for the Ilyushin Il-4 (DB-3F)
/// (2× Tumansky M-88B 14-cylinder twin-row air-cooled radial engines, internal belly
/// clamshell bomb bay, glazed navigator nose OPB-1R bombsight, and 3 defensive gunner
/// stations: nose ShKAS, dorsal UTK-1 UBT, ventral LU ShKAS; zero fixed pilot guns).
/// </summary>
public sealed class Il4DataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 9_470.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "il4");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_HasTwoTumanskyM88bRadialEnginesOnMeasuredNacelleAxes()
    {
        AircraftDefinition d = Load();

        Assert.Equal("il4", d.Id);
        Assert.Equal("Ilyushin Il-4 (DB-3F)", d.DisplayName);
        Assert.Equal(2, d.EngineCount);
        Assert.Equal("left", d.EngineUnits[0].Id);
        Assert.Equal("right", d.EngineUnits[1].Id);
        Assert.Equal(-2.750, d.EngineUnits[0].PositionBody.Y, 0.02);
        Assert.Equal(2.750, d.EngineUnits[1].PositionBody.Y, 0.02);
        Assert.Equal(2.820, d.EngineUnits[0].PositionBody.X, 0.02);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[1].Rotation);
        Assert.Equal(21.44, d.WingSpanM, 0.05);
        Assert.Equal(66.7, d.WingAreaM2, 0.10);
        Assert.Equal(5800.0, d.EmptyMassKg, 1.0);
        Assert.Equal(2200.0, d.FuelMassKg, 1.0);
        Assert.Equal(9470.0, d.MassKg, 1.0);
        Assert.Empty(d.Weapons);
    }

    [Fact]
    public void Il4_HasClamshellBombBayLoadoutsAndThreeDefensiveGunners()
    {
        string dir = Dir();

        BombingSpec? spec = BombingSpecLoader.LoadFromDirectory(dir);
        Assert.NotNull(spec);
        Assert.NotNull(spec!.BombBay);
        Assert.True(spec.BombBay!.HasBay);
        Assert.Equal(BombBayStyle.Clamshell, spec.BombBay.Style);
        Assert.Null(spec.DiveBrakes);
        Assert.Equal(BombsightKind.GoerzGv219, spec.Sight);
        Assert.True(CrewManifest.HasDedicatedBombardierStation(spec));

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(dir);
        Assert.Contains(loadouts, l => l.Name == "10x-fab100");
        Assert.Contains(loadouts, l => l.Name == "4x-fab250sv");
        Assert.Contains(loadouts, l => l.Name == "2x-fab500sv+4x-fab100");

        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(dir);
        Assert.Equal(3, mounts.Length);
        Assert.Contains(mounts, m => m.Name == "nose" && m.Gun.BeltId == "vvs-shkas" && m.Gun.Ammo == 500);
        Assert.Contains(mounts, m => m.Name == "dorsal" && m.Gun.BeltId == "vvs-ub-127" && m.Gun.Ammo == 250);
        Assert.Contains(mounts, m => m.Name == "ventral" && m.Gun.BeltId == "vvs-shkas" && m.Gun.Ammo == 500);

        CrewManifest manifest = CrewManifest.LoadFromDirectory(dir, "il4", spec, mounts);
        Assert.True(manifest.HasNonPilotBombardier);
        Assert.Equal(5, manifest.StationCount);
        Assert.Equal(3, manifest.GunnerStationCount);
        Assert.Equal(4, manifest.CrewMemberCount);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf340Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 340.0 * 0.97, 340.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At6700Metres_IsWithinThreePercentOf430Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 6700.0) * KmhPerMs;
        Assert.InRange(speed, 430.0 * 0.97, 430.0 * 1.03);
    }

    [Fact]
    public void ClimbRate_NominalRadiatorsOpen_IsWithinFivePercentOf4Point5Ms()
    {
        // Il-4 (2x M-88B, 9,470 kg): published climb ~4.5 m/s (18.6 min to 5,000 m) at nominal
        // climb rating (~92% rated power, cowl shutters open, climb advance-ratio eta ~0.73).
        AircraftDefinition d = Load();
        double slNominal = ClimbRate(d, 0.0, 62.0, powerFraction: 0.92, propEfficiency: 0.73, radiatorOpen: 1.0);
        double midNominal = ClimbRate(d, 3000.0, 68.0, powerFraction: 0.92, propEfficiency: 0.73, radiatorOpen: 1.0);
        double avgClimb = 0.5 * (slNominal + midNominal);
        Assert.InRange(avgClimb, 4.5 * 0.95, 4.5 * 1.05);
    }

    [Fact]
    public void CleanStall_At9470Kg_IsWithinFivePercentOf135Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 135.0 * 0.95, 135.0 * 1.05);
    }

    [Fact]
    public void OneEngineOut_HoldsLevelFlightWithBoundedHeadingDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 2000.0, 88.0, 0.0);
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
            trimRudder = System.Math.Clamp(-0.32 - hdgErr * 2.5 - hdgInt * 1.2 - yawRate * 1.2, -1.0, 0.35);
            sim.Step(new Controls(
                Throttle: 1.0, GearDown: 0.0, Mixture: 0.85,
                TrimElevator: trimElevator, TrimAileron: trimAileron,
                TrimRudder: trimRudder), Dt);
            maxAltitudeError = System.Math.Max(
                maxAltitudeError, System.Math.Abs(sim.State.AltitudeMeters - 2000.0));
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double headingDeg = System.Math.Atan2(forward.X, forward.Y) * 180.0 / System.Math.PI;

        Assert.True(sim.State.IsFinite);
        Assert.True(sim.EngineFeatheredAt(1));
        Assert.InRange(maxAltitudeError, 0.0, 35.0);
        Assert.InRange(headingDeg, -3.0, 3.0);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altitudeMeters)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double power = TotalPowerWatts(d, altitudeMeters);
        double thrustCap = TotalStaticThrust(d);
        double lo = 30.0;
        double hi = 240.0;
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

    private static double AlphaForLift(AeroTable table, double targetCl)
    {
        double lo = table.MinAlphaRad;
        double hi = 16.0 * System.Math.PI / 180.0;
        for (int i = 0; i < 60; i++)
        {
            double mid = 0.5 * (lo + hi);
            if (table.ClAt(mid) < targetCl)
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
