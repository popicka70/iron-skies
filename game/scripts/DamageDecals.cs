using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Presentation-only battle damage: bullet-hole and scorch quads placed on
/// predefined surface anchors when the authoritative damage model degrades.
/// The simulation is untouched; decals are offset along the surface normal so
/// they cannot z-fight, and the count is capped.
/// </summary>
public sealed partial class DamageDecals : Node3D
{
    private sealed record Anchor(Vector3 Position, Vector3 Normal, float Size);

    private const float SurfaceOffset = 0.018f;
    private const float ScorchOffset = 0.028f;

    private string _aircraftId = "";
    private readonly List<Anchor> _anchors = new();
    private readonly List<MeshInstance3D> _holes = new();
    private QuadMesh? _quad;
    private StandardMaterial3D? _holeMaterial;
    private StandardMaterial3D? _scorchMaterial;
    private MeshInstance3D? _scorch;
    private int _spawned;
    private int _processedHitTotal;
    private const int MaxHoles = 12;

    public void Build(string aircraftId)
    {
        _aircraftId = aircraftId;
        _quad = new QuadMesh { Size = Vector2.One };
        _holeMaterial = LoadDecal("res://assets/aircraft/damage/bullet_hole.png");
        _scorchMaterial = LoadDecal("res://assets/aircraft/damage/scorch.png");

        _anchors.Clear();
        _anchors.AddRange(aircraftId switch
        {
            "hurricane-mk2b" => SpitfireMk14Anchors(),
            "la5fn" => Fw190Anchors(),
            "la7" => Fw190Anchors(),
            "yak1" => Bf109Anchors(),
            "yak9" => Bf109Anchors(),
            "il2m3" => SpitfireMk14Anchors(),
            "spitfire-mk2a" => SpitfireMk14Anchors(),
            "bf109-f2" => Bf109Anchors(),
            "yak3" => Bf109Anchors(),
            "i16" => Fw190Anchors(),
            "bf109-g6" => Bf109Anchors(),
            "bf109-k4" => Bf109K4Anchors(),
            "ju87d" => Bf109Anchors(),
            "po2" => Bf109Anchors(),
            "ju88-a4" => Ju88Anchors(),
            "c47" => C47Anchors(),
            "b26b" => B26bAnchors(),
            "b25j" => B25jAnchors(),
            "a20g" => A20gAnchors(),
            "b17g" => B17gAnchors(),
            "b24j" => B24jAnchors(),
            "lancaster-b1" => LancasterB1Anchors(),
            "halifax-b3" => HalifaxB3Anchors(),
            "wellington-bx" => B25jAnchors(),
            "pe2" => Pe2Anchors(),
            "il4" => Il4Anchors(),
            "tu2" => Tu2Anchors(),
            "mosquito-fb6" => MosquitoFb6Anchors(),
            "ar234-b2" => Ar234Anchors(),
            "me262-a1a" => Me262Anchors(),
            "ho229-v3" => Me262Anchors(),
            "me163-b1a" => Bf109K4Anchors(),
            "p38j" => P38jAnchors(),
            "p39q" => P39qAnchors(),
            "he111-h16" => He111Anchors(),
            "bf110-g4" => Bf110Anchors(),
            "hs129" => Bf110Anchors(),
            "ju52-3m" => Ju52Anchors(),
            "fw190-a8" => Fw190Anchors(),
            "fw190-d9" => Fw190D9Anchors(),
            "p47b" => P47bAnchors(),
            "p47d-25" => P47Anchors(),
            "p51d-25" => P51dAnchors(),
            "typhoon-1b" => TyphoonAnchors(),
            "tempest-v" => TempestAnchors(),
            "spitfire-mk14" => SpitfireMk14Anchors(),
            _ => SpitfireAnchors(),
        });
    }

