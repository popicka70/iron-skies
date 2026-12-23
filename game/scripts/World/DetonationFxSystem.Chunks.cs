using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxChunks = 512;

    private struct ChunkParticle
    {
        public int SlotIndex;
        public float Lx, Ly, Lz;
        public float Vx, Vy, Vz;
        public float Ax, Ay, Az; // unit spin axis
        public float SpinAngle;
        public float SpinRate;
        public float Age;
        public float InvLifetime;
        public float Scale;
        public float Drag;
        public float MaterialKind; // 0 = earth clod, 1 = brick/masonry, 2 = timber splinter, 3 = steel fragment
        public float Seed;
        public float InitialHeat;
        public float Opacity;
        public float ColorR, ColorG, ColorB;
        public bool IsAirburst;
        public bool Landed;
        public bool ImpactPuffEmitted;
    }

    private readonly ChunkParticle[] _chunks = new ChunkParticle[MaxChunks];
    private int _activeChunkCount;
    private int _chunkEvictCursor;
    private int _maxChunksBudget = 320; // ADR-0042 High cap

    private ShaderMaterial? _chunkMaterial;
    private MultiMesh? _chunkMm;
    private Rid _chunkMmRid;
    private MultiMeshInstance3D? _chunkNode;
    private float[] _chunkBuffer = Array.Empty<float>();

    public int VisibleChunkCount { get; private set; }

    private void EnsureChunkResources(Aabb bounds)
    {
        _chunkMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/detonation_chunk.gdshader"),
            RenderPriority = 3,
        };
        int cap = Math.Clamp(_maxChunksBudget, 1, MaxChunks);
        _chunkBuffer = new float[cap * FloatsPerInstance];
        _chunkMm = CreateMultiMesh(cap, BuildFacetedShardMesh(_chunkMaterial), bounds);
        _chunkMmRid = _chunkMm.GetRid();
        _chunkNode = CreateMultiMeshNode("DetonationChunks", _chunkMm, bounds);
        AddChild(_chunkNode);
    }

    private void SetQualityPresetChunks(GraphicsQualityPreset preset)
    {
        _maxChunksBudget = preset switch
        {
            GraphicsQualityPreset.Low => 64,
            GraphicsQualityPreset.Medium => 160,
            GraphicsQualityPreset.High => 320,
            GraphicsQualityPreset.Ultra => MaxChunks,
            _ => 320,
        };
        ResizePoolCapacity(_chunkMm, ref _chunkBuffer, _maxChunksBudget);
        if (_activeChunkCount > _maxChunksBudget) _activeChunkCount = _maxChunksBudget;
    }

    private void ResetChunks()
    {
        _activeChunkCount = 0;
        _chunkEvictCursor = 0;
        VisibleChunkCount = 0;
        HidePool(_chunkMm, _chunkNode);
    }

    private void SpawnChunksBurst(int slotIdx, in DetonationSlot s, float distM)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        if (p.IsWater || _maxChunksBudget <= 0 || distM > 3200.0f) return;

        float lodScale = ComputeStickDensityScale(distM);
        float presetScale = _maxChunksBudget / 320.0f;
        int baseCount = p.IsSubterraneanHeave
            ? 32
            : (p.IsAirburst ? 16 : Math.Clamp((int)MathF.Round(p.DebrisCountBase * 0.62f), 8, 26));
        int count = Math.Clamp((int)MathF.Round(baseCount * lodScale * presetScale), 4, 34);

        float coneMin = (float)(p.EjectaConeMinDeg * Math.PI / 180.0);
        float coneMax = (float)(p.EjectaConeMaxDeg * Math.PI / 180.0);
        float yieldPow = MathF.Pow((float)Math.Max(p.CubeRootYield, 0.7), 0.45f);
        float spreadR = p.IsAirburst ? 1.2f : Math.Max(1.6f, (float)p.PlumeCapRadiusM * 0.20f);

        for (int i = 0; i < count; i++)
        {
            float materialKind = PickChunkMaterialKind(in s, i, out float r, out float g, out float b, out float initHeat);
            (float sinA, float cosA) = FastSinCos(NextFloat() * Mathf.Tau);
            float elev = p.IsAirburst ? (-1.15f + NextFloat() * 2.30f) : Mathf.Lerp(coneMin * 0.78f, coneMax, NextFloat());
            (float sinE, float cosE) = FastSinCos(elev);

            bool isSteel = materialKind >= 2.5f;
            float spdBase = isSteel ? (26.0f + NextFloat() * 48.0f) : (12.0f + MathF.Pow(NextFloat(), 1.25f) * 32.0f);
            float spd = spdBase * Math.Clamp(yieldPow * 0.90f, 0.70f, 1.65f);
            if (p.IsSubterraneanHeave) spd *= 1.28f;

            float rOff = spreadR * (0.25f + NextFloat() * 0.85f);
            float sizeBase = materialKind switch
            {
                > 2.5f => 0.22f + NextFloat() * 0.28f,
                > 1.5f => 0.42f + NextFloat() * 0.65f,
                > 0.5f => 0.34f + NextFloat() * 0.62f,
                _ => 0.36f + NextFloat() * 0.68f,
            };
            float scale = sizeBase * Math.Clamp(yieldPow * 0.85f, 0.65f, 1.90f);

            (float sinSa, float cosSa) = FastSinCos(NextFloat() * Mathf.Tau);
            float sz = -1.0f + NextFloat() * 2.0f;
            float sr = MathF.Sqrt(Math.Max(0.0f, 1.0f - sz * sz));

            PushChunk(
                slotIdx,
                cosA * rOff, p.IsAirburst ? ((NextFloat() - 0.5f) * 1.6f) : (0.55f + NextFloat() * 2.2f), sinA * rOff,
                cosA * cosE * spd, sinE * spd, sinA * cosE * spd,
                cosSa * sr, sz, sinSa * sr,
                spinRate: (3.5f + NextFloat() * 9.5f) * (NextFloat() < 0.5f ? -1.0f : 1.0f),
                lifetime: p.IsAirburst ? (1.4f + NextFloat() * 1.4f) : (2.4f + NextFloat() * 3.4f),
                scale: scale,
                drag: isSteel ? (0.14f + NextFloat() * 0.16f) : (0.24f + NextFloat() * 0.26f),
                materialKind: materialKind, initHeat: initHeat, opacity: 0.96f,
                r: r, g: g, b: b, isAirburst: p.IsAirburst);
        }
    }

    private float PickChunkMaterialKind(
        in DetonationSlot s, int index, out float r, out float g, out float b, out float initHeat)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        float roll = NextFloat();
        float shade = 0.78f + NextFloat() * 0.38f;

        if (p.IsAirburst)
        {
            r = 0.16f; g = 0.16f; b = 0.18f;
            initHeat = 0.32f + NextFloat() * 0.20f;
            return 3.0f;
        }

        bool allowSteel = p.EquivalentTntKg > 0.0 && !p.IsFuelFire;
        if (allowSteel && (index % 6 == 0 || (p.HasIncendiarySparks && roll < 0.25f)))
        {
            r = 0.16f; g = 0.16f; b = 0.18f;
            initHeat = p.IsThermite ? 0.75f : (0.24f + NextFloat() * 0.20f);
            return 3.0f;
        }

        switch (s.Event.Medium)
        {
            case ImpactMediumKind.UrbanStructure:
                if (roll < 0.65f)
                {
                    bool redBrick = NextFloat() < 0.55f;
                    r = (redBrick ? 0.44f : 0.42f) * shade;
                    g = (redBrick ? 0.21f : 0.39f) * shade;
                    b = (redBrick ? 0.16f : 0.35f) * shade;
                    initHeat = 0.0f;
                    return 1.0f;
                }
                r = 0.34f * shade; g = 0.23f * shade; b = 0.14f * shade;
                initHeat = NextFloat() < 0.25f ? 0.26f : 0.0f;
                return 2.0f;

            case ImpactMediumKind.ConcreteTarmac:
                r = 0.50f * shade; g = 0.49f * shade; b = 0.46f * shade;
                initHeat = 0.0f;
                return 1.0f;

            case ImpactMediumKind.ForestWoodland:
                if (roll < 0.62f)
                {
                    r = 0.32f * shade; g = 0.21f * shade; b = 0.12f * shade;
                    initHeat = 0.0f;
                    return 2.0f;
                }
                r = (float)p.DustLit.R * shade * 0.72f;
                g = (float)p.DustLit.G * shade * 0.72f;
                b = (float)p.DustLit.B * shade * 0.72f;
                initHeat = 0.0f;
                return 0.0f;

            default:
                if (p.IsSubterraneanHeave && roll < 0.45f)
                {
                    r = 0.34f * shade; g = 0.32f * shade; b = 0.29f * shade;
                    initHeat = 0.0f;
                    return 1.0f;
                }
                r = (float)p.DustLit.R * shade * 0.75f;
                g = (float)p.DustLit.G * shade * 0.75f;
                b = (float)p.DustLit.B * shade * 0.75f;
                initHeat = p.IsFuelFire && NextFloat() < 0.20f ? 0.28f : 0.0f;
                return 0.0f;
        }
    }

    private void PushChunk(
        int slotIdx, float lx, float ly, float lz, float vx, float vy, float vz,
        float ax, float ay, float az, float spinRate, float lifetime, float scale,
        float drag, float materialKind, float initHeat, float opacity,
        float r, float g, float b, bool isAirburst)
    {
        int cap = Math.Clamp(_maxChunksBudget, 1, MaxChunks);
        int idx;
        if (_activeChunkCount < cap) idx = _activeChunkCount++;
        else { idx = _chunkEvictCursor % cap; _chunkEvictCursor = (idx + 1) % cap; }

        _chunks[idx] = new ChunkParticle
        {
            SlotIndex = slotIdx,
            Lx = lx, Ly = ly, Lz = lz,
            Vx = vx, Vy = vy, Vz = vz,
            Ax = ax, Ay = ay, Az = az,
            SpinAngle = NextFloat() * Mathf.Tau,
            SpinRate = spinRate,
            Age = 0.0f, InvLifetime = 1.0f / (lifetime > 0.1f ? lifetime : 0.1f),
            Scale = scale, Drag = drag, MaterialKind = materialKind,
            Seed = NextFloat(), InitialHeat = initHeat, Opacity = opacity,
            ColorR = r, ColorG = g, ColorB = b,
            IsAirburst = isAirburst, Landed = false, ImpactPuffEmitted = false,
        };
    }

    private void UpdateChunks(float dt)
    {
        if (_chunkMm is null || _chunkNode is null) return;
        if (_activeChunkCount <= 0)
        {
            VisibleChunkCount = 0;
            HidePool(_chunkMm, _chunkNode);
            return;
        }

        bool flatWorld = Globe is null;
        float[] buf = _chunkBuffer;
        int visible = 0;
        int cap = Math.Clamp(_maxChunksBudget, 1, MaxChunks);

        for (int i = _activeChunkCount - 1; i >= 0; i--)
        {
            ref ChunkParticle ch = ref _chunks[i];
            ch.Age += dt;
            float normAge = ch.Age * ch.InvLifetime;
            int slotIdx = ch.SlotIndex;
            if (normAge >= 1.0f || (uint)slotIdx >= (uint)_maxSlotsBudget || !_slots[slotIdx].Active)
            {
                _chunks[i] = _chunks[--_activeChunkCount];
                continue;
            }

            ref readonly DetonationSlot s = ref _slots[slotIdx];
            if (dt > 0.0f && !ch.Landed)
            {
                float damp = 1.0f / (1.0f + ch.Drag * dt);
                ch.Vx *= damp;
                ch.Vy = ch.Vy * damp - 9.81f * dt;
                ch.Vz *= damp;
                ch.Lx += ch.Vx * dt;
                ch.Ly += ch.Vy * dt;
                ch.Lz += ch.Vz * dt;
                ch.SpinAngle += ch.SpinRate * dt;

                if (!ch.IsAirburst && ch.Ly <= 0.14f)
                {
                    ch.Ly = 0.14f;
                    float impactSpeed = -ch.Vy;
                    if (!ch.ImpactPuffEmitted && impactSpeed > 5.0f)
                    {
                        ch.ImpactPuffEmitted = true;
                        EmitChunkImpactPuff(slotIdx, in s, ch.Lx, ch.Lz, ch.Scale, impactSpeed);
                    }

                    if (impactSpeed > 7.5f)
                    {
                        ch.Vy = impactSpeed * 0.22f;
                        ch.Vx *= 0.42f;
                        ch.Vz *= 0.42f;
                        ch.SpinRate *= 0.35f;
                    }
                    else
                    {
                        ch.Vx = 0.0f; ch.Vy = 0.0f; ch.Vz = 0.0f;
                        ch.SpinRate = 0.0f;
                        ch.Landed = true;
                        float endAge = (1.0f / ch.InvLifetime) - 0.55f;
                        if (ch.Age < endAge) ch.Age = endAge;
                    }
                }
            }

            if (visible < cap)
            {
                // Scalar Rodrigues axis-angle rotation (zero Quaternion/Basis constructor overhead in Debug).
                (float sn, float cs) = FastSinCos(ch.SpinAngle);
                float omc = 1.0f - cs;
                float ax = ch.Ax, ay = ch.Ay, az = ch.Az;
                float sc = ch.Scale;

                float r00 = (cs + ax * ax * omc) * sc;
                float r01 = (ax * ay * omc - az * sn) * sc;
                float r02 = (ax * az * omc + ay * sn) * sc;
                float r10 = (ay * ax * omc + az * sn) * sc;
                float r11 = (cs + ay * ay * omc) * sc;
                float r12 = (ay * az * omc - ax * sn) * sc;
                float r20 = (az * ax * omc - ay * sn) * sc;
                float r21 = (az * ay * omc + ax * sn) * sc;
                float r22 = (cs + az * az * omc) * sc;

                int o = visible * FloatsPerInstance;
                if (flatWorld)
                {
                    buf[o + 0] = r00; buf[o + 1] = r01; buf[o + 2] = r02; buf[o + 3] = s.BasePos.X + ch.Lx;
                    buf[o + 4] = r10; buf[o + 5] = r11; buf[o + 6] = r12; buf[o + 7] = s.BasePos.Y + ch.Ly;
                    buf[o + 8] = r20; buf[o + 9] = r21; buf[o + 10] = r22; buf[o + 11] = s.BasePos.Z - ch.Lz;
                }
                else
                {
                    float ex = s.EastAxis.X, ey = s.EastAxis.Y, ez = s.EastAxis.Z;
                    float ux = s.UpAxis.X, uy = s.UpAxis.Y, uz = s.UpAxis.Z;
                    float nx = s.NorthAxis.X, ny = s.NorthAxis.Y, nz = s.NorthAxis.Z;
                    buf[o + 0] = ex * r00 + ux * r10 + nx * r20;
                    buf[o + 1] = ex * r01 + ux * r11 + nx * r21;
                    buf[o + 2] = ex * r02 + ux * r12 + nx * r22;
                    buf[o + 3] = s.BasePos.X + ex * ch.Lx + ux * ch.Ly + nx * ch.Lz;
                    buf[o + 4] = ey * r00 + uy * r10 + ny * r20;
                    buf[o + 5] = ey * r01 + uy * r11 + ny * r21;
                    buf[o + 6] = ey * r02 + uy * r12 + ny * r22;
                    buf[o + 7] = s.BasePos.Y + ey * ch.Lx + uy * ch.Ly + ny * ch.Lz;
                    buf[o + 8] = ez * r00 + uz * r10 + nz * r20;
                    buf[o + 9] = ez * r01 + uz * r11 + nz * r21;
                    buf[o + 10] = ez * r02 + uz * r12 + nz * r22;
                    buf[o + 11] = s.BasePos.Z + ez * ch.Lx + uz * ch.Ly + nz * ch.Lz;
                }
                buf[o + 12] = ch.ColorR; buf[o + 13] = ch.ColorG; buf[o + 14] = ch.ColorB; buf[o + 15] = ch.Opacity;
                buf[o + 16] = normAge;   buf[o + 17] = ch.MaterialKind; buf[o + 18] = ch.Seed; buf[o + 19] = ch.InitialHeat;
                visible++;
            }
        }

        VisibleChunkCount = visible;
        CommitPoolFast(_chunkMm, _chunkMmRid, _chunkNode, _chunkBuffer, visible);
    }

    private void EmitChunkImpactPuff(int slotIdx, in DetonationSlot s, float lx, float lz, float chunkScale, float impactSpeed)
    {
        bool hitsWater = s.NearWater && !BypassClassifierForShowcase
            && _classifier.IsWaterAt(s.EastM + lx, s.NorthM + lz, s.AltitudeM);

        float strength = Math.Clamp(impactSpeed / 18.0f, 0.4f, 1.5f);
        float startScale = Math.Clamp(chunkScale * 2.2f * strength, 0.9f, 3.2f);
        if (hitsWater)
        {
            SpawnChunkWaterSplash(slotIdx, new Vector3(lx, 0.0f, lz), startScale);
            return;
        }

        SpawnPlume(
            slotIdx,
            new Vector3(lx, 0.40f, lz),
            new Vector3((NextFloat() - 0.5f) * 1.6f, 1.6f * strength, (NextFloat() - 0.5f) * 1.6f),
            lifetime: 1.2f + NextFloat() * 0.9f,
            startScale: startScale, endScale: startScale * 2.2f,
            drag: 2.2f, buoyancy: -2.2f, curlFreq: 0.7f, curlAmp: 0.22f,
            kind: 1.0f, opacity: 0.46f + NextFloat() * 0.14f, s.Profile.DustLit, isCap: false);
    }

    private static ArrayMesh BuildFacetedShardMesh(Material material)
    {
        const float phi = 1.61803398875f;
        float invLen = 1.0f / MathF.Sqrt(1.0f + phi * phi);
        float a = 0.5f * invLen;
        float b = 0.5f * phi * invLen;

        Vector3[] v =
        [
            new(-a,  b,  0), new( a,  b,  0), new(-a, -b,  0), new( a, -b,  0),
            new( 0, -a,  b), new( 0,  a,  b), new( 0, -a, -b), new( 0,  a, -b),
            new( b,  0, -a), new( b,  0,  a), new(-b,  0, -a), new(-b,  0,  a),
        ];

        int[] tris =
        [
            0, 11, 5,  0, 5, 1,   0, 1, 7,   0, 7, 10,  0, 10, 11,
            1, 5, 9,   5, 11, 4,  11, 10, 2, 10, 7, 6,  7, 1, 8,
            3, 9, 4,   3, 4, 2,   3, 2, 6,   3, 6, 8,   3, 8, 9,
            4, 9, 5,   2, 4, 11,  6, 2, 10,  8, 6, 7,   9, 8, 1,
        ];

        var verts = new Vector3[tris.Length];
        var norms = new Vector3[tris.Length];
        for (int i = 0; i < tris.Length; i += 3)
        {
            Vector3 p0 = v[tris[i]];
            Vector3 p1 = v[tris[i + 1]];
            Vector3 p2 = v[tris[i + 2]];
            Vector3 n = (p1 - p0).Cross(p2 - p0).Normalized();
            if (n.Dot(p0 + p1 + p2) < 0.0f) { (p1, p2) = (p2, p1); n = -n; }
            verts[i] = p0; verts[i + 1] = p1; verts[i + 2] = p2;
            norms[i] = n; norms[i + 1] = n; norms[i + 2] = n;
        }

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = verts;
        arrays[(int)Mesh.ArrayType.Normal] = norms;

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        mesh.SurfaceSetMaterial(0, material);
        return mesh;
    }
}
