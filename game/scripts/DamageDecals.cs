using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Presentation-only battle damage: bullet-hole and scorch quads placed on
/// places sampled from the skin (<see cref="SkinAnchorModel"/>) when the authoritative damage model degrades.
/// The simulation is untouched; decals are offset along the surface normal so
/// they cannot z-fight, and the count is capped.
/// </summary>
public sealed partial class DamageDecals : Node3D
{
    private sealed record Anchor(Vector3 Position, Vector3 Normal, float Size);

    private const float SurfaceOffset = 0.018f;
    private const float ScorchOffset = 0.028f;

    private string _aircraftId = "";
    private readonly List<MeshInstance3D> _holes = new();
    private QuadMesh? _quad;
    private StandardMaterial3D? _holeMaterial;
    private StandardMaterial3D? _scorchMaterial;
    private MeshInstance3D? _scorch;
    private int _spawned;
    private int _processedHitTotal;
    private const int MaxHoles = 12;
    private const int HoleStride = 17;
    private uint _detachedMask;

    /// <summary>What the skin of one aircraft type gives: places for holes, and frame stubs that fit its cuts.</summary>
    private sealed record SkinData(Anchor[] Anchors, AirframeDamageVisualModel.BreakStubSpec[] Stubs);

    private static readonly Dictionary<string, Task<SkinData>> s_skinCache = new(StringComparer.Ordinal);

    // Parts that move, turn, open or are glass: a hole would stay behind or hang in the air.
    private static readonly string[] s_notFixedSkin =
    {
        "Prop", "Spinner", "Gear", "Aileron", "Flap", "Elevator", "Rudder", "Slat", "Door", "Canopy", "Windscreen", "Glass",
        "Cockpit", "Pilot", "Needle", "Turret", "Gun", "Antenna", "Light", "Hardware", "Crew", "Interior",
    };

    public void Build(string aircraftId, Node3D model, AirframeDamageVisualModel.FractureBounds bounds, AirframeHitboxLayout? layout)
    {
        _aircraftId = aircraftId;
        _quad = new QuadMesh { Size = Vector2.One };
        _holeMaterial = LoadDecal(HoleTexture);
        _scorchMaterial = LoadDecal(ScorchTexture);

        _skin = ResolveSkin(aircraftId, model, bounds, layout);
    }

    /// <summary>
    /// A hole and a scorch mark for the pipeline prewarm. The shader of these materials compiled at the
    /// first hit in a fight, in one frame of 21 ms.
    /// </summary>
    internal static void AddPrewarmMarks(Node3D parent)
    {
        foreach (string path in (ReadOnlySpan<string>)[HoleTexture, ScorchTexture])
        {
            parent.AddChild(new MeshInstance3D
            {
                Mesh = new QuadMesh { Size = new Vector2(0.01f, 0.01f) },
                MaterialOverride = LoadDecal(path),
                Position = new Vector3(0.0f, -5000.0f, 0.0f),
                ExtraCullMargin = 1_000_000.0f,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });
        }
    }

    private const string HoleTexture = "res://assets/aircraft/damage/bullet_hole.png";
    private const string ScorchTexture = "res://assets/aircraft/damage/scorch.png";

    private Task<SkinData>? _skin;

    /// <summary>
    /// Sampling takes 20 to 40 ms once per aircraft type, so it runs on a worker. The first hole or stub waits for it;
    /// normally it is long done.
    /// </summary>
    private SkinData Skin => _skin?.Result ?? s_noSkin;

    private static readonly SkinData s_noSkin = new([], []);

    /// <summary>Frame stubs in the order of <c>FillBreakStubs</c>, fitted to the skin; empty without a layout.</summary>
    internal AirframeDamageVisualModel.BreakStubSpec[] FittedStubs => Skin.Stubs;

    /// <summary>Anchors come from the model itself, once per aircraft type, so no hole can float or sink in.</summary>
    private static Task<SkinData> ResolveSkin(
        string aircraftId, Node3D model, AirframeDamageVisualModel.FractureBounds bounds, AirframeHitboxLayout? layout)
    {
        if (s_skinCache.TryGetValue(aircraftId, out Task<SkinData>? cached)) return cached;
        var parts = new List<(MeshSurfaceData Surface, Transform3D Pose)>(64);
        CollectSkin(model, Transform3D.Identity, parts);
        Task<SkinData> work = Task.Run(() => MeasureSkin(aircraftId, parts, in bounds, layout));
        s_skinCache[aircraftId] = work;
        return work;
    }

