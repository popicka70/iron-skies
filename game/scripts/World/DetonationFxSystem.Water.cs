using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxWaterQuads = 256;

    private struct WaterPlumeElement
    {
        public bool Active;
        public int SlotIndex;
        public float Age;
        public float Lifetime;
        public float Mode; // 0 = base dome, 1 = spire sheet, 2 = crown gas vent, 3 = foam ring
        public float RadialOffset;
        public float Azimuth;
        public float PeakHeight;
        public float Width;
        public float Seed;
        public float Opacity;
    }

    private readonly WaterPlumeElement[] _waterElements = new WaterPlumeElement[MaxWaterQuads];
    private int _waterCursor;

    private ShaderMaterial? _waterMaterial;
    private MultiMesh? _waterMm;
    private MultiMeshInstance3D? _waterNode;
    private float[] _waterBuffer = Array.Empty<float>();

    public int VisibleWaterQuads { get; private set; }

    partial void EnsureWaterResources(Aabb bounds)
    {
        _waterMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/water_plume.gdshader"),
            RenderPriority = 3,
        };
        _waterBuffer = new float[MaxWaterQuads * FloatsPerInstance];
        _waterMm = CreateMultiMesh(
            MaxWaterQuads,
            new QuadMesh { Size = Vector2.One, Material = _waterMaterial },
            bounds);
        _waterNode = CreateMultiMeshNode("DetonationWaterPlumes", _waterMm, bounds);
        AddChild(_waterNode);
    }

    partial void ResetWaterPlumes()
    {
        Array.Clear(_waterElements);
        _waterCursor = 0;
        VisibleWaterQuads = 0;
        if (_waterMm is not null) _waterMm.VisibleInstanceCount = 0;
        if (_waterNode is not null) _waterNode.Visible = false;
    }

    partial void SpawnWaterBurstPartial(int slotIdx, in DetonationSlot s)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        if (!p.IsWater) return;

        float colH = Math.Max(8.0f, (float)p.WaterColumnHeightM);
        float foamR = Math.Max(6.0f, (float)p.WaterFoamRadiusM);
        float c = (float)Math.Max(p.CubeRootYield, 0.8);

        // 1. Base spray dome (mode = 0).
        PushWaterElement(slotIdx, mode: 0.0f, lifetime: Math.Clamp(1.8f + 0.35f * c, 1.8f, 4.2f),
            radialOffset: 0.0f, azimuth: 0.0f, peakHeight: colH * 0.24f, width: foamR * 1.1f, opacity: 0.78f);

        // 2. Hollow aerated white water spire sheets (mode = 1): 8 overlapping vertical sheets.
        for (int i = 0; i < 8; i++)
        {
            float az = i * (Mathf.Tau / 8.0f) + NextFloat() * 0.35f;
            float rOff = Math.Clamp(c * 0.75f, 0.6f, 9.0f) * (0.4f + NextFloat() * 0.6f);
            float hMul = 0.78f + NextFloat() * 0.32f;
            PushWaterElement(slotIdx, mode: 1.0f, lifetime: Math.Clamp(5.2f + 0.55f * c, 4.5f, 10.5f),
                radialOffset: rOff, azimuth: az, peakHeight: colH * hMul,
                width: Math.Clamp(colH * (0.20f + NextFloat() * 0.12f), 3.0f, 38.0f),
                opacity: 0.82f + NextFloat() * 0.14f);
        }

        // 3. Brief dark aerated gas/spray vent at the crown (mode = 2).
        PushWaterElement(slotIdx, mode: 2.0f, lifetime: Math.Clamp(1.1f + 0.16f * c, 1.0f, 2.4f),
            radialOffset: 0.0f, azimuth: 0.0f, peakHeight: colH * 0.92f,
            width: Math.Clamp(colH * 0.30f, 4.0f, 42.0f), opacity: 0.62f);

        // 4. Persistent concentric white surface foam ring (mode = 3).
        PushWaterElement(slotIdx, mode: 3.0f, lifetime: Math.Max(12.0f, (float)p.WaterFoamLifeSec),
            radialOffset: 0.0f, azimuth: 0.0f, peakHeight: 0.0f, width: foamR * 2.2f, opacity: 0.86f);
    }

    private void PushWaterElement(
        int slotIdx, float mode, float lifetime, float radialOffset, float azimuth,
        float peakHeight, float width, float opacity)
    {
        int idx = _waterCursor;
        _waterCursor = (_waterCursor + 1) % MaxWaterQuads;
        _waterElements[idx] = new WaterPlumeElement
        {
            Active = true,
            SlotIndex = slotIdx,
            Age = 0.0f,
            Lifetime = lifetime,
            Mode = mode,
            RadialOffset = radialOffset,
            Azimuth = azimuth,
            PeakHeight = peakHeight,
            Width = width,
            Seed = NextFloat(),
            Opacity = opacity,
        };
    }

    partial void UpdateWaterPlumes(float dt, float sunElev, int activeSlots)
    {
        if (_waterMm is null || _waterNode is null) return;
        if (activeSlots <= 0)
        {
            VisibleWaterQuads = 0;
            if (_waterNode.Visible)
            {
                _waterMm.VisibleInstanceCount = 0;
                _waterNode.Visible = false;
            }
            return;
        }

        int visible = 0;
        for (int i = 0; i < _waterElements.Length; i++)
        {
            ref WaterPlumeElement el = ref _waterElements[i];
            if (!el.Active) continue;

            el.Age += dt;
            int slotIdx = el.SlotIndex;
            if (el.Age >= el.Lifetime || (uint)slotIdx >= (uint)_maxSlotsBudget || !_slots[slotIdx].Active)
            {
                el.Active = false;
                continue;
            }

            ref readonly DetonationSlot s = ref _slots[slotIdx];
            float normAge = Math.Clamp(el.Age / el.Lifetime, 0.0f, 1.0f);

            if (el.Mode < 0.5f)
            {
                // Base spray dome swells rapidly and slumps back.
                float h = el.PeakHeight * MathF.Sin(Math.Clamp(normAge * 1.15f, 0.0f, 1.0f) * Mathf.Pi * 0.5f)
                    * (1.0f - normAge * 0.35f);
                float w = el.Width * Mathf.Lerp(0.45f, 1.18f, MathF.Pow(normAge, 0.45f));
                Vector3 pos = s.BasePos + s.UpAxis * (h * 0.42f);
                WriteInstance(_waterBuffer, ref visible, pos,
                    new Vector3(w, 0.0f, 0.0f), new Vector3(0.0f, h, 0.0f), new Vector3(0.0f, 0.0f, w),
                    1.0f, 1.0f, 1.0f, 1.0f, normAge, 0.0f, el.Seed, el.Opacity);
            }
            else if (el.Mode < 1.5f)
            {
                // Hollow spire shoots upward rapidly (0..0.34), then falls under gravity (0.34..1.0).
                float riseCurve = normAge < 0.34f
                    ? 1.0f - MathF.Pow(1.0f - normAge / 0.34f, 2.4f)
                    : Math.Max(0.18f, 1.0f - MathF.Pow((normAge - 0.34f) / 0.66f, 1.55f) * 0.78f);
                float h = el.PeakHeight * riseCurve;
                float spread = el.RadialOffset * (1.0f + normAge * 1.35f);
                float w = el.Width * (1.0f + normAge * 0.72f);
                Vector3 pos = s.BasePos
                    + s.EastAxis * (MathF.Cos(el.Azimuth) * spread)
                    + s.NorthAxis * (MathF.Sin(el.Azimuth) * spread)
                    + s.UpAxis * (h * 0.5f);
                WriteInstance(_waterBuffer, ref visible, pos,
                    new Vector3(w, 0.0f, 0.0f), s.UpAxis * h, new Vector3(0.0f, 0.0f, w),
                    1.0f, 1.0f, 1.0f, 1.0f, normAge, 1.0f, el.Seed, el.Opacity);
            }
            else if (el.Mode < 2.5f)
            {
                // Crown gas vent rises slightly above spire top.
                float h = el.PeakHeight * Mathf.Lerp(0.65f, 1.12f, MathF.Pow(normAge, 0.55f));
                float w = el.Width * Mathf.Lerp(0.55f, 1.45f, normAge);
                Vector3 pos = s.BasePos + s.UpAxis * h;
                WriteInstance(_waterBuffer, ref visible, pos,
                    new Vector3(w, 0.0f, 0.0f), new Vector3(0.0f, w, 0.0f), new Vector3(0.0f, 0.0f, w),
                    1.0f, 1.0f, 1.0f, 1.0f, normAge, 2.0f, el.Seed, el.Opacity);
            }
            else
            {
                // Concentric surface foam ring aligned with local tangent plane at +0.16 m.
                float dia = el.Width * Mathf.Lerp(0.32f, 1.38f, MathF.Pow(normAge, 0.36f));
                Vector3 pos = s.BasePos + s.UpAxis * 0.16f;
                WriteInstance(_waterBuffer, ref visible, pos,
                    s.EastAxis * dia, s.NorthAxis * dia, s.UpAxis,
                    1.0f, 1.0f, 1.0f, 1.0f, normAge, 3.0f, el.Seed, el.Opacity);
            }
        }

        VisibleWaterQuads = visible;
        CommitPool(_waterMm, _waterNode, _waterBuffer, visible);
    }

    partial void UpdateWaterSunUniforms(Vector3 sunDir, Color sunCol, float sunEn, Color skyHor, Color skyTop)
    {
        if (_waterMaterial is null) return;
        _waterMaterial.SetShaderParameter(SunDirParam, sunDir);
        _waterMaterial.SetShaderParameter(SunColorParam, sunCol);
        _waterMaterial.SetShaderParameter(SunEnergyParam, sunEn);
        _waterMaterial.SetShaderParameter(SkyHorizonParam, skyHor);
        _waterMaterial.SetShaderParameter(SkyTopParam, skyTop);
    }
}
