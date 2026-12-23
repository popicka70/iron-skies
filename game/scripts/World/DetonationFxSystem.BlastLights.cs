using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxBlastBounceLights = 4;
    public const int MaxFlashLights = 8;
    private const double BlastLightUniformRefreshSec = 1.0 / 45.0;

    private static readonly StringName SunEnergyRefParam = new("sun_energy_ref");
    private static readonly StringName AmbientEnergyParam = new("ambient_energy");
    private static readonly StringName HdrEmissionScaleParam = new("hdr_emission_scale");
    private static readonly StringName ReduceFlashesParam = new("reduce_flashes");
    private static readonly StringName BlastLightPosRadParam = new("blast_light_pos_rad");
    private static readonly StringName BlastLightColEnergyParam = new("blast_light_col_energy");
    private static readonly StringName UseBakedAtlasParam = new("use_baked_atlas");
    private static readonly StringName FireballBillowAtlasParam = new("fireball_billow_atlas");
    private static readonly StringName FireballFlowAtlasParam = new("fireball_flow_atlas");
    private static readonly StringName Plume6WayPosAtlasParam = new("plume_6way_pos_atlas");
    private static readonly StringName Plume6WayNegAtlasParam = new("plume_6way_neg_atlas");
    private static readonly StringName WaterSpireAtlasParam = new("water_spire_atlas");
    private static readonly StringName CraterPomAlbedoParam = new("crater_pom_albedo");
    private static readonly StringName CraterPomHeightNormalParam = new("crater_pom_height_normal");
    private static readonly StringName CloudVolEnabledParam = new("cloud_vol_enabled");
    private static readonly StringName CloudVolTexParam = new("cloud_vol_tex");

    private const string AtlasBaseDir = "res://assets/vfx/explosions/";
    private readonly OmniLight3D?[] _lights = new OmniLight3D?[MaxFlashLights];
    private readonly Vector3[] _lightLastPos = new Vector3[MaxFlashLights];
    private readonly float[] _lightLastRange = new float[MaxFlashLights];
    private readonly int[] _lightSlotIdx = new int[MaxFlashLights];
    private readonly float[] _lightScore = new float[MaxFlashLights];
    private readonly float[] _lightTempK = new float[MaxFlashLights];
    private readonly float[] _lightRadiusM = new float[MaxFlashLights];
    private readonly Vector4[] _blastLightPosRad = new Vector4[MaxBlastBounceLights];
    private readonly Vector4[] _blastLightColEnergy = new Vector4[MaxBlastBounceLights];
    private bool _hadBlastBounceLastFrame;
    private int _lastActiveBounceCount;
    private double _lastBlastUniformPushSec = -10.0;
    private Texture2D? _volumetricCloudTex;
    private bool _volumetricCloudActive;
    private VolumetricCloudShadowBinding _cloudShadowBinding;
    private Texture2D? _texFireballBillow, _texFireballFlow, _texPlume6WayPos, _texPlume6WayNeg;
    private Texture2D? _texWaterSpire, _texCraterAlbedo, _texCraterHeightNormal;
    private float _reduceFlashes, _lastAppliedReduceFlashes = -1.0f;
    private float _lastAmbientEnergy = float.NaN, _lastHdrEmissionScale = float.NaN;

    /// <summary>Spec 0086 accessibility flash reduction clamp in <c>[0..1]</c>.</summary>
    public float ReduceFlashes
    {
        get => _reduceFlashes;
        set => _reduceFlashes = Math.Clamp(float.IsFinite(value) ? value : 0.0f, 0.0f, 1.0f);
    }

    public int ActiveBlastBounceLightCount { get; private set; }
    public bool HasBakedFireballAtlas => _texFireballBillow is not null && _texFireballFlow is not null;
    public bool HasBakedPlume6WayAtlas => HasBakedFireballAtlas && _texPlume6WayPos is not null && _texPlume6WayNeg is not null;
    public bool HasBakedWaterAtlas => _texWaterSpire is not null;
    public bool HasBakedCraterAtlas => _texCraterAlbedo is not null && _texCraterHeightNormal is not null;

    public void SetReduceFlashes(bool enabled) => ReduceFlashes = enabled ? 1.0f : 0.0f;
    public void SetReduceFlashes(float amount01) => ReduceFlashes = amount01;

    /// <summary>Exposes preallocated top-4 active blast bounce light arrays in RenderOrigin space (0 B).</summary>
    public void GetTopBlastLights(out Vector4[] posRad, out Vector4[] colEnergy)
    {
        posRad = _blastLightPosRad;
        colEnergy = _blastLightColEnergy;
    }

    /// <summary>Pushes current top-4 analytic blast bounce lights onto any external shader.</summary>
    public void ApplyBlastLightsToMaterial(ShaderMaterial? material)
    {
        if (material is null) return;
        material.SetShaderParameter(BlastLightPosRadParam, _blastLightPosRad);
        material.SetShaderParameter(BlastLightColEnergyParam, _blastLightColEnergy);
    }

    /// <summary>Physical Kelvin blackbody curve (4200 K -> 1000 K -> soot) returning linear RGB and HDR radiance.</summary>
    public static Color EvaluateBlackbodyLinear(float tempKelvin, out float hdrRadiance)
    {
        float t = Math.Clamp((tempKelvin - 950.0f) / 3250.0f, 0.0f, 1.0f);
        if (t <= 0.001f) { hdrRadiance = 0.0f; return Colors.Black; }

        static float Smooth(float e0, float e1, float x)
        {
            float u = Math.Clamp((x - e0) / Math.Max(e1 - e0, 1e-5f), 0.0f, 1.0f);
            return u * u * (3.0f - 2.0f * u);
        }

        Color chroma = new Color(1.00f, 0.13f, 0.012f)
            .Lerp(new Color(1.00f, 0.40f, 0.065f), Smooth(0.0f, 0.32f, t))
            .Lerp(new Color(1.00f, 0.72f, 0.34f), Smooth(0.28f, 0.68f, t))
            .Lerp(new Color(1.00f, 0.94f, 0.82f), Smooth(0.62f, 1.0f, t));
        hdrRadiance = Mathf.Lerp(0.28f, 16.5f, MathF.Pow(t, 2.85f));
        return chroma;
    }

    /// <summary>Computes ADR-0040 physical HDR emission scale against <see cref="SkyAtmosphereState"/>.</summary>
    public static float ComputeHdrEmissionScale(in SkyAtmosphereState state)
    {
        float sunRatio = Math.Clamp(state.DirectionalLightEnergy / Math.Max(SkyAtmosphereModel.MiddayLightEnergy, 0.05f), 0.05f, 2.2f);
        float nightBoost = Mathf.Lerp(1.0f, 1.45f, Math.Clamp(state.NightFactor, 0.0f, 1.0f));
        float overcastLift = Mathf.Lerp(1.0f, 1.18f, Math.Clamp(state.OvercastFactor, 0.0f, 1.0f));
        float dayAdapt = Mathf.Lerp(0.85f, 1.22f, Math.Clamp(sunRatio, 0.0f, 1.0f));
        return Math.Clamp(dayAdapt * nightBoost * overcastLift, 0.45f, 2.4f);
    }

    public void SetVolumetricCloudBuffer(Texture2D? cloudTex, bool active)
    {
        bool enable = active && cloudTex is not null;
        if (_volumetricCloudActive == enable && ReferenceEquals(_volumetricCloudTex, cloudTex)) return;
        _volumetricCloudTex = cloudTex;
        _volumetricCloudActive = enable;
        ApplyVolumetricCloudBufferToAllMaterials();
    }

    /// <summary>Propagates the live 2D GPU cloud shadow map onto all world-lit explosion materials.</summary>
    public void SetVolumetricCloudShadowMap(in VolumetricCloudShadowBinding binding, bool force = false)
    {
        if (!force && _cloudShadowBinding.IsEffectivelyEqual(in binding)) return;
        _cloudShadowBinding = binding;
        ApplyCloudShadowBindingToAllMaterials();
    }

    private void EnsureBlastLightResources()
    {
        for (int i = 0; i < MaxFlashLights; i++)
        {
            var light = new OmniLight3D
            {
                Name = $"DetonationFlashLight{i}", LightColor = new Color(1.0f, 0.86f, 0.56f),
                LightEnergy = 0.0f, OmniRange = 64.0f, OmniAttenuation = 1.45f,
                ShadowEnabled = false, Visible = false,
            };
            AddChild(light);
            _lights[i] = light;
            _lightLastPos[i] = new Vector3(float.NaN, 0.0f, 0.0f);
            _lightLastRange[i] = 64.0f;
        }
        LoadOptionalBakedAtlases();
        BindBakedAtlasesToAllMaterials();
        ApplyVolumetricCloudBufferToAllMaterials();
        ApplyCloudShadowBindingToAllMaterials();
        PushZeroBlastLightsToAllMaterials();
    }

    private void LoadOptionalBakedAtlases()
    {
        _texFireballBillow = TryLoadOptionalTexture(AtlasBaseDir + "fireball_billow_8x8.png");
        _texFireballFlow = TryLoadOptionalTexture(AtlasBaseDir + "fireball_flow_8x8.png");
        _texPlume6WayPos = TryLoadOptionalTexture(AtlasBaseDir + "plume_6way_pos_8x8.png");
        _texPlume6WayNeg = TryLoadOptionalTexture(AtlasBaseDir + "plume_6way_neg_8x8.png");
        _texWaterSpire = TryLoadOptionalTexture(AtlasBaseDir + "water_spire_8x8.png");
        _texCraterAlbedo = TryLoadOptionalTexture(AtlasBaseDir + "crater_pom_albedo.png");
        _texCraterHeightNormal = TryLoadOptionalTexture(AtlasBaseDir + "crater_pom_height_normal.png");
    }

    private static Texture2D? TryLoadOptionalTexture(string path) =>
        ResourceLoader.Exists(path) ? GD.Load<Texture2D>(path) : null;

    private void BindBakedAtlasesToAllMaterials()
    {
        if (_plumeMaterial is not null)
        {
            bool ok = HasBakedPlume6WayAtlas;
            if (ok)
            {
                _plumeMaterial.SetShaderParameter(FireballBillowAtlasParam, _texFireballBillow!);
                _plumeMaterial.SetShaderParameter(FireballFlowAtlasParam, _texFireballFlow!);
                _plumeMaterial.SetShaderParameter(Plume6WayPosAtlasParam, _texPlume6WayPos!);
                _plumeMaterial.SetShaderParameter(Plume6WayNegAtlasParam, _texPlume6WayNeg!);
            }
            _plumeMaterial.SetShaderParameter(UseBakedAtlasParam, ok);
        }
        if (_shockFlashMaterial is not null)
        {
            bool ok = HasBakedFireballAtlas;
            if (ok)
            {
                _shockFlashMaterial.SetShaderParameter(FireballBillowAtlasParam, _texFireballBillow!);
                _shockFlashMaterial.SetShaderParameter(FireballFlowAtlasParam, _texFireballFlow!);
            }
            _shockFlashMaterial.SetShaderParameter(UseBakedAtlasParam, ok);
        }
        BindWaterAtlas(_water3dMaterial);
        BindWaterAtlas(_waterFlatMaterial);
        if (_craterMaterial is not null)
        {
            bool ok = HasBakedCraterAtlas;
            if (ok)
            {
                _craterMaterial.SetShaderParameter(CraterPomAlbedoParam, _texCraterAlbedo!);
                _craterMaterial.SetShaderParameter(CraterPomHeightNormalParam, _texCraterHeightNormal!);
            }
            _craterMaterial.SetShaderParameter(UseBakedAtlasParam, ok);
        }
    }

    private void BindWaterAtlas(ShaderMaterial? mat)
    {
        if (mat is null) return;
        bool ok = HasBakedWaterAtlas;
        if (ok) mat.SetShaderParameter(WaterSpireAtlasParam, _texWaterSpire!);
        mat.SetShaderParameter(UseBakedAtlasParam, ok);
    }

    private void ApplyVolumetricCloudBufferToAllMaterials()
    {
        ApplyCloudOverlay(_plumeMaterial); ApplyCloudOverlay(_shockFlashMaterial);
        ApplyCloudOverlay(_shockScourMaterial); ApplyCloudOverlay(_shockDomeMaterial);
        ApplyCloudOverlay(_shockRefractFallbackMaterial); ApplyCloudOverlay(_debrisMaterial);
        ApplyCloudOverlay(_chunkMaterial); ApplyCloudOverlay(_water3dMaterial);
        ApplyCloudOverlay(_waterFlatMaterial); ApplyCloudOverlay(_craterMaterial);
    }

    private void ApplyCloudOverlay(ShaderMaterial? material)
    {
        if (material is null) return;
        material.SetShaderParameter(CloudVolEnabledParam, _volumetricCloudActive ? 1.0f : 0.0f);
        if (_volumetricCloudActive && _volumetricCloudTex is not null)
            material.SetShaderParameter(CloudVolTexParam, _volumetricCloudTex);
    }

    private void ApplyCloudShadowBindingToAllMaterials()
    {
        _cloudShadowBinding.ApplyTo(_plumeMaterial); _cloudShadowBinding.ApplyTo(_shockFlashMaterial);
        _cloudShadowBinding.ApplyTo(_shockScourMaterial); _cloudShadowBinding.ApplyTo(_shockDomeMaterial);
        _cloudShadowBinding.ApplyTo(_debrisMaterial); _cloudShadowBinding.ApplyTo(_chunkMaterial);
        _cloudShadowBinding.ApplyTo(_water3dMaterial); _cloudShadowBinding.ApplyTo(_waterFlatMaterial);
        _cloudShadowBinding.ApplyTo(_craterMaterial);
    }

    private void UpdateBlastLightsAndBounce(int activeSlots, in SkyAtmosphereState atmo)
    {
        if (activeSlots <= 0)
        {
            HideLights();
            ClearBlastBounceIfActive();
            return;
        }

        int lightBudget = Math.Clamp(_maxLightsBudget, 1, MaxFlashLights);
        int selected = 0;
        for (int s = 0; s < lightBudget; s++)
        {
            _lightSlotIdx[s] = -1;
            _lightScore[s] = 0.0f;
            _lightTempK[s] = 1000.0f;
            _lightRadiusM[s] = 0.0f;
        }

        float hdrScale = ComputeHdrEmissionScale(in atmo);
        float flashClamp = Mathf.Lerp(1.0f, 0.34f, _reduceFlashes);

        for (int i = 0; i < _maxSlotsBudget; i++)
        {
            ref readonly DetonationSlot slot = ref _slots[i];
            if (!slot.Active || slot.Profile.FlashPeakEnergy <= 0.0) continue;

            ref readonly DetonationFxProfile p = ref slot.Profile;
            double lightWindow = Math.Max(p.FlashDurationSec * 5.0, p.FireballDurationSec * 1.25);
            if (lightWindow <= 0.01 || slot.Age >= lightWindow) continue;

            float k = (float)(slot.Age / lightWindow);
            float peakK = p.IsThermite ? 4200.0f : (p.IsFuelFire ? 2850.0f : 4100.0f);
            float tempK = Mathf.Lerp(peakK, 1000.0f, MathF.Sqrt(k));
            EvaluateBlackbodyLinear(tempK, out float bbRad);

            float falloff = (1.0f - k) * (1.0f - k);
            float energy = (float)p.FlashPeakEnergy * falloff * hdrScale * flashClamp * Math.Clamp(bbRad / 8.5f, 0.12f, 2.2f);
            if (energy < 0.12f) continue;

            float radius = Math.Clamp(Math.Max((float)p.FlashRadiusM, (float)p.FireballDiameterM * 4.2f), 24.0f, 320.0f);
            int insertAt = selected < lightBudget ? selected++ : (energy > _lightScore[lightBudget - 1] ? lightBudget - 1 : -1);
            if (insertAt < 0) continue;

            while (insertAt > 0 && energy > _lightScore[insertAt - 1])
            {
                _lightSlotIdx[insertAt] = _lightSlotIdx[insertAt - 1];
                _lightScore[insertAt] = _lightScore[insertAt - 1];
                _lightTempK[insertAt] = _lightTempK[insertAt - 1];
                _lightRadiusM[insertAt] = _lightRadiusM[insertAt - 1];
                insertAt--;
            }
            _lightSlotIdx[insertAt] = i;
            _lightScore[insertAt] = energy;
            _lightTempK[insertAt] = tempK;
            _lightRadiusM[insertAt] = radius;
        }

        int activeOmni = 0;
        int activeBounce = Math.Min(selected, MaxBlastBounceLights);
        bool shouldRefreshUniforms = !_hadBlastBounceLastFrame
            || activeBounce != _lastActiveBounceCount
            || (_fxTime - _lastBlastUniformPushSec) >= BlastLightUniformRefreshSec;

        for (int l = 0; l < MaxFlashLights; l++)
        {
            OmniLight3D? light = _lights[l];
            if (l < selected)
            {
                ref readonly DetonationSlot slot = ref _slots[_lightSlotIdx[l]];
                Vector3 pos = slot.BasePos + slot.UpAxis * Math.Max(3.0f, (float)slot.Profile.FireballDiameterM * 0.45f);
                Color bbLin = EvaluateBlackbodyLinear(_lightTempK[l], out _);
                if (light is not null)
                {
                    if ((pos - _lightLastPos[l]).LengthSquared() > 0.04f || float.IsNaN(_lightLastPos[l].X))
                    {
                        light.Position = pos;
                        _lightLastPos[l] = pos;
                    }
                    if (MathF.Abs(_lightRadiusM[l] - _lightLastRange[l]) > 0.5f)
                    {
                        light.OmniRange = _lightRadiusM[l];
                        _lightLastRange[l] = _lightRadiusM[l];
                    }
                    if (shouldRefreshUniforms || !light.Visible)
                    {
                        light.LightColor = bbLin;
                        light.LightEnergy = Math.Clamp(_lightScore[l], 0.0f, 38.0f);
                    }
                    if (!light.Visible) light.Visible = true;
                    activeOmni++;
                }
                if (l < MaxBlastBounceLights)
                {
                    _blastLightPosRad[l] = new Vector4(pos.X, pos.Y, pos.Z, _lightRadiusM[l]);
                    _blastLightColEnergy[l] = new Vector4(bbLin.R, bbLin.G, bbLin.B, Math.Clamp(_lightScore[l] * 0.45f, 0.0f, 14.0f));
                }
            }
            else
            {
                if (light is { Visible: true }) { light.Visible = false; light.LightEnergy = 0.0f; }
                if (l < MaxBlastBounceLights) { _blastLightPosRad[l] = Vector4.Zero; _blastLightColEnergy[l] = Vector4.Zero; }
            }
        }

        ActiveLightCount = activeOmni;
        ActiveBlastBounceLightCount = activeBounce;
        if (activeBounce > 0)
        {
            if (shouldRefreshUniforms)
            {
                PushBlastLightsToVisibleMaterials();
                _lastBlastUniformPushSec = _fxTime;
                _lastActiveBounceCount = activeBounce;
            }
            _hadBlastBounceLastFrame = true;
        }
        else
        {
            ClearBlastBounceIfActive();
        }
    }

    private void HideLights()
    {
        if (ActiveLightCount == 0) return;
        for (int i = 0; i < MaxFlashLights; i++)
        {
            if (_lights[i] is { Visible: true } light) { light.Visible = false; light.LightEnergy = 0.0f; }
        }
        ActiveLightCount = 0;
    }

    private void ClearBlastBounceIfActive()
    {
        ActiveBlastBounceLightCount = 0;
        _lastActiveBounceCount = 0;
        if (!_hadBlastBounceLastFrame) return;
        _hadBlastBounceLastFrame = false;
        PushZeroBlastLightsToAllMaterials();
    }

    private void PushZeroBlastLightsToAllMaterials()
    {
        for (int i = 0; i < MaxBlastBounceLights; i++)
        {
            _blastLightPosRad[i] = Vector4.Zero;
            _blastLightColEnergy[i] = Vector4.Zero;
        }
        ApplyBlastLightsToMaterial(_plumeMaterial); ApplyBlastLightsToMaterial(_shockFlashMaterial);
        ApplyBlastLightsToMaterial(_shockScourMaterial); ApplyBlastLightsToMaterial(_shockDomeMaterial);
        ApplyBlastLightsToMaterial(_debrisMaterial); ApplyBlastLightsToMaterial(_chunkMaterial);
        ApplyBlastLightsToMaterial(_water3dMaterial); ApplyBlastLightsToMaterial(_waterFlatMaterial);
        ApplyBlastLightsToMaterial(_craterMaterial);
    }

    private void PushBlastLightsToVisibleMaterials()
    {
        if (_plumeNode is { Visible: true }) ApplyBlastLightsToMaterial(_plumeMaterial);
        if (_shockFlashNode is { Visible: true }) ApplyBlastLightsToMaterial(_shockFlashMaterial);
        if (_shockScourNode is { Visible: true }) ApplyBlastLightsToMaterial(_shockScourMaterial);
        if (_shockDomeNode is { Visible: true }) ApplyBlastLightsToMaterial(_shockDomeMaterial);
        if (_debrisNode is { Visible: true }) ApplyBlastLightsToMaterial(_debrisMaterial);
        if (_chunkNode is { Visible: true }) ApplyBlastLightsToMaterial(_chunkMaterial);
        if (_water3dNode is { Visible: true }) ApplyBlastLightsToMaterial(_water3dMaterial);
        if (_waterFlatNode is { Visible: true }) ApplyBlastLightsToMaterial(_waterFlatMaterial);
        if (_craterNode is { Visible: true }) ApplyBlastLightsToMaterial(_craterMaterial);
    }

    private void ApplyAtmosphereContractUniforms(
        ShaderMaterial? material, Vector3 sunDir, Color sunCol, float sunEn, float sunEnRef,
        float ambientEn, float hdrScale, float reduceFlashes, Color skyHor, Color skyTop, bool hasEmissiveControls)
    {
        if (material is null) return;
        material.SetShaderParameter(SunDirParam, sunDir);
        material.SetShaderParameter(SunColorParam, sunCol);
        material.SetShaderParameter(SunEnergyParam, sunEn);
        material.SetShaderParameter(SunEnergyRefParam, sunEnRef);
        material.SetShaderParameter(AmbientEnergyParam, ambientEn);
        material.SetShaderParameter(SkyHorizonParam, skyHor);
        material.SetShaderParameter(SkyTopParam, skyTop);
        if (hasEmissiveControls)
        {
            material.SetShaderParameter(HdrEmissionScaleParam, hdrScale);
            material.SetShaderParameter(ReduceFlashesParam, reduceFlashes);
        }
    }
}
