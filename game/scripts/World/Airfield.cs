using System;
using System.Collections;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// A wartime 1944 airfield draped over the heightmap: a shaded, surface-typed runway
/// (concrete, tarmac, rolled grass, or Allied Normandy Sommerfeld Track / PSP matting)
/// with organically blended graded shoulders, dispersal aprons, perimeter dispersal track,
/// and period 1944 buildings, blast pens, vehicles and equipment loaded from original
/// low-poly GLBs with slope-aware seating and ground contact shadows.
/// Presentation only: ground-contact heights remain owned by <see cref="AirfieldSurface"/>
/// so flight-model physics and take-off goldens are unchanged.
/// </summary>
public sealed partial class Airfield : Node3D
{
    public const double East = 700.0;
    public const double North = 5900.0;
    public const double LengthMeters = 1200.0;
    public const double WidthMeters = 44.0;
    public const double ClearCorridorHalfWidth = 130.0;
    public const double ClearCorridorEnds = 550.0;
    public const double SouthThreshold = North - LengthMeters * 0.5;

    public const double GroundOffset = 1.0;
    private const double ShoulderMeters = 22.0;
    private const double TerrainVisualChunkLift = 0.35;
    private const float OuterSkirtSink = 0.08f;

    // Shared procedural rounded-rect ground contact shadow textures for airfield structures.
    private const int ShadowTexSize = 64;
    private const int DispersalTexSize = 512;
    private static ImageTexture? _shadowAlbedo;
    private static ImageTexture? _shadowOrm;
    private static ImageTexture? _dispersalAlbedo;
    private static ImageTexture? _dispersalNormal;
    private static ImageTexture? _dispersalOrm;
    private static ShaderMaterial? _camoNetMaterial;
    private static ShaderMaterial? _sandbagMaterial;
    private static ShaderMaterial? _sodMaterial;
    private static ShaderMaterial? _earthMaterial;
    private static ShaderMaterial? _nissenCorrugatedMaterial;
    private static ShaderMaterial? _blisterCorrugatedMaterial;
    private static ShaderMaterial? _t2CorrugatedMaterial;
    private static StandardMaterial3D? _towerGlassNightMaterial;
    private static StandardMaterial3D? _caravanGlassNightMaterial;
    private static StandardMaterial3D? _lwCtrlGlassNightMaterial;
    private static StandardMaterial3D? _hutGlassNightMaterial;
    private static ArrayMesh? _windsockConeMesh;
    private static ArrayMesh? _flareQuadMesh;
    private static ArrayMesh? _gooseneckPotMesh;

    // Pre-cached StringName uniform keys so live windsock and night flare updates allocate 0 bytes per frame.
    private static readonly StringName ParamWindFill = "wind_fill";
    private static readonly StringName ParamWindSpeedMs = "wind_speed_ms";
    private static readonly StringName ParamWindTurbulence = "wind_turbulence";
    private static readonly StringName ParamWindTime = "wind_time";
    private static readonly StringName ParamNightFactor = "night_factor";
    private static readonly StringName ParamFlareTime = "flare_time";
    private static readonly StringName ParamDistanceScaleGain = "distance_scale_gain";
    private static readonly StringName ParamMaxDistanceBoostM = "max_distance_boost_m";
    private static readonly StringName ParamDistanceAttenuation = "distance_attenuation";
    private static readonly StringName ParamWeatherWetness = "weather_wetness";
    private static readonly StringName ParamWeatherPuddles = "weather_puddles";
    private static readonly StringName ParamWeatherRipples = "weather_ripples";
    private static readonly StringName ParamWeatherSnow = "weather_snow";
    private static readonly StringName ParamWeatherFlash = "weather_flash";
    private static readonly StringName ParamWeatherTime = "weather_time";
    private static readonly StringName ParamWeatherNight = "weather_night";
    private static readonly StringName ParamWeatherSunDir = "weather_sun_dir";
    private static readonly StringName ParamWeatherSkyHorizon = "weather_sky_horizon";
    private static readonly StringName ParamWeatherSkyTop = "weather_sky_top";
    private static readonly StringName ParamWeatherSunColor = "weather_sun_color";

    private readonly struct SurfaceMaterialBinding
    {
        public readonly ShaderMaterial Material;
        public readonly AirfieldSurfaceType SurfaceType;

        public SurfaceMaterialBinding(ShaderMaterial material, AirfieldSurfaceType surfaceType)
        {
            Material = material;
            SurfaceType = surfaceType;
        }
    }

    private readonly struct WindsockSwivel
    {
        public readonly Node3D Pivot;
        public readonly Vector3 Origin;
        public readonly float DefaultYawRad;

        public WindsockSwivel(Node3D pivot, Vector3 origin, float defaultYawRad)
        {
            Pivot = pivot;
            Origin = origin;
            DefaultYawRad = defaultYawRad;
        }
    }

    private static readonly Dictionary<string, Mesh> _modelMeshCache = new(StringComparer.OrdinalIgnoreCase);
    private static AirfieldPlacementSpec[] _registeredAirfields =
    {
        AirfieldCatalog.DefaultNormandyPlacement,
    };
    private static AirfieldSpatialIndex _registeredIndex = new(_registeredAirfields);
    private static AirfieldCatalog _registeredCatalog = AirfieldCatalog.Fallback;
    private static AirfieldCatalog? _cachedCatalog;
    private static AirfieldProfileLibrary? _cachedProfileLibrary;

    private AirfieldPlacementSpec _placement = AirfieldCatalog.DefaultNormandyPlacement;
    private ApronBay[] _activeBays = DefaultWestApronBays;
    // Graded runway deck shared with the physics AirfieldSurface (spec 0027 landing physics).
    private RunwayGradeProfile? _grade;
    private RunwayGradeProfile?[]? _secondaryGrades;
    private IGroundSurface? _gradeTerrain;
    internal AirfieldPlacementSpec Placement => _placement;
    private readonly List<WindsockSwivel> _windsockSwivels = new(2);
    private readonly List<SurfaceMaterialBinding> _surfaceMaterials = new(3);
    private ShaderMaterial? _windsockMaterial;
    private Func<WeatherPreset?>? _weatherProvider;
    private double _windsockTime;
    private double _globeConvergenceRad;
    private MultiMeshInstance3D? _nightFlaresMesh;
    private MultiMeshInstance3D? _nightPotsMesh;
    private ShaderMaterial? _nightFlareMaterial;
    private OmniLight3D? _controlBalconyLight;
    private double _controlBalconyEast;
    private double _controlBalconyNorth;
    private double _controlBalconyHeightM;
    private double _nightTime;
    private float _lastNightFactor = -1.0f;
    private bool _weatherWasDry = true;
    private int _lastWeatherAtmoRevision = -1;
    private VolumetricCloudShadowBinding _volumetricCloudShadow;
    private bool _hasAppliedVolumetricCloudShadow;

    // West-side dispersal apron bays (exact multiples of the 10 m runway longitudinal grid
    // so the Runway and Apron meshes share a watertight, zero-overlap seam at x = -22 m).
    private readonly record struct ApronBay(
        double AlongStart, double AlongEnd,
        double DeckAlongStart, double DeckAlongEnd,
        double WestDeckEdge, double WestOuterEdge);

    private static readonly ApronBay[] DefaultWestApronBays =
    {
        // South run-up / marshalling dispersal pad beside the takeoff threshold (player spawns at along=120).
        new(AlongStart: 60.0, AlongEnd: 170.0,
            DeckAlongStart: 76.0, DeckAlongEnd: 154.0,
            WestDeckEdge: -54.0, WestOuterEdge: -74.0),
        // Main hangar hardstanding apron (Blister hangars sit at x = -58.5, along = 508 & 550).
        new(AlongStart: 470.0, AlongEnd: 590.0,
            DeckAlongStart: 490.0, DeckAlongEnd: 570.0,
            WestDeckEdge: -66.0, WestOuterEdge: -84.0),
    };

    private static readonly ApronBay[] ClassAWestApronBays =
    {
        DefaultWestApronBays[0],
        // Deep concrete apron supporting the full 73.2 m Type T2 Hangar (x = -131..-57).
        new(AlongStart: 470.0, AlongEnd: 590.0,
            DeckAlongStart: 490.0, DeckAlongEnd: 570.0,
            WestDeckEdge: -132.0, WestOuterEdge: -146.0),
    };

    private static readonly ApronBay[] FliegerhorstWestApronBays =
    {
        DefaultWestApronBays[0],
        // Wide concrete apron supporting twin 40 x 32 m Luftwaffe Flugzeughallen.
        new(AlongStart: 460.0, AlongEnd: 600.0,
            DeckAlongStart: 476.0, DeckAlongEnd: 584.0,
            WestDeckEdge: -102.0, WestOuterEdge: -118.0),
    };

    private static readonly string[] DrapedMeshNames = { "Runway", "Runway_1", "Runway_2", "Apron", "PerimeterTrack" };

    /// <summary>Registers the active resolved airfield roster used by <see cref="IsInClearZone"/>.</summary>
    public static void RegisterCatalog(AirfieldPlacementSpec[] airfields, AirfieldCatalog? catalog = null)
    {
        _registeredAirfields = airfields is { Length: > 0 }
            ? airfields
            : new[] { AirfieldCatalog.DefaultNormandyPlacement };
        _registeredIndex = new AirfieldSpatialIndex(_registeredAirfields);
        _registeredCatalog = catalog ?? AirfieldCatalog.Fallback;
    }

    public static AirfieldPlacementSpec[] RegisteredAirfields => _registeredAirfields;

    public static AirfieldSpatialIndex RegisteredSpatialIndex => _registeredIndex;

    public static AirfieldCatalog RegisteredCatalog => _registeredCatalog;

    /// <summary>True inside any registered airfield runway plus its approach/departure corridor.
    /// OSM buildings, structures, rivers and trees are filtered out here so every strip stays usable.</summary>
    public static bool IsInClearZone(double east, double north, double margin = 0.0)
    {
        return _registeredIndex.IsInAnyClearZone(east, north, margin);
    }

    public static AirfieldCatalog LoadCatalog()
    {
        if (_cachedCatalog is not null)
        {
            return _cachedCatalog;
        }

        const string path = "res://assets/airfields/airfields.json";
        if (!FileAccess.FileExists(path))
        {
            _cachedCatalog = AirfieldCatalog.Fallback;
            return _cachedCatalog;
        }

        try
        {
            _cachedCatalog = AirfieldCatalog.Load(FileAccess.GetFileAsString(path));
            return _cachedCatalog;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load airfield roster from {path}: {error.Message}");
            _cachedCatalog = AirfieldCatalog.Fallback;
            return _cachedCatalog;
        }
    }

    public static AirfieldProfileLibrary LoadProfileLibrary()
    {
        if (_cachedProfileLibrary is not null)
        {
            return _cachedProfileLibrary;
        }

        const string path = "res://assets/airfields/airfields.json";
        if (!FileAccess.FileExists(path))
        {
            _cachedProfileLibrary = AirfieldProfileLibrary.Fallback;
            return _cachedProfileLibrary;
        }

        try
        {
            _cachedProfileLibrary = AirfieldProfileLibrary.Load(FileAccess.GetFileAsString(path));
            return _cachedProfileLibrary;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load airfield profiles from {path}: {error.Message}");
            _cachedProfileLibrary = AirfieldProfileLibrary.Fallback;
            return _cachedProfileLibrary;
        }
    }

    public void Build(
        ITerrainSource map,
        AirfieldSurfaceProfile? profile = null,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho = null,
        Func<WeatherPreset?>? weatherProvider = null,
        bool enableProps = true)
    {
        Build(map, AirfieldCatalog.DefaultNormandyPlacement, profile, terrainOrtho, weatherProvider, enableProps);
    }

    public void Build(
        ITerrainSource map,
        AirfieldPlacementSpec placement,
        AirfieldSurfaceProfile? profile = null,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho = null,
        Func<WeatherPreset?>? weatherProvider = null,
        bool enableProps = true)
    {
        IEnumerator steps = BuildSteps(map, placement, profile, terrainOrtho, weatherProvider, enableProps);
        while (steps.MoveNext())
        {
        }
    }

    /// <summary>
    /// The same work as <c>Build</c> split into steps: each <c>MoveNext</c> runs one construction phase (grade, runway strip,
    /// aprons, structures, ...) and returns, so a streamer can spread an airfield over several
    /// frames instead of paying 25-55 ms in one (spec 0038 L6). Build the node before adding it to
    /// the tree, exactly as <c>Build</c> does; the result is identical.
    /// </summary>
    internal IEnumerator BuildSteps(
        ITerrainSource map,
        AirfieldPlacementSpec placement,
        AirfieldSurfaceProfile? profile = null,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho = null,
        Func<WeatherPreset?>? weatherProvider = null,
        bool enableProps = true)
    {
        _placement = placement;
        _weatherProvider = weatherProvider;
        _surfaceMaterials.Clear();
        _weatherWasDry = true;
        _lastWeatherAtmoRevision = -1;
        Position = new Vector3((float)placement.CenterEast, 0.0f, (float)-placement.CenterNorth);
        AirfieldSurfaceProfile active = profile ?? AirfieldSurfaceProfile.NormandyAlg;
        ApronBay[] bays = ApronBaysFor(active);
        _activeBays = bays;
        _grade = RunwayGradeProfile.Build(placement, map, GroundOffset, ShoulderMeters);
        _gradeTerrain = map;
        BuildSecondaryGrades(placement, map);
        yield return null;
        foreach (object? step in BuildStrip(map, active, bays, terrainOrtho))
        {
            yield return step;
        }

        foreach (object? step in BuildSecondaryStrips(map, active, terrainOrtho))
        {
            yield return step;
        }

        foreach (object? step in BuildAprons(map, active, bays, terrainOrtho))
        {
            yield return step;
        }

        foreach (object? step in BuildPerimeterTrack(map, active, bays, terrainOrtho))
        {
            yield return step;
        }

        BuildStructures(map, active, bays);
        yield return null;
        if (enableProps)
        {
            BuildProceduralProps(map, active, bays);
            yield return null;
        }
        BuildNightLighting(map, active, bays);
        yield return null;
        SetProcess(_windsockSwivels.Count > 0 || _nightFlaresMesh is not null || _surfaceMaterials.Count > 0);
        UpdateWindsocks(0.0);
        UpdateNightLighting(0.0);
        UpdateWeatherSurfaces();
    }