    public void Update(DamageModel damage, DamageTarget? target = null)
    {
        if (_quad is null || _holeMaterial is null || _anchors.Count == 0)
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

    private void SpawnHoleNearBodyHit(Vec3 bodyPt, int index)
    {
        // Convert sim body (+X fwd, +Y right, +Z down) -> Godot (+X right, +Y up, -Z fwd)
        // and snap onto the nearest calibrated skin anchor for this airframe so decals
        // sit flush on the real hull/wing skin without floating or clipping.
        Vector3 hitGodot = new(
            float.IsFinite((float)bodyPt.Y) ? (float)bodyPt.Y : 0.0f,
            float.IsFinite((float)-bodyPt.Z) ? (float)-bodyPt.Z : 0.25f,
            float.IsFinite((float)-bodyPt.X) ? (float)-bodyPt.X : 0.0f);

        int bestIdx = 0;
        float bestDistSq = float.PositiveInfinity;
        for (int i = 0; i < _anchors.Count; i++)
        {
            float dSq = _anchors[i].Position.DistanceSquaredTo(hitGodot);
            if (dSq < bestDistSq)
            {
                bestDistSq = dSq;
                bestIdx = i;
            }
        }

        Anchor anchor = _anchors[bestIdx];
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
                    .Scaled(new Vector3(size, size, 1.0f)),
                position + n * SurfaceOffset),
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        ApplyRange(hole);
        AddChild(hole);
        _holes.Add(hole);
    }

