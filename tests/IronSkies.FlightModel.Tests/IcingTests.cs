using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0087: ice on the airframe, against measured flights, and rough air for the whole fleet.</summary>
public sealed class IcingTests(ITestOutputHelper output)
{
    private const double Dt = 1.0 / 240.0;
    private const double InchM = 0.0254;
    private static readonly IcingConditions Freezing = new(0.3, 20.0, -5.0);

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    // NASA Twin Otter, NTRS 19840005105: water g/m3, air temperature, minutes, ice at the end, drag share.
    // The report was read without the airspeed; 130 knots is an estimate.
    [Theory]
    [InlineData("83-9", 0.35, -4.4, 36.0, 1.61, 0.62)]
    [InlineData("83-10", 0.31, -4.0, 26.0, 1.44, 0.45)]
    [InlineData("83-11", 0.29, -10.6, 46.0, 2.91, 0.15)]
    public void GrowthAndDragFitTheMeasuredFlights(
        string flight, double water, double airC, double minutes, double inches, double dragShare)
    {
        IceState ice = default;
        var air = new IcingConditions(water, 20.0, airC);
        IceProtection none = default;
        for (int i = 0; i < minutes * 60.0; i++)
        {
            ice = IcingModel.Step(in ice, in air, 67.0, 1.98, in none, 1.0);
        }

        IceEffect effect = IcingModel.Effect(in ice, 1.98, in none);
        output.WriteLine($"{flight}: {ice.WingM / InchM:F2} in (measured {inches}), drag +{effect.DragShare:P0} "
            + $"(measured +{dragShare:P0}), lift -{effect.LiftLoss:P0}, stall {effect.StallShiftRad / DeterministicMath.DegToRad:F1} deg earlier");
        Assert.InRange(ice.WingM / InchM, 0.6 * inches, 1.5 * inches);
        Assert.InRange(effect.DragShare, dragShare - 0.2, dragShare + 0.2);
        Assert.InRange(effect.LiftLoss, 0.0, 0.30);
    }

    [Fact]
    public void WarmAirMeltsAndFastFlightKeepsTheWingWarm()
    {
        var ice = new IceState(0.02, 0.01, 0.005);
        var warm = new IcingConditions(0.0, 0.0, 4.0);
        IceProtection none = default;
        for (int i = 0; i < 120 && !ice.None; i++)
        {
            ice = IcingModel.Step(in ice, in warm, 100.0, 2.0, in none, 1.0);
        }

        Assert.True(ice.None);
        Assert.True(IcingModel.SurfaceTemperatureC(-5.0, 150.0) > 0.0); // 540 km/h
        IceState clean = default;
        IcingConditions wet = Freezing;
        Assert.True(IcingModel.Step(in clean, in wet, 150.0, 2.0, in none, 60.0).None);
    }

    [Fact]
    public void BootsKeepTheLiftButNotAllOfTheDrag()
    {
        var ice = new IceState(0.03, 0.0, 0.0);
        IceProtection none = default, boots = new(true, true);
        IceEffect bare = IcingModel.Effect(in ice, 3.0, in none), booted = IcingModel.Effect(in ice, 3.0, in boots);
        Assert.InRange(booted.DragShare / bare.DragShare, 0.55, 0.65);
        Assert.True(booted.LiftLoss < 0.3 * bare.LiftLoss);
        IcingConditions wet = Freezing;
        IceState clean = default;
        Assert.Equal(0.0, IcingModel.Step(in clean, in wet, 80.0, 3.0, in boots, 60.0).PropellerM);
        Assert.True(Load("b17g").IceProtection is { WingBoots: true, PropellerFluid: true });
        Assert.Equal(default, Load("spitfire-mk9").IceProtection);
    }

