using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data &amp; performance calibration tests for the Nakajima Ki-43-II Hayabusa ("Oscar",
/// Army Type 1 Fighter, Spec 0198): first Imperial Japanese Army Air Service (IJA) fighter
/// in Iron Skies, Nakajima Ha-115 14-cylinder twin-row radial (1,150 hp takeoff SL /
/// 1,130 hp @ 2,850 m / 980 hp @ 6,000 m, two-speed supercharger), 2.90 m 3-blade CW
/// constant-speed propeller, 10.84 m clipped wing (21.40 m2), Nakajima Fowler "butterfly"
/// combat flaps (high CL, low drag, Vfe 300 km/h), self-sealing 544 L (392 kg) wing fuel
/// tanks, 2x synchronized 12.7 mm Ho-103 nose MGs (250 rpg), and 2x 200 L drop tanks /
/// 2x 100 kg / 2x 250 kg underwing loadouts.
/// </summary>
public sealed class Ki43DataTests
{
    private const double TestMassKg = 2590.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "ki43");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheNakajimaKi43IIHayabusaWithHa115AndHo103Armament()
    {
        AircraftDefinition d = Load();

        Assert.Equal("ki43", d.Id);
        Assert.Equal("Nakajima Ki-43-II Hayabusa", d.DisplayName);
        Assert.Equal(AircraftNationality.Japan, AircraftFactionResolver.ResolveNationality(d.Id));
        Assert.True(AircraftFactionResolver.IsAxisAircraft(d.Id));

        Assert.Equal(1, d.EngineCount);
        Assert.Equal(10.84, d.WingSpanM, 0.02);
        Assert.Equal(21.40, d.WingAreaM2, 0.02);
        Assert.Equal(1910.0, d.EmptyMassKg, 0.5);
        Assert.Equal(392.0, d.FuelMassKg, 0.5);
        Assert.Equal(2590.0, d.MassKg, 0.5);
        Assert.Equal(CoolingType.AirRadial, d.EngineUnits[0].CoolingType);
        Assert.Equal(0.6875, d.PropellerGearRatio, 0.002);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.InRange(d.VneIasMs * KmhPerMs, 610.0, 635.0);
        Assert.True(d.VfeFlapsMs * KmhPerMs >= 295.0, "Butterfly combat flaps must allow ~300 km/h IAS deployment.");

        // Ki-43-II laminated rubber-coated self-sealing wing tanks and zero fire extinguishers.
        Assert.NotNull(d.FuelTanks);
        Assert.All(d.FuelTanks!, t => Assert.True(t.SelfSealing));
        Assert.Equal(ExtinguisherType.None, d.ExtinguisherType);
        Assert.Equal(0, d.ExtinguisherCharges);

        // 2x synchronized 12.7 mm Ho-103 upper-nose MGs (250 rpg, ija-127-ho103 belt).
        Assert.Equal(2, d.Weapons.Length);
        Assert.All(d.Weapons, w =>
        {
            Assert.Equal("ija-127-ho103", w.BeltId);
            Assert.Equal(250, w.Ammo);
            Assert.True(w.Synchronized);
            Assert.InRange(w.MuzzleVelocityMs, 750.0, 785.0);
            Assert.InRange(w.RoundsPerMinute, 720.0, 820.0);
        });

        // Underwing drop tanks & IJA bombs.
        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        Assert.Contains(loadouts, l => l.Name == "2x200l-tank");
        Assert.Contains(loadouts, l => l.Name == "2x100kg");
        Assert.Contains(loadouts, l => l.Name == "2x250kg");

        // Single-seat pilot-only crew manifest verification.
        CrewManifest manifest = CrewManifest.LoadFromDirectory(Dir(), d.Id, bombingSpec: null, gunnerConfig: null);
        Assert.Equal(1, manifest.StationCount);
        Assert.False(manifest[0].RequiresLeavingPilotSeat);
    }

    [Fact]
    public void MaxLevelSpeed_At4000Metres_IsWithinThreePercentOf530Kmh()
    {
        double speed4k = EquilibriumSpeed(Load(), 4000.0) * KmhPerMs;
        Assert.InRange(speed4k, 530.0 * 0.97, 530.0 * 1.03);

        double speed5400 = EquilibriumSpeed(Load(), 5400.0) * KmhPerMs;
        Assert.InRange(speed5400, 548.0 * 0.97, 548.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf16Point5Ms()
    {
        // Best climb speed ~241 km/h IAS (67 m/s).
        double climb = ClimbRate(Load(), 0.0, 67.0);
        Assert.InRange(climb, 16.5 * 0.95, 16.5 * 1.05);
    }

    [Fact]
    public void CleanAndButterflyFlapStalls_AndTurnRadiusAdvantage_MatchHistoricalHayabusa()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.36; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));

        double cleanStallMs = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax));
        double flapStallMs = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * (clMax + d.ClFlapsPerUnit)));
        double cleanStallKmh = cleanStallMs * KmhPerMs;
        double flapStallKmh = flapStallMs * KmhPerMs;

        Assert.InRange(cleanStallKmh, 115.0 * 0.95, 115.0 * 1.05);
        Assert.InRange(flapStallKmh, 98.0 * 0.95, 98.0 * 1.05);

        // Butterfly combat flaps reduce stall speed by >= 14 km/h and tighten instantaneous turn radius substantially at 250 km/h.
        Assert.True(cleanStallKmh - flapStallKmh >= 14.0);
        double vCombat = 250.0 / KmhPerMs;
        double qCombat = 0.5 * rho * vCombat * vCombat;
        double nClean = qCombat * d.WingAreaM2 * clMax / (TestMassKg * Isa.Gravity);
        double nButterfly = qCombat * d.WingAreaM2 * (clMax + 0.5 * d.ClFlapsPerUnit) / (TestMassKg * Isa.Gravity);
        Assert.True(nButterfly > nClean * 1.14, $"Butterfly combat flaps must materially increase turn G authority ({nClean:F2} g -> {nButterfly:F2} g).");
    }

    [Fact]
    public void StepLoop_ZeroAllocations_ViaAllocationProbe()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2500.0, 115.0));
        Controls ctrl = new(0.0, 0.0, 0.0, 0.85, 0.0, 0.0, 1.0);
        for (int i = 0; i < 60; i++) sim.Step(ctrl, 1.0 / 240.0);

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
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double lo = 30.0, hi = 210.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double aLo = -0.1, aHi = 0.34;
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

    private static double ClimbRate(AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double aLo = -0.1, aHi = 0.34;
        for (int j = 0; j < 60; j++)
        {
            double m = 0.5 * (aLo + aHi);
            if (d.Table!.ClAt(m) < cl) aLo = m; else aHi = m;
        }
        double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(0.5 * (aLo + aHi)) + d.CdRadiator);
        double thrust = DeterministicMath.Clamp(power / speedMs, 0.0, cap);
        return (thrust - drag) * speedMs / weight;
    }
}
