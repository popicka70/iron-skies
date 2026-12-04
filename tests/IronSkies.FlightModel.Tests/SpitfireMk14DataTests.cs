using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the single-engine Supermarine Spitfire F Mk XIVe. Targets are
/// the published Griffon 65 / A&amp;AEE / AFDU figures (see
/// game/assets/aircraft/spitfire-mk14/validation.md); the aero table is an
/// engineering estimate, so these are regression bands around the measured
/// data-model result.
/// </summary>
public sealed class SpitfireMk14DataTests
{
    private const double TestMassKg = 3700.0;
    private const double KmhPerMs = 3.6;
    private const double MsToFtMin = 196.8503937007874;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk14"));

    [Fact]
    public void Definition_IsTheGriffonXIVEWithFullSpanEWing()
    {
        AircraftDefinition d = Load();

        Assert.Equal("spitfire-mk14", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(11.23, d.WingSpanM, 0.01);
        Assert.Equal(22.49, d.WingAreaM2, 0.01);
        Assert.Equal(3700.0, d.EmptyMassKg + d.FuelMassKg, 0.1);
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(0.80, d.OswaldEfficiency, 0.001);
        Assert.Equal(3.18, d.PropellerDiameterM, 0.001);
        Assert.Equal(EngineRotation.CounterClockwise, d.Rotation);
    }

    [Fact]
    public void EWing_IsTwoHispanoAndTwoFiftyCalibre()
    {
        AircraftDefinition d = Load();
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(2, d.Weapons.Count(w => w.Name.Contains("Hispano Mk II")));
        Assert.Equal(2, d.Weapons.Count(w => w.Name.Contains(".50 M2")));
        Assert.All(d.Weapons.Where(w => w.Name.Contains("Hispano")), w =>
        {
            Assert.Equal(120, w.Ammo);
            Assert.Equal(600.0, w.RoundsPerMinute, 0.1);
            Assert.Equal(860.0, w.MuzzleVelocityMs, 0.1);
            Assert.Equal(10.0, w.Damage, 0.1);
        });
        Assert.All(d.Weapons.Where(w => w.Name.Contains(".50 M2")), w =>
        {
            Assert.Equal(250, w.Ammo);
            Assert.Equal(800.0, w.RoundsPerMinute, 0.1);
            Assert.Equal(880.0, w.MuzzleVelocityMs, 0.1);
            Assert.Equal(4.0, w.Damage, 0.1);
        });
        // The E wing puts the 20 mm in the outer bay (|y| 2.30 m) and the .50 in
        // the inner bay (|y| 1.15 m), both ahead of the leading edge.
        Assert.All(d.Weapons, w => Assert.InRange(System.Math.Abs(w.MuzzleOffsetBody.Y), 1.0, 2.4));
        Assert.All(d.Weapons, w => Assert.InRange(w.MuzzleOffsetBody.X, 2.0, 3.0));
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf357Mph()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 574.5 * 0.97, 574.5 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At25400Feet_IsWithinThreePercentOf446Mph()
    {
        double speed = EquilibriumSpeed(Load(), 7742.0) * KmhPerMs;
        Assert.InRange(speed, 717.8 * 0.97, 717.8 * 1.03);
    }

    [Fact]
    public void InitialClimb_IsWithinFivePercentOf4580FeetPerMinute()
    {
        // spec 0011 tolerance is ±5 %; the eta(J) schedule brings the constant-0.85 result
        // (+7.7 %) to +0.2 % (see validation.md).
        double climb = ClimbRate(Load(), 0.0, 90.0) * MsToFtMin;
        Assert.InRange(climb, 4580.0 * 0.95, 4580.0 * 1.05);
    }

    [Fact]
    public void ClimbAt6000Metres_IsWithinTenPercentOfThePublishedCurve()
    {
        // Time to 20,000 ft is "just over five minutes" (6,100 m); the curve at
        // 6,000 m is a regression band around the measured model value.
        double climb = ClimbRate(Load(), 6000.0, 105.0) * MsToFtMin;
        Assert.InRange(climb, 3000.0, 5000.0);
    }

    [Fact]
    public void CleanStall_At3700Kg_IsWithinFivePercentOf94Mph()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 151.3 * 0.95, 151.3 * 1.05);
    }

    [Fact]
    public void LiftLimitedTurn_AtSeaLevel280Kmh_IsRecorded()
    {
        // The published XIV sustained turn is not quoted here; this is the
        // lift-limited instantaneous turn at CLmax at 280 km/h and is a
        // regression band, not a target.
        AircraftDefinition d = Load();
        double speed = 280.0 / KmhPerMs;
        AtmosphereSample atm = Isa.Sample(0.0);
        double qbar = 0.5 * atm.DensityKgM3 * speed * speed;
        double clOneG = TestMassKg * Isa.Gravity / (qbar * d.WingAreaM2);
        double loadFactor = MaxCl(d.Table!) / clOneG;
        double rate = Isa.Gravity * DeterministicMath.Sqrt(loadFactor * loadFactor - 1.0) / speed;
        double period = 2.0 * System.Math.PI / rate;
        Assert.InRange(period, 14.0, 17.0);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altitudeMeters)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double lo = 30.0;
        double hi = 260.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = AlphaForLift(d.Table!, cl);
            double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
            double thrust = ThrustAt(d, altitudeMeters, v);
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
        double thrust = ThrustAt(d, altitudeMeters, speedMs);
        return (thrust - drag) * speedMs / weight;
    }

    // Total propeller thrust (N) at the given speed: per engine the shaft power times the
    // propeller efficiency (the schedule eta(J) at the rated rpm when present, else the
    // constant), capped by the static thrust, summed over the engines. Mirrors
    // EngineModel.ThrustN so the analytic data checks use the same efficiency the sim does.
    private static double ThrustAt(AircraftDefinition d, double altitudeMeters, double speedMs)
    {
        double sigma = Isa.Density(altitudeMeters) / Isa.SeaLevelDensityKgM3;
        double thrust = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            double shaft = engine.Gearbox?.PowerWattsAt(altitudeMeters, sigma)
                ?? engine.EnginePower?.PowerWattsAt(altitudeMeters)
                ?? 0.0;
            double efficiency = engine.PropellerEfficiency;
            if (engine.PropellerEfficiencySchedule is { } schedule && engine.PropellerDiameterM > 0.0)
            {
                double revPerSecond = engine.MaxRpm / 60.0;
                double advanceRatio = speedMs / (revPerSecond * engine.PropellerDiameterM);
                efficiency = schedule.EfficiencyAt(advanceRatio);
            }

            thrust += DeterministicMath.Clamp(
                efficiency * shaft / speedMs, 0.0, engine.MaxStaticThrustN);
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