    /// <summary>Pure geometry, no engine objects: safe on a worker. A failure costs the holes, not the game.</summary>
    private static SkinData MeasureSkin(
        string aircraftId, List<(MeshSurfaceData Surface, Transform3D Pose)> parts,
        in AirframeDamageVisualModel.FractureBounds bounds, AirframeHitboxLayout? layout)
    {
        try
        {
            return MeasureSkinCore(TrianglesOf(parts), in bounds, layout);
        }
        catch (Exception e)
        {
            GD.PushError($"DamageDecals: skin of {aircraftId} not measured: {e.Message}");
            return s_noSkin;
        }
    }

    private static SkinData MeasureSkinCore(
        float[] soup, in AirframeDamageVisualModel.FractureBounds bounds, AirframeHitboxLayout? layout)
    {
        SkinAnchorModel.SkinAnchor[] found = SkinAnchorModel.Sample(soup);
        var anchors = new Anchor[found.Length];
        for (int i = 0; i < found.Length; i++)
        {
            SkinAnchorModel.SkinAnchor f = found[i];
            anchors[i] = new Anchor(new Vector3(f.X, f.Y, f.Z), new Vector3(f.NormalX, f.NormalY, f.NormalZ), f.SizeM);
        }

        var stubs = new AirframeDamageVisualModel.BreakStubSpec[layout is null ? 0 : AirframeDamageVisualModel.MaxBreakStubs];
        if (layout is not null)
        {
            int count = AirframeDamageVisualModel.FillBreakStubs(stubs, 0u, in bounds, layout);
            for (int i = 0; i < count; i++) stubs[i] = AirframeDamageVisualModel.FitStubToSkin(in stubs[i], soup);
        }

        return new SkinData(anchors, stubs);
    }

    /// <summary>
    /// Lists the parts of the fixed skin. Not with <c>Mesh.GetFaces</c>: it waits for the GPU at each part and builds
    /// a search tree, together 27 to 38 ms in the frame in which a new type joins. A preload has the surfaces already.
    /// </summary>
    private static void CollectSkin(Node node, Transform3D parent, List<(MeshSurfaceData Surface, Transform3D Pose)> parts)
    {
        string name = node.NameText();
        foreach (string token in s_notFixedSkin)
        {
            if (name.Contains(token, StringComparison.Ordinal)) return;
        }

        Transform3D pose = node is Node3D n3d ? parent * n3d.Transform : parent;
        if (node is MeshInstance3D { Mesh: ArrayMesh mesh })
        {
            for (int s = 0; s < mesh.GetSurfaceCount(); s++)
            {
                if (mesh.SurfaceGetPrimitiveType(s) == Mesh.PrimitiveType.Triangles)
                {
                    parts.Add((MeshReadback.Read(mesh, s), pose));
                }
            }
        }

        int count = node.GetChildCount();
        for (int i = 0; i < count; i++) CollectSkin(node.GetChild(i), pose, parts);
    }

    private static float[] TrianglesOf(List<(MeshSurfaceData Surface, Transform3D Pose)> parts)
    {
        var triangles = new List<float>(200_000);
        foreach ((MeshSurfaceData surface, Transform3D pose) in parts)
        {
            Vector3[] vertices = surface.Vertices;
            int[] indices = surface.Indices;
            int corners = indices.Length > 0 ? indices.Length : vertices.Length;
            // Rounded like GetFaces, so that the choice between equally good places stays the same.
            Vector3 Corner(int i)
            {
                Vector3 v = vertices[indices.Length > 0 ? indices[i] : i];
                return pose * new Vector3(Rounded(v.X), Rounded(v.Y), Rounded(v.Z));
            }

            for (int i = 0; i + 2 < corners; i += 3)
            {
                // Godot winds front faces clockwise; the sampler wants them counter-clockwise.
                Append(triangles, Corner(i));
                Append(triangles, Corner(i + 2));
                Append(triangles, Corner(i + 1));
            }
        }

        return triangles.ToArray();
    }

