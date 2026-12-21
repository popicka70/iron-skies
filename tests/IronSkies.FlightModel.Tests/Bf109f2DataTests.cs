using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the single-engine Messerschmitt Bf 109 F-2 "Friedrich" (1941,
/// Daimler-Benz DB 601N inverted V-12, 1x 15 mm MG 151/15 motorcannon + 2x 7.92 mm MG 17).
/// Targets are published historical performance anchors (see
/// game/assets/aircraft/bf109-f2/validation.md).
/// </summary>
public sealed class Bf109f2DataTests
{
    private const double TestMassKg = 2730.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "bf109-f2"));

    [Fact]
    public void Definition_IsTheSleekBf109F2WithDb601NAndMg151_15()
    {
        AircraftDefinition d = Load();

        Assert.Equal("bf109-f2", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(9.92, d.WingSpanM, 0.01);
        Assert.Equal(16.05, d.WingAreaM2, 0.01);
        Assert.Equal(2140.0, d.EmptyMassKg, 0.1);
        Assert.Equal(296.0, d.FuelMassKg, 0.1);
        Assert.Equal(2730.0, d.MassKg, 0.1);
        Assert.Equal(3, d.Weapons.Length);
        Assert.Equal("MG 151/15", d.Weapons[0].Name);
        Assert.Equal(200, d.Weapons[0].Ammo);
        Assert.Equal(500, d.Weapons[1].Ammo);
        Assert.Equal(500, d.Weapons[2].Ammo);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(0.532, d.PropellerGearRatio, 0.001);
        Assert.Equal(1159.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0), 100.0);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinFourPercentOf528Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 528.0 * 0.96, 528.0 * 1.04);
    }

    [Fact]
    public void MaxLevelSpeed_At4900Metres_IsWithinFourPercentOf615Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4900.0) * KmhPerMs;
        Assert.InRange(speed, 615.0 * 0.96, 615.0 * 1.04);
    }

    [Fact]
    public void InitialClimb_IsWithinTenPercentOf19Point0MsEmergency()
    {
        double climb = ClimbRate(Load(), 0.0, 74.0);
        Assert.InRange(climb, 19.0 * 0.90, 19.0 * 1.10);
    }

    [Fact]
    public void CleanStall_At2730Kg_IsWithinEightPercentOf155Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 155.0 * 0.92, 155.0 * 1.08);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altitudeMeters)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double power = TotalPowerWatts(d, altitudeMeters);
        double thrustCap = TotalStaticThrust(d);
        double lo = 30.0;
        double hi = 240.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = AlphaForLift(d.Table!, cl);
            double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
            double thrust = DeterministicMath.Clamp(power / v, 0.0, thrustCap);
            if (thrust > drag) lo = v;
            else hi = v;
        }
        return 0.5 * (lo + hi);
    }

    private static double ClimbRate(AircraftDefinition d, double altitudeMeters, double tasMs)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double qbar = 0.5 * atm.DensityKgM3 * tasMs * tasMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double alpha = AlphaForLift(d.Table!, cl);
        double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
        double thrust = DeterministicMath.Clamp(TotalPowerWatts(d, altitudeMeters) / tasMs, 0.0, TotalStaticThrust(d));
        return (thrust - drag) * tasMs / weight;
    }

    private static double TotalPowerWatts(AircraftDefinition d, double altitudeMeters)
    {
        double total = 0.0;
        foreach (EngineDefinition e in d.EngineUnits)
        {
            total += e.EnginePower!.PowerWattsAt(altitudeMeters) * e.PropellerEfficiency;
        }
        return total;
    }

    private static double TotalStaticThrust(AircraftDefinition d)
    {
        double total = 0.0;
        foreach (EngineDefinition e in d.EngineUnits) total += e.MaxStaticThrustN;
        return total;
    }

    private static double AlphaForLift(AeroTable table, double targetCl)
    {
        double lo = -0.1;
        double hi = 0.3;
        for (int i = 0; i < 60; i++)
        {
            double mid = 0.5 * (lo + hi);
            if (table.ClAt(mid) < targetCl) lo = mid;
            else hi = mid;
        }
        return 0.5 * (lo + hi);
    }

    private static double MaxCl(AeroTable table)
    {
        double max = double.MinValue;
        for (double a = 0.0; a <= 0.35; a += 0.002)
        {
            max = System.Math.Max(max, table.ClAt(a));
        }
        return max;
    }

    private static double StallSpeedKmh(AircraftDefinition d, double clMax, double massKg)
    {
        double rho = Isa.Sample(0.0).DensityKgM3;
        return System.Math.Sqrt(2.0 * massKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
    }
}
