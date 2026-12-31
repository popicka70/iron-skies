using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data and multi-engine flight-envelope verification for the Heinkel He 177 A-5 Greif
/// (2x coupled Daimler-Benz DB 610A/B V24 liquid-cooled powerplants driving counter-rotating
/// 4.50 m 4-blade VDM propellers, 31.44 m span / 100.0 m2 wing, up to 6,000 kg internal bomb
/// bay loadouts, Lotfe 7H glazed-nose bombardier station, and 6 defensive gunner stations).
/// </summary>
public sealed class He177DataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 25_800.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "he177");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_HasCounterRotatingDb610CoupledPowerplantsAndTightThermalLimits()
    {
        AircraftDefinition d = Load();

        Assert.Equal("he177", d.Id);
        Assert.Equal("Heinkel He 177 A-5 Greif", d.DisplayName);
        Assert.Equal(AircraftNationality.Germany, AircraftFactionResolver.ResolveNationality(d.Id));
        Assert.True(AircraftFactionResolver.IsAxisAircraft(d.Id));
        Assert.Equal(2, d.EngineCount);
        Assert.Equal("left", d.EngineUnits[0].Id);
        Assert.Equal("right", d.EngineUnits[1].Id);
        Assert.Equal(-3.620, d.EngineUnits[0].PositionBody.Y, 0.02);
        Assert.Equal(3.620, d.EngineUnits[1].PositionBody.Y, 0.02);
        Assert.Equal(3.550, d.EngineUnits[0].PositionBody.X, 0.02);
        Assert.Equal(EngineRotation.CounterClockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[1].Rotation);
        Assert.Equal(CoolingType.Liquid, d.EngineUnits[0].CoolingType);
        Assert.Equal(4.50, d.EngineUnits[0].PropellerDiameterM, 0.01);
        Assert.Equal(31.44, d.WingSpanM, 0.05);
        Assert.Equal(100.0, d.WingAreaM2, 0.1);
        Assert.Equal(18400.0, d.EmptyMassKg, 1.0);
        Assert.Equal(7400.0, d.FuelMassKg, 1.0);
        Assert.Equal(25800.0, d.MassKg, 1.0);
        Assert.Equal(112.0, d.EngineUnits[0].CoolantMaxC, 0.5);
        Assert.Equal(92.0, d.EngineUnits[0].OilMaxC, 0.5);
        Assert.Equal(ExtinguisherType.Co2, d.ExtinguisherType);
        Assert.Equal(2, d.ExtinguisherCharges);
        Assert.Empty(d.Weapons);
    }

    [Fact]
    public void He177_HasBombBayLoadoutsLotfe7hBombardierAndSixDefensiveStations()
    {
        string dir = Dir();

        BombingSpec? spec = BombingSpecLoader.LoadFromDirectory(dir);
        Assert.NotNull(spec);
        Assert.NotNull(spec!.BombBay);
        Assert.True(spec.BombBay!.HasBay);
        Assert.Equal(BombBayStyle.Clamshell, spec.BombBay.Style);
        Assert.Equal(BombsightKind.Lotfe7, spec.Sight);
        Assert.True(CrewManifest.HasDedicatedBombardierStation(spec));

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(dir);
        Assert.Contains(loadouts, l => l.Name == "16xsc250");
        Assert.Contains(loadouts, l => l.Name == "12xsc500");
        Assert.Contains(loadouts, l => l.Name == "6xsc1000");

        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(dir);
        Assert.Equal(6, mounts.Length);
        Assert.Contains(mounts, m => m.Name == "nose" && m.Gun.BeltId == "lw-mg81-def");
        Assert.Contains(mounts, m => m.Name == "ventral_fwd" && m.Gun.BeltId == "lw-mg151-mgeschoss");
        Assert.Contains(mounts, m => m.Name == "ventral_aft" && m.GunCount == 2 && m.Gun.BeltId == "lw-mg81-def");
        Assert.Contains(mounts, m => m.Name == "dorsal_fwd" && m.GunCount == 2 && m.Gun.BeltId == "lw-mg131-mix");
        Assert.Contains(mounts, m => m.Name == "dorsal_aft" && m.Gun.BeltId == "lw-mg131-mix");
        Assert.Contains(mounts, m => m.Name == "tail" && m.Gun.BeltId == "lw-mg151-mgeschoss");

        CrewManifest manifest = CrewManifest.LoadFromDirectory(dir, "he177", spec, mounts);
        Assert.True(manifest.HasNonPilotBombardier);
        Assert.Equal(8, manifest.StationCount);
        Assert.Equal(6, manifest.GunnerStationCount);
        Assert.Equal(6, manifest.CrewMemberCount);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf488Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 488.0 * 0.97, 488.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At6100Metres_IsWithinThreePercentOf565Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 6100.0) * KmhPerMs;
        Assert.InRange(speed, 565.0 * 0.97, 565.0 * 1.03);
    }

    [Fact]
    public void CleanAndLandingStalls_At25800Kg_MatchHeavyBomberWingLoading()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        double cleanStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        double flapStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * (clMax + d.ClFlapsPerUnit))) * KmhPerMs;
        Assert.InRange(cleanStall, 193.0 * 0.95, 193.0 * 1.05);
        Assert.InRange(flapStall, 159.0 * 0.95, 159.0 * 1.05);
    }

    [Fact]
    public void CounterRotatingDb610s_ProduceZeroNetEngineRollTorque()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 115.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.Step(new Controls(Throttle: 0.85, GearDown: 0.0, Mixture: 0.85), Dt);
        Assert.Equal(0.0, sim.LastEngineRollMoment, 1e-6);
    }

    [Fact]
    public void OneEngineOut_HoldsLevelFlightWithBoundedHeadingDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 2000.0, 105.0, 0.0);
        state.MassKg = TestMassKg;
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.SetEngineFailed(1, true);
        sim.SetEngineFeathered(1, true);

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
            double trimElevator = System.Math.Clamp(-(altitudeError * 0.010 + vz * 0.080), -0.25, 0.25);
            double trimAileron = System.Math.Clamp(-bank * 0.9 - rollRate * 0.5, -0.35, 0.35);
            double trimRudder = System.Math.Clamp(-0.35 - hdgErr * 2.5 - hdgInt * 1.2 - yawRate * 1.2, -1.0, 0.35);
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
        Assert.InRange(maxAltitudeError, 0.0, 40.0);
        Assert.InRange(headingDeg, -3.5, 3.5);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double totalPower = 0.0;
        double totalCap = 0.0;
        for (int e = 0; e < d.EngineCount; e++)
        {
            totalPower += d.EngineUnits[e].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[e].PropellerEfficiency;
            totalCap += d.EngineUnits[e].MaxStaticThrustN;
        }
        double lo = 45.0, hi = 210.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double aLo = -0.1, aHi = 0.3;
            for (int j = 0; j < 60; j++)
            {
                double m = 0.5 * (aLo + aHi);
                if (d.Table!.ClAt(m) < cl) aLo = m; else aHi = m;
            }
            double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(0.5 * (aLo + aHi)) + d.CdRadiator);
            double thrust = DeterministicMath.Clamp(totalPower / v, 0.0, totalCap);
            if (thrust > drag) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi);
    }
}
