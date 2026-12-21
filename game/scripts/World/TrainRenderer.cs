using System;
using Godot;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.Game.World;

/// <summary>
/// Procedural 3-LOD MultiMeshInstance3D renderer for articulated railway consists
/// anchored to <see cref="RenderOrigin"/> (Spec 0063, ADR-0032, ADR-0033, ADR-0015).
/// Hides cars inside tunnels, renders burnt/derailed variants, and exposes steam/smoke
/// hooks for <c>DetonationFxSystem</c>. Zero external assets.
/// </summary>
public sealed partial class TrainRenderer : Node3D
{
    public const int MaxCarsPerPool = 512;
    public const double Lod0DistanceM = 450.0;
    public const double Lod1DistanceM = 1600.0;

    private struct PoolSlot
    {
        public MultiMesh Lod0;
        public MultiMesh Lod1;
        public MultiMesh Lod2;
        public int Count0;
        public int Count1;
        public int Count2;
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

    private const int MaxSmokePuffs = 384;
    private readonly SmokePuff[] _smokePuffs = new SmokePuff[MaxSmokePuffs];
    private int _smokeCursor;
    private float _smokeEmitAccum;
    private MultiMesh? _smokeMm;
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

        _pools[0] = CreatePool("TrainLoco", BuildLocomotiveMesh(true), BuildLocomotiveMesh(false), BuildBoxMesh(new Vector3(13.5f, 4.2f, 3.0f)), new Color(0.16f, 0.16f, 0.17f), 0.62f, 0.45f);
        _pools[1] = CreatePool("TrainBoxcar", BuildBoxMesh(new Vector3(10.0f, 3.7f, 2.8f)), BuildBoxMesh(new Vector3(10.0f, 3.6f, 2.8f)), BuildBoxMesh(new Vector3(10.0f, 3.5f, 2.8f)), new Color(0.38f, 0.25f, 0.19f), 0.88f, 0.0f);
        _pools[2] = CreatePool("TrainTank", BuildTankCarMesh(true), BuildTankCarMesh(false), BuildBoxMesh(new Vector3(10.5f, 3.6f, 2.8f)), new Color(0.24f, 0.25f, 0.26f), 0.55f, 0.55f);
        _pools[3] = CreatePool("TrainFlatbed", BuildFlatbedMesh(), BuildFlatbedMesh(), BuildBoxMesh(new Vector3(10.8f, 1.4f, 2.9f)), new Color(0.33f, 0.30f, 0.26f), 0.85f, 0.25f);
        _pools[4] = CreatePool("TrainArmored", BuildArmoredCarMesh(), BuildBoxMesh(new Vector3(11.4f, 3.8f, 3.0f)), BuildBoxMesh(new Vector3(11.4f, 3.8f, 3.0f)), new Color(0.36f, 0.38f, 0.36f), 0.68f, 0.40f);
        _pools[5] = CreatePool("TrainWreck", BuildBoxMesh(new Vector3(9.6f, 3.1f, 2.75f)), BuildBoxMesh(new Vector3(9.6f, 3.0f, 2.75f)), BuildBoxMesh(new Vector3(9.6f, 2.8f, 2.75f)), new Color(0.11f, 0.10f, 0.09f), 0.96f, 0.15f);

