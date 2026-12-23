using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

public sealed partial class TerrainWorld : Node3D
{
    private (ShaderMaterial Rock, ShaderMaterial Lowland) CreateMaterials(ITerrainSource map, string directory)
    {
        var rockShader = GD.Load<Shader>(EnableRockShader
            ? "res://assets/shaders/terrain.gdshader"
            : "res://assets/shaders/terrain_lowland.gdshader");
        var lowlandShader = GD.Load<Shader>("res://assets/shaders/terrain_lowland.gdshader");
        var rockMaterial = new ShaderMaterial { Shader = rockShader };
        var lowlandMaterial = new ShaderMaterial { Shader = lowlandShader };
        WorldDrawOrder.Set(rockMaterial, WorldDrawOrder.Terrain);
        WorldDrawOrder.Set(lowlandMaterial, WorldDrawOrder.Terrain);
        void SetBoth(StringName name, Variant value)
        {
            rockMaterial.SetShaderParameter(name, value);
            lowlandMaterial.SetShaderParameter(name, value);
        }

        SetBoth("lod_debug", _lodDebug);

        Texture2D? ortho = GeographicTerrain is null ? LoadTexture($"{directory}/{map.Meta.OrthoFile}") : null;
        Texture2D? landcover = GeographicTerrain is null ? LoadTexture($"{directory}/{map.Meta.LandcoverFile}") : null;
        SetBoth("geo_photo", GeographicTerrain is not null);
        _orthoTexture = ortho;
        if (ortho is not null)
        {
            SetBoth("ortho_tex", ortho);
        }

        if (landcover is not null)
        {
            SetBoth("landcover_tex", landcover);
        }

        // Far forest canopy (spec 0017): the forest bundle writes a mask over the
        // same map rect as the landcover. Absent bundle = canopy stays disabled.
        // Under --globe, an optional east canopy page extends coverage beyond +2,000 km
        // without changing the flat bundle or flat VRAM budget (absent = off).
        string canopyPath = $"{directory}/forests/canopy.png.bin";
        Texture2D? canopy = EnableForestCanopy && FileAccess.FileExists(canopyPath)
            ? LoadTexture(canopyPath) : null;
        if (canopy is not null)
        {
            SetBoth("canopy_tex", canopy);
            SetBoth("canopy_enabled", 1.0f);
            SetBoth("canopy_height_m", 22.0f);
            GD.Print($"Terrain: forest canopy loaded from {directory}/forests");

            string manifestPath = $"{directory}/forests/manifest.json";
            if (Globe is not null && FileAccess.FileExists(manifestPath))
            {
                ForestCanopyManifest canopyManifest = ForestCanopyManifest.Parse(
                    FileAccess.GetFileAsString(manifestPath));
                if (canopyManifest.ShouldLoadEast(isGlobe: true)
                    && canopyManifest.CanopyEastRect is { } eastRect)
                {
                    Texture2D? canopyEast = LoadTexture(
                        $"{directory}/forests/{canopyManifest.CanopyEastFile}");
                    if (canopyEast is not null)
                    {
                        _canopyEastRect = eastRect;
                        SetBoth("canopy_east_tex", canopyEast);
                        SetBoth("canopy_east_enabled", 1.0f);
                        ApplyCanopyEastRect(rockMaterial);
                        ApplyCanopyEastRect(lowlandMaterial);
                        GD.Print($"Terrain: east forest canopy loaded from {directory}/forests/{canopyManifest.CanopyEastFile}");
                    }
                }
            }
        }

        Vector4 rect = MapRect();
        SetBoth("map_rect", rect);
        ApplyRockOriginWrap(rockMaterial);
        ApplyRockTextures(rockMaterial);
        ApplyGroundDetailOriginWrap(rockMaterial);
        ApplyGroundDetailOriginWrap(lowlandMaterial);
        if (EnableGroundDetail)
        {
            ApplyGroundDetailTextures(rockMaterial);
            ApplyGroundDetailTextures(lowlandMaterial);
        }
        ApplyWaterMask(rockMaterial);
        ApplyWaterMask(lowlandMaterial);
        GroundMaskCache.Bind(rockMaterial, lowlandMaterial, EnableGroundMask);
        BakedLodCache.Bind(rockMaterial, lowlandMaterial, EnableGroundMask);
        return (rockMaterial, lowlandMaterial);
    }

