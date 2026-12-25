using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data and aerodynamic verification for the Ilyushin Il-2M3 Shturmovik (1944 swept-wing
/// two-seat armoured ground-attack aircraft: Mikulin AM-38F single-speed V-12, 3-blade
/// AV-5L-158 prop, 2x 23 mm VYa-23 + 2x 7.62 mm ShKAS, rear 12.7 mm UBT gunner, FAB/RS loads).
/// </summary>
public sealed class Il2m3DataTests
{
    private const double TestMassKg = 6160.0;
    private const double KmhPerMs = 3.6;

    private static string AircraftDir =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "il2m3");

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(AircraftDir);

    [Fact]
    public void Definition_IsTheIl2m3WithAm38fArmourAndWingBattery()
    {
        AircraftDefinition d = Load();

        Assert.Equal("il2m3", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(14.60, d.WingSpanM, 0.01);
        Assert.Equal(38.5, d.WingAreaM2, 0.1);
        Assert.Equal(4525.0, d.EmptyMassKg, 0.1);
        Assert.Equal(535.0, d.FuelMassKg, 0.1);
        Assert.Equal(6160.0, d.MassKg, 0.1);
        Assert.True(d.StructuralHealth >= 2000.0, $"Expected heavy armoured structuralHealth >= 2000, got {d.StructuralHealth}");
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(2, d.Weapons.Count(w => w.BeltId == "vvs-vya23" && w.Ammo == 150));
        Assert.Equal(2, d.Weapons.Count(w => w.BeltId == "vvs-shkas" && w.Ammo == 750));
        Assert.Equal(3, d.GearLegs.Length);
        Assert.NotNull(d.EngineUnits[0].Gearbox);
        Assert.Equal(1, d.EngineUnits[0].Gearbox!.GearCount);
        Assert.Equal(1550.0 * 745.7, d.EngineUnits[0].Gearbox!.PowerWattsAt(0.0, 1.0), 100.0);
        Assert.Equal(1550.0 * 745.7, d.EngineUnits[0].Gearbox!.PowerWattsAt(750.0, Isa.Sample(750.0).DensityRatio), 100.0);
        Assert.Equal(1720.0 * 745.7, d.EngineUnits[0].TakeoffPowerW, 100.0);
    }

    [Fact]
    public void RearGunner_AndGroundAttackLoadouts_LoadCleanly()
    {
        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(AircraftDir);
        Assert.Single(mounts);
        GunMountDefinition ubt = mounts[0];
        Assert.Equal("rear", ubt.Name);
        Assert.Equal("vvs-ub-127", ubt.Gun.BeltId);
        Assert.Equal(150, ubt.Gun.Ammo);
        Assert.True(ubt.Occlusion.Length >= 2, "Expected ventral hull + vertical tail-fin occlusion cutouts");

        StoreDefinition[] catalogue = StoreLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "stores"));
        var storeIds = new HashSet<string>(catalogue.Select(s => s.Id), StringComparer.Ordinal);
        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(AircraftDir);
        Assert.Equal(4, loadouts.Length);
        Assert.Contains(loadouts, l => l.Name == "4x-fab100");
        Assert.Contains(loadouts, l => l.Name == "2x-fab250");
        Assert.Contains(loadouts, l => l.Name == "4x-rs82+4x-fab100");
        Assert.Contains(loadouts, l => l.Name == "4x-rs132");
        foreach (LoadoutDefinition loadout in loadouts)
        {
            foreach (StoreStation station in loadout.Stations)
                Assert.Contains(station.StoreId, storeIds);
        }
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf390Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 390.0 * 0.97, 390.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At1500Metres_IsWithinThreePercentOf410Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 1500.0) * KmhPerMs;
        Assert.InRange(speed, 410.0 * 0.97, 410.0 * 1.03);
    }

    [Fact]
    public void SeaLevelClimbRate_IsWithinFivePercentOf7Ms()
    {
        double climb = MaxClimbRate(Load(), 0.0);
        Assert.InRange(climb, 7.0 * 0.95, 7.0 * 1.05);
    }

    [Fact]
    public void CleanStall_At6160Kg_IsWithinFivePercentOf145Kmh()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        double stall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(stall, 145.0 * 0.95, 145.0 * 1.05);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].Gearbox!.PowerWattsAt(altM, atm.DensityRatio) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double lo = 30.0, hi = 200.0;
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
            double thrust = DeterministicMath.Clamp(power / v, 0.0, cap);
            if (thrust > drag) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi);
    }

    private static double MaxClimbRate(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double basePower = d.EngineUnits[0].Gearbox!.PowerWattsAt(altM, atm.DensityRatio);
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double best = 0.0;
        for (double v = 45.0; v <= 105.0; v += 0.5)
        {
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double aLo = -0.1, aHi = 0.3;
            for (int j = 0; j < 60; j++)
            {
                double m = 0.5 * (aLo + aHi);
                if (d.Table!.ClAt(m) < cl) aLo = m; else aHi = m;
            }
            double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(0.5 * (aLo + aHi)) + d.CdRadiator);
            // Climb prop efficiency at advance ratio J = v / (n * D) matching EngineModel.ThrustN
            double nEng = d.EngineUnits[0].MaxRpm / 60.0;
            double advJ = v / (nEng * d.EngineUnits[0].PropellerDiameterM);
            double eta = d.EngineUnits[0].PropellerEfficiencySchedule is { } sched
                ? sched.EfficiencyAt(advJ)
                : d.EngineUnits[0].PropellerEfficiency;
            double thrust = DeterministicMath.Clamp(basePower * eta / v, 0.0, cap);
            double roc = (thrust - drag) * v / weight;
            if (roc > best) best = roc;
        }
        return best;
    }
}
