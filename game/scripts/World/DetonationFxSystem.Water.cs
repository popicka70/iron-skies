using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxWaterElements = 256;
    public const int MaxWater3dInstances = 160;
    public const int MaxWaterFlatInstances = 128;

    private static readonly StringName Use3dSpireParam = new("use_3d_spire");
    private static readonly DetonationColorRgb SeaSprayTint = new(0.88, 0.93, 0.97);

    private struct WaterPlumeElement
    {
        public int SlotIndex;
        public Vector3 LocalOffset; // tangent-plane offset (asymmetric multi-jet scatter & chunk splashes)
        public float Age;
        public float Lifetime;
        public float Mode; // 0 = 3D base dome, 1 = 3D lathed spire, 2 = crown gas vent, 3 = concentric foam ring, 4 = 3D parabolic droplet curtain
        public float Azimuth;
        public float PeakHeight;
        public float Radius;
        public float Seed;
        public float Opacity;
    }

    private readonly WaterPlumeElement[] _waterElements = new WaterPlumeElement[MaxWaterElements];
    private int _activeWaterCount;
    private int _waterEvictCursor;

    // 3D open-cone / lathed hydrodynamic spire pool (modes 0, 1, 4).
    private ShaderMaterial? _water3dMaterial;
    private MultiMesh? _water3dMm;
    private Rid _water3dMmRid;
    private MultiMeshInstance3D? _water3dNode;
    private float[] _water3dBuffer = Array.Empty<float>();

    // Crown vent billboard & concentric surface foam ring pool (modes 2, 3).
    private ShaderMaterial? _waterFlatMaterial;
    private MultiMesh? _waterFlatMm;
    private Rid _waterFlatMmRid;
    private MultiMeshInstance3D? _waterFlatNode;
    private float[] _waterFlatBuffer = Array.Empty<float>();

    public int VisibleWaterQuads { get; private set; }

    partial void EnsureWaterResources(Aabb bounds)
    {
        Shader waterShader = GD.Load<Shader>("res://assets/shaders/water_plume.gdshader");

        _water3dMaterial = new ShaderMaterial
        {
            Shader = waterShader,
            RenderPriority = 3,
        };
        _water3dMaterial.SetShaderParameter(Use3dSpireParam, true);
        _water3dBuffer = new float[MaxWater3dInstances * FloatsPerInstance];
        _water3dMm = CreateMultiMesh(
            MaxWater3dInstances,
            BuildLathedWaterSpireMesh(_water3dMaterial),
            bounds);
        _water3dMmRid = _water3dMm.GetRid();
        _water3dNode = CreateMultiMeshNode("DetonationWaterSpires3D", _water3dMm, bounds);
        AddChild(_water3dNode);

        _waterFlatMaterial = new ShaderMaterial
        {
            Shader = waterShader,
            RenderPriority = 3,
        };
        _waterFlatMaterial.SetShaderParameter(Use3dSpireParam, false);
        _waterFlatBuffer = new float[MaxWaterFlatInstances * FloatsPerInstance];
        _waterFlatMm = CreateMultiMesh(
            MaxWaterFlatInstances,
            new QuadMesh { Size = Vector2.One, Material = _waterFlatMaterial },
            bounds);
        _waterFlatMmRid = _waterFlatMm.GetRid();
        _waterFlatNode = CreateMultiMeshNode("DetonationWaterFoamAndCrown", _waterFlatMm, bounds);
        AddChild(_waterFlatNode);
    }

    partial void ResetWaterPlumes()
    {
        _activeWaterCount = 0;
        _waterEvictCursor = 0;
        VisibleWaterQuads = 0;
        HidePool(_water3dMm, _water3dNode);
        HidePool(_waterFlatMm, _waterFlatNode);
    }

    partial void SpawnWaterBurstPartial(int slotIdx, in DetonationSlot s)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        if (!p.IsWater) return;

        float colH = Math.Max(8.0f, (float)p.WaterColumnHeightM);
        float foamR = Math.Max(6.0f, (float)p.WaterFoamRadiusM);
        float c = (float)Math.Max(p.CubeRootYield, 0.8);

        // 1. Soft 3D base spray dome (mode = 0).
        PushWaterElement(slotIdx, Vector3.Zero, mode: 0.0f,
            lifetime: Math.Clamp(2.0f + 0.36f * c, 2.0f, 4.5f),
            azimuth: NextFloat() * Mathf.Tau,
            peakHeight: colH * 0.24f, radius: foamR * 0.56f, opacity: 0.72f, delaySec: 0.0f);

        // 2. Irregular multi-jet 3D lathed water spires (5 staggered columns at varied heights & radii)
        //    so the geyser reads as erupting seawater instead of a single hollow geometric cone.
        float spireLife = Math.Clamp(5.4f + 0.58f * c, 4.6f, 11.0f);
        float spireBaseR = Math.Clamp(colH * 0.13f, 1.8f, 16.0f);
        PushWaterElement(slotIdx, Vector3.Zero, mode: 1.0f,
            lifetime: spireLife,
            azimuth: NextFloat() * Mathf.Tau,
            peakHeight: colH * 1.02f, radius: spireBaseR * 0.92f, opacity: 0.88f, delaySec: 0.0f);
        for (int j = 0; j < 4; j++)
        {
            float az = j * (Mathf.Tau * 0.25f) + NextFloat() * 0.65f;
            (float sa, float ca) = MathF.SinCos(az);
            float offR = spireBaseR * (0.28f + NextFloat() * 0.42f);
            float hMul = 0.58f + NextFloat() * 0.38f;
            PushWaterElement(slotIdx, new Vector3(ca * offR, 0.0f, sa * offR), mode: 1.0f,
                lifetime: spireLife * (0.78f + NextFloat() * 0.24f),
                azimuth: az + NextFloat() * 1.2f,
                peakHeight: colH * hMul,
                radius: spireBaseR * (0.72f + NextFloat() * 0.48f),
                opacity: 0.68f + NextFloat() * 0.18f,
                delaySec: 0.02f + NextFloat() * 0.12f);
        }

        // 3. Parabolic falling droplet curtains fanning outward from spire crown (mode = 4).
        PushWaterElement(slotIdx, Vector3.Zero, mode: 4.0f,
            lifetime: spireLife * 0.96f,
            azimuth: NextFloat() * Mathf.Tau,
            peakHeight: colH * 0.84f, radius: spireBaseR * 1.38f, opacity: 0.70f, delaySec: 0.12f);
        PushWaterElement(slotIdx, Vector3.Zero, mode: 4.0f,
            lifetime: spireLife * 1.06f,
            azimuth: NextFloat() * Mathf.Tau,
            peakHeight: colH * 0.62f, radius: spireBaseR * 1.85f, opacity: 0.56f, delaySec: 0.26f);

        // 4. Brief dark aerated gas/spray vent at the crown (mode = 2).
        PushWaterElement(slotIdx, Vector3.Zero, mode: 2.0f,
            lifetime: Math.Clamp(1.1f + 0.16f * c, 1.0f, 2.4f),
            azimuth: 0.0f,
            peakHeight: colH * 0.92f, radius: Math.Clamp(colH * 0.26f, 4.0f, 36.0f), opacity: 0.52f, delaySec: 0.0f);

        // 5. Persistent concentric expanding white surface foam rings (mode = 3).
        float foamLife = Math.Max(12.0f, (float)p.WaterFoamLifeSec);
        PushWaterElement(slotIdx, Vector3.Zero, mode: 3.0f,
            lifetime: foamLife,
            azimuth: 0.0f,
            peakHeight: 0.0f, radius: foamR * 2.15f, opacity: 0.78f, delaySec: 0.0f);
        PushWaterElement(slotIdx, Vector3.Zero, mode: 3.0f,
            lifetime: foamLife * 0.72f,
            azimuth: 0.0f,
            peakHeight: 0.0f, radius: foamR * 1.38f, opacity: 0.60f, delaySec: 0.42f);

        // 6. Volumetric churning white mist & sea-spray billows inside the core & base surge so
        //    the water column reads as dense turbulent seawater rather than a hollow cone.
        SpawnWaterSprayPlumeBillows(slotIdx, colH, foamR, spireBaseR, spireLife);
    }

    private void SpawnWaterSprayPlumeBillows(int slotIdx, float colH, float foamR, float spireBaseR, float spireLife)
    {
        // Dense vertical spray billows churning up through the hollow core & cresting into droplets.
        int coreBillows = 16;
        for (int i = 0; i < coreBillows; i++)
        {
            float frac = i / (float)coreBillows;
            float az = NextFloat() * Mathf.Tau;
            (float sa, float ca) = MathF.SinCos(az);
            float r = spireBaseR * (0.10f + NextFloat() * 0.68f);
            float riseSpd = colH * (0.48f + NextFloat() * 0.56f) / Math.Max(spireLife * 0.34f, 1.2f);
            float startS = Math.Clamp(spireBaseR * (0.85f + NextFloat() * 0.75f), 2.5f, 18.0f);
            SpawnPlume(
                slotIdx,
                new Vector3(ca * r, 0.8f + frac * colH * 0.16f, sa * r),
                new Vector3(ca * riseSpd * 0.14f, riseSpd, sa * riseSpd * 0.14f),
                lifetime: spireLife * (0.52f + NextFloat() * 0.38f),
                startScale: startS,
                endScale: startS * (1.85f + NextFloat() * 0.55f),
                drag: 0.92f,
                buoyancy: -5.8f,
                curlFreq: 0.85f + NextFloat() * 0.55f,
                curlAmp: Math.Max(0.4f, spireBaseR * 0.12f),
                kind: 1.0f,
                opacity: 0.68f + NextFloat() * 0.20f,
                SeaSprayTint,
                isCap: false);
        }

        // Rolling white base-surge mist around the waterline (feathers base foam with zero hard rim).
        int baseMist = 12;
        for (int i = 0; i < baseMist; i++)
        {
            float az = i * (Mathf.Tau / baseMist) + NextFloat() * 0.35f;
            (float sa, float ca) = MathF.SinCos(az);
            float r = foamR * (0.18f + NextFloat() * 0.42f);
            float outSpd = foamR * (0.28f + NextFloat() * 0.24f);
            float startS = Math.Clamp(foamR * (0.34f + NextFloat() * 0.22f), 2.8f, 18.0f);
            SpawnPlume(
                slotIdx,
                new Vector3(ca * r, 0.5f + NextFloat() * 1.4f, sa * r),
                new Vector3(ca * outSpd, 1.2f + NextFloat() * 1.8f, sa * outSpd),
                lifetime: Math.Clamp(2.8f + NextFloat() * 2.2f, 2.4f, 5.5f),
                startScale: startS,
                endScale: startS * 2.05f,
                drag: 1.65f,
                buoyancy: -1.8f,
                curlFreq: 0.65f + NextFloat() * 0.45f,
                curlAmp: 0.45f,
                kind: 1.0f,
                opacity: 0.56f + NextFloat() * 0.18f,
                SeaSprayTint,
                isCap: false);
        }
    }

    /// <summary>Spawns a compact secondary water splash when a tumbling 3D debris chunk impacts water.</summary>
    internal void SpawnChunkWaterSplash(int slotIdx, Vector3 localPos, float scale)
    {
        float h = Math.Clamp(scale * 3.4f, 3.0f, 14.0f);
        float r = Math.Clamp(scale * 0.95f, 0.9f, 4.2f);
        PushWaterElement(slotIdx, new Vector3(localPos.X, 0.0f, localPos.Z), mode: 1.0f,
            lifetime: 1.5f + NextFloat() * 0.8f,
            azimuth: NextFloat() * Mathf.Tau,
            peakHeight: h, radius: r, opacity: 0.72f, delaySec: 0.0f);
        PushWaterElement(slotIdx, new Vector3(localPos.X, 0.0f, localPos.Z), mode: 3.0f,
            lifetime: 4.0f + NextFloat() * 2.5f,
            azimuth: 0.0f,
            peakHeight: 0.0f, radius: r * 4.5f, opacity: 0.60f, delaySec: 0.0f);
    }

    private void PushWaterElement(
        int slotIdx, Vector3 localOffset, float mode, float lifetime, float azimuth,
        float peakHeight, float radius, float opacity, float delaySec)
    {
        int idx;
        if (_activeWaterCount < MaxWaterElements)
        {
            idx = _activeWaterCount++;
        }
        else
        {
            idx = _waterEvictCursor;
            _waterEvictCursor = (_waterEvictCursor + 1) % MaxWaterElements;
        }

        _waterElements[idx] = new WaterPlumeElement
        {
            SlotIndex = slotIdx,
            LocalOffset = localOffset,
            Age = -delaySec,
            Lifetime = lifetime,
            Mode = mode,
            Azimuth = azimuth,
            PeakHeight = peakHeight,
            Radius = radius,
            Seed = NextFloat(),
            Opacity = opacity,
        };
    }

    partial void UpdateWaterPlumes(float dt, float sunElev, int activeSlots)
    {
        if (_water3dMm is null || _water3dNode is null || _waterFlatMm is null || _waterFlatNode is null)
        {
            return;
        }

        if (_activeWaterCount <= 0 || activeSlots <= 0)
        {
            _activeWaterCount = 0;
            VisibleWaterQuads = 0;
            HidePool(_water3dMm, _water3dNode);
            HidePool(_waterFlatMm, _waterFlatNode);
            return;
        }

        int vis3d = 0;
        int visFlat = 0;
        for (int i = _activeWaterCount - 1; i >= 0; i--)
        {
            ref WaterPlumeElement el = ref _waterElements[i];
            el.Age += dt;
            int slotIdx = el.SlotIndex;
            if (el.Age >= el.Lifetime || (uint)slotIdx >= (uint)_maxSlotsBudget || !_slots[slotIdx].Active)
            {
                _waterElements[i] = _waterElements[--_activeWaterCount];
                continue;
            }
            if (el.Age < 0.0f) continue;

            ref readonly DetonationSlot s = ref _slots[slotIdx];
            float normAge = Math.Clamp(el.Age / el.Lifetime, 0.0f, 1.0f);
            Vector3 anchor = s.BasePos
                + s.EastAxis * el.LocalOffset.X
                + s.NorthAxis * el.LocalOffset.Z;

            if (el.Mode < 0.5f)
            {
                if (vis3d < MaxWater3dInstances)
                {
                    float h = el.PeakHeight * MathF.Sin(Math.Clamp(normAge * 1.15f, 0.0f, 1.0f) * Mathf.Pi * 0.5f)
                        * (1.0f - normAge * 0.30f);
                    float r = el.Radius * Mathf.Lerp(0.45f, 1.25f, MathF.Sqrt(normAge));
                    WriteInstance(_water3dBuffer, ref vis3d, anchor,
                        s.EastAxis * r, s.UpAxis * Math.Max(0.5f, h), -s.NorthAxis * r,
                        1.0f, 1.0f, 1.0f, 1.0f, normAge, 0.0f, el.Seed, el.Opacity);
                }
            }
            else if (el.Mode < 1.5f)
            {
                if (vis3d < MaxWater3dInstances)
                {
                    float riseCurve = normAge < 0.32f
                        ? 1.0f - MathF.Pow(1.0f - normAge / 0.32f, 2.4f)
                        : Math.Max(0.16f, 1.0f - MathF.Pow((normAge - 0.32f) / 0.68f, 1.55f) * 0.78f);
                    float h = Math.Max(0.8f, el.PeakHeight * riseCurve);
                    float r = el.Radius * (0.85f + normAge * 0.62f);
                    (float sa, float ca) = MathF.SinCos(el.Azimuth);
                    Vector3 bx = (s.EastAxis * ca + s.NorthAxis * sa) * r;
                    Vector3 bz = (-s.EastAxis * sa + s.NorthAxis * ca) * -r;
                    WriteInstance(_water3dBuffer, ref vis3d, anchor,
                        bx, s.UpAxis * h, bz,
                        1.0f, 1.0f, 1.0f, 1.0f, normAge, 1.0f, el.Seed, el.Opacity);
                }
            }
            else if (el.Mode > 3.5f)
            {
                if (vis3d < MaxWater3dInstances)
                {
                    float arc = MathF.Sin(Math.Clamp(normAge * 1.10f, 0.0f, 1.0f) * Mathf.Pi * 0.5f)
                        * (1.0f - normAge * normAge * 0.65f);
                    float h = Math.Max(0.8f, el.PeakHeight * arc);
                    float r = el.Radius * (0.72f + normAge * 1.15f);
                    (float sa, float ca) = MathF.SinCos(el.Azimuth);
                    Vector3 bx = (s.EastAxis * ca + s.NorthAxis * sa) * r;
                    Vector3 bz = (-s.EastAxis * sa + s.NorthAxis * ca) * -r;
                    WriteInstance(_water3dBuffer, ref vis3d, anchor,
                        bx, s.UpAxis * h, bz,
                        1.0f, 1.0f, 1.0f, 1.0f, normAge, 4.0f, el.Seed, el.Opacity);
                }
            }
            else if (el.Mode < 2.5f)
            {
                if (visFlat < MaxWaterFlatInstances)
                {
                    float h = el.PeakHeight * Mathf.Lerp(0.65f, 1.12f, MathF.Sqrt(normAge));
                    float w = el.Radius * Mathf.Lerp(0.55f, 1.45f, normAge);
                    Vector3 pos = anchor + s.UpAxis * h;
                    WriteInstance(_waterFlatBuffer, ref visFlat, pos,
                        new Vector3(w, 0.0f, 0.0f), new Vector3(0.0f, w, 0.0f), new Vector3(0.0f, 0.0f, w),
                        1.0f, 1.0f, 1.0f, 1.0f, normAge, 2.0f, el.Seed, el.Opacity);
                }
            }
            else
            {
                if (visFlat < MaxWaterFlatInstances)
                {
                    float dia = el.Radius * Mathf.Lerp(0.28f, 1.48f, MathF.Pow(normAge, 0.36f));
                    Vector3 pos = anchor + s.UpAxis * 0.16f;
                    WriteInstance(_waterFlatBuffer, ref visFlat, pos,
                        s.EastAxis * dia, s.NorthAxis * dia, s.UpAxis,
                        1.0f, 1.0f, 1.0f, 1.0f, normAge, 3.0f, el.Seed, el.Opacity);
                }
            }
        }

        VisibleWaterQuads = vis3d + visFlat;
        CommitPoolFast(_water3dMm, _water3dMmRid, _water3dNode, _water3dBuffer, vis3d);
        CommitPoolFast(_waterFlatMm, _waterFlatMmRid, _waterFlatNode, _waterFlatBuffer, visFlat);
    }

    private void UpdateWaterAtmosphereUniforms(
        Vector3 sunDir, Color sunCol, float sunEn, float sunEnRef, float ambEn,
        float hdrScale, float reduceFlashes, Color skyHor, Color skyTop)
    {
        ApplyAtmosphereContractUniforms(_water3dMaterial, sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, reduceFlashes, skyHor, skyTop, hasEmissiveControls: false);
        ApplyAtmosphereContractUniforms(_waterFlatMaterial, sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, reduceFlashes, skyHor, skyTop, hasEmissiveControls: false);
    }

    /// <summary>
    /// Builds a smooth, softly crowned unit-height (<c>Y in [0..1]</c>) 3D lathed hydrodynamic
    /// water spire mesh (<c>heightRings=14, radialSegs=32</c>) with tapered crown (no sharp horns).
    /// </summary>
    private static ArrayMesh BuildLathedWaterSpireMesh(Material material)
    {
        const int heightRings = 14;
        const int radialSegs = 32;
        int vertCount = (heightRings + 1) * (radialSegs + 1);
        var verts = new Vector3[vertCount];
        var norms = new Vector3[vertCount];
        var uvs = new Vector2[vertCount];

        int vi = 0;
        for (int r = 0; r <= heightRings; r++)
        {
            float along = r / (float)heightRings;
            // Broad turbulent base -> tapering jet -> rounded soft plume crown (eliminates open-cone spikes).
            float crownTaper = along > 0.78f ? (1.0f - ((along - 0.78f) / 0.22f) * 0.58f) : 1.0f;
            float profileR = (Mathf.Lerp(1.0f, 0.52f, MathF.Pow(along, 0.62f))
                + MathF.Sin(along * Mathf.Pi) * 0.14f) * crownTaper;
            float slopeY = along > 0.78f ? 0.65f : 0.26f;
            for (int s = 0; s <= radialSegs; s++)
            {
                float u = s / (float)radialSegs;
                (float sa, float ca) = MathF.SinCos(u * Mathf.Tau);
                verts[vi] = new Vector3(ca * profileR, along, sa * profileR);
                norms[vi] = new Vector3(ca, slopeY, sa).Normalized();
                uvs[vi] = new Vector2(u, 1.0f - along);
                vi++;
            }
        }

        int stride = radialSegs + 1;
        var indices = new int[heightRings * radialSegs * 6];
        int ii = 0;
        for (int r = 0; r < heightRings; r++)
        {
            for (int s = 0; s < radialSegs; s++)
            {
                int a = r * stride + s;
                int b = a + 1;
                int c = a + stride;
                int d = c + 1;
                indices[ii++] = a; indices[ii++] = c; indices[ii++] = b;
                indices[ii++] = b; indices[ii++] = c; indices[ii++] = d;
            }
        }

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = verts;
        arrays[(int)Mesh.ArrayType.Normal] = norms;
        arrays[(int)Mesh.ArrayType.TexUV] = uvs;
        arrays[(int)Mesh.ArrayType.Index] = indices;

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        mesh.SurfaceSetMaterial(0, material);
        return mesh;
    }
}
