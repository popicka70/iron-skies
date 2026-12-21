using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

public sealed class Ho229v3DataTests
{
    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "ho229-v3");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Ho229v3_HasExpectedGeometryMassTwinJumoJetsAndMk103Cannons()
    {
        AircraftDefinition d = Load();
        Assert.Equal("ho229-v3", d.Id);
        Assert.Equal("Horten Ho 229 V3", d.DisplayName);
        Assert.Equal(2, d.EngineCount);
        Assert.Equal(2, d.Engines.Length);
        Assert.True(d.EngineUnits[0].IsJet);
        Assert.False(d.EngineUnits[0].IsRocket);
        Assert.Equal(8830.0, d.EngineUnits[0].MaxStaticThrustN, 1.0);
        Assert.Equal(16.76, d.WingSpanM, 0.05);
        Assert.Equal(50.20, d.WingAreaM2, 0.10);
        Assert.Equal(4600.0, d.EmptyMassKg, 1.0);
        Assert.Equal(1700.0, d.FuelMassKg, 1.0);
        Assert.Equal(6912.0, d.MassKg, 1.0);
        Assert.Equal(2, d.Weapons.Length);
        Assert.All(d.Weapons, w => Assert.Equal(120, w.Ammo));

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        Assert.Contains(loadouts, l => l.Name == "2xsc500");

        BombingSpec? spec = BombingSpecLoader.LoadFromDirectory(Dir());
        Assert.NotNull(spec);
        Assert.Equal(BombsightKind.ReflectorDive, spec!.Sight);
    }

    [Fact]
    public void Ho229v3_MaxLevelSpeedExceedsMe262Class()
    {
        AircraftDefinition d = Load();
        double vSlKmh = EquilibriumJetSpeedKmh(d, 0.0);
        double v4900Kmh = EquilibriumJetSpeedKmh(d, 4900.0);
        Assert.InRange(vSlKmh, 810.0, 960.0);
        Assert.InRange(v4900Kmh, 850.0, 1020.0);
    }

    private static double EquilibriumJetSpeedKmh(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = d.MassKg * Isa.Gravity;
        double lo = 80.0;
        double hi = 340.0;
        for (int iter = 0; iter < 60; iter++)
        {
            double v = 0.5 * (lo + hi);
            double q = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (q * d.WingAreaM2);
            double cd = d.Cd0 + cl * cl / (System.Math.PI * d.AspectRatio * d.OswaldEfficiency);
            double drag = q * d.WingAreaM2 * cd;
            double thrust = 0.0;
            for (int i = 0; i < d.EngineUnits.Length; i++)
            {
                var jet = new JetEngineModel(d.EngineUnits[i]);
                for (int s = 0; s < 400; s++)
                {
                    jet.Step(1.0, 1.0, 1.0, atm, 0.1, 1000.0);
                }
                thrust += jet.ThrustN(v, atm);
            }
            if (thrust > drag) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi) * 3.6;
    }
}