    private static AircraftSimulator Level(AircraftDefinition definition, double altitudeM, double speedMs)
    {
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, altitudeM),
            FuelKg = definition.FuelMassKg,
            MassKg = definition.EmptyMassKg + definition.FixedPayloadKg + definition.FuelMassKg,
        };
        var sim = new AircraftSimulator(definition, state) { Health = definition.StructuralHealth };
        AirborneSpawnTrimmer.SolveAndSettle(sim, 0.0, speedMs, 0.0, 0.0, 0.0);
        return sim;
    }

    private static double Fly(AircraftSimulator sim, double seconds, double altitudeM, double throttle)
    {
        var pilot = new BomberPilot();
        double speed = 0.0;
        int steps = (int)(seconds / Dt);
        for (int i = 0; i < steps; i++)
        {
            Controls c = pilot.Compute(sim.State, default, Dt, new Vec3(0.0, 100_000.0, altitudeM - sim.State.Position.Z));
            sim.Step(c with { Throttle = throttle }, Dt);
            speed += i >= steps - 2_400 ? sim.Telemetry.SpeedMs / 2_400.0 : 0.0;
        }

        return speed;
    }

    [Theory]
    [InlineData("spitfire-mk9", 0.45, 10.0, 5.0)]
    [InlineData("b17g", 0.70, 30.0, 3.0)]
    public void LevelFlightLosesSpeedInIcingCloudAndRecoversInWarmAir(
        string id, double throttle, double minutes, double leastLossMs)
    {
        AircraftDefinition definition = Load(id);
        const double altitude = 2_500.0;
        AircraftSimulator sim = Level(definition, altitude, AirborneSpawnTrimmerTests.CruiseSpeedFor(definition) * 0.8);
        double clean = Fly(sim, 600.0, altitude, throttle);
        sim.Icing = Freezing with { TemperatureC = -8.0 };
        double iced = Fly(sim, minutes * 60.0, altitude, throttle);
        double share = sim.IceDragShare;
        double thickness = sim.Ice.WingM;
        sim.Icing = new IcingConditions(0.0, 0.0, 5.0);
        double after = Fly(sim, 300.0, altitude, throttle);
        output.WriteLine($"{id}: clean {clean:F1} m/s, after {minutes} min {iced:F1} m/s with {thickness * 1000:F0} mm "
            + $"and drag +{share:P0}, warm again {after:F1} m/s");
        Assert.InRange(clean - iced, leastLossMs, 60.0);
        Assert.InRange(sim.State.Position.Z, altitude - 150.0, altitude + 150.0);
        Assert.True(sim.Ice.None);
        Assert.InRange(after, clean - 1.5, clean + 2.5);
    }

    [Fact]
    public void WithoutIcingNothingChangesBitForBit()
    {
        AircraftDefinition definition = Load("spitfire-mk9");
        AircraftSimulator a = Level(definition, 2_000.0, 110.0), b = Level(definition, 2_000.0, 110.0);
        b.IcingEnabled = false;
        b.Icing = Freezing;
        Fly(a, 20.0, 2_000.0, 0.6);
        Fly(b, 20.0, 2_000.0, 0.6);
        Assert.Equal(a.State.Position, b.State.Position);
        Assert.Equal(a.State.VelocityEnu, b.State.VelocityEnu);
    }

    [Fact]
    public void TheIcedWingStallsEarlier()
    {
        AircraftDefinition definition = Load("spitfire-mk9");
        double Slowest(IceState ice)
        {
            AircraftSimulator sim = Level(definition, 2_500.0, 90.0);
            sim.Icing = new IcingConditions(0.0, 0.0, -20.0);
            sim.Ice = ice;
            for (int i = 0; i < 240 * 120 && sim.State.VelocityEnu.Z > -2.0; i++)
            {
                // Hold the height with the nose as high as it needs; wings level.
                Vec3 nose = sim.State.Orientation.Rotate(Vec3.UnitX), right = sim.State.Orientation.Rotate(Vec3.UnitY);
                double wanted = DeterministicMath.Clamp(
                    0.1 + (2_500.0 - sim.State.Position.Z) * 0.02 - sim.State.VelocityEnu.Z * 0.05, -0.1, 0.45);
                sim.Step(new Controls(
                    Elevator: DeterministicMath.Clamp((wanted - nose.Z) * 6.0 - sim.State.AngularVelocityBody.Y * 0.6, -1.0, 1.0),
                    Aileron: DeterministicMath.Clamp(right.Z * 2.0 - sim.State.AngularVelocityBody.X * 0.4, -1.0, 1.0)), Dt);
            }

            return sim.Telemetry.SpeedMs; // where the wing no longer carries the aircraft
        }

        double clean = Slowest(default), iced = Slowest(new IceState(0.05, 0.0, 0.0));
        output.WriteLine($"slowest level speed clean {clean:F1}, iced {iced:F1} m/s");
        Assert.InRange(iced / clean, 1.08, 1.6);
    }

    [Fact]
    public void NoAircraftBreaksInCumulusAtCruiseSpeed()
    {
        CloudTypeSpec cumulus = CloudFieldModelTests.Catalog[CloudType.CumulusMediocris];
        foreach (AircraftDefinition definition in AirborneSpawnTrimmerTests.LoadAll26Aircraft())
        {
            AircraftSimulator sim = Level(definition, 1_500.0, AirborneSpawnTrimmerTests.CruiseSpeedFor(definition));
            var pilot = new BomberPilot();
            double most = 1.0, least = 1.0;
            for (int i = 0; i < 240 * 60; i++)
            {
                // In and out of a cloud every 1.5 km or so.
                double wave = DeterministicMath.Sin(i * Dt * 0.45);
                sim.WindVelocityEnu = new Vec3(5.0, 0.0, wave > 0.0 ? cumulus.UpdraughtMs.Typical * 1.3 * wave : 1.5 * wave);
                sim.TurbulenceIntensity = wave > 0.0 ? cumulus.Turbulence : 0.1;
                Controls c = pilot.Compute(sim.State, default, Dt, new Vec3(0.0, 100_000.0, 1_500.0 - sim.State.Position.Z));
                sim.Step(c, Dt);
                most = System.Math.Max(most, sim.Telemetry.LoadFactorG);
                least = System.Math.Min(least, sim.Telemetry.LoadFactorG);
            }

            output.WriteLine($"{definition.Id}: {least:F2} to {most:F2} g");
            Assert.True(sim.AirframeDamage.IsIntact && !sim.Destroyed, definition.Id);
            Assert.InRange(sim.State.Position.Z, 1_300.0, 1_700.0);
        }
    }

    [Fact]
    public void AStepWithIceDoesNotAllocate()
    {
        AircraftSimulator sim = Level(Load("spitfire-mk9"), 2_000.0, 110.0);
        sim.Icing = Freezing;
        var controls = new Controls(Throttle: 0.6);
        sim.Step(controls, Dt);
        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 500; i++)
        {
            sim.Step(controls, Dt);
        }

        Assert.Equal(0, GC.GetAllocatedBytesForCurrentThread() - before);
    }
}
