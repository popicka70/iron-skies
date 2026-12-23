using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Defensive-gun muzzle flashes (spec 0011 S2b goal 3). One small emissive flash per
/// mount, shown for a few frames at the mount pivot (body frame from
/// <c>gunners.json</c>) whenever the mount fires (its ammunition drops). The shooter
/// node supplies the current pose, so the flash rides the bomber; nothing here affects
/// the simulation. The tracer streaks themselves are drawn by <see cref="CombatVisual"/>.
///
/// <para>No bomber model has named turret nodes (checked: only the gear-tail nodes match
/// a turret name), so the mount is not slewed — the flash sits at the pivot and the
/// tracer shows the aim. Slew is a model change (out of scope for S2b).</para>
///
/// <para>Rework (spec 0011 S2b goal 1): the flashes are a single pooled
/// <see cref="MultiMesh"/> of camera-facing quads (one draw call, additive so overlapping
/// flashes brighten) — no per-mount <see cref="MeshInstance3D"/> nodes and no per-frame
/// allocation. An inactive mount is an instance scaled to zero (degenerate, draws
/// nothing); <see cref="MultiMesh.VisibleInstanceCount"/> keeps the whole pool resident.</para>
/// </summary>
public sealed partial class GunnerVisual : Node3D
{
    private sealed class Binding
    {
        public required GunnerSystem Gunner { get; init; }
        public required Node3D Shooter { get; init; }
        public int[] LastAmmo = System.Array.Empty<int>();
        public double[] Timers = System.Array.Empty<double>();
        public int BaseIndex;
    }

    private readonly List<Binding> _bindings = new();
    private MultiMesh _flashes = null!;
    private int _flashCount;
    private int _activeFlashes;

    /// <summary>Flashes lit on the last frame (the <c>[perf]</c> log).</summary>
    public int ActiveFlashCount => _activeFlashes;

    /// <summary>Flash billboard size (m) — small, a few frames at the pivot.</summary>
    private const float FlashSize = 1.2f;

    /// <summary>Flash lifetime (s) — a few frames at 60 Hz.</summary>
    private const double FlashSeconds = 0.06;

    public void Build()
    {
        var mesh = new QuadMesh { Size = new Vector2(1.0f, 1.0f) };
        var material = new StandardMaterial3D
        {
            AlbedoColor = new Color(1.0f, 0.72f, 0.28f),
            EmissionEnabled = true,
            Emission = new Color(1.0f, 0.62f, 0.18f),
            EmissionEnergyMultiplier = 3.0f,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            AlbedoTexture = SoftDisc(),
            BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
            // Without this the billboard ignores the instance scale: hidden (zero-scale) flashes
            // were drawn all the time as 1 m squares at the bomber's origin.
            BillboardKeepScale = true,
            // A turret pivot next to the pilot must not flood the cabin with its flash.
            DistanceFadeMode = BaseMaterial3D.DistanceFadeModeEnum.PixelAlpha,
            DistanceFadeMinDistance = 2.5f,
            DistanceFadeMaxDistance = 6.0f,
            BlendMode = BaseMaterial3D.BlendModeEnum.Add,
        };
        _flashes = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            InstanceCount = 0,
            Mesh = mesh,
        };
        AddChild(new MultiMeshInstance3D
        {
            Name = "Flashes",
            Multimesh = _flashes,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        });
        SetProcess(false);
    }

    /// <summary>
    /// Binds the gunner systems to their shooter nodes (the AI bombers and, when the
    /// player flies a bomber, the player's own aircraft). Rebuilds the per-mount flash
    /// pool. An empty list is the pre-S2b behaviour (no flashes).
    /// </summary>
    public void Bind(IReadOnlyList<(GunnerSystem Gunner, Node3D Shooter)> shooters)
    {
        _bindings.Clear();
        _flashCount = 0;
        for (int s = 0; s < shooters.Count; s++)
        {
            (GunnerSystem gunner, Node3D shooter) = shooters[s];
            var binding = new Binding
            {
                Gunner = gunner,
                Shooter = shooter,
                LastAmmo = new int[gunner.MountCount],
                Timers = new double[gunner.MountCount],
                BaseIndex = _flashCount,
            };
            for (int m = 0; m < gunner.MountCount; m++)
            {
                binding.LastAmmo[m] = gunner.MountAmmo(m);
            }

            _flashCount += gunner.MountCount;
            _bindings.Add(binding);
        }

        _flashes.InstanceCount = _flashCount;
        _flashes.VisibleInstanceCount = _flashCount;
        HideAllFlashes();
        SetProcess(_bindings.Count > 0);
    }

    public override void _Process(double delta)
    {
        _activeFlashes = 0;
        for (int b = 0; b < _bindings.Count; b++)
        {
            Binding binding = _bindings[b];
            if (!IsInstanceValid(binding.Shooter))
            {
                continue;
            }

            Transform3D shooter = binding.Shooter.GlobalTransform;
            for (int m = 0; m < binding.Timers.Length; m++)
            {
                int ammo = binding.Gunner.MountAmmo(m);
                if (ammo < binding.LastAmmo[m])
                {
                    // The mount fired this frame: light the flash at the pivot.
                    binding.Timers[m] = FlashSeconds;
                }
                else if (binding.Timers[m] > 0.0)
                {
                    binding.Timers[m] -= delta;
                }

                binding.LastAmmo[m] = ammo;

                int index = binding.BaseIndex + m;
                if (binding.Timers[m] > 0.0)
                {
                    Vec3 pivot = binding.Gunner.MountPivotBody(m);
                    Vector3 local = new((float)pivot.Y, (float)-pivot.Z, (float)-pivot.X);
                    Vector3 world = shooter * local;
                    _flashes.SetInstanceTransform(index, new Transform3D(
                        Basis.FromScale(Vector3.One * FlashSize), world));
                    _activeFlashes++;
                }
                else
                {
                    // Hidden: a zero-scale instance draws nothing (no per-frame node).
                    _flashes.SetInstanceTransform(index, new Transform3D(
                        Basis.FromScale(Vector3.Zero), shooter.Origin));
                }
            }
        }
    }

    private static GradientTexture2D SoftDisc() => new()
    {
        Width = 64,
        Height = 64,
        Fill = GradientTexture2D.FillEnum.Radial,
        FillFrom = new Vector2(0.5f, 0.5f),
        FillTo = new Vector2(1.0f, 0.5f),
        Gradient = new Gradient
        {
            Offsets = new[] { 0.0f, 0.35f, 1.0f },
            Colors = new[] { Colors.White, new Color(0.45f, 0.45f, 0.45f), Colors.Black },
        },
    };

    private void HideAllFlashes()
    {
        var hidden = new Transform3D(Basis.FromScale(Vector3.Zero), Vector3.Zero);
        for (int i = 0; i < _flashCount; i++)
        {
            _flashes.SetInstanceTransform(i, hidden);
        }
    }
}