    /// <summary>Binds or updates the live weather source driving the animated airfield windsock(s).</summary>
    public void SetWeatherProvider(Func<WeatherPreset?>? weatherProvider)
    {
        _weatherProvider = weatherProvider;
        UpdateWindsocks(0.0);
        UpdateWeatherSurfaces();
    }

    /// <summary>Immediately synchronizes runway/apron weather surface uniforms with active precipitation.</summary>
    internal void SyncWeatherSurfaces()
    {
        UpdateWeatherSurfaces();
    }

    /// <summary>Applies the synchronized 2D volumetric cloud shadow map to all runway/apron materials.</summary>
    internal void SetVolumetricCloudShadowMap(in VolumetricCloudShadowBinding binding, bool force = false)
    {
        if (!force && _hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.IsEffectivelyEqual(in binding))
        {
            return;
        }

        _volumetricCloudShadow = binding;
        _hasAppliedVolumetricCloudShadow = true;
        for (int i = 0; i < _surfaceMaterials.Count; i++)
        {
            binding.ApplyTo(_surfaceMaterials[i].Material);
        }
    }

    public override void _Process(double delta)
    {
        if (_windsockSwivels.Count > 0)
        {
            UpdateWindsocks(delta);
        }

        if (_nightFlaresMesh is not null)
        {
            UpdateNightLighting(delta);
        }

        if (_surfaceMaterials.Count > 0)
        {
            UpdateWeatherSurfaces();
        }
    }

    private void UpdateWeatherSurfaces()
    {
        int count = _surfaceMaterials.Count;
        if (count == 0)
        {
            return;
        }

        PrecipitationController.PrecipitationSnapshot precip = PrecipitationController.Current;
        if (!precip.Active
            || (precip.RainIntensity <= AirfieldWeatherSurfaceModel.PrecipitationActiveThreshold
                && precip.SnowIntensity <= AirfieldWeatherSurfaceModel.PrecipitationActiveThreshold))
        {
            if (_weatherWasDry)
            {
                return;
            }

            _weatherWasDry = true;
            for (int i = 0; i < count; i++)
            {
                ShaderMaterial mat = _surfaceMaterials[i].Material;
                mat.SetShaderParameter(ParamWeatherWetness, 0.0f);
                mat.SetShaderParameter(ParamWeatherPuddles, 0.0f);
                mat.SetShaderParameter(ParamWeatherRipples, 0.0f);
                mat.SetShaderParameter(ParamWeatherSnow, 0.0f);
                mat.SetShaderParameter(ParamWeatherFlash, 0.0f);
                mat.SetShaderParameter(ParamWeatherTime, 0.0f);
            }

            return;
        }

        SkyAtmosphereState atm = SkyAtmosphereModel.Current;
        int atmoRev = SkyAtmosphereModel.CurrentRevision;
        bool syncAtmo = _weatherWasDry || _lastWeatherAtmoRevision != atmoRev;

        float nightFactor = 0.0f;
        Vector3 lightDir = new(-0.426f, 0.669f, 0.609f);
        Color skyHorizon = default;
        Color skyTop = default;
        Color sunColor = default;

        if (syncAtmo)
        {
            _lastWeatherAtmoRevision = atmoRev;
            nightFactor = AirfieldNightLightingModel.ComputeNightFactor(atm.SunElevationDegrees);
            (float lx, float ly, float lz) = atm.SunElevationDegrees < 0.0f && atm.MoonElevationDegrees > 0.0f
                ? SkyAtmosphereModel.CurrentMoonDirection
                : SkyAtmosphereModel.CurrentSunDirection;
            lightDir = new Vector3(lx, ly, lz);
            if (lightDir.LengthSquared() > 1e-6f)
            {
                lightDir = lightDir.Normalized();
            }
            else
            {
                lightDir = new Vector3(-0.426f, 0.669f, 0.609f);
            }

            skyHorizon = new Color(atm.SkyHorizonColor.R, atm.SkyHorizonColor.G, atm.SkyHorizonColor.B);
            skyTop = new Color(atm.SkyTopColor.R, atm.SkyTopColor.G, atm.SkyTopColor.B);
            sunColor = new Color(atm.DirectionalLightColor.R, atm.DirectionalLightColor.G, atm.DirectionalLightColor.B);
        }

        bool anyActive = false;
        for (int i = 0; i < count; i++)
        {
            SurfaceMaterialBinding binding = _surfaceMaterials[i];
            AirfieldWeatherSurfaceModel.AirfieldWeatherSample sample = AirfieldWeatherSurfaceModel.Compute(
                precip.RainIntensity,
                precip.SnowIntensity,
                precip.LightningFlash,
                binding.SurfaceType,
                atm.SunElevationDegrees,
                precip.ElapsedTimeSec);

            anyActive |= sample.AnyActive;
            ShaderMaterial mat = binding.Material;
            mat.SetShaderParameter(ParamWeatherWetness, sample.Wetness);
            mat.SetShaderParameter(ParamWeatherPuddles, sample.PuddleFill);
            mat.SetShaderParameter(ParamWeatherRipples, sample.RippleStrength);
            mat.SetShaderParameter(ParamWeatherSnow, sample.SnowCover);
            mat.SetShaderParameter(ParamWeatherFlash, sample.LightningGlint);
            mat.SetShaderParameter(ParamWeatherTime, sample.FlowTimeSec);

            if (syncAtmo)
            {
                mat.SetShaderParameter(ParamWeatherNight, nightFactor);
                mat.SetShaderParameter(ParamWeatherSunDir, lightDir);
                mat.SetShaderParameter(ParamWeatherSkyHorizon, skyHorizon);
                mat.SetShaderParameter(ParamWeatherSkyTop, skyTop);
                mat.SetShaderParameter(ParamWeatherSunColor, sunColor);
            }
        }

        _weatherWasDry = !anyActive;
    }

    private void UpdateWindsocks(double delta)
    {
        if (_windsockSwivels.Count == 0 || _windsockMaterial is null)
        {
            return;
        }

        _windsockTime += delta;
        WeatherPreset? preset = _weatherProvider?.Invoke();
        Vec3 wind = preset is not null
            ? preset.WindAt(AirfieldWindsockModel.MastHeightMeters)
            : Vec3.Zero;
        if (_globeConvergenceRad != 0.0)
        {
            wind = GlobeWindMapping.TrueEnuToGridEnu(wind, _globeConvergenceRad);
        }
        double turbulence = preset is not null
            ? preset.TurbulenceAt(AirfieldWindsockModel.MastHeightMeters)
            : 0.0;

        float lastFill = 0.0f;
        float lastSpeed = 0.0f;
        float lastTurb = 0.0f;
        for (int i = 0; i < _windsockSwivels.Count; i++)
        {
            WindsockSwivel swivel = _windsockSwivels[i];
            AirfieldWindsockState state = AirfieldWindsockModel.Evaluate(
                wind.X, wind.Y, turbulence, _windsockTime, swivel.DefaultYawRad);
            float yaw = (float)state.YawRad;
            float c = MathF.Cos(yaw);
            float s = MathF.Sin(yaw);
            // Local +X rotated by +yaw around +Y maps to (cos, 0, -sin) = downwind direction.
            var basis = new Basis(
                new Vector3(c, 0.0f, -s),
                Vector3.Up,
                new Vector3(s, 0.0f, c));
            swivel.Pivot.Transform = new Transform3D(basis, swivel.Origin);
            lastFill = (float)state.Fill;
            lastSpeed = (float)state.SpeedMs;
            lastTurb = (float)state.Turbulence;
        }

        _windsockMaterial.SetShaderParameter(ParamWindFill, lastFill);
        _windsockMaterial.SetShaderParameter(ParamWindSpeedMs, lastSpeed);
        _windsockMaterial.SetShaderParameter(ParamWindTurbulence, lastTurb);
        _windsockMaterial.SetShaderParameter(ParamWindTime, (float)_windsockTime);
    }

    internal void ProjectRunway(GlobeRender globe)
    {
        _globeConvergenceRad = globe.ConvergenceAt(_placement.CenterEast, _placement.CenterNorth);
        globe.Place(this, _placement.CenterEast, _placement.CenterNorth, absoluteVertices: false);
        UpdateWindsocks(0.0);
        var anchor = globe.UnitAt(_placement.CenterEast, _placement.CenterNorth).Basis;
        foreach (string name in DrapedMeshNames)
        {
            if (GetNodeOrNull<MeshInstance3D>(name) is not { } instance)
            {
                continue;
            }

            var arrays = instance.Mesh.SurfaceGetArrays(0);
            var positions = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var normals = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
            globe.ProjectMesh(_placement.CenterEast, _placement.CenterNorth, anchor, positions, normals);
            arrays[(int)Mesh.ArrayType.Vertex] = positions;
            arrays[(int)Mesh.ArrayType.Normal] = normals;
            var mesh = new ArrayMesh();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            instance.Mesh = mesh;
            globe.Place(instance, _placement.CenterEast, _placement.CenterNorth, exactMesh: true);
        }

        // Project all batched MultiMesh structures/props and single MeshInstance structures
        // onto the curved WGS84 globe surface so props stay flush on sloped/long strips.
        foreach (Node child in GetChildren())
        {
            if (child is MultiMeshInstance3D mmi && mmi.Multimesh is { } mm)
            {
                for (int i = 0; i < mm.InstanceCount; i++)
                {
                    mm.SetInstanceTransform(i, ProjectLocalTransform(globe, anchor, mm.GetInstanceTransform(i)));
                }

                globe.Place(mmi, _placement.CenterEast, _placement.CenterNorth, exactMesh: true);
            }
            else if (child is MeshInstance3D mi
                && Array.IndexOf(DrapedMeshNames, mi.Name.ToString()) < 0
                && !mi.Name.ToString().Contains("windsock", StringComparison.OrdinalIgnoreCase))
            {
                mi.Transform = ProjectLocalTransform(globe, anchor, mi.Transform);
                globe.Place(mi, _placement.CenterEast, _placement.CenterNorth, exactMesh: true);
            }
        }

        if (_controlBalconyLight is not null)
        {
            globe.Place(
                _controlBalconyLight,
                _controlBalconyEast,
                _controlBalconyNorth,
                lift: _controlBalconyHeightM,
                exactMesh: true);
        }

        UpdateWeatherSurfaces();
    }

    private Transform3D ProjectLocalTransform(
        GlobeRender globe, GlobeGeodesy.Frame anchor, Transform3D localTransform)
    {
        double east = _placement.CenterEast + localTransform.Origin.X;
        double north = _placement.CenterNorth - localTransform.Origin.Z;
        GlobeGeodesy.Frame surface = globe.SurfaceAt(east, north);
        Vector3 projectedPos = GlobeRender.MeshPosition(anchor, surface, localTransform.Origin.Y);
        var localAxes = new Basis(
            SimBridge.ToGodot(anchor.ToLocalVector(surface.East)),
            SimBridge.ToGodot(anchor.ToLocalVector(surface.Up)),
            SimBridge.ToGodot(anchor.ToLocalVector(-surface.North)));
        return new Transform3D(localAxes * localTransform.Basis, projectedPos);
    }

    private (double East, double North) LocalToWorld(double x, double along)
    {
        double alongCentered = along - _placement.LengthMeters * 0.5;
        return (
            _placement.CenterEast + x * _placement.RightE + alongCentered * _placement.FwdE,
            _placement.CenterNorth + x * _placement.RightN + alongCentered * _placement.FwdN);
    }

    private (double X, double Along) WorldToLocal(double east, double north)
    {
        double de = east - _placement.CenterEast;
        double dn = north - _placement.CenterNorth;
        return (
            de * _placement.RightE + dn * _placement.RightN,
            de * _placement.FwdE + dn * _placement.FwdN + _placement.LengthMeters * 0.5);
    }

    private static ApronBay[] ApronBaysFor(AirfieldSurfaceProfile profile)
    {
        string id = profile.Id.Trim().ToLowerInvariant();
        if (id == AirfieldSurfaceProfile.RafBomberClassA.Id)
        {
            return ClassAWestApronBays;
        }

        if (id == AirfieldSurfaceProfile.LuftwaffeFliegerhorst.Id
            || id == AirfieldSurfaceProfile.RafFighterSector.Id
            || id == AirfieldSurfaceProfile.VvsPermanent.Id
            || id == AirfieldSurfaceProfile.RegiaAeronauticaMed.Id
            || id == AirfieldSurfaceProfile.NordicForestStrip.Id
            || id == AirfieldSurfaceProfile.AlpineValleyBase.Id)
        {
            return FliegerhorstWestApronBays;
        }

        return DefaultWestApronBays;
    }

