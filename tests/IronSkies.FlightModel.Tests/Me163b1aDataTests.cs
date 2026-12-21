using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

public sealed class Me163b1aDataTests
{
    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "me163-b1a");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Me163b1a_HasExpectedGeometryMassRocketEngineAndMk108Cannons()
    {
        AircraftDefinition d = Load();
        Assert.Equal("me163-b1a", d.Id);
        Assert.Equal("Messerschmitt Me 163 B-1a Komet", d.DisplayName);
        Assert.Equal(1, d.EngineCount);
        Assert.Single(d.EngineUnits);
        Assert.False(d.EngineUnits[0].IsJet);
        Assert.True(d.EngineUnits[0].IsRocket);
        Assert.True(d.EngineUnits[0].IsDirectThrust);
        Assert.Equal(16700.0, d.EngineUnits[0].MaxStaticThrustN, 1.0);
        Assert.Equal(4.46, d.EngineUnits[0].FuelBurnKgPerSecondAtFullThrottle, 0.01);
        Assert.Equal(9.33, d.WingSpanM, 0.05);
        Assert.Equal(19.60, d.WingAreaM2, 0.10);
        Assert.Equal(1905.0, d.EmptyMassKg, 1.0);
        Assert.Equal(2010.0, d.FuelMassKg, 1.0);
        Assert.Equal(4310.0, d.MassKg, 1.0);
        Assert.Equal(2, d.Weapons.Length);
        Assert.All(d.Weapons, w => Assert.Equal(60, w.Ammo));
    }

    [Fact]
    public void Me163b1a_RocketEngineMeetsHistoricalSpeedAndVacuumGain()
    {
        AircraftDefinition d = Load();
        double vSlKmh = EquilibriumRocketSpeedKmh(d, 0.0);
        double v2100Kmh = EquilibriumRocketSpeedKmh(d, 2100.0);
        Assert.InRange(vSlKmh, 830.0, 960.0);
        Assert.InRange(v2100Kmh, 900.0, 1020.0);

        AtmosphereSample sl = Isa.Sample(0.0);
        AtmosphereSample alt9k = Isa.Sample(9000.0);
        var rocketSl = new RocketEngineModel(d.EngineUnits[0]);
        var rocketAlt = new RocketEngineModel(d.EngineUnits[0]);
        for (int s = 0; s < 240; s++)
        {
            rocketSl.Step(1.0, 1.0, 0.5, sl, 0.02, 2000.0);
            rocketAlt.Step(1.0, 1.0, 0.5, alt9k, 0.02, 2000.0);
        }
        Assert.True(rocketAlt.ThrustN(220.0, alt9k) > rocketSl.ThrustN(220.0, sl));
    }

    private static double EquilibriumRocketSpeedKmh(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = d.MassKg * Isa.Gravity;
        double lo = 80.0;
        double hi = 320.0;
        for (int iter = 0; iter < 60; iter++)
        {
            double v = 0.5 * (lo + hi);
            double q = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (q * d.WingAreaM2);
            double cd = d.Cd0 + cl * cl / (System.Math.PI * d.AspectRatio * d.OswaldEfficiency);
            double drag = q * d.WingAreaM2 * cd;
            var rocket = new RocketEngineModel(d.EngineUnits[0]);
            for (int s = 0; s < 240; s++)
            {
                rocket.Step(1.0, 1.0, 0.5, atm, 0.02, 2000.0);
            }
            double thrust = rocket.ThrustN(v, atm);
            if (thrust > drag) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi) * 3.6;
    }
}
