using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class TakeoffPilotTests
{
    private const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / System.Math.PI;
    private readonly ITestOutputHelper _output;

    public TakeoffPilotTests(ITestOutputHelper output) => _output = output;

    public static IEnumerable<object[]> AllAircraftTheoryData()
    {
        string root = Path.Combine(AppContext.BaseDirectory, "aircraft");
        return Directory.GetDirectories(root)
            .Where(dir => File.Exists(Path.Combine(dir, "aircraft.json")))
            .Select(Path.GetFileName)
            .OrderBy(id => id, StringComparer.Ordinal)
            .Select(id => new object[] { id! });
    }

    [Fact]
    public void Controls_AdvanceThrottleProgressively()
    {
        AircraftDefinition definition = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateOnGround(definition, 0.0), FlatGround.Instance);
        var pilot = new TakeoffPilot(definition);

        Controls first = pilot.Compute(sim.State, sim.Telemetry, Dt);
        for (int i = 1; i < 2 * 240; i++)
        {
            pilot.Compute(sim.State, sim.Telemetry, Dt);
        }

        Controls middle = pilot.Compute(sim.State, sim.Telemetry, Dt);
        for (int i = 2 * 240 + 1; i < 4 * 240; i++)
        {
            pilot.Compute(sim.State, sim.Telemetry, Dt);
        }

        Controls full = pilot.Compute(sim.State, sim.Telemetry, Dt);
        Assert.InRange(first.Throttle, 0.50, 0.51);
        Assert.InRange(middle.Throttle, 0.74, 0.76);
        Assert.Equal(1.0, full.Throttle, 12);
    }

    [Fact]
    public void LoadsTakeoffProfileFromAircraftData()
    {
        AircraftDefinition definition = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "a20g"));

        Assert.Equal(49.2, definition.Takeoff.RotateSpeedMs);
        Assert.Equal(8.0 * DeterministicMath.DegToRad,
            definition.Takeoff.PitchTargetRad!.Value, 12);
        Assert.Equal(0.0, definition.Takeoff.Flaps);
        Assert.Equal(4.0, definition.Takeoff.ThrottleRampSeconds);
    }

    [Fact]
    public void Compute_DoesNotAllocate()
    {
        AircraftDefinition definition = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateOnGround(definition, 0.0), FlatGround.Instance);
        var pilot = new TakeoffPilot(definition);
        pilot.Compute(sim.State, sim.Telemetry, Dt);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                pilot.Compute(sim.State, sim.Telemetry, Dt);
            }
        });

        Assert.Equal(0, allocated);
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void All26Aircraft_TakeoffCleanlyWithinControlBounds(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));
        var state = AircraftState.CreateOnGround(d, 0.0, 0.0);
        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        var pilot = new TakeoffPilot(d);

        double startY = sim.State.Position.Y;
        bool succeeded = false;
        int finishTick = 0;
        for (int tick = 1; tick <= 60 * 240; tick++)
        {
            Controls c = pilot.Compute(sim.State, sim.Telemetry, Dt);
            sim.Step(c, Dt);
            if (!sim.Telemetry.OnGround && sim.State.Position.Z > 15.0
                && sim.Telemetry.SpeedMs >= pilot.RotateSpeedMs
                && sim.State.VelocityEnu.Z > 0.0)
            {
                succeeded = true;
                finishTick = tick;
                break;
            }
        }

        double distM = sim.State.Position.Y - startY;
        double maxBankDeg = pilot.MaximumBankRad * RadToDeg;
        double maxHeadingDeg = pilot.MaximumHeadingErrorRad * RadToDeg;
        _output.WriteLine(
            $"{id,-14} ok={succeeded} dist={distM:F0}m tick={finishTick} agl={sim.State.Position.Z:F1}m v={sim.Telemetry.SpeedMs:F1}m/s maxBank={maxBankDeg:F2}deg maxHdg={maxHeadingDeg:F2}deg");

        Assert.True(succeeded, $"{id}: did not reach 15 m AGL within 60 s (maxBank={maxBankDeg:F2}, maxHdg={maxHeadingDeg:F2})");
        Assert.True(!sim.Crashed && !sim.Destroyed, $"{id}: crashed/destroyed on takeoff");
        Assert.True(maxBankDeg < 15.0, $"{id}: maxBank={maxBankDeg:F2} deg >= 15 deg");
        Assert.True(maxHeadingDeg < 10.0, $"{id}: maxHeading={maxHeadingDeg:F2} deg >= 10 deg");
        double minDistM = sim.Definition.Era == IronSkies.FlightModel.Combat.AircraftEra.Ww1 ? 150.0 : 250.0;
        Assert.InRange(distM, minDistM, 2500.0);
    }

    [Fact]
    public void NoseUpTricycle_WithoutExplicitPitch_RotatesAboveItsGroundAttitude()
    {
        // The P-39 stands about 6 deg nose-up. With the wrong sign the default target was 2 deg, so
        // the pilot pushed the nose down at rotation speed and the run grew from about 380 m to 1,540 m.
        string source = Path.Combine(AppContext.BaseDirectory, "aircraft", "p39q");
        string copy = Directory.CreateTempSubdirectory("p39q-default-pitch-").FullName;
        try
        {
            foreach (string file in Directory.GetFiles(source))
            {
                File.Copy(file, Path.Combine(copy, Path.GetFileName(file)));
            }
            string json = Path.Combine(copy, "aircraft.json");
            var node = System.Text.Json.Nodes.JsonNode.Parse(File.ReadAllText(json))!;
            Assert.True(node["takeoff"]!.AsObject().Remove("takeoffPitchDeg"));
            File.WriteAllText(json, node.ToJsonString());

            AircraftDefinition d = AircraftLoader.LoadFromDirectory(copy);
            var sim = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
            var pilot = new TakeoffPilot(d);
            for (int i = 0; i < 60 * 240 && (sim.Telemetry.OnGround || i < 240); i++)
            {
                sim.Step(pilot.Compute(sim.State, sim.Telemetry, Dt), Dt);
            }

            Assert.False(sim.Telemetry.OnGround);
            double run = sim.State.Position.Y;
            Assert.True(run < 800.0, $"lift-off after {run:F0} m");
        }
        finally
        {
            Directory.Delete(copy, recursive: true);
        }
    }
}
