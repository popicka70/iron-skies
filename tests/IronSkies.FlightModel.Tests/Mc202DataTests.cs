using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data &amp; performance calibration tests for the Macchi C.202 Folgore (Spec 0199):
/// Alfa Romeo RA.1000 RC.41-I Monsone (licence-built Daimler-Benz DB 601Aa inverted-V12,
/// 1,175 PS takeoff / 1,075 PS @ 4,000 m, liquid-cooled glycol 95 kPa pressurized loop),
/// Piaggio P.1001 3.05 m 3-blade CW constant-speed propeller, 10.58 m asymmetric Castoldi
/// wingspan (+20 cm port wing), 16.82 m2 wing area, 2x 12.7 mm Breda-SAFAT (400 rpg sync) +
/// 2x 7.7 mm Breda-SAFAT (500 rpg wing), and 2x 50 kg / 2x 100 kg underwing loadouts.
/// </summary>
public sealed class Mc202DataTests
{
    private const double TestMassKg = 2930.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "mc202");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheMacchiC202FolgoreWithRa1000AndItalianArmament()
    {
        AircraftDefinition d = Load();

        Assert.Equal("mc202", d.Id);
        Assert.Equal("Macchi C.202 Folgore", d.DisplayName);
        Assert.Equal(AircraftNationality.Italy, AircraftFactionResolver.ResolveNationality(d.Id));
        Assert.True(AircraftFactionResolver.IsAxisAircraft(d.Id));

        // Verify post-Armistice ICBAF co-belligerent switch works cleanly alongside default Axis.
        MissionDate preArmistice = new(1942, 10, 23);
        MissionDate postArmistice = new(1944, 6, 15);
        Assert.Equal(AaaFaction.Axis, AircraftFactionResolver.ResolveAaaFactionForMission(d.Id, preArmistice, coBelligerentItalianAllied: true));
        Assert.Equal(AaaFaction.Allied, AircraftFactionResolver.ResolveAaaFactionForMission(d.Id, postArmistice, coBelligerentItalianAllied: true));
        Assert.Equal(AaaFaction.Axis, AircraftFactionResolver.ResolveAaaFactionForMission(d.Id, postArmistice, coBelligerentItalianAllied: false));

        Assert.Equal(1, d.EngineCount);
        Assert.Equal(10.58, d.WingSpanM, 0.02);
        Assert.Equal(16.82, d.WingAreaM2, 0.02);
        Assert.Equal(2350.0, d.EmptyMassKg, 0.5);
        Assert.Equal(310.0, d.FuelMassKg, 0.5);
        Assert.Equal(2930.0, d.MassKg, 0.5);
        Assert.Equal(CoolingType.Liquid, d.EngineUnits[0].CoolingType);
        Assert.Equal(95.0, d.CoolantCapPressureKpa, 1.0);
        Assert.Equal(0.645, d.PropellerGearRatio, 0.002);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.True(d.VneIasMs * KmhPerMs >= 740.0);

        // Self-sealing Semape fuel tanks and zero fire extinguishers.
        Assert.NotNull(d.FuelTanks);
        Assert.All(d.FuelTanks!, t => Assert.True(t.SelfSealing));
        Assert.Equal(ExtinguisherType.None, d.ExtinguisherType);
        Assert.Equal(0, d.ExtinguisherCharges);

        // 2x 12.7 mm Breda-SAFAT (400 rpg sync) + 2x 7.7 mm Breda-SAFAT (500 rpg wing).
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(2, d.Weapons.Count(w => w.BeltId == "it-127-breda-safat" && w.Ammo == 400 && w.Synchronized));
        Assert.Equal(2, d.Weapons.Count(w => w.BeltId == "it-77-breda-safat" && w.Ammo == 500 && !w.Synchronized));

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        Assert.Contains(loadouts, l => l.Name == "2x50kg");
        Assert.Contains(loadouts, l => l.Name == "2x100kg");
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf500Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 500.0 * 0.97, 500.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At5600Metres_IsWithinThreePercentOf600Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 5600.0) * KmhPerMs;
        Assert.InRange(speed, 600.0 * 0.97, 600.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf18Point1Ms()
    {
        // Best climb speed ~270 km/h IAS (75 m/s).
        double climb = ClimbRate(Load(), 0.0, 75.0);
        Assert.InRange(climb, 18.1 * 0.95, 18.1 * 1.05);
    }

    [Fact]
    public void CleanAndLandingStalls_At2930Kg_MatchHistoricalWingLoading()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        double cleanStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        double flapStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * (clMax + d.ClFlapsPerUnit))) * KmhPerMs;
        Assert.InRange(cleanStall, 152.0 * 0.95, 152.0 * 1.05);
        Assert.InRange(flapStall, 130.0 * 0.95, 130.0 * 1.05);
    }

    [Fact]
    public void StepLoop_ZeroAllocations_ViaAllocationProbe()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2500.0, 125.0));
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
        double lo = 30.0, hi = 230.0;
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

    private static double ClimbRate(AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double aLo = -0.1, aHi = 0.3;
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