    private void SpawnHole(int index)
    {
        Anchor anchor = _anchors[index % _anchors.Count];
        // Reusing an anchor cycles it, so jitter repeats so they do not stack.
        float jitter = ((index * 37) % 9 - 4) * 0.025f;
        Vector3 tangent = anchor.Normal.Cross(Vector3.Up);
        if (tangent.LengthSquared() < 0.01f)
        {
            tangent = anchor.Normal.Cross(Vector3.Right);
        }
        tangent = tangent.Normalized();

        var hole = new MeshInstance3D
        {
            Mesh = _quad,
            MaterialOverride = _holeMaterial,
            Transform = new Transform3D(
                Basis.LookingAt(
                    -anchor.Normal,
                    Mathf.Abs(anchor.Normal.Y) > 0.9f ? Vector3.Back : Vector3.Up)
                    .Scaled(new Vector3(anchor.Size, anchor.Size, 1.0f)),
                anchor.Position + anchor.Normal * SurfaceOffset + tangent * jitter),
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        ApplyRange(hole);
        AddChild(hole);
        _holes.Add(hole);
    }

    private void SpawnScorch()
    {
        Anchor anchor = _anchors[0];
        _scorch = new MeshInstance3D
        {
            Mesh = _quad,
            MaterialOverride = _scorchMaterial,
            Transform = new Transform3D(
                Basis.LookingAt(
                    -anchor.Normal,
                    Mathf.Abs(anchor.Normal.Y) > 0.9f ? Vector3.Back : Vector3.Up)
                    .Scaled(new Vector3(0.55f, 0.55f, 1.0f)),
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

    private static Anchor[] SpitfireAnchors() => new[]
    {
        // Calibrated tightly to the MH434 Spitfire LF Mk IXc skin surface (+X right, +Y up, -Z fwd).
        new Anchor(new Vector3(-0.374f, 0.31f, -2.95f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.374f, 0.31f, -2.95f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.408f, 0.38f, -0.20f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.408f, 0.38f, -0.20f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.285f, 0.46f, 2.05f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.285f, 0.46f, 2.05f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-2.35f, 0.095f, -1.25f), new Vector3(-0.10f, 0.995f, 0.0f), 0.19f),
        new Anchor(new Vector3(2.35f, 0.095f, -1.25f), new Vector3(0.10f, 0.995f, 0.0f), 0.19f),
        new Anchor(new Vector3(-1.68f, -0.065f, -0.55f), new Vector3(-0.10f, 0.995f, 0.0f), 0.16f),
        new Anchor(new Vector3(1.68f, -0.065f, -0.55f), new Vector3(0.10f, 0.995f, 0.0f), 0.16f),
    };

    private static Anchor[] SpitfireMk14Anchors() => new[]
    {
        new Anchor(new Vector3(-0.48f, 0.30f, -3.35f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(0.48f, 0.30f, -3.35f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-0.52f, 0.36f, -1.05f), Vector3.Left, 0.19f),
        new Anchor(new Vector3(0.52f, 0.36f, -1.05f), Vector3.Right, 0.19f),
        new Anchor(new Vector3(-0.30f, 0.46f, 1.95f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.30f, 0.46f, 1.95f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-1.80f, 0.06f, -0.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(1.80f, 0.06f, -0.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(-0.90f, 0.08f, -0.05f), Vector3.Up, 0.16f),
        new Anchor(new Vector3(0.90f, 0.08f, -0.05f), Vector3.Up, 0.16f),
    };

    private static Anchor[] A20gAnchors() => new[]
    {
        new Anchor(new Vector3(-0.68f, -0.20f, -3.00f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(0.68f, -0.20f, -3.00f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-0.70f, 0.00f, -0.20f), Vector3.Left, 0.19f),
        new Anchor(new Vector3(0.70f, 0.00f, -0.20f), Vector3.Right, 0.19f),
        new Anchor(new Vector3(-0.55f, 0.10f, 6.00f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.55f, 0.10f, 6.00f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-4.60f, 0.95f, 0.40f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(4.60f, 0.95f, 0.40f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(-2.20f, 1.10f, 0.80f), Vector3.Up, 0.16f),
        new Anchor(new Vector3(2.20f, 1.10f, 0.80f), Vector3.Up, 0.16f),
    };

    private static Anchor[] Bf109Anchors() => new[]
    {
        new Anchor(new Vector3(-0.32f, 0.28f, -2.70f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.32f, 0.28f, -2.70f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-0.36f, 0.38f, 0.00f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(0.36f, 0.38f, 0.00f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-0.25f, 0.48f, 1.90f), Vector3.Left, 0.14f),
        new Anchor(new Vector3(0.25f, 0.48f, 1.90f), Vector3.Right, 0.14f),
        new Anchor(new Vector3(-1.35f, 0.05f, -0.40f), Vector3.Up, 0.18f),
        new Anchor(new Vector3(1.35f, 0.05f, -0.40f), Vector3.Up, 0.18f),
        new Anchor(new Vector3(-0.65f, 0.08f, -0.30f), Vector3.Up, 0.15f),
        new Anchor(new Vector3(0.65f, 0.08f, -0.30f), Vector3.Up, 0.15f),
    };

    private static Anchor[] Bf109K4Anchors() => new[]
    {
        // K-4: same 0.84 m-wide fuselage; the longer nose and taller fin move
        // the forward/aft anchors slightly. Godot +X right, +Y up, -Z forward.
        new Anchor(new Vector3(-0.34f, 0.30f, -2.75f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.34f, 0.30f, -2.75f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-0.38f, 0.38f, 0.00f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(0.38f, 0.38f, 0.00f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-0.26f, 0.50f, 1.95f), Vector3.Left, 0.14f),
        new Anchor(new Vector3(0.26f, 0.50f, 1.95f), Vector3.Right, 0.14f),
        new Anchor(new Vector3(-1.35f, 0.05f, -0.40f), Vector3.Up, 0.18f),
        new Anchor(new Vector3(1.35f, 0.05f, -0.40f), Vector3.Up, 0.18f),
        new Anchor(new Vector3(-0.65f, 0.08f, -0.30f), Vector3.Up, 0.15f),
        new Anchor(new Vector3(0.65f, 0.08f, -0.30f), Vector3.Up, 0.15f),
    };

    private static Anchor[] Fw190Anchors() => new[]
    {
        new Anchor(new Vector3(-0.45f, 0.35f, -2.60f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.45f, 0.35f, -2.60f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.40f, 0.30f, -0.20f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.40f, 0.30f, -0.20f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.25f, 0.45f, 2.40f), Vector3.Left, 0.14f),
        new Anchor(new Vector3(0.25f, 0.45f, 2.40f), Vector3.Right, 0.14f),
        new Anchor(new Vector3(-1.60f, 0.05f, -1.10f), Vector3.Up, 0.19f),
        new Anchor(new Vector3(1.60f, 0.05f, -1.10f), Vector3.Up, 0.19f),
        new Anchor(new Vector3(-0.80f, 0.10f, -1.00f), Vector3.Up, 0.16f),
        new Anchor(new Vector3(0.80f, 0.10f, -1.00f), Vector3.Up, 0.16f),
    };

    private static Anchor[] Fw190D9Anchors() => new[]
    {
        // Godot frame: +X right, +Y up, -Z forward; the origin is the cockpit
        // eye, 4.35 m aft of the spinner tip (tier A).
        new Anchor(new Vector3(-0.42f, 0.20f, -3.10f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.42f, 0.20f, -3.10f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.40f, 0.25f, -0.60f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.40f, 0.25f, -0.60f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.28f, 0.35f, 2.60f), Vector3.Left, 0.14f),
        new Anchor(new Vector3(0.28f, 0.35f, 2.60f), Vector3.Right, 0.14f),
        new Anchor(new Vector3(-1.60f, -0.36f, -0.55f), Vector3.Up, 0.19f),
        new Anchor(new Vector3(1.60f, -0.36f, -0.55f), Vector3.Up, 0.19f),
        new Anchor(new Vector3(-0.80f, -0.44f, -0.55f), Vector3.Up, 0.16f),
        new Anchor(new Vector3(0.80f, -0.44f, -0.55f), Vector3.Up, 0.16f),
    };

    private static Anchor[] P47bAnchors() => new[]
    {
        new Anchor(new Vector3(-0.56f, 0.02f, -2.10f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(0.56f, 0.02f, -2.10f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-0.62f, 0.04f, 0.60f), Vector3.Left, 0.19f),
        new Anchor(new Vector3(0.62f, 0.04f, 0.60f), Vector3.Right, 0.19f),
        new Anchor(new Vector3(-0.30f, 0.18f, 3.20f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.30f, 0.18f, 3.20f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-2.10f, -0.35f, -0.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(2.10f, -0.35f, -0.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(-1.00f, -0.40f, -0.10f), Vector3.Up, 0.17f),
        new Anchor(new Vector3(1.00f, -0.40f, -0.10f), Vector3.Up, 0.17f),
    };

    private static Anchor[] P47Anchors() => new[]
    {
        new Anchor(new Vector3(-0.55f, 0.38f, -2.90f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(0.55f, 0.38f, -2.90f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-0.62f, 0.40f, -0.30f), Vector3.Left, 0.19f),
        new Anchor(new Vector3(0.62f, 0.40f, -0.30f), Vector3.Right, 0.19f),
        new Anchor(new Vector3(-0.30f, 0.55f, 2.30f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.30f, 0.55f, 2.30f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-2.10f, 0.05f, -1.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(2.10f, 0.05f, -1.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(-1.00f, 0.10f, -1.10f), Vector3.Up, 0.17f),
        new Anchor(new Vector3(1.00f, 0.10f, -1.10f), Vector3.Up, 0.17f),
    };

    private static Anchor[] P51dAnchors() => new[]
    {
        // Measured in Godot local coords (+X right, +Y up, -Z forward) on p51d-25_lod0.glb.
        new Anchor(new Vector3(-0.423f, 0.10f, -2.70f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.423f, 0.10f, -2.70f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.445f, -0.05f, -0.40f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.445f, -0.05f, -0.40f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.267f, 0.00f, 2.20f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.267f, 0.00f, 2.20f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-2.60f, -0.352f, -1.00f), new Vector3(0.069f, 0.998f, 0.0f), 0.19f),
        new Anchor(new Vector3(2.60f, -0.352f, -1.00f), new Vector3(-0.069f, 0.998f, 0.0f), 0.19f),
        new Anchor(new Vector3(-1.60f, -0.433f, -1.10f), new Vector3(0.069f, 0.998f, 0.0f), 0.16f),
        new Anchor(new Vector3(1.60f, -0.433f, -1.10f), new Vector3(-0.069f, 0.998f, 0.0f), 0.16f),
    };

    private static Anchor[] Pe2Anchors() => new[]
    {
        // Measured in Godot local coords (+X right, +Y up, -Z forward) on pe2_lod0.glb.
        new Anchor(new Vector3(-0.56f, 0.05f, -2.20f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(0.56f, 0.05f, -2.20f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-0.66f, 0.08f, 0.50f), Vector3.Left, 0.19f),
        new Anchor(new Vector3(0.66f, 0.08f, 0.50f), Vector3.Right, 0.19f),
        new Anchor(new Vector3(-0.38f, 0.18f, 4.20f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.38f, 0.18f, 4.20f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-2.715f, -0.38f, -1.60f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(2.715f, -0.38f, -1.60f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-4.20f, 0.23f, -0.10f), Vector3.Up, 0.21f),
        new Anchor(new Vector3(4.20f, 0.23f, -0.10f), Vector3.Up, 0.21f),
    };

    private static Anchor[] Il4Anchors() => new[]
    {
        // Measured in Godot local coords (+X right, +Y up, -Z forward) on il4_lod0.glb.
        new Anchor(new Vector3(-0.75f, 0.32f, -2.40f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.75f, 0.32f, -2.40f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.74f, 0.34f, 1.80f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(0.74f, 0.34f, 1.80f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-0.68f, 0.36f, 5.40f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.68f, 0.36f, 5.40f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-3.30f, -0.32f, -1.40f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(3.30f, -0.32f, -1.40f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-5.80f, 0.15f, 0.40f), Vector3.Up, 0.23f),
        new Anchor(new Vector3(5.80f, 0.15f, 0.40f), Vector3.Up, 0.23f),
    };

    private static Anchor[] Tu2Anchors() => new[]
    {
        // Measured in Godot local coords (+X right, +Y up, -Z forward) on tu2_lod0.glb.
        new Anchor(new Vector3(-0.56f, 0.05f, -2.40f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(0.56f, 0.05f, -2.40f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-0.62f, 0.08f, 0.50f), Vector3.Left, 0.19f),
        new Anchor(new Vector3(0.62f, 0.08f, 0.50f), Vector3.Right, 0.19f),
        new Anchor(new Vector3(-0.40f, 0.16f, 4.40f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.40f, 0.16f, 4.40f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-3.26f, -0.10f, -1.50f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(3.26f, -0.10f, -1.50f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-4.50f, 0.42f, -0.10f), Vector3.Up, 0.21f),
        new Anchor(new Vector3(4.50f, 0.42f, -0.10f), Vector3.Up, 0.21f),
    };

    private static Anchor[] TyphoonAnchors() => new[]
    {
        new Anchor(new Vector3(-0.52f, -0.38f, -2.40f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.52f, -0.38f, -2.40f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.53f, -0.32f, 0.00f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.53f, -0.32f, 0.00f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.42f, -0.55f, 2.30f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.42f, -0.55f, 2.30f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-2.10f, -0.70f, -1.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(2.10f, -0.70f, -1.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(-1.00f, -0.72f, -1.20f), Vector3.Up, 0.17f),
        new Anchor(new Vector3(1.00f, -0.72f, -1.20f), Vector3.Up, 0.17f),
    };

    private static Anchor[] TempestAnchors() => new[]
    {
        new Anchor(new Vector3(-0.55f, 0.05f, -3.25f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.55f, 0.05f, -3.25f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.58f, 0.00f, -1.00f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.58f, 0.00f, -1.00f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.42f, 0.20f, 2.10f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.42f, 0.20f, 2.10f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-2.20f, -0.20f, -1.10f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(2.20f, -0.20f, -1.10f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(-1.10f, -0.22f, -2.10f), Vector3.Up, 0.17f),
        new Anchor(new Vector3(1.10f, -0.22f, -2.10f), Vector3.Up, 0.17f),
    };

    private static Anchor[] C47Anchors() => new[]
    {
        new Anchor(new Vector3(-1.30f, 0.90f, -1.40f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(1.30f, 0.90f, -1.40f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-1.45f, 0.40f, 3.20f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(1.45f, 0.40f, 3.20f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-1.00f, 0.60f, 8.20f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(1.00f, 0.60f, 8.20f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-5.80f, 0.10f, 4.00f), Vector3.Up, 0.22f),
        new Anchor(new Vector3(5.80f, 0.10f, 4.00f), Vector3.Up, 0.22f),
        new Anchor(new Vector3(0.00f, 1.20f, 9.50f), Vector3.Up, 0.18f),
        new Anchor(new Vector3(0.00f, -1.10f, 4.00f), Vector3.Down, 0.20f),
    };

    private static Anchor[] B17gAnchors() => new[]
    {
        new Anchor(new Vector3(-1.05f, 0.30f, -1.70f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(1.05f, 0.30f, -1.70f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-1.15f, 0.20f, 4.30f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(1.15f, 0.20f, 4.30f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-0.70f, 0.10f, 10.80f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.70f, 0.10f, 10.80f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-5.00f, 0.00f, 3.30f), Vector3.Up, 0.24f),
        new Anchor(new Vector3(5.00f, 0.00f, 3.30f), Vector3.Up, 0.24f),
        new Anchor(new Vector3(-8.00f, 0.10f, 2.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(8.00f, 0.10f, 2.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(0.00f, -2.20f, 4.30f), Vector3.Down, 0.22f),
    };

    private static Anchor[] B24jAnchors() => new[]
    {
        new Anchor(new Vector3(-0.94f, 0.32f, -5.15f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(0.94f, 0.32f, -5.15f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-1.13f, -0.26f, 1.65f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(1.13f, -0.26f, 1.65f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-0.82f, 0.18f, 8.50f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.82f, 0.18f, 8.50f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-5.4f, 1.27f, 0.30f), Vector3.Up, 0.19f),
        new Anchor(new Vector3(5.4f, 1.27f, 0.30f), Vector3.Up, 0.19f),
        new Anchor(new Vector3(-11.0f, 1.25f, 0.43f), Vector3.Up, 0.18f),
        new Anchor(new Vector3(11.0f, 1.25f, 0.43f), Vector3.Up, 0.18f),
    };

    private static Anchor[] He111Anchors() => new[]
    {
        new Anchor(new Vector3(-1.05f, 0.45f, -2.70f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(1.05f, 0.45f, -2.70f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-1.10f, 0.20f, 0.00f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(1.10f, 0.20f, 0.00f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.85f, 0.35f, 7.00f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.85f, 0.35f, 7.00f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-6.00f, 0.10f, -0.50f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(6.00f, 0.10f, -0.50f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(-6.00f, -1.20f, -0.50f), Vector3.Down, 0.20f),
        new Anchor(new Vector3(6.00f, -1.20f, -0.50f), Vector3.Down, 0.20f),
        new Anchor(new Vector3(0.00f, 2.00f, 10.40f), Vector3.Left, 0.14f),
    };

    private static Anchor[] Bf110Anchors() => new[]
    {
        new Anchor(new Vector3(-0.51f, 0.25f, -2.80f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.51f, 0.25f, -2.80f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.53f, 0.25f, 0.00f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.53f, 0.25f, 0.00f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.40f, 0.25f, 4.00f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.40f, 0.25f, 4.00f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-5.50f, 0.75f, 0.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(5.50f, 0.75f, 0.30f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(-2.92f, 0.20f, -1.00f), Vector3.Left, 0.14f),
        new Anchor(new Vector3(2.92f, 0.20f, -1.00f), Vector3.Right, 0.14f),
    };

    private static Anchor[] Ju52Anchors() => new[]
    {
        new Anchor(new Vector3(-0.82f, 0.55f, -2.60f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.82f, 0.55f, -2.60f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.90f, 0.30f, 2.80f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.90f, 0.30f, 2.80f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.65f, 0.35f, 7.80f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.65f, 0.35f, 7.80f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-5.20f, 0.10f, 0.60f), Vector3.Up, 0.22f),
        new Anchor(new Vector3(5.20f, 0.10f, 0.60f), Vector3.Up, 0.22f),
        new Anchor(new Vector3(-9.50f, 0.20f, 1.20f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(9.50f, 0.20f, 1.20f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(0.00f, -0.95f, 1.00f), Vector3.Down, 0.20f),
    };

    private static Anchor[] LancasterB1Anchors() => new[]
    {
        new Anchor(new Vector3(-0.90f, 0.45f, -2.70f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(0.90f, 0.45f, -2.70f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-0.92f, 0.30f, 2.80f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(0.92f, 0.30f, 2.80f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-0.80f, 0.35f, 8.80f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.80f, 0.35f, 8.80f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-6.00f, 0.40f, 0.50f), Vector3.Up, 0.24f),
        new Anchor(new Vector3(6.00f, 0.40f, 0.50f), Vector3.Up, 0.24f),
        new Anchor(new Vector3(-10.50f, 0.30f, 0.00f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(10.50f, 0.30f, 0.00f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(0.00f, -1.40f, 1.80f), Vector3.Down, 0.22f),
    };

    private static Anchor[] HalifaxB3Anchors() => new[]
    {
        new Anchor(new Vector3(-0.74f, 0.0f, -5.30f), Vector3.Left, 0.17f),
        new Anchor(new Vector3(0.74f, 0.0f, -5.30f), Vector3.Right, 0.17f),
        new Anchor(new Vector3(-0.82f, 0.05f, 2.60f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(0.82f, 0.05f, 2.60f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-0.74f, 0.30f, 9.10f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.74f, 0.30f, 9.10f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-5.4f, -0.02f, 0.48f), Vector3.Up, 0.18f),
        new Anchor(new Vector3(5.4f, -0.02f, 0.48f), Vector3.Up, 0.18f),
        new Anchor(new Vector3(-11.0f, 0.36f, 1.10f), Vector3.Up, 0.17f),
        new Anchor(new Vector3(11.0f, 0.36f, 1.10f), Vector3.Up, 0.17f),
    };

    private static Anchor[] MosquitoFb6Anchors() => new[]
    {
        new Anchor(new Vector3(-0.49f, -0.02f, -2.40f), Vector3.Left, 0.13f),
        new Anchor(new Vector3(0.49f, -0.02f, -2.40f), Vector3.Right, 0.13f),
        new Anchor(new Vector3(-0.62f, 0.04f, 2.45f), Vector3.Left, 0.14f),
        new Anchor(new Vector3(0.62f, 0.04f, 2.45f), Vector3.Right, 0.14f),
        new Anchor(new Vector3(-0.42f, 0.24f, 6.10f), Vector3.Left, 0.13f),
        new Anchor(new Vector3(0.42f, 0.24f, 6.10f), Vector3.Right, 0.13f),
        new Anchor(new Vector3(-2.49f, 0.37f, -1.60f), Vector3.Up, 0.16f),
        new Anchor(new Vector3(2.49f, 0.37f, -1.60f), Vector3.Up, 0.16f),
        new Anchor(new Vector3(-5.3f, 0.47f, -0.21f), Vector3.Up, 0.16f),
        new Anchor(new Vector3(5.3f, 0.47f, -0.21f), Vector3.Up, 0.16f),
    };

    private static Anchor[] Ar234Anchors() => new[]
    {
        // Godot frame: +X right, +Y up, -Z forward; positions converted from the
        // Blender model (x, z, -y) with the origin at the tier-B CoG.
        new Anchor(new Vector3(-0.62f, 0.02f, -2.55f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.62f, 0.02f, -2.55f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.72f, -0.18f, 0.95f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.72f, -0.18f, 0.95f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.45f, 0.12f, 3.95f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.45f, 0.12f, 3.95f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-2.00f, -0.28f, 0.98f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(2.00f, -0.28f, 0.98f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-4.60f, 0.46f, -0.55f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(4.60f, 0.46f, -0.55f), Vector3.Up, 0.20f),
    };

    private static Anchor[] Me262Anchors() => new[]
    {
        // Godot frame: +X right, +Y up, -Z forward; from the Blender model
        // (x, z, -y) with the origin at the stated 26.5 % MAC CoG.
        new Anchor(new Vector3(-0.58f, 0.04f, -1.45f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.58f, 0.04f, -1.45f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.70f, -0.02f, 0.55f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.70f, -0.02f, 0.55f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.48f, 0.04f, 2.95f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.48f, 0.04f, 2.95f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-2.00f, -0.74f, 0.10f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(2.00f, -0.74f, 0.10f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-3.60f, -0.36f, 0.10f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(3.60f, -0.36f, 0.10f), Vector3.Up, 0.20f),
    };

    private static Anchor[] B25jAnchors() => new[]
    {
        new Anchor(new Vector3(-0.95f, 0.45f, -3.60f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(0.95f, 0.45f, -3.60f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-0.95f, 0.30f, 0.60f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(0.95f, 0.30f, 0.60f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-0.70f, 0.35f, 5.20f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.70f, 0.35f, 5.20f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-5.20f, 0.35f, 0.60f), Vector3.Up, 0.24f),
        new Anchor(new Vector3(5.20f, 0.35f, 0.60f), Vector3.Up, 0.24f),
        new Anchor(new Vector3(-3.30f, 0.10f, 2.80f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(3.30f, 0.10f, 2.80f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(0.00f, -0.95f, 1.20f), Vector3.Down, 0.22f),
    };

    private static Anchor[] B26bAnchors() => new[]
    {
        new Anchor(new Vector3(-1.05f, 0.35f, -3.00f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(1.05f, 0.35f, -3.00f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-1.20f, 0.20f, 2.40f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(1.20f, 0.20f, 2.40f), Vector3.Right, 0.20f),
        new Anchor(new Vector3(-1.00f, 0.30f, 6.20f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(1.00f, 0.30f, 6.20f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-5.00f, 0.10f, 0.50f), Vector3.Up, 0.24f),
        new Anchor(new Vector3(5.00f, 0.10f, 0.50f), Vector3.Up, 0.24f),
        new Anchor(new Vector3(-2.00f, 0.00f, 1.00f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(2.00f, 0.00f, 1.00f), Vector3.Up, 0.20f),
        new Anchor(new Vector3(0.00f, -1.00f, 2.00f), Vector3.Down, 0.22f),
    };

    private static Anchor[] Ju88Anchors() => new[]
    {
        new Anchor(new Vector3(-0.60f, 0.50f, -4.50f), Vector3.Left, 0.22f),
        new Anchor(new Vector3(0.60f, 0.50f, -4.50f), Vector3.Right, 0.22f),
        new Anchor(new Vector3(-2.60f, 0.30f, -3.00f), Vector3.Left, 0.24f),
        new Anchor(new Vector3(2.60f, 0.30f, -3.00f), Vector3.Right, 0.24f),
        new Anchor(new Vector3(-4.20f, 0.20f, -1.00f), Vector3.Up, 0.26f),
        new Anchor(new Vector3(4.20f, 0.20f, -1.00f), Vector3.Up, 0.26f),
        new Anchor(new Vector3(-0.50f, 0.60f, 3.00f), Vector3.Left, 0.20f),
        new Anchor(new Vector3(0.50f, 0.60f, 3.00f), Vector3.Right, 0.20f),
    };
    private static Anchor[] P38jAnchors() => new[]
    {
        // Tier-A fallback frame: model origin at the CoG (s 3.70 m), Godot
        // coordinates +X right, +Y up, -Z forward (Blender y -> -Z).
        new Anchor(new Vector3(0.52f, 0.42f, -1.05f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.52f, 0.42f, -1.05f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(2.86f, 0.30f, 1.30f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-2.86f, 0.30f, 1.30f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(2.70f, 0.32f, 4.30f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-2.70f, 0.32f, 4.30f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(2.55f, 0.16f, -0.70f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-2.55f, 0.16f, -0.70f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(5.10f, 0.48f, 0.55f), Vector3.Up, 0.18f),
        new Anchor(new Vector3(-5.10f, 0.48f, 0.55f), Vector3.Up, 0.18f),
    };

    private static Anchor[] P39qAnchors() => new[]
    {
        // Bell P-39Q-15 Airacobra (CoG origin, Godot +X right, +Y up, -Z forward).
        new Anchor(new Vector3(-0.36f, 0.05f, -2.10f), Vector3.Left, 0.16f),
        new Anchor(new Vector3(0.36f, 0.05f, -2.10f), Vector3.Right, 0.16f),
        new Anchor(new Vector3(-0.43f, 0.04f, 0.85f), Vector3.Left, 0.18f),
        new Anchor(new Vector3(0.43f, 0.04f, 0.85f), Vector3.Right, 0.18f),
        new Anchor(new Vector3(-0.24f, 0.15f, 3.15f), Vector3.Left, 0.15f),
        new Anchor(new Vector3(0.24f, 0.15f, 3.15f), Vector3.Right, 0.15f),
        new Anchor(new Vector3(-2.35f, -0.25f, -0.10f), new Vector3(-0.07f, 0.998f, 0.0f), 0.19f),
        new Anchor(new Vector3(2.35f, -0.25f, -0.10f), new Vector3(0.07f, 0.998f, 0.0f), 0.19f),
        new Anchor(new Vector3(-1.25f, -0.34f, -0.22f), new Vector3(-0.07f, 0.998f, 0.0f), 0.16f),
        new Anchor(new Vector3(1.25f, -0.34f, -0.22f), new Vector3(0.07f, 0.998f, 0.0f), 0.16f),
    };
}
