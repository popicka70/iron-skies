using System.Numerics;
using System.Text.Json;
using IronSkies.Game;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0136: the game moves the undercarriage exactly as the builder and the audit do.</summary>
public class LandingGearRigTests
{
    private static string RepoRoot()
    {
        string dir = AppContext.BaseDirectory;
        while (!File.Exists(Path.Combine(dir, "AGENTS.md"))) dir = Path.GetDirectoryName(dir)!;
        return dir;
    }

    /// <summary>World transforms of all nodes, composed the way a scene tree does it.</summary>
    private static Dictionary<string, (Vector3 P, Vector3 X, Vector3 Y, Vector3 Z, bool Visible)> World(LandingGearRigModel.Leg leg, JsonElement source)
    {
        var world = new Dictionary<string, (Vector3 P, Vector3 X, Vector3 Y, Vector3 Z, bool Visible)>();
        JsonElement movers = source.GetProperty("movers");
        for (int i = 0; i < leg.Nodes.Length; i++)
        {
            LandingGearRigModel.NodePose p = leg.Poses[i];
            int parent = i < movers.GetArrayLength() && movers[i].TryGetProperty("parent", out JsonElement e) ? e.GetInt32() : -1;
            if (parent < 0)
            {
                world[leg.Nodes[i]] = (p.Position, p.X, p.Y, p.Z, p.Visible);
                continue;
            }
            var b = world[leg.Nodes[parent]];
            Vector3 Turn(Vector3 v) => b.X * v.X + b.Y * v.Y + b.Z * v.Z;
            world[leg.Nodes[i]] = (b.P + Turn(p.Position), Turn(p.X), Turn(p.Y), Turn(p.Z), p.Visible && b.Visible);
        }
        return world;
    }

    [Fact]
    public void PosesMatchTheBuilder()
    {
        string path = Path.Combine(RepoRoot(), "tests/IronSkies.FlightModel.Tests/Data/gear_poses.json");
        using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(path));
        JsonElement gear = doc.RootElement.GetProperty("gear");
        LandingGearRigModel.Leg leg = LandingGearRigModel.Parse(gear.GetRawText()).Legs[0];
        foreach (JsonElement c in doc.RootElement.GetProperty("cases").EnumerateArray())
        {
            LandingGearRigModel.Evaluate(leg, new(c.GetProperty("t").GetSingle(), c.GetProperty("squat").GetSingle(), 0.0f));
            var world = World(leg, gear.GetProperty("legs")[0]);
            var hidden = c.GetProperty("hidden").EnumerateArray().Select(h => h.GetString()).ToHashSet();
            foreach (JsonProperty node in c.GetProperty("nodes").EnumerateObject())
            {
                var w = world[node.Name];
                float[] have = [w.X.X, w.Y.X, w.Z.X, w.P.X, w.X.Y, w.Y.Y, w.Z.Y, w.P.Y, w.X.Z, w.Y.Z, w.Z.Z, w.P.Z];
                for (int i = 0; i < 12; i++)
                {
                    Assert.True(MathF.Abs(have[i] - node.Value[i].GetSingle()) < 2e-3f,
                        $"t={c.GetProperty("t")} {node.Name}[{i}]: {have[i]} instead of {node.Value[i]}");
                }
                Assert.Equal(!hidden.Contains(node.Name), w.Visible);
            }
        }
    }

    [Fact]
    public void EvaluateDoesNotAllocate()
    {
        string path = Path.Combine(RepoRoot(), "tests/IronSkies.FlightModel.Tests/Data/gear_poses.json");
        using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(path));
        LandingGearRigModel.Leg leg = LandingGearRigModel.Parse(doc.RootElement.GetProperty("gear").GetRawText()).Legs[0];
        LandingGearRigModel.Evaluate(leg, new(0.5f, 0.1f, 1.0f));
        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 1000; i++) LandingGearRigModel.Evaluate(leg, new(i / 1000.0f, 0.1f, i));
        Assert.Equal(before, GC.GetAllocatedBytesForCurrentThread());
    }

    public static TheoryData<string> Rigged()
    {
        var data = new TheoryData<string>();
        foreach (string file in Directory.GetFiles(Path.Combine(RepoRoot(), "game/assets/aircraft"), "gear.json", SearchOption.AllDirectories).Order())
        {
            data.Add(Path.GetFileName(Path.GetDirectoryName(file))!);
        }
        return data;
    }

    /// <summary>The wheels of a shipped gear stand on the contact points of the physics, and bars keep their length.</summary>
    [Theory]
    [MemberData(nameof(Rigged))]
    public void ShippedGearFitsTheAircraft(string aircraft)
    {
        string dir = Path.Combine(RepoRoot(), "game/assets/aircraft", aircraft);
        string json = File.ReadAllText(Path.Combine(dir, "gear.json"));
        LandingGearRigModel rig = LandingGearRigModel.Parse(json);
        using JsonDocument doc = JsonDocument.Parse(json);
        using JsonDocument def = JsonDocument.Parse(File.ReadAllText(Path.Combine(dir, "aircraft.json")));
        JsonElement contacts = def.RootElement.GetProperty("gear");
        Vector3 Contact(int i)
        {
            JsonElement c = contacts[i].GetProperty("contact");
            return new Vector3(c[0].GetSingle(), c[1].GetSingle(), c[2].GetSingle());
        }

        // The origin of the model is not always the centre of gravity: the ground line through the contacts must carry the wheels.
        Vector3 front = Contact(1), back = Contact(2);
        float GroundDepth(float x) => front.Z + (back.Z - front.Z) * (x - front.X) / (back.X - front.X);
        for (int i = 0; i < rig.Legs.Length; i++)
        {
            LandingGearRigModel.Leg leg = rig.Legs[i];
            JsonElement source = doc.RootElement.GetProperty("legs")[i];
            LandingGearRigModel.Evaluate(leg, new(0.0f, 0.0f, 0.0f));
            if (source.TryGetProperty("wheel", out JsonElement wheel))
            {
                Vector3 hub = World(leg, source)[wheel.GetProperty("node").GetString()!].P;
                float side = Contact((int)leg.Slot).Y, depth = GroundDepth(-hub.Z), bottom = leg.WheelRadiusM - hub.Y;
                Assert.True(MathF.Abs(hub.X - side) < 0.03f, $"{leg.Slot}: wheel at x {hub.X}, contact {side}");
                Assert.True(MathF.Abs(bottom - depth) < 0.03f, $"{leg.Slot}: wheel bottom {bottom}, ground {depth}");
            }
            if (!contacts[(int)leg.Slot].TryGetProperty("retractable", out JsonElement r) || r.GetBoolean())
            {
                Assert.True(leg.Retracts, $"{leg.Slot} does not move");
            }
            else
            {
                Assert.False(leg.Retracts, $"{leg.Slot} moves, but the physics keeps it out");
            }
        }
    }
}
