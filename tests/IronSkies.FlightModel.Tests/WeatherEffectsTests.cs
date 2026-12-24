using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>Runway grip, warnings, pursuit without sight, message and recording of spec 0087.</summary>
public class WeatherEffectsTests(ITestOutputHelper output)
{
    [Fact]
    public void WetSnowyAndIcyRunwaysNeedMoreRoom()
    {
        double dry = StopDistance(RunwayCondition.Dry);
        double wet = StopDistance(RunwayCondition.From(1.0, 0.0, 10.0));
        double snow = StopDistance(RunwayCondition.From(0.0, 1.0, -5.0));
        double ice = StopDistance(RunwayCondition.From(1.0, 0.0, -5.0));
        output.WriteLine($"stop from 40 m/s: dry {dry:F0}, wet {wet:F0}, snow {snow:F0}, ice {ice:F0} m");
        Assert.Equal(RunwayCondition.Dry, RunwayCondition.From(0.0, 0.0, -20.0));
        Assert.InRange(wet / dry, 1.05, 1.4);
        Assert.InRange(snow / dry, 1.05, 1.5);
        Assert.InRange(ice / dry, 1.8, 4.5);
    }

    private static double StopDistance(RunwayCondition runway)
    {
        AircraftDefinition definition = AirborneSpawnTrimmerTests.LoadAll26Aircraft().First(d => d.Id == "me262-a1a");
        AircraftState state = AircraftState.CreateOnGround(definition, 0.0, speedMs: 40.0);
        double start = state.Position.X, startY = state.Position.Y;
        var sim = new AircraftSimulator(definition, state, new FlatGround()) { Runway = runway };
        for (int i = 0; i < 240 * 120 && sim.State.VelocityEnu.Length > 1.0; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, Brake: 0.6, Elevator: 0.3, GearDown: 1.0), 1.0 / 240.0);
        }

        Assert.False(sim.Crashed, $"{definition.Id} crashed: {sim.CrashCause}");
        double x = sim.State.Position.X - start, y = sim.State.Position.Y - startY;
        return System.Math.Sqrt(x * x + y * y);
    }

    [Fact]
    public void EachStageOfIcingIsReportedOnce()
    {
        var warning = new IceWarning();
        var notices = new List<IceNotice>();
        foreach (double share in new[] { 0.0, 0.02, 0.04, 0.02, 0.04, 0.3, 0.2, 0.3, 0.05, 0.0, 0.0, 0.04, 0.0 })
        {
            if (warning.Update(share) is var notice and not IceNotice.None)
            {
                notices.Add(notice);
            }
        }

        // The first call with no ice must stay silent.
        Assert.Equal(
            [IceNotice.Forming, IceNotice.Heavy, IceNotice.Gone, IceNotice.Forming, IceNotice.Gone], notices);
    }

    [Fact]
    public void ALostTargetIsFollowedOnItsLastCourseAndThenForgotten()
    {
        var memory = new TargetMemory();
        Assert.False(memory.TryGuess(0.0, out _, out _));
        memory.See(new Vec3(1_000.0, 0.0, 2_000.0), new Vec3(0.0, 100.0, 0.0), 5.0);
        Assert.True(memory.TryGuess(15.0, out Vec3 position, out Vec3 velocity));
        Assert.Equal(new Vec3(1_000.0, 1_000.0, 2_000.0), position);
        Assert.Equal(100.0, velocity.Y);
        Assert.False(memory.TryGuess(5.0 + TargetMemory.SearchSec + 0.1, out _, out _));
        Assert.False(memory.TryGuess(6.0, out _, out _)); // given up: only a new sight starts it again
    }

    [Fact]
    public void TheServersChoiceOfEffectsReachesTheClient()
    {
        WeatherPreset calm = WeatherPresetLoader.CreateFallbackCalmPreset();
        foreach (WeatherEffects effects in new[] { WeatherEffects.None, WeatherEffects.LocalAir, WeatherEffects.All })
        {
            byte[] wire = WeatherNetProtocol.Encode(calm, 7UL, 12.5, effects);
            Assert.True(WeatherNetProtocol.TryDecode(wire, out NetWeatherMap map));
            Assert.Equal(effects, map.Effects);
            Assert.Equal(12.5, map.ServerTimeSec);
        }
    }

    [Fact]
    public void ARecordingOnTheGlobeKeepsIcingAndRunway()
    {
        AircraftDefinition definition = AircraftDefinition.TrainingAircraft;
        var input = new GlobeReplayInput(
            new Vec3(1.0, 2.0, 3.0), 0.4, new IcingConditions(0.35, 20.0, -6.5), new RunwayCondition(0.7, 0.03));
        var replay = new ReplayData
        {
            AircraftId = definition.Id,
            InitialState = AircraftState.CreateAirborne(definition, 1000, 100),
            Frames = [new Controls(Throttle: 0.5)],
            Globe = new GlobeReplayFrame(GlobeReplayFrame.Ecef, GlobeReplayFrame.Egm2008, new string('a', 64), "test", 5,
                new Vec3(6_378_420.0, 0, 0), new Vec3(1, 2, 3), Vec3.UnitX, Vec3.UnitY, Vec3.UnitZ, false, 1.0, 0.0, "test"),
            GlobeInputs = [input],
            Weather = WeatherNetProtocol.Encode(WeatherPresetLoader.CreateFallbackCalmPreset(), 1UL),
        };
        byte[] encoded = ReplayCodec.Encode(replay);
        Assert.Equal(8, encoded[4]);
        Assert.True(ReplayCodec.TryDecode(encoded, out ReplayData? decoded));
        Assert.Equal(input, decoded!.GlobeInputs![0]);
        Assert.False(ReplayCodec.TryDecode(encoded[..^1], out _));
    }

    [Fact]
    public void ARecordingOfAFlatFlightKeepsItsStartAndReleases()
    {
        AircraftDefinition definition = AircraftDefinition.TrainingAircraft;
        var replay = new ReplayData
        {
            AircraftId = definition.Id,
            InitialState = AircraftState.CreateAirborne(definition, 1000, 100),
            Frames = [new Controls(Throttle: 0.5, Release: true), new Controls(Jettison: true)],
            Weather = WeatherNetProtocol.Encode(WeatherPresetLoader.CreateFallbackCalmPreset(), 1UL),
            Start = new ReplayStart(0.25, 0.5, "2x250lb"),
        };
        Assert.True(ReplayCodec.TryDecode(ReplayCodec.Encode(replay), out ReplayData? decoded));
        Assert.Equal(replay.Start, decoded!.Start);
        Assert.Equal(replay.Frames, decoded.Frames);
    }
}
