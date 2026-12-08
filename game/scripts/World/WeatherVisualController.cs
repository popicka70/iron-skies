using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Coordinates continuous runtime visual and audio updates from spatial
/// <see cref="WeatherPreset.SampleAt"/> queries across sky, sun, fog, terrain/forest
/// lighting, regional clouds, camera-local precipitation, and precipitation/thunder audio.
/// Shared by <c>Main</c> and <c>MultiplayerMain</c>.
/// </summary>
internal sealed class WeatherVisualController
{
    private readonly Godot.Environment _environment;
    private readonly DirectionalLight3D? _sun;
    private readonly TerrainWorld _terrain;
    private readonly ForestStreamer? _forests;
    private readonly Cloudscape? _clouds;
    private readonly PrecipitationController? _precipitation;
    private readonly PrecipitationAudio? _precipAudio;
    private readonly bool _globe;
    private readonly float _baseSunElevationDeg;

    private WeatherSample? _latestSample;
    private WeatherVisualParams _latestVisual;
    private bool _hasAppliedOnce;
    private bool _wasClearBaseline = true;
    private Vector3 _prevCamPos;
    private bool _hasPrevCamPos;
    private double _lastWindSpeed = double.NaN;
    private double _lastWindDir = double.NaN;

    public WeatherVisualController(
        Godot.Environment environment,
        DirectionalLight3D? sun,
        TerrainWorld terrain,
        ForestStreamer? forests,
        Cloudscape? clouds,
        PrecipitationController? precipitation,
        PrecipitationAudio? precipAudio,
        bool globe,
        float baseSunElevationDeg)
    {
        _environment = environment;
        _sun = sun;
        _terrain = terrain;
        _forests = forests;
        _clouds = clouds;
        _precipitation = precipitation;
        _precipAudio = precipAudio;
        _globe = globe;
        _baseSunElevationDeg = baseSunElevationDeg;
    }

    public WeatherSample? LatestSample => _latestSample;
    public WeatherVisualParams LatestVisual => _latestVisual;

    public void ResetCameraVelocity()
    {
        _hasPrevCamPos = false;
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

        if (!force && _hasAppliedOnce && !preset.HasRegions && visual.IsClearCalmBaseline && _wasClearBaseline)
        {
            return;
        }

        SkyAtmosphereState atmo = SkyAtmosphereModel.Evaluate(_baseSunElevationDeg, in visual);
        bool atmoNeedsUpdate = force
            || !_hasAppliedOnce
            || !visual.IsClearCalmBaseline
            || !_wasClearBaseline;

        Vector3 sunDir = _sun is not null
            ? _sun.GlobalTransform.Basis.Z.Normalized()
            : new Vector3(-0.426f, 0.669f, 0.609f);

        if (atmoNeedsUpdate)
        {
            if (_environment.Sky is not null)
            {
                Material nextMat = SkyAtmosphereApplier.EnsureAndApplySkyMaterial(
                    _environment.Sky.SkyMaterial, atmo, _globe);
                if (!ReferenceEquals(nextMat, _environment.Sky.SkyMaterial))
                {
                    _environment.Sky.SkyMaterial = nextMat;
                }
            }

            _environment.AmbientLightSkyContribution = atmo.AmbientSkyContribution;
            _environment.FogLightColor = SkyAtmosphereApplier.ToColor(atmo.FogLightColor);

            if (_sun is not null)
            {
                _sun.LightColor = SkyAtmosphereApplier.ToColor(atmo.DirectionalLightColor);
                _sun.LightEnergy = atmo.DirectionalLightEnergy;
            }

            SkyAtmosphereApplier.PublishCurrent(atmo, sunDir);

            _terrain.SetSkyAndSun(
                sunDir,
                SkyAtmosphereApplier.ToColor(atmo.SunDiscColor),
                atmo.DirectionalLightEnergy,
                SkyAtmosphereApplier.ToColor(atmo.SkyTopColor),
                SkyAtmosphereApplier.ToColor(atmo.SkyHorizonColor),
                SkyAtmosphereApplier.ToColor(atmo.SkySolarHorizonColor),
                SkyAtmosphereApplier.ToColor(atmo.SkyAntiSolarHorizonColor),
                SkyAtmosphereApplier.ToColor(atmo.FogLightColor),
                atmo.LowSunFactor * (1.0f - atmo.NightFactor),
                _environment.FogSkyAffect);

            _forests?.SetLighting(atmo.SunElevationDegrees, atmo.DirectionalLightEnergy);
            _clouds?.UpdateAtmosphere(atmo, sunDir, atmo.LightningFlash);

            if (force
                || double.IsNaN(_lastWindSpeed)
                || Math.Abs(sample.WindSpeedMs - _lastWindSpeed) > 0.25
                || Math.Abs(sample.WindDirectionDeg - _lastWindDir) > 1.5)
            {
                _lastWindSpeed = sample.WindSpeedMs;
                _lastWindDir = sample.WindDirectionDeg;
                _terrain.SetWind(sample.WindSpeedMs, sample.WindDirectionDeg);
                _forests?.SetWind(sample.WindSpeedMs, sample.WindDirectionDeg, sample.TurbulenceIntensity);
            }
        }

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

        _precipitation?.UpdateFrom(in visual, in atmo, camPos, camVel, delta, cockpitView);
        _precipAudio?.UpdateFrom(in visual, cockpitView, canopyOpenFraction, delta);

        _hasAppliedOnce = true;
        _wasClearBaseline = visual.IsClearCalmBaseline;
    }
}
