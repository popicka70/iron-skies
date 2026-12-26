using System;
using System.Collections.Generic;
using System.Numerics;
using System.Text.Json;

namespace IronSkies.Game;

/// <summary>
/// Undercarriage motion from <c>gear.json</c> (spec 0136): legs that swing about their real trunnion, oleos that slide, doors
/// with their own sequence, folding braces and telescoping jacks. The builder and the audit use the same mathematics in
/// <c>tools/gear_kinematics.py</c>; <c>LandingGearRigTests</c> compares both with stored poses.
///
/// Every node has an identity rest rotation and its origin in the pivot, so its pose in its parent is only
/// <c>Translate(pivot - parent pivot + dir * move) * Rotate(axis, deg)</c>. Links are children of the model itself.
/// Engine-free and without allocations after <see cref="Parse"/>.
/// </summary>
public sealed class LandingGearRigModel
{
    private const float Eps = 1e-6f;

    /// <summary>Pose of one node in its parent: position and the columns of its basis.</summary>
    public struct NodePose
    {
        public Vector3 Position, X, Y, Z;
        public bool Visible;
    }

    public enum LegSlot { MainLeft = 0, MainRight = 1, Third = 2 }

    /// <summary>Everything a leg needs for one frame. <c>Up</c>: 0 gear down, 1 gear up.</summary>
    public readonly record struct LegInput(float Up, float SquatM, float SpinRad);

    internal sealed class Mover
    {
        public int Parent = -1;
        public Vector3 Pivot, Axis = Vector3.UnitX, Dir;
        public Vector2[] Deg = [], Move = [];
        public float Hide = 2.0f, OleoMax;
        public Vector3 OleoDir;
        public bool Airframe;
    }

    internal sealed class Link
    {
        public bool Fold;
        public int Leg, From = -1;
        public Vector3 A, B, Knee, Hinge;
        public float Hide = 2.0f;
    }

    public sealed class Leg
    {
        internal Mover[] Movers = [];
        internal Link[] Links = [];
        internal float Start, Span = 1.0f;
        internal int WheelIndex = -1;
        internal Vector3 WheelAxis;
        internal Vector3[] WorldP = [], WorldX = [], WorldY = [], WorldZ = [];

        public LegSlot Slot { get; internal set; }

        /// <summary>Names of all nodes: first the movers, then two for every link.</summary>
        public string[] Nodes { get; internal set; } = [];

        /// <summary>Doors and links that hang on the airframe: they stay when the leg is shot away.</summary>
        public bool[] OnAirframe { get; internal set; } = [];

        public NodePose[] Poses { get; internal set; } = [];
        public float WheelRadiusM { get; internal set; }
        public string? WheelNode { get; internal set; }

        /// <summary>Wheel centre in the model with the gear down and the oleo extended.</summary>
        public Vector3 WheelRest { get; internal set; }
        public bool Retracts { get; internal set; }
    }

    public Leg[] Legs { get; private init; } = [];

    public Leg? Find(LegSlot slot)
    {
        foreach (Leg leg in Legs)
        {
            if (leg.Slot == slot) return leg;
        }
        return null;
    }

    // --- loading ----------------------------------------------------------------------------------

    /// <summary>Reads <c>gear.json</c>. Throws <see cref="FormatException"/> when the file does not fit together.</summary>
    public static LandingGearRigModel Parse(string json)
    {
        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;
        if (!root.TryGetProperty("version", out JsonElement version) || version.GetInt32() != 1)
        {
            throw new FormatException("gear.json: only version 1 is known");
        }

        var legs = new List<Leg>(3);
        foreach (JsonElement e in root.GetProperty("legs").EnumerateArray())
        {
            legs.Add(ParseLeg(e));
        }
        return new LandingGearRigModel { Legs = legs.ToArray() };
    }

