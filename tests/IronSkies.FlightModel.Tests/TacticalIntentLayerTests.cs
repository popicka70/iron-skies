using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class TacticalIntentLayerTests
{
    private static string FindRepoRoot()
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
        {
            if (File.Exists(Path.Combine(dir.FullName, "AGENTS.md")))
            {
                return dir.FullName;
            }
        }

        throw new DirectoryNotFoundException("Repository root not found above " + AppContext.BaseDirectory);
    }

    [Fact]
    public void EvaluatesAllSixIntents_WithHysteresis_AndTerrainProtection()
    {
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));
        AircraftState self = AircraftState.CreateAirborne(def, 2500.0, 130.0, 0.0, 0.0, 0.0);

        var layer = new TacticalIntentLayer(updateIntervalTicks: 1, homeDirectionEnu: Vec3.UnitX);

        // 1. Search when contact is unknown
        var unknown = new PerceivedContact(false, false, Vec3.Zero, Vec3.Zero, 5.0);
        Assert.False(layer.Update(in self, 130.0, 1.0, 1.0, 0.0, 200, in unknown, 1.0 / 240.0));
        Assert.Equal(TacticalIntent.Search, layer.CurrentIntent);

        // 2. Engage when target is known ahead at medium range
        Vec3 fwd = self.Orientation.Rotate(Vec3.UnitX);
        var ahead = new PerceivedContact(true, true, fwd * 450.0, Vec3.Zero, 0.0);
        Assert.False(layer.Update(in self, 130.0, 1.0, 1.0, 0.0, 200, in ahead, 1.0 / 240.0));
        Assert.Equal(TacticalIntent.Engage, layer.CurrentIntent);

        // 3. DefensiveBreak when visible threat is closing from behind within 650 m
        var rearThreat = new PerceivedContact(true, true, -fwd * 380.0, fwd * 30.0, 0.0);
        Assert.False(layer.Update(in self, 130.0, 1.0, 1.0, 0.0, 200, in rearThreat, 1.0 / 240.0));
        Assert.Equal(TacticalIntent.DefensiveBreak, layer.CurrentIntent);

        // 4. Extend on close-in low-speed overshoot (< 240 m behind wing line, < 125 m/s)
        var closeBehind = new PerceivedContact(true, true, -fwd * 180.0, Vec3.Zero, 0.0);
        Assert.True(layer.Update(in self, 105.0, 1.0, 1.0, 0.0, 200, in closeBehind, 1.0 / 240.0));
        Assert.Equal(TacticalIntent.Extend, layer.CurrentIntent);
        Controls extendCtrl = layer.ComputeTacticalControls(in self, in closeBehind);
        Assert.False(extendCtrl.Fire);
        Assert.Equal(1.0, extendCtrl.Throttle, 6);

        // 5. Disengage when out of ammo
        Assert.True(layer.Update(in self, 130.0, 1.0, 1.0, 0.0, 0, in ahead, 1.0 / 240.0));
        Assert.Equal(TacticalIntent.Disengage, layer.CurrentIntent);
        Controls disCtrl = layer.ComputeTacticalControls(in self, in ahead);
        Assert.False(disCtrl.Fire);

        // 6. RtbDamaged latches below 0.35 health and remains latched through partial recovery (0.50 < 0.65)
        Assert.True(layer.Update(in self, 130.0, 0.30, 1.0, 0.0, 200, in ahead, 1.0 / 240.0));
        Assert.Equal(TacticalIntent.RtbDamaged, layer.CurrentIntent);
        Assert.True(layer.Update(in self, 130.0, 0.50, 1.0, 0.0, 200, in ahead, 1.0 / 240.0));
        Assert.Equal(TacticalIntent.RtbDamaged, layer.CurrentIntent);

        // Low-altitude terrain protection forces positive pitch-up and wings-level
        AircraftState lowAlt = AircraftState.CreateAirborne(def, 300.0, 130.0, 0.0, 0.0, 0.0);
        Controls lowCtrl = layer.ComputeTacticalControls(in lowAlt, in ahead);
        Assert.True(lowCtrl.Elevator > 0.2);
        Assert.False(lowCtrl.Fire);
    }

    [Fact]
    public void LearnedPilotWithTacticalLayer_AllocatesZeroBytes_AndIsBitExactDeterministic()
    {
        string policyPath = Path.Combine(FindRepoRoot(), "game", "assets", "ai", "policies", "fighter_v1.ispn");
        PolicyNetwork net = PolicyNetwork.Load(policyPath);
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));

        ulong RunSortie(ulong seed, out TacticalIntent finalIntent)
        {
            var perception = new PilotPerception(PerceptionProfile.Average.ApplyCanopy(def.Perception), seed);
            var tactical = new TacticalIntentLayer(homeDirectionEnu: Vec3.UnitX);
            var pilot = new LearnedPilot(net, perception, tactical: tactical);
            var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 2800.0, 130.0, 0.0, 0.0, 0.0), FlatGround.Instance, seed);
            sim.Health = def.StructuralHealth * 0.25; // forces RtbDamaged tactical override
            AircraftState target = AircraftState.CreateAirborne(def, 2820.0, 125.0, DeterministicMath.Pi, 150.0, 800.0);

            for (int tick = 0; tick < 300; tick++)
            {
                Controls c = pilot.Compute(sim, target, 1.0 / 240.0);
                Assert.False(c.Fire);
                sim.Step(c, 1.0 / 240.0);
            }

            finalIntent = pilot.CurrentIntent;
            return sim.State.StateHash();
        }

        ulong h1 = RunSortie(0x0036_C008UL, out TacticalIntent intent1);
        ulong h2 = RunSortie(0x0036_C008UL, out TacticalIntent intent2);
        Assert.Equal(TacticalIntent.RtbDamaged, intent1);
        Assert.Equal(intent1, intent2);
        Assert.Equal(h1, h2);

        // Zero-allocation verification across tactical update + control generation
        var pAlloc = new PilotPerception(PerceptionProfile.Average.ApplyCanopy(def.Perception), 0x0036_A110UL);
        var tacAlloc = new TacticalIntentLayer(updateIntervalTicks: 10);
        var pilotAlloc = new LearnedPilot(net, pAlloc, tactical: tacAlloc);
        var simAlloc = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 2800.0, 130.0, 0.0, 0.0, 0.0), FlatGround.Instance, 0x0036_A110UL);
        simAlloc.Health = def.StructuralHealth * 0.25;
        AircraftState tAlloc = AircraftState.CreateAirborne(def, 2820.0, 125.0, DeterministicMath.Pi, 150.0, 800.0);

        pilotAlloc.Compute(simAlloc, tAlloc, 1.0 / 240.0);
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 240; i++)
            {
                pilotAlloc.Compute(simAlloc, tAlloc, 1.0 / 240.0);
            }
        });
        Assert.Equal(0L, bytes);
    }
}
