using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data, performance, armament, and tricycle landing-gear stance checks for the
/// Bell P-39Q-15 Airacobra (Allison V-1710-85 single-stage V-12, 37 mm M4 + 4x .50 M2).
/// </summary>
public sealed class P39qDataTests
{
    private const double TestMassKg = 3470.0;
    private const double KmhPerMs = 3.6;
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "p39q"));

    [Fact]
    public void Definition_IsTheP39qWithAllisonV1710AndFiveGuns()
    {
        AircraftDefinition d = Load();

        Assert.Equal("p39q", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(10.36, d.WingSpanM, 0.01);
        Assert.Equal(19.79, d.WingAreaM2, 0.01);
        Assert.Equal(2560.0, d.EmptyMassKg, 0.1);
        Assert.Equal(327.0, d.FuelMassKg, 0.1);
        Assert.Equal(3470.0, d.MassKg, 0.1);

        Assert.Equal(5, d.Weapons.Length);
        Assert.Equal("37 mm M4", d.Weapons[0].Name);
        Assert.Equal(30, d.Weapons[0].Ammo);
        Assert.Equal("usaaf-37mm-m4", d.Weapons[0].BeltId);
        Assert.Equal(2, d.Weapons.Count(w => w.Synchronized));
        Assert.Equal(4, d.Weapons.Count(w => w.BeltId == "usaaf-50-late"));

        Assert.Equal(3, d.GearLegs.Length);
        Assert.Equal(2, d.GearLegs.Count(g => g.Braked));
        Assert.Single(d.GearLegs, g => g.Steerable && g.ContactBody.X > 1.5);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf505Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 505.0 * 0.97, 505.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At3660Metres_IsWithinThreePercentOf605Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 3660.0) * KmhPerMs;
        Assert.InRange(speed, 605.0 * 0.97, 605.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf175Ms()
    {
        double climb = BestClimbRate(Load(), 0.0);
        Assert.InRange(climb, 17.5 * 0.95, 17.5 * 1.05);
    }

    [Fact]
    public void CleanStall_At3470Kg_IsWithinFivePercentOf150Kmh()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002)
        {
            clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        }
        double stall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(stall, 150.0 * 0.95, 150.0 * 1.05);
    }

    [Fact]
    public void TricycleGear_SettlesNoseUpOnRunwayWithNosewheelContact()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
        for (int i = 0; i < 6 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, Brake: 1.0), Dt);
        }

        Assert.True(sim.State.IsFinite);
        Assert.True(sim.Telemetry.OnGround);
        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double pitchDeg = System.Math.Asin(System.Math.Clamp(forward.Z, -1.0, 1.0)) * (180.0 / System.Math.PI);
        // Parked P-39s stand nose-up: 2.4 to 7 deg measured on photographs; the drawn wheels give 3.0 deg plus the oleos.
        Assert.InRange(pitchDeg, 3.0, 5.0);
        Assert.InRange(sim.State.Position.Z, 1.60, 1.80);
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

    private static double BestClimbRate(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double best = 0.0;
        for (double v = 60.0; v <= 125.0; v += 1.0)
        {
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
            double sep = (thrust - drag) * v / weight;
            if (sep > best) best = sep;
        }
        return best;
    }
}