    private static Leg ParseLeg(JsonElement e)
    {
        string id = e.GetProperty("id").GetString() ?? "";
        var leg = new Leg
        {
            Slot = id switch
            {
                "mainL" => LegSlot.MainLeft,
                "mainR" => LegSlot.MainRight,
                "third" => LegSlot.Third,
                _ => throw new FormatException($"gear.json: leg id '{id}'"),
            },
            Start = Number(e, "start", 0.0f),
            Span = Number(e, "span", 1.0f),
        };
        var names = new List<string>();
        var airframe = new List<bool>();
        var movers = new List<Mover>();
        foreach (JsonElement m in e.GetProperty("movers").EnumerateArray())
        {
            var mover = new Mover
            {
                Parent = (int)Number(m, "parent", -1.0f),
                Pivot = Vector(m, "pivot"),
                Axis = m.TryGetProperty("axis", out _) ? Vector3.Normalize(Vector(m, "axis")) : Vector3.UnitX,
                Dir = Vector(m, "dir"),
                Deg = Keys(m, "deg"),
                Move = Keys(m, "move"),
                Hide = Number(m, "hide", 2.0f),
                Airframe = m.TryGetProperty("airframe", out JsonElement a) && a.GetBoolean(),
            };
            if (m.TryGetProperty("oleo", out JsonElement oleo))
            {
                mover.OleoDir = Vector(oleo, "dir");
                mover.OleoMax = Number(oleo, "max", 0.0f);
            }
            if (mover.Parent >= movers.Count)
            {
                throw new FormatException($"gear.json: leg {id}: a parent must come before its child");
            }
            leg.Retracts |= mover.Deg.Length > 0 || mover.Move.Length > 0;
            names.Add(m.GetProperty("node").GetString()!);
            airframe.Add(mover.Airframe || (mover.Parent >= 0 && airframe[mover.Parent]));
            movers.Add(mover);
        }

        var links = new List<Link>();
        if (e.TryGetProperty("links", out JsonElement list))
        {
            foreach (JsonElement k in list.EnumerateArray())
            {
                var link = new Link
                {
                    Fold = k.GetProperty("kind").GetString() == "fold",
                    Leg = (int)Number(k, "leg", 0.0f),
                    From = (int)Number(k, "from", -1.0f),
                    A = Vector(k, "a"),
                    B = Vector(k, "b"),
                    Knee = Vector(k, "k"),
                    Hinge = Vector3.Normalize(Vector(k, "hinge")),
                    Hide = Number(k, "hide", 2.0f),
                };
                if ((uint)link.Leg >= (uint)movers.Count || link.From >= movers.Count)
                {
                    throw new FormatException($"gear.json: leg {id}: a link refers to a mover that does not exist");
                }
                names.Add(k.GetProperty("node").GetString()!);
                names.Add(k.GetProperty("node2").GetString()!);
                airframe.Add(false);
                airframe.Add(false);
                links.Add(link);
            }
        }

        leg.Movers = movers.ToArray();
        leg.Links = links.ToArray();
        leg.Nodes = names.ToArray();
        leg.OnAirframe = airframe.ToArray();
        leg.Poses = new NodePose[names.Count];
        leg.WorldP = new Vector3[movers.Count];
        leg.WorldX = new Vector3[movers.Count];
        leg.WorldY = new Vector3[movers.Count];
        leg.WorldZ = new Vector3[movers.Count];
        if (e.TryGetProperty("wheel", out JsonElement wheel))
        {
            leg.WheelIndex = names.IndexOf(wheel.GetProperty("node").GetString()!);
            leg.WheelNode = names[leg.WheelIndex];
            leg.WheelRest = movers[leg.WheelIndex].Pivot;
            leg.WheelAxis = Vector3.Normalize(Vector(wheel, "axis"));
            leg.WheelRadiusM = Number(wheel, "radius", 0.0f);
        }
        return leg;
    }

