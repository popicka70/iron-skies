using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data &amp; performance calibration tests for the Fiat CR.42 Falco (Spec 0201):
/// Fiat A.74 RC.38 14-cylinder twin-row air-cooled radial (770 hp SL / 840 hp @ 3,800 m),
/// Fiat-Hamilton 3D.41-1 2.90 m 3-blade constant-speed propeller, unequal-span sesquiplane
/// (9.70 m upper / 6.50 m lower, 22.40 m2 area), fixed spatted cantilever undercarriage,
/// flapless fabric-covered airframe (GeodeticFabric), 2x 12.7 mm Breda-SAFAT (400 rpg sync),
/// and 2x 50 kg / 2x 100 kg underwing bomb loadouts.
/// </summary>
public sealed class Cr42DataTests
{
    private const double TestMassKg = 2295.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "cr42");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheFiatCr42FalcoWithA74RadialAndItalianArmament()
    {
        AircraftDefinition d = Load();

        Assert.Equal("cr42", d.Id);
        Assert.Equal("Fiat CR.42 Falco", d.DisplayName);
        Assert.Equal(AircraftNationality.Italy, AircraftFactionResolver.ResolveNationality(d.Id));
        Assert.True(AircraftFactionResolver.IsAxisAircraft(d.Id));

        // Verify post-Armistice ICBAF co-belligerent switch works cleanly alongside default Axis.
        MissionDate preArmistice = new(1940, 11, 11);
        MissionDate postArmistice = new(1944, 6, 15);
        Assert.Equal(AaaFaction.Axis, AircraftFactionResolver.ResolveAaaFactionForMission(d.Id, preArmistice, coBelligerentItalianAllied: true));
        Assert.Equal(AaaFaction.Allied, AircraftFactionResolver.ResolveAaaFactionForMission(d.Id, postArmistice, coBelligerentItalianAllied: true));
        Assert.Equal(AaaFaction.Axis, AircraftFactionResolver.ResolveAaaFactionForMission(d.Id, postArmistice, coBelligerentItalianAllied: false));

        Assert.Equal(1, d.EngineCount);
        Assert.Equal(9.70, d.WingSpanM, 0.02);
        Assert.Equal(22.40, d.WingAreaM2, 0.05);
        Assert.Equal(1720.0, d.EmptyMassKg, 0.5);
        Assert.Equal(331.0, d.FuelMassKg, 0.5);
        Assert.Equal(2295.0, d.MassKg, 0.5);
        Assert.Equal(CoolingType.AirRadial, d.EngineUnits[0].CoolingType);
        Assert.Equal(0.655, d.PropellerGearRatio, 0.002);
        Assert.Equal(0.0, d.ClFlapsPerUnit, 0.001);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.All(d.GearLegs, g => Assert.False(g.Retractable));
        Assert.True(d.VneIasMs * KmhPerMs >= 545.0);

        // Single-seat fighter crew manifest & GeodeticFabric structural archetype.
        CrewManifest manifest = CrewManifest.Build(
            d.Id,
            BombingSpecLoader.LoadFromDirectory(Dir()),
            GunnerLoader.LoadFromDirectory(Dir()));
        Assert.Equal(1, manifest.StationCount);
        Assert.False(manifest[0].RequiresLeavingPilotSeat);
        Assert.Equal(StructuralArchetype.GeodeticFabric, d.StructuralArchetype);

        // Self-sealing fuselage fuel tanks and zero fire extinguishers.
        Assert.NotNull(d.FuelTanks);
        Assert.Equal(2, d.FuelTanks!.Length);
        Assert.All(d.FuelTanks!, t => Assert.True(t.SelfSealing));
        Assert.Equal(ExtinguisherType.None, d.ExtinguisherType);
        Assert.Equal(0, d.ExtinguisherCharges);

        // 2x 12.7 mm Breda-SAFAT (400 rpg synchronized).
        Assert.Equal(2, d.Weapons.Length);
        Assert.All(d.Weapons, w =>
        {
            Assert.Equal("it-127-breda-safat", w.BeltId);
            Assert.Equal(400, w.Ammo);
            Assert.True(w.Synchronized);
        });

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        Assert.Contains(loadouts, l => l.Name == "2x50kg");
        Assert.Contains(loadouts, l => l.Name == "2x100kg");
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf342Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 342.0 * 0.97, 342.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At5300Metres_IsWithinThreePercentOf430Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 5300.0) * KmhPerMs;
        Assert.InRange(speed, 430.0 * 0.97, 430.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf11Point8Ms()
    {
        // Best climb speed ~220 km/h IAS (61 m/s).
        double climb = ClimbRate(Load(), 0.0, 61.0);
        Assert.InRange(climb, 11.8 * 0.95, 11.8 * 1.05);
    }

    [Fact]
    public void CleanStallSpeed_At2295Kg_MatchesHistoricalSesquiplaneWingLoading()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        double cleanStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(cleanStall, 105.0 * 0.95, 105.0 * 1.05);
    }

    [Fact]
    public void StepLoop_ZeroAllocations_ViaAllocationProbe()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2500.0, 95.0));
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
        double lo = 25.0, hi = 180.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double aLo = -0.1, aHi = 0.35;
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
        double aLo = -0.1, aHi = 0.35;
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
