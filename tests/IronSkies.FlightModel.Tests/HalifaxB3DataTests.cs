using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class HalifaxB3DataTests(ITestOutputHelper output)
{
    private const double KgPerPound = 0.45359237;
    private const double MetersPerFoot = 0.3048;
    private const double MpsPerMph = 0.44704;

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(
        Path.Combine(AppContext.BaseDirectory, "aircraft", "halifax-b3"));

    [Fact]
    public void DefensiveFitHasFlexibleNoseAndTwoFourGunTurrets()
    {
        var mounts = GunnerLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "halifax-b3"));
        Assert.Collection(mounts,
            nose =>
            {
                Assert.Equal("nose", nose.Name);
                Assert.Equal(1, nose.GunCount);
            },
            dorsal =>
            {
                Assert.Equal("dorsal", dorsal.Name);
                Assert.Equal(4, dorsal.GunCount);
            },
            tail =>
            {
                Assert.Equal("tail", tail.Name);
                Assert.Equal(4, tail.GunCount);
            });
    }

    [Theory]
    [InlineData(6000, 278)]
    [InlineData(13500, 282)]
    public void CleanLevelSpeedAtPublishedMeanWeight(int heightFt, int speedMph)
    {
        var aircraft = Load();
        double weight = 54400 * KgPerPound * Isa.Gravity;
        double altitude = heightFt * MetersPerFoot;
        double lo = 100, hi = 155;
        for (int i = 0; i < 48; i++)
        {
            double speed = (lo + hi) / 2;
            if (ExcessPower(aircraft, weight, altitude, speed, 0) > 0)
                lo = speed;
            else
                hi = speed;
        }
        double kmh = (lo + hi) * 1.8;
        double expected = speedMph * 1.609344;
        output.WriteLine($"Clean level at {heightFt:N0} ft, 54,400 lb: {kmh:F1} km/h; {(kmh / expected - 1):P2}");
        Assert.InRange(kmh, expected * 0.97, expected * 1.03);
    }

    [Fact]
    public void TimeToTwentyThousandFeetAtPublishedMaximumWeight()
    {
        var aircraft = Load();
        double weight = 65000 * KgPerPound * Isa.Gravity;
        const int steps = 400;
        const double step = 20000 * MetersPerFoot / steps;
        double seconds = 0;
        for (int i = 0; i < steps; i++)
        {
            double altitude = (i + 0.5) * step;
            double eas = (altitude < 16000 * MetersPerFoot ? 155 : 145) * MpsPerMph;
            double tas = eas / System.Math.Sqrt(Isa.Sample(altitude).DensityRatio);
            double rate = ExcessPower(aircraft, weight, altitude, tas, 1) / weight;
            Assert.True(rate > 0, $"No sustained climb at {altitude:F0} m");
            seconds += step / rate;
        }
        output.WriteLine($"Climb to 20,000 ft, 65,000 lb: {seconds / 60:F2} min; {(seconds / 3000 - 1):P2}");
        Assert.InRange(seconds, 3000 * 0.95, 3000 * 1.05);
    }

    [Fact]
    public void PowerOffCleanStallAtTheUsaafEvaluationWeight()
    {
        var aircraft = Load();
        double weight = 53000 * KgPerPound * Isa.Gravity;
        double clMax = Enumerable.Range(0, 31)
            .Max(alpha => AeroModel.LiftCoefficient(aircraft, alpha * System.Math.PI / 180, 0, 0));
        double stall = System.Math.Sqrt(2 * weight / (Isa.SeaLevelDensityKgM3 * aircraft.WingAreaM2 * clMax));
        double expected = 100 * MpsPerMph;
        output.WriteLine($"Power-off clean stall, 53,000 lb: {stall * 3.6:F1} km/h; {(stall / expected - 1):P2}");
        Assert.InRange(stall, expected * 0.95, expected * 1.05);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void OutboardAndSameSideFeatheredFailuresRemainControllable(bool both)
    {
        var aircraft = Load();
        Assert.Equal(4, aircraft.EngineCount);
        var state = AircraftState.CreateAirborne(aircraft, 1500, 80, 0);
        state.MassKg = 54400 * KgPerPound;
        state.FuelKg = state.MassKg - aircraft.EmptyMassKg;
        var sim = new AircraftSimulator(aircraft, state);
        sim.SetGearAndFlaps(0, 0);
        sim.SetEngineFailed(2, true);
        sim.SetEngineFeathered(2, true);
        if (both)
        {
            sim.SetEngineFailed(0, true);
            sim.SetEngineFeathered(0, true);
        }

        const double dt = 1.0 / 240;
        double loss = 0, headingError = 0, maxBank = 0;
        for (int i = 0; i < 20 * 240; i++)
        {
            var q = sim.State.Orientation;
            var forward = q.Rotate(Vec3.UnitX);
            double bank = System.Math.Asin(q.Rotate(Vec3.UnitY).Z);
            double pitch = System.Math.Asin(forward.Z);
            double heading = System.Math.Atan2(forward.X, forward.Y);
            var rates = sim.State.AngularVelocityBody;
            double altitudeError = sim.State.AltitudeMeters - 1500;
            double requestedPitch = System.Math.Clamp(
                0.08 - altitudeError * 0.0007 - sim.State.VelocityEnu.Z * 0.023, -0.07, 0.14);
            requestedPitch -= 0.012 * System.Math.Max(0, 70 - sim.State.VelocityEnu.Length);
            sim.Step(new Controls(
                Throttle: 1, GearDown: 0, Mixture: 0.85,
                Elevator: System.Math.Clamp((requestedPitch - pitch) * 2.4 - rates.Y * 1.5, -0.5, 0.5),
                Aileron: System.Math.Clamp(bank * 1.8 - rates.X * 0.7, -0.8, 0.8),
                Rudder: System.Math.Clamp(-heading * 2.8 - rates.Z * 1.8, -1, 1)), dt);
            loss = System.Math.Max(loss, -altitudeError);
            headingError = System.Math.Max(headingError, System.Math.Abs(heading) * 180 / System.Math.PI);
            maxBank = System.Math.Max(maxBank, System.Math.Abs(bank) * 180 / System.Math.PI);
        }
        output.WriteLine($"{(both ? 2 : 1)} feathered: {loss:F1} m loss, {headingError:F1}° heading error, "
            + $"{maxBank:F1}° bank, final speed {sim.State.VelocityEnu.Length:F1} m/s");
        Assert.True(sim.State.IsFinite);
        Assert.InRange(loss, 0, 75);
        Assert.InRange(headingError, 0, 20);
        Assert.InRange(maxBank, 0, 20);
        Assert.True(sim.State.VelocityEnu.Length > 60);
    }

    private static double ExcessPower(AircraftDefinition aircraft, double weight, double altitude,
        double speed, double radiator)
    {
        var air = Isa.Sample(altitude);
        double qArea = 0.5 * air.DensityKgM3 * speed * speed * aircraft.WingAreaM2;
        double targetCl = weight / qArea;
        double lo = -0.12, hi = 0.27;
        for (int i = 0; i < 40; i++)
        {
            double alpha = (lo + hi) / 2;
            if (AeroModel.LiftCoefficient(aircraft, alpha, 0, 0) < targetCl)
                lo = alpha;
            else
                hi = alpha;
        }
        double drag = qArea * AeroModel.DragCoefficient(aircraft, (lo + hi) / 2, 0, 0, 0, radiator);
        double thrust = aircraft.EngineUnits.Sum(engine => System.Math.Min(
            engine.Gearbox!.PowerWattsAt(altitude, air.DensityRatio) * engine.PropellerEfficiency / speed,
            engine.MaxStaticThrustN));
        return (thrust - drag) * speed;
    }
}
