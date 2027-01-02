using IronSkies.FlightModel;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data, performance, tri-motor asymmetric/feathering, torpedo-bombing, defensive crew,
/// and zero-allocation verification tests for the Savoia-Marchetti SM.79 Sparviero (Spec 0200).
/// </summary>
public sealed class Sm79DataTests
{
    private const double TestMassKg = 10530.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "sm79");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheSm79SparvieroTrimotorWithItalianArmamentAndTorpedoFit()
    {
        AircraftDefinition d = Load();

        Assert.Equal("sm79", d.Id);
        Assert.Equal("Savoia-Marchetti SM.79 Sparviero", d.DisplayName);
        Assert.Equal(AircraftNationality.Italy, AircraftFactionResolver.ResolveNationality(d.Id));
        Assert.True(AircraftFactionResolver.IsAxisAircraft(d.Id));

        // Pre- and post-Armistice ICBAF co-belligerent switch works cleanly alongside default Axis.
        MissionDate preArmistice = new(1942, 8, 12);
        MissionDate postArmistice = new(1944, 6, 15);
        Assert.Equal(AaaFaction.Axis, AircraftFactionResolver.ResolveAaaFactionForMission(d.Id, preArmistice, coBelligerentItalianAllied: true));
        Assert.Equal(AaaFaction.Allied, AircraftFactionResolver.ResolveAaaFactionForMission(d.Id, postArmistice, coBelligerentItalianAllied: true));
        Assert.Equal(AaaFaction.Axis, AircraftFactionResolver.ResolveAaaFactionForMission(d.Id, postArmistice, coBelligerentItalianAllied: false));

        // Tri-motor propulsion ordered centre, left, right (ADR-0012).
        Assert.Equal(3, d.EngineCount);
        Assert.Equal("centre", d.EngineUnits[0].Id);
        Assert.Equal("left", d.EngineUnits[1].Id);
        Assert.Equal("right", d.EngineUnits[2].Id);
        Assert.All(d.EngineUnits, u =>
        {
            Assert.Equal(CoolingType.AirRadial, u.CoolingType);
            Assert.Equal(3.20, u.PropellerDiameterM, 0.02);
        });
        Assert.Equal(PropGovernorType.HydromaticDoubleActing, d.PropGovernorType);
        Assert.Equal(21.20, d.WingSpanM, 0.02);
        Assert.Equal(61.70, d.WingAreaM2, 0.05);
        Assert.Equal(7600.0, d.EmptyMassKg, 0.5);
        Assert.Equal(2480.0, d.FuelMassKg, 0.5);
        Assert.Equal(TestMassKg, d.MassKg, 0.5);
        Assert.Equal(0.655, d.PropellerGearRatio, 0.002);

        // Retractable main gear + fixed tailwheel (GalleryShowcaseModel).
        Assert.Equal(3, d.GearLegs.Length);
        Assert.True(d.HasRetractableGear);
        Assert.True(GalleryShowcaseModel.HasFixedTailwheel(d.Id));

        // Self-sealing wing fuel tanks + CO2 engine extinguisher.
        Assert.NotNull(d.FuelTanks);
        Assert.All(d.FuelTanks!, t => Assert.True(t.SelfSealing));
        Assert.Equal(ExtinguisherType.Co2, d.ExtinguisherType);
        Assert.Equal(1, d.ExtinguisherCharges);

        // Forward fixed unsynchronized dorsal gobbo 12.7 mm Breda-SAFAT (300 rds).
        Assert.Single(d.Weapons);
        Assert.Equal("it-127-breda-safat", d.Weapons[0].BeltId);
        Assert.Equal(300, d.Weapons[0].Ammo);
        Assert.False(d.Weapons[0].Synchronized);
    }

    [Fact]
    public void MaxLevelSpeed_At4000Metres_IsWithinThreePercentOf434Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4000.0) * KmhPerMs;
        Assert.InRange(speed, 434.0 * 0.97, 434.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf385Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 385.0 * 0.97, 385.0 * 1.03);
    }

    [Fact]
    public void ClimbRate_At1000Metres_IsWithinHistoricalBand()
    {
        AircraftDefinition d = Load();
        double bestClimbMs = 0.0;
        for (double v = 50.0; v <= 95.0; v += 1.0)
        {
            double c = ClimbRate(d, 1000.0, v, 0.72);
            if (c > bestClimbMs) bestClimbMs = c;
        }
        Assert.InRange(bestClimbMs, 5.2, 7.0);
    }

    [Fact]
    public void CleanAndFlapStallSpeeds_At10530Kg_AreWithinFivePercentOfPublishedTargets()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002)
        {
            clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        }

        double cleanStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        double flapStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * (clMax + d.ClFlapsPerUnit))) * KmhPerMs;
        Assert.InRange(cleanStall, 136.0 * 0.95, 136.0 * 1.05);
        Assert.InRange(flapStall, 119.0 * 0.95, 119.0 * 1.05);
    }

    [Fact]
    public void BombingTorpedoLoadoutsCrewAndDefensiveGunners_MatchSm79AerosiluranteFit()
    {
        AircraftDefinition d = Load();
        BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(Dir());
        Assert.NotNull(bombing);
        Assert.Equal(BombsightKind.GoerzGv219, bombing!.Sight);
        Assert.Equal("it-jozza-u3", bombing.SightVariantId);
        Assert.NotNull(bombing.BombBay);
        Assert.Equal(BombBayStyle.VerticalCells, bombing.BombBay!.Style);

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        LoadoutDefinition singleTorp = Assert.Single(loadouts, l => l.Name == "1xit-f200-torp");
        LoadoutDefinition twinTorp = Assert.Single(loadouts, l => l.Name == "2xit-f200-torp");
        Assert.Equal(ReleaseMode.Single, singleTorp.ReleaseMode);
        Assert.Equal(ReleaseMode.Single, twinTorp.ReleaseMode);
        Assert.Contains(loadouts, l => l.Name == "2xit-500m");
        Assert.Contains(loadouts, l => l.Name == "5xit-250m");
        Assert.Contains(loadouts, l => l.Name == "12xit-100m");

        // Verify Whitehead-Fiume Siluro F200 torpedo store parameters (ADR-0075).
        Dictionary<string, StoreDefinition> stores = StoreLoader
            .LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);
        Assert.True(stores.TryGetValue("it-f200-torp", out StoreDefinition? f200));
        Assert.NotNull(f200);
        Assert.Equal(StoreKind.Torpedo, f200!.Kind);
        Assert.InRange(f200.TorpedoRunSpeedMs, 20.0, 21.2);
        Assert.InRange(f200.TorpedoMaxDropSpeedMs, 88.0, 96.0);
        Assert.InRange(f200.TorpedoMaxDropAltitudeM, 100.0, 120.0);

        // Verify 4 defensive gunners + bombardier + pilot = 6 stations.
        GunMountDefinition[] gunners = GunnerLoader.LoadFromDirectory(Dir());
        Assert.Equal(4, gunners.Length);
        Assert.Contains(gunners, g => g.Name == "dorsal" && g.Gun.BeltId == "it-127-breda-safat");
        Assert.Contains(gunners, g => g.Name == "ventral" && g.Gun.BeltId == "it-127-breda-safat");
        Assert.Contains(gunners, g => g.Name == "waist_l" && g.Gun.BeltId == "it-77-breda-safat" && g.IsOpenSlipstream);
        Assert.Contains(gunners, g => g.Name == "waist_r" && g.Gun.BeltId == "it-77-breda-safat" && g.IsOpenSlipstream);

        CrewManifest manifest = CrewManifest.LoadFromDirectory(Dir(), d.Id, bombing, gunners);
        Assert.Equal(6, manifest.StationCount);
        Assert.Equal("pilot", manifest[0].Id);
        Assert.Contains(Enumerable.Range(0, manifest.StationCount).Select(i => manifest[i]), s => s.Id == "bombardier" && s.Kind == CrewStationKind.Bombardier);
    }

    [Fact]
    public void TrimotorEngineOutFeathering_AndHotStepLoop_ZeroAllocations()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 95.0));
        Controls ctrl = new(0.0, 0.0, 0.0, 0.85, 0.0, 0.0, 0.0);
        for (int i = 0; i < 60; i++) sim.Step(ctrl, 1.0 / 240.0);

        // Feather starboard engine (index 2) and confirm asymmetric flight stays finite and controllable.
        sim.SetEngineFailed(2, true);
        sim.SetEngineFeathered(2, true);
        for (int i = 0; i < 240; i++) sim.Step(ctrl, 1.0 / 240.0);
        Assert.True(sim.EngineRpmAt(0) > 1000.0);
        Assert.True(sim.EngineRpmAt(1) > 1000.0);
        Assert.True(sim.EngineRpmAt(2) < sim.EngineRpmAt(0) * 0.6);
        Assert.True(double.IsFinite(sim.State.VelocityEnu.Length));

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 120; i++) sim.Step(ctrl, 1.0 / 240.0);
        });
        Assert.Equal(0L, allocated);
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
        double lo = 30.0, hi = 180.0;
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

    private static double ClimbRate(AircraftDefinition d, double altM, double speedMs, double propEtaOverride)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double totalPower = 0.0;
        double totalCap = 0.0;
        for (int e = 0; e < d.EngineCount; e++)
        {
            totalPower += d.EngineUnits[e].EnginePower!.PowerWattsAt(altM) * propEtaOverride;
            totalCap += d.EngineUnits[e].MaxStaticThrustN;
        }
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double aLo = -0.1, aHi = 0.3;
        for (int j = 0; j < 60; j++)
        {
            double m = 0.5 * (aLo + aHi);
            if (d.Table!.ClAt(m) < cl) aLo = m; else aHi = m;
        }
        double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(0.5 * (aLo + aHi)) + d.CdRadiator);
        double thrust = DeterministicMath.Clamp(totalPower / speedMs, 0.0, totalCap);
        return (thrust - drag) * speedMs / weight;
    }
}
