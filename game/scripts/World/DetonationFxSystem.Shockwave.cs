using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxShockwaveFlashes = 64;
    public const int MaxShockwaveDecals = 48;
    public const int MaxShockwaveDomes = 32;

    private static readonly StringName HumidityParam = new("humidity");
    private static readonly StringName Mode0DepthDecalParam = new("mode0_depth_decal");
    private static readonly StringName Mode13dDomeParam = new("mode1_3d_dome");

    private ShaderMaterial? _shockFlashMaterial;
    private MultiMesh? _shockFlashMm;
    private Rid _shockFlashMmRid;
    private MultiMeshInstance3D? _shockFlashNode;
    private float[] _shockFlashBuffer = Array.Empty<float>();

    private ShaderMaterial? _shockScourMaterial;
    private MultiMesh? _shockScourMm;
    private Rid _shockScourMmRid;
    private MultiMeshInstance3D? _shockScourNode;
    private float[] _shockScourBuffer = Array.Empty<float>();

    private ShaderMaterial? _shockDomeMaterial;
    private MultiMesh? _shockDomeMm;
    private Rid _shockDomeMmRid;
    private MultiMeshInstance3D? _shockDomeNode;
    private float[] _shockDomeBuffer = Array.Empty<float>();

    // Spatial hint_screen_texture geodesic hemisphere fallback (ADR-0042 §1).
    private ShaderMaterial? _shockRefractFallbackMaterial;
    private MultiMesh? _shockRefractFallbackMm;
    private Rid _shockRefractFallbackMmRid;
    private MultiMeshInstance3D? _shockRefractFallbackNode;
    private float[] _shockRefractFallbackBuffer = Array.Empty<float>();

    private readonly ShockwaveRefractionWave[] _refractScratch = new ShockwaveRefractionWave[ShockwaveRefractionCompositorEffect.MaxWaves];
    private readonly float[] _slotRingPuffAccum = new float[MaxActiveSlots];
    private float _lastDomeHumidity = -1.0f;

    /// <summary>Optional PostTransparent compute shockwave refraction effect attached to WorldEnvironment.</summary>
    public ShockwaveRefractionCompositorEffect? RefractionEffect { get; set; }

    /// <summary>
    /// Benchmark fallback toggle: switches from PostTransparent compute refraction to the
    /// instanced 3D geodesic hemisphere <c>shockwave_dome_fallback.gdshader</c> pool.
    /// </summary>
    public bool UseSpatialRefractionFallback { get; set; }

    public int VisibleShockwaveQuads { get; private set; }
    public int VisibleShockwaveDecals { get; private set; }
    public int VisibleShockwaveDomes { get; private set; }
    public int VisibleRefractionWaves { get; private set; }

    private void EnsureShockwaveResources(Aabb bounds)
    {
        Shader blastShader = GD.Load<Shader>("res://assets/shaders/blast_shockwave.gdshader");

        // Mode 2: Physical Kelvin blackbody HDR actinic flash + HE core fireball (priority 4).
        _shockFlashMaterial = new ShaderMaterial
        {
            Shader = blastShader,
            RenderPriority = 4,
        };
        _shockFlashMaterial.SetShaderParameter(Mode0DepthDecalParam, false);
        _shockFlashMaterial.SetShaderParameter(Mode13dDomeParam, false);
        _shockFlashBuffer = new float[MaxShockwaveFlashes * FloatsPerInstance];
        _shockFlashMm = CreateMultiMesh(
            MaxShockwaveFlashes,
            new QuadMesh { Size = Vector2.One, Material = _shockFlashMaterial },
            bounds);
        _shockFlashMmRid = _shockFlashMm.GetRid();
        _shockFlashNode = CreateMultiMeshNode("DetonationActinicFlashes", _shockFlashMm, bounds);
        AddChild(_shockFlashNode);

        // Mode 0: Slope & --globe conforming depth-projected BoxMesh ground scour decal (priority 3).
        _shockScourMaterial = new ShaderMaterial
        {
            Shader = blastShader,
            RenderPriority = 3,
        };
        _shockScourMaterial.SetShaderParameter(Mode0DepthDecalParam, true);
        _shockScourMaterial.SetShaderParameter(Mode13dDomeParam, false);
        _shockScourBuffer = new float[MaxShockwaveDecals * FloatsPerInstance];
        _shockScourMm = CreateMultiMesh(
            MaxShockwaveDecals,
            new BoxMesh { Size = Vector3.One, Material = _shockScourMaterial },
            bounds);
        _shockScourMmRid = _shockScourMm.GetRid();
        _shockScourNode = CreateMultiMeshNode("DetonationScourDecals", _shockScourMm, bounds);
        AddChild(_shockScourNode);

        // Mode 1: High-tessellation procedural unit 3D geodesic hemisphere for Mach-stem collar + Wilson dome.
        _shockDomeMaterial = new ShaderMaterial
        {
            Shader = blastShader,
            RenderPriority = 3,
        };
        _shockDomeMaterial.SetShaderParameter(Mode0DepthDecalParam, false);
        _shockDomeMaterial.SetShaderParameter(Mode13dDomeParam, true);
        _shockDomeMaterial.SetShaderParameter(HumidityParam, (float)_relativeHumidity);
        _shockDomeBuffer = new float[MaxShockwaveDomes * FloatsPerInstance];
        _shockDomeMm = CreateMultiMesh(
            MaxShockwaveDomes,
            BuildGeodesicHemisphereMesh(_shockDomeMaterial),
            bounds);
        _shockDomeMmRid = _shockDomeMm.GetRid();
        _shockDomeNode = CreateMultiMeshNode("DetonationShockDomes", _shockDomeMm, bounds);
        AddChild(_shockDomeNode);

        // Fallback spatial optical refraction dome pool (0 draws unless fallback is active).
        _shockRefractFallbackMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/shockwave_dome_fallback.gdshader"),
            RenderPriority = 3,
        };
        _shockRefractFallbackBuffer = new float[MaxActiveShockwaves * FloatsPerInstance];
        _shockRefractFallbackMm = CreateMultiMesh(
            MaxActiveShockwaves,
            BuildGeodesicHemisphereMesh(_shockRefractFallbackMaterial),
            bounds);
        _shockRefractFallbackMmRid = _shockRefractFallbackMm.GetRid();
        _shockRefractFallbackNode = CreateMultiMeshNode("DetonationRefractFallbackDomes", _shockRefractFallbackMm, bounds);
        AddChild(_shockRefractFallbackNode);
    }

    private void ResetShockwaves()
    {
        Array.Clear(_slotRingPuffAccum);
        VisibleShockwaveQuads = 0;
        VisibleShockwaveDecals = 0;
        VisibleShockwaveDomes = 0;
        VisibleRefractionWaves = 0;
        HidePool(_shockFlashMm, _shockFlashNode);
        HidePool(_shockScourMm, _shockScourNode);
        HidePool(_shockDomeMm, _shockDomeNode);
        HidePool(_shockRefractFallbackMm, _shockRefractFallbackNode);
        RefractionEffect?.ClearWaves();
    }

    private void UpdateShockwaves(float dt, int activeSlots, float sunElev, Vector3 cameraPos)
    {
        if (activeSlots <= 0 && _activeShockwaveCount <= 0)
        {
            VisibleShockwaveQuads = 0;
            VisibleShockwaveDecals = 0;
            VisibleShockwaveDomes = 0;
            VisibleRefractionWaves = 0;
            HidePool(_shockFlashMm, _shockFlashNode);
            HidePool(_shockScourMm, _shockScourNode);
            HidePool(_shockDomeMm, _shockDomeNode);
            HidePool(_shockRefractFallbackMm, _shockRefractFallbackNode);
            RefractionEffect?.ClearWaves();
            return;
        }

        float effHum = (float)Math.Clamp(
            ShowcaseHumidityOverride >= 0.0 ? ShowcaseHumidityOverride : _relativeHumidity,
            0.0,
            1.0);
        if (_shockDomeMaterial is not null && MathF.Abs(effHum - _lastDomeHumidity) > 0.005f)
        {
            _lastDomeHumidity = effHum;
            _shockDomeMaterial.SetShaderParameter(HumidityParam, effHum);
        }

        float nightBoost = 0.55f * CombatLightingModel.ComputeNightFactor(sunElev);
        int flashCount = 0;
        int scourCount = 0;
        int domeCount = 0;

        for (int i = 0; i < _maxSlotsBudget; i++)
        {
            ref readonly DetonationSlot s = ref _slots[i];
            if (!s.Active) continue;
            ref readonly DetonationFxProfile p = ref s.Profile;

            // Mode 2: Physical Kelvin blackbody HDR actinic detonation flash + HE core fireball.
            if (p.FlashDurationSec > 0.0 && s.Age < p.FlashDurationSec * 2.4 && flashCount < MaxShockwaveFlashes)
            {
                float fFrac = (float)(s.Age / (p.FlashDurationSec * 2.4));
                float size = (float)Math.Max(p.FireballDiameterM * 1.25, p.FlashRadiusM * 0.22)
                    * Mathf.Lerp(0.68f, 1.22f, MathF.Sqrt(fFrac));
                float intensity = (1.0f - fFrac * 0.58f) * (1.0f + nightBoost) * 0.95f;
                float tempBias = p.IsThermite ? 1.18f : (p.IsFuelFire ? 0.78f : 0.96f);
                Vector3 pos = p.IsAirburst
                    ? s.BasePos
                    : s.BasePos + s.UpAxis * (size * 0.30f);
                WriteInstance(
                    _shockFlashBuffer, ref flashCount, pos,
                    new Vector3(size, 0.0f, 0.0f),
                    new Vector3(0.0f, size, 0.0f),
                    new Vector3(0.0f, 0.0f, size),
                    (float)p.FlashRgb.R, (float)p.FlashRgb.G, (float)p.FlashRgb.B, tempBias,
                    fFrac, 2.0f, s.Seed, Math.Clamp(intensity, 0.0f, 1.6f));
            }

            // Mode 0: Terrain/globe-conforming depth-projected ground scour decal + rolling perimeter puffs.
            if (p.ShockwaveScourRadiusM > 0.5 && p.ShockwaveDurationSec > 0.0 && s.Age < p.ShockwaveDurationSec)
            {
                float normAge = (float)(s.Age / p.ShockwaveDurationSec);
                float curR = (float)DetonationFxModel.ComputeShockwaveRadiusAt(in p, s.Age);

                if (p.HasGroundScour && scourCount < MaxShockwaveDecals)
                {
                    float dia = Math.Max(2.5f, curR * 2.05f);
                    float boxH = Math.Clamp(curR * 0.32f, 3.0f, 12.0f);
                    WriteInstance(
                        _shockScourBuffer, ref scourCount, s.BasePos,
                        s.EastAxis * dia,
                        s.UpAxis * boxH,
                        -s.NorthAxis * dia,
                        (float)p.DustLit.R * 0.85f, (float)p.DustLit.G * 0.85f, (float)p.DustLit.B * 0.85f, 1.0f,
                        normAge, 0.0f, s.Seed, p.IsFuelFire ? 0.35f : 0.78f);
                }

                // Continuous ground-hugging rolling perimeter dust-kickup (or white spray over water).
                if (dt > 0.0f && (p.HasGroundScour || p.IsWater))
                {
                    EmitPerimeterShockPuffs(i, in s, curR, normAge, dt, cameraPos);
                }
            }

            // Mode 1: High-tessellation 3D geodesic hemisphere Mach-stem collar & Wilson condensation dome.
            if (_enableWilsonDome && domeCount < MaxShockwaveDomes)
            {
                bool hasWilson = p.WilsonCloudOpacity > 0.01 && p.WilsonCloudDurationSec > 0.0;
                double domeDur = hasWilson
                    ? Math.Max(p.WilsonCloudDurationSec, p.ShockwaveDurationSec * 0.42)
                    : (p.ShockwaveScourRadiusM > 2.0 ? Math.Clamp(p.ShockwaveDurationSec * 0.32, 0.12, 0.44) : 0.0);
                if (domeDur > 0.0 && s.Age < domeDur)
                {
                    float normAge = (float)(s.Age / domeDur);
                    float baseMaxR = hasWilson
                        ? (float)Math.Max(p.WilsonCloudRadiusM, p.ShockwaveScourRadiusM * 0.56)
                        : (float)(p.ShockwaveScourRadiusM * 0.48);
                    float r = Math.Max(2.5f, baseMaxR * MathF.Pow(Math.Max(normAge, 0.02f), 0.40f));
                    float domeOp = hasWilson
                        ? (float)Math.Clamp(p.WilsonCloudOpacity * 0.82, 0.16, 0.62)
                        : 0.22f; // Subtle dry-air Mach-stem collar (never a hard plastic dome)
                    float collarBoost = p.IsAirburst ? 0.30f : (p.HasGroundScour || p.IsWater ? 0.92f : 0.55f);
                    Vector3 pos = p.IsAirburst
                        ? s.BasePos - s.UpAxis * (r * 0.22f)
                        : s.BasePos - s.UpAxis * Math.Max(0.35f, r * 0.04f);
                    WriteInstance(
                        _shockDomeBuffer, ref domeCount, pos,
                        s.EastAxis * r,
                        s.UpAxis * r,
                        -s.NorthAxis * r,
                        0.96f, 0.98f, 1.0f, collarBoost,
                        normAge, 1.0f, s.Seed, domeOp);
                }
            }
        }

        VisibleShockwaveQuads = flashCount + scourCount + domeCount;
        VisibleShockwaveDecals = scourCount;
        VisibleShockwaveDomes = domeCount;
        CommitPoolFast(_shockFlashMm, _shockFlashMmRid, _shockFlashNode, _shockFlashBuffer, flashCount);
        CommitPoolFast(_shockScourMm, _shockScourMmRid, _shockScourNode, _shockScourBuffer, scourCount);
        CommitPoolFast(_shockDomeMm, _shockDomeMmRid, _shockDomeNode, _shockDomeBuffer, domeCount);

        UpdateOpticalRefractionWaves(cameraPos);
    }

    private void EmitPerimeterShockPuffs(
        int slotIdx,
        in DetonationSlot s,
        float curR,
        float normAge,
        float dt,
        Vector3 cameraPos)
    {
        if (curR < 2.2f || normAge > 0.88f) return;

        float distM = cameraPos.DistanceTo(s.BasePos);
        if (distM > 3800.0f) return;

        ref readonly DetonationFxProfile p = ref s.Profile;
        float density = ComputeStickDensityScale(distM);
        float presetScale = _qualityPreset switch
        {
            GraphicsQualityPreset.Low => 0.40f,
            GraphicsQualityPreset.Medium => 0.65f,
            GraphicsQualityPreset.High => 0.90f,
            GraphicsQualityPreset.Ultra => 1.15f,
            _ => 0.90f,
        };

        // Target 12-22 ground-hugging rolling puffs across the scour ring (never detached in sky).
        float totalTarget = Mathf.Lerp(12.0f, 22.0f, Math.Clamp((float)p.CubeRootYield / 10.0f, 0.0f, 1.0f))
            * density * presetScale;
        float rate = (totalTarget / Math.Max((float)p.ShockwaveDurationSec, 0.30f))
            * Mathf.Lerp(1.35f, 0.45f, normAge);
        _slotRingPuffAccum[slotIdx] += dt * rate;

        int emittedThisFrame = 0;
        const int maxPerFramePerSlot = 4;
        DetonationColorRgb tint = p.IsWater
            ? new DetonationColorRgb(0.88, 0.93, 0.97)
            : new DetonationColorRgb(p.DustLit.R * 0.82, p.DustLit.G * 0.82, p.DustLit.B * 0.82);
        float yieldScale = Math.Clamp((float)p.CubeRootYield * 0.36f, 0.60f, 2.4f);

        while (_slotRingPuffAccum[slotIdx] >= 1.0f && emittedThisFrame < maxPerFramePerSlot)
        {
            _slotRingPuffAccum[slotIdx] -= 1.0f;
            emittedThisFrame++;

            float az = NextFloat() * Mathf.Tau;
            float radialR = curR * (0.90f + NextFloat() * 0.12f);
            (float sinA, float cosA) = MathF.SinCos(az);

            float outSpd = (3.2f + NextFloat() * 4.2f) * (1.0f - normAge * 0.55f) * Math.Clamp(yieldScale, 0.65f, 1.65f);
            float upSpd = (0.7f + NextFloat() * 1.1f) * (1.0f - normAge * 0.50f);

            SpawnPlume(
                slotIdx,
                new Vector3(cosA * radialR, 0.35f + NextFloat() * 0.55f, sinA * radialR),
                new Vector3(cosA * outSpd, upSpd, sinA * outSpd),
                lifetime: p.IsWater ? (1.0f + NextFloat() * 0.7f) : (1.8f + NextFloat() * 1.4f),
                startScale: Math.Clamp(1.6f + curR * 0.065f, 1.4f, 6.2f),
                endScale: Math.Clamp(4.0f + curR * 0.14f, 3.6f, 14.5f),
                drag: 2.2f,
                buoyancy: p.IsWater ? -2.8f : -2.4f,
                curlFreq: 0.70f + NextFloat() * 0.45f,
                curlAmp: 0.25f * yieldScale,
                kind: 1.0f,
                opacity: (p.IsWater ? 0.46f : 0.54f) * (1.0f - normAge * 0.45f),
                tint,
                isCap: false);
        }
    }

    private void UpdateOpticalRefractionWaves(Vector3 cameraPos)
    {
        if (_qualityPreset == GraphicsQualityPreset.Low || _activeShockwaveCount <= 0)
        {
            VisibleRefractionWaves = 0;
            RefractionEffect?.ClearWaves();
            HidePool(_shockRefractFallbackMm, _shockRefractFallbackNode);
            return;
        }

        (int maxWaves, float maxRangeM) = _qualityPreset switch
        {
            GraphicsQualityPreset.Medium => (4, 2500.0f),
            GraphicsQualityPreset.High => (12, 4000.0f),
            GraphicsQualityPreset.Ultra => (16, 6000.0f),
            _ => (12, 4000.0f),
        };

        int waveCount = 0;
        float maxRangeSq = maxRangeM * maxRangeM;
        for (int i = 0; i < _activeShockwaveCount && waveCount < maxWaves; i++)
        {
            ref readonly ActiveShockwave w = ref _activeShockwaves[i];
            if (!w.Active || w.FrontRadiusM < 0.8f) continue;

            float distSq = cameraPos.DistanceSquaredTo(w.RenderOriginPos);
            if (distSq > maxRangeSq) continue;

            float ageFrac = Math.Clamp((float)(w.ElapsedSec / Math.Max(w.DurationSec, 0.2)), 0.0f, 1.0f);
            // Physical refraction displacement scales strongly with Friedlander overpressure (kPa).
            float opNorm = Math.Clamp(MathF.Log(1.0f + w.PeakOverpressureKpa * 0.22f) / 2.9f, 0.0f, 1.0f);
            float distFade = 1.0f - Math.Clamp((MathF.Sqrt(distSq) - maxRangeM * 0.65f) / Math.Max(maxRangeM * 0.35f, 1.0f), 0.0f, 1.0f);
            float opacityFade = Math.Clamp((1.0f - ageFrac * ageFrac * 0.85f) * distFade * (0.42f + 0.58f * opNorm), 0.0f, 1.0f);
            if (opacityFade <= 0.015f) continue;

            float shellThickM = Math.Clamp(w.FrontRadiusM * Mathf.Lerp(0.24f, 0.11f, ageFrac), 2.2f, 36.0f);
            float peakPx = Math.Clamp(6.5f + 16.5f * opNorm, 4.0f, 23.0f);
            float glintStrength = Math.Clamp((0.35f + 0.45f * opNorm) * (1.0f - ageFrac * 0.45f), 0.0f, 0.80f);

            _refractScratch[waveCount++] = new ShockwaveRefractionWave
            {
                CenterRenderPos = w.RenderOriginPos,
                RadiusM = w.FrontRadiusM,
                ShellThicknessM = shellThickM,
                PeakRefractPx = peakPx,
                OpacityFade = opacityFade,
                GlintStrength = glintStrength,
            };
        }

        VisibleRefractionWaves = waveCount;
        bool useFallback = UseSpatialRefractionFallback
            || RefractionEffect is null
            || RefractionEffect.UseSpatialFallback
            || !RefractionEffect.Enabled;

        if (waveCount <= 0)
        {
            RefractionEffect?.ClearWaves();
            HidePool(_shockRefractFallbackMm, _shockRefractFallbackNode);
            return;
        }

        if (!useFallback)
        {
            SkyAtmosphereState atmo = SkyAtmosphereModel.Current;
            (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
            float sunRatio = atmo.DirectionalLightEnergy / Math.Max(SkyAtmosphereModel.MiddayLightEnergy, 0.05f);
            RefractionEffect!.UpdateWaves(
                _refractScratch.AsSpan(0, waveCount),
                new Vector3(sx, sy, sz),
                SkyAtmosphereApplier.ToColor(atmo.DirectionalLightColor),
                sunRatio);
            HidePool(_shockRefractFallbackMm, _shockRefractFallbackNode);
            return;
        }

        RefractionEffect?.ClearWaves();
        int fallbackWritten = 0;
        for (int i = 0; i < waveCount; i++)
        {
            ref readonly ShockwaveRefractionWave rw = ref _refractScratch[i];
            float r = rw.RadiusM;
            float relThick = Math.Clamp(rw.ShellThicknessM / Math.Max(r, 1.0f), 0.04f, 0.38f);
            WriteInstance(
                _shockRefractFallbackBuffer, ref fallbackWritten, rw.CenterRenderPos,
                new Vector3(r, 0.0f, 0.0f),
                new Vector3(0.0f, r, 0.0f),
                new Vector3(0.0f, 0.0f, r),
                1.0f, 1.0f, 1.0f, rw.GlintStrength,
                0.0f, relThick, rw.PeakRefractPx, rw.OpacityFade);
        }
        CommitPoolFast(_shockRefractFallbackMm, _shockRefractFallbackMmRid, _shockRefractFallbackNode, _shockRefractFallbackBuffer, fallbackWritten);
    }

    private void UpdateShockwaveAtmosphereUniforms(
        Vector3 sunDir, Color sunCol, float sunEn, float sunEnRef, float ambEn,
        float hdrScale, float reduceFlashes, Color skyHor, Color skyTop)
    {
        ApplyAtmosphereContractUniforms(_shockFlashMaterial, sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, reduceFlashes, skyHor, skyTop, hasEmissiveControls: true);
        ApplyAtmosphereContractUniforms(_shockScourMaterial, sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, reduceFlashes, skyHor, skyTop, hasEmissiveControls: true);
        ApplyAtmosphereContractUniforms(_shockDomeMaterial, sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, reduceFlashes, skyHor, skyTop, hasEmissiveControls: true);
        if (_shockRefractFallbackMaterial is not null)
        {
            _shockRefractFallbackMaterial.SetShaderParameter(SunDirParam, sunDir);
            _shockRefractFallbackMaterial.SetShaderParameter(SunColorParam, sunCol);
            _shockRefractFallbackMaterial.SetShaderParameter(SunEnergyParam, sunEn);
            _shockRefractFallbackMaterial.SetShaderParameter(SunEnergyRefParam, sunEnRef);
            _shockRefractFallbackMaterial.SetShaderParameter(SkyHorizonParam, skyHor);
        }
    }

    /// <summary>
    /// Builds a smooth, high-tessellation unit-radius 3D geodesic hemisphere mesh
    /// (<c>rings=16, sectors=36</c>, local Y in [0..1], clean outward unit normals) so close-up
    /// Wilson condensation domes and Mach collars never exhibit faceted low-poly silhouettes.
    /// </summary>
    private static ArrayMesh BuildGeodesicHemisphereMesh(Material material)
    {
        const int rings = 16;
        const int sectors = 36;
        int vertCount = (rings + 1) * (sectors + 1);
        var verts = new Vector3[vertCount];
        var norms = new Vector3[vertCount];
        var uvs = new Vector2[vertCount];

        int vi = 0;
        for (int r = 0; r <= rings; r++)
        {
            float vFrac = r / (float)rings;
            float elev = vFrac * (Mathf.Pi * 0.5f);
            (float sinE, float cosE) = MathF.SinCos(elev);
            for (int s = 0; s <= sectors; s++)
            {
                float uFrac = s / (float)sectors;
                (float sinA, float cosA) = MathF.SinCos(uFrac * Mathf.Tau);
                var n = new Vector3(cosA * cosE, sinE, sinA * cosE);
                verts[vi] = n;
                norms[vi] = n;
                uvs[vi] = new Vector2(uFrac, 1.0f - vFrac);
                vi++;
            }
        }

        int stride = sectors + 1;
        var indices = new int[rings * sectors * 6];
        int ii = 0;
        for (int r = 0; r < rings; r++)
        {
            for (int s = 0; s < sectors; s++)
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

    private static void HidePool(MultiMesh? mm, MultiMeshInstance3D? node)
    {
        if (node is { Visible: true })
        {
            if (mm is not null) RenderingServer.MultimeshSetVisibleInstances(mm.GetRid(), 0);
            node.Visible = false;
        }
    }
}
