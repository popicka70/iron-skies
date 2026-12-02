using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the single-engine Hawker Typhoon Mk Ib. Targets are the
/// published A&amp;AEE/AFDU and Pilot's Notes anchors (see
/// game/assets/aircraft/typhoon-1b/validation.md); the aero table is an
/// engineering estimate, so these are regression bands around the measured
/// data-model result.
/// </summary>
public sealed class TyphoonDataTests
{
    private const double TestMassKg = 5171.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "typhoon-1b"));

    [Fact]
    public void Definition_IsTheTyphoonIbAirframeWithOneSabre()
    {
        AircraftDefinition d = Load();

        Assert.Equal("typhoon-1b", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(12.674, d.WingSpanM, 0.01);
        Assert.Equal(25.92, d.WingAreaM2, 0.01);
        Assert.Equal(5171.0, d.EmptyMassKg + d.FuelMassKg, 0.1);
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(0.62, d.OswaldEfficiency, 0.001);
    }

    [Fact]
    public void MaxLevelSpeed_At3810Metres_IsWithinThreePercentOf679Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 3810.0) * KmhPerMs;
        Assert.InRange(speed, 679.0 * 0.97, 679.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf637Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 637.0 * 0.97, 637.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At5791Metres_IsWithinThreePercentOf663Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 5791.0) * KmhPerMs;
        Assert.InRange(speed, 663.0 * 0.97, 663.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_IsWithinFivePercentOfFourteenPointTwo()
    {
        double climb = ClimbRate(Load(), 0.0, 92.0);
        Assert.InRange(climb, 14.2 * 0.95, 14.2 * 1.05);
    }

    [Fact]
    public void ClimbAt3000Metres_IsWithinFivePercentOfThirteen()
    {
        double climb = ClimbRate(Load(), 3000.0, 100.0);
        Assert.InRange(climb, 13.0 * 0.95, 13.0 * 1.05);
    }

    [Fact]
    public void ClimbAt6000Metres_IsWithinFivePercentOfNinePointFive()
    {
        double climb = ClimbRate(Load(), 6000.0, 110.0);
        Assert.InRange(climb, 9.5 * 0.95, 9.5 * 1.05);
    }

    [Fact]
    public void CleanStall_At5171Kg_IsWithinFivePercentOf142Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 142.0 * 0.95, 142.0 * 1.05);
    }

    [Fact]
    public void LiftLimitedTurn_AtSeaLevel280Kmh_IsRecorded()
    {
        // The published Typhoon figure is a sustained turn, which the simple
        // power model does not reproduce; this is the lift-limited instantaneous
        // turn at CLmax and is recorded as a regression band, not a target.
        AircraftDefinition d = Load();
        double speed = 280.0 / KmhPerMs;
        AtmosphereSample atm = Isa.Sample(0.0);
        double qbar = 0.5 * atm.DensityKgM3 * speed * speed;
        double clOneG = TestMassKg * Isa.Gravity / (qbar * d.WingAreaM2);
        double loadFactor = MaxCl(d.Table!) / clOneG;
        double rate = Isa.Gravity * DeterministicMath.Sqrt(loadFactor * loadFactor - 1.0) / speed;
        double period = 2.0 * System.Math.PI / rate;
        Assert.InRange(period, 13.0, 18.0);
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
