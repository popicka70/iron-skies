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
        public MeshInstance3D FlashCore = null!;
        public OmniLight3D FlashLight = null!;
        public CpuParticles3D Dust = null!;
        public CpuParticles3D Smoke = null!;
        public CpuParticles3D Embers = null!;
        public double Age;
        public bool Alive;
    }

    private Node3D _attachedRoot = null!;
    private readonly List<Node3D> _released = new();
    private readonly List<MeshInstance3D> _flares = new();
    private readonly List<Effect> _effects = new();
    private readonly List<MeshInstance3D> _scorches = new();
    private readonly List<StoreKind> _releasedKinds = new();
    private readonly List<StoreDefinition> _releasedDefs = new();
    private IReadOnlyDictionary<string, StoreDefinition>? _catalogue;
    private LoadoutDefinition? _loadout;
    private StandardMaterial3D _bodyMaterial = null!;
    private StandardMaterial3D _bandMaterial = null!;
    private StandardMaterial3D _flareMaterial = null!;
    private StandardMaterial3D? _scorchMaterial;
    private Mesh? _scorchMesh;
    private int _seenDetonations;

    public void Build(
        LoadoutDefinition? loadout,
        IReadOnlyDictionary<string, StoreDefinition> catalogue,
        string aircraftId)
    {
        _loadout = loadout;
        _catalogue = catalogue;
        Color tint = IsAxis(aircraftId)
            ? new Color(0.26f, 0.29f, 0.24f)
            : new Color(0.24f, 0.30f, 0.19f);
        _bodyMaterial = new StandardMaterial3D
        {
            AlbedoColor = tint,
            Roughness = 0.7f,
            Metallic = 0.15f,
        };
        // US/British GP bombs carried a yellow band near the nose; it also makes the
        // released pair readable against the terrain at the release camera range.
        _bandMaterial = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.82f, 0.66f, 0.12f),
            Roughness = 0.55f,
            Metallic = 0.10f,
        };
        _flareMaterial = new StandardMaterial3D
        {
            AlbedoColor = new Color(1.0f, 0.55f, 0.15f, 0.9f),
            AlbedoTexture = SoftCircle(),
            BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            BlendMode = BaseMaterial3D.BlendModeEnum.Add,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
        };
        BuildScorchResources();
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

        // Yellow HE band just behind the nose (authentic US/UK GP marking).
        var band = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = r * 1.04f, BottomRadius = r * 1.04f,
                Height = Mathf.Max(0.06f, len * 0.07f), RadialSegments = 12,
            },
            MaterialOverride = _bandMaterial,
        };
        band.RotationDegrees = new Vector3(90.0f, 0.0f, 0.0f);
        band.Position = new Vector3(0.0f, 0.0f, -bodyLen * 0.5f + len * 0.16f);
        root.AddChild(band);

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

    private void BuildPool()
    {
        RebuildReleasedKinds();
        for (int i = 0; i < _releasedKinds.Count; i++)
        {
            Node3D node = BuildStoreNode(_releasedDefs[i]);
            node.Visible = false;
            AddChild(node);
            _released.Add(node);

            var flare = new MeshInstance3D
            {
                Mesh = new QuadMesh { Size = new Vector2(1.6f, 1.6f) },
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

    /// <summary>Builds the release-order kind and definition lists (station order).</summary>
    private void RebuildReleasedKinds()
    {
        _releasedKinds.Clear();
        _releasedDefs.Clear();
        if (_loadout is null)
        {
            return;
        }

        foreach (StoreStation station in _loadout.Stations)
        {
            StoreDefinition? store = _catalogue != null
                && _catalogue.TryGetValue(station.StoreId, out StoreDefinition? found)
                ? found
                : null;
            if (store is null)
            {
                continue;
            }

            for (int n = 0; n < station.Count; n++)
            {
                _releasedKinds.Add(store.Kind);
                _releasedDefs.Add(store);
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
        int count = Math.Min(sim.Stores.FallingCount, _released.Count);
        for (int i = 0; i < _released.Count; i++)
        {
            bool active = i < count;
            Node3D node = _released[i];
            MeshInstance3D flare = _flares[i];
            if (!active)
            {
                node.Visible = false;
                flare.Visible = false;
                continue;
            }

            Vec3 pos = sim.Stores.FallingPositionAt(i);
            Vec3 vel = sim.Stores.FallingVelocityAt(i);
            double age = sim.Stores.FallingAgeAt(i);
            StoreKind kind = i < _releasedKinds.Count ? _releasedKinds[i] : StoreKind.Bomb;
            node.Visible = true;
            Vector3 gpos = origin.Globe?.EcefPosition(pos) ?? SimBridge.ToGodot(pos, origin);
            Vector3 dir = vel.Length > 0.5
                ? (origin.Globe?.EcefVector(vel) ?? SimBridge.ToGodot(vel)).Normalized()
                : Vector3.Down;
            node.GlobalTransform = new Transform3D(BasisLooking(dir), gpos);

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

    // Detonation effect (spec 0011 S5b rework 3): the 500 lb GP bomb effect is a short
    // bright flash (~13 m, 0.15 s), a dark dust/debris fountain and a rising smoke column
    // (rising tens of metres and fading over ~15 s), plus a ground scorch. It is entirely
    // presentation: no sim state is touched, so determinism is unchanged.
    private const float FlashSeconds = 0.15f;
    private const float FlashDiameterM = 13.0f;
    private const float SmokeEmitSeconds = 5.0f;
    private const float EffectLifeSeconds = 18.0f;

    internal void CaptureGlobeDetonations(AircraftSimulator sim, RenderOrigin origin)
    {
        for (int i = 0; i < sim.Stores.DetonationCount; i++)
            SpawnEffect(sim.Stores.DetonationAt(i), origin);
    }

    private void UpdateEffects(AircraftSimulator sim, RenderOrigin origin, double delta)
    {
        if (origin.Globe is null)
        {
            int detonations = sim.Stores.DetonationCount;
            if (detonations < _seenDetonations)
                _seenDetonations = 0;

            for (int i = _seenDetonations; i < detonations; i++)
                SpawnEffect(sim.Stores.DetonationAt(i), origin);
            _seenDetonations = detonations;
        }

        for (int i = 0; i < _effects.Count; i++)
        {
            Effect e = _effects[i];
            if (!e.Alive)
            {
                continue;
            }

            e.Age += delta;
            double t = e.Age;
            if (t < FlashSeconds)
            {
                float k = (float)(t / FlashSeconds);
                e.Flash.Visible = true;
                e.Flash.Scale = Vector3.One * (0.65f + k * 0.55f);
                e.Flash.Transparency = k * 0.62f;
                e.FlashCore.Visible = true;
                e.FlashCore.Scale = Vector3.One * (0.7f + k * 0.7f);
                e.FlashCore.Transparency = k * k * 0.85f;
                e.FlashLight.LightEnergy = 7.0f * (1.0f - k);
            }
            else if (e.Flash.Visible)
            {
                e.Flash.Visible = false;
                e.FlashCore.Visible = false;
                e.FlashLight.LightEnergy = 0.0f;
            }

            if (t > SmokeEmitSeconds && e.Smoke.Emitting)
            {
                e.Smoke.Emitting = false;
            }

            if (t > EffectLifeSeconds)
            {
                e.Smoke.Emitting = false;
                e.Dust.Emitting = false;
                e.Embers.Emitting = false;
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
            // All slots busy: reuse the oldest so a long pass still shows the latest hits.
            slot = _effects[0];
            for (int i = 1; i < _effects.Count; i++)
            {
                if (_effects[i].Age > slot.Age)
                {
                    slot = _effects[i];
                }
            }
        }

        if (slot.Root is null)
        {
            BuildEffectNode(slot);
        }

        Node3D root = slot.Root!;
        Vector3 pos = origin.Globe?.EcefPosition(evt.Position) ?? SimBridge.ToGodot(evt.Position, origin);
        Vec3 grid = default;
        if (origin.Globe is { } globe)
        {
            grid = globe.GridAt(GlobeGeodesy.FromEcef(evt.Position));
            globe.Place(root, grid.X, grid.Y, grid.Z, exactMesh: true);
            slot.Dust.LocalCoords = slot.Smoke.LocalCoords = slot.Embers.LocalCoords = true;
        }
        else
            root.GlobalPosition = pos;
        root.Visible = true;
        slot.Age = 0.0;
        slot.Alive = true;
        slot.Flash.Visible = true;
        slot.Flash.Transparency = 0.0f;
        slot.Flash.Scale = Vector3.One * 0.65f;
        slot.FlashCore.Visible = true;
        slot.FlashCore.Transparency = 0.0f;
        slot.FlashCore.Scale = Vector3.One * 0.7f;
        slot.FlashLight.LightEnergy = 7.0f;
        slot.Dust.Emitting = true;
        slot.Dust.Restart();
        slot.Smoke.Emitting = true;
        slot.Smoke.Restart();
        slot.Embers.Emitting = true;
        slot.Embers.Restart();

        SpawnScorch(pos, evt.Radius, origin.Globe, grid);
    }

    private void BuildEffectNode(Effect slot)
    {
        slot.Root = new Node3D();
        AddChild(slot.Root);

        slot.Flash = new MeshInstance3D
        {
            Mesh = new QuadMesh
            {
                Size = new Vector2(FlashDiameterM, FlashDiameterM),
                Material = new StandardMaterial3D
                {
                    AlbedoTexture = SoftCircle(),
                    AlbedoColor = new Color(1.0f, 0.70f, 0.32f),
                    BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                    ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                    Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                    BlendMode = BaseMaterial3D.BlendModeEnum.Add,
                    CullMode = BaseMaterial3D.CullModeEnum.Disabled,
                },
            },
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        slot.Flash.Position = new Vector3(0.0f, 5.0f, 0.0f);
        slot.Root.AddChild(slot.Flash);

        slot.FlashCore = new MeshInstance3D
        {
            Mesh = new QuadMesh
            {
                Size = new Vector2(6.0f, 6.0f),
                Material = new StandardMaterial3D
                {
                    AlbedoTexture = SoftCircle(),
                    AlbedoColor = new Color(1.0f, 0.88f, 0.62f),
                    BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                    ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                    Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                    BlendMode = BaseMaterial3D.BlendModeEnum.Add,
                    CullMode = BaseMaterial3D.CullModeEnum.Disabled,
                },
            },
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Position = new Vector3(0.0f, 5.0f, 0.0f),
        };
        slot.Root.AddChild(slot.FlashCore);

        slot.FlashLight = new OmniLight3D
        {
            LightColor = new Color(1.0f, 0.66f, 0.30f),
            OmniRange = 45.0f,
            LightEnergy = 0.0f,
            ShadowEnabled = false,
        };
        slot.FlashLight.Position = new Vector3(0.0f, 4.0f, 0.0f);
        slot.Root.AddChild(slot.FlashLight);

        // Dust/debris fountain: 120 one-shot particles, thrown out and up at 10-26 m/s,
        // falling back under gravity; brown, soft alpha billboards.
        slot.Dust = MakeEmitter(
            amount: 240, lifetime: 3.4f, oneShot: true, explosiveness: 1.0f,
            velocityMin: 10.0f, velocityMax: 26.0f, spread: 64.0f,
            gravity: new Vector3(0.0f, -7.0f, 0.0f), scaleMin: 1.5f, scaleMax: 3.8f,
            scaleCurve: new[] { 0.3f, 0.85f, 1.05f, 1.2f },
            color: new Color(0.30f, 0.25f, 0.20f),
            ramp: new[] { (0.0f, 0.0f), (0.08f, 0.92f), (0.55f, 0.72f), (1.0f, 0.0f) },
            additive: false);
        slot.Dust.Position = new Vector3(0.0f, 0.8f, 0.0f);

        // Smoke column: 600 particles over a 5 s emission, 10 s lifetime, rising at
        // 2.5-5 m/s and growing to 8-13 m; this is the column visible in the aftermath.
        slot.Smoke = MakeEmitter(
            amount: 600, lifetime: 10.0f, oneShot: false, explosiveness: 0.0f,
            velocityMin: 6.0f, velocityMax: 11.0f, spread: 7.0f,
            gravity: new Vector3(0.3f, 0.20f, 0.0f), scaleMin: 4.0f, scaleMax: 7.0f,
            scaleCurve: new[] { 0.30f, 0.80f, 1.40f, 1.90f },
            color: new Color(0.17f, 0.16f, 0.15f),
            ramp: new[] { (0.0f, 0.0f), (0.05f, 0.65f), (0.65f, 0.55f), (1.0f, 0.0f) },
            additive: false, dampingMin: 0.05f, dampingMax: 0.10f);
        slot.Smoke.Position = new Vector3(0.0f, 1.2f, 0.0f);

        // Embers: 12 short additive sparks thrown with the dust.
        slot.Embers = MakeEmitter(
            amount: 12, lifetime: 0.9f, oneShot: true, explosiveness: 1.0f,
            velocityMin: 14.0f, velocityMax: 30.0f, spread: 58.0f,
            gravity: new Vector3(0.0f, -13.0f, 0.0f), scaleMin: 0.05f, scaleMax: 0.12f,
            scaleCurve: new[] { 0.0f, 1.0f, 0.6f, 0.2f },
            color: new Color(1.0f, 0.42f, 0.10f),
            ramp: new[] { (0.0f, 0.90f), (0.5f, 0.7f), (1.0f, 0.0f) },
            additive: true);
        slot.Embers.Position = new Vector3(0.0f, 1.0f, 0.0f);

        slot.Root.AddChild(slot.Dust);
        slot.Root.AddChild(slot.Smoke);
        slot.Root.AddChild(slot.Embers);
    }

    private CpuParticles3D MakeEmitter(
        int amount, float lifetime, bool oneShot, float explosiveness,
        float velocityMin, float velocityMax, float spread, Vector3 gravity,
        float scaleMin, float scaleMax, float[] scaleCurve,
        Color color, (float At, float Alpha)[] ramp, bool additive,
        float dampingMin = 0.15f, float dampingMax = 0.45f)
    {
        var material = new StandardMaterial3D
        {
            AlbedoTexture = PuffTexture(),
            // Tint/alpha live on the material: CpuParticles3D.Color is not multiplied
            // into an unshaded StandardMaterial3D vertex color in this build, so relying
            // on it rendered the dust/smoke white (spec 0011 S5b rework 3).
            AlbedoColor = new Color(color.R, color.G, color.B, PeakAlpha(ramp)),
            BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            VertexColorUseAsAlbedo = false,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
            BlendMode = additive
                ? BaseMaterial3D.BlendModeEnum.Add
                : BaseMaterial3D.BlendModeEnum.Mix,
        };

        return new CpuParticles3D
        {
            Amount = amount,
            Lifetime = lifetime,
            OneShot = oneShot,
            Explosiveness = explosiveness,
            Emitting = false,
            LocalCoords = false,
            Direction = new Vector3(0.0f, 1.0f, 0.0f),
            Spread = spread,
            InitialVelocityMin = velocityMin,
            InitialVelocityMax = velocityMax,
            Gravity = gravity,
            DampingMin = dampingMin,
            DampingMax = dampingMax,
            ScaleAmountMin = scaleMin,
            ScaleAmountMax = scaleMax,
            ScaleAmountCurve = BuildCurve(scaleCurve),
            Color = Colors.White,
            AngleMin = 0.0f,
            AngleMax = 360.0f,
            Mesh = new QuadMesh { Size = Vector2.One, Material = material },
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
    }

    private static float PeakAlpha((float At, float Alpha)[] stops)
    {
        float peak = 0.0f;
        for (int i = 0; i < stops.Length; i++)
        {
            peak = Mathf.Max(peak, stops[i].Alpha);
        }

        return peak;
    }

    private static Curve BuildCurve(float[] values)
    {
        var curve = new Curve();
        for (int i = 0; i < values.Length; i++)
        {
            curve.AddPoint(new Vector2((float)i / (values.Length - 1), values[i]));
        }

        return curve;
    }

    // --- ground scorch --------------------------------------------------------

    private void BuildScorchResources()
    {
        const string path = "res://assets/aircraft/damage/scorch.png";
        if (!ResourceLoader.Exists(path))
        {
            return;
        }

        Texture2D? texture = ResourceLoader.Load<Texture2D>(path);
        if (texture is null)
        {
            return;
        }

        _scorchMaterial = new StandardMaterial3D
        {
            AlbedoTexture = texture,
            AlbedoColor = new Color(0.18f, 0.16f, 0.14f, 0.88f),
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
            TextureFilter = BaseMaterial3D.TextureFilterEnum.LinearWithMipmaps,
        };
        _scorchMesh = new QuadMesh
        {
            Size = new Vector2(16.0f, 14.0f),
            Material = _scorchMaterial,
        };
    }

    private void SpawnScorch(Vector3 ground, double blastRadius, GlobeRender? globe, Vec3 grid)
    {
        if (_scorchMesh is null)
        {
            return;
        }

        // Light ground scorch at the crater, sized from the blast radius (~15 m for the
        // AN-M64), kept for the rest of the flight.
        while (_scorches.Count >= 16)
        {
            _scorches[0].QueueFree();
            _scorches.RemoveAt(0);
        }

        var node = new MeshInstance3D
        {
            Mesh = _scorchMesh,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            RotationDegrees = new Vector3(-90.0f, 0.0f, 0.0f),
            Scale = Vector3.One * (float)Math.Clamp(blastRadius / 14.0, 0.7, 1.4),
        };
        node.Position = new Vector3(ground.X, ground.Y + 0.12f, ground.Z);
        AddChild(node);
        globe?.Place(node, grid.X, grid.Y, grid.Z + 0.12, exactMesh: true, modelBasis: node.Transform.Basis);
        _scorches.Add(node);
    }

    private static GradientTexture2D? _softCircle;
    private static GradientTexture2D? _puff;

    public static GradientTexture2D SoftCircle()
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

    /// <summary>
    /// Softer puff gradient for dust/smoke: a broad core with a long soft edge, so
    /// overlapping billboards merge into a cloud instead of reading as separate discs.
    /// </summary>
    public static GradientTexture2D PuffTexture()
    {
        if (_puff is not null)
        {
            return _puff;
        }

        _puff = new GradientTexture2D
        {
            Gradient = new Gradient
            {
                Colors = new[]
                {
                    new Color(1.0f, 1.0f, 1.0f, 0.80f),
                    new Color(1.0f, 1.0f, 1.0f, 0.55f),
                    new Color(1.0f, 1.0f, 1.0f, 0.0f),
                },
                Offsets = new[] { 0.0f, 0.45f, 1.0f },
            },
            Width = 64,
            Height = 64,
            Fill = GradientTexture2D.FillEnum.Radial,
            FillFrom = new Vector2(0.5f, 0.5f),
            FillTo = new Vector2(0.5f, 0.0f),
        };
        return _puff;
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