    private static float Rounded(float metres) => (float)Mathf.Snapped(metres, (double)0.0001f);

    private static void Append(List<float> triangles, Vector3 v)
    {
        triangles.Add(v.X);
        triangles.Add(v.Y);
        triangles.Add(v.Z);
    }

    public void Update(DamageModel damage, DamageTarget? target = null)
    {
        if (_quad is null || _holeMaterial is null)
        {
            return;
        }

        // Showcase combat FX: place bullet holes at ballistic impact points recorded on
        // DamageTarget (exact MH434 projection for spitfire-mk9; nearest calibrated surface
        // anchor zone with deterministic tangent jitter for all other 25 aircraft).
        if (target is not null && AircraftVisual.UsesShowcaseCombatFx(_aircraftId))
        {
            bool isSpitfireMk9 = string.Equals(_aircraftId, "spitfire-mk9", StringComparison.Ordinal);
            int total = target.HitPointTotal;
            if (total < _processedHitTotal)
            {
                _processedHitTotal = 0;
            }
            while (_processedHitTotal < total && _spawned < MaxHoles)
            {
                int idx = _processedHitTotal % DamageTarget.MaxRecordedHitPoints;
                if (idx < target.HitPointCount)
                {
                    Vec3 bodyPt = target.HitPointBody(idx);
                    if (isSpitfireMk9)
                    {
                        var projected = SpitfireCombatFxModel.ProjectHitPointToAirframe(bodyPt.X, bodyPt.Y, bodyPt.Z);
                        SpawnHoleAt(
                            new Vector3(projected.PositionGodot.X, projected.PositionGodot.Y, projected.PositionGodot.Z),
                            new Vector3(projected.NormalGodot.X, projected.NormalGodot.Y, projected.NormalGodot.Z),
                            projected.SizeM);
                    }
                    else
                    {
                        SpawnHoleNearBodyHit(bodyPt, _spawned);
                    }
                    _spawned++;
                }
                _processedHitTotal++;
            }
            _processedHitTotal = total;
        }

        if ((_spawned > 0 || _scorch is not null) && damage.StructuralFraction >= 1.0 && damage.EngineDamage <= 0.0
            && (target is null || target.HitPointTotal == 0))
        {
            Clear(); // repaired or respawned
        }

        double level = Math.Max(1.0 - damage.StructuralFraction, damage.EngineDamage);
        int wanted = Math.Clamp((int)Math.Floor(level * 12.0), 0, MaxHoles);
        while (_spawned < wanted)
        {
            SpawnHole(_spawned);
            _spawned++;
        }

        if (_scorch is null && _scorchMaterial is not null
            && (damage.EngineDamage > 0.30 || damage.Fire > 0.02))
        {
            SpawnScorch();
        }
    }

    /// <summary>Hides the holes of panels that have broken off.</summary>
    public void SyncDetached(uint detachedMask, in AirframeDamageVisualModel.FractureBounds bounds)
    {
        if (detachedMask == _detachedMask && detachedMask == 0u) return;
        _detachedMask = detachedMask;
        foreach (MeshInstance3D hole in _holes)
        {
            Vector3 p = hole.Position;
            hole.Visible = !AirframeDamageVisualModel.IsPointDetached(p.X, p.Y, p.Z, detachedMask, in bounds);
        }
    }

    private void Clear()
    {
        foreach (MeshInstance3D hole in _holes) hole.QueueFree();
        _holes.Clear();
        _scorch?.QueueFree();
        _scorch = null;
        _spawned = 0;
        _processedHitTotal = 0;
    }

