using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the Yakovlev Yak-1 (1941-42 early-war Soviet Eastern Front fighter:
/// Klimov M-105PA 2-speed V-12, 3-blade VISh-61P, 1x 20 mm ShVAK + 2x 7.62 mm ShKAS).
/// </summary>
public sealed class Yak1DataTests
{
    private const double TestMassKg = 2895.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "yak1"));

    [Fact]
    public void Definition_IsTheYak1WithKlimovM105PaShvakAndTwinShkas()
    {
        AircraftDefinition d = Load();

        Assert.Equal("yak1", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(10.00, d.WingSpanM, 0.01);
        Assert.Equal(17.15, d.WingAreaM2, 0.01);
        Assert.Equal(2330.0, d.EmptyMassKg, 0.1);
        Assert.Equal(305.0, d.FuelMassKg, 0.1);
        Assert.Equal(2895.0, d.MassKg, 0.1);
        Assert.NotNull(d.FuelTanks);
        Assert.Equal(2, d.FuelTanks.Length);
        Assert.Equal(3, d.Weapons.Length);
        Assert.Equal(120, d.Weapons[0].Ammo);
        Assert.Equal(750, d.Weapons[1].Ammo);
        Assert.Equal(750, d.Weapons[2].Ammo);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(1035.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0), 100.0);
        Assert.Equal(1050.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(4000.0), 100.0);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf472Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 472.0 * 0.97, 472.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At4860Metres_IsWithinThreePercentOf569Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4860.0) * KmhPerMs;
        Assert.InRange(speed, 569.0 * 0.97, 569.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf14Point5Ms()
    {
        AircraftDefinition d = Load();
        double climb = BestClimbRateMs(d, 0.0);
        Assert.InRange(climb, 14.5 * 0.95, 14.5 * 1.05);
    }

    [Fact]
    public void CleanStall_At2895Kg_IsWithinFivePercentOf142Kmh()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        double stall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(stall, 142.0 * 0.95, 142.0 * 1.05);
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

    private static double BestClimbRateMs(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double engineWatts = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM);
        double engineRps = d.MaxRpm / 60.0;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double best = 0.0;
        for (double v = 55.0; v <= 105.0; v += 1.0)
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
            double jAdv = v / (engineRps * d.PropellerDiameterM);
            double eta = d.PropellerEfficiencySchedule is { } sched ? sched.EfficiencyAt(jAdv) : d.PropellerEfficiency;
            double thrust = DeterministicMath.Clamp(engineWatts * eta / v, 0.0, cap);
            double roc = (thrust - drag) * v / weight;
            if (roc > best) best = roc;
        }
        return best;
    }
}
