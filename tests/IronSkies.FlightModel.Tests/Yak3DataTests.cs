using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the single-engine Yakovlev Yak-3 lightweight fighter (1944,
/// Klimov VK-105PF2 liquid-cooled V-12, 1x 20 mm ShVAK hub cannon + 2x 12.7 mm
/// Berezin UBS synchronized cowl MGs). Targets are published NII VVS trial anchors
/// (see game/assets/aircraft/yak3/validation.md).
/// </summary>
public sealed class Yak3DataTests
{
    private const double TestMassKg = 2660.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "yak3"));

    [Fact]
    public void Definition_IsTheLightweightYak3WithVk105Pf2ShvakAndTwinUbs()
    {
        AircraftDefinition d = Load();

        Assert.Equal("yak3", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(9.20, d.WingSpanM, 0.01);
        Assert.Equal(14.85, d.WingAreaM2, 0.01);
        Assert.Equal(2105.0, d.EmptyMassKg, 0.1);
        Assert.Equal(272.0, d.FuelMassKg, 0.1);
        Assert.Equal(2660.0, d.MassKg, 0.1);
        Assert.Equal(3, d.Weapons.Length);
        Assert.Equal("20 mm ShVAK", d.Weapons[0].Name);
        Assert.Equal(120, d.Weapons[0].Ammo);
        Assert.Equal("vvs-shvak", d.Weapons[0].BeltId);
        Assert.Equal(150, d.Weapons[1].Ammo);
        Assert.Equal("vvs-ub-127", d.Weapons[1].BeltId);
        Assert.Equal(150, d.Weapons[2].Ammo);
        Assert.Equal("vvs-ub-127", d.Weapons[2].BeltId);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(0.59, d.PropellerGearRatio, 0.001);
        Assert.Equal(1223.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0), 100.0);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf567Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 567.0 * 0.97, 567.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At4100Metres_IsWithinThreePercentOf646Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4100.0) * KmhPerMs;
        Assert.InRange(speed, 646.0 * 0.97, 646.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_IsWithinFivePercentOf18Point9Ms()
    {
        double climb = ClimbRate(Load(), 0.0, 75.0);
        Assert.InRange(climb, 18.9 * 0.95, 18.9 * 1.05);
    }

    [Fact]
    public void CleanStall_At2660Kg_IsWithinFivePercentOf148Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 148.0 * 0.95, 148.0 * 1.05);
    }

    [Fact]
    public void Sustained360Turn_At1000Metres_IsWithinPublished17To18sBand()
    {
        AircraftDefinition d = Load();
        double turnSec = BestSustainedTurnSeconds(d, 1000.0);
        Assert.InRange(turnSec, 16.0, 19.5);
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

    private static double BestSustainedTurnSeconds(AircraftDefinition d, double altitudeMeters)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double power = TotalPowerWatts(d, altitudeMeters);
        double thrustCap = TotalStaticThrust(d);
        double best = double.MaxValue;
        for (double vKmh = 230.0; vKmh <= 440.0; vKmh += 2.0)
        {
            double v = vKmh / KmhPerMs;
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double thrust = DeterministicMath.Clamp(power / v, 0.0, thrustCap);
            double lo = 0.0;
            double hi = 16.5 * System.Math.PI / 180.0;
            if (qbar * d.WingAreaM2 * d.Table!.CdAt(lo) > thrust)
            {
                continue;
            }
            for (int i = 0; i < 40; i++)
            {
                double mid = 0.5 * (lo + hi);
                if (qbar * d.WingAreaM2 * d.Table.CdAt(mid) <= thrust) lo = mid;
                else hi = mid;
            }
            double cl = d.Table.ClAt(lo);
            double loadFactor = cl * qbar * d.WingAreaM2 / weight;
            if (loadFactor <= 1.01)
            {
                continue;
            }
            double omega = Isa.Gravity * System.Math.Sqrt(loadFactor * loadFactor - 1.0) / v;
            best = System.Math.Min(best, 2.0 * System.Math.PI / omega);
        }
        return best;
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
