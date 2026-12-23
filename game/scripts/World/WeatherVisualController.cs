using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Coordinates continuous runtime visual and audio updates from spatial
/// <see cref="WeatherPreset.SampleAt"/> queries across sky, sun/moon directional lighting,
/// volumetric fog, SDFGI, terrain/forest lighting, regional clouds, camera-local
/// precipitation, and precipitation/thunder audio. Shared by <c>Main</c> and
/// <c>MultiplayerMain</c>.
/// </summary>
internal sealed class WeatherVisualController
{
    private readonly Godot.Environment _environment;
    private readonly DirectionalLight3D? _sun;
    private readonly DirectionalLight3D? _moon;
    private readonly TerrainWorld _terrain;
    private readonly ForestStreamer? _forests;
    private readonly StructureStreamer? _structures;
    private readonly AirfieldStreamer? _airfields;
    private readonly GroundClutterRing? _clutter;
    private readonly Cloudscape? _clouds;
    private readonly VolumetricCloudsCompositorEffect? _volumetricClouds;
    private readonly RenderOrigin? _renderOrigin;
    private readonly Func<double>? _outerRangeProvider;
    private readonly PrecipitationController? _precipitation;
    private readonly PrecipitationAudio? _precipAudio;
    private readonly bool _globe;
    private readonly float _baseSunElevationDeg;
    private double? _timeOfDayUtcHours;
    private int _dayOfYear;
    private readonly double _latitudeDeg;
    private readonly double _longitudeDeg;

    private WeatherSample? _latestSample;
    private WeatherVisualParams _latestVisual;
    private WorldSurfaceWeatherState _latestSurfaceWeather;
    private bool _hasAppliedOnce;
    private bool _wasClearBaseline = true;
    private bool _wasCloudShadowActive;
    private bool _wasAuroraActive;
    private bool _wasNightCloudActive;
    private bool _hasLastCelestial;
    private CelestialBodyState _lastCelestial;
    private Vector3 _prevCamPos;
    private bool _hasPrevCamPos;
    private double _lastWindSpeed = double.NaN;
    private double _lastWindDir = double.NaN;
    private double _lastCelestialSimTime = double.NaN;
    private GraphicsQualityPreset? _lastQualityPreset;
    private float _lastCloudFogBegin = float.NaN;
    private float _lastCloudFogEnd = float.NaN;
    private float _lastCloudFogDensity = float.NaN;
    private float _smoothedLocalSunTrans = 1.0f;
    private float _lastAppliedSunModEnergy = float.NaN;
    private double _lastAtmoUpdateSimTimeSec = double.NaN;
    private float _lastAppliedLightning;
    private int _lastPhysicalRevision = -1;
    private float _profileExposure = 1.0f;
    private float _appliedExposure = float.NaN;
    private bool _hasLastAppliedVol;
    private VolumetricAtmosphereState _lastAppliedVol;
    private GraphicsQualityPreset _lastVolQuality;
    private float _lastEnvAmbientSky = float.NaN;
    private float _lastEnvAmbientEnergy = float.NaN;
    private Color _lastEnvAmbientColor;
    private Color _lastEnvFogColor;

    public WeatherVisualController(
        Godot.Environment environment,
        DirectionalLight3D? sun,
        TerrainWorld terrain,
        ForestStreamer? forests,
        Cloudscape? clouds,
        PrecipitationController? precipitation,
        PrecipitationAudio? precipAudio,
        bool globe,
        float baseSunElevationDeg,
        DirectionalLight3D? moon = null,
        double? timeOfDayUtcHours = null,
        int dayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear,
        double latitudeDeg = CelestialEphemeris.DefaultNormandyLatitudeDeg,
        double longitudeDeg = CelestialEphemeris.DefaultNormandyLongitudeDeg,
        VolumetricCloudsCompositorEffect? volumetricClouds = null,
        RenderOrigin? renderOrigin = null,
        Func<double>? outerRangeProvider = null,
        StructureStreamer? structures = null,
        AirfieldStreamer? airfields = null,
        GroundClutterRing? clutter = null)
    {
        _environment = environment;
        _sun = sun;
        _moon = moon;
        _terrain = terrain;
        _forests = forests;
        _structures = structures;
        _airfields = airfields;
        _clutter = clutter;
        _clouds = clouds;
        _volumetricClouds = volumetricClouds;
        _renderOrigin = renderOrigin;
        _outerRangeProvider = outerRangeProvider;
        _precipitation = precipitation;
        _precipAudio = precipAudio;
        _globe = globe;
        _baseSunElevationDeg = baseSunElevationDeg;
        _timeOfDayUtcHours = timeOfDayUtcHours;
        _dayOfYear = dayOfYear;
        _latitudeDeg = latitudeDeg;
        _longitudeDeg = longitudeDeg;
    }

