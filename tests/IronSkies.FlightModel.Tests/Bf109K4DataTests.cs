using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the single-engine Fw 190 A-8. Targets are the Focke-Wulf
/// Flugleistungen sheets and the Langenhagen Flugbericht (see
/// game/assets/aircraft/fw190-a8/validation.md); the aero table is an engineering
/// estimate, so these are regression bands around the measured data-model result.
/// </summary>
public sealed class Bf109K4DataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 3362.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "bf109-k4"));

    [Fact]
    public void Definition_IsTheK4AirframeWithOneDb605Db()
    {
        AircraftDefinition d = Load();

        Assert.Equal("bf109-k4", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(9.92, d.WingSpanM, 0.01);
        Assert.Equal(16.08, d.WingAreaM2, 0.01);
        Assert.Equal(3362.0, d.EmptyMassKg + d.FuelMassKg, 0.1);
        Assert.Equal(3, d.Weapons.Length);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(0.55, d.OswaldEfficiency, 0.001);
    }

    [Fact]
    public void MaxLevelSpeed_At7500Metres_IsWithinThreePercentOf710Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 7500.0) * KmhPerMs;
        Assert.InRange(speed, 710.0 * 0.97, 710.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf599Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 599.0 * 0.97, 599.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_IsWithinFivePercentOfTwentyPointFive()
    {
        double climb = ClimbRate(Load(), 0.0, 95.0);
        Assert.InRange(climb, 20.5 * 0.95, 20.5 * 1.05);
    }

    [Fact]
    public void ClimbAt3000Metres_IsWithinFivePercentOfSeventeenPointFive()
    {
        double climb = ClimbRate(Load(), 3000.0, 105.0);
        Assert.InRange(climb, 17.5 * 0.95, 17.5 * 1.05);
    }

    [Fact]
    public void ClimbAt6000Metres_IsWithinFivePercentOfThirteenPointFour()
    {
        double climb = ClimbRate(Load(), 6000.0, 115.0);
        Assert.InRange(climb, 13.4 * 0.95, 13.4 * 1.05);
    }

    [Fact]
    public void CleanStall_At3362Kg_IsWithinFivePercentOf170Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 170.0 * 0.95, 170.0 * 1.05);
    }

    // The published 24.0 s at 270 km/h is a sustained (thrust-limited) turn;
    // this helper is the lift-limited (CLmax) turn, which is 20.8 s. The
    // difference is recorded in validation.md and the turn is not a gate.
    [Fact]
    public void LiftLimitedTurn_AtSeaLevel270Kmh_Is20Point8Seconds()
    {
        AircraftDefinition d = Load();
        double speed = 270.0 / KmhPerMs;
        AtmosphereSample atm = Isa.Sample(0.0);
        double qbar = 0.5 * atm.DensityKgM3 * speed * speed;
        double clOneG = TestMassKg * Isa.Gravity / (qbar * d.WingAreaM2);
        double loadFactor = MaxCl(d.Table!) / clOneG;
        double rate = Isa.Gravity * DeterministicMath.Sqrt(loadFactor * loadFactor - 1.0) / speed;
        double period = 2.0 * System.Math.PI / rate;
        Assert.InRange(period, 20.8 * 0.95, 20.8 * 1.05);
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
