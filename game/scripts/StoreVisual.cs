using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Procedural store presentation (spec 0011 S5b goal 3), no new art files:
/// <list type="bullet">
/// <item>attached stores are drawn at their loadout stations as simple meshes from the
/// catalogue dimensions — bomb (cylinder body + ogive nose + fin cross), rocket (thin
/// cylinder + fins on a rail), drop tank (teardrop) — in an OD/grey nation tint;</item>
/// <item>released bombs/rockets follow their sim projectile (position + velocity) with the
/// render origin handled like <see cref="CombatVisual"/>;</item>
/// <item>a rocket shows an exhaust flare during its motor burn;</item>
/// <item>a detonation spawns a flash + smoke column reusing the <see cref="DamageSmoke"/>
/// soft-circle approach.</item>
/// </list>
/// Bomb-bay (internal) stores are not drawn — there are no bay doors yet (stated). The
/// attached stores are hidden at LOD1/LOD2 and the impostor (visibility range 0–160 m,
/// the LOD0 range), so they never float beside a decimated model.
/// </summary>
public sealed partial class StoreVisual : Node3D
{
    private const int MaxReleased = 96;
    private const float AttachedVisibleEnd = 160.0f;

    private sealed class Effect
    {
        public Node3D Root = null!;
        public MeshInstance3D Flash = null!;
        public CpuParticles3D Smoke = null!;
        public double Age;
        public bool Alive;
    }

    private Node3D _attachedRoot = null!;
    private readonly List<MeshInstance3D> _released = new();
    private readonly List<MeshInstance3D> _flares = new();
    private readonly List<Effect> _effects = new();
    private readonly List<StoreKind> _releasedKinds = new();
    private IReadOnlyDictionary<string, StoreDefinition>? _catalogue;
    private LoadoutDefinition? _loadout;
    private StandardMaterial3D _bodyMaterial = null!;
    private StandardMaterial3D _flareMaterial = null!;
    private Mesh _bombMesh = null!;
    private Mesh _rocketMesh = null!;
    private Mesh _tankMesh = null!;
    private int _seenDetonations;

    public void Build(
        LoadoutDefinition? loadout,
        IReadOnlyDictionary<string, StoreDefinition> catalogue,
        string aircraftId)
    {
        _loadout = loadout;
        _catalogue = catalogue;
        Color tint = IsAxis(aircraftId)
            ? new Color(0.24f, 0.27f, 0.22f)
            : new Color(0.20f, 0.27f, 0.17f);
        _bodyMaterial = new StandardMaterial3D
        {
            AlbedoColor = tint,
            Roughness = 0.7f,
            Metallic = 0.15f,
        };
        _flareMaterial = new StandardMaterial3D
        {
            AlbedoColor = new Color(1.0f, 0.55f, 0.15f, 0.9f),
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            BlendMode = BaseMaterial3D.BlendModeEnum.Add,
        };

        BuildReleasedPrototypes();
        BuildAttached();
        BuildPool();
    }

    private static bool IsAxis(string id) =>
        id.StartsWith("bf109", StringComparison.Ordinal)
        || id.StartsWith("fw190", StringComparison.Ordinal)
        || id.StartsWith("ju88", StringComparison.Ordinal);

    // --- attached stores ------------------------------------------------------

    private void BuildAttached()
    {
        _attachedRoot = new Node3D { Name = "AttachedStores" };
        AddChild(_attachedRoot);
        if (_loadout is null)
        {
            return;
        }

        for (int s = 0; s < _loadout.Stations.Length; s++)
        {
            StoreStation station = _loadout.Stations[s];
            if (station.Internal)
            {
                // Bomb-bay stores are not drawn (no bay doors yet — stated).
                continue;
            }

            if (!_catalogue!.TryGetValue(station.StoreId, out StoreDefinition? store))
            {
                continue;
            }

            for (int n = 0; n < station.Count; n++)
            {
                Node3D node = BuildStoreNode(store);
                // Side-by-side for multi-store stations (small lateral spacing).
                float lateral = (float)(n - (station.Count - 1) * 0.5)
                    * ((float)store.DiameterM + 0.06f);
                Vector3 local = BodyToLocal(station.PositionBody)
                    + new Vector3(lateral, 0.0f, 0.0f);
                node.Position = local;
                node.Visible = true;
                ApplyAttachedVisibility(node);
                _attachedRoot.AddChild(node);
                _attachedNodes.Add(new AttachedNode(node, s, n));
            }
        }
    }