        var smokeMat = new StandardMaterial3D
        {
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            VertexColorUseAsAlbedo = true,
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
        var smokeNode = new MultiMeshInstance3D
        {
            Name = "TrainSmokePuffs",
            Multimesh = _smokeMm,
            CustomAabb = new Aabb(new Vector3(-32000.0f, -500.0f, -32000.0f), new Vector3(64000.0f, 1500.0f, 64000.0f)),
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        AddChild(smokeNode);
        _initialized = true;
    }

    public void Sync(
        TrainConsistSim sim,
        GroundVehicleCatalog catalog,
        RenderOrigin origin,
        double cameraEastM,
        double cameraNorthM)
    {
        if (!_initialized)
        {
            return;
        }

        for (int p = 0; p < _pools.Length; p++)
        {
            _pools[p].Count0 = 0;
            _pools[p].Count1 = 0;
            _pools[p].Count2 = 0;
        }

        sim.DrainBoilerRuptureEvents(_boilerScratch, out int boilerCount);
        for (int b = 0; b < boilerCount; b++)
        {
            BoilerRuptureEvent ev = _boilerScratch[b];
            Vector3 wp = RailDamageVisual.ToRenderPos(ev.Position.X, ev.Position.Y, ev.Position.Z + 2.6, origin);
            Vector3 fwd = new((float)ev.ForwardDir.X, 0.0f, (float)-ev.ForwardDir.Y);
            for (int k = 0; k < 16; k++)
            {
                SpawnSmokePuff(
                    wp + fwd * (k * 0.55f),
                    new Vector3((k - 8) * 0.9f, 6.5f + k * 0.85f, (k % 3 - 1) * 1.1f),
                    life: 5.0f,
                    startScale: 5.0f,
                    endScale: 22.0f,
                    new Color(0.95f, 0.96f, 0.98f, 0.85f));
            }
            OnSteamPlume?.Invoke(wp, fwd, (float)ev.SteamPressureRatio);
        }

        _smokeEmitAccum += 0.05f;
        bool emitSmoke = _smokeEmitAccum >= 0.06f;
        if (emitSmoke) _smokeEmitAccum = 0.0f;

        for (int c = 0; c < sim.Count; c++)
        {
            TrainConsist consist = sim.GetConsist(c);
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

                double de = car.WorldPosition.X - cameraEastM;
                double dn = car.WorldPosition.Y - cameraNorthM;
                double dist = Math.Sqrt(de * de + dn * dn);

                Vector3 pos = RailDamageVisual.ToRenderPos(car.WorldPosition.X, car.WorldPosition.Y, car.WorldPosition.Z, origin);
                if (car.Derailed)
                {
                    pos.Y += MathF.Abs(MathF.Sin((float)car.RollRad)) * 0.35f;
                }
                var basis = Basis.FromEuler(new Vector3((float)car.RollRad, (float)car.YawRad, (float)car.PitchRad), EulerOrder.Yzx);
                var xf = new Transform3D(basis, pos);
                Color tint = car.Damage.Stage switch
                {
                    VehicleDamageStage.Burning => new Color(0.32f, 0.16f, 0.10f),
                    VehicleDamageStage.Wrecked => new Color(0.12f, 0.11f, 0.10f),
                    _ => arch.Category == VehicleCategory.PassengerCoach
                        ? new Color(0.24f, 0.34f, 0.24f)
                        : Colors.White,
                };

                if (arch.IsLocomotive && !car.Damage.BoilerRuptured && consist.Throttle > 0.1)
                {
                    Vector3 stackPos = pos + basis * new Vector3(5.0f, 4.65f, 0.0f);
                    if (emitSmoke)
                    {
                        float jx = ((_smokeCursor * 37) % 100) * 0.01f - 0.5f;
                        float jz = ((_smokeCursor * 53) % 100) * 0.01f - 0.5f;
                        SpawnSmokePuff(
                            stackPos + new Vector3(jx * 0.8f, 0.3f, jz * 0.8f),
                            new Vector3(1.6f + jx * 1.4f, 4.0f + MathF.Abs(jz) * 1.2f, 0.5f + jz * 1.4f),
                            life: 7.0f,
                            startScale: 4.5f,
                            endScale: 19.0f,
                            new Color(0.28f, 0.27f, 0.26f, 0.56f));
                    }
                    OnCoalSmoke?.Invoke(stackPos, (float)consist.Throttle);
                }
                else if (emitSmoke && car.Damage.Stage == VehicleDamageStage.Burning)
                {
                    SpawnSmokePuff(
                        pos + new Vector3(0.0f, 3.2f, 0.0f),
                        new Vector3(2.2f, 5.8f, 0.9f),
                        life: 6.5f,
                        startScale: 4.4f,
                        endScale: 20.0f,
                        new Color(0.11f, 0.09f, 0.08f, 0.82f));
                }

                ref PoolSlot pool = ref _pools[poolIdx];
                if (dist <= Lod0DistanceM && pool.Count0 < MaxCarsPerPool)
                {
                    pool.Lod0.SetInstanceTransform(pool.Count0, xf);
                    pool.Lod0.SetInstanceColor(pool.Count0, tint);
                    pool.Count0++;
                }
                else if (dist <= Lod1DistanceM && pool.Count1 < MaxCarsPerPool)
                {
                    pool.Lod1.SetInstanceTransform(pool.Count1, xf);
                    pool.Lod1.SetInstanceColor(pool.Count1, tint);
                    pool.Count1++;
                }
                else if (pool.Count2 < MaxCarsPerPool)
                {
                    pool.Lod2.SetInstanceTransform(pool.Count2, xf);
                    pool.Lod2.SetInstanceColor(pool.Count2, tint);
                    pool.Count2++;
                }
            }
        }

        for (int p = 0; p < _pools.Length; p++)
        {
            _pools[p].Lod0.VisibleInstanceCount = _pools[p].Count0;
            _pools[p].Lod1.VisibleInstanceCount = _pools[p].Count1;
            _pools[p].Lod2.VisibleInstanceCount = _pools[p].Count2;
        }

        UpdateSmokePuffs(0.05f);
    }

