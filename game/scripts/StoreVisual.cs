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
/// <item>a detonation spawns a flash + volumetric-style billowing smoke column, dust/debris
/// skirt, and cooling fireball core via <c>smoke_plume.gdshader</c> (pooled
/// <see cref="MultiMeshInstance3D"/> with zero per-frame allocations).</item>
/// </list>
/// Bomb-bay (internal) stores are not drawn — there are no bay doors yet (stated). The
/// attached stores are hidden at LOD1/LOD2 and the impostor (visibility range 0–160 m,
/// the LOD0 range), so they never float beside a decimated model.
/// </summary>
public sealed partial class StoreVisual : Node3D
{
    private const int MaxReleased = 96;
    private const float AttachedVisibleEnd = 160.0f;

    private const int MaxPlumesPerEffect = 320;
    private const int FireTonguesPerEffect = 3;
    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SunColorParam = "sun_color";
    private static readonly StringName SunEnergyParam = "sun_energy";
    private static readonly StringName SkyHorizonParam = "sky_horizon";
    private static readonly StringName SkyTopParam = "sky_top";
    private static readonly StringName FireUnderGlowParam = "fire_underglow";
    private static readonly StringName FireTimeParam = "fire_time";
    private static readonly StringName NightFactorParam = "night_factor";

