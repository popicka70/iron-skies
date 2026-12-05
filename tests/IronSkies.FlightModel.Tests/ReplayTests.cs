using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Replay;

namespace IronSkies.FlightModel.Tests;

public sealed class ReplayTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void Replay_ReproducesTheRecordedFlight()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var recordedState = AircraftState.CreateAirborne(d, 1200.0, 115.0, 0.4, 100.0, 200.0);
        var initial = recordedState.Clone();
        var sim = new AircraftSimulator(d, recordedState);
        var frames = new Controls[240];

        for (int i = 0; i < frames.Length; i++)
        {
            double t = i * Dt;
            frames[i] = new Controls(
                Elevator: 0.15 * System.Math.Sin(t * 2.0),
                Aileron: 0.08 * System.Math.Cos(t * 1.3),
                Rudder: 0.03,
                Throttle: 0.7,
                TrimElevator: 0.05,
                TrimAileron: -0.15,
                TrimRudder: 0.25);
            sim.Step(frames[i], Dt);
        }

        var replay = new ReplayData
        {
            AircraftId = d.Id,
            InitialState = initial,
            InitialHealth = d.StructuralHealth,
            Dt = Dt,
            Frames = frames,
        };

        byte[] encoded = ReplayCodec.Encode(replay);
        Assert.True(ReplayCodec.TryDecode(encoded, out ReplayData? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(d.Id, decoded!.AircraftId);
        Assert.Equal(frames.Length, decoded.Frames.Length);
        Assert.Equal(-0.15, decoded.Frames[0].TrimAileron);
        Assert.Equal(0.25, decoded.Frames[0].TrimRudder);
        Assert.Equal(3, encoded[4]);

        var replayState = decoded.InitialState.Clone();
        var replayer = new AircraftSimulator(d, replayState);
        replayer.Health = decoded.InitialHealth;
        foreach (Controls controls in decoded.Frames)
        {
            replayer.Step(controls, decoded.Dt);
        }

        Assert.Equal(sim.State.StateHash(), replayer.State.StateHash());
        Assert.Equal(sim.State.FuelKg, replayer.State.FuelKg, 1e-9);
    }

    [Fact]
    public void ReplayCodec_RejectsGarbage()
    {
        Assert.False(ReplayCodec.TryDecode(Array.Empty<byte>(), out _));
        Assert.False(ReplayCodec.TryDecode(new byte[] { 1, 2, 3, 4, 5 }, out _));
    }

    [Fact]
    public void GlobeReplayPreservesExactAxesAndInputsAndRejectsTruncation()
    {
        var definition = AircraftDefinition.TrainingAircraft;
        var replay = new ReplayData
        {
            AircraftId = definition.Id,
            InitialState = AircraftState.CreateAirborne(definition, 1000, 100),
            Frames = [new Controls(Fire: true, Release: true, Jettison: true)],
            Globe = new GlobeReplayFrame(GlobeReplayFrame.Ecef, GlobeReplayFrame.Egm2008,
                new string('a', 64), "test catalog", 5, new Vec3(6_378_420.000123, 123, 456),
                new Vec3(1, 2, 3), Vec3.UnitX, Vec3.UnitY, Vec3.UnitZ, false, 0, 0.2, "test"),
            GlobeInputs = [new(new Vec3(0.0123456789, 0.2, -0.3), 0.02)],
        };
        byte[] encoded = ReplayCodec.Encode(replay);
        Assert.True(ReplayCodec.TryDecode(encoded, out ReplayData? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(replay.Globe, decoded.Globe);
        Assert.Equal(replay.GlobeInputs, decoded.GlobeInputs);
        Assert.Equal(replay.Frames, decoded.Frames);
        Assert.False(ReplayCodec.TryDecode(encoded[..^1], out _));
    }

    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    public void ReplayCodec_LoadsLegacyVersions(byte version)
    {
        var replay = new ReplayData
        {
            AircraftId = "legacy",
            InitialState = AircraftState.CreateAirborne(
                AircraftDefinition.TrainingAircraft, 1000.0, 100.0),
            Frames = new[] { new Controls(Throttle: 0.5) },
            EngineFrames = version == 2
                ? new[] { new[] { new EngineControlFrame(0.5, 0.8, false, false) } }
                : null,
        };

        byte[] encoded = ReplayCodec.Encode(replay);
        encoded[4] = version;

        Assert.True(ReplayCodec.TryDecode(encoded, out ReplayData? decoded));
        Assert.Equal(0.0, decoded!.Frames[0].TrimAileron);
        Assert.Equal(0.0, decoded.Frames[0].TrimRudder);
    }
}