    public bool ForceDisableVolumetricFog { get; set; }
    internal DamReservoirAndFloodRenderer? DamHydrology { get; set; }
    public AircraftVisibilityFx? AircraftVisibility { get; set; }
    public DetonationFxSystem? DetonationFx { get; set; }
    public WeatherSample? LatestSample => _latestSample;
    public WeatherVisualParams LatestVisual => _latestVisual;
    public WorldSurfaceWeatherState LatestSurfaceWeather => _latestSurfaceWeather;

    /// <summary>The air at the observer, for the calculated atmosphere.</summary>
    private static AtmosphereInputs AtmosphereAt(
        in WeatherSample sample, in WeatherVisualParams visual, WeatherPreset preset, double eyeHeightM,
        Vector3 sunDir, Vector3 moonDir, double moonIllumination, out double cloudCover)
    {
        double groundM = sample.AltitudeMslM - sample.AltitudeAglM;
        double hazeTopM = PhysicalAtmosphere.DefaultHazeTopM;
        if (sample.VisibilityKm.HasValue)
        {
            // Haze and rain fill the air below the clouds; the clouds themselves are drawn separately.
            hazeTopM = sample.FogTopMslM
                ?? (sample.LowestCloudBaseMslM > 0.0
                    ? Math.Clamp(sample.LowestCloudBaseMslM, groundM + 200.0, groundM + 2_000.0)
                    : groundM + (preset.HazeTopM ?? PhysicalAtmosphere.DefaultHazeTopM));
        }

        double above = sample.HighestCloudTopMslM > 0.0
            ? WeatherVisualParams.SmoothStep(50.0, 650.0, sample.AltitudeMslM - sample.HighestCloudTopMslM)
            : 1.0;
        cloudCover = sample.TotalCloudCoverage * (1.0 - above);
        var medium = new AtmosphereMedium(
            sample.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm,
            Math.Clamp(hazeTopM, 50.0, 9_000.0),
            sample.LowestCloudBaseMslM > 0.0 ? sample.LowestCloudBaseMslM : 0.0,
            visual.SunDimmingFactor);
        return PhysicalAtmosphere.InputsFor(
            Math.Max(eyeHeightM, 0.0), sunDir, moonDir, moonIllumination, in medium);
    }

    /// <summary>The quality profile sets the exposure; the view may move it by up to one stop.</summary>
    private void ApplyExposure(Camera3D camera, double delta, bool force)
    {
        if (!PhysicalAtmosphere.Enabled)
        {
            return;
        }

        if (float.IsNaN(_appliedExposure) || MathF.Abs(_environment.TonemapExposure - _appliedExposure) > 1e-5f)
        {
            _profileExposure = _environment.TonemapExposure; // a quality change has written it again
        }

        float next = _profileExposure
            * PhysicalAtmosphere.ViewExposure(camera.GlobalBasis, camera.Fov, delta, force);
        if (next != _appliedExposure)
        {
            _appliedExposure = next;
            _environment.TonemapExposure = next;
        }
    }

    public void ResetCameraVelocity()
    {
        _hasPrevCamPos = false;
        _volumetricClouds?.RequestHistoryReset();
    }

    public void SetCelestialTime(double? timeOfDayUtcHours, int dayOfYear)
    {
        _timeOfDayUtcHours = timeOfDayUtcHours;
        _dayOfYear = dayOfYear;
        _lastCelestialSimTime = double.NaN;
        _lastAtmoUpdateSimTimeSec = double.NaN;
        _hasLastAppliedVol = false;
        _hasLastCelestial = false;
        _hasAppliedOnce = false;
    }

