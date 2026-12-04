using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class B24jDataTests(ITestOutputHelper output)
{
    private const double KgPerPound = 0.45359237;
    private static string DirectoryPath => Path.Combine(AppContext.BaseDirectory, "aircraft", "b24j");
    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(DirectoryPath);

    [Fact]
    public void FourTurboEnginesRetainRatedPowerToTheCriticalAltitude()
    {
        AircraftDefinition aircraft = Load();
        Assert.Equal(4, aircraft.EngineCount);
        foreach (var engine in aircraft.EngineUnits)
        {
            var turbo = Assert.IsType<SuperchargerGearbox>(engine.Gearbox);
            double seaLevel = turbo.PowerWattsAt(0, 1);
            Assert.InRange(seaLevel, 894_000, 896_000);
            Assert.Equal(seaLevel, turbo.PowerWattsAt(7620, Isa.Sample(7620).DensityRatio), 2);
            Assert.True(turbo.PowerWattsAt(8500, Isa.Sample(8500).DensityRatio) < seaLevel);
        }
    }

    [Fact]
    public void CleanSpeedAgreesWithTheB24gFlightTestProxy()
    {
        AircraftDefinition aircraft = Load();
        const double altitude = 23000 * 0.3048;
        const double weight = 59100 * KgPerPound * Isa.Gravity;
        const double expectedKmh = 291 * 1.609344;
        double kmh = LevelSpeedKmh(aircraft, altitude, weight);
        output.WriteLine($"Clean level speed at 23,000 ft: {kmh:F1} km/h at 59,100 lb");
        output.WriteLine($"Clean level speed at 25,000 ft: {LevelSpeedKmh(aircraft, 7620, weight):F1} km/h at 59,100 lb");
        double clMax = Enumerable.Range(0, 31)
            .Max(alpha => AeroModel.LiftCoefficient(aircraft, alpha * System.Math.PI / 180, 0, 0));
        double stall = 3.6 * System.Math.Sqrt(2 * weight / (Isa.SeaLevelDensityKgM3 * aircraft.WingAreaM2 * clMax));
        output.WriteLine($"Estimated clean stall at sea level: {stall:F1} km/h at 59,100 lb (no matched reference)");
        Assert.InRange(kmh, expectedKmh * 0.97, expectedKmh * 1.03);
    }

    private static double LevelSpeedKmh(AircraftDefinition aircraft, double altitude, double weight)
    {
        double low = 90, high = 160;
        for (int i = 0; i < 50; i++)
        {
            double speed = (low + high) / 2;
            if (ExcessPower(aircraft, altitude, weight, speed, radiator: 0) > 0)
                low = speed;
            else
                high = speed;
        }
        return (low + high) * 1.8;
    }

    [Fact]
    public void InitialClimbAgreesWithTheB24jSummaryAtNominalLoadedMass()
    {
        const double weight = 65000 * KgPerPound * Isa.Gravity;
        const double expectedMs = 900 * 0.3048 / 60;
        double climb = ExcessPower(Load(), 0, weight, 150 * 0.44704, radiator: 1) / weight;
        output.WriteLine($"Initial climb at 65,000 lb: {climb:F2} m/s");
        Assert.InRange(climb, expectedMs * 0.95, expectedMs * 1.05);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void FeatheredSameSideEngineFailuresRemainControllable(bool both)
    {
        AircraftDefinition aircraft = Load();
        var state = AircraftState.CreateAirborne(aircraft, 1500, 77, 0);
        state.FuelKg = 3300;
        state.MassKg = aircraft.EmptyMassKg + state.FuelKg;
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
        double worstLoss = 0, worstHeading = 0, worstBank = 0;
        bool saturated = false;
        for (int i = 0; i < 20 * 240; i++)
        {
            var q = sim.State.Orientation;
            var forward = q.Rotate(Vec3.UnitX);
            double bank = System.Math.Asin(q.Rotate(Vec3.UnitY).Z);
            double pitch = System.Math.Asin(forward.Z);
            double heading = System.Math.Atan2(forward.X, forward.Y);
            var rates = sim.State.AngularVelocityBody;
            double altitudeError = sim.State.AltitudeMeters - 1500;
            double verticalSpeed = sim.State.VelocityEnu.Z;
            double pedal = -heading * 2.8 - rates.Z * 1.8;
            double requestedPitch = System.Math.Clamp(
                0.065 - altitudeError * 0.0005 - verticalSpeed * 0.018, -0.07, 0.14);
            requestedPitch -= 0.012 * System.Math.Max(0, 68 - sim.State.VelocityEnu.Length);
            saturated |= System.Math.Abs(pedal) > 1;
            sim.Step(new Controls(
                Throttle: 1, GearDown: 0, Mixture: 0.85,
                Elevator: System.Math.Clamp((requestedPitch - pitch) * 2.4 - rates.Y * 1.5, -0.5, 0.5),
                Aileron: System.Math.Clamp(bank * 1.8 - rates.X * 0.7, -0.8, 0.8),
                Rudder: System.Math.Clamp(pedal, -1, 1)), dt);
            worstLoss = System.Math.Max(worstLoss, -altitudeError);
            worstHeading = System.Math.Max(worstHeading, System.Math.Abs(heading) * 180 / System.Math.PI);
            worstBank = System.Math.Max(worstBank, System.Math.Abs(bank) * 180 / System.Math.PI);
        }

        output.WriteLine($"{(both ? 2 : 1)} feathered: {worstLoss:F1} m loss, {worstHeading:F1}° heading, "
            + $"{worstBank:F1}° bank, saturated={saturated}, final speed {sim.State.VelocityEnu.Length:F1} m/s");
        Assert.True(sim.State.IsFinite);
        Assert.InRange(worstLoss, 0, 150);
        Assert.InRange(worstHeading, 0, 30);
        Assert.InRange(worstBank, 0, 30);
        Assert.True(sim.State.VelocityEnu.Length > 50);
    }

    [Fact]
    public void NoPilotFiredGuns() => Assert.Empty(Load().Weapons);

    private static double ExcessPower(
        AircraftDefinition aircraft, double altitude, double weight, double speed, double radiator)
    {
        var atmosphere = Isa.Sample(altitude);
        double qArea = 0.5 * atmosphere.DensityKgM3 * speed * speed * aircraft.WingAreaM2;
        double requiredCl = weight / qArea;
        double low = 0, high = 0.27;
        for (int i = 0; i < 50; i++)
        {
            double alpha = (low + high) / 2;
            if (AeroModel.LiftCoefficient(aircraft, alpha, 0, 0) < requiredCl)
                low = alpha;
            else
                high = alpha;
        }
        double drag = qArea * AeroModel.DragCoefficient(aircraft, (low + high) / 2, 0, 0, 0, radiator);
        double thrust = aircraft.EngineUnits.Sum(engine => System.Math.Min(
            engine.Gearbox!.PowerWattsAt(altitude, atmosphere.DensityRatio) * engine.PropellerEfficiency / speed,
            engine.MaxStaticThrustN));
        return (thrust - drag) * speed;
    }
}
