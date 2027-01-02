using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Runtime;
using System.Text;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private void BuildEnvironment()
    {
        float sunElevation = SkyAtmosphereModel.DefaultMiddayElevationDeg;
        if (ReadUserOption("--sun-elevation") is { } elevation)
        {
            if (float.TryParse(elevation, CultureInfo.InvariantCulture, out float degrees)
                && degrees is >= -90.0f and <= 90.0f)
                sunElevation = degrees;
            else
                GD.PushError("--sun-elevation requires degrees in [-90, 90]");
        }

        double? cliTimeOfDay = LaunchConfig.TimeOfDayUtcHours;
        if (ReadUserOption("--time-of-day") is { } timeOpt)
        {
            if (TimeOfDayModel.TryParseUtcHours(timeOpt, out double hours))
                cliTimeOfDay = hours;
            else
                GD.PushError("--time-of-day requires UTC hours in [0, 24]");
        }

        int? cliMonthDay = null;
        if (ReadUserOption("--month-day") is { } dayOpt)
        {
            if (int.TryParse(dayOpt, NumberStyles.Integer, CultureInfo.InvariantCulture, out int day)
                && day is >= 1 and <= 365)
                cliMonthDay = day;
            else
                GD.PushError("--month-day requires day-of-year in [1, 365]");
        }

        if (_sessionPersistence is not null)
        {
            _sessionPersistence.ResolveTimeOfDay(cliTimeOfDay, cliMonthDay, out _timeOfDayUtcHours, out _monthDay);
        }
        else
        {
            if (cliTimeOfDay.HasValue) _timeOfDayUtcHours = cliTimeOfDay;
            _monthDay = cliMonthDay ?? WeatherSituations.DayFor(_weatherPreset) ?? _monthDay;
        }

        Vector3 sunDir;
        Vector3 moonDir;
        float lightPitch;
        bool useExactCelestial = _timeOfDayUtcHours.HasValue;

        if (useExactCelestial)
        {
            if (_geodeticSpawn is { } geoSpawn)
            {
                _ephemerisLatitudeDeg = geoSpawn.Latitude / GlobeGeodesy.Degrees;
                _ephemerisLongitudeDeg = geoSpawn.Longitude / GlobeGeodesy.Degrees;
            }
            else if (_spawnSet && !_universalGlobe)
            {
                string activeTheatre = TheatreCatalog.Resolve(_theatreRequest);
                if (TheatreCatalog.IsGlobeNativeTheatre(activeTheatre))
                {
                    (_ephemerisLatitudeDeg, _ephemerisLongitudeDeg) =
                        AirfieldCatalog.LocalGridToGeodeticDegreesForCrs(
                            _spawnEast,
                            _spawnNorth,
                            AirfieldCatalog.DefaultSolomonsOriginEasting,
                            AirfieldCatalog.DefaultSolomonsOriginNorthing,
                            AirfieldCatalog.SolomonsCrs);
                }
                else
                {
                    (_ephemerisLatitudeDeg, _ephemerisLongitudeDeg) =
                        AirfieldCatalog.LocalGridToGeodeticDegrees(_spawnEast, _spawnNorth);
                }
            }
            else if (TheatreCatalog.FindStartLocation(_startLocationId) is { } startEntry)
            {
                _ephemerisLatitudeDeg = startEntry.Latitude;
                _ephemerisLongitudeDeg = startEntry.Longitude;
            }

            CelestialBodyState celestial = CelestialEphemeris.Evaluate(
                _timeOfDayUtcHours!.Value, _ephemerisLatitudeDeg, _ephemerisLongitudeDeg, _monthDay);
            sunElevation = (float)celestial.SolarElevationDeg;
            _atmosphere = SkyAtmosphereModel.Evaluate(in celestial);
            sunDir = new Vector3(
                (float)celestial.SunDirX, (float)celestial.SunDirY, (float)celestial.SunDirZ);
            moonDir = new Vector3(
                (float)celestial.MoonDirX, (float)celestial.MoonDirY, (float)celestial.MoonDirZ);
            lightPitch = SkyAtmosphereModel.DirectionalLightElevationDegrees(sunElevation);
        }
        else
        {
            _atmosphere = SkyAtmosphereModel.Evaluate(sunElevation);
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
        PhysicalAtmosphere.Start(legacy: HasUserFlag("--legacy-light"));
        _atmosphere = PhysicalAtmosphere.Begin(
            in _atmosphere, SkyAtmosphereApplier.SunDirectionOr(sunDir, lightPitch), moonDir);
        _skyTop = SkyAtmosphereApplier.ToColor(_atmosphere.SkyTopColor);
        _skyHorizon = SkyAtmosphereApplier.ToColor(_atmosphere.SkyHorizonColor);

        Material skyMaterial = SkyAtmosphereApplier.CreateSkyMaterial(_atmosphere, _globe);

        var environment = new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Sky,
            Sky = new Sky { SkyMaterial = skyMaterial },
            AmbientLightSource = Godot.Environment.AmbientSource.Sky,
            AmbientLightColor = SkyAtmosphereApplier.ToColor(SkyAtmosphereModel.ComputeAmbientLightColor(in _atmosphere)),
            AmbientLightEnergy = SkyAtmosphereModel.ComputeAmbientLightEnergy(in _atmosphere),
            AmbientLightSkyContribution = _atmosphere.AmbientSkyContribution,
            TonemapMode = Godot.Environment.ToneMapper.Agx,
            TonemapExposure = 1.0f,
            SsaoEnabled = true,
            GlowEnabled = true,
            GlowIntensity = 0.35f,
            FogEnabled = true,
            FogLightColor = SkyAtmosphereApplier.ToColor(_atmosphere.FogLightColor),
            FogSkyAffect = (float)AtmosphericFogModel.ClearSkyAffect,
        };

        if (_legacyFar)
        {
            // Pre-0015 baseline for matched captures.
            environment.FogDensity = 0.000035f;
        }
        else
        {
            // Continuous physical aerial perspective (ADR-0025 / Spec 0043): starts within
            // 1.5 km so midground ridges and towns step back in atmospheric depth cleanly.
            FogBandParams initialFog = AtmosphericFogModel.Compute(
                TerrainWorld.DefaultViewRangeMeters, double.NaN, double.NaN);
            environment.FogMode = Godot.Environment.FogModeEnum.Depth;
            environment.FogDensity = (float)initialFog.Density;
            environment.FogAerialPerspective = (float)initialFog.AerialPerspective;
            environment.FogSkyAffect = (float)initialFog.SkyAffect;
            environment.FogDepthCurve = (float)initialFog.Curve;
            environment.FogDepthBegin = (float)initialFog.BeginMeters;
            environment.FogDepthEnd = (float)initialFog.EndMeters;
        }

        _environment = environment;
        var worldEnv = new WorldEnvironment { Environment = environment };
        if (!HasUserFlag("--no-clouds") && !HasUserFlag("--legacy-clouds"))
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
            LightColor = SkyAtmosphereApplier.ToColor(_atmosphere.DirectionalLightColor),
            LightEnergy = _atmosphere.DirectionalLightEnergy,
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
            SkyAtmosphereApplier.PublishCurrent(_atmosphere, sunDir);
        }
        else
        {
            SkyAtmosphereApplier.PublishCurrent(
                _atmosphere, sunDir, moonDir, _atmosphere.MoonIllumination, 0.0f);
            if (_environment.Sky.SkyMaterial is ShaderMaterial)
            {
                SkyAtmosphereApplier.EnsureAndApplySkyMaterial(
                    _environment.Sky.SkyMaterial, _atmosphere, _globe);
            }
        }

        SkyAtmosphereApplier.ApplyCelestialLights(
            _sun, _moon, _atmosphere, sunDir, moonDir,
            useExactSunDirection: useExactCelestial,
            useExactMoonDirection: useExactCelestial);

        _diagNoSsao = HasUserFlag("--no-ssao");
        _diagNoVolFog = HasUserFlag("--no-volfog");
        _diagNoMsaa = HasUserFlag("--no-msaa");
        _diagAaMode = ReadUserOption("--aa-mode")?.Trim().ToLowerInvariant();
        _diagAaKeepSsao = HasUserFlag("--aa-keep-ssao");
        if (float.TryParse(
                ReadUserOption("--aa-scale"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out float aaScale)
            && float.IsFinite(aaScale))
        {
            _diagAaScale = Mathf.Clamp(aaScale, 0.25f, 2.0f);
        }
        _diagShadowMedium = HasUserFlag("--shadow-medium");
        GpuBudgetDiagnostics.Parse(HasUserFlag, ReadUserOption);
        GpuBudgetDiagnostics.AddProbes(this, ApplyGpuSweepStep, ReadUserOption);

        GraphicsQualityApplier.Apply(
            _environment, GetViewport(), _sun, GameSettings.GraphicsQuality, moon: _moon);
        _lastUhdHighActive = GraphicsQualityApplier.IsUhdBudgetViewport(
            GameSettings.GraphicsQuality, GetViewport());
        ApplyExplosionsAndDestructionQuality(GameSettings.GraphicsQuality);
        _alpineOutcrops?.SetQualityPreset(GameSettings.GraphicsQuality);
        ApplyDiagnosticQualityOverrides();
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

    private void OnViewportSizeChanged()
    {
        bool uhdHigh = GraphicsQualityApplier.IsUhdBudgetViewport(
            GameSettings.GraphicsQuality, GetViewport());
        if (uhdHigh != _lastUhdHighActive)
        {
            _lastUhdHighActive = uhdHigh;
            ApplyGraphicsQuality();
        }
    }

    private void ApplyDiagnosticQualityOverrides()
    {
        if (_diagNoSsao && _environment is not null)
        {
            _environment.SsaoEnabled = false;
        }

        if (_diagNoVolFog && _environment is not null)
        {
            _environment.VolumetricFogEnabled = false;
        }

        if (_diagNoMsaa && GetViewport() is { } vp)
        {
            vp.Msaa3D = Viewport.Msaa.Disabled;
            vp.ScreenSpaceAA = Viewport.ScreenSpaceAAEnum.Fxaa;
        }

        ApplyDiagnosticAaOverride();

        if (_diagShadowMedium && DisplayServer.GetName() != "headless")
        {
            RenderingServer.DirectionalShadowAtlasSetSize(2048, is16Bits: true);
            RenderingServer.DirectionalSoftShadowFilterSetQuality(
                RenderingServer.ShadowQuality.SoftMedium);
        }

        GpuBudgetDiagnostics.Apply(_environment, _sun, _moon);
    }

    /// <summary>
    /// Spec 0038 (L3) <c>--gpu-sweep</c> step: sets every GPU-budget diagnostic from <paramref name="args"/>
    /// (the command-line vocabulary: <c>--no-ssao</c>, <c>--aa-mode msaa2</c>, <c>--no-clouds</c>,
    /// <c>--no-structures</c>, ...), so one process can measure many switches.
    /// </summary>
    private void ApplyGpuSweepStep(string[] args)
    {
        bool Has(string name) => Array.IndexOf(args, name) >= 0;
        string? Read(string name)
        {
            int i = Array.IndexOf(args, name);
            return i >= 0 && i + 1 < args.Length ? args[i + 1] : null;
        }

        _diagNoSsao = Has("--no-ssao");
        _diagNoVolFog = Has("--no-volfog");
        _diagNoMsaa = Has("--no-msaa");
        _diagAaMode = Read("--aa-mode")?.Trim().ToLowerInvariant();
        _diagAaKeepSsao = Has("--aa-keep-ssao");
        _diagAaScale = 1.0f;
        _diagShadowMedium = Has("--shadow-medium");
        GpuBudgetDiagnostics.Parse(Has, Read);
        if (_weatherVisual is not null)
        {
            _weatherVisual.ForceDisableVolumetricFog = _diagNoVolFog;
        }

        if (_volumetricClouds is not null)
        {
            _volumetricClouds.Enabled = !Has("--no-clouds");
        }

        OpticalFinishCompositorEffect.SetForceDisabled(Has("--no-optical-finish"));

        _structures.Visible = !Has("--no-structures");
        _forests.Visible = !Has("--no-forests");
        _precipitation?.ApplyDiagnosticVisibility();
        ApplyGraphicsQuality();
        _forests.SetShadowsEnabled(!Has("--no-forest-shadows")
            && GameSettings.GraphicsQuality >= GraphicsQualityPreset.High);
    }

    /// <summary>
    /// Spec 0037 diagnostic: replaces the preset's anti-aliasing with one named technique.
    /// <c>--aa-mode none|fxaa|smaa|msaa2|msaa4|taa|fsr2|ssaa</c>, <c>--aa-scale</c> sets the 3D
    /// render scale (FSR2 upscales from it; <c>ssaa</c> defaults to 2.0), and
    /// <c>--aa-keep-ssao</c> restores the preset's SSAO where the 4K High path drops it.
    /// </summary>
    private void ApplyDiagnosticAaOverride()
    {
        if (_diagAaMode is null || GetViewport() is not { } vp)
        {
            return;
        }

        Viewport.Msaa msaa = Viewport.Msaa.Disabled;
        Viewport.ScreenSpaceAAEnum screenSpace = Viewport.ScreenSpaceAAEnum.Disabled;
        Viewport.Scaling3DModeEnum scaling = Viewport.Scaling3DModeEnum.Bilinear;
        float scale = _diagAaScale;
        bool taa = false;
        switch (_diagAaMode)
        {
            case "none":
                break;
            case "fxaa":
                screenSpace = Viewport.ScreenSpaceAAEnum.Fxaa;
                break;
            case "smaa":
                screenSpace = Viewport.ScreenSpaceAAEnum.Smaa;
                break;
            case "msaa2":
                msaa = Viewport.Msaa.Msaa2X;
                break;
            case "msaa4":
                msaa = Viewport.Msaa.Msaa4X;
                break;
            case "taa":
                taa = true;
                break;
            case "fsr2":
                scaling = Viewport.Scaling3DModeEnum.Fsr2;
                break;
            case "ssaa":
                msaa = Viewport.Msaa.Msaa4X;
                if (ReadUserOption("--aa-scale") is null)
                {
                    scale = 2.0f;
                }
                break;
            default:
                GD.PushWarning($"--aa-mode '{_diagAaMode}' is not recognised; preset AA kept.");
                return;
        }

        vp.Msaa3D = msaa;
        vp.ScreenSpaceAA = screenSpace;
        vp.UseTaa = taa;
        vp.Scaling3DMode = scaling;
        vp.Scaling3DScale = scale;
        if (_diagAaKeepSsao && _environment is not null)
        {
            _environment.SsaoEnabled =
                GraphicsQualityModel.ProfileFor(GameSettings.GraphicsQuality).SsaoEnabled;
        }

        if (!_diagAaLogged)
        {
            _diagAaLogged = true;
            Vector2 size = vp.GetVisibleRect().Size;
            GD.Print(FormattableString.Invariant(
                $"[aa] mode={_diagAaMode} msaa={msaa} screenSpace={screenSpace} taa={taa} scaling={scaling} scale={scale:F2} ssao={_environment?.SsaoEnabled} viewport={size.X:F0}x{size.Y:F0}"));
        }
    }

    private void ApplyGraphicsQuality()
    {
        VolumetricAtmosphereState? vol = null;
        if (_weatherVisual is { } wv)
        {
            GraphicsQualityProfile profile = GraphicsQualityModel.ProfileFor(GameSettings.GraphicsQuality);
            WeatherVisualParams visual = wv.LatestVisual;
            double visKm = visual.HasExplicitVisibility
                ? visual.EffectiveVisibilityKm
                : (_weatherPreset?.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm);
            double hazeTopM = wv.LatestSample is { FogTopMslM: double ft } s
                ? Math.Max(200.0, ft - (s.AltitudeMslM - s.AltitudeAglM))
                : (_weatherPreset?.HazeTopM ?? 2500.0);
            vol = VolumetricAtmosphereModel.Compute(
                _atmosphere.SunElevationDegrees,
                visKm,
                hazeTopM,
                visual.OvercastFactor,
                visual.PrecipitationIntensity,
                profile.VolumetricFogEnabled && !_diagNoVolFog,
                profile.SdfgiEnabled);
        }

        GraphicsQualityApplier.Apply(
            _environment,
            GetViewport(),
            _sun,
            GameSettings.GraphicsQuality,
            _forests,
            _clouds,
            moon: _moon,
            volumetric: vol,
            structures: _structures);
        _lastUhdHighActive = GraphicsQualityApplier.IsUhdBudgetViewport(
            GameSettings.GraphicsQuality, GetViewport());
        ApplyExplosionsAndDestructionQuality(GameSettings.GraphicsQuality);
        _alpineOutcrops?.SetQualityPreset(GameSettings.GraphicsQuality);
        ApplyDiagnosticQualityOverrides();
    }

    private void BuildTerrain()
    {
        if (_universalGlobe)
        {
            BuildUniversalGlobeTerrain();
            return;
        }

        // _theatreRequest was resolved in _Ready (--theatre > launcher/saved default,
        // raised to Europe for a capital/mountain start unless --theatre is explicit).
        string theatreId = TheatreCatalog.Resolve(_theatreRequest);
        LoadingScreen.Step(LocalizationService.Tr("loading.step.terrain"));
        string directory, osmPath;
        GeodeticTerrain? geographic = null, geographicCollision = null;
        if (_globe && GeodeticTerrain.Catalog.Load(theatreId) is { } catalog)
            _heightmap = geographic = TheatreCatalog.LoadGlobeTerrain(catalog, theatreId, out geographicCollision,
                out directory, out osmPath);
        else
            _heightmap = TheatreCatalog.LoadTerrain(theatreId, out directory, out osmPath);
        _patchManager = _heightmap as MountainPatchManager;
        MissionDate? missionDate = ResolveMissionDate();
        AirfieldCatalog airfieldCatalog = Airfield.LoadCatalog()
            .FilterForTheatre(theatreId)
            .FilterForDate(missionDate);
        AirfieldPlacementSpec[] resolvedAirfields = FilterAirfieldsForTerrain(
            airfieldCatalog.ResolveAllForTheatre(
                theatreId, _heightmap.Meta.Origin.Easting, _heightmap.Meta.Origin.Northing, _heightmap.Meta.Crs),
            _heightmap.HalfExtent,
            _globe);
        Airfield.RegisterCatalog(resolvedAirfields, airfieldCatalog);
        RiverData riverData = TheatreCatalog.IsGlobeNativeTheatre(theatreId)
            ? new RiverData()
            : RiverData.Load("res://assets/water/europe-rivers.json", osmPath, _heightmap);
        _riverData = riverData;
        _terrainDirectory = directory;
        if (riverData.Lines.Count > 0 || riverData.Waterways is not null)
        {
            _heightmap = new CarvedTerrain(
                _heightmap, new RiverCarver(riverData));
        }

        GD.Print($"Theatre: {theatreId}");
        var timer = Stopwatch.StartNew();
        WaterMask? waterMask = WaterMaskLoader.Load(_heightmap.Meta.WaterMaskFile);
        _waterMask = waterMask;
        _ground = new AirfieldSurface(CarvedTerrain.GroundSurface(_heightmap, waterMask), resolvedAirfields);
        ITerrainSource airfieldTerrain = _heightmap;
        if (_globe)
        {
            if (_recordPath is not null || _replayData?.Globe is not null)
            {
                string tiles = TheatreCatalog.Directory(TheatreCatalog.Tiles30Id);
                string fine = FileAccess.FileExists($"{tiles}/catalog.json")
                    ? FileAccess.GetSha256($"{tiles}/catalog.json") : "no-inset";
                _replayTerrainIdentity = geographic is null ? $"legacy:{fine}"
                    : $"{FileAccess.GetSha256($"{geographic.Directory}/catalog.json")}:{fine}";
            }
            ITerrainSource collision = geographicCollision ??
                TheatreCatalog.LoadTerrainFull(theatreId, out _, out _);
            RiverData collisionRivers = collision.HalfExtent == _heightmap.HalfExtent
                ? riverData
                : RiverData.Load("res://assets/water/europe-rivers.json", osmPath, collision);
            if (collisionRivers.Lines.Count > 0 || collisionRivers.Waterways is not null)
                collision = new CarvedTerrain(collision, new RiverCarver(collisionRivers));
            _ground = new AirfieldSurface(CarvedTerrain.GroundSurface(collision, waterMask), resolvedAirfields);
            airfieldTerrain = collision;
            _renderOrigin.Globe = new GlobeRender(_heightmap.Meta.Origin, HasUserFlag("--globe-horizon"));
            GD.Print($"[globe] {(geographic is null ? "no geodetic catalog, using legacy rasters" : "paged geographic rasters")}; EGM2008 payload {GlobeRender.Datum.DatumHash}");
        }
        // All static world geometry shares one parent. A floating-origin rebase
        // moves this node instead of touching every mesh or instance.
        _worldRoot = new Node3D { Name = "WorldRoot" };
        AddChild(_worldRoot);
        _terrain = new TerrainWorld
        {
            Globe = _renderOrigin.Globe,
            GeographicTerrain = geographic,
            GeographicCollision = geographicCollision,
            EnableForestCanopy = !HasUserFlag("--no-forests")
                && !HasUserFlag("--no-canopy"),
            EnableGroundDetail = !HasUserFlag("--no-ground-detail"),
            EnableGroundMask = !HasUserFlag("--no-ground-mask"),
            EnableRockShader = !HasUserFlag("--no-rock-shader"),
        };
        LoadingScreen.Step(LocalizationService.Tr("loading.step.landscape"));
        _terrain.Build(
            _heightmap, directory, _patchManager, waterMask, legacyFar: _legacyFar);
        _terrain.SetRenderOrigin(_renderOrigin);
        DirectionalLight3D? activeLight = _atmosphere.SunElevationDegrees < 0.0f && _moon is { Visible: true }
            ? _moon
            : _sun;
        if (activeLight is not null)
        {
            _terrain.SetSkyAndSun(
                activeLight.GlobalTransform.Basis.Z.Normalized(),
                SkyAtmosphereApplier.ToColor(_atmosphere.SunDiscColor),
                activeLight.LightEnergy,
                _skyTop, _skyHorizon,
                SkyAtmosphereApplier.ToColor(_atmosphere.SkySolarHorizonColor),
                SkyAtmosphereApplier.ToColor(_atmosphere.SkyAntiSolarHorizonColor),
                SkyAtmosphereApplier.ToColor(_atmosphere.FogLightColor),
                _atmosphere.LowSunFactor * (1.0f - _atmosphere.NightFactor),
                _environment?.FogSkyAffect ?? 0.30f);
        }
        _terrain.SetWind(
            _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _worldRoot.AddChild(_terrain);

        // World structures (spec 0009) are discovered from every installed region
        // bundle (spec 0010 P7); when present they replace OsmDetail's flat-roofed
        // building extrusions.
        StructureStreamer.LodReference = HasUserFlag("--lod-reference");
        _structures = new StructureStreamer
        {
            Name = "Structures",
            Globe = _renderOrigin.Globe,
            MeasureCells = _globeProfileFrames is not null,
        };
        bool isGlobeNative = TheatreCatalog.IsGlobeNativeTheatre(theatreId);
        bool structuresEnabled = !HasUserFlag("--no-structures") && !isGlobeNative;
        LoadingScreen.Step(LocalizationService.Tr("loading.step.structures"));
        _structures.SetGroundMaskCache(_terrain.GroundMaskCache);
        if (structuresEnabled)
        {
            _structures.Build(_heightmap);
        }

        _obstacles = StructureObstacleBootstrap.Build(_heightmap, structuresEnabled, _structures, _heightmap);

        _worldRoot.AddChild(_structures);
        _detonationFx = new DetonationFxSystem
        {
            Name = "DetonationFx",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_detonationFx);
        _detonationFx.SetRenderOrigin(_renderOrigin);
        _detonationFx.SetQualityPreset(GameSettings.GraphicsQuality);
        _detonationFx.SetWind(
            _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        BuildExplosionsAndDestructionSystems();
        _structureDamageFx = new StructureDamageFx
        {
            Name = "StructureDamageFx",
            Globe = _renderOrigin.Globe,
            DetonationFx = _detonationFx,
        };
        _worldRoot.AddChild(_structureDamageFx);
        _structureDamageFx.SetMap(_heightmap);
        _structureDamageFx.SetRenderOrigin(_renderOrigin);
        _damHydrologyRenderer = new DamReservoirAndFloodRenderer
        {
            Name = "DamHydrology",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_damHydrologyRenderer);
        _flakFx = new FlakAndSearchlightFx
        {
            Name = "FlakAndSearchlightFx",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_flakFx);
        _flakFx.SetMap(_heightmap);
        _flakFx.SetRenderOrigin(_renderOrigin);
        _flakFx.SetWind(
            _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _osm = new OsmDetail
        {
            SkipBuildings = _structures.IsEnabled || isGlobeNative,
            SkipRoads = _structures.HasNetwork || isGlobeNative,
            SkipWoods = _globe || isGlobeNative,
            Globe = _renderOrigin.Globe,
        };
        if (_globe && !isGlobeNative)
            _worldRoot.AddChild(_osm);
        LoadingScreen.Step(LocalizationService.Tr("loading.step.roads"));
        if (!isGlobeNative)
            _osm.Build(_heightmap, osmPath);

        // Forests (spec 0017) own the trees when a bundle is installed; the legacy
        // OSM cone scatter stays for theatres without one.
        _forests = new ForestStreamer { Name = "Forests", Globe = _renderOrigin.Globe };
        _forests.SetSeason(string.Equals(theatreId, TheatreCatalog.SolomonsId, StringComparison.OrdinalIgnoreCase)
            ? ForestSeason.Summer
            : _season);
        _forests.SetWind(
            _weatherPreset.SurfaceWindSpeedMs,
            _weatherPreset.SurfaceWindDirectionDeg,
            _weatherPreset.SurfaceTurbulence);
        _forests.SetLighting(_atmosphere.SunElevationDegrees, _atmosphere.DirectionalLightEnergy);
        if (!HasUserFlag("--no-forest-detail"))
            _forests.SetCanopyMaterial(_terrain.ForestCanopyMaterial, _terrain.ForestCanopyLowlandMaterial);
        LoadingScreen.Step(LocalizationService.Tr("loading.step.forests"));
        _forests.Build(_heightmap, directory, !HasUserFlag("--no-forests"),
            roadsideEnabled: !HasUserFlag("--no-roadside-trees"), waterMask: waterMask,
            shadowsEnabled: !HasUserFlag("--no-forest-shadows"));
        _worldRoot.AddChild(_forests);
        WireForestExplosionsAndDestruction();
        if (_forests.Enabled)
        {
            _osm.SkipWoods = true;
        }

        // Stream-stall diagnostic: process last (after every streamer) and log the
        // true main-thread frame time. No-op when --perf-trace is off.
        var frameTimer = new FrameTimer { Name = "FrameTimer" };
        frameTimer.ProcessPriority = 1000;
        AddChild(frameTimer);

        LoadingScreen.Step(LocalizationService.Tr("loading.step.airfields"));
        AirfieldProfileLibrary airfieldProfileLibrary = Airfield.LoadProfileLibrary();
        string? airfieldProfileOpt = ReadUserOption("--airfield-profile");
        string? airfieldSurfaceOpt = ReadUserOption("--airfield-surface");
        AirfieldSurfaceProfile defaultAirfieldProfile = airfieldProfileLibrary.Resolve(
            theatreId,
            airfieldProfileOpt,
            airfieldSurfaceOpt);
        _impulseAirfieldProfileLibrary = airfieldProfileLibrary;
        _impulseAirfieldProfileOverride = airfieldProfileOpt;
        _impulseAirfieldSurfaceOverride = airfieldSurfaceOpt;
        _cachedImpulseGroundSurface = WheelGroundFxModel.ClassifySurface(
            defaultAirfieldProfile.Id, defaultAirfieldProfile.Surface, onAirfield: true);
        _cachedImpulseAirfieldIndex = int.MinValue;
        GD.Print($"Airfield: {defaultAirfieldProfile.Id} ({defaultAirfieldProfile.Surface}), roster={resolvedAirfields.Length}");
        _airfields = new AirfieldStreamer(
            airfieldTerrain,
            _heightmap.Meta.Origin,
            resolvedAirfields,
            airfieldProfileLibrary,
            theatreId,
            ReadUserOption("--airfield-profile"),
            ReadUserOption("--airfield-surface"),
            _terrain.GetAirfieldOrtho(),
            () => _weatherPreset,
            _renderOrigin.Globe,
            enableProps: !HasUserFlag("--no-airfield-props"),
            airfieldSurface: _ground as AirfieldSurface);
        _worldRoot.AddChild(_airfields);
        _detonationFx?.ConfigureClassifier(
            _heightmap, waterMask, _forests, _ground as AirfieldSurface, _weatherPreset.Name);
        if (!HasUserFlag("--no-clouds") && _volumetricClouds is null)
        {
            DirectionalLight3D? cloudLight = _atmosphere.SunElevationDegrees < 0.0f && _moon is { Visible: true }
                ? _moon
                : _sun;
            _clouds = new Cloudscape();
            _clouds.Build(
                clouds: 180,
                tint: SkyAtmosphereApplier.ToColor(_atmosphere.CloudTint, 0.90f),
                atmosphere: _atmosphere,
                sunDirection: cloudLight?.GlobalTransform.Basis.Z.Normalized(),
                globe: _renderOrigin.Globe,
                weather: _weatherPreset,
                origin: _heightmap.Meta.Origin);
            _worldRoot.AddChild(_clouds);
        }

        LoadingScreen.Step(LocalizationService.Tr("loading.step.rivers"));
        var rivers = new RiverNetwork { Globe = _renderOrigin.Globe };
        _worldRoot.AddChild(rivers);
        rivers.Build(_heightmap, riverData, _terrain.WaterMaterial);

        _groundClutter = new GroundClutterRing { Name = "GroundClutter" };
        _groundClutter.Build(
            _heightmap, waterMask, riverData.Waterways,
            _heightmap as CarvedTerrain, _structures, _forests, _renderOrigin.Globe,
            enabled: !HasUserFlag("--no-clutter"),
            gradedGround: _ground);
        _groundClutter.SetWindParams(_weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _groundClutter.SetLighting(_atmosphere.SunElevationDegrees);
        _worldRoot.AddChild(_groundClutter);

        _alpineOutcrops = new AlpineOutcropStreamer { Name = "AlpineOutcrops" };
        _alpineOutcrops.Build(
            _heightmap, waterMask, riverData.Waterways,
            _heightmap as CarvedTerrain, _structures, _forests, _renderOrigin.Globe,
            GameSettings.GraphicsQuality,
            enabled: !HasUserFlag("--no-alpine-outcrops") && !HasUserFlag("--no-clutter"),
            dayOfYear: _monthDay);
        _alpineOutcrops.SetLighting(_atmosphere.SunElevationDegrees);
        _worldRoot.AddChild(_alpineOutcrops);

        timer.Stop();
        GD.Print($"Terrain: {_heightmap.Width}×{_heightmap.Height} @ {_heightmap.Spacing:0} m, " +
                 (geographic is null ? $"ortho {_heightmap.Meta.OrthoSize}px" : "paged geographic ortho") +
                 $", base built in {timer.ElapsedMilliseconds} ms");
    }

    private static AirfieldPlacementSpec[] FilterAirfieldsForTerrain(
        AirfieldPlacementSpec[] all,
        double halfExtent,
        bool globe)
    {
        if (globe || halfExtent >= 1_900_000.0)
        {
            return all;
        }

        double limit = Math.Max(0.0, halfExtent - 1500.0);
        var filtered = new List<AirfieldPlacementSpec>(all.Length);
        for (int i = 0; i < all.Length; i++)
        {
            AirfieldPlacementSpec a = all[i];
            if (a.IsDefault
                || (Math.Abs(a.CenterEast) <= limit && Math.Abs(a.CenterNorth) <= limit))
            {
                filtered.Add(a);
            }
        }

        return filtered.Count > 0 ? filtered.ToArray() : new[] { AirfieldCatalog.DefaultNormandyPlacement };
    }

    private void BuildUniversalGlobeTerrain()
    {
        LoadingScreen.Step(LocalizationService.Tr("loading.step.terrain"));
        var timer = Stopwatch.StartNew();
        GlobeRender.SetCoordinateMode(GlobeCoordinateMode.UniversalTangent);
        (double anchorLatDeg, double anchorLonDeg) = ResolveUniversalAnchorDegrees();
        var universalGlobe = GlobeRender.CreateUniversal(anchorLatDeg, anchorLonDeg, HasUserFlag("--globe-horizon"));
        _renderOrigin.Globe = universalGlobe;
        CloudFields.ActiveUniversalAnchor = universalGlobe.Anchor;

        var meta = new TerrainMeta
        {
            Id = UniversalGlobeTheatreId,
            Name = "Earth — Universal Globe",
            Crs = "EPSG:4326",
            HalfExtentMeters = GlobeTangentAnchor.WindowHalfExtentMeters,
        };
        GeodeticTerrain geographic = GeodeticTerrain.CreateMultiPack(
            meta,
            allowBaseDemFallback: !_emptyGlobeOcean);
        GeodeticTerrain geographicCollision = GeodeticTerrain.CreateMultiPack(
            meta,
            authoritative: true,
            allowBaseDemFallback: !_emptyGlobeOcean);
        _universalGlobeTerrain = geographic;
        _heightmap = new UniversalGlobeTerrainSource(meta, geographic, () => universalGlobe.Anchor);
        _ground = new UniversalGlobeGroundSurface(geographicCollision, () => universalGlobe.Anchor);
        InitUniversalRegionalZones(anchorLatDeg, anchorLonDeg);
        _patchManager = null;
        _waterMask = null;
        _riverData = new RiverData();
        _terrainDirectory = $"res://assets/terrain/{UniversalGlobeTheatreId}";
        Airfield.RegisterCatalog(Array.Empty<AirfieldPlacementSpec>(), Airfield.LoadCatalog());
        GD.Print($"[globe] universal tangent mode (packs={geographic.MountedPacks.Count}, baseDem={!_emptyGlobeOcean}); EGM2008 payload {GlobeRender.Datum.DatumHash}");

        _worldRoot = new Node3D { Name = "WorldRoot" };
        AddChild(_worldRoot);
        _terrain = new TerrainWorld
        {
            Globe = universalGlobe,
            GeographicTerrain = geographic,
            GeographicCollision = geographicCollision,
            EnableForestCanopy = false,
            EnableGroundDetail = !HasUserFlag("--no-ground-detail"),
            EnableGroundMask = false,
            EnableRockShader = !HasUserFlag("--no-rock-shader"),
        };
        LoadingScreen.Step(LocalizationService.Tr("loading.step.landscape"));
        _terrain.Build(_heightmap, _terrainDirectory, patchManager: null, waterMask: null, legacyFar: false);
        _terrain.SetRenderOrigin(_renderOrigin);
        DirectionalLight3D? activeLight = _atmosphere.SunElevationDegrees < 0.0f && _moon is { Visible: true }
            ? _moon
            : _sun;
        if (activeLight is not null)
        {
            _terrain.SetSkyAndSun(
                activeLight.GlobalTransform.Basis.Z.Normalized(),
                SkyAtmosphereApplier.ToColor(_atmosphere.SunDiscColor),
                activeLight.LightEnergy,
                _skyTop, _skyHorizon,
                SkyAtmosphereApplier.ToColor(_atmosphere.SkySolarHorizonColor),
                SkyAtmosphereApplier.ToColor(_atmosphere.SkyAntiSolarHorizonColor),
                SkyAtmosphereApplier.ToColor(_atmosphere.FogLightColor),
                _atmosphere.LowSunFactor * (1.0f - _atmosphere.NightFactor),
                _environment?.FogSkyAffect ?? 0.30f);
        }
        _terrain.SetWind(_weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _worldRoot.AddChild(_terrain);

        _structures = new StructureStreamer { Name = "Structures", Globe = universalGlobe };
        _obstacles = StructureObstacleBootstrap.Build(_heightmap, false, _structures, _heightmap);
        _worldRoot.AddChild(_structures);
        _detonationFx = new DetonationFxSystem { Name = "DetonationFx", Globe = universalGlobe };
        _worldRoot.AddChild(_detonationFx);
        _detonationFx.SetRenderOrigin(_renderOrigin);
        _detonationFx.SetQualityPreset(GameSettings.GraphicsQuality);
        _detonationFx.SetWind(_weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        BuildExplosionsAndDestructionSystems();
        _structureDamageFx = new StructureDamageFx { Name = "StructureDamageFx", Globe = universalGlobe, DetonationFx = _detonationFx };
        _worldRoot.AddChild(_structureDamageFx);
        _structureDamageFx.SetMap(_heightmap);
        _structureDamageFx.SetRenderOrigin(_renderOrigin);
        _damHydrologyRenderer = new DamReservoirAndFloodRenderer { Name = "DamHydrology", Globe = universalGlobe };
        _worldRoot.AddChild(_damHydrologyRenderer);
        _flakFx = new FlakAndSearchlightFx { Name = "FlakAndSearchlightFx", Globe = universalGlobe };
        _worldRoot.AddChild(_flakFx);
        _flakFx.SetMap(_heightmap);
        _flakFx.SetRenderOrigin(_renderOrigin);
        _flakFx.SetWind(_weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _osm = new OsmDetail { SkipBuildings = true, SkipRoads = true, SkipWoods = true, Globe = universalGlobe };
        _forests = new ForestStreamer { Name = "Forests", Globe = universalGlobe };
        _forests.Build(_heightmap, _terrainDirectory, enabled: false, roadsideEnabled: false, waterMask: null, shadowsEnabled: false);
        _worldRoot.AddChild(_forests);

        var frameTimer = new FrameTimer { Name = "FrameTimer" };
        frameTimer.ProcessPriority = 1000;
        AddChild(frameTimer);

        AirfieldProfileLibrary airfieldProfileLibrary = Airfield.LoadProfileLibrary();
        _impulseAirfieldProfileLibrary = airfieldProfileLibrary;
        _cachedImpulseGroundSurface = WheelGroundFxModel.ClassifySurface("default", AirfieldSurfaceType.Grass, onAirfield: false);
        _cachedImpulseAirfieldIndex = int.MinValue;
        _airfields = new AirfieldStreamer(
            _heightmap,
            _heightmap.Meta.Origin,
            Array.Empty<AirfieldPlacementSpec>(),
            airfieldProfileLibrary,
            UniversalGlobeTheatreId,
            null,
            null,
            null,
            () => _weatherPreset,
            universalGlobe,
            enableProps: false,
            airfieldSurface: null);
        _worldRoot.AddChild(_airfields);
        if (!HasUserFlag("--no-clouds") && _volumetricClouds is null)
        {
            DirectionalLight3D? cloudLight = _atmosphere.SunElevationDegrees < 0.0f && _moon is { Visible: true }
                ? _moon
                : _sun;
            _clouds = new Cloudscape();
            _clouds.Build(
                clouds: 180,
                tint: SkyAtmosphereApplier.ToColor(_atmosphere.CloudTint, 0.90f),
                atmosphere: _atmosphere,
                sunDirection: cloudLight?.GlobalTransform.Basis.Z.Normalized(),
                globe: universalGlobe,
                weather: _weatherPreset,
                origin: _heightmap.Meta.Origin);
            _worldRoot.AddChild(_clouds);
        }

        _groundClutter = new GroundClutterRing { Name = "GroundClutter" };
        _groundClutter.Build(_heightmap, null, null, null, _structures, _forests, universalGlobe, enabled: false, gradedGround: _ground);
        _worldRoot.AddChild(_groundClutter);
        _alpineOutcrops = new AlpineOutcropStreamer { Name = "AlpineOutcrops" };
        _alpineOutcrops.Build(_heightmap, null, null, null, _structures, _forests, universalGlobe, GameSettings.GraphicsQuality, enabled: false, dayOfYear: _monthDay);
        _worldRoot.AddChild(_alpineOutcrops);

        timer.Stop();
        GD.Print($"Terrain: universal globe base built in {timer.ElapsedMilliseconds} ms (anchor {anchorLatDeg:F2}, {anchorLonDeg:F2})");
    }

    private MissionDate? ResolveMissionDate()
    {
        if (ReadUserOption("--mission-date") is { } rawDate)
        {
            if (MissionDate.TryParse(rawDate, out MissionDate parsed))
            {
                return parsed;
            }

            GD.PushError("--mission-date requires YYYY-MM-DD (or YYYY / YYYY-MM)");
        }

        return LaunchConfig.MissionDate;
    }

    /// <summary>
    /// Single-player opponent for the player's type. Axis players meet a Spitfire;
    /// Allied players meet the Axis pool, with the Fw 190 A-8 standing in for the
    /// P-51D's late-1944 Normandy opponent.
    /// </summary>
    private static bool IsAxisAircraft(string id) => AircraftFactionResolver.IsAxisAircraft(id);

    private static string EnemyAircraftFor(string playerAircraft) => playerAircraft switch
    {
        "bf109-f2" or "bf109-g6" or "bf109-k4" or "fw190-a8" or "fw190-d9" or "bf110-g4"
            or "he111-h16" or "he177" or "ju88-a4" or "ju52-3m"
            or "ar234-b2" or "me262-a1a" or "ho229-v3" or "me163-b1a" => "spitfire-mk9",
        "a6m2" => "p51d-25",
        "mc202" => "spitfire-mk9",
        "ju87d" => "hurricane-mk2b",
        "hs129" => "il2m3",
        "p51d-25" => "fw190-a8",
        "p47b" or "p47d-25" => "bf109-g6",
        "typhoon-1b" => "fw190-a8",
        "tempest-v" => "fw190-a8",
        "spitfire-mk14" => "fw190-a8",
        "p38j" => "fw190-a8",
        "p39q" => "bf109-g6",
        "la5fn" or "la7" => "fw190-a8",
        "il2m3" => "bf109-g6",
        "i16" => "bf109-f2",
        "po2" => "bf109-f2",
        "fokker-dr1" => "sopwith-camel",
        "albatros-dva" => "sopwith-triplane",
        "nieuport-17" => "albatros-dva",
        "sopwith-triplane" => "albatros-dva",
        "sopwith-camel" => "fokker-dr1",
        _ => "bf109-g6",
    };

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
    /// Loads the weather presets and selects one (spec 0012 step 7). Default
    /// <c>calm</c>; <c>--weather</c> picks another, <c>--wind</c>/<c>--turbulence</c>
    /// override the surface wind/turbulence. A calm preset leaves the wind and
    /// turbulence at zero, so the pre-spec trajectory is byte-identical.
    /// </summary>
    private void LoadWeather()
    {
        try
        {
            _weatherLibrary = WeatherPresetDiscovery.Load().Library;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load weather presets: {error.Message}; using calm");
            _weatherLibrary = new WeatherLibrary(new[] { WeatherPresetLoader.CreateFallbackCalmPreset() });
            _weatherPreset = _weatherLibrary.Default;
            _season = ResolveSeasonOption(_weatherPreset.Season);
            return;
        }

        if (CloudTypeScene.FromOption(ReadUserOption("--cloud-type")) is { } cloudType)
        {
            _weatherPreset = cloudType;
        }
        else if (ReadUserOption("--weather") is null && ReadUserOption("--weather-situation") is null
            && _replayData?.Weather is { } recorded
            && WeatherNetProtocol.TryDecode(recorded, out NetWeatherMap recordedWeather))
        {
            _weatherPreset = recordedWeather.Preset;
            _weatherSessionSeed = recordedWeather.SessionSeed;
            _recordedWeatherEffects = recordedWeather.Effects;
        }
        else if (_sessionPersistence is not null)
        {
            _sessionPersistence.ResolveWeather(
                _weatherLibrary, ReadUserOption, WeatherSituations.StartPlace(ReadUserOption), out _weatherPreset, out _weatherSessionSeed);
        }
        else if (WeatherSituations.TryMake(
            ReadUserOption, WeatherSituations.StartPlace(ReadUserOption), out WeatherPreset made, out ulong cloudSeed, _weatherLibrary))
        {
            _weatherPreset = WeatherPresetDiscovery.ApplyCliOverrides(made, ReadUserOption);
            _weatherSessionSeed = cloudSeed;
        }
        else
        {
            string name = ReadUserOption("--weather") ?? LaunchConfig.Weather;
            if (!_weatherLibrary.TryResolve(name, out WeatherPreset preset))
            {
                GD.PushError($"Unknown weather preset '{name}'; using calm");
                preset = _weatherLibrary.Default;
            }

            _weatherPreset = WeatherPresetDiscovery.ApplyCliOverrides(preset, ReadUserOption);
        }

        _season = ResolveSeasonOption(_weatherPreset.Season);
        LaunchConfig.Weather = _weatherPreset.Name;
        GD.Print($"Weather: {_weatherPreset.Name} "
            + $"wind={_weatherPreset.SurfaceWindSpeedMs * 3.6:F0} km/h "
            + $"from {_weatherPreset.SurfaceWindDirectionDeg:F0} deg "
            + $"turbulence={_weatherPreset.SurfaceTurbulence:F2} "
            + $"visibility={(_weatherPreset.VisibilityKm is double v ? $"{v:0} km" : "alt")}"
            + (_weatherPreset.Regions.Count > 0 ? $" regions={_weatherPreset.Regions.Count}" : "")
            + (_season != ForestSeason.Summer ? $" season={_season.ToString().ToLowerInvariant()}" : ""));
    }

    private static ForestSeason ResolveSeasonOption(string? presetSeason)
    {
        string? seasonOpt = ReadUserOption("--season");
        if (seasonOpt is not null && !ForestVisualParams.TryParseSeason(seasonOpt, out _))
        {
            GD.PushWarning($"Unknown --season '{seasonOpt}' (expected summer, autumn, or winter); ignoring");
        }

        return ForestVisualParams.ResolveSeason(seasonOpt, presetSeason);
    }

    private void BuildAircraft()
    {
        _aircraft = new AircraftVisual();
        _aircraft.Build(_definition.Id, _definition.Id is "bf109-f2" or "bf109-g6" or "bf109-k4"
            ? new Color(0.42f, 0.44f, 0.42f)
            : new Color(0.20f, 0.27f, 0.17f));
        _aircraft.ApplyLivery(GameSettings.GetEffectiveLivery(_definition.Id));
        _aircraft.ApplyOptionalLoadoutVisuals(_loadout, _loadout?.Name);
        _aircraft.ApplyGunsight(GameSettings.GetEffectiveGunsight(_definition.Id));
        _aircraft.SetCanopyOverride(_canopyOverrideMode, _canopyOverrideFraction);
        _aircraft.SetHumidityOverride(_humidityOverride);
        _aircraft.SetContrailsEnabled(!_noContrails);
        if (!_headlessFastForward && DisplayServer.GetName() != "headless" && !_noWarmup)
        {
            _aircraft.PrewarmCockpit(_useHeroCockpit);
        }
        AddChild(_aircraft);

        _fleetContrails = new FleetContrailFx { Enabled = !_noContrails };
        _fleetContrails.Build();
        AddChild(_fleetContrails);

        _aircraftVisibility = new AircraftVisibilityFx();
        _aircraftVisibility.Build();
        AddChild(_aircraftVisibility);
        if (_weatherVisual is not null)
        {
            _weatherVisual.AircraftVisibility = _aircraftVisibility;
        }

        // Warm fill light for the enclosed cockpit, visible only in cockpit view.
        _cockpitLight = new OmniLight3D
        {
            LightEnergy = 0.30f,
            OmniRange = 1.6f,
            LightColor = new Color(1.0f, 0.92f, 0.80f),
            ShadowEnabled = false,
            Visible = false,
        };
        _cockpitLight.Position = new Vector3(0.0f, 0.52f, -0.30f);
        _aircraft.AddChild(_cockpitLight);

        _playerSmoke = new DamageSmoke();
        _aircraft.GetSmokeAnchor().AddChild(_playerSmoke);
        _playerSmoke.Build();

        // Procedural stores (spec 0011 S5b goal 3): attached at the loadout stations
        // and released following the sim projectiles. World-space (scene-root child).
        _storeVisual = new StoreVisual();
        _storeVisual.Build(_loadout, StoreCatalog.Catalogue, _definition.Id);
        AddChild(_storeVisual);

        _audio = new EngineAudio();
        AddChild(_audio);
        _audio.Configure(_definition, HasUserFlag("--legacy-engine-audio"), HasUserFlag("--engine-roar-off"),
            allowShowcaseSoundscape: !HasUserFlag("--no-showcase-soundscape"));
        _audio.Build(HasUserFlag("--profile-engine-audio"), _recordAudioPath, _recordAudioSeconds);
        _detonationAudio = new DetonationAudio { Name = "DetonationAudio" };
        AddChild(_detonationAudio);
        _detonationAudio.Build();
        if (_detonationFx is not null)
        {
            _detonationFx.Audio = _detonationAudio;
        }
    }

    /// <summary>
    /// A brief, small, additive spark on the player's airframe so a defensive-gun hit is
    /// visible (spec 0011 S2b goal 3, the <c>hit.jpg</c> capture). A .50 hit is a small,
    /// very short spark (&lt; 1 m, &lt; 0.05 s), not an opaque dome — the damage itself
    /// shows through the existing decals/smoke. Hidden until a gunner round damages the
    /// player; nothing here affects the simulation. Skipped with --gunner-no-visuals.
    /// </summary>
    private void BuildPlayerHitFlash()
    {
        if (_gunnerNoVisuals)
        {
            return;
        }

        var mesh = new QuadMesh { Size = new Vector2(0.6f, 0.6f) };
        var material = new StandardMaterial3D
        {
            AlbedoColor = new Color(1.0f, 0.62f, 0.28f),
            EmissionEnabled = true,
            Emission = new Color(1.0f, 0.52f, 0.18f),
            EmissionEnergyMultiplier = 4.0f,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
            BlendMode = BaseMaterial3D.BlendModeEnum.Add,
        };
        _playerHitFlash = new MeshInstance3D
        {
            Name = "GunnerHitFlash",
            Mesh = mesh,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = false,
        };
        _aircraft.AddChild(_playerHitFlash);
    }

}