    private IEnumerable BuildStrip(
        ITerrainSource map,
        AirfieldSurfaceProfile profile,
        ApronBay[] bays,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho)
    {
        double halfW = _placement.HalfWidthMeters;
        double[] crossStations = BuildRunwayCrossStations(halfW);
        double[] alongStations = BuildRunwayAlongStations(_placement.LengthMeters);
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        for (int i = 0; i < alongStations.Length - 1; i++)
        {
            double a0 = alongStations[i];
            double a1 = alongStations[i + 1];
            double aMid = 0.5 * (a0 + a1);
            bool inWestBay = IsInsideWestBay(bays, aMid);

            for (int j = 0; j < crossStations.Length - 1; j++)
            {
                double x0 = crossStations[j];
                double x1 = crossStations[j + 1];

                // Leave west shoulder open where an ApronBay joins seamlessly along x = -halfW.
                if (inWestBay && x1 <= -halfW + 1e-6)
                {
                    continue;
                }

                AddRunwayQuad(tool, map, x0, x1, a0, a1);
            }

            yield return null;
        }

        AddMesh(tool, "Runway", CreateSurfaceMaterial(
            profile.Surface, profile.PaintedCentreline, profile.ThresholdMarkers,
            _placement.LengthMeters, _placement.HalfWidthMeters, terrainOrtho));
    }

    private void BuildSecondaryGrades(AirfieldPlacementSpec placement, IGroundSurface map)
    {
        AirfieldRunwayPlacement[]? sec = placement.SecondaryRunways;
        if (sec is null || sec.Length == 0 || _grade is null)
        {
            _secondaryGrades = null;
            return;
        }

        AirfieldRunwayPlacement primary = placement.PrimaryRunway;
        _secondaryGrades = new RunwayGradeProfile?[sec.Length];
        for (int i = 0; i < sec.Length; i++)
        {
            _secondaryGrades[i] = RunwayGradeProfile.BuildWithIntersectionTieIn(
                in sec[i], in primary, _grade, map, GroundOffset, ShoulderMeters);
        }
    }

    private IEnumerable BuildSecondaryStrips(
        ITerrainSource map,
        AirfieldSurfaceProfile profile,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho)
    {
        AirfieldRunwayPlacement[]? secondary = _placement.SecondaryRunways;
        if (secondary is null || secondary.Length == 0)
        {
            yield break;
        }

        int count = System.Math.Min(secondary.Length, 2);
        for (int r = 0; r < count; r++)
        {
            AirfieldRunwayPlacement sec = secondary[r];
            RunwayGradeProfile? secGrade = _secondaryGrades is not null && r < _secondaryGrades.Length
                ? _secondaryGrades[r]
                : null;
            double halfW = sec.HalfWidthMeters;
            double length = sec.LengthMeters;
            double[] crossStations = BuildRunwayCrossStations(halfW);
            double[] alongStations = BuildRunwayAlongStations(length);
            float crossingBias = 0.004f * (r + 1);

            var tool = new SurfaceTool();
            tool.Begin(Mesh.PrimitiveType.Triangles);

            for (int i = 0; i < alongStations.Length - 1; i++)
            {
                double a0 = alongStations[i];
                double a1 = alongStations[i + 1];
                for (int j = 0; j < crossStations.Length - 1; j++)
                {
                    double x0 = crossStations[j];
                    double x1 = crossStations[j + 1];
                    AddSecondaryRunwayQuad(tool, map, in sec, secGrade, x0, x1, a0, a1, crossingBias);
                }

                yield return null;
            }

            AirfieldSurfaceType secSurface = AirfieldSurfaceProfile.TryParseSurface(sec.SurfaceOverride, out AirfieldSurfaceType parsed)
                ? parsed
                : profile.Surface;
            AddMesh(tool, $"Runway_{r + 1}", CreateSurfaceMaterial(
                secSurface, profile.PaintedCentreline, profile.ThresholdMarkers,
                length, halfW, terrainOrtho));
        }
    }

    private IEnumerable BuildAprons(
        ITerrainSource map,
        AirfieldSurfaceProfile profile,
        ApronBay[] bays,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho)
    {
        double halfW = _placement.HalfWidthMeters;
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        foreach (ApronBay bay in bays)
        {
            double[] xs = BuildApronCrossStations(bay, halfW);
            double[] alongs = BuildApronAlongStations(bay);

            for (int i = 0; i < alongs.Length - 1; i++)
            {
                double a0 = alongs[i];
                double a1 = alongs[i + 1];
                for (int j = 0; j < xs.Length - 1; j++)
                {
                    double x0 = xs[j];
                    double x1 = xs[j + 1];
                    AddApronQuad(tool, map, bay, x0, x1, a0, a1);
                }

                yield return null;
            }
        }

        AddMesh(tool, "Apron", CreateSurfaceMaterial(
            profile.ApronSurface, paintedCentreline: false, thresholdMarkers: false,
            _placement.LengthMeters, _placement.HalfWidthMeters, terrainOrtho));
    }

    /// <summary>
    /// Builds a low-profile visual perimeter dispersal track along the west side connecting
    /// Bay 0, the perimeter blast pens, and Bay 1 (strictly outside Bay 0/Bay 1 spans and
    /// runway shoulders so there is zero overlap or z-fighting).
    /// </summary>
    private IEnumerable BuildPerimeterTrack(
        ITerrainSource map,
        AirfieldSurfaceProfile profile,
        ApronBay[] bays,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        double bay0End = bays[0].AlongEnd;
        double bay1Start = bays[1].AlongStart;
        double bay1End = bays[1].AlongEnd;

        bool pavedBase = profile.ApronSurface == AirfieldSurfaceType.Concrete
            || profile.ApronSurface == AirfieldSurfaceType.Tarmac;
        float peakDeck = pavedBase ? 0.62f : 0.30f;
        float peakShoulder = pavedBase ? 0.86f : 0.72f;

        // Two non-overlapping west perimeter track segments between/beyond the apron bays.
        double trackEnd = System.Math.Min(980.0, _placement.LengthMeters - 60.0);
        foreach (object? step in AddPerimeterSegment(
            tool, map, bay0End + 4.0, bay1Start - 4.0, -54.0, peakDeck, peakShoulder))
        {
            yield return step;
        }

        foreach (object? step in AddPerimeterSegment(
            tool, map, bay1End + 4.0, trackEnd, -54.0, peakDeck, peakShoulder))
        {
            yield return step;
        }

        AddMesh(tool, "PerimeterTrack", CreateSurfaceMaterial(
            profile.ApronSurface, paintedCentreline: false, thresholdMarkers: false,
            _placement.LengthMeters, _placement.HalfWidthMeters, terrainOrtho));
    }

    private IEnumerable AddPerimeterSegment(
        SurfaceTool tool, ITerrainSource map,
        double alongStart, double alongEnd, double centerX,
        float peakDeck, float peakShoulder)
    {
        if (alongEnd - alongStart < 30.0)
        {
            yield break;
        }

        // Cross-section around centerX = -54 m: outer verges stay inside [-63.5, -44.5]
        // (strictly west of the x = -44 runway shoulder and east of the blast pens at x = -74).
        double[] offsets = { -9.5, -6.0, -4.0, 0.0, 4.0, 6.0, 9.5 };
        var alongs = new List<double>();
        for (double a = alongStart; a < alongEnd - 1e-3; a += 10.0)
        {
            alongs.Add(a);
        }

        alongs.Add(alongEnd);

        for (int i = 0; i < alongs.Count - 1; i++)
        {
            double a0 = alongs[i];
            double a1 = alongs[i + 1];
            for (int j = 0; j < offsets.Length - 1; j++)
            {
                double x0 = centerX + offsets[j];
                double x1 = centerX + offsets[j + 1];
                AddTrackQuad(tool, map, x0, x1, a0, a1, centerX, alongStart, alongEnd, peakDeck, peakShoulder);
            }

            yield return null;
        }
    }

    private void AddTrackQuad(
        SurfaceTool tool, ITerrainSource map,
        double x0, double x1, double a0, double a1,
        double centerX, double alongStart, double alongEnd,
        float peakDeck, float peakShoulder)
    {
        (float l00, Color c00) = TrackSample(x0, a0, centerX, alongStart, alongEnd, peakDeck, peakShoulder);
        (float l01, Color c01) = TrackSample(x0, a1, centerX, alongStart, alongEnd, peakDeck, peakShoulder);
        (float l11, Color c11) = TrackSample(x1, a1, centerX, alongStart, alongEnd, peakDeck, peakShoulder);
        (float l10, Color c10) = TrackSample(x1, a0, centerX, alongStart, alongEnd, peakDeck, peakShoulder);

        AddSurfaceVertex(tool, map, x0, a0, l00, c00);
        AddSurfaceVertex(tool, map, x0, a1, l01, c01);
        AddSurfaceVertex(tool, map, x1, a1, l11, c11);

        AddSurfaceVertex(tool, map, x0, a0, l00, c00);
        AddSurfaceVertex(tool, map, x1, a1, l11, c11);
        AddSurfaceVertex(tool, map, x1, a0, l10, c10);
    }

    private static (float Lift, Color Flags) TrackSample(
        double x, double along, double centerX, double alongStart, double alongEnd,
        float peakDeck, float peakShoulder)
    {
        double lat = System.Math.Abs(x - centerX);
        double latDeck = 1.0 - System.Math.Clamp((lat - 3.6) / 3.2, 0.0, 1.0);
        double latBlend = 1.0 - System.Math.Clamp((lat - 4.0) / 5.5, 0.0, 1.0);
        double lonFade = System.Math.Min(
            System.Math.Clamp((along - alongStart) / 14.0, 0.0, 1.0),
            System.Math.Clamp((alongEnd - along) / 14.0, 0.0, 1.0));
        double blend = latBlend * lonFade;
        float lift = (float)(0.58 * blend);
        if (blend < 0.08)
        {
            lift -= 0.08f * (float)(1.0 - blend / 0.08);
        }

        return (lift, new Color((float)(latDeck * lonFade * peakDeck), 1.0f, (float)(blend * peakShoulder), 1.0f));
    }

