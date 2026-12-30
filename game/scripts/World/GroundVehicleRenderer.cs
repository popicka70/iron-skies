using System;
using Godot;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.Game.World;

/// <summary>
/// Procedural + authored-GLB 3-LOD MultiMeshInstance3D pool renderer for road vehicles and
/// burnt wrecks anchored to <see cref="RenderOrigin"/> (Spec 0063, ADR-0033, ADR-0015).
/// Supports curved-Earth (<c>--globe</c>) tangent frames and keeps authored GLB silhouettes
/// across all damage stages up to <see cref="Lod1DistanceM"/>.
/// </summary>
public sealed partial class GroundVehicleRenderer : Node3D
{
    public const int MaxInstancesPerPool = 512;
    public const double Lod0DistanceM = 350.0;
    public const double Lod1DistanceM = 2400.0;
    public const double Lod2MaxDistanceM = 6500.0;
    public const double DustMaxDistanceM = 4500.0;

    private static readonly Aabb SharedBounds = new(
        new Vector3(-80000.0f, -4000.0f, -80000.0f),
        new Vector3(160000.0f, 8000.0f, 160000.0f));

    private static readonly StringName ParamBaseColor = new("base_color");
    private static readonly StringName ParamBaseRoughness = new("base_roughness");
    private static readonly StringName ParamBaseMetallic = new("base_metallic");
    private static readonly StringName ParamHasAlbedoTex = new("has_albedo_tex");
    private static readonly StringName ParamHdrEmissionScale = new("hdr_emission_scale");
    private static readonly StringName ParamReduceFlashes = new("reduce_flashes");
    private static readonly StringName ParamWeatherWetness = new("weather_wetness");
    private static readonly StringName ParamBlastPosRad = new("blast_light_pos_rad");
    private static readonly StringName ParamBlastColEnergy = new("blast_light_col_energy");

    internal GlobeRender? Globe { get; set; }
    public EntityDestructionFx? DestructionFx { get; set; }

    private Shader? _vehicleDamageShader;
    private readonly Vector4[] _blastPosRad = new Vector4[4];
    private readonly Vector4[] _blastColEnergy = new Vector4[4];
    private float _hdrEmissionScale = 1.0f;
    private float _reduceFlashes;
    private float _weatherWetness;
    private readonly bool[] _prevTurretPopped = new bool[1024];
    private readonly ShaderMaterial?[] _poolMaterials = new ShaderMaterial?[4];

    private struct PoolLayer
    {
        public MultiMesh Mesh;
        public MultiMeshInstance3D Node;
        public Rid Rid;
        public float[] Buffer;
        public int Count;
        public int LastVisible;
    }

    private struct PoolSlot
    {
        public PoolLayer Lod0;
        public PoolLayer Lod1;
        public PoolLayer Lod2;
    }

