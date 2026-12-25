using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data &amp; performance calibration tests for the Lavochkin La-7
/// (1944-1945 VVS Eastern Front late-war fighter: Shvetsov ASh-82FN 14-cyl twin-row radial,
/// 3-blade VISh-105V 3.10 m propeller, aerodynamic cleanup with wing-root carburettor intake
/// and aft belly oil cooler, 2x 20 mm ShVAK synchronised cowl cannons).
/// </summary>
public sealed class La7DataTests
{
    private const double TestMassKg = 3265.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "la7"));

    [Fact]
    public void Definition_IsTheLa7WithAsh82fnAndTwinShvak()
    {
        AircraftDefinition d = Load();

        Assert.Equal("la7", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(9.80, d.WingSpanM, 0.01);
        Assert.Equal(17.59, d.WingAreaM2, 0.01);
        Assert.Equal(2638.0, d.EmptyMassKg, 0.1);
        Assert.Equal(340.0, d.FuelMassKg, 0.1);
        Assert.Equal(3265.0, d.MassKg, 0.1);
        Assert.Equal(2, d.Weapons.Length);
        Assert.All(d.Weapons, w =>
        {
            Assert.Equal(200, w.Ammo);
            Assert.Equal(800.0, w.MuzzleVelocityMs, 0.1);
            Assert.Equal("vvs-shvak", w.BeltId);
            Assert.True(w.Synchronized);
        });
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(0.6875, d.PropellerGearRatio, 0.001);
        Assert.Equal(1850.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0), 100.0);
        Assert.InRange(d.EngineUnits[0].EnginePower!.PowerWattsAt(1650.0), 1600.0 * 745.7, 1700.0 * 745.7);
        Assert.Equal(1460.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(4650.0), 100.0);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf600Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 600.0 * 0.97, 600.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At6000Metres_IsWithinThreePercentOf668Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 6000.0) * KmhPerMs;
        Assert.InRange(speed, 668.0 * 0.97, 668.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf19Point3Ms()
    {
        // NII VVS state trials best climb speed: ~280-290 km/h IAS (80 m/s).
        double climb = ClimbRate(Load(), 0.0, 80.0);
        Assert.InRange(climb, 19.3 * 0.95, 19.3 * 1.05);
    }

    [Fact]
    public void CleanStall_At3265Kg_IsWithinFivePercentOf158Kmh()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        double stall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(stall, 158.0 * 0.95, 158.0 * 1.05);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double lo = 35.0, hi = 240.0;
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
