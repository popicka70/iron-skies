using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data &amp; performance calibration tests for the Polikarpov I-16 Type 24 "Ishak"
/// (1941-42 Eastern Front early-war Soviet fighter: Shvetsov M-63 9-cylinder radial,
/// 2-blade AV-1 2.30 m propeller, 2x wing 20 mm ShVAK cannons + 2x synchronised cowl
/// 7.62 mm ShKAS machine guns, manual cable gear 12 s retraction, fixed tailwheel).
/// Targets are published TsAGI / NII VVS Type 24 anchors (see game/assets/aircraft/i16/validation.md).
/// </summary>
public sealed class I16DataTests
{
    private const double TestMassKg = 1912.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "i16"));

    [Fact]
    public void Definition_IsTheI16Type24WithM63WingShvakAndCowlShkas()
    {
        AircraftDefinition d = Load();

        Assert.Equal("i16", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(9.00, d.WingSpanM, 0.01);
        Assert.Equal(14.54, d.WingAreaM2, 0.01);
        Assert.Equal(1490.0, d.EmptyMassKg, 0.1);
        Assert.Equal(192.0, d.FuelMassKg, 0.1);
        Assert.Equal(1912.0, d.MassKg, 0.1);
        Assert.Equal(12.0, d.GearTravelSeconds, 0.1);
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(120, d.Weapons[0].Ammo);
        Assert.Equal("vvs-shvak", d.Weapons[0].BeltId);
        Assert.False(d.Weapons[0].Synchronized);
        Assert.Equal(120, d.Weapons[1].Ammo);
        Assert.Equal("vvs-shvak", d.Weapons[1].BeltId);
        Assert.False(d.Weapons[1].Synchronized);
        Assert.Equal(650, d.Weapons[2].Ammo);
        Assert.Equal("vvs-shkas", d.Weapons[2].BeltId);
        Assert.True(d.Weapons[2].Synchronized);
        Assert.Equal(650, d.Weapons[3].Ammo);
        Assert.Equal("vvs-shkas", d.Weapons[3].BeltId);
        Assert.True(d.Weapons[3].Synchronized);
        Assert.Equal(3, d.GearLegs.Length);
        Assert.True(IronSkies.Game.GalleryShowcaseModel.HasFixedTailwheel("i16"));
        Assert.Equal(
            IronSkies.Game.FleetExteriorKinematicsModel.TailGearRetractMode.Fixed,
            IronSkies.Game.FleetExteriorKinematicsModel.ResolveGearKinematics("i16").TailMode);
        Assert.Equal(1.0, d.PropellerGearRatio, 0.001);
        Assert.Equal(1100.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0), 100.0);
        Assert.Equal(900.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(4500.0), 100.0);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf440Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 440.0 * 0.97, 440.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At4500Metres_IsWithinThreePercentOf489Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4500.0) * KmhPerMs;
        Assert.InRange(speed, 489.0 * 0.97, 489.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf14Point7Ms()
    {
        // NII VVS Type 24 best climb speed: ~245 km/h IAS (68 m/s).
        double climb = ClimbRate(Load(), 0.0, 68.0);
        Assert.InRange(climb, 14.7 * 0.95, 14.7 * 1.05);
    }

    [Fact]
    public void CleanStall_At1912Kg_IsWithinFivePercentOf130Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 130.0 * 0.95, 130.0 * 1.05);
    }

    [Fact]
    public void Sustained360Turn_At1000Metres_IsAgileWithin14To17sBand()
    {
        AircraftDefinition d = Load();
        double turnSec = BestSustainedTurnSeconds(d, 1000.0);
        Assert.InRange(turnSec, 13.5, 17.5);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double lo = 30.0, hi = 200.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = AlphaForLift(d.Table!, cl);
            double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(alpha) + d.CdRadiator);
            double thrust = DeterministicMath.Clamp(power / v, 0.0, cap);
            if (thrust > drag) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi);
    }

    private static double ClimbRate(AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double alpha = AlphaForLift(d.Table!, cl);
        double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(alpha) + d.CdRadiator);
        double thrust = DeterministicMath.Clamp(power / speedMs, 0.0, cap);
        return (thrust - drag) * speedMs / weight;
    }

    private static double BestSustainedTurnSeconds(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double best = double.MaxValue;
        for (double vKmh = 180.0; vKmh <= 380.0; vKmh += 2.0)
        {
            double v = vKmh / KmhPerMs;
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double thrust = DeterministicMath.Clamp(power / v, 0.0, cap);
            double lo = 0.0;
            double hi = 17.0 * System.Math.PI / 180.0;
            if (qbar * d.WingAreaM2 * (d.Table!.CdAt(lo) + d.CdRadiator) > thrust) continue;
            for (int i = 0; i < 40; i++)
            {
                double mid = 0.5 * (lo + hi);
                if (qbar * d.WingAreaM2 * (d.Table.CdAt(mid) + d.CdRadiator) <= thrust) lo = mid;
                else hi = mid;
            }
            double cl = d.Table.ClAt(lo);
            double loadFactor = cl * qbar * d.WingAreaM2 / weight;
            if (loadFactor <= 1.01) continue;
            double omega = Isa.Gravity * System.Math.Sqrt(loadFactor * loadFactor - 1.0) / v;
            best = System.Math.Min(best, 2.0 * System.Math.PI / omega);
        }
        return best;
    }

    private static double AlphaForLift(AeroTable table, double targetCl)
    {
        double lo = -0.1, hi = 0.32;
        for (int i = 0; i < 60; i++)
        {
            double mid = 0.5 * (lo + hi);
            if (table.ClAt(mid) < targetCl) lo = mid; else hi = mid;
        }
        return 0.5 * (lo + hi);
    }

    private static double MaxCl(AeroTable table)
    {
        double max = double.MinValue;
        for (double a = 0.0; a <= 0.35; a += 0.002) max = System.Math.Max(max, table.ClAt(a));
        return max;
    }

    private static double StallSpeedKmh(AircraftDefinition d, double clMax, double massKg)
    {
        double rho = Isa.Sample(0.0).DensityKgM3;
        return System.Math.Sqrt(2.0 * massKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
    }
}