    private static (Texture2DArray? Albedo, Texture2DArray? Normal) GetOrLoadGroundDetailArrays()
    {
        if (DisplayServer.GetName() == "headless")
            return (null, null);
        if (_groundDetailLoadAttempted)
            return (_cachedGroundDetailAlbedo, _cachedGroundDetailNormal);
        _groundDetailLoadAttempted = true;

        var albedoLayers = new Godot.Collections.Array<Image>();
        var normalLayers = new Godot.Collections.Array<Image>();
        var ownedImages = new List<Image>(GroundDetailSliceNames.Length * 2);
        try
        {
            foreach (string sliceName in GroundDetailSliceNames)
            {
                string albedoPath = $"res://assets/terrain/detail/ground_detail_{sliceName}.png";
                string normalPath = $"res://assets/terrain/detail/ground_detail_{sliceName}_normal.png";
                Texture2D? albTex = GD.Load<Texture2D>(albedoPath);
                Texture2D? nrmTex = GD.Load<Texture2D>(normalPath);
                if (albTex is null || nrmTex is null)
                {
                    GD.PushWarning($"Terrain: ground detail texture missing ({albedoPath} / {normalPath}); falling back to legacy noise.");
                    return (null, null);
                }

                Image? albImg = albTex.GetImage();
                Image? nrmImg = nrmTex.GetImage();
                if (albImg is null || nrmImg is null)
                {
                    GD.PushWarning($"Terrain: failed to read image data for ground detail slice '{sliceName}'.");
                    return (null, null);
                }
                ownedImages.Add(albImg);
                ownedImages.Add(nrmImg);

                if (albImg.IsCompressed())
                    albImg.Decompress();
                if (albImg.GetFormat() != Image.Format.Rgba8)
                    albImg.Convert(Image.Format.Rgba8);
                if (!albImg.HasMipmaps())
                    albImg.GenerateMipmaps();

                if (nrmImg.IsCompressed())
                    nrmImg.Decompress();
                if (nrmImg.GetFormat() != Image.Format.Rgba8)
                    nrmImg.Convert(Image.Format.Rgba8);
                if (!nrmImg.HasMipmaps())
                    nrmImg.GenerateMipmaps();

                albedoLayers.Add(albImg);
                normalLayers.Add(nrmImg);
            }

            var albedoArr = new Texture2DArray();
            Error albErr = albedoArr.CreateFromImages(albedoLayers);
            if (albErr != Error.Ok)
            {
                GD.PushWarning($"Terrain: failed to create ground detail albedo Texture2DArray ({albErr}).");
                albedoArr.Dispose();
                return (null, null);
            }

            var normalArr = new Texture2DArray();
            Error nrmErr = normalArr.CreateFromImages(normalLayers);
            if (nrmErr != Error.Ok)
            {
                GD.PushWarning($"Terrain: failed to create ground detail normal Texture2DArray ({nrmErr}).");
                albedoArr.Dispose();
                normalArr.Dispose();
                return (null, null);
            }

            _cachedGroundDetailAlbedo = albedoArr;
            _cachedGroundDetailNormal = normalArr;
            GD.Print($"Terrain: loaded {GroundDetailSliceNames.Length}-biome ground micro-detail atlas (Texture2DArray)");
            return (_cachedGroundDetailAlbedo, _cachedGroundDetailNormal);
        }
        finally
        {
            foreach (Image img in ownedImages)
                img.Dispose();
        }
    }

    internal static void ApplyGroundDetailOverlay(ShaderMaterial material)
    {
        if (DisplayServer.GetName() != "headless")
        {
            ApplyGroundDetailTextures(material);
        }
    }

    private static void ApplyGroundDetailTextures(ShaderMaterial material)
    {
        (Texture2DArray? albedoArr, Texture2DArray? normalArr) = GetOrLoadGroundDetailArrays();
        if (albedoArr is null || normalArr is null)
            return;
        material.SetShaderParameter("ground_detail_albedo_arr", albedoArr);
        material.SetShaderParameter("ground_detail_normal_arr", normalArr);
        material.SetShaderParameter("ground_detail_enabled", 1.0f);
    }

    private void ApplyGroundDetailOriginWrap(ShaderMaterial material)
    {
        // Exact common period (10,240 m) for both the 32 m near octave (10240/32 = 320)
        // and the 36.87 deg (3-4-5) rotated 136.533 m mid octave (10240/(10240/75) = 75 -> (60,45) exact integer UV wrap),
        // keeping float32 ULP < 1 mm across every floating-origin rebase.
        const double period = 10240.0;
        double oe = _renderOrigin?.East ?? 0.0;
        double on = -(_renderOrigin?.North ?? 0.0);
        double we = oe - Math.Floor(oe / period) * period;
        double wn = on - Math.Floor(on / period) * period;
        material.SetShaderParameter("ground_detail_origin_wrap", new Vector2((float)we, (float)wn));
    }

    private const int MaxCoastalCliffSegments = 16;
    private readonly CoastalCliffCatalog.CliffSegment[] _cliffSegmentScratch = new CoastalCliffCatalog.CliffSegment[MaxCoastalCliffSegments];
    private readonly Vector4[] _cliffSegUniform = new Vector4[MaxCoastalCliffSegments];
    private readonly Vector4[] _cliffMetaUniform = new Vector4[MaxCoastalCliffSegments];
    private readonly Vector4[] _cliffDirUniform = new Vector4[MaxCoastalCliffSegments];
    private int _lastCliffCount = -1;
    private double _lastCliffFocusE = double.NaN;
    private double _lastCliffFocusN = double.NaN;
    private double _lastCliffOriginE = double.NaN;
    private double _lastCliffOriginN = double.NaN;

    private static CoastalCliffCatalog? LoadCoastalCliffCatalog()
    {
        const string path = "res://assets/terrain/cliffs/coastal_cliffs.json";
        if (!FileAccess.FileExists(path))
            return null;
        try
        {
            return CoastalCliffCatalog.FromJson(FileAccess.GetFileAsString(path));
        }
        catch (Exception error)
        {
            GD.PushWarning($"Terrain: failed to load {path}: {error.Message}");
            return null;
        }
    }

