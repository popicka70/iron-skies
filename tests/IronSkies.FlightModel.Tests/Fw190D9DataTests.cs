using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the single-engine Fw 190 D-9. Targets are the Focke-Wulf
/// Kennblatt / Rechlin figures quoted in
/// game/assets/aircraft/fw190-d9/validation.md; the aero table is an engineering
/// estimate, so these are regression bands around the measured data-model result.
/// </summary>
public sealed class Fw190D9DataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 4270.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "fw190-d9"));

    [Fact]
    public void Definition_IsTheD9AirframeWithOneJumo213()
    {
        AircraftDefinition d = Load();

        Assert.Equal("fw190-d9", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(10.50, d.WingSpanM, 0.01);
        Assert.Equal(18.30, d.WingAreaM2, 0.01);
        Assert.Equal(4270.0, d.EmptyMassKg + d.FuelMassKg, 0.1);
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(0.66, d.OswaldEfficiency, 0.001);
    }

    [Fact]
    public void MaxLevelSpeed_At6600Metres_IsWithinThreePercentOf685Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 6600.0) * KmhPerMs;
        Assert.InRange(speed, 685.0 * 0.97, 685.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf590Kmh()
    {
        // Secondary summaries quote 575-600 km/h at sea level on the same
        // 1.8/1.9 ata rating; 590 is the mid-point and the band is +-3 %.
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 590.0 * 0.97, 590.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_IsWithinFivePercentOfSeventeenMetresPerSecond()
    {
        double climb = ClimbRate(Load(), 0.0, 95.0);
        Assert.InRange(climb, 17.0 * 0.95, 17.0 * 1.05);
    }

    [Fact]
    public void TimeTo6000Metres_IsWithinFivePercentOfSixPointFiveMinutes()
    {
        double seconds = ClimbTime(Load(), 6000.0);
        Assert.InRange(seconds, 390.0 * 0.95, 390.0 * 1.05);
    }

    [Fact]
    public void CleanStall_At4270Kg_IsWithinFivePercentOf175Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 175.0 * 0.95, 175.0 * 1.05);
    }

    [Fact]
    public void SustainedTurn_AtSeaLevel280Kmh_IsUnderTwentySixSeconds()
    {
        AircraftDefinition d = Load();
        double speed = 280.0 / KmhPerMs;
        AtmosphereSample atm = Isa.Sample(0.0);
        double qbar = 0.5 * atm.DensityKgM3 * speed * speed;
        double clOneG = TestMassKg * Isa.Gravity / (qbar * d.WingAreaM2);
        double loadFactor = MaxCl(d.Table!) / clOneG;
        double rate = Isa.Gravity * DeterministicMath.Sqrt(loadFactor * loadFactor - 1.0) / speed;
        double period = 2.0 * System.Math.PI / rate;
        Assert.InRange(period, 18.5, 26.0);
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

    /// <summary>Integrate a 100 m/step climb at the type's best-climb speed.</summary>
    private static double ClimbTime(AircraftDefinition d, double targetMeters)
    {
        double time = 0.0;
        for (double h = 0.0; h < targetMeters; h += 100.0)
        {
            double speed = 95.0 + 0.0045 * h;
            time += 100.0 / ClimbRate(d, h, speed);
        }

        return time;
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
