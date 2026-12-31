using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain : Node3D
{
    private void BuildWorld()
    {
        float sunElevation = SkyAtmosphereModel.DefaultMiddayElevationDeg;
        if (ReadOption("--sun-elevation") is { } elevation
            && float.TryParse(elevation, CultureInfo.InvariantCulture, out float degrees)
            && degrees is >= -90.0f and <= 90.0f)
        {
            sunElevation = degrees;
        }

        if (ReadOption("--time-of-day") is { } timeOpt
            && double.TryParse(timeOpt, NumberStyles.Float, CultureInfo.InvariantCulture, out double hours)
            && double.IsFinite(hours) && hours >= 0.0 && hours <= 24.0)
        {
            _timeOfDayUtcHours = hours;
        }

        if (ReadOption("--month-day") is { } dayOpt
            && int.TryParse(dayOpt, NumberStyles.Integer, CultureInfo.InvariantCulture, out int day)
            && day is >= 1 and <= 365)
        {
            _monthDay = day;
        }

        bool useExactCelestial = _timeOfDayUtcHours.HasValue;
        SkyAtmosphereState atmosphere;
        Vector3 sunDir;
        Vector3 moonDir;
        float lightPitch;

        if (useExactCelestial)
        {
            CelestialBodyState celestial = CelestialEphemeris.Evaluate(
                _timeOfDayUtcHours!.Value,
                CelestialEphemeris.DefaultNormandyLatitudeDeg,
                CelestialEphemeris.DefaultNormandyLongitudeDeg,
                _monthDay);
            sunElevation = (float)celestial.SolarElevationDeg;
            atmosphere = SkyAtmosphereModel.Evaluate(in celestial);
            sunDir = new Vector3(
                (float)celestial.SunDirX, (float)celestial.SunDirY, (float)celestial.SunDirZ);
            moonDir = new Vector3(
                (float)celestial.MoonDirX, (float)celestial.MoonDirY, (float)celestial.MoonDirZ);
            lightPitch = SkyAtmosphereModel.DirectionalLightElevationDegrees(sunElevation);
        }
        else
        {
            atmosphere = SkyAtmosphereModel.Evaluate(sunElevation);
            lightPitch = SkyAtmosphereModel.DirectionalLightElevationDegrees(sunElevation);
            if (sunElevation >= 0.0f)
            {
                moonDir = new Vector3(0.350f, 0.410f, -0.842f);
                sunDir = Vector3.Zero;
            }
            else
            {
                (double sx, double sy, double sz) =
                    CelestialEphemeris.DirectionFromAzimuthElevation(215.0, sunElevation);
                sunDir = new Vector3((float)sx, (float)sy, (float)sz);
                (double mx, double my, double mz) =
                    CelestialEphemeris.DirectionFromAzimuthElevation(215.0, lightPitch);
                moonDir = new Vector3((float)mx, (float)my, (float)mz);
            }
        }

        _sunElevationDeg = sunElevation;
        PhysicalAtmosphere.Start(legacy: HasFlag("--legacy-light"));
        atmosphere = PhysicalAtmosphere.Begin(
            in atmosphere, SkyAtmosphereApplier.SunDirectionOr(sunDir, lightPitch), moonDir);
        Color skyTop = SkyAtmosphereApplier.ToColor(atmosphere.SkyTopColor);
        Color skyHorizon = SkyAtmosphereApplier.ToColor(atmosphere.SkyHorizonColor);
        Material skyMaterial = SkyAtmosphereApplier.CreateSkyMaterial(atmosphere, _globe);

        FogBandParams initialFog = AtmosphericFogModel.Compute(
            TerrainWorld.DefaultViewRangeMeters, double.NaN, double.NaN);
        var environment = new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Sky,
            Sky = new Sky { SkyMaterial = skyMaterial },
            AmbientLightSource = Godot.Environment.AmbientSource.Sky,
            AmbientLightColor = SkyAtmosphereApplier.ToColor(SkyAtmosphereModel.ComputeAmbientLightColor(in atmosphere)),
            AmbientLightEnergy = SkyAtmosphereModel.ComputeAmbientLightEnergy(in atmosphere),
            AmbientLightSkyContribution = atmosphere.AmbientSkyContribution,
            TonemapMode = Godot.Environment.ToneMapper.Agx,
            SsaoEnabled = true,
            GlowEnabled = true,
            GlowIntensity = 0.35f,
            FogEnabled = true,
            FogLightColor = SkyAtmosphereApplier.ToColor(atmosphere.FogLightColor),
            // Continuous physical aerial perspective (ADR-0025 / Spec 0043).
            // ViewRangeController updates the band once weather arrives.
            FogMode = Godot.Environment.FogModeEnum.Depth,
            FogDensity = (float)initialFog.Density,
            FogAerialPerspective = (float)initialFog.AerialPerspective,
            FogSkyAffect = (float)initialFog.SkyAffect,
            FogDepthCurve = (float)initialFog.Curve,
            FogDepthBegin = (float)initialFog.BeginMeters,
            FogDepthEnd = (float)initialFog.EndMeters,
        };
        _environment = environment;
        var worldEnv = new WorldEnvironment { Environment = environment };
        if (!HasFlag("--no-clouds") && !HasFlag("--legacy-clouds"))
        {
            var volClouds = new VolumetricCloudsCompositorEffect();
            if (volClouds.PreloadShaders())
            {
                var compositor = new Compositor();
                compositor.CompositorEffects = [volClouds];
                worldEnv.Compositor = compositor;
                _volumetricClouds = volClouds;
            }
        }
        AttachShockwaveRefractionCompositor(worldEnv);
        AttachOpticalFinishCompositor(worldEnv);
        AddChild(worldEnv);

        var sun = new DirectionalLight3D
        {
            RotationDegrees = new Vector3(-lightPitch, -35.0f, 0.0f),
            LightColor = SkyAtmosphereApplier.ToColor(atmosphere.DirectionalLightColor),
            LightEnergy = atmosphere.DirectionalLightEnergy,
            ShadowEnabled = true,
            DirectionalShadowMaxDistance = 8000.0f,
        };
        _sun = sun;
        AddChild(sun);

        var moon = new DirectionalLight3D
        {
            ShadowEnabled = false,
            Visible = false,
            LightEnergy = 0.0f,
            DirectionalShadowMaxDistance = 8000.0f,
        };
        _moon = moon;
        AddChild(moon);

        if (!useExactCelestial && sunElevation >= 0.0f)
        {
            sunDir = sun.Transform.Basis.Z.Normalized();
            SkyAtmosphereApplier.PublishCurrent(atmosphere, sunDir);
        }
        else
        {
            SkyAtmosphereApplier.PublishCurrent(
                atmosphere, sunDir, moonDir, atmosphere.MoonIllumination, 0.0f);
            if (_environment.Sky.SkyMaterial is ShaderMaterial)
            {
                SkyAtmosphereApplier.EnsureAndApplySkyMaterial(
                    _environment.Sky.SkyMaterial, atmosphere, _globe);
            }
        }

        SkyAtmosphereApplier.ApplyCelestialLights(
            _sun, _moon, atmosphere, sunDir, moonDir,
            useExactSunDirection: useExactCelestial,
            useExactMoonDirection: useExactCelestial);

        _worldRoot = new Node3D { Name = "WorldRoot" };
        AddChild(_worldRoot);
        _terrain = new TerrainWorld
        {
            Globe = _renderOrigin.Globe, GeographicTerrain = _geographic,
            GeographicCollision = _geographicCollision,
            EnableGroundMask = !HasFlag("--no-ground-mask"),
        };
        LoadingScreen.Step(LocalizationService.Tr("loading.step.landscape"));
        _terrain.Build(_map, _terrainDirectory, _patchManager, _waterMask);
        _terrain.SetRenderOrigin(_renderOrigin);
        if (_sun is not null)
        {
            _terrain.SetSkyAndSun(
                _sun.GlobalTransform.Basis.Z.Normalized(),
                SkyAtmosphereApplier.ToColor(atmosphere.SunDiscColor),
                atmosphere.DirectionalLightEnergy,
                skyTop, skyHorizon,
                SkyAtmosphereApplier.ToColor(atmosphere.SkySolarHorizonColor),
                SkyAtmosphereApplier.ToColor(atmosphere.SkyAntiSolarHorizonColor),
                SkyAtmosphereApplier.ToColor(atmosphere.FogLightColor),
                atmosphere.LowSunFactor * (1.0f - atmosphere.NightFactor),
                environment.FogSkyAffect);
        }
        _worldRoot.AddChild(_terrain);
        bool isGlobeNative = TheatreCatalog.IsGlobeNativeTheatre(_map.Meta.Id);
        _structures = new StructureStreamer
        {
            Name = "Structures",
            Globe = _renderOrigin.Globe,
        };
        _structures.SetGroundMaskCache(_terrain.GroundMaskCache);
        if (!HasFlag("--no-structures") && !isGlobeNative)
        {
            _structures.Build(_map);
        }
        _worldRoot.AddChild(_structures);
        _detonationFx = new DetonationFxSystem
        {
            Name = "DetonationFx",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_detonationFx);
        _detonationFx.SetRenderOrigin(_renderOrigin);
        _detonationFx.SetQualityPreset(GameSettings.GraphicsQuality);
        _detonationFx.ConfigureClassifier(
            _map, _waterMask, null, _ground as AirfieldSurface, _weatherPreset?.Name);
        _detonationAudio = new DetonationAudio { Name = "DetonationAudio" };
        AddChild(_detonationAudio);
        _detonationAudio.Build();
        _detonationFx.Audio = _detonationAudio;
        BuildExplosionsAndDestructionSystems();
        _structureDamageFx = new StructureDamageFx
        {
            Name = "StructureDamageFx",
            Globe = _renderOrigin.Globe,
            DetonationFx = _detonationFx,
        };
        _worldRoot.AddChild(_structureDamageFx);
        _structureDamageFx.SetMap(_map);
        _structureDamageFx.SetRenderOrigin(_renderOrigin);
        _damHydrologyRenderer = new DamReservoirAndFloodRenderer
        {
            Name = "DamHydrology",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_damHydrologyRenderer);
        _osm = new OsmDetail
        {
            SkipBuildings = _structures.IsEnabled || isGlobeNative,
            SkipRoads = _structures.HasNetwork || isGlobeNative,
            SkipWoods = _globe || isGlobeNative,
            Globe = _renderOrigin.Globe,
        };
        LoadingScreen.Step(LocalizationService.Tr("loading.step.roads"));
        if (!isGlobeNative)
            _osm.Build(_map, _terrainOsmPath);
        _worldRoot.AddChild(_osm);
        AirfieldProfileLibrary airfieldProfileLibrary = Airfield.LoadProfileLibrary();
        if (_globe)
        {
            BuildGlobeAirfieldStreamer(airfieldProfileLibrary, Airfield.RegisteredAirfields);
        }
        else
        {
            AirfieldSurfaceProfile airfieldProfile = airfieldProfileLibrary.Resolve(
                _map.Meta.Id,
                ReadOption("--airfield-profile"),
                ReadOption("--airfield-surface"));
            var airfield = new Airfield();
            airfield.Build(_geographicCollision ?? _map, airfieldProfile, _terrain.GetAirfieldOrtho(), () => _weatherPreset, globe: _renderOrigin.Globe);
            _worldRoot.AddChild(airfield);
        }
        if (!HasFlag("--no-clouds") && _volumetricClouds is null)
        {
            _clouds = new Cloudscape();
            _clouds.Build(
                clouds: 180,
                tint: SkyAtmosphereApplier.ToColor(atmosphere.CloudTint, 0.90f),
                atmosphere: atmosphere,
                sunDirection: _sun?.GlobalTransform.Basis.Z.Normalized(),
                globe: _renderOrigin.Globe,
                weather: _weatherPreset,
                origin: _map.Meta.Origin);
            _worldRoot.AddChild(_clouds);
        }

        var rivers = new RiverNetwork { Globe = _renderOrigin.Globe };
        _worldRoot.AddChild(rivers);
        LoadingScreen.Step(LocalizationService.Tr("loading.step.rivers"));
        rivers.Build(_map, _riverData, _terrain.WaterMaterial);
        _groundClutter = new GroundClutterRing { Name = "GroundClutter" };
        _groundClutter.Build(
            _map, _waterMask, _riverData.Waterways,
            _map as CarvedTerrain, _structures, forests: null, _renderOrigin.Globe,
            enabled: !HasFlag("--no-clutter"),
            gradedGround: _ground);
        _groundClutter.SetWindParams(_weatherPreset?.SurfaceWindSpeedMs ?? 0.0, _weatherPreset?.SurfaceWindDirectionDeg ?? 0.0);
        _groundClutter.SetLighting(_sunElevationDeg);
        _worldRoot.AddChild(_groundClutter);
        _alpineOutcrops = new AlpineOutcropStreamer { Name = "AlpineOutcrops" };
        _alpineOutcrops.Build(
            _map, _waterMask, _riverData.Waterways,
            _map as CarvedTerrain, _structures, forests: null, _renderOrigin.Globe,
            GameSettings.GraphicsQuality,
            enabled: !HasFlag("--no-alpine-outcrops") && !HasFlag("--no-clutter"),
            dayOfYear: _monthDay);
        _alpineOutcrops.SetLighting(_sunElevationDeg);
        _worldRoot.AddChild(_alpineOutcrops);
        if (!_globe)
            _terrain.Prewarm(new Vector3(0.0f, (float)_map.HeightAt(0, 6000) + 1500.0f, -6000.0f));

        _noContrails = HasFlag("--no-contrails");
        _playerVisual = new AircraftVisual();
        _playerVisual.Build(_definition.Id,
            _localType == 1
            ? new Color(0.42f, 0.44f, 0.42f)
            : new Color(0.20f, 0.27f, 0.17f));
        _playerVisual.ApplyLivery(GameSettings.GetEffectiveLivery(_definition.Id));
        _playerVisual.SetContrailsEnabled(!_noContrails);
        _playerVisual.Visible = false;
        if (!_headlessClient && DisplayServer.GetName() != "headless" && !HasFlag("--no-warmup"))
        {
            _playerVisual.PrewarmCockpit(true);
        }
        AddChild(_playerVisual);

        _fleetContrails = new FleetContrailFx { Enabled = !_noContrails };
        _fleetContrails.Build();
        AddChild(_fleetContrails);

        _aircraftVisibility = new AircraftVisibilityFx();
        _aircraftVisibility.Build();
        AddChild(_aircraftVisibility);
        _playerSmoke = new DamageSmoke();
        _playerVisual.GetSmokeAnchor().AddChild(_playerSmoke);
        _playerSmoke.Build();

        _audio = new EngineAudio();
        AddChild(_audio);
        _audio.Build(HasFlag("--profile-engine-audio"));

        _combat = new CombatVisual { Globe = _renderOrigin.Globe, RenderOrigin = _renderOrigin };
        _combat.Build();
        _combat.SetSurfaceQueries(IsImpactOverWater, ImpactGroundHeightAt);
        _worldRoot.AddChild(_combat);
        _combat.TopLevel = true;
        _combat.GlobalTransform = Transform3D.Identity;

        _gunnerVisual = new GunnerVisual();
        _gunnerVisual.Build();
        AddChild(_gunnerVisual);

        _camera = new Camera3D
        {
            Fov = 72.0f,
            Near = 1.0f,
            Far = MaxViewDistance,
        };
        AddChild(_camera);
        _camera.GlobalPosition = new Vector3(0.0f, 2000.0f, 3000.0f);
        _camera.LookAt(new Vector3(0.0f, 1400.0f, -3000.0f));
        _camera.MakeCurrent();

        _precipitation = new PrecipitationController { Name = "Precipitation" };
        AddChild(_precipitation);
        _precipitation.Build();
        _precipAudio = new PrecipitationAudio { Name = "PrecipitationAudio" };
        AddChild(_precipAudio);
        _precipAudio.Build();
        _weatherVisual = new WeatherVisualController(
            _environment, _sun, _terrain, null, _clouds,
            _precipitation, _precipAudio, _globe, _sunElevationDeg,
            moon: _moon,
            timeOfDayUtcHours: _timeOfDayUtcHours,
            dayOfYear: _monthDay,
            volumetricClouds: _volumetricClouds,
            renderOrigin: _renderOrigin,
            outerRangeProvider: () => _viewRange?.OuterMeters ?? TerrainWorld.DefaultViewRangeMeters,
            structures: _structures,
            clutter: _groundClutter)
        {
            DamHydrology = _damHydrologyRenderer,
            AircraftVisibility = _aircraftVisibility,
            DetonationFx = _detonationFx,
            WeatherReported = near => ShowHeadTrackStatus(RadioCommsService.EmitWeather(WeatherTimeSec, in near), 8.0),
        };

        _viewRange = new ViewRangeController(
            _environment, _camera, _terrain,
            () => _localSim is null
                ? double.NaN
                : _localSim.State.Position.Z
                    - _ground.HeightAt(
                        _localSim.State.Position.X, _localSim.State.Position.Y),
            () => _weatherPreset,
            sampleProvider: () => _weatherVisual?.LatestSample);
        ApplyGraphicsQuality();

        var layer = new CanvasLayer();
        AddChild(layer);
        _hud = new Label
        {
            Position = new Vector2(24.0f, 20.0f),
        };
        _hud.AddThemeFontSizeOverride("font_size", 18);
        _hud.AddThemeColorOverride("font_color", new Color(0.95f, 0.97f, 0.95f));
        _hud.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.8f));
        _hud.AddThemeConstantOverride("shadow_offset_x", 1);
        _hud.AddThemeConstantOverride("shadow_offset_y", 1);
        layer.AddChild(_hud);

        _keyLegend = new Label
        {
            Position = new Vector2(18.0f, 696.0f),
            Text = LocalizationService.Tr("hud.key_legend_mp"),
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _keyLegend.AddThemeFontSizeOverride("font_size", 11);
        _keyLegend.AddThemeColorOverride("font_color", new Color(0.82f, 0.86f, 0.82f, 0.92f));
        _keyLegend.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _keyLegend.AddThemeConstantOverride("shadow_offset_x", 1);
        _keyLegend.AddThemeConstantOverride("shadow_offset_y", 1);
        layer.AddChild(_keyLegend);

        _compassPanel = new HudCompassPanel { Visible = false };
        layer.AddChild(_compassPanel);

        _enginePanel = new HudEnginePanel { Visible = false };
        layer.AddChild(_enginePanel);

        _telemetryGraphPanel = new HudTelemetryGraphPanel { Visible = false };
        layer.AddChild(_telemetryGraphPanel);

        _visualCaptionsPanel = new HudVisualCaptionsPanel { Visible = false };
        layer.AddChild(_visualCaptionsPanel);

        _radioFeedPanel = new HudRadioFeedPanel { Visible = false };
        layer.AddChild(_radioFeedPanel);

        _crosshair = new Label
        {
            Text = "+",
            Position = new Vector2(784.0f, 432.0f),
            Size = new Vector2(32.0f, 32.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
        };
        _crosshair.AddThemeFontSizeOverride("font_size", 22);
        _crosshair.AddThemeColorOverride("font_color", new Color(1.0f, 0.85f, 0.4f, 0.9f));
        layer.AddChild(_crosshair);

        _message = new Label
        {
            Text = "",
            Position = new Vector2(480.0f, 500.0f),
            Size = new Vector2(640.0f, 44.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            Visible = false,
        };
        _message.AddThemeFontSizeOverride("font_size", 30);
        _message.AddThemeColorOverride("font_color", new Color(1.0f, 0.4f, 0.3f));
        layer.AddChild(_message);

        _headTrackStatusLabel = new Label
        {
            Text = "",
            Size = new Vector2(360.0f, 28.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            Visible = false,
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _headTrackStatusLabel.AddThemeFontSizeOverride("font_size", 16);
        _headTrackStatusLabel.AddThemeColorOverride("font_color", new Color(0.75f, 0.96f, 0.80f));
        _headTrackStatusLabel.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _headTrackStatusLabel.AddThemeConstantOverride("shadow_offset_x", 1);
        _headTrackStatusLabel.AddThemeConstantOverride("shadow_offset_y", 1);
        layer.AddChild(_headTrackStatusLabel);
        _flightAssist.BuildIndicator(layer);

        BuildInGameMenu();
        InitOnlineOpsVisuals(layer);
        SyncHeadTrackingConfig();
    }

    private void AttachOpticalFinishCompositor(WorldEnvironment worldEnv)
    {
        var optical = new OpticalFinishCompositorEffect();
        if (!optical.PreloadShaders())
        {
            return;
        }

        _opticalFinish = optical;

        OpticalFinishCompositorEffect.SetGlobalQualityPreset(GameSettings.GraphicsQuality);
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
            next.Add(optical);
            existing.CompositorEffects = next;
        }
        else
        {
            var compositor = new Compositor();
            compositor.CompositorEffects = [optical];
            worldEnv.Compositor = compositor;
        }
    }

    private static AircraftDefinition LoadAircraft(string id)
    {
        string directory = $"res://assets/aircraft/{id}";
        try
        {
            string json = FileAccess.GetFileAsString($"{directory}/aircraft.json");
            string csv = FileAccess.GetFileAsString($"{directory}/aero.csv");
            return AircraftLoader.Parse(json, csv, AircraftVisual.ReadDamageJson(directory));
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load {id} data: {error.Message}");
            return AircraftDefinition.TrainingAircraft;
        }
    }

    /// <summary>
    /// Loads the weather presets and selects one for the server (spec 0012 step 7).
    /// Default <c>calm</c>; <c>--weather</c> picks another, <c>--wind</c>/<c>--turbulence</c>
    /// override the surface wind/turbulence. The client never calls this — it takes the
    /// preset from the server's <see cref="NetProtocol.TypeWeather"/> message.
    /// </summary>
    private WeatherPreset LoadWeatherPreset(out ulong weatherSeed)
    {
        if (WeatherSituations.TryMake(ReadOption, ServerPlace(), out WeatherPreset made, out weatherSeed))
        {
            return WeatherPresetDiscovery.ApplyCliOverrides(made, ReadOption);
        }

        weatherSeed = WeatherSeed.DefaultSessionSeed;
        WeatherLibrary library;
        try
        {
            library = WeatherPresetDiscovery.Load().Library;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load weather presets: {error.Message}; using calm");
            return WeatherPresetLoader.CreateFallbackCalmPreset();
        }

        string name = ReadOption("--weather") ?? LaunchConfig.Weather;
        if (!library.TryResolve(name, out WeatherPreset preset))
        {
            GD.PushError($"Unknown weather preset '{name}'; using calm");
            preset = library.Default;
        }

        WeatherPreset resolved = WeatherPresetDiscovery.ApplyCliOverrides(preset, ReadOption);
        string visibility = resolved.VisibilityKm is double v ? $"{v:0} km" : "alt";
        GD.Print($"Weather: {resolved.Name} "
            + $"wind={resolved.SurfaceWindSpeedMs * 3.6:F0} km/h "
            + $"from {resolved.SurfaceWindDirectionDeg:F0} deg "
            + $"turbulence={resolved.SurfaceTurbulence:F2} "
            + $"visibility={visibility}"
            + (resolved.Regions.Count > 0 ? $" regions={resolved.Regions.Count}" : ""));
        return resolved;
    }

    /// <summary>Middle of the map that this server plays on.</summary>
    private (double LatDeg, double LonDeg) ServerPlace()
    {
        WeatherPresetDiscovery.LocalToGeodetic(_map.Meta.Origin, 0.0, 0.0, out double latDeg, out double lonDeg);
        return (latDeg, lonDeg);
    }

    /// <summary>
    /// Samples the server-sent preset at the predicted aircraft's geodetic position and
    /// height above terrain for 240 Hz simulation physics (zero terrain/visual calls;
    /// visual wind updates run once per rendered frame in <c>UpdateMpViewRangeAndWindOncePerFrame</c>).
    /// </summary>
    private void ApplyLocalWeatherSimOnly()
    {
        if (_localSim is null || _weatherPreset is null)
        {
            return;
        }

        WeatherPresetDiscovery.ApplyWeatherToSim(
            _localSim,
            _weatherPreset,
            _clientGlobeGround?.AirborneSurface ?? _ground,
            _map.Meta.Origin,
            WeatherTimeSec,
            _localGlobe,
            _aircraftWeather);
    }

    private static DestructionConfig LoadDestructionConfig() =>
        StructureObstacleBootstrap.LoadDestructionConfig();

    private void OnStructureCompat(NetStructureCompat compat)
    {
        _destructionCompatReceived = true;
        if (!compat.IsVersionCompatible)
        {
            string reason = $"Incompatible destruction protocol version " +
                            $"(server={compat.ProtocolVersion}, client={DestructionNetProtocol.ProtocolVersion}).";
            GD.PushError($"[destruction] {reason}");
            _client?.Disconnect();
            OnAuthenticationFailed(reason);
            return;
        }

        ulong localFingerprint = _structureObstacles?.SourcePinFingerprint ?? 0UL;
        if (ReadOption("--destruction-fingerprint") is { } fpOverride
            && ulong.TryParse(fpOverride, NumberStyles.HexNumber, CultureInfo.InvariantCulture, out ulong parsedFp))
        {
            localFingerprint = parsedFp;
        }

        byte clientVersion = byte.TryParse(
            ReadOption("--destruction-compat-version"), out byte parsedVer)
            ? parsedVer
            : DestructionNetProtocol.ProtocolVersion;

        byte[] reply = DestructionNetProtocol.EncodeCompat(new NetStructureCompat
        {
            ProtocolVersion = clientVersion,
            SourcePinFingerprint = localFingerprint,
            RegionCount = (ushort)System.Math.Min(_structureObstacles?.RegionCount ?? 0, ushort.MaxValue),
            MaxTrackedPerCell = (ushort)(_clientDestructionState?.MaxTrackedPerCell
                ?? WorldDestructionState.DefaultMaxTrackedPerCell),
        });
        _client?.SendStructureCompat(reply);

        if (compat.SourcePinFingerprint != localFingerprint)
        {
            _destructionCompatWarning = true;
            GD.PushWarning($"[destruction] source pin fingerprint mismatch " +
                           $"(server=0x{compat.SourcePinFingerprint:X16} local=0x{localFingerprint:X16}); " +
                           "continuing with canonical IDs (unknown IDs ignored)");
        }
        else
        {
            _destructionCompatMatched = true;
        }
    }

    private void OnDestructionPacket(byte[] packet)
    {
        if (_clientDestructionSync is null)
        {
            return;
        }

        _destructionBytesThisSecond += packet.Length;
        _clientDestructionSync.HandlePacket(packet);
    }

    private void OnClientCellSynced(int cellX, int cellY, uint rev)
    {
        if (_clientDestructionState is null)
        {
            return;
        }

        int tracked = _clientDestructionState.GetCellTrackedCount(cellX, cellY);
        int razed = _clientDestructionState.GetRazedMask(cellX, cellY).PopCount();
        ulong cellHash = _clientDestructionState.CellWireStateHash(cellX, cellY);
        GD.Print(FormattableString.Invariant(
            $"[destruction-client] player={_localId} cell=({cellX},{cellY}) rev={rev} tracked={tracked} razed={razed} cellHash={cellHash:X16} ms={DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()}"));
    }

    private void TickClientDestruction(double delta)
    {
        if (_clientDestructionSync is null || _localSim is null)
        {
            return;
        }

        _destructionSessionSeconds += delta;
        _destructionRateTimer += delta;
        if (_destructionRateTimer >= 1.0)
        {
            if (_destructionBytesThisSecond > _destructionPeakBytesPerSecond)
            {
                _destructionPeakBytesPerSecond = _destructionBytesThisSecond;
            }

            _destructionBytesThisSecond = 0;
            _destructionRateTimer -= 1.0;
        }

        double nowSeconds = Time.GetTicksMsec() / 1000.0;
        _clientDestructionState?.StepSegmentedAndFloods(delta, (uint)Math.Round(nowSeconds * 240.0));
        if (_clientDestructionSync.TryBuildAck(nowSeconds, out byte[] ack))
        {
            _client?.SendStructureAck(ack);
        }

        _destructionEvictTimer += delta;
        if (_destructionEvictTimer >= 0.5)
        {
            _destructionEvictTimer = 0.0;
            _clientDestructionSync.EvictDistant(
                _localSim.State.Position.X,
                _localSim.State.Position.Y);
        }
    }

}