    private void SpawnHoleNearBodyHit(Vec3 bodyPt, int index)
    {
        if (Skin.Anchors.Length == 0) return;
        // Convert sim body (+X fwd, +Y right, +Z down) -> Godot (+X right, +Y up, -Z fwd)
        // and snap onto the nearest calibrated skin anchor for this airframe so decals
        // sit flush on the real hull/wing skin without floating or clipping.
        Vector3 hitGodot = new(
            float.IsFinite((float)bodyPt.Y) ? (float)bodyPt.Y : 0.0f,
            float.IsFinite((float)-bodyPt.Z) ? (float)-bodyPt.Z : 0.25f,
            float.IsFinite((float)-bodyPt.X) ? (float)-bodyPt.X : 0.0f);

        int bestIdx = 0;
        float bestDistSq = float.PositiveInfinity;
        for (int i = 0; i < Skin.Anchors.Length; i++)
        {
            float dSq = Skin.Anchors[i].Position.DistanceSquaredTo(hitGodot);
            if (dSq < bestDistSq)
            {
                bestDistSq = dSq;
                bestIdx = i;
            }
        }

        Anchor anchor = Skin.Anchors[bestIdx];
        Vector3 tangent = anchor.Normal.Cross(Vector3.Up);
        if (tangent.LengthSquared() < 0.01f)
        {
            tangent = anchor.Normal.Cross(Vector3.Right);
        }
        tangent = tangent.Normalized();
        float jitter = ((index * 37) % 9 - 4) * 0.032f;
        SpawnHoleAt(anchor.Position + tangent * jitter, anchor.Normal, anchor.Size);
    }

    private void SpawnHoleAt(Vector3 position, Vector3 normal, float size)
    {
        Vector3 n = normal.LengthSquared() > 1e-4f ? normal.Normalized() : Vector3.Up;
        var hole = new MeshInstance3D
        {
            Mesh = _quad,
            MaterialOverride = _holeMaterial,
            Transform = new Transform3D(
                Basis.LookingAt(
                    -n,
                    Mathf.Abs(n.Y) > 0.9f ? Vector3.Back : Vector3.Up)
                    // Local axes: scaling in model axes stretched every hole along the fuselage.
                    .ScaledLocal(new Vector3(size, size, 1.0f)),
                position + n * SurfaceOffset),
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        ApplyRange(hole);
        AddChild(hole);
        _holes.Add(hole);
    }

    private void SpawnHole(int index)
    {
        if (Skin.Anchors.Length == 0) return;
        // The anchors run along the airframe; a stride spreads the first few hits over fuselage and wings.
        Anchor anchor = Skin.Anchors[index * HoleStride % Skin.Anchors.Length];
        // Reusing an anchor cycles it, so jitter repeats so they do not stack.
        float jitter = ((index * 37) % 9 - 4) * 0.025f;
        Vector3 tangent = anchor.Normal.Cross(Vector3.Up);
        if (tangent.LengthSquared() < 0.01f)
        {
            tangent = anchor.Normal.Cross(Vector3.Right);
        }
        SpawnHoleAt(anchor.Position + tangent.Normalized() * jitter, anchor.Normal, anchor.Size);
    }

    private void SpawnScorch()
    {
        if (Skin.Anchors.Length == 0) return;
        Anchor anchor = Skin.Anchors[0];
        _scorch = new MeshInstance3D
        {
            Mesh = _quad,
            MaterialOverride = _scorchMaterial,
            Transform = new Transform3D(
                Basis.LookingAt(
                    -anchor.Normal,
                    Mathf.Abs(anchor.Normal.Y) > 0.9f ? Vector3.Back : Vector3.Up)
                    .ScaledLocal(new Vector3(0.55f, 0.55f, 1.0f)),
                anchor.Position + anchor.Normal * ScorchOffset),
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        ApplyRange(_scorch);
        AddChild(_scorch);
    }

    private static void ApplyRange(GeometryInstance3D instance)
    {
        instance.VisibilityRangeBegin = 0.0f;
        instance.VisibilityRangeEnd = 160.0f;
        instance.VisibilityRangeBeginMargin = 20.0f;
        instance.VisibilityRangeEndMargin = 20.0f;
        instance.VisibilityRangeFadeMode =
            GeometryInstance3D.VisibilityRangeFadeModeEnum.Self;
    }

    private static StandardMaterial3D? LoadDecal(string path)
    {
        if (!ResourceLoader.Exists(path))
        {
            return null;
        }
        Texture2D? texture = ResourceLoader.Load<Texture2D>(path);
        if (texture is null)
        {
            return null;
        }
        return new StandardMaterial3D
        {
            AlbedoTexture = texture,
            AlbedoColor = Colors.White,
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
            TextureFilter = BaseMaterial3D.TextureFilterEnum.LinearWithMipmaps,
            NoDepthTest = false,
        };
    }
}
