using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data &amp; performance calibration tests for the Mitsubishi A6M2 Model 21 Zero ("Zeke")
/// (1941-1942 IJN carrier fighter: Nakajima NK1C Sakae 12 14-cyl twin-row air-cooled radial,
/// Sumitomo-Hamilton 2.90 m 3-blade CW constant-speed propeller, 22.44 m2 wing,
/// 2x 7.7 mm Type 97 synchronised cowl MGs + 2x 20 mm Type 99 Model 1 wing cannons,
/// and authentic high-speed aileron stiffening above 210 kt IAS).
/// </summary>
public sealed class A6m2DataTests
{
    private const double TestMassKg = 2410.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "a6m2");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheA6m2Model21WithSakae12AndIjnArmament()
    {
        AircraftDefinition d = Load();

        Assert.Equal("a6m2", d.Id);
        Assert.Equal("Mitsubishi A6M2 Model 21 Zero", d.DisplayName);
        Assert.Equal(AircraftNationality.Japan, AircraftFactionResolver.ResolveNationality(d.Id));
        Assert.True(AircraftFactionResolver.IsAxisAircraft(d.Id));
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(12.00, d.WingSpanM, 0.02);
        Assert.Equal(22.44, d.WingAreaM2, 0.02);
        Assert.Equal(1680.0, d.EmptyMassKg, 0.5);
        Assert.Equal(375.0, d.FuelMassKg, 0.5);
        Assert.Equal(2410.0, d.MassKg, 0.5);
        Assert.Equal(CoolingType.AirRadial, d.EngineUnits[0].CoolingType);
        Assert.Equal(0.6875, d.PropellerGearRatio, 0.001);
        Assert.Equal(3, d.GearLegs.Length);

        // Non-self-sealing early Zero fuel tanks and zero fire extinguishers.
        Assert.NotNull(d.FuelTanks);
        Assert.All(d.FuelTanks!, t => Assert.False(t.SelfSealing));
        Assert.Equal(ExtinguisherType.None, d.ExtinguisherType);
        Assert.Equal(0, d.ExtinguisherCharges);

        // Authentic heavy high-speed aileron stiffening above ~210 kt IAS (8200 Pa).
        Assert.InRange(d.AileronStiffeningQPa, 7000.0, 9500.0);

        // 2x 7.7 mm Type 97 (500 rpg sync) + 2x 20 mm Type 99 Model 1 (60 rpg wing).
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(2, d.Weapons.Count(w => w.BeltId == "ijn-77-type97" && w.Ammo == 500 && w.Synchronized));
        Assert.Equal(2, d.Weapons.Count(w => w.BeltId == "ijn-20-type99-mk1" && w.Ammo == 60 && !w.Synchronized));

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        Assert.Contains(loadouts, l => l.Name == "1x330l-tank");
        Assert.Contains(loadouts, l => l.Name == "2x60kg");
        Assert.Contains(loadouts, l => l.Name == "1x250kg");
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf454Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 454.0 * 0.97, 454.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At4550Metres_IsWithinThreePercentOf533Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4550.0) * KmhPerMs;
        Assert.InRange(speed, 533.0 * 0.97, 533.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf15Point7Ms()
    {
        // IJN / TAIC best climb speed ~235 km/h IAS (65 m/s).
        double climb = ClimbRate(Load(), 0.0, 65.0);
        Assert.InRange(climb, 15.7 * 0.95, 15.7 * 1.05);
    }

    [Fact]
    public void CleanAndLandingStalls_At2410Kg_MatchHistoricalLowWingLoading()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        double cleanStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        double flapStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * (clMax + d.ClFlapsPerUnit))) * KmhPerMs;
        Assert.InRange(cleanStall, 123.0 * 0.95, 123.0 * 1.05);
        Assert.InRange(flapStall, 108.0 * 0.95, 108.0 * 1.05);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double lo = 30.0, hi = 210.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double aLo = -0.1, aHi = 0.3;
            for (int j = 0; j < 60; j++)
            {
                double m = 0.5 * (aLo + aHi);
                if (d.Table!.ClAt(m) < cl) aLo = m; else aHi = m;
            }
            double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(0.5 * (aLo + aHi)) + d.CdRadiator);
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
        double aLo = -0.1, aHi = 0.3;
        for (int j = 0; j < 60; j++)
        {
            double m = 0.5 * (aLo + aHi);
            if (d.Table!.ClAt(m) < cl) aLo = m; else aHi = m;
        }
        double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(0.5 * (aLo + aHi)) + d.CdRadiator);
        double thrust = DeterministicMath.Clamp(power / speedMs, 0.0, cap);
        return (thrust - drag) * speedMs / weight;
    }
}
