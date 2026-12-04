using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the twin-Allison P-38J-25. Targets: 414 mph (666 km/h) at
/// 25,000 ft on 1,425 hp/54 inHg military power (P-38H/J/L Pilot's Flight
/// Operating Instructions, via the type data sheet), 12.8 m/s military climb at
/// sea level and 9.4 m/s at 6,000 m (IL-2 P-38J-25 museum data, used as the
/// public military-power anchor because the sim has no WEP mode), and the
/// 115 mph clean stall. The aero table is an estimate; these are regression
/// bands around the data-model result, as for Fw190DataTests.
/// </summary>
public sealed class P38jDataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 7938.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "p38j"));

    [Fact]
    public void Definition_IsTheP38JWithTwoCounterRotatingAllisons()
    {
        AircraftDefinition d = Load();

        Assert.Equal("p38j", d.Id);
        Assert.Equal(2, d.EngineCount);
        Assert.Equal(15.85, d.WingSpanM, 0.01);
        Assert.Equal(30.43, d.WingAreaM2, 0.01);
        Assert.Equal(7938.0, d.EmptyMassKg + d.FuelMassKg, 0.1);
        Assert.Equal(5, d.Weapons.Length);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(EngineRotation.CounterClockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[1].Rotation);
    }

    [Fact]
    public void MaxLevelSpeed_At7620Metres_IsWithinThreePercentOf666Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 7620.0) * KmhPerMs;
        Assert.InRange(speed, 666.0 * 0.97, 666.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinFivePercentOf540Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 540.0 * 0.95, 540.0 * 1.05);
    }

    [Fact]
    public void InitialClimb_IsWithinFivePercentOfTwelvePointEight()
    {
        double climb = ClimbRate(Load(), 0.0, 105.0);
        Assert.InRange(climb, 12.8 * 0.95, 12.8 * 1.05);
    }

    [Fact]
    public void ClimbAt3000Metres_IsWithinFivePercentOfElevenPointFive()
    {
        double climb = ClimbRate(Load(), 3000.0, 125.0);
        Assert.InRange(climb, 11.5 * 0.95, 11.5 * 1.05);
    }

    [Fact]
    public void ClimbAt6000Metres_IsWithinFivePercentOfNinePointFour()
    {
        double climb = ClimbRate(Load(), 6000.0, 140.0);
        Assert.InRange(climb, 9.4 * 0.95, 9.4 * 1.05);
    }

    [Fact]
    public void CleanStall_At7938Kg_IsWithinFivePercentOf185Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 185.0 * 0.95, 185.0 * 1.05);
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
        double hi = 0.28;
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
