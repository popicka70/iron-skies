using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the single-engine Hawker Tempest V. Targets are the
/// published A&amp;AEE/AFDU and Pilot's Notes anchors (see
/// game/assets/aircraft/tempest-v/validation.md); the aero table is an
/// engineering estimate, so these are regression bands around the measured
/// data-model result.
/// </summary>
public sealed class TempestVDataTests
{
    private const double TestMassKg = 5171.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "tempest-v"));

    [Fact]
    public void Definition_IsTheTempestVAirframeWithOneSabre()
    {
        AircraftDefinition d = Load();

        Assert.Equal("tempest-v", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(12.50, d.WingSpanM, 0.01);
        Assert.Equal(28.06, d.WingAreaM2, 0.01);
        Assert.Equal(5171.0, d.EmptyMassKg + d.FuelMassKg, 0.1);
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(0.72, d.OswaldEfficiency, 0.001);
    }

    [Fact]
    public void FourHispanoMkV_At150RoundsPerGun_OnTheDrawnAxes()
    {
        AircraftDefinition d = Load();
        Assert.Equal(4, d.Weapons.Length);
        Assert.All(d.Weapons, w =>
        {
            Assert.Contains("Hispano Mk V", w.Name);
            Assert.Equal(150, w.Ammo);
            Assert.Equal(750.0, w.RoundsPerMinute, 0.1);
            Assert.Equal(840.0, w.MuzzleVelocityMs, 0.1);
            Assert.Equal(10.0, w.Damage, 0.1);
        });
        // The plan card puts the barrels at |x| 2.60 and 2.90 m; the inner
        // pair's forward station is 0.26 m behind the outer pair because the
        // wing leading edge sweeps back inboard.
        Assert.Equal(2, d.Weapons.Count(w => System.Math.Abs(w.MuzzleOffsetBody.Y) < 2.75));
        Assert.Equal(2, d.Weapons.Count(w => System.Math.Abs(w.MuzzleOffsetBody.Y) > 2.75));
        Assert.All(d.Weapons, w => Assert.InRange(w.MuzzleOffsetBody.X, 2.3, 2.8));
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf608Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 608.0 * 0.97, 608.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At2012Metres_IsWithinThreePercentOf661Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 2012.0) * KmhPerMs;
        Assert.InRange(speed, 661.0 * 0.97, 661.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At5608Metres_IsWithinThreePercentOf695Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 5608.0) * KmhPerMs;
        Assert.InRange(speed, 695.0 * 0.97, 695.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At8534Metres_IsWithinThreePercentOf652Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 8534.0) * KmhPerMs;
        Assert.InRange(speed, 652.0 * 0.97, 652.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_IsWithinFivePercentOfNineteenPointFour()
    {
        double climb = ClimbRate(Load(), 0.0, 90.0);
        Assert.InRange(climb, 19.4 * 0.95, 19.4 * 1.05);
    }

    [Fact]
    public void ClimbAt3000Metres_IsWithinFivePercentOfFifteenPointFive()
    {
        double climb = ClimbRate(Load(), 3000.0, 95.0);
        Assert.InRange(climb, 15.5 * 0.95, 15.5 * 1.05);
    }

    [Fact]
    public void ClimbAt6000Metres_IsWithinFivePercentOfTwelvePointOne()
    {
        double climb = ClimbRate(Load(), 6000.0, 105.0);
        Assert.InRange(climb, 12.1 * 0.95, 12.1 * 1.05);
    }

    [Fact]
    public void CleanStall_At5171Kg_IsWithinFivePercentOf137Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 137.0 * 0.95, 137.0 * 1.05);
    }

    [Fact]
    public void LiftLimitedTurn_AtSeaLevel280Kmh_IsRecorded()
    {
        // The published Tempest figure is a sustained turn (20 s at 270 km/h
        // IAS); this is the lift-limited instantaneous turn at CLmax and is a
        // regression band, not a target.
        AircraftDefinition d = Load();
        double speed = 280.0 / KmhPerMs;
        AtmosphereSample atm = Isa.Sample(0.0);
        double qbar = 0.5 * atm.DensityKgM3 * speed * speed;
        double clOneG = TestMassKg * Isa.Gravity / (qbar * d.WingAreaM2);
        double loadFactor = MaxCl(d.Table!) / clOneG;
        double rate = Isa.Gravity * DeterministicMath.Sqrt(loadFactor * loadFactor - 1.0) / speed;
        double period = 2.0 * System.Math.PI / rate;
        Assert.InRange(period, 12.5, 14.5);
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