    private void ApplyCoastalCliffUniforms(bool force = false)
    {
        if (_material is null || _coastalCliffs is null)
            return;

        double oe = _renderOrigin?.East ?? 0.0;
        double on = _renderOrigin?.North ?? 0.0;
        double fe = _focus.X;
        double fn = -_focus.Z;
        if (!force
            && _lastCliffCount >= 0
            && oe == _lastCliffOriginE && on == _lastCliffOriginN
            && Math.Abs(fe - _lastCliffFocusE) < 4000.0
            && Math.Abs(fn - _lastCliffFocusN) < 4000.0)
        {
            return;
        }

        _lastCliffFocusE = fe;
        _lastCliffFocusN = fn;
        _lastCliffOriginE = oe;
        _lastCliffOriginN = on;

        int count = _coastalCliffs.SelectNearestSegments(fe, fn, 75_000.0, _cliffSegmentScratch);
        if (count == 0 && _lastCliffCount == 0)
            return;

        _lastCliffCount = count;
        for (int i = 0; i < count; i++)
        {
            ref readonly CoastalCliffCatalog.CliffSegment s = ref _cliffSegmentScratch[i];
            _cliffSegUniform[i] = new Vector4(
                (float)(s.AEast - oe), (float)-(s.ANorth - on),
                (float)(s.BEast - oe), (float)-(s.BNorth - on));
            _cliffMetaUniform[i] = new Vector4(s.HalfWidthMeters, s.MaxElevMeters, s.MinSlopeSin, s.FullSlopeSin);
            _cliffDirUniform[i] = new Vector4(s.SeaDirEast, -s.SeaDirNorth, s.MaterialId, 0.0f);
        }

        _material.SetShaderParameter("coastal_cliff_count", count);
        if (count > 0)
        {
            _material.SetShaderParameter("coastal_cliff_seg", _cliffSegUniform);
            _material.SetShaderParameter("coastal_cliff_meta", _cliffMetaUniform);
            _material.SetShaderParameter("coastal_cliff_dir", _cliffDirUniform);
        }
    }

    private static void ApplyRockTextures(ShaderMaterial material)
    {
        if (DisplayServer.GetName() == "headless")
            return;
        var cliffDetail = GD.Load<Texture2D>("res://assets/terrain/rock/rock_cliff_detail.png");
        var cliffNormal = GD.Load<Texture2D>("res://assets/terrain/rock/rock_cliff_normal.png");
        var screeDetail = GD.Load<Texture2D>("res://assets/terrain/rock/rock_scree_detail.png");
        var screeNormal = GD.Load<Texture2D>("res://assets/terrain/rock/rock_scree_normal.png");
        if (cliffDetail is not null && cliffNormal is not null && screeDetail is not null && screeNormal is not null)
        {
            material.SetShaderParameter("rock_cliff_detail_tex", cliffDetail);
            material.SetShaderParameter("rock_cliff_normal_tex", cliffNormal);
            material.SetShaderParameter("rock_scree_detail_tex", screeDetail);
            material.SetShaderParameter("rock_scree_normal_tex", screeNormal);
            material.SetShaderParameter("rock_textures_enabled", 1.0f);
        }

        var chalkDetail = GD.Load<Texture2D>("res://assets/terrain/cliffs/chalk_cliff_detail.png");
        var chalkNormal = GD.Load<Texture2D>("res://assets/terrain/cliffs/chalk_cliff_normal.png");
        if (chalkDetail is not null && chalkNormal is not null)
        {
            material.SetShaderParameter("chalk_cliff_detail_tex", chalkDetail);
            material.SetShaderParameter("chalk_cliff_normal_tex", chalkNormal);
            material.SetShaderParameter("coastal_cliff_textures_enabled", 1.0f);
        }
    }

    private void ApplyRockOriginWrap(ShaderMaterial material)
    {
        const double period = 4096.0;
        double oe = _renderOrigin?.East ?? 0.0;
        double on = -(_renderOrigin?.North ?? 0.0);
        double we = oe - Math.Floor(oe / period) * period;
        double wn = on - Math.Floor(on / period) * period;
        material.SetShaderParameter("rock_origin_wrap", new Vector2((float)we, (float)wn));
    }

    private static readonly StringName ParamWeatherWetness = new("weather_wetness");
    private static readonly StringName ParamWeatherPuddles = new("weather_puddles");
    private static readonly StringName ParamWeatherSnow = new("weather_snow");
    private static readonly StringName ParamWeatherFlowTime = new("weather_flow_time");
    private bool _terrainWeatherWasInactive = true;
    private float _lastTerrainWetness;
    private float _lastTerrainPuddles;
    private float _lastTerrainSnow;
    private float _lastTerrainFlowTime;

    public void SetSurfaceWeather(
        float wetness, float puddles, float snow, float flowTimeSec, bool force = false)
    {
        if (_material is null && _lowlandMaterial is null)
        {
            return;
        }

        bool anyActive = wetness > 0.001f || snow > 0.001f;
        if (!anyActive)
        {
            if (!force && _terrainWeatherWasInactive)
            {
                return;
            }

            _terrainWeatherWasInactive = true;
            _lastTerrainWetness = 0.0f;
            _lastTerrainPuddles = 0.0f;
            _lastTerrainSnow = 0.0f;
            _lastTerrainFlowTime = 0.0f;
            ApplyTerrainSurfaceWeather(0.0f, 0.0f, 0.0f, 0.0f);
            return;
        }

        if (!force
            && !_terrainWeatherWasInactive
            && MathF.Abs(wetness - _lastTerrainWetness) < 0.004f
            && MathF.Abs(puddles - _lastTerrainPuddles) < 0.004f
            && MathF.Abs(snow - _lastTerrainSnow) < 0.004f
            && MathF.Abs(flowTimeSec - _lastTerrainFlowTime) < 0.05f)
        {
            return;
        }

        _terrainWeatherWasInactive = false;
        _lastTerrainWetness = wetness;
        _lastTerrainPuddles = puddles;
        _lastTerrainSnow = snow;
        _lastTerrainFlowTime = flowTimeSec;
        ApplyTerrainSurfaceWeather(wetness, puddles, snow, flowTimeSec);
    }

