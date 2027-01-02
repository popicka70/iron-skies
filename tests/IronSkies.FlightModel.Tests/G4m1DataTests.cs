using IronSkies.FlightModel;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data, performance, twin-engine Kasei 11 feathering, unarmored wet-wing tank vulnerability,
/// Type 91 aerial torpedo &amp; bomb-bay interlock, 7-station crew / 20 mm tail cannon, and
/// zero-allocation verification tests for the Mitsubishi G4M1 Model 11 ("Betty") (Spec 0196).
/// </summary>
public sealed class G4m1DataTests
{
    private const double NormalLoadedMassKg = 9500.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "g4m1");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheMitsubishiG4m1Model11WithTwinKasei11WetWingsAndRetractableMainGear()
    {
        AircraftDefinition d = Load();

        Assert.Equal("g4m1", d.Id);
        Assert.Equal("Mitsubishi G4M1 Model 11 Betty", d.DisplayName);
        Assert.Equal(AircraftNationality.Japan, AircraftFactionResolver.ResolveNationality(d.Id));
        Assert.True(AircraftFactionResolver.IsAxisAircraft(d.Id));
        Assert.Equal(2, d.EngineCount);
        Assert.Equal(24.89, d.WingSpanM, 0.02);
        Assert.Equal(78.125, d.WingAreaM2, 0.05);
        Assert.Equal(6741.0, d.EmptyMassKg, 0.5);
        Assert.Equal(2000.0, d.FuelMassKg, 0.5);
        Assert.Equal(9500.0, d.MassKg, 0.5);
        Assert.All(d.EngineUnits, u => Assert.Equal(CoolingType.AirRadial, u.CoolingType));
        Assert.Equal(0.6875, d.PropellerGearRatio, 0.002);

        // Retractable main nacelle gear + fixed visual tailwheel (ADR-0065 / Spec 0196).
        Assert.Equal(3, d.GearLegs.Length);
        Assert.All(d.GearLegs, leg => Assert.True(leg.Retractable));
        Assert.True(d.HasRetractableGear);
        Assert.True(GalleryShowcaseModel.HasFixedTailwheel(d.Id));

        // Signature G4M1 Model 11 unarmored integral wet-wing tanks (4,900 L / 3,528 kg capacity),
        // zero self-sealing, zero CO2 ullage inerting, and zero engine extinguishers (ADR-0068).
        Assert.NotNull(d.FuelTanks);
        Assert.Equal(4, d.FuelTanks!.Length);
        Assert.All(d.FuelTanks, t => Assert.False(t.SelfSealing));
        Assert.False(d.HasUllageInerting);
        Assert.Equal(ExtinguisherType.None, d.ExtinguisherType);
        Assert.Equal(0, d.ExtinguisherCharges);
        Assert.Equal(3528.0, d.FuelTanks.Sum(t => t.CapacityKg), 1.0);
        Assert.Equal(d.FuelMassKg, d.FuelTanks.Sum(t => t.InitialKg), 0.5);

        // Pure medium bomber: zero fixed pilot guns (5 flexible gunner stations in gunners.json).
        Assert.Empty(d.Weapons);
    }

    [Fact]
    public void MaxLevelSpeed_At4200Metres_IsWithinThreePercentOf428Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4200.0) * KmhPerMs;
        Assert.InRange(speed, 428.0 * 0.97, 428.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf365Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 365.0 * 0.97, 365.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf7Point2Ms()
    {
        // G4M1 Model 11 (2x MK4A Kasei 11, 9,500 kg): published climb 5,000 m in 11 min 34 s
        // (~7.2 m/s average at nominal climb rating ~88% rated power, cowl flaps open, eta ~0.72).
        AircraftDefinition d = Load();
        double slClimb = ClimbRate(d, 0.0, 66.0, powerFraction: 0.88, propEfficiency: 0.72, radiatorOpen: 1.0);
        double midClimb = ClimbRate(d, 2500.0, 72.0, powerFraction: 0.88, propEfficiency: 0.72, radiatorOpen: 1.0);
        double avgClimb = 0.5 * (slClimb + midClimb);
        Assert.InRange(avgClimb, 7.2 * 0.95, 7.2 * 1.05);
    }

    [Fact]
    public void CleanAndFlapStallSpeeds_At9500Kg_AreWithinFivePercentOfPublishedTargets()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002)
        {
            clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        }

        double cleanStall = System.Math.Sqrt(2.0 * NormalLoadedMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        double flapStall = System.Math.Sqrt(2.0 * NormalLoadedMassKg * Isa.Gravity / (rho * d.WingAreaM2 * (clMax + d.ClFlapsPerUnit))) * KmhPerMs;
        Assert.InRange(cleanStall, 128.0 * 0.95, 128.0 * 1.05);
        Assert.InRange(flapStall, 108.0 * 0.95, 108.0 * 1.05);
    }

    [Fact]
    public void BombingTorpedoLoadoutsCrewAnd20mmTailCannon_MatchHistoricalG4m1Fit()
    {
        AircraftDefinition d = Load();
        BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(Dir());
        Assert.NotNull(bombing);
        Assert.Equal(BombsightKind.Lotfe7, bombing!.Sight);
        Assert.NotNull(bombing.BombBay);
        Assert.Equal(BombBayStyle.Clamshell, bombing.BombBay!.Style);
        Assert.True(bombing.BombBay.TransitSeconds > 2.0);
        Assert.True(bombing.BombBay.OpenDragAreaM2 > 0.0);

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        string[] presetIds = loadouts.Select(p => p.Name).ToArray();
        Assert.Contains("1xtype91-torp", presetIds);
        Assert.Contains("1x800kg-he", presetIds);
        Assert.Contains("1x800kg-ap", presetIds);
        Assert.Contains("4x250kg", presetIds);
        Assert.Contains("12x60kg", presetIds);

        LoadoutDefinition torpedoPreset = loadouts.Single(p => p.Name == "1xtype91-torp");
        Assert.Equal(ReleaseMode.Single, torpedoPreset.ReleaseMode);
        Assert.Single(torpedoPreset.Stations);
        Assert.Equal("ijn-type91-mod2", torpedoPreset.Stations[0].StoreId);

        GunMountDefinition[] gunners = GunnerLoader.LoadFromDirectory(Dir());
        Assert.Equal(5, gunners.Length);
        GunMountDefinition tail = gunners.Single(g => g.Name == "tail");
        Assert.Equal("ijn-20-type99-mk1", tail.Gun.BeltId);
        Assert.Equal(300, tail.Gun.Ammo);
        Assert.Equal(60, tail.MagazineCapacity);
        Assert.Equal(GunFeedKind.Drum, tail.FeedKind);
        Assert.Equal(GunSightKind.ReflectorFixed, tail.SightKind);

        GunMountDefinition[] mgs = gunners.Where(g => g.Name != "tail").ToArray();
        Assert.Equal(4, mgs.Length);
        Assert.All(mgs, m =>
        {
            Assert.Equal("ijn-77-type92-flex", m.Gun.BeltId);
            Assert.Equal(582, m.Gun.Ammo);
            Assert.Equal(97, m.MagazineCapacity);
        });
        Assert.True(gunners.Single(g => g.Name == "waist_left").IsOpenSlipstream);
        Assert.True(gunners.Single(g => g.Name == "waist_right").IsOpenSlipstream);

        CrewManifest manifest = CrewManifest.LoadFromDirectory(Dir(), d.Id, bombing, gunners);
        Assert.Equal(7, manifest.StationCount);
        Assert.Equal("pilot", manifest[0].Id);
        Assert.Equal("bombardier", manifest[1].Id);
        var stations = Enumerable.Range(0, manifest.StationCount).Select(i => manifest[i]).ToList();
        var stationIds = stations.Select(s => s.Id).ToHashSet(StringComparer.Ordinal);
        Assert.Contains("nose", stationIds);
        Assert.Contains("dorsal", stationIds);
        Assert.Contains("waist_left", stationIds);
        Assert.Contains("waist_right", stationIds);
        Assert.Contains("tail", stationIds);
        Assert.True(stations.Single(s => s.Id == "waist_left").IsOpenSlipstream);
        Assert.True(stations.Single(s => s.Id == "waist_right").IsOpenSlipstream);
    }

    [Fact]
    public void SimulatorStep_IsZeroAllocation_AndBombBayInterlockAndFeatheringWork()
    {
        AircraftDefinition d = Load();
        BombingSpec bombing = BombingSpecLoader.LoadFromDirectory(Dir())!;

        AircraftState state = AircraftState.CreateAirborne(d, 300.0, 75.0);
        var sim = new AircraftSimulator(d, state, FlatGround.Instance, 0x644D_0001UL);
        sim.ConfigureBombing(bombing);

        // Bomb-bay interlock blocks release until doors open >= 0.90 (ADR-0030).
        Controls closedBayCtrl = new(0.0, 0.0, 0.0, 0.72, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.85);
        sim.Step(closedBayCtrl, 1.0 / 60.0);
        Assert.False(sim.BombBay.IsOpenForRelease);

        // Open bomb bay doors and verify full opening + single-engine feathering survivability.
        sim.BombBay.SetTargetOpen(true);
        for (int i = 0; i < 420; i++)
        {
            sim.Step(closedBayCtrl, 1.0 / 60.0);
        }
        Assert.True(sim.BombBay.IsOpenForRelease,
            $"Expected G4M1 bomb-bay doors to open cleanly, got {sim.BombBay.OpenFraction:F3}");

        // Feather starboard Kasei 11 and step deterministically with zero heap allocation.
        sim.SetEngineFeathered(1, true);
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 60; i++)
            {
                sim.Step(closedBayCtrl, 1.0 / 60.0);
            }
        });
        Assert.Equal(0L, alloc);
        Assert.True(sim.EngineFeatheredAt(1));
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = NormalLoadedMassKg * Isa.Gravity;
        double totalPower = 0.0;
        double totalCap = 0.0;
        foreach (var u in d.EngineUnits)
        {
            totalPower += u.EnginePower!.PowerWattsAt(altM) * u.PropellerEfficiency;
            totalCap += u.MaxStaticThrustN;
        }
        double lo = 35.0, hi = 180.0;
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

    private static double ClimbRate(
        AircraftDefinition d, double altM, double speedMs,
        double powerFraction = 1.0, double propEfficiency = -1.0, double radiatorOpen = 0.0)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = NormalLoadedMassKg * Isa.Gravity;
        double totalPower = 0.0;
        double totalCap = 0.0;
        foreach (var u in d.EngineUnits)
        {
            double eta = propEfficiency > 0.0 ? propEfficiency : u.PropellerEfficiency;
            totalPower += u.EnginePower!.PowerWattsAt(altM) * powerFraction * eta;
            totalCap += u.MaxStaticThrustN;
        }
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double aLo = -0.1, aHi = 0.3;
        for (int j = 0; j < 60; j++)
        {
            double m = 0.5 * (aLo + aHi);
            if (d.Table!.ClAt(m) < cl) aLo = m; else aHi = m;
        }
        double radCd = d.CdRadiator * (1.0 + 1.5 * radiatorOpen);
        double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(0.5 * (aLo + aHi)) + radCd);
        double thrust = DeterministicMath.Clamp(totalPower / speedMs, 0.0, totalCap);
        return (thrust - drag) * speedMs / weight;
    }
}
