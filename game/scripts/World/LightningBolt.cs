using System;
using Godot;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game.World;

/// <summary>
/// The visible channel of flashes that reach the ground, from the cloud base down (spec 0086). It is
/// built when such a flash starts; the light inside the cloud is part of the cloud shader.
/// </summary>
internal sealed partial class LightningBolt : MeshInstance3D
{
    private const double VisibleM = 45_000.0;
    private const float StepM = 90.0f;
    private const int Branches = 3;

    private static readonly StringName ParamPower = new("power");
    private static readonly StringName ParamClearAir = new("clear_air_m");

    private ShaderMaterial? _material;
    private LightningStrike _strike;
    private double _gridEastM, _gridNorthM;

    public static LightningBolt Create() => new()
    {
        Name = "LightningBolt",
        TopLevel = true,
        Visible = false,
        CastShadow = ShadowCastingSetting.Off,
        GIMode = GIModeEnum.Disabled,
        Mesh = new ArrayMesh(),
        MaterialOverride = new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/lightning_bolt.gdshader") },
    };

    /// <summary>Shows a new flash. <paramref name="groundM"/>: height of the ground below it.</summary>
    public void Strike(in LightningStrike strike, double distanceM, double groundM, double visibilityM)
    {
        if (!strike.ToGround || distanceM > VisibleM || strike.CloudBaseM < groundM + 100.0)
        {
            return;
        }

        _strike = strike;
        _material ??= (ShaderMaterial)MaterialOverride;
        _material.SetShaderParameter(ParamClearAir, (float)Math.Clamp(visibilityM / 1.5, 3_000.0, 40_000.0));
        (_gridEastM, _gridNorthM) = (strike.EastM, strike.NorthM);
        Build((float)(strike.CloudBaseM + 250.0), (float)groundM);
    }

    /// <summary>Light and place of this frame. The origin of the grid moves with the player.</summary>
    public void Show(double timeSec, bool calm, double gridOriginEastM, double gridOriginNorthM, Vector3 eye)
    {
        float light = _material is null ? 0.0f : (float)_strike.LightAt(timeSec, calm);
        if (Visible != light > 0.0f)
        {
            Visible = light > 0.0f;
        }

        if (light <= 0.0f)
        {
            return;
        }

        var at = new Vector3((float)(_gridEastM - gridOriginEastM), 0.0f, (float)(gridOriginNorthM - _gridNorthM));
        float east = at.X - eye.X, north = at.Z - eye.Z;
        at.Y = -(east * east + north * north) / (2.0f * 6_371_000.0f); // the ground bends away
        GlobalPosition = at;
        _material!.SetShaderParameter(ParamPower, light);
    }

    private void Build(float topM, float groundM)
    {
        using var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);
        ulong seed = _strike.Id | 1UL;
        int steps = Math.Clamp((int)((topM - groundM) / StepM), 6, 60);
        // It leaves the cloud beside the place that it hits.
        var start = new Vector3(Unit(ref seed) * 500.0f, topM, Unit(ref seed) * 500.0f);
        Path(tool, start, new Vector3(0.0f, groundM, 0.0f), steps, 1.0f, ref seed, Branches);
        var mesh = (ArrayMesh)Mesh;
        mesh.ClearSurfaces();
        tool.Commit(mesh);
        CustomAabb = new Aabb(new Vector3(-3_000.0f, groundM - 200.0f, -3_000.0f), new Vector3(6_000.0f, topM - groundM + 400.0f, 6_000.0f));
    }

    private static void Path(
        SurfaceTool tool, Vector3 from, Vector3 to, int steps, float light, ref ulong seed, int branches)
    {
        Vector3 previous = from;
        float wander = (to - from).Length() / steps * 0.45f;
        Vector3 off = Vector3.Zero;
        for (int i = 1; i <= steps; i++)
        {
            float share = (float)i / steps;
            off = off * 0.85f + new Vector3(Unit(ref seed), 0.25f * Unit(ref seed), Unit(ref seed)) * wander;
            Vector3 next = from.Lerp(to, share) + off * (1.0f - share * share);
            Ribbon(tool, previous, next, light);
            if (branches > 0 && i < steps * 0.7f && Unit(ref seed) > 1.0f - 2.0f * branches / (0.7f * steps))
            {
                branches--;
                float reach = (0.25f + 0.2f * MathF.Abs(Unit(ref seed))) * (from.Y - to.Y);
                Vector3 end = next + new Vector3(Unit(ref seed), -0.8f, Unit(ref seed)) * reach;
                Path(tool, next, end, Math.Max(steps / 3, 3), light * 0.35f, ref seed, 0);
            }

            previous = next;
        }
    }

    private static void Ribbon(SurfaceTool tool, Vector3 a, Vector3 b, float light)
    {
        Vector3 along = (b - a).Normalized();
        Corner(a, -1.0f);
        Corner(b, -1.0f);
        Corner(b, 1.0f);
        Corner(a, -1.0f);
        Corner(b, 1.0f);
        Corner(a, 1.0f);

        void Corner(Vector3 at, float side)
        {
            tool.SetNormal(along);
            tool.SetUV(new Vector2(side, light));
            tool.AddVertex(at);
        }
    }

    private static float Unit(ref ulong state)
    {
        state ^= state << 13;
        state ^= state >> 7;
        state ^= state << 17;
        return (float)((state >> 11) * (2.0 / (1UL << 53)) - 1.0);
    }
}