    public void Update(
        WeatherPreset? preset,
        AircraftSimulator? sim,
        IGroundSurface ground,
        TerrainOrigin origin,
        GlobeFlight? globe,
        ulong sessionSeed,
        double simTimeSec,
        double delta,
        Camera3D camera,
        bool cockpitView,
        double canopyOpenFraction,
        bool force = false)
    {
        if (preset is null)
        {
            return;
        }

        WeatherSample sample = WeatherPresetDiscovery.SampleAtObserver(
            preset, sim, ground, origin, simTimeSec, globe);
        _latestSample = sample;

        WeatherVisualParams visual = WeatherVisualParams.Compute(
            in sample, sessionSeed, simTimeSec);
        _latestVisual = visual;

        bool hasTimeOfDay = _timeOfDayUtcHours.HasValue;
        bool celestialTickDue = hasTimeOfDay && (force
            || double.IsNaN(_lastCelestialSimTime)
            || Math.Abs(simTimeSec - _lastCelestialSimTime) >= 0.5);
        GraphicsQualityPreset currentPreset = GameSettings.GraphicsQuality;
        bool qualityChanged = _lastQualityPreset != currentPreset;

        double observerLatDeg = ResolveObserverLatitudeDeg(sim, origin, globe);
        bool cloudShadowCandidate = sample.TotalCloudCoverage > CloudShadowModel.MinCloudCoverage;
        bool auroraCandidate = observerLatDeg >= AuroraSkyModel.MinLatitudeDeg
            && (hasTimeOfDay
                ? (!_hasLastCelestial || _lastCelestial.SolarElevationDeg < AuroraSkyModel.MaxSunElevationDeg)
                : _baseSunElevationDeg < AuroraSkyModel.MaxSunElevationDeg);
        bool nightCloudCandidate = hasTimeOfDay
            ? (!_hasLastCelestial || _lastCelestial.SolarElevationDeg < CloudLightingModel.NightActiveSunThresholdDeg)
            : _baseSunElevationDeg < CloudLightingModel.NightActiveSunThresholdDeg;

        if (!force
            && _hasAppliedOnce
            && !preset.HasRegions
            && visual.IsClearCalmBaseline
            && _wasClearBaseline
            && !cloudShadowCandidate
            && !_wasCloudShadowActive
            && !auroraCandidate
            && !_wasAuroraActive
            && nightCloudCandidate == _wasNightCloudActive
            && !celestialTickDue
            && !qualityChanged
            && !PhysicalAtmosphere.Enabled)
        {
            // Keep volumetric clouds live on uniform legacy presets (breezy/gusty/stormy)
            // while keeping calm strictly zero-overhead once initialized.
            if (_volumetricClouds is { Enabled: true }
                && _renderOrigin is not null
                && VolumetricCloudModel.TryGetFallbackUniformClouds(preset.Name, out _, out _, out _))
            {
                (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
                SkyAtmosphereState curAtmo = SkyAtmosphereModel.Current;
                CloudLightingModel.NightCloudLightingParams curNight = default;
                _volumetricClouds.UpdateFrameState(
                    preset,
                    sessionSeed,
                    origin,
                    _renderOrigin,
                    in sample,
                    in curAtmo,
                    in curNight,
                    new Vector3(sx, sy, sz),
                    simTimeSec,
                    _outerRangeProvider?.Invoke() ?? TerrainWorld.DefaultViewRangeMeters,
                    _environment,
                    camera,
                    GraphicsQualityApplier.CloudQuality(currentPreset, camera.GetViewport()));
                _volumetricClouds.SyncPublishedTexturesOnMainThread();
                ApplyVolumetricCloudBuffer(
                    _volumetricClouds.CloudBufferTexture,
                    _volumetricClouds.IsRenderingActiveClouds);
                VolumetricCloudShadowBinding shadowBinding = _volumetricClouds.GetPublishedShadowBinding(
                    _renderOrigin, curAtmo.SunElevationDegrees, curAtmo.OvercastFactor);
                ApplyVolumetricShadowBindings(in shadowBinding);

                Vector3 fbSunDir = new(sx, sy, sz);
                EvaluateAircraftCloudState(
                    preset,
                    sessionSeed,
                    origin,
                    sim,
                    camera,
                    in sample,
                    in curAtmo,
                    fbSunDir,
                    simTimeSec,
                    delta,
                    uniformFallback: true,
                    out float fbCloudImmersion,
                    out float fbSunMod);
                ApplyLocalSunShadowModulation(in curAtmo, fbSunMod);
                if (fbCloudImmersion > CanopyWeatherFxModel.CloudMistActiveThreshold
                    || PrecipitationController.Current.CloudMistIntensity > 0.0f)
                {
                    _precipitation?.UpdateFrom(
                        in visual, in curAtmo, camera.GlobalPosition, Vector3.Zero, delta, cockpitView, fbCloudImmersion);
                }
            }
            else if (_volumetricClouds is not null)
            {
                ApplyVolumetricCloudBuffer(null, false);
                ApplyVolumetricShadowBindings(default);
            }

            return;
        }

        SkyAtmosphereState atmo;
        Vector3 sunDir;
        Vector3 moonDir;
        float moonIllum;

        if (hasTimeOfDay)
        {
            CelestialBodyState celestial;
            if (celestialTickDue || !_hasLastCelestial)
            {
                _lastCelestialSimTime = simTimeSec;
                double utcHours = _timeOfDayUtcHours!.Value + simTimeSec / 3600.0;
                celestial = CelestialEphemeris.Evaluate(
                    utcHours, _latitudeDeg, _longitudeDeg, _dayOfYear);
                _lastCelestial = celestial;
                _hasLastCelestial = true;
            }
            else
            {
                celestial = _lastCelestial;
            }

            atmo = SkyAtmosphereModel.Evaluate(in celestial, in visual);
            sunDir = new Vector3(
                (float)celestial.SunDirX, (float)celestial.SunDirY, (float)celestial.SunDirZ);
            moonDir = new Vector3(
                (float)celestial.MoonDirX, (float)celestial.MoonDirY, (float)celestial.MoonDirZ);
            moonIllum = (float)celestial.LunarIllumination;
        }
        else
        {
            atmo = SkyAtmosphereModel.Evaluate(_baseSunElevationDeg, in visual);
            if (_baseSunElevationDeg >= 0.0f)
            {
                sunDir = _sun is not null
                    ? _sun.GlobalTransform.Basis.Z.Normalized()
                    : new Vector3(-0.426f, 0.669f, 0.609f);
                moonDir = new Vector3(0.350f, 0.410f, -0.842f);
            }
            else
            {
                (double sx, double sy, double sz) =
                    CelestialEphemeris.DirectionFromAzimuthElevation(215.0, _baseSunElevationDeg);
                sunDir = new Vector3((float)sx, (float)sy, (float)sz);
                float moonPitch = SkyAtmosphereModel.DirectionalLightElevationDegrees(_baseSunElevationDeg);
                (double mx, double my, double mz) =
                    CelestialEphemeris.DirectionFromAzimuthElevation(215.0, moonPitch);
                moonDir = new Vector3((float)mx, (float)my, (float)mz);
            }

            moonIllum = atmo.MoonIllumination;
        }

        atmo = PhysicalAtmosphere.Update(
            in atmo, AtmosphereAt(in sample, in visual, preset, sim is null ? camera.GlobalPosition.Y : sample.AltitudeMslM,
                sunDir, moonDir, moonIllum, out double cloudCover),
            visual.SunDimmingFactor, cloudCover, force);
        ApplyExposure(camera, delta, force);

        AuroraSkyModel.AuroraSkyParams aurora = AuroraSkyModel.Compute(
            observerLatDeg,
            atmo.SunElevationDegrees,
            atmo.OvercastFactor,
            moonIllum,
            simTimeSec);
        AuroraSkyModel.Current = aurora;

        CloudLightingModel.NightCloudLightingParams nightClouds =
            CloudLightingModel.EvaluateNightCloudLighting(
                sunElevationDeg: atmo.SunElevationDegrees,
                moonDirection: (moonDir.X, moonDir.Y, moonDir.Z),
                moonIllumination: moonIllum,
                auroraStrength: AuroraSkyModel.Current.Strength,
                overcastWeight: atmo.OvercastFactor,
                lightningFlash: atmo.LightningFlash);

        bool lightningActive = atmo.LightningFlash > 0.001f || _lastAppliedLightning > 0.001f;
        bool spatialTickDue = double.IsNaN(_lastAtmoUpdateSimTimeSec)
            || Math.Abs(simTimeSec - _lastAtmoUpdateSimTimeSec) >= 0.20;
        bool atmoNeedsUpdate = force
            || !_hasAppliedOnce
            || (visual.IsClearCalmBaseline != _wasClearBaseline)
            || celestialTickDue
            || qualityChanged
            || lightningActive
            || (!visual.IsClearCalmBaseline && spatialTickDue)
            || PhysicalAtmosphere.Revision != _lastPhysicalRevision;

        if (atmoNeedsUpdate)
        {
            _lastAtmoUpdateSimTimeSec = simTimeSec;
            _lastPhysicalRevision = PhysicalAtmosphere.Revision;
            PhysicalAtmosphere.ApplyFog(_environment);
            _lastAppliedLightning = atmo.LightningFlash;
            _lastQualityPreset = currentPreset;
            SkyAtmosphereApplier.PublishCurrent(
                atmo, sunDir, moonDir, moonIllum, (float)simTimeSec);

            if (_environment.Sky is not null)
            {
                Material nextMat = SkyAtmosphereApplier.EnsureAndApplySkyMaterial(
                    _environment.Sky.SkyMaterial, atmo, _globe);
                if (!ReferenceEquals(nextMat, _environment.Sky.SkyMaterial))
                {
                    _environment.Sky.SkyMaterial = nextMat;
                }
            }

            if (float.IsNaN(_lastEnvAmbientSky)
                || MathF.Abs(atmo.AmbientSkyContribution - _lastEnvAmbientSky) > 1e-4f)
            {
                _lastEnvAmbientSky = atmo.AmbientSkyContribution;
                _environment.AmbientLightSkyContribution = atmo.AmbientSkyContribution;
            }

            float nextAmbientEnergy = SkyAtmosphereModel.ComputeAmbientLightEnergy(in atmo);
            if (float.IsNaN(_lastEnvAmbientEnergy)
                || MathF.Abs(nextAmbientEnergy - _lastEnvAmbientEnergy) > 1e-4f)
            {
                _lastEnvAmbientEnergy = nextAmbientEnergy;
                _environment.AmbientLightEnergy = nextAmbientEnergy;
            }

            Color nextAmbientCol = SkyAtmosphereApplier.ToColor(
                SkyAtmosphereModel.ComputeAmbientLightColor(in atmo));
            if (float.IsNaN(_lastEnvAmbientSky)
                || !_hasAppliedOnce
                || MathF.Abs(nextAmbientCol.R - _lastEnvAmbientColor.R) > 1e-4f
                || MathF.Abs(nextAmbientCol.G - _lastEnvAmbientColor.G) > 1e-4f
                || MathF.Abs(nextAmbientCol.B - _lastEnvAmbientColor.B) > 1e-4f)
            {
                _lastEnvAmbientColor = nextAmbientCol;
                _environment.AmbientLightColor = nextAmbientCol;
            }

            Color nextFogCol = SkyAtmosphereApplier.ToColor(atmo.FogLightColor);
            if (!_hasLastAppliedVol
                || MathF.Abs(nextFogCol.R - _lastEnvFogColor.R) > 1e-4f
                || MathF.Abs(nextFogCol.G - _lastEnvFogColor.G) > 1e-4f
                || MathF.Abs(nextFogCol.B - _lastEnvFogColor.B) > 1e-4f)
            {
                _lastEnvFogColor = nextFogCol;
                _environment.FogLightColor = nextFogCol;
            }

            SkyAtmosphereApplier.ApplyCelestialLights(
                _sun, _moon, atmo, sunDir, moonDir,
                useExactSunDirection: hasTimeOfDay,
                useExactMoonDirection: hasTimeOfDay);
            _lastAppliedSunModEnergy = float.NaN;

            GraphicsQualityProfile qualityProfile =
                GraphicsQualityApplier.ResolveProfile(currentPreset, camera.GetViewport());
            double hazeTopM = sample.FogTopMslM is double fogTopMsl
                ? Math.Max(200.0, fogTopMsl - (sample.AltitudeMslM - sample.AltitudeAglM))
                : (preset.HazeTopM ?? 2500.0);
            VolumetricAtmosphereState vol = VolumetricAtmosphereModel.Compute(
                atmo.SunElevationDegrees,
                visual.EffectiveVisibilityKm,
                hazeTopM,
                atmo.OvercastFactor,
                visual.PrecipitationIntensity,
                qualityProfile.VolumetricFogEnabled && !ForceDisableVolumetricFog && !atmo.Physical,
                qualityProfile.SdfgiEnabled);
            if (force || !_hasLastAppliedVol || _lastVolQuality != currentPreset || _lastAppliedVol != vol)
            {
                _hasLastAppliedVol = true;
                _lastVolQuality = currentPreset;
                _lastAppliedVol = vol;
                GraphicsQualityApplier.ApplyVolumetricAndSdfgi(
                    _environment, in qualityProfile, in vol);
            }

            bool sunIsMainLight = SkyAtmosphereApplier.SunIsMainLight(in atmo);
            Vector3 activeLightDir = !sunIsMainLight && _moon is { Visible: true }
                ? _moon.GlobalTransform.Basis.Z.Normalized()
                : sunDir;

            _terrain.SetSkyAndSun(
                activeLightDir,
                SkyAtmosphereApplier.ToColor(atmo.SunDiscColor),
                atmo.DirectionalLightEnergy,
                SkyAtmosphereApplier.ToColor(atmo.SkyTopColor),
                SkyAtmosphereApplier.ToColor(atmo.SkyHorizonColor),
                SkyAtmosphereApplier.ToColor(atmo.SkySolarHorizonColor),
                SkyAtmosphereApplier.ToColor(atmo.SkyAntiSolarHorizonColor),
                SkyAtmosphereApplier.ToColor(atmo.FogLightColor),
                atmo.LowSunFactor * (1.0f - atmo.NightFactor),
                _environment.FogSkyAffect,
                atmo.OvercastFactor);

            float activeDirectionalEnergy = !sunIsMainLight && _moon is not null
                ? _moon.LightEnergy
                : atmo.DirectionalLightEnergy;
            _forests?.SetLighting(atmo.SunElevationDegrees, activeDirectionalEnergy);
            _clutter?.SetLighting(atmo.SunElevationDegrees);
            _clouds?.UpdateAtmosphere(atmo, activeLightDir, atmo.LightningFlash);

            if (force
                || double.IsNaN(_lastWindSpeed)
                || Math.Abs(sample.WindSpeedMs - _lastWindSpeed) > 0.25
                || Math.Abs(sample.WindDirectionDeg - _lastWindDir) > 1.5)
            {
                _lastWindSpeed = sample.WindSpeedMs;
                _lastWindDir = sample.WindDirectionDeg;
                _terrain.SetWind(sample.WindSpeedMs, sample.WindDirectionDeg);
                _forests?.SetWind(sample.WindSpeedMs, sample.WindDirectionDeg, sample.TurbulenceIntensity);
                _clutter?.SetWindParams(sample.WindSpeedMs, sample.WindDirectionDeg);
            }
        }

        SkyAtmosphereApplier.ApplyAuroraParameters(
            _environment.Sky?.SkyMaterial, in aurora, force: force);
        _wasAuroraActive = aurora.Active;

        _clouds?.UpdateNightLighting(in nightClouds, force: force);
        _wasNightCloudActive = nightClouds.Active;

        float aircraftCloudImmersion = 0.0f;
        if (_volumetricClouds is { Enabled: true } && _renderOrigin is not null)
        {
            _volumetricClouds.UpdateFrameState(
                preset,
                sessionSeed,
                origin,
                _renderOrigin,
                in sample,
                in atmo,
                in nightClouds,
                sunDir,
                simTimeSec,
                _outerRangeProvider?.Invoke() ?? TerrainWorld.DefaultViewRangeMeters,
                _environment,
                camera,
                GraphicsQualityApplier.CloudQuality(currentPreset, camera.GetViewport()),
                forceReset: force);
            _volumetricClouds.SyncPublishedTexturesOnMainThread();
            ApplyVolumetricCloudBuffer(
                _volumetricClouds.CloudBufferTexture,
                _volumetricClouds.IsRenderingActiveClouds);
            VolumetricCloudShadowBinding shadowBinding = _volumetricClouds.GetPublishedShadowBinding(
                _renderOrigin, atmo.SunElevationDegrees, atmo.OvercastFactor);
            ApplyVolumetricShadowBindings(in shadowBinding, force: force);

            bool isUniformFallback = !preset.HasRegions
                && sample.TotalCloudCoverage <= VolumetricCloudModel.MinActiveCoverage
                && VolumetricCloudModel.TryGetFallbackUniformClouds(preset.Name, out _, out _, out _);
            EvaluateAircraftCloudState(
                preset,
                sessionSeed,
                origin,
                sim,
                camera,
                in sample,
                in atmo,
                sunDir,
                simTimeSec,
                delta,
                isUniformFallback,
                out aircraftCloudImmersion,
                out float localSunMod);
            ApplyLocalSunShadowModulation(in atmo, localSunMod);
        }
        else
        {
            ApplyVolumetricCloudBuffer(null, false);
            ApplyVolumetricShadowBindings(default, force: force);
            _smoothedLocalSunTrans = 1.0f;
        }

        float cloudBaseM = sample.LowestCloudBaseMslM > 0.0
            ? (float)sample.LowestCloudBaseMslM
            : CloudShadowModel.DefaultCloudBaseMeters;
        _terrain.SetCloudShadows(
            (float)sample.TotalCloudCoverage,
            atmo.SunElevationDegrees,
            sunDir,
            (float)sample.WindSpeedMs,
            (float)sample.WindDirectionDeg,
            cloudBaseM,
            simTimeSec,
            force: force);
        _wasCloudShadowActive = cloudShadowCandidate
            && atmo.SunElevationDegrees > CloudShadowModel.MinSunElevationDeg;

        WorldSurfaceWeatherState surfaceWx = WorldSurfaceWeatherModel.Compute(
            visual.RainIntensity,
            visual.SnowIntensity,
            atmo.OvercastFactor,
            atmo.SunElevationDegrees,
            simTimeSec);
        _latestSurfaceWeather = surfaceWx;
        float wxWet = (float)surfaceWx.Wetness;
        float wxPud = (float)surfaceWx.PuddleFill;
        float wxSnow = (float)surfaceWx.SnowCover;
        float wxTime = (float)surfaceWx.FlowTimeSec;
        float wxSss = (float)surfaceWx.FoliageSssScale;
        _terrain.SetSurfaceWeather(wxWet, wxPud, wxSnow, wxTime, force: force);
        _structures?.SetSurfaceWeather(wxWet, wxPud, wxSnow, wxTime, force: force);
        _forests?.SetSurfaceWeather(wxWet, wxSnow, wxSss, force: force);
        _clutter?.SetSurfaceWeather(wxWet, wxSnow, wxSss, force: force);

        Vector3 camPos = camera.GlobalPosition;
        Vector3 camVel = Vector3.Zero;
        if (_hasPrevCamPos && delta > 1e-4)
        {
            Vector3 rawVel = (camPos - _prevCamPos) / (float)delta;
            if (rawVel.LengthSquared() < 600.0f * 600.0f)
            {
                camVel = rawVel;
            }
        }
        _prevCamPos = camPos;
        _hasPrevCamPos = true;

        _precipitation?.UpdateFrom(in visual, in atmo, camPos, camVel, delta, cockpitView, aircraftCloudImmersion);
        _precipAudio?.UpdateFrom(in visual, cockpitView, canopyOpenFraction, delta);

        _hasAppliedOnce = true;
        _wasClearBaseline = visual.IsClearCalmBaseline;

        if (_clouds is not null
            && (_lastCloudFogBegin != _environment.FogDepthBegin
                || _lastCloudFogEnd != _environment.FogDepthEnd
                || _lastCloudFogDensity != _environment.FogDensity))
        {
            _lastCloudFogBegin = _environment.FogDepthBegin;
            _lastCloudFogEnd = _environment.FogDepthEnd;
            _lastCloudFogDensity = _environment.FogDensity;
            _clouds.SetFogParameters(
                _environment.FogDepthBegin,
                _environment.FogDepthEnd,
                _environment.FogDepthCurve,
                _environment.FogDensity,
                _environment.FogSkyAffect,
                _environment.FogAerialPerspective);
        }
    }

    private void ApplyVolumetricCloudBuffer(Texture2D? cloudTex, bool active)
    {
        _terrain.SetVolumetricCloudBuffer(cloudTex, active);
        DamHydrology?.SetVolumetricCloudBuffer(cloudTex, active);
        AircraftVisibility?.SetVolumetricCloudBuffer(cloudTex, active);
        DetonationFx?.SetVolumetricCloudBuffer(cloudTex, active);
    }

    private void ApplyVolumetricShadowBindings(in VolumetricCloudShadowBinding binding, bool force = false)
    {
        _terrain.SetVolumetricCloudShadowMap(in binding, force: force);
        _forests?.SetVolumetricCloudShadowMap(in binding, force: force);
        _structures?.SetVolumetricCloudShadowMap(in binding, force: force);
        _airfields?.SetVolumetricCloudShadowMap(in binding, force: force);
        _clutter?.SetVolumetricCloudShadowMap(in binding, force: force);
    }

    /// <summary>
    /// Cloud at the aircraft (mist on the canopy) and direct sun on the aircraft, both from the shared
    /// cloud model: the same cloud that is drawn and that AI pilots cannot see through (spec 0082).
    /// </summary>
    private void EvaluateAircraftCloudState(
        WeatherPreset preset,
        ulong sessionSeed,
        TerrainOrigin origin,
        AircraftSimulator? sim,
        Camera3D camera,
        in WeatherSample sample,
        in SkyAtmosphereState atmo,
        Vector3 sunDir,
        double simTimeSec,
        double delta,
        bool uniformFallback,
        out float cloudImmersion,
        out float localSunMod)
    {
        cloudImmersion = 0.0f;
        localSunMod = 1.0f;
        if (_volumetricClouds is null || _renderOrigin is null || !_volumetricClouds.Enabled)
        {
            _smoothedLocalSunTrans = 1.0f;
            return;
        }

        if (!ReferenceEquals(preset, _cloudFieldPreset) || sessionSeed != _cloudFieldSeed)
        {
            (_cloudFieldPreset, _cloudFieldSeed) = (preset, sessionSeed);
            _cloudField = CloudFields.Create(preset, sessionSeed);
        }

        if (_cloudField is not { HasClouds: true } field)
        {
            _smoothedLocalSunTrans = 1.0f;
            return;
        }

        Vector3 obsRender = camera.GlobalPosition;
        Vec3 observer = sim?.State.Position ?? new Vec3(
            _renderOrigin.AbsoluteEast(obsRender.X), _renderOrigin.AbsoluteNorth(obsRender.Z), sample.AltitudeMslM);
        observer += new Vec3(origin.Easting, origin.Northing, 0.0);
        cloudImmersion = (float)(1.0 - Math.Exp(-ImmersionPathM * field.ExtinctionAt(observer, simTimeSec)));

        double targetSunTrans = 1.0;
        if (atmo.SunElevationDegrees > VolumetricCloudModel.ShadowMapMinSunElevationDeg && sunDir.Y > 0.02f)
        {
            double path = Math.Clamp((SunPathTopM - observer.Z) / sunDir.Y, 0.0, SunPathMaxM);
            Vec3 toSun = SimBridge.ToSim(sunDir) * path;
            targetSunTrans = Math.Exp(-field.OpticalDepth(observer, observer + toSun, simTimeSec, SunPathStopAt));
        }

        float dt = (float)Math.Clamp(delta, 0.0, 0.1);
        float blend = dt > 0.0f ? 1.0f - MathF.Exp(-dt * 2.2f) : 1.0f;
        _smoothedLocalSunTrans += ((float)targetSunTrans - _smoothedLocalSunTrans) * blend;

        float minFloor = uniformFallback ? 0.58f : 0.78f;
        localSunMod = minFloor + (1.0f - minFloor) * Math.Clamp(_smoothedLocalSunTrans, 0.0f, 1.0f);
    }

    private void ApplyLocalSunShadowModulation(in SkyAtmosphereState atmo, float localSunMod)
    {
        if (_sun is null || atmo.SunElevationDegrees <= VolumetricCloudModel.ShadowMapMinSunElevationDeg)
        {
            return;
        }

        float targetEnergy = MathF.Max(0.05f, atmo.DirectionalLightEnergy * localSunMod);
        if (float.IsNaN(_lastAppliedSunModEnergy) || MathF.Abs(targetEnergy - _lastAppliedSunModEnergy) > 0.004f)
        {
            _lastAppliedSunModEnergy = targetEnergy;
            _sun.LightEnergy = targetEnergy;
        }
    }

    private const double ImmersionPathM = 250.0;  // full mist from about 0.01 per metre
    private const double SunPathTopM = 15_000.0;  // above every cloud
    private const double SunPathMaxM = 40_000.0;
    private const double SunPathStopAt = 4.0;     // 2 % of the sun is left

    private CloudFieldModel? _cloudField;
    private WeatherPreset? _cloudFieldPreset;
    private ulong _cloudFieldSeed;

    private double ResolveObserverLatitudeDeg(
        AircraftSimulator? sim,
        TerrainOrigin origin,
        GlobeFlight? globe)
    {
        if (globe is not null)
        {
            return globe.GeodeticPosition.Latitude / GlobeGeodesy.Degrees;
        }

        if (origin.Easting != 0.0 || origin.Northing != 0.0)
        {
            double east = sim is not null ? origin.Easting + sim.State.Position.X : origin.Easting;
            double north = sim is not null ? origin.Northing + sim.State.Position.Y : origin.Northing;
            return GlobeGeodesy.Unproject(east, north).Latitude / GlobeGeodesy.Degrees;
        }

        return _latitudeDeg;
    }
}