    private readonly List<AttachedNode> _attachedNodes = new();

    private readonly record struct AttachedNode(Node3D Node, int Station, int Within);

    /// <summary>
    /// Hides the attached store meshes whose station has been emptied (the released
    /// count per station is supplied by the HUD state). The LOD visibility range still
    /// hides the whole attached root at distance, so this only affects the near view.
    /// </summary>
    public void SetStationRemaining(int[] stationRemaining)
    {
        for (int i = 0; i < _attachedNodes.Count; i++)
        {
            AttachedNode a = _attachedNodes[i];
            bool loaded = a.Station < stationRemaining.Length
                && a.Within < stationRemaining[a.Station];
            if (a.Node.Visible != loaded)
            {
                a.Node.Visible = loaded;
            }
        }
    }

    private Node3D BuildStoreNode(StoreDefinition store)
    {
        var root = new Node3D();
        float r = (float)store.DiameterM * 0.5f;
        float len = (float)store.LengthM;
        switch (store.Kind)
        {
            case StoreKind.Rocket:
                BuildRocket(root, r, len);
                break;
            case StoreKind.DropTank:
                BuildTank(root, r, len);
                break;
            default:
                BuildBomb(root, r, len);
                break;
        }

        return root;
    }

    private void BuildBomb(Node3D root, float r, float len)
    {
        float bodyLen = len * 0.68f;
        var body = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = r, BottomRadius = r, Height = bodyLen, RadialSegments = 12,
            },
            MaterialOverride = _bodyMaterial,
        };
        body.RotationDegrees = new Vector3(90.0f, 0.0f, 0.0f);  // axis along local Z
        root.AddChild(body);

        // Ogive nose: a cone at the forward (-Z) end.
        var nose = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = 0.0f, BottomRadius = r, Height = len * 0.32f, RadialSegments = 12,
            },
            MaterialOverride = _bodyMaterial,
        };
        nose.RotationDegrees = new Vector3(-90.0f, 0.0f, 0.0f);
        nose.Position = new Vector3(0.0f, 0.0f, -(bodyLen * 0.5f + len * 0.16f));
        root.AddChild(nose);

        // Fin cross at the aft (+Z) end.
        float finLen = len * 0.22f;
        float finSpan = r * 2.6f;
        for (int i = 0; i < 4; i++)
        {
            var fin = new MeshInstance3D
            {
                Mesh = new BoxMesh { Size = new Vector3(finSpan, 0.012f, finLen) },
                MaterialOverride = _bodyMaterial,
            };
            fin.RotationDegrees = new Vector3(0.0f, 0.0f, i * 45.0f);
            fin.Position = new Vector3(0.0f, 0.0f, bodyLen * 0.5f - finLen * 0.3f);
            root.AddChild(fin);
        }
    }

    private void BuildRocket(Node3D root, float r, float len)
    {
        var body = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = r, BottomRadius = r, Height = len * 0.9f, RadialSegments = 10,
            },
            MaterialOverride = _bodyMaterial,
        };
        body.RotationDegrees = new Vector3(90.0f, 0.0f, 0.0f);
        root.AddChild(body);

        var nose = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = 0.0f, BottomRadius = r, Height = len * 0.12f, RadialSegments = 10,
            },
            MaterialOverride = _bodyMaterial,
        };
        nose.RotationDegrees = new Vector3(-90.0f, 0.0f, 0.0f);
        nose.Position = new Vector3(0.0f, 0.0f, -(len * 0.45f + len * 0.06f));
        root.AddChild(nose);

        // Four fins at the aft end.
        float finLen = len * 0.18f;
        float finSpan = r * 3.0f;
        for (int i = 0; i < 4; i++)
        {
            var fin = new MeshInstance3D
            {
                Mesh = new BoxMesh { Size = new Vector3(finSpan, 0.01f, finLen) },
                MaterialOverride = _bodyMaterial,
            };
            fin.RotationDegrees = new Vector3(0.0f, 0.0f, i * 45.0f);
            fin.Position = new Vector3(0.0f, 0.0f, len * 0.36f);
            root.AddChild(fin);
        }

        // Launch rail: a thin box under the rocket.
        var rail = new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = new Vector3(0.05f, 0.05f, len * 0.8f) },
            MaterialOverride = _bodyMaterial,
        };
        rail.Position = new Vector3(0.0f, r + 0.03f, 0.0f);
        root.AddChild(rail);
    }

    private void BuildTank(Node3D root, float r, float len)
    {
        // Teardrop: a stretched sphere.
        var body = new MeshInstance3D
        {
            Mesh = new SphereMesh
            {
                Radius = r, Height = r * 2.0f, RadialSegments = 12, Rings = 6,
            },
            MaterialOverride = _bodyMaterial,
        };
        body.Scale = new Vector3(1.0f, 1.0f, len / (r * 2.0f));
        root.AddChild(body);

        // Pylon.
        var pylon = new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = new Vector3(0.06f, 0.12f, len * 0.4f) },
            MaterialOverride = _bodyMaterial,
        };
        pylon.Position = new Vector3(0.0f, r + 0.06f, 0.0f);
        root.AddChild(pylon);
    }

    private static void ApplyAttachedVisibility(Node3D node)
    {
        foreach (Node child in node.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (child is GeometryInstance3D instance)
            {
                instance.VisibilityRangeBegin = 0.0f;
                instance.VisibilityRangeEnd = AttachedVisibleEnd;
                instance.VisibilityRangeBeginMargin = 20.0f;
                instance.VisibilityRangeEndMargin = 20.0f;
                instance.VisibilityRangeFadeMode =
                    GeometryInstance3D.VisibilityRangeFadeModeEnum.Self;
            }
        }
    }

    // --- released stores ------------------------------------------------------

    private void BuildReleasedPrototypes()
    {
        _bombMesh = new SphereMesh
        {
            Radius = 0.16f, Height = 0.9f, RadialSegments = 8, Rings = 4,
        };
        _rocketMesh = new CylinderMesh
        {
            TopRadius = 0.05f, BottomRadius = 0.05f, Height = 1.4f, RadialSegments = 6,
        };
        _tankMesh = new SphereMesh
        {
            Radius = 0.18f, Height = 1.2f, RadialSegments = 8, Rings = 4,
        };
    }

    private void BuildPool()
    {
        for (int i = 0; i < MaxReleased; i++)
        {
            var mesh = new MeshInstance3D
            {
                Mesh = _bombMesh,
                MaterialOverride = _bodyMaterial,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Visible = false,
            };
            AddChild(mesh);
            _released.Add(mesh);

            var flare = new MeshInstance3D
            {
                Mesh = new QuadMesh { Size = new Vector2(0.6f, 0.6f) },
                MaterialOverride = _flareMaterial,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Visible = false,
            };
            AddChild(flare);
            _flares.Add(flare);
        }

        for (int i = 0; i < 12; i++)
        {
            _effects.Add(new Effect());
        }
    }

    /// <summary>Builds the release-order kind list (station order, count expanded).</summary>
    private void RebuildReleasedKinds()
    {
        _releasedKinds.Clear();
        if (_loadout is null)
        {
            return;
        }

        foreach (StoreStation station in _loadout.Stations)
        {
            StoreKind kind = _catalogue != null
                && _catalogue.TryGetValue(station.StoreId, out StoreDefinition? store)
                ? store.Kind
                : StoreKind.Bomb;
            for (int n = 0; n < station.Count; n++)
            {
                _releasedKinds.Add(kind);
            }
        }
    }

    // --- per-frame update -----------------------------------------------------

    public void Update(
        AircraftSimulator sim, Transform3D aircraftTransform, RenderOrigin origin,
        double delta, int[]? stationRemaining = null)
    {
        if (_attachedRoot is not null)
        {
            _attachedRoot.GlobalTransform = aircraftTransform;
        }

        if (stationRemaining is not null)
        {
            SetStationRemaining(stationRemaining);
        }

        UpdateReleased(sim, origin);
        UpdateEffects(sim, origin, delta);
    }

    private void UpdateReleased(AircraftSimulator sim, RenderOrigin origin)
    {
        if (_releasedKinds.Count == 0)
        {
            RebuildReleasedKinds();
        }

        int count = sim.Stores.FallingCount;
        for (int i = 0; i < MaxReleased; i++)
        {
            bool active = i < count;
            MeshInstance3D mesh = _released[i];
            MeshInstance3D flare = _flares[i];
            if (!active)
            {
                mesh.Visible = false;
                flare.Visible = false;
                continue;
            }

            Vec3 pos = sim.Stores.FallingPositionAt(i);
            Vec3 vel = sim.Stores.FallingVelocityAt(i);
            double age = sim.Stores.FallingAgeAt(i);
            StoreKind kind = i < _releasedKinds.Count ? _releasedKinds[i] : StoreKind.Bomb;
            mesh.Mesh = kind switch
            {
                StoreKind.Rocket => _rocketMesh,
                StoreKind.DropTank => _tankMesh,
                _ => _bombMesh,
            };
            mesh.Visible = true;
            Vector3 gpos = SimBridge.ToGodot(pos, origin);
            Vector3 dir = vel.Length > 0.5
                ? SimBridge.ToGodot(vel).Normalized()
                : Vector3.Down;
            mesh.GlobalTransform = new Transform3D(BasisLooking(dir), gpos);

            // Rocket exhaust flare during the motor burn (first second of flight).
            bool burning = kind == StoreKind.Rocket && age < 1.0;
            flare.Visible = burning;
            if (burning)
            {
                flare.GlobalTransform = new Transform3D(
                    BasisLooking(dir), gpos - dir * 0.7f);
            }
        }
    }

    private void UpdateEffects(AircraftSimulator sim, RenderOrigin origin, double delta)
    {
        int detonations = sim.Stores.DetonationCount;
        if (detonations < _seenDetonations)
        {
            // A new simulator (ResetFlight) restarted the ring.
            _seenDetonations = 0;
        }

        for (int i = _seenDetonations; i < detonations; i++)
        {
            SpawnEffect(sim.Stores.DetonationAt(i), origin);
        }

        _seenDetonations = detonations;
        for (int i = 0; i < _effects.Count; i++)
        {
            Effect e = _effects[i];
            if (!e.Alive)
            {
                continue;
            }

            e.Age += delta;
            // A 500 lb bomb throws a large, short-lived fireball: expand to ~60 m radius
            // over half a second so it dominates the 150 m detonation camera, then fade.
            float t = (float)Math.Clamp(e.Age / 0.5, 0.0, 1.0);
            e.Flash.Scale = Vector3.One * (1.0f + t * 59.0f);
            e.Flash.Transparency = t * 0.5f;
            if (e.Age > 5.0)
            {
                e.Root.Visible = false;
                e.Alive = false;
            }
        }
    }

    private void SpawnEffect(DetonationEvent evt, RenderOrigin origin)
    {
        Effect? slot = null;
        for (int i = 0; i < _effects.Count; i++)
        {
            if (!_effects[i].Alive)
            {
                slot = _effects[i];
                break;
            }
        }

        if (slot is null)
        {
            return;
        }

        if (slot.Root is null)
        {
            BuildEffectNode(slot);
        }

        Node3D root = slot.Root!;
        Vector3 pos = SimBridge.ToGodot(evt.Position, origin);
        root.GlobalPosition = pos;
        root.Visible = true;
        slot.Age = 0.0;
        slot.Alive = true;
        slot.Flash.Transparency = 0.0f;
        slot.Flash.Scale = Vector3.One;
        slot.Smoke.Emitting = true;
        slot.Smoke.Restart();
    }

    private void BuildEffectNode(Effect slot)
    {
        slot.Root = new Node3D();
        AddChild(slot.Root);

        slot.Flash = new MeshInstance3D
        {
            Mesh = new SphereMesh { Radius = 1.0f, Height = 2.0f, RadialSegments = 12, Rings = 6 },
            MaterialOverride = new StandardMaterial3D
            {
                AlbedoColor = new Color(1.0f, 0.75f, 0.35f, 1.0f),
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                BlendMode = BaseMaterial3D.BlendModeEnum.Add,
            },
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        slot.Root.AddChild(slot.Flash);

        slot.Smoke = new CpuParticles3D
        {
            Amount = 80,
            Lifetime = 5.0f,
            Emitting = false,
            LocalCoords = false,
            Direction = new Vector3(0.0f, 1.0f, 0.0f),
            Spread = 12.0f,
            InitialVelocityMin = 3.0f,
            InitialVelocityMax = 7.0f,
            Gravity = new Vector3(0.0f, 2.5f, 0.0f),
            ScaleAmountMin = 2.0f,
            ScaleAmountMax = 6.0f,
            Mesh = new QuadMesh
            {
                Material = new StandardMaterial3D
                {
                    AlbedoTexture = SoftCircle(),
                    AlbedoColor = new Color(0.12f, 0.12f, 0.12f, 0.7f),
                    BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                    Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                    ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                    VertexColorUseAsAlbedo = true,
                },
                Size = new Vector2(2.0f, 2.0f),
            },
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        slot.Root.AddChild(slot.Smoke);
    }

    private static GradientTexture2D? _softCircle;

    private static GradientTexture2D SoftCircle()
    {
        if (_softCircle is not null)
        {
            return _softCircle;
        }

        _softCircle = new GradientTexture2D
        {
            Gradient = new Gradient
            {
                Colors = new[] { Colors.White, new Color(1.0f, 1.0f, 1.0f, 0.0f) },
                Offsets = new[] { 0.0f, 1.0f },
            },
            Width = 64,
            Height = 64,
            Fill = GradientTexture2D.FillEnum.Radial,
            FillFrom = new Vector2(0.5f, 0.5f),
            FillTo = new Vector2(0.5f, 0.0f),
        };
        return _softCircle;
    }

    /// <summary>Body-frame offset (+X fwd, +Y right, +Z down) to Godot local (child of the aircraft).</summary>
    private static Vector3 BodyToLocal(Vec3 b) =>
        new((float)b.Y, (float)-b.Z, (float)-b.X);

    /// <summary>
    /// A basis whose local -Z (forward) points along <paramref name="dir"/> with local
    /// +Y as close to world up as possible (the released store noses along its velocity).
    /// </summary>
    private static Basis BasisLooking(Vector3 dir)
    {
        Vector3 z = -dir.Normalized();
        Vector3 x = Vector3.Up.Cross(z);
        if (x.LengthSquared() < 1e-6f)
        {
            x = Vector3.Right;
        }
        else
        {
            x = x.Normalized();
        }

        Vector3 y = z.Cross(x).Normalized();
        return new Basis(x, y, z);
    }
}