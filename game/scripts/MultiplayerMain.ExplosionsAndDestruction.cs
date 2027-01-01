using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain : Node3D
{
    private ShockwaveRefractionCompositorEffect? _shockwaveRefraction;
    private bool _shockwaveSpatialFallback;
    private TargetDestructionAnimator? _targetDestructionAnimator;
    private EntityDestructionFx? _entityDestructionFx;
    private Action<DetonationFxSystem.DetonationEpicenter>? _cachedEpicenterHandler;
    private Action<double, double, double, float, bool>? _cachedSurfaceImpactHandler;
    private Action<NetStructureDetonation>? _cachedNetDetonationHandler;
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

    private readonly Dictionary<ulong, MaritimeVesselSim> _mpVessels = new();
    private readonly Dictionary<ulong, Vec3> _mpVesselLastPos = new();
    private readonly List<ulong> _mpDespawnPruneScratch = new(8);

    private void AttachShockwaveRefractionCompositor(WorldEnvironment worldEnv)
    {
        _shockwaveSpatialFallback = HasFlag("--shockwave-spatial-fallback");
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
        _targetDestructionAnimator.SetTerrainSource(_map);
        _targetDestructionAnimator.SetQualityPreset(GameSettings.GraphicsQuality);
        if (_weatherPreset is not null)
        {
            _targetDestructionAnimator.SetWind(
                _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        }
        _cachedSurfaceImpactHandler ??= OnTargetDestructionSurfaceImpact;
        _targetDestructionAnimator.SurfaceImpactCallback = _cachedSurfaceImpactHandler;

        _structures?.SetDestructionAnimator(_targetDestructionAnimator);
        _structures?.SetBlastRenderOrigin(_renderOrigin);

        _entityDestructionFx = new EntityDestructionFx
        {
            Name = "EntityDestructionFx",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_entityDestructionFx);
        _entityDestructionFx.SetRenderOrigin(_renderOrigin);
        _entityDestructionFx.SetQualityPreset(GameSettings.GraphicsQuality);
        BuildClientAaaPresentation();
        BuildClientStrategicTargets();
    }

    private void BindClientDestructionSyncExplosions(DestructionClientSync sync)
    {
        _cachedNetDetonationHandler ??= OnClientStructureDetonationReceived;
        sync.DetonationReceived -= _cachedNetDetonationHandler;
        sync.DetonationReceived += _cachedNetDetonationHandler;
    }

    private void OnClientStructureDetonationReceived(NetStructureDetonation det)
    {
        if (det.Medium == ImpactMediumKind.Air)
        {
            return;
        }

        double eastM = det.Position.X;
        double northM = det.Position.Y;
        if (det.IsEcef && _renderOrigin.Globe is { } globe)
        {
            if (!globe.TryGridAt(GlobeGeodesy.FromEcef(det.Position), out Vec3 grid))
            {
                return;
            }
            eastM = grid.X;
            northM = grid.Y;
        }

        double tntKg = det.ExplosiveMassKg > 0.0 ? det.ExplosiveMassKg : 100.0;
        _structures?.NotifyBlastEpicenterAbs(eastM, northM, tntKg);
    }

    private void ApplyExplosionsAndDestructionQuality(GraphicsQualityPreset preset)
    {
        _detonationFx?.SetQualityPreset(preset);
        _shockwaveRefraction?.SetQualityPreset(preset);
        _targetDestructionAnimator?.SetQualityPreset(preset);
        _entityDestructionFx?.SetQualityPreset(preset);
    }

    private void DetachExplosionsAndDestructionForWorldRebuild()
    {
        if (_detonationFx is not null && GodotObject.IsInstanceValid(_detonationFx))
        {
            if (_cachedEpicenterHandler is not null)
            {
                _detonationFx.EpicenterRecorded -= _cachedEpicenterHandler;
            }
            _detonationFx.SetVolumetricCloudBuffer(null, false);
        }
        if (_targetDestructionAnimator is not null && GodotObject.IsInstanceValid(_targetDestructionAnimator))
        {
            _targetDestructionAnimator.SetVolumetricCloudBuffer(null, false);
        }
        if (_entityDestructionFx is not null && GodotObject.IsInstanceValid(_entityDestructionFx))
        {
            _entityDestructionFx.SetVolumetricCloudBuffer(null, false);
        }
        if (_mpAaaAudio is not null && GodotObject.IsInstanceValid(_mpAaaAudio))
        {
            _mpAaaAudio.GetParent()?.RemoveChild(_mpAaaAudio);
            _mpAaaAudio.Free();
        }
        _shockwaveRefraction?.ClearWaves();
        _targetDestructionAnimator = null;
        _entityDestructionFx = null;
        _mpFlakBurstPoolFx = null;
        _mpAaaBallisticVisuals = null;
        _mpAaaSearchlightFx = null;
        _mpAaaAudio = null;
        _mpStrategicFacilityKit = null;
        _mpStrategicPlumeRenderer = null;
        _hasCachedExplosionsAtmo = false;
        _hadVolumetricCloudBindingsLastFrame = false;
        _hadActiveBlastLightsLastFrame = false;
    }

    private void DisposeExplosionsAndDestructionOnExit()
    {
        if (_detonationFx is not null && GodotObject.IsInstanceValid(_detonationFx))
        {
            if (_cachedEpicenterHandler is not null)
            {
                _detonationFx.EpicenterRecorded -= _cachedEpicenterHandler;
            }
            _detonationFx.SetVolumetricCloudBuffer(null, false);
        }
        if (_clientDestructionSync is not null && _cachedNetDetonationHandler is not null)
        {
            _clientDestructionSync.DetonationReceived -= _cachedNetDetonationHandler;
        }
        if (_targetDestructionAnimator is not null && GodotObject.IsInstanceValid(_targetDestructionAnimator))
        {
            _targetDestructionAnimator.SetVolumetricCloudBuffer(null, false);
        }
        if (_entityDestructionFx is not null && GodotObject.IsInstanceValid(_entityDestructionFx))
        {
            _entityDestructionFx.SetVolumetricCloudBuffer(null, false);
        }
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
        using PerfTrace.MainSpan span = PerfTrace.Span("explosions");
        if (_detonationFx is null)
        {
            return;
        }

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
        }

        SyncExplosionsAndDestructionEnvironment();

        Vector3 camPos = _camera.GlobalPosition;
        _detonationFx.UpdateFx(delta, _renderOrigin, camPos);
        SyncBlastLightsToWorldRenderers();
        _targetDestructionAnimator?.Update(delta, camPos, _renderOrigin);
        _entityDestructionFx?.Update(delta, camPos);
        UpdateClientStrategicTargets(delta);
        UpdateClientAaaPresentation(delta);
        PollAircraftShockwaveBuffet(delta);
    }

    private void SyncExplosionsAndDestructionEnvironment()
    {
        SkyAtmosphereState atmo = SkyAtmosphereModel.Current;
        DirectionalLight3D? activeLight = atmo.SunElevationDegrees < 0.0f && _moon is { Visible: true }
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
        }

        if (_volumetricClouds is not null)
        {
            Texture2D? cloudTex = _volumetricClouds.CloudBufferTexture;
            bool cloudActive = _volumetricClouds.IsRenderingActiveClouds;
            _targetDestructionAnimator?.SetVolumetricCloudBuffer(cloudTex, cloudActive);
            _entityDestructionFx?.SetVolumetricCloudBuffer(cloudTex, cloudActive);

            _hadVolumetricCloudBindingsLastFrame = true;
        }
        else if (_hadVolumetricCloudBindingsLastFrame)
        {
            _targetDestructionAnimator?.SetVolumetricCloudBuffer(null, false);
            _entityDestructionFx?.SetVolumetricCloudBuffer(null, false);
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
        _mpStrategicPlumeRenderer?.SetBlastLights(posRad, colEnergy);
        _hadActiveBlastLightsLastFrame = hasLights;
    }

    private void PollAircraftShockwaveBuffet(double delta)
    {
        _shockBuffetAgeSec += Math.Clamp(delta, 0.0, 0.1);
        if (_detonationFx is null || _playerVisual is null)
        {
            return;
        }

        if (_detonationFx.EvaluateAircraftShockBuffet(
                _playerVisual.GlobalPosition,
                out Vector3 impulseDir,
                out _,
                out float joltStrength01)
            && joltStrength01 > 0.01f)
        {
            Vector3 localDir = _playerVisual.GlobalTransform.Basis.Transposed() * impulseDir;
            _shockBuffetImpulseLocal = localDir;
            _shockBuffetStrength01 = MathF.Max(_shockBuffetStrength01 * 0.55f, joltStrength01);
            _shockBuffetAgeSec = 0.0;
        }
    }

    private void ApplyClientCockpitShockJolt(ref Basis look, ref Vector3 seat, Basis aircraftBasis)
    {
        if (!GameSettings.CockpitCameraShakeEnabled || _lockCockpitLook || _headlessClient)
        {
            return;
        }

        float offsetRight = 0.0f;
        float offsetUp = 0.0f;
        float rollDeg = 0.0f;
        if (_detonationFx is { LastBlastImpulseAgeSec: < 0.45 } blastFx)
        {
            double fade = 1.0 - blastFx.LastBlastImpulseAgeSec / 0.45;
            double osc = Math.Sin(blastFx.LastBlastImpulseAgeSec * 52.0);
            float amp = (float)(0.016 * fade * fade * osc);
            Vector3 imp = blastFx.LastBlastImpulseLocal;
            offsetRight += imp.X * amp;
            offsetUp += imp.Y * amp;
            rollDeg += imp.X * amp * 55.0f;
        }
        if (_shockBuffetAgeSec < 0.45 && _shockBuffetStrength01 > 0.01f)
        {
            double fade = 1.0 - _shockBuffetAgeSec / 0.45;
            double osc = Math.Sin(_shockBuffetAgeSec * 58.0);
            float amp = (float)(0.015 * _shockBuffetStrength01 * fade * fade * osc);
            offsetRight += _shockBuffetImpulseLocal.X * amp;
            offsetUp += _shockBuffetImpulseLocal.Y * amp;
            rollDeg += _shockBuffetImpulseLocal.X * amp * 52.0f;
        }

        offsetRight = Math.Clamp(offsetRight, -0.018f, 0.018f);
        offsetUp = Math.Clamp(offsetUp, -0.018f, 0.018f);
        rollDeg = Math.Clamp(rollDeg, -1.4f, 1.4f);
        if (MathF.Abs(offsetRight) > 1e-5f || MathF.Abs(offsetUp) > 1e-5f)
        {
            seat += aircraftBasis.X * offsetRight + aircraftBasis.Y * offsetUp;
        }
        if (MathF.Abs(rollDeg) > 1e-4f)
        {
            look = look.Rotated(look.Z, Mathf.DegToRad(rollDeg));
        }
    }

    private void OnClientEntitySpawnBatch(ReadOnlySpan<EntitySpawnEntry> entries)
    {
        for (int i = 0; i < entries.Length; i++)
        {
            ref readonly EntitySpawnEntry e = ref entries[i];
            if (e.Domain == TrafficDomain.Sea)
            {
                _mpVesselLastPos[e.ActorId] = new Vec3(e.EastMeters, e.NorthMeters, e.AltitudeMeters);
            }
        }
    }

    private void OnClientEntityDespawnBatch(ReadOnlySpan<uint> actorIds32)
    {
        if (actorIds32.IsEmpty || (_mpVessels.Count == 0 && _mpVesselLastPos.Count == 0))
        {
            return;
        }

        _mpDespawnPruneScratch.Clear();
        foreach (ulong key in _mpVesselLastPos.Keys)
        {
            uint low = (uint)key;
            for (int i = 0; i < actorIds32.Length; i++)
            {
                if (actorIds32[i] == low)
                {
                    _mpDespawnPruneScratch.Add(key);
                    break;
                }
            }
        }
        for (int i = 0; i < _mpDespawnPruneScratch.Count; i++)
        {
            ulong key = _mpDespawnPruneScratch[i];
            _mpVesselLastPos.Remove(key);
            _mpVessels.Remove(key);
        }
    }

    private void HandleClientEntityEvent(in EntityEventMessage evt)
    {
        if (evt.Kind != EntityEventKind.HullBreak)
        {
            return;
        }

        bool isTankerOrBleve = evt.Param1 != 0;
        ulong seed = evt.ActorId ^ evt.Sequence;
        if (_mpVessels.TryGetValue(evt.ActorId, out MaritimeVesselSim? vessel))
        {
            vessel.ApplyNetHullBreak();
            _entityDestructionFx?.SpawnMaritimeHullBreak(
                vessel.EastM,
                vessel.NorthM,
                vessel.WaterSurfaceM,
                vessel.WaterSurfaceM,
                vessel.HeadingRad,
                vessel.Spec.LengthM,
                vessel.Spec.BeamM,
                isTankerOrBleve,
                seed);
            return;
        }

        if (_mpVesselLastPos.TryGetValue(evt.ActorId, out Vec3 pos))
        {
            _entityDestructionFx?.SpawnMaritimeHullBreak(
                pos.X, pos.Y, pos.Z, pos.Z, 0.0, 68.0, 11.0, isTankerOrBleve, seed);
        }
    }
}
