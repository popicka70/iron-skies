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
internal sealed partial class WeatherVisualController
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
    private bool _wasAuroraActive;
    private bool _wasNightCloudActive;
    private bool _hasLastCelestial;
    private CelestialBodyState _lastCelestial;
    private Vector3 _prevCamPos;
    private bool _hasPrevCamPos;
    private double _lastWindSpeed = double.NaN;
    private double _lastWindDir = double.NaN;
    private double _lastCelestialSimTime = double.NaN;
    private double _lastCelestialLatDeg = double.NaN;
    private double _lastCelestialLonDeg = double.NaN;
    private GraphicsQualityPreset? _lastQualityPreset;
    private float _lastCloudFogBegin = float.NaN;
    private float _lastCloudFogEnd = float.NaN;
    private float _lastCloudFogDensity = float.NaN;
    private float _smoothedLocalSunTrans = 1.0f;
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

    private readonly WeatherWatch _watch = new();

    public bool ForceDisableVolumetricFog { get; set; }
    internal DamReservoirAndFloodRenderer? DamHydrology { get; set; }
    public AircraftVisibilityFx? AircraftVisibility { get; set; }
    public DetonationFxSystem? DetonationFx { get; set; }
    public WeatherSample? LatestSample => _latestSample;

    /// <summary>The weather around the pilot has changed clearly since the start or the last report.</summary>
    public Action<WeatherSample>? WeatherReported { get; set; }

    /// <summary>Air near the ground at the observer for weather that varies; for windsocks.</summary>
    internal static WeatherSample? NearSurface { get; private set; }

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

        // Haze freezes to crystals in hard frost. Estimate: from -4 °C at the ground, all of it at -7 °C,
        // which is near the coldest weather that the generator makes.
        double groundC = 15.0 + sample.SurfaceTemperatureOffsetC;
        PhysicalAtmosphere.IceHaze = (float)(WeatherVisualParams.SmoothStep(4.0, 7.0, -groundC)
            * (1.0 - WeatherVisualParams.SmoothStep(20.0, 45.0, sample.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm)));
        var medium = new AtmosphereMedium(
            sample.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm,
            Math.Clamp(hazeTopM, 50.0, 9_000.0),
            sample.LowestCloudBaseMslM > 0.0 ? sample.LowestCloudBaseMslM : 0.0,
            WeatherVisualParams.DirectSunShare(in sample));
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
        _lastCelestialLatDeg = double.NaN;
        _lastCelestialLonDeg = double.NaN;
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
        double groundM = sample.AltitudeMslM - sample.AltitudeAglM;
        if (preset.Regions.Count == 0 && sample.FogTopMslM is { } fogTopM)
        {
            // Haze fills the valley; it does not climb over the ridge below the aircraft (spec 0086).
            sample = sample with { FogTopMslM = fogTopM - groundM + ValleyFloorM(sim, origin, camera, groundM) };
        }

        _latestSample = sample;
        NearSurface = preset.Varies
            ? preset.SampleAt(
                sample.LatitudeDeg, sample.LongitudeDeg, groundM + WeatherPreset.ReferenceHeightM, simTimeSec, groundM)
            : null;
        if (!force && NearSurface is { } near && _watch.Check(in near, simTimeSec))
        {
            WeatherReported?.Invoke(near);
        }


        WeatherVisualParams visual = WeatherVisualParams.Compute(
            in sample, sessionSeed, simTimeSec);
        _latestVisual = visual;
        UpdateCloudField(preset, sessionSeed);
        visual = AtObserver(in visual, in sample, sim, ground, origin, camera, simTimeSec);

        bool hasTimeOfDay = _timeOfDayUtcHours.HasValue;
        (double observerLatDeg, double observerLonDeg) = ResolveObserverGeodeticDeg(sim, origin, globe);
        bool observerMovedForEphemeris = globe is not null
            && (double.IsNaN(_lastCelestialLatDeg)
                || Math.Abs(observerLatDeg - _lastCelestialLatDeg) >= CelestialObserverMoveThresholdDeg
                || Math.Abs(GlobalBiomeModel.WrapDeltaLonDeg(observerLonDeg - _lastCelestialLonDeg)) >= CelestialObserverMoveThresholdDeg);
        bool celestialTickDue = hasTimeOfDay && (force
            || double.IsNaN(_lastCelestialSimTime)
            || Math.Abs(simTimeSec - _lastCelestialSimTime) >= 0.5
            || observerMovedForEphemeris);
        GraphicsQualityPreset currentPreset = GameSettings.GraphicsQuality;
        bool qualityChanged = _lastQualityPreset != currentPreset;

        double auroraAbsLatDeg = Math.Abs(observerLatDeg);
        bool auroraCandidate = auroraAbsLatDeg >= AuroraSkyModel.MinLatitudeDeg
            && (hasTimeOfDay
                ? (!_hasLastCelestial || _lastCelestial.SolarElevationDeg < AuroraSkyModel.MaxSunElevationDeg)
                : _baseSunElevationDeg < AuroraSkyModel.MaxSunElevationDeg);
        bool nightCloudCandidate = hasTimeOfDay
            ? (!_hasLastCelestial || _lastCelestial.SolarElevationDeg < CloudLightingModel.NightActiveSunThresholdDeg)
            : _baseSunElevationDeg < CloudLightingModel.NightActiveSunThresholdDeg;

        if (!force
            && _hasAppliedOnce
            && !preset.Varies
            && visual.IsClearCalmBaseline
            && _wasClearBaseline
            && sample.TotalCloudCoverage <= MinShadowCoverage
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
                    GraphicsQualityApplier.CloudQuality(currentPreset, camera.GetViewport()),
                    _lightning);
                _volumetricClouds.SyncPublishedTexturesOnMainThread();
                ApplyVolumetricCloudBuffer(
                    _volumetricClouds.CloudBufferTexture,
                    _volumetricClouds.IsRenderingActiveClouds);

                Vector3 fbSunDir = new(sx, sy, sz);
                EvaluateAircraftCloudState(
                    origin,
                    sim,
                    camera,
                    in sample,
                    fbSunDir,
                    simTimeSec,
                    delta,
                    out float fbCloudImmersion);
                ApplySunlight(in curAtmo, in visual, in sample);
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
                CloudSunlight.Reset();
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
                double ephLatDeg = globe is not null ? observerLatDeg : _latitudeDeg;
                double ephLonDeg = globe is not null ? observerLonDeg : _longitudeDeg;
                _lastCelestialLatDeg = ephLatDeg;
                _lastCelestialLonDeg = ephLonDeg;
                double utcHours = _timeOfDayUtcHours!.Value + simTimeSec / 3600.0;
                celestial = CelestialEphemeris.Evaluate(
                    utcHours, ephLatDeg, ephLonDeg, _dayOfYear);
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
            auroraAbsLatDeg,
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
                _lightning,
                forceReset: force);
            _volumetricClouds.SyncPublishedTexturesOnMainThread();
            ApplyVolumetricCloudBuffer(
                _volumetricClouds.CloudBufferTexture,
                _volumetricClouds.IsRenderingActiveClouds);
            EvaluateAircraftCloudState(
                origin,
                sim,
                camera,
                in sample,
                SkyAtmosphereApplier.SunIsMainLight(in atmo) ? sunDir : moonDir,
                simTimeSec,
                delta,
                out aircraftCloudImmersion);
        }
        else
        {
            ApplyVolumetricCloudBuffer(null, false);
            _smoothedLocalSunTrans = 1.0f;
        }

        ApplySunlight(in atmo, in visual, in sample);

        WorldSurfaceWeatherState surfaceWx = WorldSurfaceWeatherModel.Compute(
            _latestVisual.RainIntensity,
            _latestVisual.SnowIntensity,
            atmo.OvercastFactor,
            atmo.SunElevationDegrees,
            simTimeSec);
        surfaceWx = UpdateGround(preset, sessionSeed, in surfaceWx, in sample, sim, origin, camera, simTimeSec);
        _latestSurfaceWeather = surfaceWx;
        float wxSss = (float)surfaceWx.FoliageSssScale;
        _forests?.SetSssScale(wxSss, force);
        _clutter?.SetSssScale(wxSss, force);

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
        _precipAudio?.UpdateFrom(in visual, cockpitView, canopyOpenFraction, delta, _lightning.ThunderDistanceM, camVel.Length());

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

    /// <summary>
    /// Cloud at the aircraft (mist on the canopy) and direct light on the aircraft, both from the shared
    /// cloud model: the same cloud that is drawn and that AI pilots cannot see through (spec 0082).
    /// </summary>
    private void EvaluateAircraftCloudState(
        TerrainOrigin origin,
        AircraftSimulator? sim,
        Camera3D camera,
        in WeatherSample sample,
        Vector3 lightDir,
        double simTimeSec,
        double delta,
        out float cloudImmersion)
    {
        cloudImmersion = 0.0f;
        if (_renderOrigin is null)
        {
            _smoothedLocalSunTrans = 1.0f;
            return;
        }

        if (_cloudField is not { HasClouds: true } field)
        {
            _smoothedLocalSunTrans = 1.0f;
            return;
        }

        Vec3 observer = ObserverOnGrid(sim, origin, camera, sample.AltitudeMslM);
        cloudImmersion = (float)(1.0 - Math.Exp(-ImmersionPathM * field.ExtinctionAt(observer, simTimeSec)));

        double path = Math.Clamp((SunPathTopM - observer.Z) / Math.Max(lightDir.Y, 0.02f), 0.0, SunPathMaxM);
        Vec3 toLight = SimBridge.ToSim(lightDir) * path;
        double target = Math.Exp(-field.OpticalDepth(observer, observer + toLight, simTimeSec, SunPathStopAt));

        float dt = (float)Math.Clamp(delta, 0.0, 0.1);
        float blend = dt > 0.0f ? 1.0f - MathF.Exp(-dt * 2.2f) : 1.0f;
        _smoothedLocalSunTrans += ((float)target - _smoothedLocalSunTrans) * blend;
    }

    /// <summary>
    /// Gives the main light the energy that reaches the camera through the clouds, and publishes the map
    /// from which world shaders take the share at their own position.
    /// </summary>
    private void ApplySunlight(in SkyAtmosphereState atmo, in WeatherVisualParams visual, in WeatherSample sample)
    {
        float effectShare = (float)visual.SunDimmingFactor;
        float belowClouds = (float)WeatherVisualParams.DirectSunShare(in sample);
        float cameraShare = MathF.Max(_smoothedLocalSunTrans, CloudSunlight.MinShare);
        CloudShadowBinding map = default;
        if (_renderOrigin is not null)
        {
            _volumetricClouds?.TryGetShadowBinding(_renderOrigin, out map);
        }

        DirectionalLight3D? main = SkyAtmosphereApplier.SunIsMainLight(in atmo) ? _sun : _moon;
        if (atmo.Physical || ReferenceEquals(main, _sun))
        {
            float flash = atmo.LightningFlash * SkyAtmosphereModel.FlashEnergy;
            float clear = atmo.Physical
                ? PhysicalAtmosphere.MainLightEnergy
                : MathF.Max(atmo.DirectionalLightEnergy - flash, 0.0f) / effectShare;
            float energy = clear * cameraShare + flash;
            if (main is not null && MathF.Abs(main.LightEnergy - energy) > 0.001f * energy)
            {
                main.LightEnergy = energy;
            }
        }
        else
        {
            cameraShare = effectShare; // the hand-picked moonlight keeps its average
        }

        CloudSunlight.Publish(in map, cameraShare, belowClouds, effectShare, _renderOrigin?.Globe is not null);
    }

    private const double MinShadowCoverage = 0.05;
    private const double CelestialObserverMoveThresholdDeg = 0.05;
    private const double ImmersionPathM = 250.0;  // full mist from about 0.01 per metre
    private const double SunPathTopM = 15_000.0;  // above every cloud
    private const double SunPathMaxM = 40_000.0;
    private const double SunPathStopAt = 4.0;     // 2 % of the sun is left

    private (double LatDeg, double LonDeg) ResolveObserverGeodeticDeg(
        AircraftSimulator? sim,
        TerrainOrigin origin,
        GlobeFlight? globe)
    {
        if (globe is not null)
        {
            return (
                globe.GeodeticPosition.Latitude / GlobeGeodesy.Degrees,
                GlobalBiomeModel.WrapLonDeg(globe.GeodeticPosition.Longitude / GlobeGeodesy.Degrees));
        }

        if (origin.Easting != 0.0 || origin.Northing != 0.0)
        {
            double east = sim is not null ? origin.Easting + sim.State.Position.X : origin.Easting;
            double north = sim is not null ? origin.Northing + sim.State.Position.Y : origin.Northing;
            GlobeGeodesy.Geodetic geo = GlobeGeodesy.Unproject(east, north);
            return (
                geo.Latitude / GlobeGeodesy.Degrees,
                GlobalBiomeModel.WrapLonDeg(geo.Longitude / GlobeGeodesy.Degrees));
        }

        return (_latitudeDeg, _longitudeDeg);
    }

    private double ResolveObserverLatitudeDeg(
        AircraftSimulator? sim,
        TerrainOrigin origin,
        GlobeFlight? globe) => ResolveObserverGeodeticDeg(sim, origin, globe).LatDeg;
}