    private static float Number(JsonElement e, string name, float fallback) =>
        e.TryGetProperty(name, out JsonElement v) ? v.GetSingle() : fallback;

    private static Vector3 Vector(JsonElement e, string name) =>
        e.TryGetProperty(name, out JsonElement v) ? new Vector3(v[0].GetSingle(), v[1].GetSingle(), v[2].GetSingle()) : Vector3.Zero;

    private static Vector2[] Keys(JsonElement e, string name)
    {
        if (!e.TryGetProperty(name, out JsonElement v)) return [];
        var keys = new Vector2[v.GetArrayLength()];
        for (int i = 0; i < keys.Length; i++) keys[i] = new Vector2(v[i][0].GetSingle(), v[i][1].GetSingle());
        return keys;
    }

    // --- motion -----------------------------------------------------------------------------------

    /// <summary>Keyed value with an eased start and stop on every segment.</summary>
    public static float Track(ReadOnlySpan<Vector2> keys, float t)
    {
        if (keys.Length == 0) return 0.0f;
        if (t <= keys[0].X) return keys[0].Y;
        for (int i = 1; i < keys.Length; i++)
        {
            if (t < keys[i].X)
            {
                Vector2 a = keys[i - 1], b = keys[i];
                float x = (t - a.X) / MathF.Max(b.X - a.X, Eps);
                return a.Y + (b.Y - a.Y) * x * x * (3.0f - 2.0f * x);
            }
        }
        return keys[^1].Y;
    }

    /// <summary>Writes the pose of every node of the leg into <see cref="Leg.Poses"/>.</summary>
    public static void Evaluate(Leg leg, in LegInput input)
    {
        float up = float.IsFinite(input.Up) ? input.Up : 0.0f;
        float t = Math.Clamp((up - leg.Start) / MathF.Max(leg.Span, Eps), 0.0f, 1.0f);
        Mover[] movers = leg.Movers;
        for (int i = 0; i < movers.Length; i++)
        {
            Mover m = movers[i];
            Vector3 origin = m.Parent >= 0 ? movers[m.Parent].Pivot : Vector3.Zero;
            Vector3 p = m.Pivot - origin + m.Dir * Track(m.Move, t);
            if (m.OleoMax > 0.0f && input.SquatM > 0.0f && t < 0.02f)
            {
                // The ground pushes the wheel straight up; the strut is raked, so it slides a little further.
                float slide = input.SquatM / MathF.Max(m.OleoDir.Y, 0.5f);
                p += m.OleoDir * MathF.Min(slide, m.OleoMax);
            }
            float angle = i == leg.WheelIndex ? input.SpinRad : 0.0f;
            Vector3 axis = i == leg.WheelIndex ? leg.WheelAxis : m.Axis;
            if (m.Deg.Length > 0) angle += Track(m.Deg, t) * (MathF.PI / 180.0f);
            Rotation(axis, angle, out Vector3 x, out Vector3 y, out Vector3 z);
            ref NodePose pose = ref leg.Poses[i];
            pose.Position = p;
            pose.X = x;
            pose.Y = y;
            pose.Z = z;
            pose.Visible = t < m.Hide;
            if (m.Parent < 0)
            {
                (leg.WorldP[i], leg.WorldX[i], leg.WorldY[i], leg.WorldZ[i]) = (p, x, y, z);
            }
            else
            {
                int k = m.Parent;
                leg.WorldP[i] = leg.WorldP[k] + Turn(leg, k, p);
                leg.WorldX[i] = Turn(leg, k, x);
                leg.WorldY[i] = Turn(leg, k, y);
                leg.WorldZ[i] = Turn(leg, k, z);
            }
        }

        for (int i = 0; i < leg.Links.Length; i++)
        {
            Link link = leg.Links[i];
            Vector3 b = leg.WorldP[link.Leg] + Turn(leg, link.Leg, link.B - movers[link.Leg].Pivot);
            Vector3 a = link.A, hinge = link.Hinge;
            if (link.From >= 0)
            {
                a = leg.WorldP[link.From] + Turn(leg, link.From, link.A - movers[link.From].Pivot);
                hinge = Turn(leg, link.From, hinge);
            }
            ref NodePose first = ref leg.Poses[movers.Length + 2 * i];
            ref NodePose second = ref leg.Poses[movers.Length + 2 * i + 1];
            SolveLink(link, a, b, hinge, ref first, ref second);
            first.Visible = second.Visible = t < link.Hide;
        }
    }

