using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

public class RocketEngineModelTests
{
    private static EngineDefinition MakeHwk509() => new()
    {
        Id = "hwk-109-509a2",
        Type = "rocket",
        MaxStaticThrustN = 16670.0,
        FuelBurnKgPerSecondAtFullThrottle = 4.46,
        PropellerEfficiency = 1.0,
        IdleRpm = 3000.0,
        MaxRpm = 16000.0,
        RpmLagSeconds = 0.5,
        MaxManifoldPressureInHg = 36.0,
        BoostLimitSeconds = 450.0,
        CoolantMaxC = 150.0,
        OilMaxC = 120.0,
        RocketMinThrustFraction = 0.09,
        RocketCutoffThrottle = 0.04,
        RocketVacuumThrustGain = 0.08,
        RocketLagSeconds = 0.5,
    };

    [Fact]
    public void FullThrottle_SpoolsFast_AndBurnsRoughly7_5Minutes()
    {
        EngineDefinition cfg = MakeHwk509();
        var rocket = new RocketEngineModel(cfg);
        AtmosphereSample sl = Isa.Sample(0.0);
        const double dt = 1.0 / 240.0;
        double fuel = 2010.0;

        for (int i = 0; i < 240 * 3; i++)
        {
            rocket.Step(1.0, 1.0, 0.0, in sl, dt, fuel);
            fuel -= rocket.FuelBurnKgPerSecond * dt;
        }

        Assert.True(rocket.IsRocket);
        Assert.False(rocket.IsJet);
        Assert.True(rocket.ChamberFraction > 0.99);
        Assert.InRange(rocket.ThrustN(200.0, in sl), 16500.0, 16700.0);
        Assert.InRange(rocket.FuelBurnKgPerSecond, 4.42, 4.48);

        double t = 3.0;
        while (fuel > 0.0 && t < 600.0)
        {
            rocket.Step(1.0, 1.0, 0.0, in sl, dt, fuel);
            fuel -= rocket.FuelBurnKgPerSecond * dt;
            t += dt;
        }

        Assert.InRange(t, 445.0, 460.0); // ~7.5 min total endurance
        rocket.Step(1.0, 1.0, 0.0, in sl, dt, 0.0);
        Assert.Equal(0.0, rocket.ThrustN(200.0, in sl));
        Assert.Equal(0.0, rocket.FuelBurnKgPerSecond);
    }

    [Fact]
    public void Thrust_RisesWithAltitude_AndZeroDragOnCutoff()
    {
        var rocket = new RocketEngineModel(MakeHwk509());
        AtmosphereSample sl = Isa.Sample(0.0);
        AtmosphereSample hi = Isa.Sample(12000.0);
        const double dt = 1.0 / 240.0;

        for (int i = 0; i < 240 * 4; i++)
        {
            rocket.Step(1.0, 1.0, 0.0, in sl, dt, 1000.0);
        }

        double tSl = rocket.ThrustN(220.0, in sl);
        double tHi = rocket.ThrustN(220.0, in hi);
        Assert.True(tHi > tSl * 1.05, $"Expected altitude nozzle thrust gain: SL={tSl:F1} N, 12km={tHi:F1} N");

        // Clean cutoff for unpowered gliding
        for (int i = 0; i < 240 * 2; i++)
        {
            rocket.Step(0.0, 1.0, 0.0, in hi, dt, 1000.0);
        }

        Assert.Equal(0.0, rocket.ThrustN(220.0, in hi));
        Assert.Equal(0.0, rocket.FuelBurnKgPerSecond);
        Assert.False(rocket.FlamedOut);
        Assert.False(rocket.Windmilling);
    }

    [Fact]
    public void Determinism_AndZeroAllocationInStep()
    {
        EngineDefinition cfg = MakeHwk509();
        var a = new RocketEngineModel(cfg);
        var b = new RocketEngineModel(cfg);
        AtmosphereSample atm = Isa.Sample(5000.0);
        const double dt = 1.0 / 240.0;

        for (int i = 0; i < 240; i++)
        {
            double thr = i < 120 ? 0.65 : 1.0;
            a.Step(thr, 1.0, 0.0, in atm, dt, 800.0);
            b.Step(thr, 1.0, 0.0, in atm, dt, 800.0);
        }

        Assert.Equal(a.Rpm, b.Rpm);
        Assert.Equal(a.ThrustN(200.0, in atm), b.ThrustN(200.0, in atm));

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 1000; i++)
        {
            a.Step(0.8, 1.0, 0.0, in atm, dt, 500.0);
            _ = a.ThrustN(200.0, in atm);
        }
        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0, after - before);
    }
}