    private ShaderMaterial CreateSurfaceMaterial(
        AirfieldSurfaceType surfaceType,
        bool paintedCentreline,
        bool thresholdMarkers,
        double runwayLengthMeters,
        double runwayHalfWidthMeters,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho)
    {
        var material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/airfield.gdshader"),
        };
        WorldDrawOrder.Set(material, WorldDrawOrder.Airfield);
        material.SetShaderParameter("surface_type", (int)surfaceType);
        material.SetShaderParameter("runway_length", (float)runwayLengthMeters);
        material.SetShaderParameter("runway_half_width", (float)runwayHalfWidthMeters);
        material.SetShaderParameter("painted_centreline", paintedCentreline);
        material.SetShaderParameter("threshold_markers", thresholdMarkers);
        TerrainWorld.ApplyGroundDetailOverlay(material);
        if (terrainOrtho is { Texture: { } tex, Rect: var rect })
        {
            material.SetShaderParameter("ortho_tex", tex);
            material.SetShaderParameter("ortho_rect", rect);
            material.SetShaderParameter("ortho_enabled", 1.0f);
        }
        else
        {
            material.SetShaderParameter("ortho_enabled", 0.0f);
        }
        _surfaceMaterials.Add(new SurfaceMaterialBinding(material, surfaceType));
        if (_hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.Enabled)
        {
            _volumetricCloudShadow.ApplyTo(material);
        }
        return material;
    }

    private static double[] BuildRunwayCrossStations(double halfW) => halfW > 15.0
        ? new[]
        {
            -halfW - 22.0, -halfW - 14.0, -halfW - 6.0, -halfW - 1.0, -halfW,
            -14.0, -7.0, 0.0, 7.0, 14.0,
            halfW, halfW + 1.0, halfW + 6.0, halfW + 14.0, halfW + 22.0,
        }
        : new[]
        {
            -halfW - 22.0, -halfW - 14.0, -halfW - 6.0, -halfW - 1.0, -halfW,
            -halfW * 0.64, -halfW * 0.32, 0.0, halfW * 0.32, halfW * 0.64,
            halfW, halfW + 1.0, halfW + 6.0, halfW + 14.0, halfW + 22.0,
        };

    private static double[] BuildRunwayAlongStations(double lengthMeters)
    {
        int count = (int)System.Math.Round(lengthMeters / 10.0);
        var stations = new List<double>(count + 8)
        {
            -22.0, -14.0, -6.0,
        };
        for (int s = 0; s <= count; s++)
        {
            stations.Add(s * 10.0);
        }

        if (stations[^1] < lengthMeters - 1e-3)
        {
            stations.Add(lengthMeters);
        }

        stations.Add(lengthMeters + 6.0);
        stations.Add(lengthMeters + 14.0);
        stations.Add(lengthMeters + 22.0);
        return stations.ToArray();
    }

    private static double[] BuildApronCrossStations(ApronBay bay, double halfW)
    {
        // Include -halfW-22 .. -halfW so the south/north bay boundaries share the exact
        // cross-track vertex stations with the adjacent runway shoulder.
        var list = new List<double> { bay.WestOuterEdge };
        double midOuter = 0.5 * (bay.WestOuterEdge + bay.WestDeckEdge);
        if (midOuter > bay.WestOuterEdge + 1.0 && midOuter < bay.WestDeckEdge - 1.0)
        {
            list.Add(midOuter);
        }

        list.Add(bay.WestDeckEdge);
        double subLimit = -halfW - 30.0;
        // Subdivide wide decks (Class-A / Fliegerhorst) every ~16 m so terrain relief is tracked smoothly.
        for (double x = bay.WestDeckEdge + 16.0; x < subLimit; x += 16.0)
        {
            list.Add(x);
        }

        if (bay.WestDeckEdge < subLimit)
        {
            list.Add(subLimit);
        }

        list.Add(-halfW - 22.0);
        list.Add(-halfW - 14.0);
        list.Add(-halfW - 6.0);
        list.Add(-halfW - 1.0);
        list.Add(-halfW);
        list.Sort();
        return list.ToArray();
    }

    private static double[] BuildApronAlongStations(ApronBay bay)
    {
        var list = new List<double>();
        for (double a = bay.AlongStart; a <= bay.AlongEnd + 1e-6; a += 10.0)
        {
            list.Add(a);
        }

        return list.ToArray();
    }

    private static bool IsInsideWestBay(ApronBay[] bays, double along)
    {
        foreach (ApronBay bay in bays)
        {
            if (along > bay.AlongStart && along < bay.AlongEnd)
            {
                return true;
            }
        }

        return false;
    }

    /// <summary>
    /// Height of the drawn runway above the raw terrain at local (x, along): the strip blend
    /// times the distance from the terrain to the graded deck (<see cref="RunwayGradeProfile"/>
    /// + <see cref="GroundOffset"/>), matching the physics <c>AirfieldSurface</c> exactly.
    /// </summary>
    private float RunwayLiftAt(double x, double along)
    {
        double halfWidth = _placement.HalfWidthMeters;
        double length = _placement.LengthMeters;
        double lateral = System.Math.Abs(x);
        double longitudinal = along < 0.0
            ? -along
            : along > length ? along - length : 0.0;
        double lateralBlend = 1.0 - System.Math.Clamp((lateral - halfWidth) / ShoulderMeters, 0.0, 1.0);
        double longitudinalBlend = 1.0 - System.Math.Clamp(longitudinal / ShoulderMeters, 0.0, 1.0);
        double blend = System.Math.Min(lateralBlend, longitudinalBlend);
        float lift = (float)(blend * DeckAboveTerrain(x, along));
        if (blend < 0.05)
        {
            // Gently tuck the outermost terrain-matched skirt edge below terrain chunks.
            lift -= OuterSkirtSink * (float)(1.0 - blend / 0.05);
        }

        return lift;
    }

    /// <summary>Graded deck (+ offset) minus the raw terrain at local (x, along).</summary>
    private double DeckAboveTerrain(double x, double along)
    {
        if (_grade is null || _gradeTerrain is null)
        {
            return GroundOffset;
        }

        (double east, double north) = LocalToWorld(x, along);
        double deck = _grade.DeckAt(along - _placement.LengthMeters * 0.5) + GroundOffset;
        return deck - _gradeTerrain.HeightAt(east, north);
    }

    private float ApronLiftAt(ApronBay bay, double x, double along)
    {
        float shoulderLift = RunwayLiftAt(x, along);
        double southRamp = System.Math.Clamp(
            (along - bay.AlongStart) / System.Math.Max(1.0, bay.DeckAlongStart - bay.AlongStart), 0.0, 1.0);
        double northRamp = System.Math.Clamp(
            (bay.AlongEnd - along) / System.Math.Max(1.0, bay.AlongEnd - bay.DeckAlongEnd), 0.0, 1.0);
        double alongBlend = System.Math.Min(southRamp, northRamp);
        double westBlend = System.Math.Clamp(
            (x - bay.WestOuterEdge) / System.Math.Max(1.0, bay.WestDeckEdge - bay.WestOuterEdge), 0.0, 1.0);
        double apronBlend = System.Math.Min(alongBlend, westBlend);
        // At the runway edge the apron meets the graded deck; across the runway shoulder width it
        // relaxes to the terrain-following apron deck, so the junction stays seamless.
        double runwayEdgeBlend = 1.0 - System.Math.Clamp(
            (System.Math.Abs(x) - _placement.HalfWidthMeters) / ShoulderMeters, 0.0, 1.0);
        double apronDeck = GroundOffset + runwayEdgeBlend * (DeckAboveTerrain(x, along) - GroundOffset);
        float apronLift = (float)(apronDeck * apronBlend);
        if (apronBlend < 0.05)
        {
            apronLift -= OuterSkirtSink * (float)(1.0 - apronBlend / 0.05);
        }

        return System.Math.Max(shoulderLift, apronLift);
    }

    internal double SampleVisualGroundHeight(ITerrainSource map, double east, double north) =>
        VisualGroundHeightAt(map, _activeBays, east, north);

    private double VisualGroundHeightAt(ITerrainSource map, ApronBay[] bays, double east, double north)
    {
        (double x, double along) = WorldToLocal(east, north);
        double lift = System.Math.Max(0.0, RunwayLiftAt(x, along));

        AirfieldRunwayPlacement[]? secondary = _placement.SecondaryRunways;
        if (secondary is not null)
        {
            for (int i = 0; i < secondary.Length; i++)
            {
                ref readonly AirfieldRunwayPlacement sec = ref secondary[i];
                double dE = east - sec.CenterEast;
                double dN = north - sec.CenterNorth;
                double sx = dE * sec.RightE + dN * sec.RightN;
                double sAlong = dE * sec.FwdE + dN * sec.FwdN + sec.LengthMeters * 0.5;
                if (System.Math.Abs(sx) > sec.HalfWidthMeters + ShoulderMeters
                    || sAlong < -ShoulderMeters
                    || sAlong > sec.LengthMeters + ShoulderMeters)
                {
                    continue;
                }

                RunwayGradeProfile? secGrade = _secondaryGrades is not null && i < _secondaryGrades.Length
                    ? _secondaryGrades[i]
                    : null;
                double secLift = System.Math.Max(0.0, SecondaryRunwayLiftAt(
                    in sec, secGrade, sx, sAlong, east, north, map));
                if (secLift > lift)
                {
                    lift = secLift;
                }
            }
        }

        foreach (ApronBay bay in bays)
        {
            if (along >= bay.AlongStart && along <= bay.AlongEnd
                && x >= bay.WestOuterEdge && x <= -_placement.HalfWidthMeters)
            {
                double apronLift = System.Math.Max(0.0, ApronLiftAt(bay, x, along));
                if (apronLift > lift)
                {
                    lift = apronLift;
                }
            }
        }

        return map.HeightAt(east, north) + System.Math.Max(lift, TerrainVisualChunkLift);
    }

    private float SecondaryRunwayLiftAt(
        in AirfieldRunwayPlacement sec,
        RunwayGradeProfile? secGrade,
        double x,
        double along,
        double east,
        double north,
        ITerrainSource map)
    {
        double halfWidth = sec.HalfWidthMeters;
        double length = sec.LengthMeters;
        double lateral = System.Math.Abs(x);
        double longitudinal = along < 0.0
            ? -along
            : along > length ? along - length : 0.0;
        double lateralBlend = 1.0 - System.Math.Clamp((lateral - halfWidth) / ShoulderMeters, 0.0, 1.0);
        double longitudinalBlend = 1.0 - System.Math.Clamp(longitudinal / ShoulderMeters, 0.0, 1.0);
        double blend = System.Math.Min(lateralBlend, longitudinalBlend);
        double deckAbove = secGrade is not null
            ? (secGrade.DeckAt(along - length * 0.5) + GroundOffset) - map.HeightAt(east, north)
            : GroundOffset;
        float lift = (float)(blend * deckAbove);
        if (blend < 0.05)
        {
            lift -= OuterSkirtSink * (float)(1.0 - blend / 0.05);
        }

        return lift;
    }

    private void AddSecondaryRunwayQuad(
        SurfaceTool tool,
        ITerrainSource map,
        in AirfieldRunwayPlacement sec,
        RunwayGradeProfile? secGrade,
        double x0,
        double x1,
        double a0,
        double a1,
        float crossingBias)
    {
        AddSecondarySurfaceVertex(tool, map, in sec, secGrade, x0, a0, crossingBias);
        AddSecondarySurfaceVertex(tool, map, in sec, secGrade, x0, a1, crossingBias);
        AddSecondarySurfaceVertex(tool, map, in sec, secGrade, x1, a1, crossingBias);

        AddSecondarySurfaceVertex(tool, map, in sec, secGrade, x0, a0, crossingBias);
        AddSecondarySurfaceVertex(tool, map, in sec, secGrade, x1, a1, crossingBias);
        AddSecondarySurfaceVertex(tool, map, in sec, secGrade, x1, a0, crossingBias);
    }

    private void AddSecondarySurfaceVertex(
        SurfaceTool tool,
        ITerrainSource map,
        in AirfieldRunwayPlacement sec,
        RunwayGradeProfile? secGrade,
        double x,
        double along,
        float crossingBias)
    {
        double fwd = along - sec.LengthMeters * 0.5;
        double east = sec.CenterEast + x * sec.RightE + fwd * sec.FwdE;
        double north = sec.CenterNorth + x * sec.RightN + fwd * sec.FwdN;
        float lift = SecondaryRunwayLiftAt(in sec, secGrade, x, along, east, north, map) + crossingBias;
        Color flags = RunwayFlagsForDimensions(x, along, sec.HalfWidthMeters, sec.LengthMeters);
        tool.SetColor(flags);
        tool.SetUV(new Vector2((float)x, (float)along));
        tool.SetUV2(new Vector2((float)east, (float)-north));
        tool.AddVertex(new Vector3(
            (float)(east - _placement.CenterEast),
            (float)map.HeightAt(east, north) + lift,
            (float)-(north - _placement.CenterNorth)));
    }

    private void AddRunwayQuad(
        SurfaceTool tool, ITerrainSource map, double x0, double x1, double a0, double a1)
    {
        AddSurfaceVertex(tool, map, x0, a0, RunwayLiftAt(x0, a0), RunwayFlags(x0, a0));
        AddSurfaceVertex(tool, map, x0, a1, RunwayLiftAt(x0, a1), RunwayFlags(x0, a1));
        AddSurfaceVertex(tool, map, x1, a1, RunwayLiftAt(x1, a1), RunwayFlags(x1, a1));

        AddSurfaceVertex(tool, map, x0, a0, RunwayLiftAt(x0, a0), RunwayFlags(x0, a0));
        AddSurfaceVertex(tool, map, x1, a1, RunwayLiftAt(x1, a1), RunwayFlags(x1, a1));
        AddSurfaceVertex(tool, map, x1, a0, RunwayLiftAt(x1, a0), RunwayFlags(x1, a0));
    }

    private void AddApronQuad(
        SurfaceTool tool, ITerrainSource map, ApronBay bay,
        double x0, double x1, double a0, double a1)
    {
        AddSurfaceVertex(tool, map, x0, a0, ApronLiftAt(bay, x0, a0), ApronFlags(bay, x0, a0));
        AddSurfaceVertex(tool, map, x0, a1, ApronLiftAt(bay, x0, a1), ApronFlags(bay, x0, a1));
        AddSurfaceVertex(tool, map, x1, a1, ApronLiftAt(bay, x1, a1), ApronFlags(bay, x1, a1));

        AddSurfaceVertex(tool, map, x0, a0, ApronLiftAt(bay, x0, a0), ApronFlags(bay, x0, a0));
        AddSurfaceVertex(tool, map, x1, a1, ApronLiftAt(bay, x1, a1), ApronFlags(bay, x1, a1));
        AddSurfaceVertex(tool, map, x1, a0, ApronLiftAt(bay, x1, a0), ApronFlags(bay, x1, a0));
    }

    private Color RunwayFlags(double x, double along) =>
        RunwayFlagsForDimensions(x, along, _placement.HalfWidthMeters, _placement.LengthMeters);

    private static Color RunwayFlagsForDimensions(double x, double along, double halfW, double length)
    {
        double absX = System.Math.Abs(x);
        double latDeck = 1.0 - System.Math.Clamp((absX - (halfW - 1.5)) / 5.5, 0.0, 1.0);
        double endDist = along < 0.0 ? -along : along > length ? along - length : 0.0;
        double lonDeck = 1.0 - System.Math.Clamp((endDist + 1.0) / 7.0, 0.0, 1.0);
        if (along >= 2.0 && along <= length - 2.0)
        {
            lonDeck = 1.0;
        }

        double deck = System.Math.Min(latDeck, lonDeck);
        double latShoulder = 1.0 - System.Math.Clamp((absX - (halfW + 1.0)) / 14.0, 0.0, 1.0);
        double lonShoulder = 1.0 - System.Math.Clamp(endDist / 16.0, 0.0, 1.0);
        double shoulder = System.Math.Min(latShoulder, lonShoulder);
        return new Color((float)deck, 0.0f, (float)shoulder, 1.0f);
    }

    private static Color ApronFlags(ApronBay bay, double x, double along)
    {
        double alongDeck = System.Math.Min(
            System.Math.Clamp((along - (bay.DeckAlongStart - 5.5)) / 5.5, 0.0, 1.0),
            System.Math.Clamp(((bay.DeckAlongEnd + 5.5) - along) / 5.5, 0.0, 1.0));
        double westDeck = System.Math.Clamp(
            (x - (bay.WestDeckEdge - 5.5)) / 5.5, 0.0, 1.0);
        double deck = alongDeck * westDeck;

        double alongShoulder = System.Math.Min(
            System.Math.Clamp((along - (bay.AlongStart + 3.0)) / 13.0, 0.0, 1.0),
            System.Math.Clamp(((bay.AlongEnd - 3.0) - along) / 13.0, 0.0, 1.0));
        double westShoulder = System.Math.Clamp(
            (x - (bay.WestOuterEdge + 4.0)) / System.Math.Max(1.0, bay.WestDeckEdge - (bay.WestOuterEdge + 4.0)),
            0.0, 1.0);
        double shoulder = alongShoulder * westShoulder;

        return new Color((float)deck, 1.0f, (float)shoulder, 1.0f);
    }

    private void AddSurfaceVertex(
        SurfaceTool tool, ITerrainSource map, double x, double along, float lift, Color flags)
    {
        (double east, double north) = LocalToWorld(x, along);
        tool.SetColor(flags);
        tool.SetUV(new Vector2((float)x, (float)along));
        tool.SetUV2(new Vector2((float)east, (float)-north));
        tool.AddVertex(new Vector3(
            (float)(east - _placement.CenterEast),
            (float)map.HeightAt(east, north) + lift,
            (float)-(north - _placement.CenterNorth)));
    }

    private void BuildStructures(ITerrainSource map, AirfieldSurfaceProfile profile, ApronBay[] bays)
    {
        EnsureShadowTextures();
        EnsureDispersalPadTextures();
        IReadOnlyList<AirfieldPlacement> placements = AirfieldStructureLayout.PlacementsFor(profile);
        var grouped = new Dictionary<string, List<(AirfieldPlacement Placement, Transform3D Transform)>>(
            StringComparer.OrdinalIgnoreCase);

        Func<double, double, double> heightAt = (e, n) => VisualGroundHeightAt(map, bays, e, n);
        double headingDeg = _placement.GridHeadingRad * (180.0 / System.Math.PI);
        int shadowDecals = 0;

        foreach (AirfieldPlacement p in placements)
        {
            if (!AirfieldStructureLayout.Catalog.TryGetValue(p.ModelId, out AirfieldModelSpec? spec))
            {
                continue;
            }

            if (!AirfieldStructureLayout.IsClearOfSecondaryRunways(
                in _placement, p.EastOffset, p.Along, spec.HalfWidthMeters, spec.HalfLengthMeters, p.YawDeg))
            {
                continue;
            }

            (double east, double north) = LocalToWorld(p.EastOffset, p.Along);
            double worldYawDeg = p.YawDeg - headingDeg;
            AirfieldSeatingResult seat = AirfieldStructureLayout.ComputeSeating(
                heightAt, east, north, worldYawDeg, spec);
            Transform3D xform = BuildPlacementTransform(
                east - _placement.CenterEast, north - _placement.CenterNorth, worldYawDeg, seat);

            if (!grouped.TryGetValue(p.ModelId, out var list))
            {
                list = new List<(AirfieldPlacement, Transform3D)>();
                grouped[p.ModelId] = list;
            }

            list.Add((p, xform));

            if (spec.ContactShadowOpacity > 0.0f)
            {
                shadowDecals += AddContactShadows(p, spec, xform);
            }

            if (string.Equals(p.ModelId, "raf-windsock", StringComparison.OrdinalIgnoreCase))
            {
                AddAnimatedWindsock(p, xform, worldYawDeg, spec.VisibilityRangeEndMeters);
            }
        }

        int loadedModels = 0;
        int placedInstances = 0;
        foreach (KeyValuePair<string, List<(AirfieldPlacement Placement, Transform3D Transform)>> pair in grouped)
        {
            string modelId = pair.Key;
            AirfieldModelSpec spec = AirfieldStructureLayout.Catalog[modelId];
            Mesh? mesh = LoadModelMesh(modelId);
            if (mesh is null)
            {
                continue;
            }

            loadedModels++;
            var items = pair.Value;
            placedInstances += items.Count;
            GeometryInstance3D.ShadowCastingSetting shadowMode = spec.CastShadows
                ? GeometryInstance3D.ShadowCastingSetting.On
                : GeometryInstance3D.ShadowCastingSetting.Off;

            if (items.Count == 1)
            {
                AddChild(new MeshInstance3D
                {
                    Name = $"Airfield_{items[0].Placement.Tag}",
                    Mesh = mesh,
                    Transform = items[0].Transform,
                    CastShadow = shadowMode,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                    VisibilityRangeEnd = spec.VisibilityRangeEndMeters,
                });
            }
            else
            {
                var multi = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    InstanceCount = items.Count,
                    Mesh = mesh,
                };
                for (int i = 0; i < items.Count; i++)
                {
                    multi.SetInstanceTransform(i, items[i].Transform);
                }

                AddChild(new MultiMeshInstance3D
                {
                    Name = $"AirfieldBatch_{modelId}",
                    Multimesh = multi,
                    CastShadow = shadowMode,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                    VisibilityRangeEnd = spec.VisibilityRangeEndMeters,
                });
            }
        }

        AirfieldProfileBudget budget = AirfieldStructureLayout.ComputeBudget(profile);
        GD.Print($"Airfield structures: {_placement.Id} ({profile.Id}, {placedInstances} objects, {loadedModels} models, " +
                 $"{budget.TotalTriangles} tris, {budget.BatchedDrawCalls} batched draws, {shadowDecals} contact decals)");
    }

    private void BuildProceduralProps(ITerrainSource map, AirfieldSurfaceProfile profile, ApronBay[] bays)
    {
        IReadOnlyList<AirfieldPropPlacement> planned = AirfieldStructureLayout.PlanProps(
            profile, _placement.LengthMeters, _placement.WidthMeters, _placement.Id, _placement);
        if (planned.Count == 0)
        {
            return;
        }

        var grouped = new Dictionary<AirfieldPropKind, (AirfieldSurfaceType Style, List<Transform3D> Transforms)>(7);
        Func<double, double, double> heightAt = (e, n) => VisualGroundHeightAt(map, bays, e, n);
        double headingDeg = _placement.GridHeadingRad * (180.0 / System.Math.PI);

        for (int i = 0; i < planned.Count; i++)
        {
            AirfieldPropPlacement p = planned[i];
            if (!AirfieldStructureLayout.PropCatalog.TryGetValue(p.Kind, out AirfieldPropSpec? spec))
            {
                continue;
            }

            (double east, double north) = LocalToWorld(p.EastOffset, p.Along);
            double worldYawDeg = p.YawDeg - headingDeg;
            AirfieldSeatingResult seat = AirfieldStructureLayout.ComputePropSeating(
                heightAt, east, north, worldYawDeg, spec);
            Transform3D xform = BuildPlacementTransform(
                east - _placement.CenterEast, north - _placement.CenterNorth, worldYawDeg, seat);

            if (!grouped.TryGetValue(p.Kind, out var bucket))
            {
                bucket = (p.SurfaceStyle, new List<Transform3D>(16));
                grouped[p.Kind] = bucket;
            }

            bucket.Transforms.Add(xform);
        }

        ShaderMaterial propMaterial = AirfieldPropMeshes.SharedMaterial;
        int batchDrawCalls = 0;
        foreach (var pair in grouped)
        {
            AirfieldPropKind kind = pair.Key;
            var (style, transforms) = pair.Value;
            if (transforms.Count == 0)
            {
                continue;
            }

            AirfieldPropSpec spec = AirfieldStructureLayout.PropCatalog[kind];
            ArrayMesh mesh = AirfieldPropMeshes.GetMesh(kind, style);
            var multi = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                InstanceCount = transforms.Count,
                Mesh = mesh,
            };
            for (int i = 0; i < transforms.Count; i++)
            {
                multi.SetInstanceTransform(i, transforms[i]);
            }

            AddChild(new MultiMeshInstance3D
            {
                Name = $"AirfieldProps_{kind}",
                Multimesh = multi,
                MaterialOverride = propMaterial,
                CastShadow = spec.CastShadows
                    ? GeometryInstance3D.ShadowCastingSetting.On
                    : GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                VisibilityRangeEnd = spec.VisibilityRangeEndMeters,
                VisibilityRangeEndMargin = spec.VisibilityRangeEndMarginMeters,
                VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
            });
            batchDrawCalls++;
        }

        GD.Print($"Airfield props: {_placement.Id} ({profile.Id}, {planned.Count} instances in {batchDrawCalls} MultiMesh draws)");
    }

    private void BuildNightLighting(ITerrainSource map, AirfieldSurfaceProfile profile, ApronBay[] bays)
    {
        IReadOnlyList<AirfieldNightLightPlacement> planned = AirfieldNightLightingModel.PlanNightLights(
            profile, _placement.LengthMeters, _placement.WidthMeters, _placement.Id);
        if (planned.Count == 0)
        {
            return;
        }

        Shader? flareShader = GD.Load<Shader>("res://assets/shaders/airfield_flare.gdshader");
        if (flareShader is null)
        {
            return;
        }

        EnsureFlareQuadMesh();
        EnsureGooseneckPotMesh();

        var flareMulti = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = planned.Count,
            Mesh = _flareQuadMesh,
        };

        var potTransforms = new List<Transform3D>(planned.Count);
        Func<double, double, double> heightAt = (e, n) => VisualGroundHeightAt(map, bays, e, n);
        double headingDeg = _placement.GridHeadingRad * (180.0 / System.Math.PI);

        var potProxySpec = new AirfieldModelSpec(
            "gooseneck-flare-pot",
            HalfWidthMeters: 0.25,
            HalfLengthMeters: 0.25,
            FootingDepthMeters: 0.12,
            AirfieldSeatingMode.FollowTerrainSlope,
            Triangles: 48,
            MaterialSurfaces: 1,
            VisibilityRangeEndMeters: 1600f,
            CastShadows: false,
            ContactShadowOpacity: 0.0f);

        bool hasControlBalconyLight = false;

        for (int i = 0; i < planned.Count; i++)
        {
            AirfieldNightLightPlacement item = planned[i];
            (double east, double north) = LocalToWorld(item.EastOffset, item.Along);
            double groundY = VisualGroundHeightAt(map, bays, east, north);
            double lightY = groundY + item.HeightAboveGroundMeters;
            float relX = (float)(east - _placement.CenterEast);
            float relZ = (float)-(north - _placement.CenterNorth);

            flareMulti.SetInstanceTransform(i, new Transform3D(Basis.Identity, new Vector3(relX, (float)lightY, relZ)));

            (Color hue, float kindCode) = item.Kind switch
            {
                AirfieldNightLightKind.RunwayGooseneckFlare => (new Color(1.00f, 0.44f, 0.08f, 1.0f), 0.00f),
                AirfieldNightLightKind.ApproachThresholdGreen => (new Color(0.10f, 1.00f, 0.30f, 1.0f), 0.25f),
                AirfieldNightLightKind.StopBarRed => (new Color(1.00f, 0.09f, 0.05f, 1.0f), 0.25f),
                AirfieldNightLightKind.TaxiDispersalBlue => (new Color(0.14f, 0.42f, 1.00f, 1.0f), 0.50f),
                AirfieldNightLightKind.ControlObstructionBeacon => (new Color(1.00f, 0.08f, 0.05f, 1.0f), 0.75f),
                AirfieldNightLightKind.ControlWindowGlow => (new Color(1.00f, 0.68f, 0.28f, 1.0f), 1.00f),
                _ => (new Color(1.00f, 0.74f, 0.36f, 1.0f), 1.00f),
            };

            flareMulti.SetInstanceColor(i, hue);
            flareMulti.SetInstanceCustomData(i, new Color(item.SizeMeters, kindCode, item.PhaseSeed, item.Intensity));

            if (item.HasGroundPot)
            {
                double worldYawDeg = item.PhaseSeed * 360.0 - headingDeg;
                AirfieldSeatingResult seat = AirfieldStructureLayout.ComputeSeating(
                    heightAt, east, north, worldYawDeg, potProxySpec);
                potTransforms.Add(BuildPlacementTransform(
                    east - _placement.CenterEast, north - _placement.CenterNorth, worldYawDeg, seat));
            }

            if (!hasControlBalconyLight && item.Kind == AirfieldNightLightKind.ControlWindowGlow)
            {
                hasControlBalconyLight = true;
                _controlBalconyEast = east;
                _controlBalconyNorth = north;
                _controlBalconyHeightM = lightY;
                _controlBalconyLight = new OmniLight3D
                {
                    Name = "AirfieldControlBalconyLight",
                    Position = new Vector3(relX, (float)lightY, relZ),
                    LightColor = new Color(1.00f, 0.72f, 0.34f),
                    LightEnergy = 0.0f,
                    OmniRange = 12.0f,
                    OmniAttenuation = 1.6f,
                    ShadowEnabled = false,
                    Visible = false,
                };
                AddChild(_controlBalconyLight);
            }
        }

        _nightFlareMaterial = new ShaderMaterial
        {
            Shader = flareShader,
            RenderPriority = 3,
        };
        _nightFlareMaterial.SetShaderParameter(ParamNightFactor, 0.0f);
        _nightFlareMaterial.SetShaderParameter(ParamFlareTime, 0.0f);
        _nightFlareMaterial.SetShaderParameter(ParamDistanceScaleGain, 0.0038f);
        _nightFlareMaterial.SetShaderParameter(ParamMaxDistanceBoostM, 3.4f);
        _nightFlareMaterial.SetShaderParameter(ParamDistanceAttenuation, 0.00014f);

        _nightFlaresMesh = new MultiMeshInstance3D
        {
            Name = "AirfieldNightFlares",
            Multimesh = flareMulti,
            MaterialOverride = _nightFlareMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            VisibilityRangeEnd = 9000.0f,
            VisibilityRangeEndMargin = 400.0f,
            VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
            ExtraCullMargin = 20.0f,
            Visible = false,
        };
        AddChild(_nightFlaresMesh);

        if (potTransforms.Count > 0)
        {
            var potMulti = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                InstanceCount = potTransforms.Count,
                Mesh = _gooseneckPotMesh,
            };
            for (int i = 0; i < potTransforms.Count; i++)
            {
                potMulti.SetInstanceTransform(i, potTransforms[i]);
            }

            _nightPotsMesh = new MultiMeshInstance3D
            {
                Name = "AirfieldNightFlarePots",
                Multimesh = potMulti,
                MaterialOverride = AirfieldPropMeshes.SharedMaterial,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                VisibilityRangeEnd = 900.0f,
                VisibilityRangeEndMargin = 80.0f,
                VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
                Visible = false,
            };
            AddChild(_nightPotsMesh);
        }
    }

    private void UpdateNightLighting(double delta)
    {
        if (_nightFlaresMesh is null || _nightFlareMaterial is null)
        {
            return;
        }

        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        AirfieldNightLightFrame frame = AirfieldNightLightingModel.EvaluateFrame(sunElev);

        if (!frame.Active)
        {
            if (_lastNightFactor != 0.0f)
            {
                _lastNightFactor = 0.0f;
                _nightFlaresMesh.Visible = false;
                if (_nightPotsMesh is not null)
                {
                    _nightPotsMesh.Visible = false;
                }
                if (_controlBalconyLight is not null)
                {
                    _controlBalconyLight.Visible = false;
                    _controlBalconyLight.LightEnergy = 0.0f;
                }
                _nightFlareMaterial.SetShaderParameter(ParamNightFactor, 0.0f);
                ApplyWindowGlowEnergies(0.0f, 0.0f);
            }
            return;
        }

        _nightTime = (_nightTime + delta) % 1000.0;
        if (!_nightFlaresMesh.Visible)
        {
            _nightFlaresMesh.Visible = true;
        }
        if (_nightPotsMesh is not null && !_nightPotsMesh.Visible)
        {
            _nightPotsMesh.Visible = true;
        }

        _nightFlareMaterial.SetShaderParameter(ParamFlareTime, (float)_nightTime);

        if (MathF.Abs(frame.NightFactor - _lastNightFactor) > 1e-4f)
        {
            _lastNightFactor = frame.NightFactor;
            _nightFlareMaterial.SetShaderParameter(ParamNightFactor, frame.NightFactor);
            if (_controlBalconyLight is not null)
            {
                _controlBalconyLight.Visible = true;
                _controlBalconyLight.LightEnergy = frame.BalconyLightEnergy;
            }
            ApplyWindowGlowEnergies(frame.TowerWindowEnergy, frame.HutWindowEnergy);
        }
    }

    private static void ApplyWindowGlowEnergies(float towerEnergy, float hutEnergy)
    {
        if (_towerGlassNightMaterial is not null)
        {
            _towerGlassNightMaterial.EmissionEnergyMultiplier = towerEnergy;
        }
        if (_caravanGlassNightMaterial is not null)
        {
            _caravanGlassNightMaterial.EmissionEnergyMultiplier = towerEnergy * 0.92f;
        }
        if (_lwCtrlGlassNightMaterial is not null)
        {
            _lwCtrlGlassNightMaterial.EmissionEnergyMultiplier = towerEnergy;
        }
        if (_hutGlassNightMaterial is not null)
        {
            _hutGlassNightMaterial.EmissionEnergyMultiplier = hutEnergy;
        }
    }

    private static void EnsureFlareQuadMesh()
    {
        if (_flareQuadMesh is not null)
        {
            return;
        }

        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        Vector3 n = new(0.0f, 0.0f, 1.0f);

        void Emit(float x, float y, float u, float v)
        {
            st.SetNormal(n);
            st.SetUV(new Vector2(u, v));
            st.AddVertex(new Vector3(x, y, 0.0f));
        }

        Emit(-0.5f, -0.5f, 0.0f, 1.0f);
        Emit(0.5f, -0.5f, 1.0f, 1.0f);
        Emit(0.5f, 0.5f, 1.0f, 0.0f);
        Emit(-0.5f, -0.5f, 0.0f, 1.0f);
        Emit(0.5f, 0.5f, 1.0f, 0.0f);
        Emit(-0.5f, 0.5f, 0.0f, 0.0f);

        _flareQuadMesh = st.Commit();
    }

    private static void EnsureGooseneckPotMesh()
    {
        if (_gooseneckPotMesh is not null)
        {
            return;
        }

        // Compact 1944 RAF/USAAF cast-iron gooseneck paraffin flare pot (~0.24 m wide, 0.30 m tall,
        // colour-only attributes compatible with AirfieldPropMeshes.SharedMaterial).
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        var ironBody = new Color(0.055f, 0.052f, 0.048f, 0.85f);
        var ironSoot = new Color(0.032f, 0.030f, 0.028f, 0.72f);
        var uvMat = new Vector2(0.84f, 0.25f);
        var uvMode = new Vector2(0.0f, 0.55f);

        void Emit(Vector3 pos, Vector3 nrm, Color col)
        {
            st.SetNormal(nrm);
            st.SetUV(uvMat);
            st.SetUV2(uvMode);
            st.SetColor(col);
            st.AddVertex(pos);
        }

        // 1. Squat octagonal paraffin reservoir can (y = -0.06..0.19 m, r = 0.125 m -> 0.105 m)
        const int sides = 8;
        const float yBot = -0.06f;
        const float yTop = 0.19f;
        const float rBot = 0.130f;
        const float rTop = 0.108f;
        for (int i = 0; i < sides; i++)
        {
            float a0 = MathF.Tau * i / sides;
            float a1 = MathF.Tau * (i + 1) / sides;
            float c0 = MathF.Cos(a0), s0 = MathF.Sin(a0);
            float c1 = MathF.Cos(a1), s1 = MathF.Sin(a1);
            var n0 = new Vector3(c0, 0.12f, s0).Normalized();
            var n1 = new Vector3(c1, 0.12f, s1).Normalized();

            var p00 = new Vector3(rBot * c0, yBot, rBot * s0);
            var p10 = new Vector3(rBot * c1, yBot, rBot * s1);
            var p11 = new Vector3(rTop * c1, yTop, rTop * s1);
            var p01 = new Vector3(rTop * c0, yTop, rTop * s0);

            Emit(p00, n0, ironSoot);
            Emit(p10, n1, ironSoot);
            Emit(p11, n1, ironBody);
            Emit(p00, n0, ironSoot);
            Emit(p11, n1, ironBody);
            Emit(p01, n0, ironBody);

            // Top cap triangle
            Emit(new Vector3(0.0f, yTop + 0.015f, 0.0f), Vector3.Up, ironBody);
            Emit(p01, Vector3.Up, ironBody);
            Emit(p11, Vector3.Up, ironBody);
        }

        // 2. Angled gooseneck wick spout rising from (0, 0.19, 0.02) to burner mouth (0, 0.31, -0.03)
        const int spoutSides = 6;
        Vector3 sA = new(0.0f, 0.18f, 0.02f);
        Vector3 sB = new(0.0f, 0.30f, -0.02f);
        for (int i = 0; i < spoutSides; i++)
        {
            float a0 = MathF.Tau * i / spoutSides;
            float a1 = MathF.Tau * (i + 1) / spoutSides;
            float c0 = MathF.Cos(a0), s0 = MathF.Sin(a0);
            float c1 = MathF.Cos(a1), s1 = MathF.Sin(a1);
            var n0 = new Vector3(c0, 0.0f, s0);
            var n1 = new Vector3(c1, 0.0f, s1);

            var p00 = sA + new Vector3(0.036f * c0, 0.0f, 0.036f * s0);
            var p10 = sA + new Vector3(0.036f * c1, 0.0f, 0.036f * s1);
            var p11 = sB + new Vector3(0.028f * c1, 0.0f, 0.028f * s1);
            var p01 = sB + new Vector3(0.028f * c0, 0.0f, 0.028f * s0);

            Emit(p00, n0, ironBody);
            Emit(p10, n1, ironBody);
            Emit(p11, n1, ironSoot);
            Emit(p00, n0, ironBody);
            Emit(p11, n1, ironSoot);
            Emit(p01, n0, ironSoot);
        }

        _gooseneckPotMesh = st.Commit();
    }

    private static Transform3D BuildPlacementTransform(
        double east, double north, double yawDeg, AirfieldSeatingResult seat)
    {
        float yawRad = Mathf.DegToRad((float)yawDeg);
        Vector3 up = new Vector3((float)seat.NormalX, (float)seat.NormalY, (float)seat.NormalZ).Normalized();
        // Local -Z points North (0, 0, -1) at yaw = 0; +yaw rotates CCW around +Y (North -> West).
        Vector3 flatFwd = new Vector3(-Mathf.Sin(yawRad), 0.0f, -Mathf.Cos(yawRad));
        Vector3 fwd = (flatFwd - up * flatFwd.Dot(up)).Normalized();
        Vector3 right = fwd.Cross(up).Normalized();
        Vector3 back = -fwd;
        var basis = new Basis(right, up, back);
        var origin = new Vector3((float)east, (float)seat.BaseY, (float)-north);
        return new Transform3D(basis, origin);
    }

    private static Mesh? LoadModelMesh(string modelId)
    {
        if (_modelMeshCache.TryGetValue(modelId, out Mesh? cached) && GodotObject.IsInstanceValid(cached))
        {
            return cached;
        }

        string path = $"res://assets/airfields/models/{modelId}.glb";
        if (!ResourceLoader.Exists(path, "PackedScene"))
        {
            GD.PushWarning($"Airfield: missing authored model {path}");
            return null;
        }

        PackedScene? scene = ResourceLoader.Load<PackedScene>(path);
        Node3D? root = scene?.Instantiate<Node3D>();
        if (root is null)
        {
            GD.PushWarning($"Airfield: could not instantiate {path}");
            return null;
        }

        Mesh? found = FindFirstMesh(root);
        root.Free();
        if (found is null)
        {
            GD.PushWarning($"Airfield: no MeshInstance3D inside {path}");
            return null;
        }

        Mesh processed = ApplyAuthoredSurfaceShaders(found);
        _modelMeshCache[modelId] = processed;
        return processed;
    }

    private static Mesh ApplyAuthoredSurfaceShaders(Mesh source)
    {
        int surfaceCount = source.GetSurfaceCount();
        bool needsOverride = false;
        for (int s = 0; s < surfaceCount; s++)
        {
            string? matName = source.SurfaceGetMaterial(s)?.ResourceName;
            if (IsCustomShaderSurface(matName))
            {
                needsOverride = true;
                break;
            }
        }

        if (!needsOverride)
        {
            return source;
        }

        var copy = (Mesh)source.Duplicate();
        for (int s = 0; s < surfaceCount; s++)
        {
            string? matName = copy.SurfaceGetMaterial(s)?.ResourceName;
            if (matName is null)
            {
                continue;
            }

            if (matName.StartsWith("CamoNetting", StringComparison.OrdinalIgnoreCase))
            {
                _camoNetMaterial ??= new ShaderMaterial
                {
                    Shader = GD.Load<Shader>("res://assets/shaders/airfield_camo_net.gdshader"),
                };
                copy.SurfaceSetMaterial(s, _camoNetMaterial);
            }
            else if (matName.StartsWith("PenSandbag", StringComparison.OrdinalIgnoreCase))
            {
                _sandbagMaterial ??= new ShaderMaterial
                {
                    Shader = GD.Load<Shader>("res://assets/shaders/airfield_sandbag.gdshader"),
                };
                copy.SurfaceSetMaterial(s, _sandbagMaterial);
            }
            else if (matName.StartsWith("PenSod", StringComparison.OrdinalIgnoreCase))
            {
                if (_sodMaterial is null)
                {
                    _sodMaterial = new ShaderMaterial
                    {
                        Shader = GD.Load<Shader>("res://assets/shaders/airfield_earth.gdshader"),
                    };
                    _sodMaterial.SetShaderParameter("sod_coverage", 0.92f);
                }

                copy.SurfaceSetMaterial(s, _sodMaterial);
            }
            else if (matName.StartsWith("PenEarth", StringComparison.OrdinalIgnoreCase))
            {
                if (_earthMaterial is null)
                {
                    _earthMaterial = new ShaderMaterial
                    {
                        Shader = GD.Load<Shader>("res://assets/shaders/airfield_earth.gdshader"),
                    };
                    _earthMaterial.SetShaderParameter("sod_coverage", 0.42f);
                }

                copy.SurfaceSetMaterial(s, _earthMaterial);
            }
            else if (matName.StartsWith("NissenIron", StringComparison.OrdinalIgnoreCase))
            {
                if (_nissenCorrugatedMaterial is null)
                {
                    _nissenCorrugatedMaterial = new ShaderMaterial
                    {
                        Shader = GD.Load<Shader>("res://assets/shaders/airfield_corrugated.gdshader"),
                    };
                    _nissenCorrugatedMaterial.SetShaderParameter("base_tint", new Color(0.115f, 0.130f, 0.102f));
                    _nissenCorrugatedMaterial.SetShaderParameter("base_roughness", 0.72f);
                    _nissenCorrugatedMaterial.SetShaderParameter("base_metallic", 0.30f);
                    _nissenCorrugatedMaterial.SetShaderParameter("rib_pitch_m", 0.13f);
                    _nissenCorrugatedMaterial.SetShaderParameter("arch_mode", 1.0f);
                }

                copy.SurfaceSetMaterial(s, _nissenCorrugatedMaterial);
            }
            else if (matName.StartsWith("BlisterSteel", StringComparison.OrdinalIgnoreCase))
            {
                if (_blisterCorrugatedMaterial is null)
                {
                    _blisterCorrugatedMaterial = new ShaderMaterial
                    {
                        Shader = GD.Load<Shader>("res://assets/shaders/airfield_corrugated.gdshader"),
                    };
                    _blisterCorrugatedMaterial.SetShaderParameter("base_tint", new Color(0.102f, 0.125f, 0.090f));
                    _blisterCorrugatedMaterial.SetShaderParameter("base_roughness", 0.72f);
                    _blisterCorrugatedMaterial.SetShaderParameter("base_metallic", 0.28f);
                    _blisterCorrugatedMaterial.SetShaderParameter("rib_pitch_m", 0.16f);
                    _blisterCorrugatedMaterial.SetShaderParameter("arch_mode", 1.0f);
                }

                copy.SurfaceSetMaterial(s, _blisterCorrugatedMaterial);
            }
            else if (matName.StartsWith("T2Cladding", StringComparison.OrdinalIgnoreCase))
            {
                if (_t2CorrugatedMaterial is null)
                {
                    _t2CorrugatedMaterial = new ShaderMaterial
                    {
                        Shader = GD.Load<Shader>("res://assets/shaders/airfield_corrugated.gdshader"),
                    };
                    _t2CorrugatedMaterial.SetShaderParameter("base_tint", new Color(0.102f, 0.118f, 0.102f));
                    _t2CorrugatedMaterial.SetShaderParameter("base_roughness", 0.76f);
                    _t2CorrugatedMaterial.SetShaderParameter("base_metallic", 0.26f);
                    _t2CorrugatedMaterial.SetShaderParameter("rib_pitch_m", 0.18f);
                    _t2CorrugatedMaterial.SetShaderParameter("arch_mode", 0.0f);
                }

                copy.SurfaceSetMaterial(s, _t2CorrugatedMaterial);
            }
            else if (matName.StartsWith("TowerGlass", StringComparison.OrdinalIgnoreCase))
            {
                _towerGlassNightMaterial ??= CreateNightWindowMaterial(
                    copy.SurfaceGetMaterial(s), new Color(1.0f, 0.72f, 0.34f));
                copy.SurfaceSetMaterial(s, _towerGlassNightMaterial);
            }
            else if (matName.StartsWith("CaravanGlass", StringComparison.OrdinalIgnoreCase))
            {
                _caravanGlassNightMaterial ??= CreateNightWindowMaterial(
                    copy.SurfaceGetMaterial(s), new Color(1.0f, 0.70f, 0.32f));
                copy.SurfaceSetMaterial(s, _caravanGlassNightMaterial);
            }
            else if (matName.StartsWith("LwCtrlGlass", StringComparison.OrdinalIgnoreCase))
            {
                _lwCtrlGlassNightMaterial ??= CreateNightWindowMaterial(
                    copy.SurfaceGetMaterial(s), new Color(1.0f, 0.72f, 0.34f));
                copy.SurfaceSetMaterial(s, _lwCtrlGlassNightMaterial);
            }
            else if (matName.StartsWith("HutGlass", StringComparison.OrdinalIgnoreCase))
            {
                _hutGlassNightMaterial ??= CreateNightWindowMaterial(
                    copy.SurfaceGetMaterial(s), new Color(1.0f, 0.64f, 0.24f));
                copy.SurfaceSetMaterial(s, _hutGlassNightMaterial);
            }
        }

        return copy;
    }

    private static StandardMaterial3D CreateNightWindowMaterial(Material? source, Color emissionTint)
    {
        StandardMaterial3D mat = source is StandardMaterial3D src
            ? (StandardMaterial3D)src.Duplicate()
            : new StandardMaterial3D
            {
                AlbedoColor = new Color(0.14f, 0.18f, 0.20f, 1.0f),
                Roughness = 0.22f,
                Metallic = 0.10f,
            };
        mat.EmissionEnabled = true;
        mat.Emission = emissionTint;
        mat.EmissionEnergyMultiplier = 0.0f;
        return mat;
    }

    private static bool IsCustomShaderSurface(string? matName)
    {
        if (string.IsNullOrEmpty(matName))
        {
            return false;
        }

        return matName.StartsWith("CamoNetting", StringComparison.OrdinalIgnoreCase)
            || matName.StartsWith("PenSandbag", StringComparison.OrdinalIgnoreCase)
            || matName.StartsWith("PenSod", StringComparison.OrdinalIgnoreCase)
            || matName.StartsWith("PenEarth", StringComparison.OrdinalIgnoreCase)
            || matName.StartsWith("NissenIron", StringComparison.OrdinalIgnoreCase)
            || matName.StartsWith("BlisterSteel", StringComparison.OrdinalIgnoreCase)
            || matName.StartsWith("T2Cladding", StringComparison.OrdinalIgnoreCase)
            || matName.StartsWith("TowerGlass", StringComparison.OrdinalIgnoreCase)
            || matName.StartsWith("CaravanGlass", StringComparison.OrdinalIgnoreCase)
            || matName.StartsWith("LwCtrlGlass", StringComparison.OrdinalIgnoreCase)
            || matName.StartsWith("HutGlass", StringComparison.OrdinalIgnoreCase);
    }

    private static Mesh? FindFirstMesh(Node node)
    {
        if (node is MeshInstance3D mi && mi.Mesh is not null)
        {
            return mi.Mesh;
        }

        foreach (Node child in node.GetChildren())
        {
            Mesh? result = FindFirstMesh(child);
            if (result is not null)
            {
                return result;
            }
        }

        return null;
    }

    private int AddContactShadows(AirfieldPlacement placement, AirfieldModelSpec spec, Transform3D xform)
    {
        if (spec.WallOnlyContactShadow)
        {
            // Project a compacted Normandy gravel/earth dispersal hardstanding decal onto the
            // terrain layer beneath the pen interior and entrance taxi-out fan (masks 25 m
            // terrain facet shading without ever projecting onto aircraft tyres or sandbags).
            AddDispersalPadDecal($"Dispersal_{placement.Tag}", xform);

            // For U-shaped blast pens, project soft contact AO under the three earthen embankments
            // while leaving the interior aircraft parking bay clean for real wheel contact shadows.
            AddShadowDecal(
                $"Shadow_{placement.Tag}_Back",
                xform * new Transform3D(Basis.Identity, new Vector3(0.0f, 0.0f, 7.6f)),
                22.4f, 4.4f, spec.ContactShadowOpacity, TerrainWorld.TerrainDecalLayer);
            AddShadowDecal(
                $"Shadow_{placement.Tag}_Left",
                xform * new Transform3D(Basis.Identity, new Vector3(-9.15f, 0.0f, -0.45f)),
                4.2f, 17.6f, spec.ContactShadowOpacity, TerrainWorld.TerrainDecalLayer);
            AddShadowDecal(
                $"Shadow_{placement.Tag}_Right",
                xform * new Transform3D(Basis.Identity, new Vector3(9.15f, 0.0f, -0.45f)),
                4.2f, 17.6f, spec.ContactShadowOpacity, TerrainWorld.TerrainDecalLayer);
            return 4;
        }

        float w = (float)(spec.HalfWidthMeters * 2.28);
        float l = (float)(spec.HalfLengthMeters * 2.28);
        AddShadowDecal($"Shadow_{placement.Tag}", xform, w, l, spec.ContactShadowOpacity);
        return 1;
    }

    private void AddDispersalPadDecal(string name, Transform3D penTransform)
    {
        // Local pen coords: +Z is back wall (+9.4 m), -Z is open mouth (-7.75 m) and entrance fan (-17.5 m).
        // Centre pad at z = -3.2 m, covering 25.5 m wide x 28.5 m long with feathered organic edges.
        AddChild(new Decal
        {
            Name = name,
            Transform = penTransform * new Transform3D(Basis.Identity, new Vector3(0.0f, -0.10f, -3.2f)),
            Size = new Vector3(25.5f, 1.80f, 28.5f),
            TextureAlbedo = _dispersalAlbedo,
            TextureNormal = _dispersalNormal,
            TextureOrm = _dispersalOrm,
            AlbedoMix = 1.0f,
            NormalFade = 0.78f,
            UpperFade = 0.20f,
            LowerFade = 0.20f,
            CullMask = TerrainWorld.TerrainDecalLayer,
            DistanceFadeEnabled = true,
            DistanceFadeBegin = 420.0f,
            DistanceFadeLength = 140.0f,
        });
    }

    private void AddShadowDecal(
        string name, Transform3D transform, float widthM, float lengthM, float opacity, uint cullMask = 0xFFFFFu)
    {
        AddChild(new Decal
        {
            Name = name,
            Transform = transform * new Transform3D(Basis.Identity, new Vector3(0.0f, -0.08f, 0.0f)),
            Size = new Vector3(widthM, 0.48f, lengthM),
            TextureAlbedo = _shadowAlbedo,
            TextureOrm = _shadowOrm,
            AlbedoMix = 1.0f,
            NormalFade = 0.88f,
            UpperFade = 0.35f,
            LowerFade = 0.25f,
            CullMask = cullMask,
            DistanceFadeEnabled = true,
            DistanceFadeBegin = 280.0f,
            DistanceFadeLength = 90.0f,
            Modulate = new Color(1.0f, 1.0f, 1.0f, opacity),
        });
    }

    private static void EnsureShadowTextures()
    {
        if (_shadowAlbedo is not null && _shadowOrm is not null)
        {
            return;
        }

        Image albedoImg = Image.CreateEmpty(ShadowTexSize, ShadowTexSize, false, Image.Format.Rgba8);
        Image ormImg = Image.CreateEmpty(ShadowTexSize, ShadowTexSize, false, Image.Format.Rgba8);
        float invHalf = 2.0f / ShadowTexSize;
        for (int y = 0; y < ShadowTexSize; y++)
        {
            float ny = MathF.Abs((y + 0.5f) * invHalf - 1.0f);
            for (int x = 0; x < ShadowTexSize; x++)
            {
                float nx = MathF.Abs((x + 0.5f) * invHalf - 1.0f);
                // Soft rounded-rectangle signed distance for grounded building/vehicle contact AO.
                float qx = MathF.Max(nx - 0.64f, 0.0f);
                float qy = MathF.Max(ny - 0.64f, 0.0f);
                float d = MathF.Sqrt(qx * qx + qy * qy) / 0.36f;
                float t = Math.Clamp(d, 0.0f, 1.0f);
                float smooth = 1.0f - t * t * (3.0f - 2.0f * t);
                float alpha = smooth * smooth;
                albedoImg.SetPixel(x, y, new Color(0.012f, 0.014f, 0.012f, alpha));
                ormImg.SetPixel(x, y, new Color(0.08f, 1.0f, 0.0f, alpha));
            }
        }

        albedoImg.GenerateMipmaps();
        ormImg.GenerateMipmaps();
        _shadowAlbedo = ImageTexture.CreateFromImage(albedoImg);
        _shadowOrm = ImageTexture.CreateFromImage(ormImg);
    }

    private static void EnsureDispersalPadTextures()
    {
        if (_dispersalAlbedo is not null && _dispersalNormal is not null && _dispersalOrm is not null)
        {
            return;
        }

        const int n = DispersalTexSize;
        const float padW = 25.5f;
        const float padL = 28.5f;
        const float zCenter = -3.2f;

        Image albedoImg = Image.CreateEmpty(n, n, false, Image.Format.Rgba8);
        Image normalImg = Image.CreateEmpty(n, n, false, Image.Format.Rgb8);
        Image ormImg = Image.CreateEmpty(n, n, false, Image.Format.Rgba8);
        var heightField = new float[n * n];

        static float Hash(int ix, int iy, int seed)
        {
            uint h = (uint)(ix * 374761393 + iy * 668265263 + seed * 1442695041);
            h = (h ^ (h >> 13)) * 1274126177u;
            return ((h ^ (h >> 16)) & 0x00FFFFFFu) / 16777216.0f;
        }

        static float ValueNoise(float x, float y, int seed)
        {
            int ix = (int)MathF.Floor(x);
            int iy = (int)MathF.Floor(y);
            float fx = x - ix;
            float fy = y - iy;
            float ux = fx * fx * (3.0f - 2.0f * fx);
            float uy = fy * fy * (3.0f - 2.0f * fy);
            float a = Hash(ix, iy, seed);
            float b = Hash(ix + 1, iy, seed);
            float c = Hash(ix, iy + 1, seed);
            float d = Hash(ix + 1, iy + 1, seed);
            return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
        }

        static float Fbm(float x, float y, int seed)
        {
            return 0.54f * ValueNoise(x, y, seed)
                + 0.30f * ValueNoise(x * 2.07f + 7.3f, y * 2.07f + 3.1f, seed + 19)
                + 0.16f * ValueNoise(x * 4.19f + 13.7f, y * 4.19f + 11.9f, seed + 47);
        }

        static float SmoothStep(float e0, float e1, float v)
        {
            float t = Math.Clamp((v - e0) / (e1 - e0), 0.0f, 1.0f);
            return t * t * (3.0f - 2.0f * t);
        }

        for (int py = 0; py < n; py++)
        {
            float v = (py + 0.5f) / n;
            float z = zCenter + (v - 0.5f) * padL; // +Z = rear wall, -Z = entrance fan
            for (int px = 0; px < n; px++)
            {
                float u = (px + 0.5f) / n;
                float x = (u - 0.5f) * padW;

                float macro = Fbm(x * 0.22f + 10.0f, z * 0.22f + 10.0f, 1);
                float mid = Fbm(x * 0.95f + 22.0f, z * 0.95f + 5.0f, 2);
                float fine = ValueNoise(x * 5.2f, z * 5.2f, 3);
                float pebble = Hash(px, py, 4);

                // Organic mask covering the interior bay (x in [-8.2..8.2], z in [-8.2..+7.0]),
                // extending cleanly under the wall toes, and flaring into a worn entrance apron.
                float edgeJitter = (macro - 0.5f) * 2.4f + (mid - 0.5f) * 1.1f;
                // Bay body + wall apron: [-10.2..+10.2] x [-8.4..+9.2]
                float qxBay = MathF.Max(MathF.Abs(x) - 8.6f, 0.0f);
                float qzBay = MathF.Max(MathF.Abs(z - 0.2f) - 7.6f, 0.0f);
                float dBay = MathF.Sqrt(qxBay * qxBay + qzBay * qzBay) + edgeJitter * 0.55f;
                float mBay = 1.0f - SmoothStep(0.3f, 3.4f, dBay);

                // Entrance taxi-out fan in front of pen mouth (z in [-15.8..-7.0], narrower near mouth, flaring out)
                float fanWidth = 5.4f + SmoothStep(-7.5f, -15.0f, z) * 2.8f;
                float qxFan = MathF.Max(MathF.Abs(x) - fanWidth, 0.0f);
                float qzFan = MathF.Max(MathF.Abs(z + 11.0f) - 3.6f, 0.0f);
                float dFan = MathF.Sqrt(qxFan * qxFan + qzFan * qzFan) + edgeJitter * 0.65f;
                float mFan = 1.0f - SmoothStep(0.2f, 3.3f, dFan);

                float alpha = MathF.Max(mBay, mFan * 0.92f);
                // Keep bay interior fully opaque (1.0) so 25 m terrain facet shading is 100% replaced.
                if (MathF.Abs(x) < 7.8f && z > -8.2f && z < 6.6f)
                {
                    alpha = 1.0f;
                }

                // Twin Spitfire main-gear tracks (track ~1.73 m -> x = +-0.90 m) + centre tailwheel rut
                // plus subtle service-vehicle loop entering the mouth.
                float inTrackZ = SmoothStep(3.8f, 1.5f, z) * (1.0f - SmoothStep(-14.5f, -16.8f, z));
                float drift = MathF.Sin((z + 2.0f) * 0.12f) * 0.25f;
                float mainL = MathF.Exp(-MathF.Pow((x + 0.95f - drift) / 0.42f, 2.0f));
                float mainR = MathF.Exp(-MathF.Pow((x - 0.95f - drift) / 0.42f, 2.0f));
                float tailC = MathF.Exp(-MathF.Pow((x - drift * 0.7f) / 0.30f, 2.0f)) * 0.55f;
                float tracks = Math.Clamp((mainL + mainR + tailC) * inTrackZ * (0.65f + 0.35f * mid), 0.0f, 1.0f);

                // Subtle Merlin engine oil / exhaust / run-up dark stain near parked nose (x=0, z=-1.8).
                float oilDist = MathF.Sqrt(MathF.Pow(x / 1.9f, 2.0f) + MathF.Pow((z + 1.8f) / 2.6f, 2.0f));
                float oil = (1.0f - SmoothStep(0.25f, 1.15f, oilDist)) * SmoothStep(0.32f, 0.78f, mid);

                // Compacted Normandy limestone gravel & dusty earth palette (sRGB -> Godot Color).
                float gravelMix = SmoothStep(0.28f, 0.74f, macro * 0.55f + mid * 0.45f);
                // Warm dusty earth base + pale crushed Normandy chalk-limestone gravel patches
                float r = 0.34f + 0.11f * gravelMix;
                float g = 0.30f + 0.10f * gravelMix;
                float b = 0.23f + 0.08f * gravelMix;

                // Subtle aggregate pebble speckle + broad weathering
                float grain = (fine - 0.5f) * 0.055f + (pebble - 0.5f) * 0.075f + (macro - 0.5f) * 0.06f;
                r += grain;
                g += grain * 0.95f;
                b += grain * 0.85f;

                // Darken compacted damp earth inside tyre ruts
                r = r * (1.0f - tracks * 0.24f) + 0.22f * tracks * 0.24f;
                g = g * (1.0f - tracks * 0.26f) + 0.18f * tracks * 0.26f;
                b = b * (1.0f - tracks * 0.28f) + 0.13f * tracks * 0.28f;

                // Darken Merlin oil/run-up patch
                r *= 1.0f - oil * 0.48f;
                g *= 1.0f - oil * 0.50f;
                b *= 1.0f - oil * 0.52f;

                // Sparse grass/moss encroachment right along outer feathered fringe & wall corners
                float wallProx = SmoothStep(5.8f, 7.7f, MathF.Max(MathF.Abs(x), z + 1.2f));
                float vergeGrass = Math.Clamp((1.0f - alpha) * 0.7f + wallProx * SmoothStep(0.50f, 0.82f, mid) * 0.45f, 0.0f, 0.65f);
                r = r * (1.0f - vergeGrass) + 0.22f * vergeGrass;
                g = g * (1.0f - vergeGrass) + 0.27f * vergeGrass;
                b = b * (1.0f - vergeGrass) + 0.15f * vergeGrass;

                albedoImg.SetPixel(px, py, new Color(
                    Math.Clamp(r, 0.04f, 0.85f),
                    Math.Clamp(g, 0.04f, 0.85f),
                    Math.Clamp(b, 0.04f, 0.85f),
                    Math.Clamp(alpha, 0.0f, 1.0f)));

                float rough = Math.Clamp(0.94f - oil * 0.24f - tracks * 0.05f + (pebble - 0.5f) * 0.05f, 0.62f, 0.98f);
                float ao = Math.Clamp(1.0f - tracks * 0.16f - oil * 0.18f - (0.5f - pebble) * 0.06f, 0.55f, 1.0f);
                ormImg.SetPixel(px, py, new Color(ao, rough, 0.0f, Math.Clamp(alpha, 0.0f, 1.0f)));

                // Fine compacted gravel & gentle tyre-rut micro-height (rolled, not lumpy)
                heightField[py * n + px] = (mid - 0.5f) * 0.09f + (fine - 0.5f) * 0.14f
                    + (pebble - 0.5f) * 0.20f - tracks * 0.24f;
            }
        }

        // Convert heightfield to tangent-space normal map (neutral up = (0.5, 0.5, 1.0)).
        for (int py = 0; py < n; py++)
        {
            int ym = Math.Max(0, py - 1);
            int yp = Math.Min(n - 1, py + 1);
            for (int px = 0; px < n; px++)
            {
                int xm = Math.Max(0, px - 1);
                int xp = Math.Min(n - 1, px + 1);
                float dx = (heightField[py * n + xp] - heightField[py * n + xm]) * 0.55f;
                float dy = (heightField[yp * n + px] - heightField[ym * n + px]) * 0.55f;
                Vector3 nm = new Vector3(-dx, -dy, 1.0f).Normalized();
                normalImg.SetPixel(px, py, new Color(
                    nm.X * 0.5f + 0.5f,
                    nm.Y * 0.5f + 0.5f,
                    nm.Z * 0.5f + 0.5f));
            }
        }

        albedoImg.GenerateMipmaps();
        normalImg.GenerateMipmaps();
        ormImg.GenerateMipmaps();
        _dispersalAlbedo = ImageTexture.CreateFromImage(albedoImg);
        _dispersalNormal = ImageTexture.CreateFromImage(normalImg);
        _dispersalOrm = ImageTexture.CreateFromImage(ormImg);
    }

    private void AddAnimatedWindsock(
        AirfieldPlacement placement,
        Transform3D mastTransform,
        double worldYawDeg,
        float visibilityRangeEnd)
    {
        EnsureWindsockConeMesh();
        _windsockMaterial ??= new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/airfield_windsock.gdshader"),
        };

        Vector3 pivotOrigin = mastTransform.Origin + new Vector3(0.0f, (float)AirfieldWindsockModel.MastHeightMeters, 0.0f);
        float defaultYawRad = Mathf.DegToRad((float)worldYawDeg);
        var pivot = new Node3D
        {
            Name = $"Airfield_{placement.Tag}_Swivel",
            Transform = new Transform3D(Basis.Identity, pivotOrigin),
        };
        pivot.AddChild(new MeshInstance3D
        {
            Name = "SockCone",
            Mesh = _windsockConeMesh,
            MaterialOverride = _windsockMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            VisibilityRangeEnd = visibilityRangeEnd,
        });
        AddChild(pivot);
        _windsockSwivels.Add(new WindsockSwivel(pivot, pivotOrigin, defaultYawRad));
    }

    private static void EnsureWindsockConeMesh()
    {
        if (_windsockConeMesh is not null)
        {
            return;
        }

        // Straight tapered cone along +X from mouth hoop (x = 0.36 m, r = 0.40 m) to open tail
        // (x = 2.96 m, r = 0.14 m), plus rigid steel swivel arm & hoop (COLOR.r = 1.0).
        const float mouthX = 0.36f;
        const float sockLen = 2.60f;
        const float rMouth = 0.40f;
        const float rTail = 0.14f;
        const int rings = 14;
        const int sides = 12;

        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        // 1. Rigid steel swivel arm from mast (x = 0) to mouth hoop (x = 0.36) + mouth ring
        var metalCol = new Color(1.0f, 0.0f, 0.0f, 1.0f);
        AddTubeSegment(tool, Vector3.Zero, new Vector3(mouthX, 0.0f, 0.0f), 0.022f, 6, metalCol);
        for (int i = 0; i < sides; i++)
        {
            float a0 = MathF.Tau * i / sides;
            float a1 = MathF.Tau * (i + 1) / sides;
            var p0 = new Vector3(mouthX, rMouth * MathF.Sin(a0), rMouth * MathF.Cos(a0));
            var p1 = new Vector3(mouthX, rMouth * MathF.Sin(a1), rMouth * MathF.Cos(a1));
            AddTubeSegment(tool, p0, p1, 0.014f, 4, metalCol);
        }
        // Two angled mouth-ring support struts from swivel collar (x = 0.06) to top/bottom of hoop
        AddTubeSegment(tool, new Vector3(0.06f, 0.0f, 0.0f), new Vector3(mouthX, rMouth, 0.0f), 0.012f, 4, metalCol);
        AddTubeSegment(tool, new Vector3(0.06f, 0.0f, 0.0f), new Vector3(mouthX, -rMouth, 0.0f), 0.012f, 4, metalCol);

        // 2. Tapered fabric cone (14 longitudinal segments x 12 radial sides, smooth normals, UV.x = s)
        var fabricCol = new Color(0.0f, 0.0f, 0.0f, 1.0f);
        for (int r = 0; r < rings; r++)
        {
            float s0 = (float)r / rings;
            float s1 = (float)(r + 1) / rings;
            float x0 = mouthX + sockLen * s0;
            float x1 = mouthX + sockLen * s1;
            float rad0 = rMouth + (rTail - rMouth) * s0;
            float rad1 = rMouth + (rTail - rMouth) * s1;

            for (int i = 0; i < sides; i++)
            {
                float v0 = (float)i / sides;
                float v1 = (float)(i + 1) / sides;
                float a0 = MathF.Tau * v0;
                float a1 = MathF.Tau * v1;
                float c0 = MathF.Cos(a0), sn0 = MathF.Sin(a0);
                float c1 = MathF.Cos(a1), sn1 = MathF.Sin(a1);

                var n0 = new Vector3(0.10f, sn0, c0).Normalized();
                var n1 = new Vector3(0.10f, sn1, c1).Normalized();
                var p00 = new Vector3(x0, rad0 * sn0, rad0 * c0);
                var p10 = new Vector3(x1, rad1 * sn0, rad1 * c0);
                var p11 = new Vector3(x1, rad1 * sn1, rad1 * c1);
                var p01 = new Vector3(x0, rad0 * sn1, rad0 * c1);

                EmitSockVertex(tool, p00, n0, new Vector2(s0, v0), fabricCol);
                EmitSockVertex(tool, p10, n0, new Vector2(s1, v0), fabricCol);
                EmitSockVertex(tool, p11, n1, new Vector2(s1, v1), fabricCol);

                EmitSockVertex(tool, p00, n0, new Vector2(s0, v0), fabricCol);
                EmitSockVertex(tool, p11, n1, new Vector2(s1, v1), fabricCol);
                EmitSockVertex(tool, p01, n1, new Vector2(s0, v1), fabricCol);
            }
        }

        _windsockConeMesh = tool.Commit();
    }

    private static void EmitSockVertex(SurfaceTool tool, Vector3 pos, Vector3 normal, Vector2 uv, Color color)
    {
        tool.SetNormal(normal);
        tool.SetUV(uv);
        tool.SetColor(color);
        tool.AddVertex(pos);
    }

    private static void AddTubeSegment(
        SurfaceTool tool, Vector3 a, Vector3 b, float radius, int sides, Color color)
    {
        Vector3 diff = b - a;
        if (diff.LengthSquared() < 1e-8f)
        {
            return;
        }

        Vector3 axis = diff.Normalized();
        Vector3 u = MathF.Abs(axis.Y) < 0.9f
            ? axis.Cross(Vector3.Up).Normalized()
            : axis.Cross(Vector3.Right).Normalized();
        Vector3 v = axis.Cross(u).Normalized();

        for (int i = 0; i < sides; i++)
        {
            float a0 = MathF.Tau * i / sides;
            float a1 = MathF.Tau * (i + 1) / sides;
            Vector3 d0 = u * MathF.Cos(a0) + v * MathF.Sin(a0);
            Vector3 d1 = u * MathF.Cos(a1) + v * MathF.Sin(a1);
            Vector3 p00 = a + d0 * radius;
            Vector3 p01 = a + d1 * radius;
            Vector3 p10 = b + d0 * radius;
            Vector3 p11 = b + d1 * radius;
            EmitSockVertex(tool, p00, d0, Vector2.Zero, color);
            EmitSockVertex(tool, p10, d0, Vector2.Zero, color);
            EmitSockVertex(tool, p11, d1, Vector2.Zero, color);
            EmitSockVertex(tool, p00, d0, Vector2.Zero, color);
            EmitSockVertex(tool, p11, d1, Vector2.Zero, color);
            EmitSockVertex(tool, p01, d1, Vector2.Zero, color);
        }
    }

    private void AddMesh(SurfaceTool tool, string name, Material material)
    {
        tool.GenerateNormals();
        ArrayMesh mesh = tool.Commit();
        if (mesh.GetSurfaceCount() == 0)
        {
            return;
        }

        AddChild(new MeshInstance3D
        {
            Name = name,
            Mesh = mesh,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
        });
    }
}