    private struct SmokePuff
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public float Age;
        public float Life;
        public float StartScale;
        public float EndScale;
        public Color Tint;
    }

    private const int BurningSmokeSlots = 128;
    private const int DustSmokeSlots = 256;
    private const int MaxSmokePuffs = BurningSmokeSlots + DustSmokeSlots;
    private readonly SmokePuff[] _smokePuffs = new SmokePuff[MaxSmokePuffs];
    private int _smokeCursor;
    private int _dustCursor;
    private float _smokeEmitAccum;
    private float _dustEmitAccum;
    private int _dustEmissionPhase;
    private MultiMesh? _smokeMm;
    private MultiMeshInstance3D? _smokeNode;
    private Rid _smokeMmRid;
    private readonly float[] _smokeBuffer = new float[MaxSmokePuffs * MultiMeshBulkUpload.StrideTransformColor];
    private int _smokeLastVisible;

    private struct GlobeFrameCacheEntry
    {
        public long Epoch;
        public double East;
        public double North;
        public double Alt;
        public Vector3 Pos;
        public Vector3 EastAxis;
        public Vector3 NorthAxis;
        public Vector3 UpAxis;
    }

    private GlobeFrameCacheEntry[] _globeFrameCache = Array.Empty<GlobeFrameCacheEntry>();

    // 0 = SoftTruck/Car, 1 = HalfTrack/ArmoredCar, 2 = Tank/SPAA, 3 = BurntWreck
    private readonly PoolSlot[] _pools = new PoolSlot[4];
    private bool _initialized;

    public void Initialize()
    {
        if (DisplayServer.GetName() == "headless" || _initialized)
        {
            return;
        }

        TopLevel = true;
        GlobalTransform = Transform3D.Identity;

        _vehicleDamageShader = GD.Load<Shader>("res://assets/shaders/vehicle_damage.gdshader");
        // AlbedoColor stays white because COLOR multiplies base_color * vertex_color * instance_color.
        _pools[0] = CreatePool(0, "RoadSoft", BuildTruckMesh(detailed: true), BuildTruckMesh(detailed: false), BuildBoxMesh(new Vector3(6.2f, 2.5f, 2.5f)), Colors.White, 0.84f, 0.14f);
        _pools[1] = CreatePool(1, "RoadHalfTrack", BuildArmoredCarMesh(detailed: true), BuildArmoredCarMesh(detailed: false), BuildBoxMesh(new Vector3(6.4f, 2.2f, 2.4f)), Colors.White, 0.78f, 0.28f);
        _pools[2] = CreatePool(2, "RoadTank", BuildTankMesh(detailed: true), BuildTankMesh(detailed: false), BuildBoxMesh(new Vector3(6.8f, 2.8f, 3.1f)), Colors.White, 0.72f, 0.35f);
        _pools[3] = CreatePool(3, "RoadWreck", BuildTruckMesh(detailed: false), BuildBoxMesh(new Vector3(5.6f, 1.6f, 2.3f)), BuildBoxMesh(new Vector3(5.6f, 1.5f, 2.3f)), Colors.White, 0.96f, 0.12f);

        var smokeMat = new StandardMaterial3D
        {
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            VertexColorUseAsAlbedo = true,
            VertexColorIsSrgb = true,
            AlbedoTexture = TrainRenderer.BuildSoftSmokeTexture(),
            TextureFilter = BaseMaterial3D.TextureFilterEnum.Linear,
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
            BillboardKeepScale = true,
            NoDepthTest = false,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
        };
        _smokeMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            Mesh = new QuadMesh { Size = Vector2.One, Material = smokeMat },
            InstanceCount = MaxSmokePuffs,
            VisibleInstanceCount = 0,
        };
        _smokeMmRid = _smokeMm.GetRid();
        _smokeNode = new MultiMeshInstance3D
        {
            Name = "RoadVehicleSmokePuffs",
            Multimesh = _smokeMm,
            CustomAabb = SharedBounds,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = false,
        };
        AddChild(_smokeNode);
        _initialized = true;
    }

    public void SetBlastLights(Vector4[] posRad, Vector4[] colEnergy)
    {
        int n = Math.Min(4, Math.Min(posRad?.Length ?? 0, colEnergy?.Length ?? 0));
        for (int i = 0; i < 4; i++)
        {
            _blastPosRad[i] = i < n ? posRad![i] : Vector4.Zero;
            _blastColEnergy[i] = i < n ? colEnergy![i] : Vector4.Zero;
        }

        ApplySharedUniformsToAllMaterials();
    }

    public void SetAtmosphere(float hdrEmissionScale, float reduceFlashes = 0.0f, float weatherWetness = 0.0f)
    {
        _hdrEmissionScale = Math.Clamp(hdrEmissionScale, 0.25f, 6.0f);
        _reduceFlashes = Math.Clamp(reduceFlashes, 0.0f, 1.0f);
        _weatherWetness = Math.Clamp(weatherWetness, 0.0f, 1.0f);
        ApplySharedUniformsToAllMaterials();
    }

    public void Sync(
        GroundVehicleSim sim,
        GroundVehicleCatalog catalog,
        RenderOrigin origin,
        double cameraEastM,
        double cameraNorthM,
        float dt = 0.05f,
        double subTickFraction = 0.0)
    {
        if (!_initialized)
        {
            return;
        }

        for (int p = 0; p < _pools.Length; p++)
        {
            _pools[p].Lod0.Count = 0;
            _pools[p].Lod1.Count = 0;
            _pools[p].Lod2.Count = 0;
        }

        for (int m = 0; m < _activeModelBatches.Count; m++)
        {
            _activeModelBatches[m].Count = 0;
        }

        GlobeRender? globe = Globe ?? origin.Globe;
        GlobeGeodesy.Frame? globeAnchor = globe is { } g ? g.UnitAt(origin.East, origin.North).Basis : null;

        float stepDt = Math.Clamp(dt, 0.001f, 0.1f);
        _smokeEmitAccum += stepDt;
        bool emitSmoke = _smokeEmitAccum >= 0.24f;
        if (emitSmoke) _smokeEmitAccum = 0.0f;

        _dustEmitAccum += stepDt;
        bool emitDust = _dustEmitAccum >= 0.28f;
        if (emitDust)
        {
            _dustEmitAccum = 0.0f;
            _dustEmissionPhase++;
        }

        ReadOnlySpan<GroundVehicleInstance> vehicles = sim.Vehicles;
        if (globe is not null && _globeFrameCache.Length < vehicles.Length)
        {
            _globeFrameCache = new GlobeFrameCacheEntry[vehicles.Length];
            for (int c = 0; c < _globeFrameCache.Length; c++)
            {
                _globeFrameCache[c].Epoch = -1;
            }
        }
        long originEpoch = origin.Epoch;
        int dustEmittedThisTick = 0;
        for (int i = 0; i < vehicles.Length; i++)
        {
            ref readonly GroundVehicleInstance v = ref vehicles[i];
            if (!v.Active) continue;

            VehicleArchetype arch = catalog.GetAt(v.ArchetypeIndex);
            int poolIdx = v.Damage.Stage == VehicleDamageStage.Wrecked
                ? 3
                : arch.Category switch
                {
                    VehicleCategory.LightTank or VehicleCategory.MediumTank or VehicleCategory.HeavyTank or VehicleCategory.Spaa => 2,
                    VehicleCategory.HalfTrack or VehicleCategory.ArmoredCar or VehicleCategory.PrimeMover => 1,
                    _ => 0,
                };

            sim.GetInterpolatedPose(
                i,
                subTickFraction,
                out IronSkies.FlightModel.Math.Vec3 worldPos,
                out double yawRad,
                out double pitchRad,
                out double rollRad);

            // Ensure immediate single-frame tumble response before the next 30 Hz sub-step commits.
            if (v.Tumble.Active && !v.HasStepped)
            {
                worldPos = new IronSkies.FlightModel.Math.Vec3(worldPos.X, worldPos.Y, worldPos.Z + v.Tumble.HeightOffsetM);
                pitchRad += v.Tumble.PitchOffsetRad;
                rollRad += v.Tumble.RollOffsetRad;
            }

            if ((uint)i < (uint)_prevTurretPopped.Length)
            {
                if (v.TurretPopped && !_prevTurretPopped[i])
                {
                    _prevTurretPopped[i] = true;
                    if (!v.Tumble.TurretResting)
                    {
                        double groundAlt = worldPos.Z - v.Tumble.HeightOffsetM;
                        DestructionFx?.SpawnTankTurretPop(
                            worldPos.X, worldPos.Y, worldPos.Z + arch.HeightM * 0.65, groundAlt,
                            yawRad, v.Tumble.TurretVelEastMs, v.Tumble.TurretVelNorthMs, v.Tumble.TurretVelUpMs,
                            v.Tumble.TurretSpinRateRadS, v.Tumble.TurretPitchRateRadS,
                            arch.Faction == VehicleFaction.Axis, v.Seed);
                    }
                }
                else if (!v.TurretPopped)
                {
                    _prevTurretPopped[i] = false;
                }
            }

            double de = worldPos.X - cameraEastM;
            double dn = worldPos.Y - cameraNorthM;
            double dist = Math.Sqrt(de * de + dn * dn);
            if (dist > Lod2MaxDistanceM && v.Damage.Stage != VehicleDamageStage.Burning)
            {
                continue;
            }

            Vector3 pos, eastAxis, northAxis, upAxis;
            if (globe is not null)
            {
                ref GlobeFrameCacheEntry cache = ref _globeFrameCache[i];
                if (cache.Epoch == originEpoch
                    && cache.East == worldPos.X
                    && cache.North == worldPos.Y
                    && cache.Alt == worldPos.Z)
                {
                    pos = cache.Pos;
                    eastAxis = cache.EastAxis;
                    northAxis = cache.NorthAxis;
                    upAxis = cache.UpAxis;
                }
                else
                {
                    MaritimeVesselRenderer.ComputeLocalFrame(
                        globe, worldPos.X, worldPos.Y, worldPos.Z,
                        origin.East, origin.North, globeAnchor,
                        out pos, out eastAxis, out northAxis, out upAxis);
                    cache.Epoch = originEpoch;
                    cache.East = worldPos.X;
                    cache.North = worldPos.Y;
                    cache.Alt = worldPos.Z;
                    cache.Pos = pos;
                    cache.EastAxis = eastAxis;
                    cache.NorthAxis = northAxis;
                    cache.UpAxis = upAxis;
                }
            }
            else
            {
                MaritimeVesselRenderer.ComputeLocalFrame(
                    null, worldPos.X, worldPos.Y, worldPos.Z,
                    origin.East, origin.North, null,
                    out pos, out eastAxis, out northAxis, out upAxis);
            }
            Basis basis = RailDamageVisual.ComputeTangentBasis(
                eastAxis, northAxis, upAxis, (float)yawRad, (float)pitchRad, (float)rollRad);

            // Pivot rolled/overturned hulls about their center so 90°/180° flips rest flush on the road.
            if (Math.Abs(rollRad) > 0.06 || Math.Abs(pitchRad) > 0.14)
            {
                float halfH = Math.Clamp((float)(arch.HeightM * 0.5), 0.7f, 1.8f);
                float halfW = Math.Clamp((float)(arch.WidthM * 0.5), 0.8f, 1.9f);
                float absCos = MathF.Abs(MathF.Cos((float)rollRad));
                float absSin = MathF.Abs(MathF.Sin((float)rollRad));
                float contactH = halfH * absCos + halfW * absSin;
                pos += upAxis * contactH - basis * new Vector3(0.0f, halfH, 0.0f);
            }

            var xf = new Transform3D(basis, pos);
            Color damageCustom = ComputeDamageCustomData(in v, i);

            if (emitSmoke && v.Damage.Stage == VehicleDamageStage.Burning)
            {
                SpawnSmokePuff(
                    pos + upAxis * 2.3f,
                    eastAxis * 1.3f + upAxis * 4.4f + northAxis * 0.6f,
                    life: 4.8f,
                    startScale: 2.2f,
                    endScale: 10.5f,
                    new Color(0.11f, 0.10f, 0.09f, 0.50f));
                if ((_smokeCursor & 3) == 0)
                {
                    SpawnSmokePuff(
                        pos + upAxis * 1.7f,
                        eastAxis * 0.35f + upAxis * 2.2f + northAxis * 0.2f,
                        life: 1.2f,
                        startScale: 1.6f,
                        endScale: 3.6f,
                        new Color(1.0f, 0.48f, 0.12f, 0.62f));
                }
            }
            else if (emitDust
                && !v.IsParked
                && v.SpeedMs > 4.0
                && v.Damage.Stage < VehicleDamageStage.Burning
                && dist <= DustMaxDistanceM
                && dustEmittedThisTick < 24
                && ((i + _dustEmissionPhase) & 1) == 0)
            {
                float speedNorm = Math.Clamp((float)((v.SpeedMs - 4.0) / 10.0), 0.15f, 1.0f);
                Vector3 fwdAxis = basis.X;
                float rearOffset = (float)(arch.LengthM * 0.52);
                SpawnDustPuff(
                    pos - fwdAxis * rearOffset + upAxis * 0.65f,
                    upAxis * (0.85f + speedNorm * 0.65f) - fwdAxis * 0.55f,
                    life: 2.4f + speedNorm * 1.2f,
                    startScale: 1.7f + speedNorm * 0.5f,
                    endScale: 5.8f + speedNorm * 3.8f,
                    new Color(0.68f, 0.64f, 0.54f, 0.20f + speedNorm * 0.08f));
                dustEmittedThisTick++;
            }

            if (dist > Lod2MaxDistanceM)
            {
                continue;
            }

            if (dist <= Lod1DistanceM && !string.IsNullOrEmpty(arch.ModelPath))
            {
                ModelBatch? batch = GetOrCreateModelBatch(arch.ModelPath);
                if (batch is not null && batch.Count < MaxModelVehiclesPerPool)
                {
                    MultiMeshBulkUpload.WriteTransformColorCustom(
                        batch.Buffer, batch.Count, in xf, Colors.White, damageCustom);
                    batch.Count++;
                    continue;
                }
            }

            Color tint = arch.Category == VehicleCategory.CivilianCar || arch.Faction == VehicleFaction.Neutral
                ? new Color(0.46f, 0.48f, 0.52f)
                : arch.Faction == VehicleFaction.Allies
                    ? new Color(0.50f, 0.54f, 0.36f)
                    : new Color(0.66f, 0.61f, 0.48f);

            ref PoolSlot pool = ref _pools[poolIdx];
            if (dist <= Lod0DistanceM && pool.Lod0.Count < MaxInstancesPerPool)
            {
                MultiMeshBulkUpload.WriteTransformColorCustom(
                    pool.Lod0.Buffer, pool.Lod0.Count++, in xf, tint, damageCustom);
            }
            else if (dist <= Lod1DistanceM && pool.Lod1.Count < MaxInstancesPerPool)
            {
                MultiMeshBulkUpload.WriteTransformColorCustom(
                    pool.Lod1.Buffer, pool.Lod1.Count++, in xf, tint, damageCustom);
            }
            else if (pool.Lod2.Count < MaxInstancesPerPool)
            {
                MultiMeshBulkUpload.WriteTransformColorCustom(
                    pool.Lod2.Buffer, pool.Lod2.Count++, in xf, tint, damageCustom);
            }
        }

        for (int p = 0; p < _pools.Length; p++)
        {
            ref PoolSlot pool = ref _pools[p];
            MultiMeshBulkUpload.Commit(pool.Lod0.Rid, pool.Lod0.Node, pool.Lod0.Buffer, pool.Lod0.Count, ref pool.Lod0.LastVisible);
            MultiMeshBulkUpload.Commit(pool.Lod1.Rid, pool.Lod1.Node, pool.Lod1.Buffer, pool.Lod1.Count, ref pool.Lod1.LastVisible);
            MultiMeshBulkUpload.Commit(pool.Lod2.Rid, pool.Lod2.Node, pool.Lod2.Buffer, pool.Lod2.Count, ref pool.Lod2.LastVisible);
        }

        for (int m = 0; m < _activeModelBatches.Count; m++)
        {
            ModelBatch batch = _activeModelBatches[m];
            MultiMeshBulkUpload.Commit(batch.Rid, batch.Node, batch.Buffer, batch.Count, ref batch.LastVisible);
        }

        UpdateSmokePuffs(stepDt);
    }

    private void SpawnSmokePuff(Vector3 pos, Vector3 vel, float life, float startScale, float endScale, Color tint)
    {
        _smokePuffs[_smokeCursor] = new SmokePuff
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Life = life,
            StartScale = startScale,
            EndScale = endScale,
            Tint = tint,
        };
        _smokeCursor = (_smokeCursor + 1) % BurningSmokeSlots;
    }

    private void SpawnDustPuff(Vector3 pos, Vector3 vel, float life, float startScale, float endScale, Color tint)
    {
        _smokePuffs[BurningSmokeSlots + _dustCursor] = new SmokePuff
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Life = life,
            StartScale = startScale,
            EndScale = endScale,
            Tint = tint,
        };
        _dustCursor = (_dustCursor + 1) % DustSmokeSlots;
    }

    private void UpdateSmokePuffs(float dt)
    {
        if (_smokeMm is null) return;
        int visible = 0;
        for (int i = 0; i < MaxSmokePuffs; i++)
        {
            ref SmokePuff p = ref _smokePuffs[i];
            if (!p.Active) continue;
            p.Age += dt;
            if (p.Age >= p.Life)
            {
                p.Active = false;
                continue;
            }
            p.Pos += p.Vel * dt;
            float u = p.Age / p.Life;
            float s = Mathf.Lerp(p.StartScale, p.EndScale, u);
            float fadeIn = Mathf.Clamp(u * 6.0f, 0.0f, 1.0f);
            float alpha = p.Tint.A * fadeIn * (1.0f - u * u);
            var xf = new Transform3D(Basis.Identity.Scaled(new Vector3(s, s, s)), p.Pos);
            MultiMeshBulkUpload.WriteTransformColor(
                _smokeBuffer, visible, in xf, new Color(p.Tint.R, p.Tint.G, p.Tint.B, alpha));
            visible++;
        }
        MultiMeshBulkUpload.Commit(_smokeMmRid, _smokeNode, _smokeBuffer, visible, ref _smokeLastVisible);
    }

    private static Color ComputeDamageCustomData(in GroundVehicleInstance v, int index)
    {
        return v.Damage.Stage switch
        {
            VehicleDamageStage.Burning => new Color(
                0.88f,
                0.92f,
                0.70f + 0.22f * MathF.Sin((float)v.Tumble.AgeSeconds * 4.5f + index * 1.7f),
                v.Tumble.Active ? 0.72f : 0.52f),
            VehicleDamageStage.Wrecked => new Color(
                1.0f,
                0.96f,
                Math.Clamp(0.28f - (float)(v.Tumble.AgeSeconds * 0.02), 0.0f, 0.28f),
                v.Tumble.Active ? 0.88f : 0.70f),
            VehicleDamageStage.Immobilized => new Color(0.42f, 0.36f, 0.0f, v.Tumble.Active ? 0.35f : 0.18f),
            _ => v.Tumble.Active ? new Color(0.25f, 0.22f, 0.0f, 0.25f) : new Color(0.0f, 0.0f, 0.0f, 0.0f),
        };
    }

    private ShaderMaterial CreateVehicleDamageMaterial(Color baseColor, float roughness, float metallic)
    {
        _vehicleDamageShader ??= GD.Load<Shader>("res://assets/shaders/vehicle_damage.gdshader");
        var mat = new ShaderMaterial { Shader = _vehicleDamageShader };
        mat.SetShaderParameter(ParamBaseColor, baseColor);
        mat.SetShaderParameter(ParamBaseRoughness, Math.Clamp(roughness, 0.08f, 0.98f));
        mat.SetShaderParameter(ParamBaseMetallic, Math.Clamp(metallic, 0.0f, 0.95f));
        mat.SetShaderParameter(ParamHasAlbedoTex, false);
        ApplySharedUniformsToMaterial(mat);
        return mat;
    }

    private void ApplySharedUniformsToAllMaterials()
    {
        for (int i = 0; i < _poolMaterials.Length; i++)
        {
            ApplySharedUniformsToMaterial(_poolMaterials[i]);
        }

        for (int m = 0; m < _activeModelBatches.Count; m++)
        {
            ApplySharedUniformsToMaterial(_activeModelBatches[m].Material);
        }
    }

    private void ApplySharedUniformsToMaterial(ShaderMaterial? mat)
    {
        if (mat is null) return;
        mat.SetShaderParameter(ParamHdrEmissionScale, _hdrEmissionScale);
        mat.SetShaderParameter(ParamReduceFlashes, _reduceFlashes);
        mat.SetShaderParameter(ParamWeatherWetness, _weatherWetness);
        mat.SetShaderParameter(ParamBlastPosRad, _blastPosRad);
        mat.SetShaderParameter(ParamBlastColEnergy, _blastColEnergy);
    }

    private PoolSlot CreatePool(int poolIndex, string name, Mesh lod0, Mesh lod1, Mesh lod2, Color baseColor, float roughness, float metallic)
    {
        ShaderMaterial mat = CreateVehicleDamageMaterial(baseColor, roughness, metallic);
        _poolMaterials[poolIndex] = mat;
        return new PoolSlot
        {
            Lod0 = AddMultiMesh(name + "_L0", lod0, mat, true),
            Lod1 = AddMultiMesh(name + "_L1", lod1, mat, false),
            Lod2 = AddMultiMesh(name + "_L2", lod2, mat, false),
        };
    }

    private PoolLayer AddMultiMesh(string name, Mesh mesh, Material mat, bool shadows)
    {
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            Mesh = mesh,
            InstanceCount = MaxInstancesPerPool,
            VisibleInstanceCount = 0,
        };
        var node = new MultiMeshInstance3D
        {
            Name = name,
            Multimesh = mm,
            MaterialOverride = mat,
            CustomAabb = SharedBounds,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = shadows ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = false,
        };
        AddChild(node);
        return new PoolLayer
        {
            Mesh = mm,
            Node = node,
            Rid = mm.GetRid(),
            Buffer = new float[MaxInstancesPerPool * MultiMeshBulkUpload.StrideTransformColorCustom],
        };
    }

    private static ArrayMesh BuildBoxMesh(Vector3 size)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0.0f, size.Y * 0.5f, 0.0f), size);
        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildTruckMesh(bool detailed)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(-0.7f, 1.55f, 0.0f), new Vector3(4.0f, 1.75f, 2.2f));
        AddBox(st, new Vector3(1.85f, 1.25f, 0.0f), new Vector3(1.5f, 1.4f, 1.9f));
        if (detailed)
        {
            AddBox(st, new Vector3(1.9f, 0.45f, 0.95f), new Vector3(0.9f, 0.9f, 0.35f));
            AddBox(st, new Vector3(1.9f, 0.45f, -0.95f), new Vector3(0.9f, 0.9f, 0.35f));
            AddBox(st, new Vector3(-1.5f, 0.45f, 0.95f), new Vector3(0.9f, 0.9f, 0.35f));
            AddBox(st, new Vector3(-1.5f, 0.45f, -0.95f), new Vector3(0.9f, 0.9f, 0.35f));
        }

        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildArmoredCarMesh(bool detailed)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0.0f, 0.95f, 0.0f), new Vector3(5.8f, 1.1f, 2.15f));
        AddBox(st, new Vector3(0.2f, 1.85f, 0.0f), new Vector3(1.8f, 0.8f, 1.55f));
        if (detailed)
        {
            AddBox(st, new Vector3(1.7f, 1.9f, 0.0f), new Vector3(1.6f, 0.14f, 0.14f));
        }

        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildTankMesh(bool detailed)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0.0f, 0.9f, 0.0f), new Vector3(6.1f, 1.25f, 2.85f));
        AddBox(st, new Vector3(0.15f, 2.0f, 0.0f), new Vector3(2.3f, 0.95f, 2.1f));
        AddBox(st, new Vector3(2.4f, 2.05f, 0.0f), new Vector3(2.6f, 0.18f, 0.18f));
        if (detailed)
        {
            AddBox(st, new Vector3(0.0f, 0.5f, 1.35f), new Vector3(5.8f, 0.95f, 0.55f));
            AddBox(st, new Vector3(0.0f, 0.5f, -1.35f), new Vector3(5.8f, 0.95f, 0.55f));
        }

        st.GenerateNormals();
        return st.Commit();
    }

    private static void AddBox(SurfaceTool st, Vector3 center, Vector3 size)
    {
        Vector3 h = size * 0.5f;
        Vector3[] c =
        {
            center + new Vector3(-h.X, -h.Y, -h.Z),
            center + new Vector3( h.X, -h.Y, -h.Z),
            center + new Vector3( h.X,  h.Y, -h.Z),
            center + new Vector3(-h.X,  h.Y, -h.Z),
            center + new Vector3(-h.X, -h.Y,  h.Z),
            center + new Vector3( h.X, -h.Y,  h.Z),
            center + new Vector3( h.X,  h.Y,  h.Z),
            center + new Vector3(-h.X,  h.Y,  h.Z),
        };
        int[] faces =
        {
            0,1,2, 0,2,3,  5,4,7, 5,7,6,
            4,0,3, 4,3,7,  1,5,6, 1,6,2,
            3,2,6, 3,6,7,  4,5,1, 4,1,0,
        };
        for (int i = 0; i < faces.Length; i++)
        {
            st.AddVertex(c[faces[i]]);
        }
    }
}
