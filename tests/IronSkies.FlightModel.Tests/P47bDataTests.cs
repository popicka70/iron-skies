using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the single-engine Republic P-47B Thunderbolt (razorback,
/// R-2800-21 2,000 hp military rating with GE C-1 turbosupercharger, no WEP).
/// Targets are the published Republic/USAAF performance anchors (see
/// game/assets/aircraft/p47b/validation.md); the aero table is an engineering
/// estimate, so these are regression bands around the measured data-model result.
/// </summary>
public sealed class P47bDataTests
{
    private const double TestMassKg = 5482.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "p47b"));

    [Fact]
    public void Definition_IsTheP47BAirframeWithOneDryR2800_21()
    {
        AircraftDefinition d = Load();

        Assert.Equal("p47b", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(12.42, d.WingSpanM, 0.01);
        Assert.Equal(27.87, d.WingAreaM2, 0.01);
        Assert.Equal(4082.0, d.EmptyMassKg, 0.1);
        Assert.Equal(830.0, d.FuelMassKg, 0.1);
        Assert.Equal(5482.0, d.MassKg, 0.1);
        Assert.Equal(8, d.Weapons.Length);
        Assert.All(d.Weapons, w => Assert.Equal(350, w.Ammo));
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(0.56, d.OswaldEfficiency, 0.001);
        // R-2800-21 dry military rating: 52 inHg (< 55 inHg WEP over-boost threshold), 2,000 hp.
        Assert.Equal(52.0, d.EngineUnits[0].MaxManifoldPressureInHg, 0.1);
        Assert.Equal(2000.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0), 100.0);
    }

    [Fact]
    public void MaxLevelSpeed_At8473Metres_IsWithinThreePercentOf690Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 8473.0) * KmhPerMs;
        Assert.InRange(speed, 690.0 * 0.97, 690.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf547Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 547.0 * 0.97, 547.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At6096Metres_IsWithinThreePercentOf655Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 6096.0) * KmhPerMs;
        Assert.InRange(speed, 655.0 * 0.97, 655.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_IsWithinFivePercentOfFifteenPointTwo()
    {
        double climb = ClimbRate(Load(), 0.0, 80.0);
        Assert.InRange(climb, 15.2 * 0.95, 15.2 * 1.05);
    }

    [Fact]
    public void ClimbAt4572Metres_IsWithinFivePercentOfTwelvePointSeven()
    {
        double climb = ClimbRate(Load(), 4572.0, 105.0);
        Assert.InRange(climb, 12.7 * 0.95, 12.7 * 1.05);
    }

    [Fact]
    public void ClimbAt6096Metres_IsWithinFivePercentOfElevenPointThree()
    {
        double climb = ClimbRate(Load(), 6096.0, 85.0);
        Assert.InRange(climb, 11.3 * 0.95, 11.3 * 1.05);
    }

    [Fact]
    public void CleanStall_At5482Kg_IsWithinFivePercentOf170Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 170.0 * 0.95, 170.0 * 1.05);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altitudeMeters)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double power = TotalPowerWatts(d, altitudeMeters);
        double thrustCap = TotalStaticThrust(d);
        double lo = 30.0;
        double hi = 260.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = AlphaForLift(d.Table!, cl);
            double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
            double thrust = DeterministicMath.Clamp(power / v, 0.0, thrustCap);
            if (thrust > drag)
            {
                lo = v;
            }
            else
            {
                hi = v;
            }
        }

        return 0.5 * (lo + hi);
    }

    private static double ClimbRate(AircraftDefinition d, double altitudeMeters, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double alpha = AlphaForLift(d.Table!, cl);
        double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
        double thrust = DeterministicMath.Clamp(
            TotalPowerWatts(d, altitudeMeters) / speedMs, 0.0, TotalStaticThrust(d));
        return (thrust - drag) * speedMs / weight;
    }

    private static double TotalPowerWatts(AircraftDefinition d, double altitudeMeters)
    {
        double power = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            power += (engine.EnginePower?.PowerWattsAt(altitudeMeters) ?? 0.0)
                * engine.PropellerEfficiency;
        }

        return power;
    }

    private static double TotalStaticThrust(AircraftDefinition d)
    {
        double thrust = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            thrust += engine.MaxStaticThrustN;
        }

        return thrust;
    }

    private static double StallSpeedKmh(AircraftDefinition d, double clMax, double massKg) =>
        DeterministicMath.Sqrt(
            2.0 * massKg * Isa.Gravity
            / (Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * clMax)) * KmhPerMs;

    private static double MaxCl(AeroTable table)
    {
        double max = double.MinValue;
        for (double alpha = table.MinAlphaRad; alpha <= table.MaxAlphaRad; alpha += 0.001)
        {
            max = System.Math.Max(max, table.ClAt(alpha));
        }

        return max;
    }

    private static double AlphaForLift(AeroTable table, double cl)
    {
        double lo = -0.20;
        double hi = 0.35;
        for (int i = 0; i < 70; i++)
        {
            double mid = 0.5 * (lo + hi);
            if (table.ClAt(mid) < cl)
            {
                lo = mid;
            }
            else
            {
                hi = mid;
            }
        }

        return 0.5 * (lo + hi);
    }
}