    private void ApplyTerrainSurfaceWeather(float wetness, float puddles, float snow, float flowTimeSec)
    {
        if (_material is not null)
        {
            _material.SetShaderParameter(ParamWeatherWetness, wetness);
            _material.SetShaderParameter(ParamWeatherPuddles, puddles);
            _material.SetShaderParameter(ParamWeatherSnow, snow);
            _material.SetShaderParameter(ParamWeatherFlowTime, flowTimeSec);
        }

        if (_lowlandMaterial is not null)
        {
            _lowlandMaterial.SetShaderParameter(ParamWeatherWetness, wetness);
            _lowlandMaterial.SetShaderParameter(ParamWeatherPuddles, puddles);
            _lowlandMaterial.SetShaderParameter(ParamWeatherSnow, snow);
            _lowlandMaterial.SetShaderParameter(ParamWeatherFlowTime, flowTimeSec);
        }
    }

    /// <summary>Water material shared by the pack surfaces and the legacy ribbons.</summary>
    public ShaderMaterial? WaterMaterial => _riverMaterial;

    private ShaderMaterial CreateWaterMaterial()
    {
        var material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/river.gdshader"),
        };
        (Texture2D fine, Texture2D broad) = WaterNormals.Get();
        material.SetShaderParameter("normal_a", fine);
        material.SetShaderParameter("normal_b", broad);
        ApplyWaterEnvironment(material);
        ApplySeaVolumetricCloudUniforms(material);
        ApplyWaterOrtho(material);
        ApplyRiverOrigin(material);
        if (_hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.Enabled)
        {
            _volumetricCloudShadow.ApplyTo(material);
        }
        return material;
    }

    private static void ApplyWaterNormals(ShaderMaterial material)
    {
        (Texture2D fine, Texture2D broad) = WaterNormals.Get();
        material.SetShaderParameter("normal_a", fine);
        material.SetShaderParameter("normal_b", broad);
    }

    private void ApplyWaterEnvironment(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamLodDebug, _lodDebug == 1);
        ApplyWaterLighting(material);
        double rad = _windFromDegrees * Math.PI / 180.0;
        // Meteorological "from" direction -> world XZ direction the air moves to.
        material.SetShaderParameter(ParamWindDir, new Vector2(
            (float)-Math.Sin(rad), (float)Math.Cos(rad)));
        material.SetShaderParameter(ParamWindSpeed, (float)_windSpeedMs);
    }

    private void ApplyWaterOrtho(ShaderMaterial material)
    {
        if (_orthoTexture is null)
        {
            material.SetShaderParameter("ortho_enabled", 0.0f);
            return;
        }

        material.SetShaderParameter("ortho_tex", _orthoTexture);
        material.SetShaderParameter("ortho_rect", MapRect());
        material.SetShaderParameter("ortho_enabled", 1.0f);
    }

    /// <summary>
    /// Returns the finest ortho texture covering the home airfield together with its static
    /// theatre ENU rect (east, -north, width, height) so <c>airfield.gdshader</c> can match
    /// the surrounding terrain pixels across the graded 22 m shoulder independently of
    /// floating-origin rebases.
    /// </summary>
    internal (Texture2D? Texture, Vector4 Rect)? GetAirfieldOrtho()
    {
        Inset? best = null;
        foreach (Inset inset in _insets)
        {
            TerrainLayer layer = inset.Layer;
            double half = layer.Map.HalfExtent;
            if (Math.Abs(Airfield.East - layer.OffsetEast) <= half
                && Math.Abs(Airfield.North - layer.OffsetNorth) <= half
                && (best is null || half < best.Layer.Map.HalfExtent))
            {
                best = inset;
            }
        }

        if (best is not null)
        {
            TerrainLayer layer = best.Layer;
            float half = (float)layer.Map.HalfExtent;
            return (best.Texture, new Vector4(
                (float)layer.OffsetEast - half,
                -(float)layer.OffsetNorth - half,
                2.0f * half,
                2.0f * half));
        }

        if (_orthoTexture is not null)
        {
            float half = (float)(GeographicTerrain is null ? _mapHalfMeters : _map.Meta.HalfExtentMeters);
            return (_orthoTexture, new Vector4(-half, -half, 2.0f * half, 2.0f * half));
        }

        return null;
    }

    private void ApplyRiverOrigin(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamRiverRenderOrigin, new Vector2(
            (float)(_renderOrigin?.East ?? 0), (float)-(_renderOrigin?.North ?? 0)));
    }

    /// <summary>
    /// Matches the water shading to the scene sky and sun (called by the game after
    /// the environment is built).
    /// </summary>
    public void SetSkyAndSun(
        Vector3 sunDirection, Color sunColour, float sunEnergy,
        Color skyTop, Color skyHorizon,
        Color? skySolarHorizon = null, Color? skyAntiSolarHorizon = null,
        Color? fogLightColor = null, float lowSunWeight = 0.0f, float fogSkyAffect = 0.30f,
        float overcastWeight = 0.0f)
    {
        Vector3 nextDir = sunDirection.Normalized();
        Color nextSolarHorizon = skySolarHorizon ?? skyHorizon;
        Color nextAntiSolarHorizon = skyAntiSolarHorizon ?? skyHorizon;
        Color nextFogLightColor = fogLightColor ?? skyHorizon;
        float nextFogSkyAffect = Globe?.ShowHorizon == true ? 0.0f : fogSkyAffect;

        if (_hasAppliedSkyAndSun
            && (_sunDirection - nextDir).LengthSquared() < 1e-7f
            && ColorApproxEqual(_sunColour, sunColour)
            && MathF.Abs(_sunEnergy - sunEnergy) < 1e-4f
            && ColorApproxEqual(_skyTop, skyTop)
            && ColorApproxEqual(_skyHorizon, skyHorizon)
            && ColorApproxEqual(_skySolarHorizon, nextSolarHorizon)
            && ColorApproxEqual(_skyAntiSolarHorizon, nextAntiSolarHorizon)
            && ColorApproxEqual(_fogLightColor, nextFogLightColor)
            && MathF.Abs(_lowSunWeight - lowSunWeight) < 1e-4f
            && MathF.Abs(_fogSkyAffect - nextFogSkyAffect) < 1e-4f
            && MathF.Abs(_overcastWeight - overcastWeight) < 1e-4f)
        {
            return;
        }

        _hasAppliedSkyAndSun = true;
        _sunDirection = nextDir;
        _sunColour = sunColour;
        _sunEnergy = sunEnergy;
        _skyTop = skyTop;
        _skyHorizon = skyHorizon;
        _skySolarHorizon = nextSolarHorizon;
        _skyAntiSolarHorizon = nextAntiSolarHorizon;
        _fogLightColor = nextFogLightColor;
        _lowSunWeight = lowSunWeight;
        _overcastWeight = overcastWeight;
        _fogSkyAffect = nextFogSkyAffect;
        if (_riverMaterial is not null)
            ApplyWaterEnvironment(_riverMaterial);
        if (_farWater is not null)
        {
            ApplyWaterLighting(_material);
            ApplyWaterLighting(_lowlandMaterial);
        }
        if (_seaMaterial is not null)
            ApplyWaterEnvironment(_seaMaterial);
        UpdateWaterNightAndWeather();
    }

    private static bool ColorApproxEqual(Color a, Color b) =>
        MathF.Abs(a.R - b.R) < 1e-4f
        && MathF.Abs(a.G - b.G) < 1e-4f
        && MathF.Abs(a.B - b.B) < 1e-4f
        && MathF.Abs(a.A - b.A) < 1e-4f;

    /// <summary>Synchronizes live depth-fog uniforms on the curved sea shader with <see cref="ViewRangeController"/>.</summary>
    public void SetSeaFogParameters(
        double fogBeginMeters,
        double fogEndMeters,
        float fogCurve,
        double fogDensity,
        float fogSkyAffect,
        float fogAerialPerspective)
    {
        _fogBegin = (float)fogBeginMeters;
        _fogEnd = (float)fogEndMeters;
        _fogCurve = fogCurve;
        _fogDensity = (float)fogDensity;
        _fogSkyAffect = Globe?.ShowHorizon == true ? 0.0f : fogSkyAffect;
        _fogAerialPerspective = fogAerialPerspective;
        if (_seaMaterial is not null)
        {
            ApplySeaFogUniforms(_seaMaterial);
        }
        if (_riverMaterial is not null)
        {
            ApplySeaFogUniforms(_riverMaterial);
        }
    }

    /// <summary>
    /// Binds the half-res volumetric cloud radiance/transmittance buffer (<c>PreTransparent</c>)
    /// onto the transparent sea plane (<c>water_plane.gdshader</c>) and river surfaces
    /// (<c>river.gdshader</c>) so clouds in front of water (in-cloud, low storm fronts, and
    /// above-cloud sea of clouds) are never overwritten by transparent water passes.
    /// </summary>
    public void SetVolumetricCloudBuffer(Texture2D? cloudTex, bool active)
    {
        bool enable = active && cloudTex is not null;
        if (_volumetricCloudActive == enable && ReferenceEquals(_volumetricCloudTex, cloudTex))
        {
            return;
        }

        _volumetricCloudTex = cloudTex;
        _volumetricCloudActive = enable;
        if (_seaMaterial is not null)
        {
            ApplySeaVolumetricCloudUniforms(_seaMaterial);
        }
        if (_riverMaterial is not null)
        {
            ApplySeaVolumetricCloudUniforms(_riverMaterial);
        }
    }

    /// <summary>
    /// Binds the synchronized 2D GPU cloud shadow map (<c>512×512</c> R8) across terrain
    /// (rock + lowland), open sea, and river materials with dirty-checking and zero heap allocations.
    /// </summary>
    public void SetVolumetricCloudShadowMap(in VolumetricCloudShadowBinding binding, bool force = false)
    {
        if (!force && _hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.IsEffectivelyEqual(in binding))
        {
            return;
        }

        _volumetricCloudShadow = binding;
        _hasAppliedVolumetricCloudShadow = true;
        binding.ApplyTo(_material);
        binding.ApplyTo(_lowlandMaterial);
        binding.ApplyTo(_seaMaterial);
        binding.ApplyTo(_riverMaterial);
    }

    private void ApplySeaVolumetricCloudUniforms(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamCloudVolEnabled, _volumetricCloudActive ? 1.0f : 0.0f);
        if (_volumetricCloudActive && _volumetricCloudTex is not null)
        {
            material.SetShaderParameter(ParamCloudVolTex, _volumetricCloudTex);
        }
    }

    private void ApplySeaFogUniforms(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamFogBegin, _fogBegin);
        material.SetShaderParameter(ParamFogEnd, _fogEnd);
        material.SetShaderParameter(ParamFogCurve, _fogCurve);
        material.SetShaderParameter(ParamFogDensity, _fogDensity);
        material.SetShaderParameter(ParamFogSkyAffect, _fogSkyAffect);
        material.SetShaderParameter(ParamFogAerialPerspective, _fogAerialPerspective);
    }

    private void ApplyWaterLighting(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamSunDirection, _sunDirection);
        material.SetShaderParameter(ParamSunColor, _sunColour);
        material.SetShaderParameter(ParamSunEnergy, _sunEnergy);
        material.SetShaderParameter(ParamSkyTop, _skyTop);
        material.SetShaderParameter(ParamSkyHorizon, _skyHorizon);
        if (material == _seaMaterial || material == _riverMaterial)
        {
            material.SetShaderParameter(ParamSkySolarHorizon, _skySolarHorizon);
            material.SetShaderParameter(ParamSkyAntiSolarHorizon, _skyAntiSolarHorizon);
            material.SetShaderParameter(ParamFogLightColor, _fogLightColor);
            material.SetShaderParameter(ParamLowSunWeight, _lowSunWeight);
            material.SetShaderParameter(ParamOvercastWeight, _overcastWeight);
            if (material == _seaMaterial)
            {
                material.SetShaderParameter(ParamGlobeOuterM, (float)_outerViewMeters);
            }
            ApplySeaFogUniforms(material);
        }
    }

    /// <summary>Surface wind for wind-driven lake and sea ripples (visual only).</summary>
    public void SetWind(double speedMetresPerSecond, double fromDirectionDegrees)
    {
        _windSpeedMs = Math.Max(0.0, speedMetresPerSecond);
        _windFromDegrees = fromDirectionDegrees;
        if (_riverMaterial is not null)
            ApplyWaterEnvironment(_riverMaterial);
        if (_seaMaterial is not null)
            ApplyWaterEnvironment(_seaMaterial);
        UpdateWaterNightAndWeather();
    }

    /// <summary>
    /// Updates sun-projected, wind-drifted cumulus cloud shadow uniforms across terrain
    /// (rock + lowland) and sea materials using cached <see cref="StringName"/> bindings
    /// with dirty-checking and zero managed heap allocations.
    /// </summary>
    public void SetCloudShadows(
        float cloudCoverage,
        float sunElevationDeg,
        Vector3 sunDirection,
        float windSpeedMs,
        float windDirDeg,
        float cloudBaseM,
        double elapsedTimeSec,
        bool force = false)
    {
        _cloudShadowCoverage = cloudCoverage;
        _cloudShadowSunElevDeg = sunElevationDeg;
        _cloudShadowSunDir = sunDirection;
        _cloudShadowWindSpeedMs = windSpeedMs;
        _cloudShadowWindDirDeg = windDirDeg;
        _cloudShadowBaseM = cloudBaseM;
        _cloudShadowElapsedSec = elapsedTimeSec;
        _hasCloudShadowInput = true;
        ApplyCloudShadows(force);
    }

    private void ApplyCloudShadows(bool force = false)
    {
        if (!_hasCloudShadowInput
            || (_material is null && _lowlandMaterial is null && _seaMaterial is null))
        {
            return;
        }

        double originEast = _renderOrigin?.East ?? 0.0;
        double originNorth = _renderOrigin?.North ?? 0.0;

        CloudShadowModel.CloudShadowParams next = CloudShadowModel.Compute(
            _cloudShadowCoverage,
            _cloudShadowSunElevDeg,
            _cloudShadowSunDir.X,
            _cloudShadowSunDir.Y,
            _cloudShadowSunDir.Z,
            _cloudShadowWindSpeedMs,
            _cloudShadowWindDirDeg,
            _cloudShadowBaseM,
            _cloudShadowElapsedSec,
            originEast,
            originNorth);

        if (!next.Active)
        {
            if (!force && _cloudShadowsWereInactive)
            {
                return;
            }

            _cloudShadowsWereInactive = true;
            _lastCloudShadowParams = default;
            ResetCloudShadowsOnMaterials();
            return;
        }

        if (!force
            && !_cloudShadowsWereInactive
            && MathF.Abs(next.Strength - _lastCloudShadowParams.Strength) < 1e-4f
            && MathF.Abs(next.Coverage - _lastCloudShadowParams.Coverage) < 1e-4f
            && MathF.Abs(next.Softness - _lastCloudShadowParams.Softness) < 1e-4f
            && MathF.Abs(next.OffsetX - _lastCloudShadowParams.OffsetX) < 0.25f
            && MathF.Abs(next.OffsetZ - _lastCloudShadowParams.OffsetZ) < 0.25f)
        {
            return;
        }

        _cloudShadowsWereInactive = false;
        _lastCloudShadowParams = next;
        Vector2 offset = new(next.OffsetX, next.OffsetZ);
        if (_material is not null)
            ApplyCloudShadowsToMaterial(_material, in next, offset);
        if (_lowlandMaterial is not null)
            ApplyCloudShadowsToMaterial(_lowlandMaterial, in next, offset);
        if (_seaMaterial is not null)
            ApplyCloudShadowsToMaterial(_seaMaterial, in next, offset);
    }

    private static void ApplyCloudShadowsToMaterial(
        ShaderMaterial material,
        in CloudShadowModel.CloudShadowParams p,
        Vector2 offset)
    {
        material.SetShaderParameter(ParamCloudShadowStrength, p.Strength);
        material.SetShaderParameter(ParamCloudShadowCoverage, p.Coverage);
        material.SetShaderParameter(ParamCloudShadowSoftness, p.Softness);
        material.SetShaderParameter(ParamCloudShadowOffset, offset);
    }

    private void ResetCloudShadowsOnMaterials()
    {
        if (_material is not null)
            _material.SetShaderParameter(ParamCloudShadowStrength, 0.0f);
        if (_lowlandMaterial is not null)
            _lowlandMaterial.SetShaderParameter(ParamCloudShadowStrength, 0.0f);
        if (_seaMaterial is not null)
            _seaMaterial.SetShaderParameter(ParamCloudShadowStrength, 0.0f);
    }

    private void UpdateWaterNightAndWeather(bool force = false)
    {
        if (_seaMaterial is null && _riverMaterial is null)
        {
            return;
        }

        PrecipitationController.PrecipitationSnapshot precip = PrecipitationController.Current;
        int atmoRev = SkyAtmosphereModel.CurrentRevision;
        bool precipActive = precip.Active
            && (precip.RainIntensity > WaterWeatherAndNightModel.RainActiveThreshold
                || precip.LightningFlash > WaterWeatherAndNightModel.LightningActiveThreshold);

        if (!force
            && _waterWeatherWasInactive
            && !precipActive
            && _lastWaterAtmoRevision == atmoRev
            && _windSpeedMs < WaterWeatherAndNightModel.StormWindStartMs
            && _windSpeedMs == _lastWaterWindSpeed)
        {
            return;
        }

        SkyAtmosphereState atmo = SkyAtmosphereModel.Current;
        float rain = precip.Active ? precip.RainIntensity : 0.0f;
        float flash = MathF.Max(precip.Active ? precip.LightningFlash : 0.0f, atmo.LightningFlash);
        double timeSec = precip.Active ? precip.ElapsedTimeSec : 0.0;

        WaterWeatherAndNightModel.WaterWeatherNightSample sample = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: atmo.SunElevationDegrees,
            moonElevationDeg: atmo.MoonElevationDegrees,
            moonIllumination: atmo.MoonIllumination,
            rainIntensity: rain,
            lightningFlash: flash,
            windSpeedMs: (float)_windSpeedMs,
            overcastFactor: atmo.OvercastFactor,
            elapsedTimeSec: timeSec);

        bool atmoChanged = _lastWaterAtmoRevision != atmoRev;
        _lastWaterAtmoRevision = atmoRev;
        _lastWaterWindSpeed = _windSpeedMs;

        if (!sample.AnyActive)
        {
            if (_waterWeatherWasInactive)
            {
                return;
            }

            _waterWeatherWasInactive = true;
            _lastWaterSample = default;
            if (_seaMaterial is not null)
            {
                ResetWaterNightAndWeather(_seaMaterial);
            }
            if (_riverMaterial is not null)
            {
                ResetWaterNightAndWeather(_riverMaterial);
            }
            return;
        }

        if (!force && !_waterWeatherWasInactive && !atmoChanged && sample == _lastWaterSample)
        {
            return;
        }

        bool syncMoonDir = force || _waterWeatherWasInactive || atmoChanged;
        _waterWeatherWasInactive = false;
        _lastWaterSample = sample;

        Vector3 moonDir = default;
        float moonIllum = 0.0f;
        if (syncMoonDir)
        {
            (float mx, float my, float mz) = SkyAtmosphereModel.CurrentMoonDirection;
            moonDir = new Vector3(mx, my, mz);
            moonDir = moonDir.LengthSquared() > 1e-6f
                ? moonDir.Normalized()
                : new Vector3(0.350f, 0.410f, -0.842f);
            moonIllum = Math.Clamp(atmo.MoonIllumination, 0.0f, 1.0f);
        }

        if (_seaMaterial is not null)
        {
            ApplyWaterNightAndWeather(_seaMaterial, in sample, syncMoonDir, moonDir, moonIllum);
        }
        if (_riverMaterial is not null)
        {
            ApplyWaterNightAndWeather(_riverMaterial, in sample, syncMoonDir, moonDir, moonIllum);
        }
    }

    private static void ApplyWaterNightAndWeather(
        ShaderMaterial material,
        in WaterWeatherAndNightModel.WaterWeatherNightSample sample,
        bool syncMoonDir,
        Vector3 moonDir,
        float moonIllum)
    {
        if (syncMoonDir)
        {
            material.SetShaderParameter(ParamMoonDirection, moonDir);
            material.SetShaderParameter(ParamMoonIllumination, moonIllum);
            material.SetShaderParameter(ParamMoonColor, DefaultMoonWaterColor);
        }

        material.SetShaderParameter(ParamMoonGlintGain, sample.MoonGlintGain);
        material.SetShaderParameter(ParamRainDimpleStrength, sample.RainDimpleStrength);
        material.SetShaderParameter(ParamStormDarkening, sample.StormDarkening);
        material.SetShaderParameter(ParamLightningWaterFlash, sample.LightningFlashGain);
        material.SetShaderParameter(ParamRainRippleTime, sample.RippleTimeSec);
    }

    private static void ResetWaterNightAndWeather(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamMoonIllumination, 0.0f);
        material.SetShaderParameter(ParamMoonGlintGain, 0.0f);
        material.SetShaderParameter(ParamRainDimpleStrength, 0.0f);
        material.SetShaderParameter(ParamStormDarkening, 0.0f);
        material.SetShaderParameter(ParamLightningWaterFlash, 0.0f);
        material.SetShaderParameter(ParamRainRippleTime, 0.0f);
    }

    private void ApplyWaterMask(ShaderMaterial material, bool isSea = false)
    {
        if (_inlandMask is { } inland)
        {
            Vector4 rect = inland.Rect;
            rect.X -= (float)(_renderOrigin?.East ?? 0);
            rect.Y += (float)(_renderOrigin?.North ?? 0);
            material.SetShaderParameter("inland_tex", inland.Texture);
            material.SetShaderParameter("inland_rect", rect);
            material.SetShaderParameter("inland_enabled", true);
        }

        Texture2D? tex = isSea ? (_seaMaskTexture ?? _waterMaskTexture) : _waterMaskTexture;
        if (_waterMask is null || tex is null)
        {
            material.SetShaderParameter("mask_enabled", 0.0f);
            return;
        }

        material.SetShaderParameter("mask_tex", tex);
        material.SetShaderParameter("mask_rect", WaterMaskLoader.Rect(_waterMask, _renderOrigin));
        material.SetShaderParameter("mask_enabled", 1.0f);
    }

    /// <summary>
    /// Shifts every world-space rect the terrain shader uses into render space. The
    /// mesh vertices stay in absolute ENU; the single world-root parent carries the
    /// floating-origin translation, so a rebase only updates these uniforms.
    /// </summary>
    public void SetRenderOrigin(RenderOrigin origin)
    {
        _renderOrigin = origin;
        _farWater?.SetRenderOrigin(origin);
        if (_material is null)
        {
            return;
        }

        SetTerrainParameter("map_rect", MapRect());
        ApplyRockOriginWrap(_material);
        ApplyCoastalCliffUniforms(force: true);
        ApplyGroundDetailOriginWrap(_material);
        ApplyGroundDetailOriginWrap(_lowlandMaterial);
        GroundMaskCache.SetRenderOrigin(origin);
        BakedLodCache.SetRenderOrigin(origin);
        ApplyTerrainFocus();
        if (_hasCloudShadowInput && !_cloudShadowsWereInactive)
            ApplyCloudShadows(force: true);
        ApplyCanopyEastRect(_material);
        ApplyCanopyEastRect(_lowlandMaterial);
        SetTerrainParameter("forest_page_origin",
            new Vector2((float)origin.East, (float)-origin.North));
        ApplyWaterMask(_material);
        ApplyWaterMask(_lowlandMaterial);
        if (_seaNode?.MaterialOverride is ShaderMaterial seaMaterial)
            ApplyWaterMask(seaMaterial, isSea: true);
        if (_seaMaterial is not null)
            ApplyWaterOrtho(_seaMaterial);
        if (_riverMaterial is not null)
        {
            ApplyWaterOrtho(_riverMaterial);
            ApplyRiverOrigin(_riverMaterial);
        }
        // Force the inset pass to re-apply its rects instead of early-returning on
        // the unchanged inset selection.
        _insetAppliedValid = false;
        UpdateInsets();
        ApplyDetailOrtho();
    }

    private Vector4 MapRect()
    {
        float half = (float)(GeographicTerrain is null ? _mapHalfMeters : _map.Meta.HalfExtentMeters);
        float ox = (float)(_renderOrigin?.East ?? 0.0);
        float oz = (float)(_renderOrigin?.North ?? 0.0);
        return new Vector4(-half - ox, -half + oz, 2.0f * half, 2.0f * half);
    }

    private void ApplyCanopyEastRect(ShaderMaterial material)
    {
        if (_canopyEastRect is not { } eastRect)
        {
            return;
        }

        (float x, float y, float z, float w) = eastRect.ToShaderRect(
            _renderOrigin?.East ?? 0.0, _renderOrigin?.North ?? 0.0);
        material.SetShaderParameter("canopy_east_rect", new Vector4(x, y, z, w));
    }

    private void AddWaterPlane()
    {
        var shaderMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/water_plane.gdshader"),
        };
        _seaMaterial = shaderMaterial;
        ApplyWaterNormals(shaderMaterial);
        ApplyWaterMask(shaderMaterial, isSea: true);
        ApplyWaterEnvironment(shaderMaterial);
        ApplySeaVolumetricCloudUniforms(shaderMaterial);
        if (_hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.Enabled)
        {
            _volumetricCloudShadow.ApplyTo(shaderMaterial);
        }
        ApplyWaterOrtho(shaderMaterial);
        UpdateWaterNightAndWeather(force: true);
        if (_hasCloudShadowInput && !_cloudShadowsWereInactive)
            ApplyCloudShadowsToMaterial(
                shaderMaterial,
                in _lastCloudShadowParams,
                new Vector2(_lastCloudShadowParams.OffsetX, _lastCloudShadowParams.OffsetZ));
        // Curvature matches the far terrain in the default mode. The legacy
        // diagnostic keeps the old flat sea so before/after captures differ
        // only by this workstream.
        shaderMaterial.SetShaderParameter("curvature", _legacyFar || Globe is not null ? 0.0f : 1.0f);

        _seaNode = new MeshInstance3D
        {
            Name = "Sea",
            Mesh = Globe is null ? BuildSeaMesh() : null,
            MaterialOverride = shaderMaterial,
            Position = new Vector3(0.0f, 0.3f, 0.0f),
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        AddChild(_seaNode);
    }

    /// <summary>
    /// Camera-following sea plane, sized to the view range plus a margin. 128 × 128
    /// subdivisions give 2–3 km cells, so the curvature displacement is a curve
    /// rather than a linear interpolation over 100 km continental cells.
    /// </summary>
    private PlaneMesh BuildSeaMesh()
    {
        // Always extend past the curved-Earth tangent horizon (107 km at 900 m, 195 km at 3 km)
        // even when reduced visibility shrinks _outerViewMeters to 30 km.
        double radius = Math.Max(_outerViewMeters + 30_000.0, 220_000.0);
        float size = (float)(2.0 * radius);
        return new PlaneMesh
        {
            Size = new Vector2(size, size),
            SubdivideWidth = 128,
            SubdivideDepth = 128,
        };
    }
}
