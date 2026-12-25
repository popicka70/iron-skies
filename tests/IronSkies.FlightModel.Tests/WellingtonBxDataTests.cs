using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

public sealed class WellingtonBxDataTests
{
    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "wellington-bx");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void WellingtonBx_HasExpectedGeometryMassAndTwinHerculesEngines()
    {
        AircraftDefinition d = Load();
        Assert.Equal("wellington-bx", d.Id);
        Assert.Equal("Vickers Wellington B Mk X", d.DisplayName);
        Assert.Equal(2, d.EngineCount);
        Assert.Equal(2, d.Engines.Length);
        Assert.Equal(26.26, d.WingSpanM, 0.05);
        Assert.Equal(78.04, d.WingAreaM2, 0.10);
        Assert.Equal(8417.0, d.EmptyMassKg, 1.0);
        Assert.Equal(2450.0, d.FuelMassKg, 1.0);
        Assert.Equal(14300.0, d.MassKg, 1.0);
        Assert.False(d.EngineUnits[0].IsJet);
        Assert.False(d.EngineUnits[0].IsRocket);
        Assert.Equal(1675.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0), 100.0);
        Assert.Equal(1500.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(4000.0), 500.0);
    }

    [Fact]
    public void WellingtonBx_HasHistoricalDefensiveTurretsLoadoutsAndBombingSpec()
    {
        string dir = Dir();
        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(dir);
        // ADR-0054 / Spec 0103: historical B Mk X carried FN.5 twin nose + FN.20 quad tail (no waist guns).
        Assert.Equal(2, mounts.Length);
        Assert.Contains(mounts, m => m.Name == "nose" && m.GunCount == 2);
        Assert.Contains(mounts, m => m.Name == "tail" && m.GunCount == 4);
        Assert.DoesNotContain(mounts, m => m.Name is "beam_left" or "beam_right");

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(dir);
        Assert.Contains(loadouts, l => l.Name == "4000lb-cookie");
        Assert.Contains(loadouts, l => l.Name == "9x500lb");
        Assert.Contains(loadouts, l => l.Name == "18x250lb");

        BombingSpec? spec = BombingSpecLoader.LoadFromDirectory(dir);
        Assert.NotNull(spec);
        Assert.Equal(BombsightKind.RafMk14, spec!.Sight);
        Assert.Equal(BombBayStyle.Clamshell, spec.BombBay!.Style);
    }

    [Fact]
    public void WellingtonBx_MaxLevelSpeedMatchesHistoricalEnvelope()
    {
        AircraftDefinition d = Load();
        double vSlKmh = EquilibriumSpeedKmh(d, 0.0);
        double v4000Kmh = EquilibriumSpeedKmh(d, 4000.0);
        Assert.InRange(vSlKmh, 355.0, 415.0);
        Assert.InRange(v4000Kmh, 385.0, 440.0);
    }

    private static double EquilibriumSpeedKmh(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double rho = atm.DensityKgM3;
        double weight = d.MassKg * 9.80665;
        double lo = 40.0;
        double hi = 170.0;
        for (int iter = 0; iter < 60; iter++)
        {
            double v = 0.5 * (lo + hi);
            double q = 0.5 * rho * v * v;
            double cl = weight / (q * d.WingAreaM2);
            double cd = d.Cd0 + d.CdRadiator + cl * cl / (System.Math.PI * d.AspectRatio * d.OswaldEfficiency);
            double drag = q * d.WingAreaM2 * cd;
            double thrust = 0.0;
            for (int i = 0; i < d.EngineUnits.Length; i++)
            {
                double powerW = d.EngineUnits[i].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[i].PropellerEfficiency;
                thrust += DeterministicMath.Clamp(powerW / v, 0.0, d.EngineUnits[i].MaxStaticThrustN);
            }
            if (thrust > drag) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi) * 3.6;
    }
}
