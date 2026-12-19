using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxShockwaveQuads = 64;

    private ShaderMaterial? _shockMaterial;
    private MultiMesh? _shockMm;
    private MultiMeshInstance3D? _shockNode;
    private float[] _shockBuffer = Array.Empty<float>();

    public int VisibleShockwaveQuads { get; private set; }

    partial void EnsureShockwaveResources(Aabb bounds)
    {
        _shockMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/blast_shockwave.gdshader"),
            RenderPriority = 3,
        };
        _shockBuffer = new float[MaxShockwaveQuads * FloatsPerInstance];
        _shockMm = CreateMultiMesh(
            MaxShockwaveQuads,
            new QuadMesh { Size = Vector2.One, Material = _shockMaterial },
            bounds);
        _shockNode = CreateMultiMeshNode("DetonationShockwaves", _shockMm, bounds);
        AddChild(_shockNode);
    }

    partial void ResetShockwaves()
    {
        VisibleShockwaveQuads = 0;
        if (_shockMm is not null) _shockMm.VisibleInstanceCount = 0;
        if (_shockNode is not null) _shockNode.Visible = false;
    }

    partial void UpdateShockwaves(int activeSlots, float sunElev)
    {
        if (activeSlots <= 0 || _shockMm is null || _shockNode is null)
        {
            VisibleShockwaveQuads = 0;
            if (_shockNode is { Visible: true })
            {
                _shockMm!.VisibleInstanceCount = 0;
                _shockNode.Visible = false;
            }
            return;
        }

        float nightBoost = 0.6f * CombatLightingModel.ComputeNightFactor(sunElev);
        int count = 0;
        for (int i = 0; i < _maxSlotsBudget && count < MaxShockwaveQuads; i++)
        {
            ref readonly DetonationSlot s = ref _slots[i];
            if (!s.Active) continue;
            ref readonly DetonationFxProfile p = ref s.Profile;

            // Mode 2: Spherical actinic detonation flash + turbulent HE fireball core.
            if (p.FlashDurationSec > 0.0 && s.Age < p.FlashDurationSec * 2.4 && count < MaxShockwaveQuads)
            {
                float fFrac = (float)(s.Age / (p.FlashDurationSec * 2.4));
                float size = (float)Math.Max(p.FireballDiameterM * 1.45, p.FlashRadiusM * 0.28)
                    * Mathf.Lerp(0.72f, 1.32f, MathF.Pow(fFrac, 0.72f));
                float intensity = (1.0f - fFrac * 0.55f) * (1.0f + nightBoost) * 1.25f;
                Vector3 pos = s.BasePos + s.UpAxis * (size * 0.34f);
                WriteInstance(
                    _shockBuffer, ref count, pos,
                    new Vector3(size, 0.0f, 0.0f),
                    new Vector3(0.0f, size, 0.0f),
                    new Vector3(0.0f, 0.0f, size),
                    (float)p.FlashRgb.R, (float)p.FlashRgb.G, (float)p.FlashRgb.B, 1.0f,
                    fFrac, 2.0f, s.Seed, Math.Clamp(intensity, 0.0f, 2.4f));
            }

            // Mode 0: Ground-aligned expanding Mach-stem dust scour ring (skip on water, where foam ring handles surface).
            if (!p.IsWater && p.ShockwaveScourRadiusM > 0.5 && p.ShockwaveDurationSec > 0.0 && s.Age < p.ShockwaveDurationSec && count < MaxShockwaveQuads)
            {
                float normAge = (float)(s.Age / p.ShockwaveDurationSec);
                float curR = (float)DetonationFxModel.ComputeShockwaveRadiusAt(in p, s.Age);
                float dia = Math.Max(2.0f, curR * 2.0f);
                Vector3 pos = s.BasePos + s.UpAxis * 0.42f;
                WriteInstance(
                    _shockBuffer, ref count, pos,
                    s.EastAxis * dia,
                    s.NorthAxis * dia,
                    s.UpAxis,
                    (float)p.DustLit.R, (float)p.DustLit.G, (float)p.DustLit.B, 1.0f,
                    normAge, 0.0f, s.Seed, p.IsFuelFire ? 0.35f : 0.78f);
            }

            // Mode 1: Humidity-gated Wilson condensation cloud dome (Medium+ quality).
            if (_enableWilsonDome
                && p.WilsonCloudOpacity > 0.01
                && p.WilsonCloudDurationSec > 0.0
                && s.Age < p.WilsonCloudDurationSec
                && count < MaxShockwaveQuads)
            {
                float normAge = (float)(s.Age / p.WilsonCloudDurationSec);
                float r = (float)(p.WilsonCloudRadiusM * Math.Pow(Math.Max(normAge, 0.02f), 0.40));
                float dia = Math.Max(4.0f, r * 2.0f);
                Vector3 pos = s.BasePos + s.UpAxis * (r * 0.18f);
                WriteInstance(
                    _shockBuffer, ref count, pos,
                    new Vector3(dia, 0.0f, 0.0f),
                    new Vector3(0.0f, dia, 0.0f),
                    new Vector3(0.0f, 0.0f, dia),
                    0.96f, 0.98f, 1.0f, 1.0f,
                    normAge, 1.0f, s.Seed, (float)p.WilsonCloudOpacity);
            }
        }

        VisibleShockwaveQuads = count;
        CommitPool(_shockMm, _shockNode, _shockBuffer, count);
    }

    partial void UpdateShockwaveSunUniforms(Vector3 sunDir, Color sunCol, float sunEn, Color skyHor, Color skyTop)
    {
        if (_shockMaterial is null) return;
        _shockMaterial.SetShaderParameter(SunDirParam, sunDir);
        _shockMaterial.SetShaderParameter(SunColorParam, sunCol);
        _shockMaterial.SetShaderParameter(SunEnergyParam, sunEn);
        _shockMaterial.SetShaderParameter(SkyHorizonParam, skyHor);
        _shockMaterial.SetShaderParameter(SkyTopParam, skyTop);
    }
}