    private static void SolveLink(Link link, Vector3 a, Vector3 b, Vector3 hinge, ref NodePose first, ref NodePose second)
    {
        Vector3 now = b - a;
        float d = MathF.Max(now.Length(), Eps);
        Vector3 u = now / d;
        if (!link.Fold)
        {
            Frame(Vector3.Normalize(link.B - link.A), link.Hinge, u, hinge, ref first);
            second = first;
            first.Position = a;
            second.Position = b;
            return;
        }

        Vector3 upper = link.Knee - link.A, lower = link.B - link.Knee;
        float l1 = MathF.Max(upper.Length(), Eps), l2 = MathF.Max(lower.Length(), Eps);
        float reach = MathF.Min(MathF.Max(d, MathF.Abs(l1 - l2) + Eps), l1 + l2);
        float along = (l1 * l1 - l2 * l2 + reach * reach) / (2.0f * reach);
        float height = MathF.Sqrt(MathF.Max(l1 * l1 - along * along, 0.0f));
        Vector3 square = Vector3.Normalize(hinge - u * Vector3.Dot(hinge, u));
        Vector3 knee = a + u * along + Vector3.Cross(square, u) * height;
        Vector3 tip = a + u * reach;
        Frame(upper / l1, link.Hinge, Vector3.Normalize(knee - a), hinge, ref first);
        Frame(lower / l2, link.Hinge, Vector3.Normalize(tip - knee), hinge, ref second);
        first.Position = a;
        second.Position = knee;
    }

    /// <summary>The rotation that takes a bar from <paramref name="u0"/> to <paramref name="u"/> and keeps its hinge pin square.</summary>
    private static void Frame(Vector3 u0, Vector3 hinge0, Vector3 u, Vector3 hinge, ref NodePose pose)
    {
        Vector3 n0 = Vector3.Normalize(hinge0 - u0 * Vector3.Dot(hinge0, u0)), w0 = Vector3.Cross(u0, n0);
        Vector3 n = Vector3.Normalize(hinge - u * Vector3.Dot(hinge, u)), w = Vector3.Cross(u, n);
        pose.X = u * u0.X + n * n0.X + w * w0.X;
        pose.Y = u * u0.Y + n * n0.Y + w * w0.Y;
        pose.Z = u * u0.Z + n * n0.Z + w * w0.Z;
    }

    private static Vector3 Turn(Leg leg, int i, Vector3 v) => leg.WorldX[i] * v.X + leg.WorldY[i] * v.Y + leg.WorldZ[i] * v.Z;

    private static void Rotation(Vector3 a, float angle, out Vector3 x, out Vector3 y, out Vector3 z)
    {
        if (angle == 0.0f)
        {
            (x, y, z) = (Vector3.UnitX, Vector3.UnitY, Vector3.UnitZ);
            return;
        }
        (float s, float c) = MathF.SinCos(angle);
        float k = 1.0f - c;
        x = new Vector3(c + a.X * a.X * k, a.Y * a.X * k + a.Z * s, a.Z * a.X * k - a.Y * s);
        y = new Vector3(a.X * a.Y * k - a.Z * s, c + a.Y * a.Y * k, a.Z * a.Y * k + a.X * s);
        z = new Vector3(a.X * a.Z * k + a.Y * s, a.Y * a.Z * k - a.X * s, c + a.Z * a.Z * k);
    }
}
