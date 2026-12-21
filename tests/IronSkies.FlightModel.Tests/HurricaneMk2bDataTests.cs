using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the Hawker Hurricane Mk IIb (1941 Day Fighter / Hurribomber:
/// Rolls-Royce Merlin XX 2-speed V-12, 3-blade Rotol, 12x .303 Browning Mk II).
/// </summary>
public sealed class HurricaneMk2bDataTests
{
    private const double TestMassKg = 3479.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "hurricane-mk2b"));

    [Fact]
    public void Definition_IsTheHurricaneMk2bWithMerlinXxAndTwelveBrownings()
    {
        AircraftDefinition d = Load();

        Assert.Equal("hurricane-mk2b", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(12.19, d.WingSpanM, 0.01);
        Assert.Equal(23.92, d.WingAreaM2, 0.01);
        Assert.Equal(2606.0, d.EmptyMassKg, 0.1);
        Assert.Equal(317.0, d.FuelMassKg, 0.1);
        Assert.Equal(3479.0, d.MassKg, 0.1);
        Assert.Equal(12, d.Weapons.Length);
        Assert.All(d.Weapons, w => Assert.Equal(330, w.Ammo));
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(1280.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0), 100.0);
        Assert.Equal(1185.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(6400.0), 100.0);
    }

    [Fact]
    public void MaxLevelSpeed_At6400Metres_IsWithinFourPercentOf545Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 6400.0) * KmhPerMs;
        Assert.InRange(speed, 545.0 * 0.96, 545.0 * 1.04);
    }

    [Fact]
    public void CleanStall_At3479Kg_IsWithinEightPercentOf143Kmh()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        double stall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(stall, 143.0 * 0.92, 143.0 * 1.08);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double lo = 30.0, hi = 220.0;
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
}
