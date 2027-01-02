using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data &amp; performance calibration tests for the Mitsubishi A6M5 Model 52 Zero ("Zeke 52")
/// (Spec 0197: late-1943/1945 IJN fighter: Nakajima NK1F Sakae 21 14-cyl twin-row air-cooled
/// radial with two-speed supercharger and 8 individual rearward thrust exhaust stacks,
/// Sumitomo-Hamilton 3.05 m 3-blade CW constant-speed propeller, clipped rounded 11.00 m /
/// 21.30 m2 thicker-skinned wing, 45 mm armoured windscreen, wing-tank CO2 fire extinguisher,
/// 2x 7.7 mm Type 97 synchronised cowl MGs + 2x long-barrel 20 mm Type 99 Model 2 wing cannons).
/// </summary>
public sealed class A6m5DataTests
{
    private const double TestMassKg = 2733.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "a6m5");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheA6m5Model52WithSakae21AndType99Mk2Armament()
    {
        AircraftDefinition d = Load();
        AircraftDefinition a6m2 = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "a6m2"));

        Assert.Equal("a6m5", d.Id);
        Assert.Equal("Mitsubishi A6M5 Model 52 Zero", d.DisplayName);
        Assert.Equal(AircraftNationality.Japan, AircraftFactionResolver.ResolveNationality(d.Id));
        Assert.True(AircraftFactionResolver.IsAxisAircraft(d.Id));
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(11.00, d.WingSpanM, 0.02);
        Assert.Equal(21.30, d.WingAreaM2, 0.02);
        Assert.Equal(1876.0, d.EmptyMassKg, 0.5);
        Assert.Equal(410.0, d.FuelMassKg, 0.5);
        Assert.Equal(2733.0, d.MassKg, 0.5);
        Assert.Equal(CoolingType.AirRadial, d.EngineUnits[0].CoolingType);
        Assert.Equal(0.6875, d.PropellerGearRatio, 0.001);
        Assert.Equal(3, d.GearLegs.Length);

        // Non-self-sealing tanks protected by the late-war wing-tank CO2 fire extinguisher.
        Assert.NotNull(d.FuelTanks);
        Assert.All(d.FuelTanks!, t => Assert.False(t.SelfSealing));
        Assert.Equal(ExtinguisherType.Co2, d.ExtinguisherType);
        Assert.Equal(1, d.ExtinguisherCharges);

        // Clipped thicker-skinned wing raises dive speed Vne and high-speed roll authority over A6M2.
        Assert.True(d.VneIasMs > a6m2.VneIasMs + 8.0, $"Expected A6M5 Vne ({d.VneIasMs:F1}) > A6M2 ({a6m2.VneIasMs:F1})");
        Assert.True(d.AileronStiffeningQPa > a6m2.AileronStiffeningQPa + 2000.0);
        Assert.NotNull(d.EngineUnits[0].SuperchargerGears);
        Assert.Equal(2, d.EngineUnits[0].SuperchargerGears!.Length);

        // 2x 7.7 mm Type 97 (500 rpg sync) + 2x long-barrel 20 mm Type 99 Model 2 (125 rpg wing).
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(2, d.Weapons.Count(w => w.BeltId == "ijn-77-type97" && w.Ammo == 500 && w.Synchronized));
        Assert.Equal(2, d.Weapons.Count(w => w.BeltId == "ijn-20-type99-mk2" && w.Ammo == 125 && !w.Synchronized && w.MuzzleVelocityMs >= 740.0));

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        Assert.Contains(loadouts, l => l.Name == "1x330l-tank");
        Assert.Contains(loadouts, l => l.Name == "2x60kg");
        Assert.Contains(loadouts, l => l.Name == "1x250kg");
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf488Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 488.0 * 0.97, 488.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At6000Metres_IsWithinThreePercentOf565Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 6000.0) * KmhPerMs;
        Assert.InRange(speed, 565.0 * 0.97, 565.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf15Point8Ms()
    {
        // IJN / TAIC A6M5 best climb speed ~245 km/h IAS (68 m/s).
        double climb = ClimbRate(Load(), 0.0, 68.0);
        Assert.InRange(climb, 15.8 * 0.95, 15.8 * 1.05);
    }

    [Fact]
    public void CleanAndLandingStalls_At2733Kg_MatchHistoricalWingLoading()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002) clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        double cleanStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        double flapStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * (clMax + d.ClFlapsPerUnit))) * KmhPerMs;
        Assert.InRange(cleanStall, 133.0 * 0.95, 133.0 * 1.05);
        Assert.InRange(flapStall, 116.0 * 0.95, 116.0 * 1.05);
    }

    [Fact]
    public void StepLoop_ZeroAllocations_ViaAllocationProbe()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 125.0));
        Controls ctrl = new(0.0, 0.0, 0.0, 0.85, 0.0, 0.0, 1.0);
        for (int i = 0; i < 60; i++) sim.Step(ctrl, 1.0 / 240.0);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 120; i++) sim.Step(ctrl, 1.0 / 240.0);
        });
        Assert.Equal(0L, allocated);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double lo = 30.0, hi = 230.0;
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
