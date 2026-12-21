using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the Supermarine Spitfire Mk IIa (Battle of Britain 1940:
/// Rolls-Royce Merlin XII single-stage 1,175 hp, 3-blade Rotol, 8x .303 Browning).
/// </summary>
public sealed class SpitfireMk2aDataTests
{
    private const double TestMassKg = 2865.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk2a"));

    [Fact]
    public void Definition_IsTheSpitfireMk2aWithMerlinXiiAndEightBrownings()
    {
        AircraftDefinition d = Load();

        Assert.Equal("spitfire-mk2a", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(11.23, d.WingSpanM, 0.01);
        Assert.Equal(22.48, d.WingAreaM2, 0.01);
        Assert.Equal(2223.0, d.EmptyMassKg, 0.1);
        Assert.Equal(277.6, d.FuelMassKg, 0.1);
        Assert.Equal(2865.0, d.MassKg, 0.1);
        Assert.Equal(8, d.Weapons.Length);
        Assert.All(d.Weapons, w => Assert.Equal(350, w.Ammo));
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(1175.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(5330.0), 100.0);
    }

    [Fact]
    public void MaxLevelSpeed_At5330Metres_IsWithinFourPercentOf574Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 5330.0) * KmhPerMs;
        Assert.InRange(speed, 574.0 * 0.96, 574.0 * 1.04);
    }

    [Fact]
    public void CleanStall_At2865Kg_IsWithinEightPercentOf130Kmh()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        double stall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(stall, 130.0 * 0.92, 130.0 * 1.08);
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
            double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(0.5 * (aLo + aHi));
            double thrust = DeterministicMath.Clamp(power / v, 0.0, cap);
            if (thrust > drag) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi);
    }
}
