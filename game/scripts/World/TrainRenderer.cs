using System;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.Game.World;

/// <summary>
/// Procedural + authored-GLB MultiMeshInstance3D renderer for articulated railway consists
/// anchored to <see cref="RenderOrigin"/> (Spec 0063, ADR-0032, ADR-0033, ADR-0015).
/// Supports curved-Earth (<c>--globe</c>) tangent frames, hides cars inside tunnels,
/// renders burnt/derailed variants, and emits moving coal-steam plumes and idling wisps.
/// </summary>
public sealed partial class TrainRenderer : Node3D
{
    public const int MaxCarsPerPool = 512;
    public const double Lod0DistanceM = 450.0;
    public const double Lod1DistanceM = 1600.0;
    public const double Lod1MaxDistM = 2000.0;
    private const double SmokeEmissionMaxDistM = 6000.0;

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
    private readonly ShaderMaterial?[] _poolMaterials = new ShaderMaterial?[6];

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

    // 0=Locomotive, 1=Boxcar/Coach, 2=TankCar, 3=Flatbed/Flak, 4=Armored, 5=Wreck/Derailed
    private readonly PoolSlot[] _pools = new PoolSlot[6];
    private readonly BoilerRuptureEvent[] _boilerScratch = new BoilerRuptureEvent[TrainConsistSim.MaxEvents];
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

    private const int MaxSmokePuffs = 1536;
    private readonly SmokePuff[] _smokePuffs = new SmokePuff[MaxSmokePuffs];
    private int _smokeCursor;
    private float _smokeEmitAccum;
    private int _smokePulseCount;
    private MultiMesh? _smokeMm;
    private MultiMeshInstance3D? _smokeNode;
    private Rid _smokeMmRid;
    private readonly float[] _smokeBuffer = new float[MaxSmokePuffs * MultiMeshBulkUpload.StrideTransformColor];
    private int _smokeLastVisible;
    private bool _initialized;

    public Action<Vector3, Vector3, float>? OnSteamPlume { get; set; }
    public Action<Vector3, float>? OnCoalSmoke { get; set; }

