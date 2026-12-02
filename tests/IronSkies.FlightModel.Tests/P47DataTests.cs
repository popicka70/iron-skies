using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the single-engine P-47D-25. Targets are the published
/// Republic/USAAF performance anchors (see
/// game/assets/aircraft/p47d-25/validation.md); the aero table is an engineering
/// estimate, so these are regression bands around the measured data-model result.
/// </summary>
public sealed class P47DataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 6123.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "p47d-25"));

    [Fact]
    public void Definition_IsTheD25AirframeWithOneR2800()
    {
        AircraftDefinition d = Load();

        Assert.Equal("p47d-25", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(12.42, d.WingSpanM, 0.01);
        Assert.Equal(27.87, d.WingAreaM2, 0.01);
        Assert.Equal(6123.0, d.EmptyMassKg + d.FuelMassKg, 0.1);
        Assert.Equal(8, d.Weapons.Length);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(0.58, d.OswaldEfficiency, 0.001);
    }

    [Fact]
    public void MaxLevelSpeed_At9144Metres_IsWithinThreePercentOf690Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 9144.0) * KmhPerMs;
        Assert.InRange(speed, 690.0 * 0.97, 690.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf563Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 563.0 * 0.97, 563.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At6096Metres_IsWithinThreePercentOf676Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 6096.0) * KmhPerMs;
        Assert.InRange(speed, 676.0 * 0.97, 676.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_IsWithinFivePercentOfSixteenPointThree()
    {
        double climb = ClimbRate(Load(), 0.0, 80.0);
        Assert.InRange(climb, 16.3 * 0.95, 16.3 * 1.05);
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
    public void CleanStall_At6123Kg_IsWithinFivePercentOf169Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 169.0 * 0.95, 169.0 * 1.05);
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