    internal static ImageTexture BuildSoftSmokeTexture()
    {
        const int Size = 32;
        byte[] pixels = new byte[Size * Size * 4];
        float invHalf = 2.0f / (Size - 1);
        for (int y = 0; y < Size; y++)
        {
            float dy = y * invHalf - 1.0f;
            for (int x = 0; x < Size; x++)
            {
                float dx = x * invHalf - 1.0f;
                float r2 = dx * dx + dy * dy;
                float a = MathF.Pow(MathF.Max(0.0f, 1.0f - r2), 2.6f);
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
            float alpha = p.Tint.A * (1.0f - u * u);
            _smokeMm.SetInstanceTransform(visible, new Transform3D(Basis.Identity.Scaled(new Vector3(s, s, s)), p.Pos));
            _smokeMm.SetInstanceColor(visible, new Color(p.Tint.R, p.Tint.G, p.Tint.B, alpha));
            visible++;
        }
        _smokeMm.VisibleInstanceCount = visible;
    }

    private PoolSlot CreatePool(string name, Mesh lod0, Mesh lod1, Mesh lod2, Color baseColor, float roughness, float metallic)
    {
        var mat = new StandardMaterial3D
        {
            AlbedoColor = baseColor,
            Roughness = roughness,
            Metallic = metallic,
            VertexColorUseAsAlbedo = true,
        };
        return new PoolSlot
        {
            Lod0 = AddMultiMesh(name + "_L0", lod0, mat, true),
            Lod1 = AddMultiMesh(name + "_L1", lod1, mat, false),
            Lod2 = AddMultiMesh(name + "_L2", lod2, mat, false),
        };
    }

    private MultiMesh AddMultiMesh(string name, Mesh mesh, Material mat, bool shadows)
    {
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            Mesh = mesh,
            InstanceCount = MaxCarsPerPool,
            VisibleInstanceCount = 0,
        };
        var node = new MultiMeshInstance3D
        {
            Name = name,
            Multimesh = mm,
            MaterialOverride = mat,
            CustomAabb = new Aabb(new Vector3(-32000.0f, -500.0f, -32000.0f), new Vector3(64000.0f, 1000.0f, 64000.0f)),
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = shadows ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off,
        };
        AddChild(node);
        return mm;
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
