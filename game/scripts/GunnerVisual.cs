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
/// </summary>
public sealed partial class GunnerVisual : Node3D
{
    private sealed class Binding
    {
        public required GunnerSystem Gunner { get; init; }
        public required Node3D Shooter { get; init; }
        public int[] LastAmmo = System.Array.Empty<int>();
        public FlashMount[] Flashes = System.Array.Empty<FlashMount>();
    }

    private sealed class FlashMount
    {
        public required MeshInstance3D Node { get; init; }
        public double Timer;
    }

    private readonly List<Binding> _bindings = new();
    private SphereMesh _flashMesh = null!;
    private StandardMaterial3D _flashMaterial = null!;

    public void Build()
    {
        _flashMesh = new SphereMesh
        {
            Radius = 0.35f,
            Height = 0.7f,
            RadialSegments = 6,
            Rings = 3,
        };
        _flashMaterial = new StandardMaterial3D
        {
            AlbedoColor = new Color(1.0f, 0.72f, 0.28f),
            EmissionEnabled = true,
            Emission = new Color(1.0f, 0.62f, 0.18f),
            EmissionEnergyMultiplier = 3.0f,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
        };
    }

    /// <summary>
    /// Binds the gunner systems to their shooter nodes (the AI bombers and, when the
    /// player flies a bomber, the player's own aircraft). Rebuilds the per-mount flash
    /// pool. An empty list is the pre-S2b behaviour (no flashes).
    /// </summary>
    public void Bind(IReadOnlyList<(GunnerSystem Gunner, Node3D Shooter)> shooters)
    {
        foreach (Binding binding in _bindings)
        {
            foreach (FlashMount flash in binding.Flashes)
            {
                flash.Node.QueueFree();
            }
        }

        _bindings.Clear();
        for (int s = 0; s < shooters.Count; s++)
        {
            (GunnerSystem gunner, Node3D shooter) = shooters[s];
            var binding = new Binding
            {
                Gunner = gunner,
                Shooter = shooter,
                LastAmmo = new int[gunner.MountCount],
                Flashes = new FlashMount[gunner.MountCount],
            };
            for (int m = 0; m < gunner.MountCount; m++)
            {
                binding.LastAmmo[m] = gunner.MountAmmo(m);
                var node = new MeshInstance3D
                {
                    Name = $"Flash_{gunner.MountName(m)}",
                    Mesh = _flashMesh,
                    MaterialOverride = _flashMaterial,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    Visible = false,
                };
                AddChild(node);
                binding.Flashes[m] = new FlashMount { Node = node };
            }

            _bindings.Add(binding);
        }
    }

    public override void _Process(double delta)
    {
        for (int b = 0; b < _bindings.Count; b++)
        {
            Binding binding = _bindings[b];
            if (!IsInstanceValid(binding.Shooter))
            {
                continue;
            }

            Transform3D shooter = binding.Shooter.GlobalTransform;
            for (int m = 0; m < binding.Flashes.Length; m++)
            {
                FlashMount flash = binding.Flashes[m];
                int ammo = binding.Gunner.MountAmmo(m);
                if (ammo < binding.LastAmmo[m])
                {
                    // The mount fired this frame: place the flash at the pivot and light it.
                    Vec3 pivot = binding.Gunner.MountPivotBody(m);
                    Vector3 local = new((float)pivot.Y, (float)-pivot.Z, (float)pivot.X);
                    flash.Node.GlobalPosition = shooter * local;
                    flash.Timer = 0.06;
                    flash.Node.Visible = true;
                }
                else if (flash.Timer > 0.0)
                {
                    flash.Timer -= delta;
                    if (flash.Timer <= 0.0)
                    {
                        flash.Node.Visible = false;
                    }
                }

                binding.LastAmmo[m] = ammo;
            }
        }
    }
}