    public void Initialize()
    {
        if (DisplayServer.GetName() == "headless" || _initialized)
        {
            return;
        }

        TopLevel = true;
        GlobalTransform = Transform3D.Identity;

        _vehicleDamageShader = GD.Load<Shader>("res://assets/shaders/vehicle_damage.gdshader");
        _pools[0] = CreatePool(0, "TrainLoco", BuildLocomotiveMesh(true), BuildLocomotiveMesh(false), BuildBoxMesh(new Vector3(13.5f, 4.2f, 3.0f)), new Color(0.16f, 0.16f, 0.17f), 0.62f, 0.45f);
        _pools[1] = CreatePool(1, "TrainBoxcar", BuildBoxMesh(new Vector3(10.0f, 3.7f, 2.8f)), BuildBoxMesh(new Vector3(10.0f, 3.6f, 2.8f)), BuildBoxMesh(new Vector3(10.0f, 3.5f, 2.8f)), new Color(0.38f, 0.25f, 0.19f), 0.88f, 0.0f);
        _pools[2] = CreatePool(2, "TrainTank", BuildTankCarMesh(true), BuildTankCarMesh(false), BuildBoxMesh(new Vector3(10.5f, 3.6f, 2.8f)), new Color(0.24f, 0.25f, 0.26f), 0.55f, 0.55f);
        _pools[3] = CreatePool(3, "TrainFlatbed", BuildFlatbedMesh(), BuildFlatbedMesh(), BuildBoxMesh(new Vector3(10.8f, 1.4f, 2.9f)), new Color(0.33f, 0.30f, 0.26f), 0.85f, 0.25f);
        _pools[4] = CreatePool(4, "TrainArmored", BuildArmoredCarMesh(), BuildBoxMesh(new Vector3(11.4f, 3.8f, 3.0f)), BuildBoxMesh(new Vector3(11.4f, 3.8f, 3.0f)), new Color(0.36f, 0.38f, 0.36f), 0.68f, 0.40f);
        _pools[5] = CreatePool(5, "TrainWreck", BuildBoxMesh(new Vector3(9.6f, 3.1f, 2.75f)), BuildBoxMesh(new Vector3(9.6f, 3.0f, 2.75f)), BuildBoxMesh(new Vector3(9.6f, 2.8f, 2.75f)), new Color(0.11f, 0.10f, 0.09f), 0.96f, 0.15f);

        var smokeMat = new StandardMaterial3D
        {
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            VertexColorUseAsAlbedo = true,
            VertexColorIsSrgb = true,
            AlbedoTexture = BuildSoftSmokeTexture(),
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
            Name = "TrainSmokePuffs",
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
        TrainConsistSim sim,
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

        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(origin.East, origin.North).Basis : null;

        sim.DrainBoilerRuptureEvents(_boilerScratch, out int boilerCount);
        for (int b = 0; b < boilerCount; b++)
        {
            BoilerRuptureEvent ev = _boilerScratch[b];
            MaritimeVesselRenderer.ComputeLocalFrame(
                Globe, ev.Position.X, ev.Position.Y, ev.Position.Z + RailDamageVisual.RailheadHeightM + 2.6,
                origin.East, origin.North, globeAnchor,
                out Vector3 wp, out Vector3 evEast, out Vector3 evNorth, out Vector3 evUp);
            Vector3 fwd = (evEast * (float)ev.ForwardDir.X + evNorth * (float)ev.ForwardDir.Y).Normalized();
            Vector3 side = fwd.Cross(evUp).Normalized();
            for (int k = 0; k < 14; k++)
            {
                Vector3 puffVel = fwd * ((k - 7) * 0.7f) + evUp * (5.5f + k * 0.65f) + side * ((k % 3 - 1) * 0.9f);
                SpawnSmokePuff(
                    wp + fwd * (k * 0.45f),
                    puffVel,
                    life: 4.2f,
                    startScale: 3.2f,
                    endScale: 13.5f,
                    new Color(0.92f, 0.93f, 0.96f, 0.58f));
            }
            OnSteamPlume?.Invoke(wp, fwd, (float)ev.SteamPressureRatio);
        }

        const float EmitInterval = 0.05f;
        float stepDt = Math.Clamp(dt, 0.001f, 0.1f);
        _smokeEmitAccum += stepDt;
        bool emitSmoke = _smokeEmitAccum >= EmitInterval;
        float emitDt = 0.0f;
        if (emitSmoke)
        {
            emitDt = _smokeEmitAccum;
            _smokeEmitAccum = 0.0f;
            _smokePulseCount++;
        }

        bool emitIdleWisp = emitSmoke && (_smokePulseCount % 4 == 0);
        bool emitValveHiss = emitSmoke && (_smokePulseCount % 8 == 0);

        for (int c = 0; c < sim.Count; c++)
        {
            TrainConsist consist = sim.GetConsist(c);
            // In --globe mode, compute one local-tangent anchor frame per consist instead of calling
            // Globe.SurfaceAt per railcar (curvature error over a 150 m consist on a 6,371 km Earth is < 0.0005 m).
            bool hasConsistGlobeFrame = false;
            double refE = 0.0, refN = 0.0, refZ = 0.0;
            Vector3 refPos = default, refEast = Vector3.Right, refNorth = Vector3.Forward, refUp = Vector3.Up;

            for (int i = 0; i < consist.CarCount; i++)
            {
                ref readonly RailCarInstance car = ref consist.Cars[i];
                if (car.InTunnel)
                {
                    continue;
                }

                VehicleArchetype arch = catalog.GetAt(car.ArchetypeIndex);
                int poolIdx = (car.Damage.Stage == VehicleDamageStage.Wrecked || car.Derailed)
                    ? 5
                    : arch.Category switch
                    {
                        VehicleCategory.SteamLocomotive or VehicleCategory.ArmoredLocomotive => 0,
                        VehicleCategory.FuelTankCar => 2,
                        VehicleCategory.Flatbed or VehicleCategory.FlakFlatcar => 3,
                        VehicleCategory.ArmoredGunCar => 4,
                        _ => 1,
                    };

                sim.GetInterpolatedCarPose(
                    c,
                    i,
                    subTickFraction,
                    out Vec3 interpPos,
                    out double interpYaw,
                    out double interpPitch,
                    out double interpRoll);

                double de = interpPos.X - cameraEastM;
                double dn = interpPos.Y - cameraNorthM;
                double dist = Math.Sqrt(de * de + dn * dn);

                double carAlt = interpPos.Z + RailDamageVisual.RailheadHeightM;
                Vector3 pos, eastAxis, northAxis, upAxis;
                if (Globe is not null && globeAnchor is not null)
                {
                    if (!hasConsistGlobeFrame)
                    {
                        refE = interpPos.X;
                        refN = interpPos.Y;
                        refZ = carAlt;
                        MaritimeVesselRenderer.ComputeLocalFrame(
                            Globe, refE, refN, refZ,
                            origin.East, origin.North, globeAnchor,
                            out refPos, out refEast, out refNorth, out refUp);
                        hasConsistGlobeFrame = true;
                    }
                    pos = refPos
                        + refEast * (float)(interpPos.X - refE)
                        + refNorth * (float)(interpPos.Y - refN)
                        + refUp * (float)(carAlt - refZ);
                    eastAxis = refEast;
                    northAxis = refNorth;
                    upAxis = refUp;
                }
                else
                {
                    MaritimeVesselRenderer.ComputeLocalFrame(
                        null, interpPos.X, interpPos.Y, carAlt,
                        origin.East, origin.North, null,
                        out pos, out eastAxis, out northAxis, out upAxis);
                }
                Basis basis = RailDamageVisual.ComputeTangentBasis(
                    eastAxis, northAxis, upAxis, (float)interpYaw, (float)interpPitch, (float)interpRoll);
                if (car.Derailed && Math.Abs(interpRoll) > 0.10)
                {
                    float halfH = Math.Clamp((float)(arch.HeightM * 0.5), 1.1f, 2.2f);
                    float halfW = Math.Clamp((float)(arch.WidthM * 0.5), 1.2f, 1.6f);
                    float contactH = halfH * MathF.Abs(MathF.Cos((float)interpRoll))
                        + halfW * MathF.Abs(MathF.Sin((float)interpRoll));
                    pos += upAxis * contactH - basis * new Vector3(0.0f, halfH, 0.0f);
                }
                var xf = new Transform3D(basis, pos);
                Color damageCustom = ComputeCarDamageCustomData(in car, c * 17 + i);

                if (arch.IsLocomotive && !car.Damage.BoilerRuptured && car.Damage.Stage != VehicleDamageStage.Wrecked
                    && dist <= SmokeEmissionMaxDistM)
                {
                    Vector3 locoFwd = basis.X.Normalized();
                    Vector3 locoRight = basis.Z.Normalized();
                    float stackX = (float)(arch.LengthM * 0.34);
                    float stackY = (float)(arch.HeightM + 0.15);
                    Vector3 stackPos = pos + basis * new Vector3(stackX, stackY, 0.0f);

                    if (!consist.IsParked && consist.SpeedMs >= 0.25)
                    {
                        if (emitSmoke)
                        {
                            // Gentle chuff modulation blended continuously (no binary light/dark bead jumps).
                            float chuff = 0.5f + 0.5f * MathF.Sin((float)consist.ChuffPhaseRad);
                            float emitDist = (float)consist.SpeedMs * emitDt;
                            const int SubSteps = 4;
                            for (int sub = 0; sub < SubSteps; sub++)
                            {
                                float frac = sub / (float)SubSteps;
                                float jx = (((_smokeCursor * 37 + sub * 17) % 100) * 0.01f) - 0.5f;
                                float jz = (((_smokeCursor * 53 + sub * 23) % 100) * 0.01f) - 0.5f;
                                // Exhaust exits with upward chimney blast + slight forward slipstream carry,
                                // then bends smoothly into a low trailing ribbon via drag in UpdateSmokePuffs.
                                Vector3 trailVel = locoFwd * (1.2f + jx * 0.5f)
                                    + upAxis * (3.1f + chuff * 0.65f + MathF.Abs(jz) * 0.45f)
                                    + locoRight * (0.45f + jz * 0.75f);
                                float shade = Mathf.Lerp(0.36f, 0.54f, chuff * 0.75f + MathF.Abs(jx) * 0.25f);
                                float alpha = Mathf.Lerp(0.15f, 0.11f, chuff);
                                Color plumeCol = new(shade, shade * 0.99f, shade * 0.97f, alpha);
                                SpawnSmokePuff(
                                    stackPos - locoFwd * (emitDist * frac) + trailVel * (emitDt * frac)
                                        + locoRight * (jz * 0.22f) + upAxis * (0.12f + MathF.Abs(jx) * 0.15f),
                                    trailVel,
                                    life: 4.8f + chuff * 0.6f,
                                    startScale: 1.75f + chuff * 0.25f,
                                    endScale: 8.8f + chuff * 1.4f,
                                    plumeCol);
                            }
                        }

                        OnCoalSmoke?.Invoke(stackPos, (float)Math.Clamp(consist.Throttle, 0.35, 1.0));
                    }
                    else if (consist.IsParked && emitIdleWisp)
                    {
                        float jx = ((_smokeCursor * 29) % 100) * 0.01f - 0.5f;
                        float jz = ((_smokeCursor * 43) % 100) * 0.01f - 0.5f;
                        Vector3 wispVel = upAxis * (2.2f + MathF.Abs(jz) * 0.6f)
                            + locoFwd * (jx * 0.35f)
                            + locoRight * (jz * 0.35f);
                        SpawnSmokePuff(
                            stackPos + upAxis * 0.15f,
                            wispVel,
                            life: 4.6f,
                            startScale: 0.85f,
                            endScale: 4.2f,
                            new Color(0.88f, 0.90f, 0.93f, 0.30f));

                        if (emitValveHiss)
                        {
                            Vector3 domePos = pos + basis * new Vector3((float)(arch.LengthM * 0.08), (float)(arch.HeightM + 0.05), 0.0f);
                            SpawnSmokePuff(
                                domePos,
                                upAxis * 1.7f + locoRight * (0.35f + jx * 0.3f),
                                life: 2.6f,
                                startScale: 0.55f,
                                endScale: 2.4f,
                                new Color(0.92f, 0.94f, 0.97f, 0.26f));
                        }
                    }
                }
                else if (emitSmoke && (_smokePulseCount % 2 == 0) && car.Damage.Stage == VehicleDamageStage.Burning && dist <= SmokeEmissionMaxDistM)
                {
                    float jx = ((_smokeCursor * 41) % 100) * 0.01f - 0.5f;
                    float jz = ((_smokeCursor * 59) % 100) * 0.01f - 0.5f;
                    SpawnSmokePuff(
                        pos + upAxis * 2.8f + eastAxis * (jx * 1.2f) + northAxis * (jz * 1.2f),
                        eastAxis * (1.8f + jx * 0.8f) + upAxis * (5.2f + MathF.Abs(jz) * 1.2f) + northAxis * (1.1f + jz * 0.6f),
                        life: 5.2f,
                        startScale: 2.2f,
                        endScale: 10.5f,
                        new Color(0.14f, 0.12f, 0.11f, 0.36f));
                }

                bool usedModel = false;
                if (dist <= Lod1MaxDistM && !string.IsNullOrEmpty(arch.ModelPath))
                {
                    ModelBatch? batch = GetOrCreateModelBatch(arch.ModelPath);
                    if (batch is not null && batch.Count < MaxModelCarsPerPool)
                    {
                        MultiMeshBulkUpload.WriteTransformColorCustom(
                            batch.Buffer, batch.Count, in xf, Colors.White, damageCustom);
                        batch.Count++;
                        usedModel = true;
                    }
                }

                if (usedModel)
                {
                    continue;
                }

                Color tint = arch.Category == VehicleCategory.PassengerCoach
                    ? new Color(0.24f, 0.34f, 0.24f)
                    : Colors.White;

                ref PoolSlot pool = ref _pools[poolIdx];
                if (dist <= Lod0DistanceM && pool.Lod0.Count < MaxCarsPerPool)
                {
                    MultiMeshBulkUpload.WriteTransformColorCustom(
                        pool.Lod0.Buffer, pool.Lod0.Count++, in xf, tint, damageCustom);
                }
                else if (dist <= Lod1DistanceM && pool.Lod1.Count < MaxCarsPerPool)
                {
                    MultiMeshBulkUpload.WriteTransformColorCustom(
                        pool.Lod1.Buffer, pool.Lod1.Count++, in xf, tint, damageCustom);
                }
                else if (pool.Lod2.Count < MaxCarsPerPool)
                {
                    MultiMeshBulkUpload.WriteTransformColorCustom(
                        pool.Lod2.Buffer, pool.Lod2.Count++, in xf, tint, damageCustom);
                }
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

    internal static ImageTexture BuildSoftSmokeTexture()
    {
        const int Size = 64;
        byte[] pixels = new byte[Size * Size * 4];
        float invHalf = 2.0f / (Size - 1);
        for (int y = 0; y < Size; y++)
        {
            float dy = y * invHalf - 1.0f;
            for (int x = 0; x < Size; x++)
            {
                float dx = x * invHalf - 1.0f;
                float r2 = dx * dx + dy * dy;
                float env = r2 >= 1.0f ? 0.0f : MathF.Exp(-2.9f * r2) * MathF.Pow(1.0f - r2, 1.35f);
                // Soft organic wispy cloud density so overlapping billboards blend into a continuous plume.
                float ang = MathF.Atan2(dy, dx);
                float r = MathF.Sqrt(r2);
                float wisp = 0.78f
                    + 0.14f * MathF.Sin(dx * 5.2f + dy * 3.7f) * MathF.Cos(dy * 4.9f - dx * 2.8f)
                    + 0.08f * MathF.Cos(ang * 3.0f + r * 4.5f);
                float a = Math.Clamp(env * wisp, 0.0f, 1.0f);
                int idx = (y * Size + x) * 4;
                pixels[idx + 0] = 255;
                pixels[idx + 1] = 255;
                pixels[idx + 2] = 255;
                pixels[idx + 3] = (byte)Math.Clamp((int)(a * 255.0f + 0.5f), 0, 255);
            }
        }
        var img = Image.CreateFromData(Size, Size, false, Image.Format.Rgba8, pixels);
        return ImageTexture.CreateFromImage(img);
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
        _smokeCursor = (_smokeCursor + 1) % MaxSmokePuffs;
    }

    private void UpdateSmokePuffs(float dt)
    {
        if (_smokeMm is null) return;
        float drag = MathF.Exp(-0.42f * dt);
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
            p.Vel *= drag;
            float u = p.Age / p.Life;
            float s = Mathf.Lerp(p.StartScale, p.EndScale, MathF.Pow(u, 0.78f));
            float fadeIn = Math.Clamp(u / 0.08f, 0.0f, 1.0f);
            float fadeOut = MathF.Pow(MathF.Max(0.0f, 1.0f - u), 1.45f);
            float alpha = p.Tint.A * fadeIn * fadeOut;
            var xf = new Transform3D(Basis.Identity.Scaled(new Vector3(s, s, s)), p.Pos);
            MultiMeshBulkUpload.WriteTransformColor(
                _smokeBuffer, visible, in xf, new Color(p.Tint.R, p.Tint.G, p.Tint.B, alpha));
            visible++;
        }
        MultiMeshBulkUpload.Commit(_smokeMmRid, _smokeNode, _smokeBuffer, visible, ref _smokeLastVisible);
    }

    private Color ComputeCarDamageCustomData(in RailCarInstance car, int index)
    {
        return car.Damage.Stage switch
        {
            VehicleDamageStage.Burning => new Color(
                0.86f,
                0.92f,
                0.70f + 0.22f * MathF.Sin(_smokePulseCount * 0.25f + index * 1.3f),
                car.Derailed ? 0.68f : 0.48f),
            VehicleDamageStage.Wrecked => new Color(1.0f, 0.96f, 0.16f, car.Derailed ? 0.85f : 0.68f),
            VehicleDamageStage.Immobilized => new Color(0.45f, 0.38f, 0.0f, car.Derailed ? 0.36f : 0.20f),
            _ => car.Derailed ? new Color(0.30f, 0.24f, 0.0f, 0.22f) : new Color(0.0f, 0.0f, 0.0f, 0.0f),
        };
    }

    private ShaderMaterial CreateTrainDamageMaterial(Color baseColor, float roughness, float metallic)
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
        ShaderMaterial mat = CreateTrainDamageMaterial(baseColor, roughness, metallic);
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
            InstanceCount = MaxCarsPerPool,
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
            Buffer = new float[MaxCarsPerPool * MultiMeshBulkUpload.StrideTransformColorCustom],
        };
    }

    private static ArrayMesh BuildBoxMesh(Vector3 size)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0.0f, size.Y * 0.5f + 0.4f, 0.0f), size);
        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildLocomotiveMesh(bool detailed)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0.0f, 0.9f, 0.0f), new Vector3(13.4f, 1.1f, 2.9f));
        AddBox(st, new Vector3(1.8f, 2.55f, 0.0f), new Vector3(9.0f, 2.15f, 2.15f));
        AddBox(st, new Vector3(-4.5f, 2.85f, 0.0f), new Vector3(3.6f, 2.7f, 2.95f));
        if (detailed)
        {
            AddBox(st, new Vector3(5.0f, 4.05f, 0.0f), new Vector3(0.65f, 0.95f, 0.65f));
            AddBox(st, new Vector3(2.2f, 3.85f, 0.0f), new Vector3(0.85f, 0.55f, 0.85f));
        }

        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildTankCarMesh(bool detailed)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0.0f, 0.85f, 0.0f), new Vector3(10.5f, 0.6f, 2.7f));
        AddBox(st, new Vector3(0.0f, 2.35f, 0.0f), new Vector3(9.8f, 2.4f, 2.45f));
        if (detailed)
        {
            AddBox(st, new Vector3(0.0f, 3.7f, 0.0f), new Vector3(0.9f, 0.45f, 0.9f));
        }

        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildFlatbedMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0.0f, 1.0f, 0.0f), new Vector3(10.8f, 0.55f, 2.95f));
        AddBox(st, new Vector3(0.0f, 1.6f, 0.0f), new Vector3(2.0f, 0.7f, 1.8f));
        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildArmoredCarMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0.0f, 1.85f, 0.0f), new Vector3(11.2f, 2.5f, 3.0f));
        AddBox(st, new Vector3(0.0f, 3.55f, 0.0f), new Vector3(2.5f, 0.95f, 2.4f));
        AddBox(st, new Vector3(2.8f, 3.6f, 0.0f), new Vector3(3.2f, 0.22f, 0.22f));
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
