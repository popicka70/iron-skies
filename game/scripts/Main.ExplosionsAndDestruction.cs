using System;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private ShockwaveRefractionCompositorEffect? _shockwaveRefraction;
    private bool _shockwaveSpatialFallback;
    private TargetDestructionAnimator? _targetDestructionAnimator;
    private EntityDestructionFx? _entityDestructionFx;
    private readonly ForestBlastWaveInput[] _forestWaveScratch = new ForestBlastWaveInput[ForestStreamer.MaxForestBlastWaves];
    private readonly StrategicCascadeRecord[] _stratCascadeScratch = new StrategicCascadeRecord[16];
    private Action<DetonationFxSystem.DetonationEpicenter>? _cachedEpicenterHandler;
    private Action<double, double, double, float, bool>? _cachedSurfaceImpactHandler;
    private bool _hadActiveBlastLightsLastFrame;
    private bool _hadVolumetricCloudBindingsLastFrame;
    private bool _hasCachedExplosionsAtmo;
    private Vector3 _cachedExplosionsSunDir;
    private float _cachedExplosionsSunElev;
    private float _cachedExplosionsSunEnergy;
    private float _cachedExplosionsHdrScale;
    private float _cachedExplosionsReduceFlashes;
    private float _cachedExplosionsWetness;
    private Vector3 _shockBuffetImpulseLocal;
    private float _shockBuffetStrength01;
    private double _shockBuffetAgeSec = 999.0;
    private double _lastExplosionsVfxCpuMs;
    private double _lastVfxSyncCpuMs;
    private double _lastVfxDetCpuMs;
    private double _lastVfxAnimCpuMs;
    private double _lastVfxEntCpuMs;

    private void AttachShockwaveRefractionCompositor(WorldEnvironment worldEnv)
    {
        var refract = new ShockwaveRefractionCompositorEffect
        {
            UseSpatialFallback = _shockwaveSpatialFallback,
        };
        if (!refract.PreloadShaders())
        {
            return;
        }

        refract.SetQualityPreset(GameSettings.GraphicsQuality);
        if (worldEnv.Compositor is { } existing)
        {
            var prev = existing.CompositorEffects;
            var next = new Godot.Collections.Array<CompositorEffect>();
            if (prev is not null)
            {
                for (int i = 0; i < prev.Count; i++)
                {
                    next.Add(prev[i]);
                }
            }
            next.Add(refract);
            existing.CompositorEffects = next;
        }
        else
        {
            var compositor = new Compositor();
            compositor.CompositorEffects = [refract];
            worldEnv.Compositor = compositor;
        }

        _shockwaveRefraction = refract;
    }

    private void BuildExplosionsAndDestructionSystems()
    {
        if (_detonationFx is not null)
        {
            _detonationFx.RefractionEffect = _shockwaveRefraction;
            _detonationFx.UseSpatialRefractionFallback = _shockwaveSpatialFallback;
            _cachedEpicenterHandler ??= OnDetonationEpicenterRecorded;
            _detonationFx.EpicenterRecorded -= _cachedEpicenterHandler;
            _detonationFx.EpicenterRecorded += _cachedEpicenterHandler;
        }

        _targetDestructionAnimator = new TargetDestructionAnimator
        {
            Name = "TargetDestructionAnimator",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_targetDestructionAnimator);
        _targetDestructionAnimator.SetRenderOrigin(_renderOrigin);
        _targetDestructionAnimator.SetTerrainSource(_heightmap);
        _targetDestructionAnimator.SetQualityPreset(GameSettings.GraphicsQuality);
        _targetDestructionAnimator.SetWind(
            _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _cachedSurfaceImpactHandler ??= OnTargetDestructionSurfaceImpact;
        _targetDestructionAnimator.SurfaceImpactCallback = _cachedSurfaceImpactHandler;

        _structures.SetDestructionAnimator(_targetDestructionAnimator);
        _structures.SetBlastRenderOrigin(_renderOrigin);

        _entityDestructionFx = new EntityDestructionFx
        {
            Name = "EntityDestructionFx",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_entityDestructionFx);
        _entityDestructionFx.SetRenderOrigin(_renderOrigin);
        _entityDestructionFx.SetQualityPreset(GameSettings.GraphicsQuality);
    }

    private void WireForestExplosionsAndDestruction()
    {
        if (_forests is null)
        {
            return;
        }

        _forests.BlastDestructionFx = _entityDestructionFx;
        _forests.SetBlastResponseQuality(GameSettings.GraphicsQuality);
    }

    private void WireLivingWorldExplosionsAndDestruction()
    {
        if (_groundVehicleRenderer is not null)
        {
            _groundVehicleRenderer.DestructionFx = _entityDestructionFx;
        }
        if (_trainRenderer is not null)
        {
            _trainRenderer.DestructionFx = _entityDestructionFx;
        }
        if (_railDamageVisual is not null)
        {
            _railDamageVisual.DestructionFx = _entityDestructionFx;
        }
        if (_maritimeVesselRenderer is not null)
        {
            _maritimeVesselRenderer.DestructionFx = _entityDestructionFx;
        }
        if (_aaaSiteRenderer is not null)
        {
            _aaaSiteRenderer.DestructionFx = _entityDestructionFx;
            _aaaSiteRenderer.GroundSurface = _ground;
        }
        if (_strategicFacilityKit is not null)
        {
            _strategicFacilityKit.DestructionFx = _entityDestructionFx;
        }
    }

    private void ApplyExplosionsAndDestructionQuality(GraphicsQualityPreset preset)
    {
        _detonationFx?.SetQualityPreset(preset);
        _shockwaveRefraction?.SetQualityPreset(preset);
        _targetDestructionAnimator?.SetQualityPreset(preset);
        _entityDestructionFx?.SetQualityPreset(preset);
        _forests?.SetBlastResponseQuality(preset);
    }

    private void ResetExplosionsAndDestruction()
    {
        _detonationFx?.ResetAll();
        _shockwaveRefraction?.ClearWaves();
        _targetDestructionAnimator?.ResetAll();
        _entityDestructionFx?.Clear();
        _forests?.ClearForestBlastState();
        _shockBuffetImpulseLocal = Vector3.Zero;
        _shockBuffetStrength01 = 0.0f;
        _shockBuffetAgeSec = 999.0;
        _hadActiveBlastLightsLastFrame = false;
    }

    private void DisposeExplosionsAndDestructionOnExit()
    {
        if (_detonationFx is not null && _cachedEpicenterHandler is not null)
        {
            _detonationFx.EpicenterRecorded -= _cachedEpicenterHandler;
        }

        _detonationFx?.SetVolumetricCloudBuffer(null, false);
        _detonationFx?.SetVolumetricCloudShadowMap(default, force: true);
        _targetDestructionAnimator?.SetVolumetricCloudBuffer(null, false);
        _targetDestructionAnimator?.SetVolumetricCloudShadowMap(default, force: true);
        _entityDestructionFx?.SetVolumetricCloudBuffer(null, false);
        _entityDestructionFx?.SetVolumetricCloudShadowMap(default);
        _groundVehicleRenderer?.SetVolumetricCloudShadowMap(default);
        _trainRenderer?.SetVolumetricCloudShadowMap(default);
        _shockwaveRefraction?.DisposeGpuResources();
    }

    private void OnDetonationEpicenterRecorded(DetonationFxSystem.DetonationEpicenter epi)
    {
        if (!epi.Active || epi.Medium == ImpactMediumKind.Air)
        {
            return;
        }

        double tntKg = epi.EquivalentTntKg > 0.0 ? epi.EquivalentTntKg : 100.0;
        _structures?.NotifyBlastEpicenterAbs(epi.WorldPosE, epi.WorldPosN, tntKg);
        _aaaSiteRenderer?.NotifyBlastEpicenter(epi.WorldPosE, epi.WorldPosN, tntKg);
        _strategicFacilityKit?.NotifyBlastEpicenter(epi.WorldPosE, epi.WorldPosN, tntKg);

        if (_forests is { Enabled: true }
            && epi.EquivalentTntKg > 0.1
            && (epi.Medium == ImpactMediumKind.ForestWoodland
                || _forests.CanopyHeightAt(epi.WorldPosE, epi.WorldPosN) > 0.5))
        {
            ulong seed = unchecked((ulong)(uint)BitConverter.SingleToInt32Bits(epi.Seed));
            _forests.RecordForestBlastScar(
                epi.WorldPosE, epi.WorldPosN, epi.WorldPosY, epi.EquivalentTntKg, seed: seed);
        }
    }

    private void OnTargetDestructionSurfaceImpact(
        double eastM, double northM, double surfaceYM, float impactSpeedMs, bool isWater)
    {
        if (_detonationFx is null)
        {
            return;
        }

        double speed = Math.Clamp(impactSpeedMs, 6.0f, 80.0f);
        _detonationFx.EnqueueEvent(new DetonationEvent(
            new Vec3(eastM, northM, surfaceYM),
            isWater ? 14.0 : 10.0,
            0.0,
            WarheadClass.GeneralPurpose,
            ExplosiveFillerKind.Tnt,
            isWater ? ImpactMediumKind.Water : ImpactMediumKind.SoilGrass,
            0.0,
            new Vec3(0.0, 0.0, -speed),
            false,
            0.0,
            DetonationEventKind.KineticImpact),
            isEcef: false);
    }

    private void UpdateExplosionsAndDestructionVisuals(double delta, double relHumidity)
    {
        if (_detonationFx is null)
        {
            return;
        }

        long vfxStart = _detonationBench ? System.Diagnostics.Stopwatch.GetTimestamp() : 0L;

        if (_weatherVisual is not null)
        {
            WorldSurfaceWeatherState wxState = _weatherVisual.LatestSurfaceWeather;
            _detonationFx.SetWeatherState(in wxState, relHumidity, _weatherPreset?.Name);
            WeatherSample? wxObs = _weatherVisual.LatestSample;
            if (wxObs.HasValue)
            {
                _detonationFx.SetWind(wxObs.Value.WindSpeedMs, wxObs.Value.WindDirectionDeg);
                _targetDestructionAnimator?.SetWind(wxObs.Value.WindSpeedMs, wxObs.Value.WindDirectionDeg);
            }
            if (_sessionDamageResolver is not null)
            {
                double rain01 = _weatherVisual.LatestVisual.RainIntensity;
                _sessionDamageResolver.SurfaceWetness01 = wxState.Wetness;
                _sessionDamageResolver.RainIntensity01 = rain01;
                _sessionDamageResolver.SnowCover01 = wxState.SnowCover;
            }
        }
        if (_sessionDestructionState is not null && _structureDamageFx is not null)
        {
            _structureDamageFx.SetKindleDelaySeconds(_sessionDestructionState.ActiveKindleDelaySeconds);
        }

        SyncExplosionsAndDestructionEnvironment();

        Vector3 camPos = _camera.GlobalPosition;
        long tDet0 = _detonationBench ? System.Diagnostics.Stopwatch.GetTimestamp() : 0L;
        if (_detonationShowcaseDir is null)
        {
            _detonationFx.UpdateFx(delta, _renderOrigin, camPos);
        }
        long tDet1 = _detonationBench ? System.Diagnostics.Stopwatch.GetTimestamp() : 0L;

        SyncBlastLightsToWorldRenderers();

        long tAnim0 = _detonationBench ? System.Diagnostics.Stopwatch.GetTimestamp() : 0L;
        if (_detonationShowcaseDir is null)
        {
            _targetDestructionAnimator?.Update(delta, camPos, _renderOrigin);
        }
        long tAnim1 = _detonationBench ? System.Diagnostics.Stopwatch.GetTimestamp() : 0L;

        if (_detonationShowcaseDir is null)
        {
            _entityDestructionFx?.Update(delta, camPos);
        }
        long tEnt1 = _detonationBench ? System.Diagnostics.Stopwatch.GetTimestamp() : 0L;

        UpdateForestBlastResponseFromShockBus(delta);
        PollAircraftShockwaveBuffet(delta);

        if (vfxStart != 0L)
        {
            long tEnd = System.Diagnostics.Stopwatch.GetTimestamp();
            double totalMs = System.Diagnostics.Stopwatch.GetElapsedTime(vfxStart, tEnd).TotalMilliseconds;
            double detMs = System.Diagnostics.Stopwatch.GetElapsedTime(tDet0, tDet1).TotalMilliseconds;
            double animMs = System.Diagnostics.Stopwatch.GetElapsedTime(tAnim0, tAnim1).TotalMilliseconds;
            double entMs = System.Diagnostics.Stopwatch.GetElapsedTime(tAnim1, tEnt1).TotalMilliseconds;
            _lastExplosionsVfxCpuMs = totalMs;
            _lastVfxDetCpuMs = detMs;
            _lastVfxAnimCpuMs = animMs;
            _lastVfxEntCpuMs = entMs;
            _lastVfxSyncCpuMs = Math.Max(0.0, totalMs - detMs - animMs - entMs);
        }
    }

    private void SyncExplosionsAndDestructionEnvironment()
    {
        SkyAtmosphereState atmo = SkyAtmosphereModel.Current;
        DirectionalLight3D? activeLight = !SkyAtmosphereApplier.SunIsMainLight(in atmo) && _moon is { Visible: true }
            ? _moon
            : _sun;
        Vector3 sunDir = activeLight is not null
            ? activeLight.GlobalTransform.Basis.Z.Normalized()
            : new Vector3(-0.426f, 0.669f, 0.609f);
        float hdrScale = DetonationFxSystem.ComputeHdrEmissionScale(in atmo);
        float reduceFlashes = _detonationFx?.ReduceFlashes ?? 0.0f;
        float wetness = _weatherVisual is not null ? (float)_weatherVisual.LatestSurfaceWeather.Wetness : 0.0f;

        bool atmoChanged = !_hasCachedExplosionsAtmo
            || (sunDir - _cachedExplosionsSunDir).LengthSquared() > 1e-6f
            || MathF.Abs(atmo.SunElevationDegrees - _cachedExplosionsSunElev) > 0.02f
            || MathF.Abs(atmo.DirectionalLightEnergy - _cachedExplosionsSunEnergy) > 0.005f
            || MathF.Abs(hdrScale - _cachedExplosionsHdrScale) > 0.005f
            || MathF.Abs(reduceFlashes - _cachedExplosionsReduceFlashes) > 0.005f
            || MathF.Abs(wetness - _cachedExplosionsWetness) > 0.01f;
        if (atmoChanged)
        {
            _hasCachedExplosionsAtmo = true;
            _cachedExplosionsSunDir = sunDir;
            _cachedExplosionsSunElev = atmo.SunElevationDegrees;
            _cachedExplosionsSunEnergy = atmo.DirectionalLightEnergy;
            _cachedExplosionsHdrScale = hdrScale;
            _cachedExplosionsReduceFlashes = reduceFlashes;
            _cachedExplosionsWetness = wetness;
            _targetDestructionAnimator?.SetAtmosphere(in atmo, sunDir, hdrScale, reduceFlashes, wetness);
            _entityDestructionFx?.SetAtmosphere(in atmo, sunDir, hdrScale, reduceFlashes, wetness);
            _groundVehicleRenderer?.SetAtmosphere(hdrScale, reduceFlashes, wetness);
            _trainRenderer?.SetAtmosphere(hdrScale, reduceFlashes, wetness);
        }

        if (_volumetricClouds is not null)
        {
            Texture2D? cloudTex = _volumetricClouds.CloudBufferTexture;
            bool cloudActive = _volumetricClouds.IsRenderingActiveClouds;
            _targetDestructionAnimator?.SetVolumetricCloudBuffer(cloudTex, cloudActive);
            _entityDestructionFx?.SetVolumetricCloudBuffer(cloudTex, cloudActive);

            VolumetricCloudShadowBinding shadowBinding = _volumetricClouds.GetPublishedShadowBinding(
                _renderOrigin, atmo.SunElevationDegrees, atmo.OvercastFactor);
            _detonationFx?.SetVolumetricCloudShadowMap(in shadowBinding);
            _targetDestructionAnimator?.SetVolumetricCloudShadowMap(in shadowBinding);
            _entityDestructionFx?.SetVolumetricCloudShadowMap(in shadowBinding);
            _groundVehicleRenderer?.SetVolumetricCloudShadowMap(in shadowBinding);
            _trainRenderer?.SetVolumetricCloudShadowMap(in shadowBinding);
            _hadVolumetricCloudBindingsLastFrame = true;
        }
        else if (_hadVolumetricCloudBindingsLastFrame)
        {
            _targetDestructionAnimator?.SetVolumetricCloudBuffer(null, false);
            _entityDestructionFx?.SetVolumetricCloudBuffer(null, false);
            _detonationFx?.SetVolumetricCloudShadowMap(default);
            _targetDestructionAnimator?.SetVolumetricCloudShadowMap(default);
            _entityDestructionFx?.SetVolumetricCloudShadowMap(default);
            _groundVehicleRenderer?.SetVolumetricCloudShadowMap(default);
            _trainRenderer?.SetVolumetricCloudShadowMap(default);
            _hadVolumetricCloudBindingsLastFrame = false;
        }
    }

    private void SyncBlastLightsToWorldRenderers()
    {
        if (_detonationFx is null)
        {
            return;
        }

        bool hasLights = _detonationFx.ActiveBlastBounceLightCount > 0;
        if (!hasLights && !_hadActiveBlastLightsLastFrame)
        {
            return;
        }

        _detonationFx.GetTopBlastLights(out Vector4[] posRad, out Vector4[] colEnergy);
        _targetDestructionAnimator?.SetBlastLights(posRad, colEnergy);
        _entityDestructionFx?.SetBlastLights(posRad, colEnergy);
        _structures?.SetBlastLightsForLandmarks(posRad, colEnergy);
        _groundVehicleRenderer?.SetBlastLights(posRad, colEnergy);
        _trainRenderer?.SetBlastLights(posRad, colEnergy);
        _hadActiveBlastLightsLastFrame = hasLights;
    }

    private void UpdateForestBlastResponseFromShockBus(double delta)
    {
        if (_forests is not { Enabled: true } || _detonationFx is null)
        {
            return;
        }

        ReadOnlySpan<DetonationFxSystem.ActiveShockwave> waves = _detonationFx.ActiveShockwaves;
        int waveCount = 0;
        for (int i = 0; i < waves.Length && waveCount < _forestWaveScratch.Length; i++)
        {
            ref readonly DetonationFxSystem.ActiveShockwave w = ref waves[i];
            if (!w.Active || w.FrontRadiusM <= 0.2f)
            {
                continue;
            }

            float tnt = MathF.Max(1.0f, (float)w.EquivalentTntKg);
            float cube = MathF.Cbrt(tnt);
            float fade = 1.0f - Math.Clamp((float)(w.ElapsedSec / Math.Max(0.1, w.DurationSec)), 0.0f, 1.0f);
            float imp = Math.Clamp(0.28f + MathF.Log10(tnt) * 0.24f, 0.28f, 1.0f) * (0.25f + 0.75f * fade);
            float band = Math.Clamp(16.0f + cube * 2.6f, 18.0f, 48.0f);
            float phase = (float)(w.ElapsedSec * 5.2);
            _forestWaveScratch[waveCount++] = new ForestBlastWaveInput(
                w.WorldPosE, w.WorldPosN, w.WorldPosY,
                w.FrontRadiusM, w.MaxRadiusM, imp, band, phase);
        }

        _forests.UpdateForestBlastWaves(delta, _renderOrigin, _forestWaveScratch.AsSpan(0, waveCount));
    }

    private void PollAircraftShockwaveBuffet(double delta)
    {
        _shockBuffetAgeSec += Math.Clamp(delta, 0.0, 0.1);
        if (_detonationFx is null || _aircraft is null)
        {
            return;
        }

        if (_detonationFx.EvaluateAircraftShockBuffet(
                _aircraft.GlobalPosition,
                out Vector3 impulseDir,
                out _,
                out float joltStrength01)
            && joltStrength01 > 0.01f)
        {
            Vector3 localDir = _aircraft.GlobalTransform.Basis.Transposed() * impulseDir;
            _shockBuffetImpulseLocal = localDir;
            _shockBuffetStrength01 = MathF.Max(_shockBuffetStrength01 * 0.55f, joltStrength01);
            _shockBuffetAgeSec = 0.0;
        }
    }
}