    private struct PlumeParticle
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public float Age;
        public float Lifetime;
        public float StartScale;
        public float EndScale;
        public float Drag;
        public float Buoyancy;
        public float CurlFreq;
        public float CurlPhase;
        public float CurlAmp;
        public float Kind; // 0 = smoke column, 1 = dust/debris skirt, 2 = fireball->soot core
        public float Seed;
        public float Opacity;
    }

    private sealed class Effect
    {
        public Node3D Root = null!;
        public MultiMeshInstance3D FireNode = null!;
        public MultiMesh FireMm = null!;
        public OmniLight3D FlashLight = null!;
        public MultiMeshInstance3D PlumesNode = null!;
        public MultiMesh PlumesMm = null!;
        public PlumeParticle[] Plumes = null!;
        public int PlumeCursor;
        public float EmitAccum;
        public float BlastScale;
        public float FireSeed;
        public Vec3 SimPosition;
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
    private ShaderMaterial? _plumeMaterial;
    private QuadMesh? _plumeQuad;
    private ShaderMaterial? _fireMaterial;
    private QuadMesh? _fireQuad;
    private StandardMaterial3D? _scorchMaterial;
    private Mesh? _scorchMesh;
    private int _seenDetonations;
    private double _fxTime;
    private uint _rng = 0x7A4D3E19u;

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
        || id.StartsWith("bf110", StringComparison.Ordinal)
        || id.StartsWith("fw190", StringComparison.Ordinal)
        || id.StartsWith("me262", StringComparison.Ordinal)
        || id.StartsWith("ar234", StringComparison.Ordinal)
        || id.StartsWith("ju88", StringComparison.Ordinal)
        || id.StartsWith("he111", StringComparison.Ordinal)
        || id.StartsWith("ju52", StringComparison.Ordinal);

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

    /// <summary>
    /// Spec 0038 L1: render time minus the latest physics tick's time (seconds). Falling
    /// stores are drawn <c>offset</c> seconds along their velocity (never before their release
    /// point), matching aircraft drawn at render time. 0 draws the latest tick.
    /// </summary>
    public double RenderTimeOffsetSeconds { get; set; }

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
            if (RenderTimeOffsetSeconds != 0.0)
            {
                double shift = Math.Max(RenderTimeOffsetSeconds, -age);
                pos += vel * shift;
                age += shift;
            }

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

    // Detonation effect (spec 0011 S5b rework 3 + turbulent fire/smoke polish):
    // dynamic multi-layered turbulent fireball/flame tongues (structure_fire.gdshader, 2.6 s),
    // blast flash light (0.75 s), immediate fireball-to-soot core, outward earth dust skirt,
    // and a cohesive billowing rising smoke column under-lit by the blast fire (6 s tapered
    // emission, ~12 s puff lifetime), plus embers and ground scorch. Presentation-only.
    private const float FlashLightSeconds = 0.75f;
    private const float FireballSeconds = 2.60f;
    private const float SmokeEmitSeconds = 6.0f;
    private const float EffectLifeSeconds = 20.0f;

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

        bool anyAlive = false;
        for (int i = 0; i < _effects.Count; i++)
        {
            if (_effects[i].Alive)
            {
                anyAlive = true;
                break;
            }
        }

        _fxTime += Math.Clamp(delta, 0.0, 0.1);
        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        if (anyAlive)
        {
            UpdatePlumeLighting(sunElev);
        }

        float fdt = (float)delta;
        for (int i = 0; i < _effects.Count; i++)
        {
            Effect e = _effects[i];
            if (!e.Alive)
            {
                continue;
            }

            if (origin.Globe is null)
            {
                e.Root.GlobalPosition = SimBridge.ToGodot(e.SimPosition, origin);
            }

            e.Age += delta;
            double t = e.Age;
            UpdateFireball(e, (float)t, sunElev);

            if (t < FlashLightSeconds)
            {
                float k = (float)(t / FlashLightSeconds);
                float falloff = (1.0f - k) * (1.0f - k);
                float nightBoost = 1.0f + 0.85f * CombatLightingModel.ComputeNightFactor(sunElev);
                e.FlashLight.LightEnergy = 7.5f * falloff * nightBoost * e.BlastScale;
            }
            else if (e.FlashLight.LightEnergy > 0.0f)
            {
                e.FlashLight.LightEnergy = 0.0f;
            }

            if (t < SmokeEmitSeconds)
            {
                EmitColumnSmoke(e, (float)t, fdt);
            }

            int visiblePlumes = UpdatePlumes(e, fdt, sunElev);

            if (t > EffectLifeSeconds || (t > SmokeEmitSeconds && visiblePlumes == 0 && t > 2.0))
            {
                e.Embers.Emitting = false;
                e.FireNode.Visible = false;
                e.PlumesNode.Visible = false;
                e.FlashLight.LightEnergy = 0.0f;
                e.Root.Visible = false;
                e.Alive = false;
            }
        }
    }

    private void UpdateFireball(Effect slot, float elapsedSec, float sunElev)
    {
        if (elapsedSec >= FireballSeconds)
        {
            if (slot.FireNode.Visible)
            {
                slot.FireNode.Visible = false;
                slot.FireMm.VisibleInstanceCount = 0;
            }
            return;
        }

        float ageFrac = Math.Clamp(elapsedSec / FireballSeconds, 0.0f, 1.0f);
        int visible = 0;
        for (int layer = 0; layer < FireTonguesPerEffect; layer++)
        {
            TurbulentFireFxModel.FlameTongueSample flame = TurbulentFireFxModel.ComputeFlameTongue(
                slot.BlastScale, 0.0f, sunElev, slot.FireSeed, _fxTime,
                isDetonation: true, detonationAgeFrac: ageFrac, tongueLayer: layer);
            if (!flame.Active)
            {
                continue;
            }

            Vector3 localPos = new(0.0f, flame.CenterOffsetYM, 0.0f);
            if (layer > 0)
            {
                float ang = slot.FireSeed * Mathf.Tau + (layer == 1 ? 1.15f : 3.85f);
                float rad = (1.6f + 1.4f * ageFrac) * slot.BlastScale * (layer == 1 ? 1.0f : 1.25f);
                localPos.X = MathF.Cos(ang) * rad;
                localPos.Z = MathF.Sin(ang) * rad;
            }

            slot.FireMm.SetInstanceTransform(
                visible,
                new Transform3D(Basis.FromScale(new Vector3(flame.WidthM, flame.HeightM, flame.WidthM)), localPos));
            slot.FireMm.SetInstanceColor(visible, Colors.White);
            slot.FireMm.SetInstanceCustomData(
                visible,
                new Color(flame.BurstAgeFrac, flame.AspectStretch, flame.PhaseSeed, flame.Intensity));
            visible++;
        }

        slot.FireMm.VisibleInstanceCount = visible;
        slot.FireNode.Visible = visible > 0;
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
            slot.Embers.LocalCoords = true;
        }
        else
        {
            root.GlobalPosition = pos;
        }

        float blastScale = Mathf.Clamp((float)(evt.Radius / 15.0), 0.55f, 1.8f);
        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        slot.BlastScale = blastScale;
        slot.FireSeed = NextFloat();
        slot.SimPosition = evt.Position;
        Array.Clear(slot.Plumes);
        slot.PlumeCursor = 0;
        slot.EmitAccum = 0.0f;

        root.Visible = true;
        slot.Age = 0.0;
        slot.Alive = true;
        UpdatePlumeLighting(sunElev);
        UpdateFireball(slot, 0.0f, sunElev);
        slot.FlashLight.LightEnergy = 7.5f * blastScale * (1.0f + 0.85f * CombatLightingModel.ComputeNightFactor(sunElev));

        SpawnDetonationBurst(slot, blastScale);
        slot.PlumesMm.VisibleInstanceCount = UpdatePlumes(slot, 0.0f, sunElev);
        slot.Embers.Emitting = true;
        slot.Embers.Restart();

        SpawnScorch(pos, evt.Radius, origin.Globe, grid);
    }

    private void EnsurePlumeResources()
    {
        if (_plumeMaterial is not null)
        {
            return;
        }

        _plumeMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/smoke_plume.gdshader"),
            RenderPriority = 2,
        };
        _plumeMaterial.SetShaderParameter(FireUnderGlowParam, TurbulentFireFxModel.MaxUnderGlow);
        _plumeQuad = new QuadMesh
        {
            Size = Vector2.One,
            Material = _plumeMaterial,
        };

        _fireMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/structure_fire.gdshader"),
            RenderPriority = 3,
        };
        _fireQuad = new QuadMesh
        {
            Size = Vector2.One,
            Material = _fireMaterial,
        };
        UpdatePlumeLighting(SkyAtmosphereModel.Current.SunElevationDegrees);
    }

    private void UpdatePlumeLighting(float sunElevationDeg)
    {
        if (_plumeMaterial is not null)
        {
            SkyAtmosphereState state = SkyAtmosphereModel.Current;
            (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
            _plumeMaterial.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
            _plumeMaterial.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(state.DirectionalLightColor));
            _plumeMaterial.SetShaderParameter(SunEnergyParam, state.DirectionalLightEnergy);
            _plumeMaterial.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(state.SkyHorizonColor));
            _plumeMaterial.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(state.SkyTopColor));
        }

        if (_fireMaterial is not null)
        {
            _fireMaterial.SetShaderParameter(FireTimeParam, (float)(_fxTime % 1000.0));
            _fireMaterial.SetShaderParameter(NightFactorParam, CombatLightingModel.ComputeNightFactor(sunElevationDeg));
        }
    }

    private void BuildEffectNode(Effect slot)
    {
        EnsurePlumeResources();
        slot.Root = new Node3D();
        AddChild(slot.Root);

        slot.FireMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = FireTonguesPerEffect,
            VisibleInstanceCount = 0,
            Mesh = _fireQuad,
        };
        slot.FireNode = new MultiMeshInstance3D
        {
            Multimesh = slot.FireMm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = new Aabb(
                new Vector3(-45.0f, -10.0f, -45.0f),
                new Vector3(90.0f, 100.0f, 90.0f)),
            Visible = false,
        };
        slot.Root.AddChild(slot.FireNode);

        slot.FlashLight = new OmniLight3D
        {
            LightColor = new Color(1.0f, 0.54f, 0.16f),
            OmniRange = 54.0f,
            LightEnergy = 0.0f,
            ShadowEnabled = false,
        };
        slot.FlashLight.Position = new Vector3(0.0f, 5.0f, 0.0f);
        slot.Root.AddChild(slot.FlashLight);

        slot.Plumes = new PlumeParticle[MaxPlumesPerEffect];
        slot.PlumesMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxPlumesPerEffect,
            VisibleInstanceCount = 0,
            Mesh = _plumeQuad,
        };
        slot.PlumesNode = new MultiMeshInstance3D
        {
            Multimesh = slot.PlumesMm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = new Aabb(
                new Vector3(-90.0f, -20.0f, -90.0f),
                new Vector3(180.0f, 200.0f, 180.0f)),
            Visible = false,
        };
        slot.Root.AddChild(slot.PlumesNode);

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
        slot.Root.AddChild(slot.Embers);
    }

    private void SpawnDetonationBurst(Effect slot, float blastScale)
    {
        // 1. Immediate fireball-to-soot core (kind = 2): 28 dense overlapping lobes.
        for (int i = 0; i < 28; i++)
        {
            float theta = NextFloat() * Mathf.Tau;
            float elev = 0.15f + NextFloat() * 1.15f;
            float cosE = MathF.Cos(elev);
            Vector3 dir = new(MathF.Cos(theta) * cosE, MathF.Sin(elev), MathF.Sin(theta) * cosE);
            float r = (0.3f + NextFloat() * 2.1f) * blastScale;
            Vector3 pos = new(MathF.Cos(theta) * r, (0.9f + NextFloat() * 2.4f) * blastScale, MathF.Sin(theta) * r);
            float speed = (5.0f + NextFloat() * 8.5f) * blastScale;
            SpawnPlumeParticle(
                slot,
                pos,
                dir * speed + new Vector3(0.0f, 2.5f * blastScale, 0.0f),
                lifetime: 0.75f + NextFloat() * 0.65f,
                startScale: (3.6f + NextFloat() * 1.8f) * blastScale,
                endScale: (8.5f + NextFloat() * 4.5f) * blastScale,
                drag: 2.0f,
                buoyancy: 1.8f,
                curlFreq: 0.9f + NextFloat() * 0.7f,
                curlAmp: (0.6f + NextFloat() * 0.8f) * blastScale,
                kind: 2.0f,
                opacity: 0.88f + NextFloat() * 0.10f);
        }

        // 2. Outward earth dust & debris skirt (kind = 1): 96 clouds decelerating near ground.
        for (int i = 0; i < 96; i++)
        {
            float theta = NextFloat() * Mathf.Tau;
            // Mix low outward ground skirt (0.10..0.52 rad) with steeper central ejecta (0.45..1.15 rad).
            float elev = i < 56
                ? 0.10f + NextFloat() * 0.42f
                : 0.45f + NextFloat() * 0.70f;
            float cosE = MathF.Cos(elev);
            Vector3 dir = new(MathF.Cos(theta) * cosE, MathF.Sin(elev), MathF.Sin(theta) * cosE);
            float r = (0.4f + NextFloat() * 3.0f) * blastScale;
            Vector3 pos = new(MathF.Cos(theta) * r, (0.35f + NextFloat() * 0.95f) * blastScale, MathF.Sin(theta) * r);
            float speed = (7.5f + NextFloat() * 13.0f) * blastScale;
            SpawnPlumeParticle(
                slot,
                pos,
                dir * speed,
                lifetime: 2.8f + NextFloat() * 2.0f,
                startScale: (2.8f + NextFloat() * 1.8f) * blastScale,
                endScale: (8.5f + NextFloat() * 5.0f) * blastScale,
                drag: 1.45f,
                buoyancy: -4.0f,
                curlFreq: 0.6f + NextFloat() * 0.6f,
                curlAmp: (0.5f + NextFloat() * 0.9f) * blastScale,
                kind: 1.0f,
                opacity: 0.68f + NextFloat() * 0.20f);
        }

        // 3. Initial rising mushroom/cauliflower cap (kind = 0): 56 dense overlapping soot lobes.
        for (int i = 0; i < 56; i++)
        {
            float theta = NextFloat() * Mathf.Tau;
            float r = (0.3f + NextFloat() * 2.6f) * blastScale;
            Vector3 pos = new(MathF.Cos(theta) * r, (1.4f + NextFloat() * 2.8f) * blastScale, MathF.Sin(theta) * r);
            float lat = (1.4f + NextFloat() * 3.1f) * blastScale;
            float up = (7.4f + NextFloat() * 4.8f) * blastScale;
            SpawnPlumeParticle(
                slot,
                pos,
                new Vector3(MathF.Cos(theta) * lat, up, MathF.Sin(theta) * lat),
                lifetime: 10.0f + NextFloat() * 3.8f,
                startScale: (4.8f + NextFloat() * 2.2f) * blastScale,
                endScale: (14.5f + NextFloat() * 6.0f) * blastScale,
                drag: 0.64f,
                buoyancy: 1.32f,
                curlFreq: 0.72f + NextFloat() * 0.70f,
                curlAmp: (1.1f + NextFloat() * 1.4f) * blastScale,
                kind: 0.0f,
                opacity: 0.80f + NextFloat() * 0.14f);
        }
    }

    private void EmitColumnSmoke(Effect slot, float elapsed, float dt)
    {
        float emitFrac = Mathf.Clamp(elapsed / SmokeEmitSeconds, 0.0f, 1.0f);
        float rate = Mathf.Lerp(46.0f, 18.0f, emitFrac);
        slot.EmitAccum += dt * rate;
        float blastScale = slot.BlastScale;

        while (slot.EmitAccum >= 1.0f)
        {
            slot.EmitAccum -= 1.0f;
            float theta = NextFloat() * Mathf.Tau;
            float r = (0.3f + NextFloat() * 2.3f) * blastScale;
            Vector3 pos = new(
                MathF.Cos(theta) * r,
                (0.8f + NextFloat() * 1.8f) * blastScale,
                MathF.Sin(theta) * r);
            float up = Mathf.Lerp(8.4f, 4.4f, emitFrac) * (0.80f + NextFloat() * 0.40f) * blastScale;
            float lat = (0.8f + NextFloat() * 1.8f) * blastScale;
            float life = Mathf.Lerp(11.5f, 8.6f, emitFrac) * (0.88f + NextFloat() * 0.24f);
            float s0 = (4.4f + NextFloat() * 2.2f) * blastScale;
            float s1 = Mathf.Lerp(15.5f, 11.2f, emitFrac) * (0.85f + NextFloat() * 0.30f) * blastScale;
            float op = Mathf.Lerp(0.88f, 0.48f, emitFrac * emitFrac) * (0.88f + NextFloat() * 0.12f);

            SpawnPlumeParticle(
                slot,
                pos,
                new Vector3(MathF.Cos(theta) * lat, up, MathF.Sin(theta) * lat),
                lifetime: life,
                startScale: s0,
                endScale: s1,
                drag: 0.56f,
                buoyancy: 1.18f,
                curlFreq: 0.78f + NextFloat() * 0.82f,
                curlAmp: (1.00f + NextFloat() * 1.35f) * blastScale,
                kind: 0.0f,
                opacity: op);
        }
    }

    private void SpawnPlumeParticle(
        Effect slot,
        Vector3 pos,
        Vector3 vel,
        float lifetime,
        float startScale,
        float endScale,
        float drag,
        float buoyancy,
        float curlFreq,
        float curlAmp,
        float kind,
        float opacity)
    {
        int idx = slot.PlumeCursor;
        slot.PlumeCursor = (slot.PlumeCursor + 1) % MaxPlumesPerEffect;
        slot.Plumes[idx] = new PlumeParticle
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Lifetime = lifetime,
            StartScale = startScale,
            EndScale = endScale,
            Drag = drag,
            Buoyancy = buoyancy,
            CurlFreq = curlFreq,
            CurlPhase = NextFloat() * Mathf.Tau,
            CurlAmp = curlAmp,
            Kind = kind,
            Seed = NextFloat(),
            Opacity = opacity,
        };
    }

    private static int UpdatePlumes(Effect slot, float dt, float sunElev)
    {
        int visible = 0;
        PlumeParticle[] plumes = slot.Plumes;
        float effectAge = (float)slot.Age;
        for (int i = 0; i < plumes.Length; i++)
        {
            if (!plumes[i].Active)
            {
                continue;
            }

            plumes[i].Age += dt;
            if (plumes[i].Age >= plumes[i].Lifetime)
            {
                plumes[i].Active = false;
                continue;
            }

            if (dt > 0.0f)
            {
                float damp = MathF.Exp(-plumes[i].Drag * dt);
                plumes[i].Vel *= damp;
                plumes[i].Vel.Y += plumes[i].Buoyancy * dt;

                // 2-octave turbulent eddy advection breaks up linear stacked-puff alignment.
                float curlWeight = MathF.Min(1.0f, plumes[i].Age * 0.75f) * plumes[i].CurlAmp;
                float swirl1 = plumes[i].Age * plumes[i].CurlFreq + plumes[i].CurlPhase;
                float swirl2 = plumes[i].Age * (plumes[i].CurlFreq * 2.13f) - plumes[i].Seed * Mathf.Tau;
                float wind = plumes[i].Kind < 0.5f ? 0.55f * MathF.Min(plumes[i].Age * 0.25f, 1.0f) : 0.12f;

                float curlX = MathF.Cos(swirl1) * curlWeight + MathF.Sin(swirl2) * (curlWeight * 0.42f);
                float curlZ = MathF.Sin(swirl1) * curlWeight + MathF.Cos(swirl2) * (curlWeight * 0.42f);

                plumes[i].Pos.X += (plumes[i].Vel.X + curlX + wind) * dt;
                plumes[i].Pos.Y += plumes[i].Vel.Y * dt;
                plumes[i].Pos.Z += (plumes[i].Vel.Z + curlZ + wind * 0.4f) * dt;

                // Keep dust skirt rolling outward above the ground plane rather than sinking under terrain.
                if (plumes[i].Kind > 0.5f && plumes[i].Kind < 1.5f && plumes[i].Pos.Y < 0.35f)
                {
                    plumes[i].Pos.Y = 0.35f;
                    if (plumes[i].Vel.Y < 0.0f)
                    {
                        plumes[i].Vel.Y = -plumes[i].Vel.Y * 0.15f;
                    }
                }
            }

            float normAge = plumes[i].Age / plumes[i].Lifetime;
            float scale = Mathf.Lerp(plumes[i].StartScale, plumes[i].EndScale, MathF.Pow(normAge, 0.55f));
            float underGlow = plumes[i].Kind < 0.5f
                ? Math.Clamp(
                    TurbulentFireFxModel.ComputeDetonationSmokeUnderGlow(sunElev, effectAge, normAge)
                    / TurbulentFireFxModel.MaxUnderGlow, 0.0f, 1.0f)
                : 0.0f;
            slot.PlumesMm.SetInstanceTransform(
                visible,
                new Transform3D(Basis.FromScale(Vector3.One * scale), plumes[i].Pos));
            slot.PlumesMm.SetInstanceColor(
                visible,
                new Color(underGlow, 1.0f, 1.0f, 1.0f));
            slot.PlumesMm.SetInstanceCustomData(
                visible,
                new Color(normAge, plumes[i].Kind, plumes[i].Seed, plumes[i].Opacity));
            visible++;
        }

        slot.PlumesMm.VisibleInstanceCount = visible;
        slot.PlumesNode.Visible = visible > 0;
        return visible;
    }

    private float NextFloat()
    {
        uint x = _rng;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        _rng = x;
        return (x & 0x00FFFFFFu) * (1.0f / 16777216.0f);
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