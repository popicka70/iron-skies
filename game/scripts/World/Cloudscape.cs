using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

/// <summary>
/// Lightweight multi-layer cloud field built from soft billboard quads and a procedural
/// noise texture. Uses <c>cloud_billboard.gdshader</c> for Henyey-Greenstein forward
/// scattering, silver-lining rims, azimuthal sky-coloured ambient, per-cloud regional
/// modulation via <c>MultiMesh</c> vertex colours, and deterministic lightning flash
/// illumination.
///
/// <para>In <c>--globe</c> mode, clouds are streamed across world-locked extended-grid tiles
/// in two tiers (near cumulus/decks and broad horizon clouds), anchored onto the WGS84 +
/// EGM2008 constant-MSL sky shell and projected into <see cref="GlobeRender"/>'s current
/// camera-cell tangent frame so continental offsets, curved-horizon dip at 100–200 km,
/// and 4 km origin rebases remain drift-free and free of square cutoffs.</para>
/// </summary>
public sealed partial class Cloudscape : Node3D
{
    private const int TextureSize = 128;

    private const double NearTileSizeMeters = 16_000.0;
    private const double FarTileSizeMeters = 32_000.0;
    private const double NearLoadRadiusMeters = 52_000.0;
    private const double NearFadeOutBeginMeters = 34_000.0;
    private const double NearFadeOutEndMeters = 48_000.0;
    private const double FarFadeInBeginMeters = 26_000.0;
    private const double FarFadeInEndMeters = 44_000.0;
    private const double MaxCloudRadiusMeters = 195_000.0;
    private const double MaxFadeEndMeters = 185_000.0;

    private static readonly StringName ParamCloudTex = new("cloud_tex");
    private static readonly StringName ParamCloudTint = new("cloud_tint");
    private static readonly StringName ParamCloudAlpha = new("cloud_alpha");
    private static readonly StringName ParamSunDirection = new("sun_direction");
    private static readonly StringName ParamSunColor = new("sun_color");
    private static readonly StringName ParamSunDiscColor = new("sun_disc_color");
    private static readonly StringName ParamSunEnergy = new("sun_energy");
    private static readonly StringName ParamSkyTop = new("sky_top");
    private static readonly StringName ParamSkyHorizon = new("sky_horizon");
    private static readonly StringName ParamSkySolarHorizon = new("sky_solar_horizon");
    private static readonly StringName ParamSkyAntiSolarHorizon = new("sky_antisolar_horizon");
    private static readonly StringName ParamLowSunWeight = new("low_sun_weight");
    private static readonly StringName ParamOvercastWeight = new("overcast_weight");
    private static readonly StringName ParamFogLightColor = new("fog_light_color");
    private static readonly StringName ParamFogSkyAffect = new("fog_sky_affect");
    private static readonly StringName ParamFogAerialPerspective = new("fog_aerial_perspective");
    private static readonly StringName ParamFogBegin = new("fog_begin");
    private static readonly StringName ParamFogEnd = new("fog_end");
    private static readonly StringName ParamFogCurve = new("fog_curve");
    private static readonly StringName ParamFogDensity = new("fog_density");
    private static readonly StringName ParamGlobeFadeInBegin = new("globe_fade_in_begin");
    private static readonly StringName ParamGlobeFadeInEnd = new("globe_fade_in_end");
    private static readonly StringName ParamGlobeFadeOutBegin = new("globe_fade_out_begin");
    private static readonly StringName ParamGlobeFadeOutEnd = new("globe_fade_out_end");
    private static readonly StringName ParamLightningFlash = new("lightning_flash");
    private static readonly StringName ParamUseVertexColor = new("use_vertex_color");
    private static readonly StringName ParamNightCloudWeight = new("night_cloud_weight");
    private static readonly StringName ParamMoonDirection = new("moon_direction");
    private static readonly StringName ParamMoonIllumination = new("moon_illumination");
    private static readonly StringName ParamMoonSilverStrength = new("moon_silver_strength");
    private static readonly StringName ParamAuroraCloudGlow = new("aurora_cloud_glow");
    private static readonly StringName ParamNightLightningCore = new("night_lightning_core");

    private readonly record struct TileKey(long Tx, long Ty, int Tier);

    private readonly record struct GlobePuff(MeshInstance3D Node, Vec3 EcefPos);

    private readonly record struct GlobeRegionalTile(MultiMeshInstance3D Node, Frame Anchor);

    private readonly record struct RegionalPuffData(
        Vector3 LocalPos,
        Vector3 Scale,
        Color Modulate);

    private readonly record struct CloudProfile(
        int NearCloudsPerTile,
        int FarCloudsPerTile,
        float MinAltitudeMsl,
        float MaxAltitudeMsl,
        float NearMinSize,
        float NearMaxSize,
        float FarMinSize,
        float FarMaxSize,
        float TintScale,
        float Alpha);

    private readonly Dictionary<TileKey, List<GlobePuff>> _activeTiles = new();
    private readonly Dictionary<TileKey, GlobeRegionalTile> _activeRegionalTiles = new();
    private readonly List<TileKey> _retiredKeys = new();
    private readonly Stack<MeshInstance3D> _puffPool = new();
    private readonly Stack<MultiMeshInstance3D> _regionalTilePool = new();
    private readonly List<RegionalPuffData> _regionalScratch = new(160);
    private readonly List<MeshInstance3D> _flatPuffs = new();
    private double _detailScale = 1.0;

    private QuadMesh? _quad;
    private ShaderMaterial? _nearMaterial;
    private ShaderMaterial? _farMaterial;
    private ShaderMaterial? _flatMaterial;
    private Color _baseTint;
    private CloudProfile _profile;
    private WeatherPreset? _weather;
    private TerrainOrigin? _origin;
    private bool _globeMode;
    private bool _regionalClouds;
    private double _lastOuterMeters = double.NaN;
    private double _lastCenterEast = double.NaN;
    private double _lastCenterNorth = double.NaN;
    private bool _hasAppliedNightLighting;
    private bool _lastNightActive;
    private float _lastNightWeight = float.NaN;
    private float _lastMoonDirX = float.NaN;
    private float _lastMoonDirY = float.NaN;
    private float _lastMoonDirZ = float.NaN;
    private float _lastMoonIllum = float.NaN;
    private float _lastMoonSilver = float.NaN;
    private float _lastAuroraGlow = float.NaN;
    private float _lastNightLightningCore = float.NaN;

    public void Build(
        int clouds = 180,
        Color? tint = null,
        SkyAtmosphereState? atmosphere = null,
        Vector3? sunDirection = null)
    {
        Build(clouds, tint, atmosphere, sunDirection, globe: null, weather: null, origin: null);
    }

    internal void Build(
        int clouds,
        Color? tint,
        SkyAtmosphereState? atmosphere,
        Vector3? sunDirection,
        GlobeRender? globe,
        WeatherPreset? weather,
        TerrainOrigin? origin = null)
    {
        Texture2D texture = BuildTexture();
        SkyAtmosphereState state = atmosphere ?? SkyAtmosphereModel.Current;
        _weather = weather;
        _origin = origin;
        _regionalClouds = HasSpatialOrLayeredClouds(weather);
        _profile = ProfileFor(weather);
        _baseTint = tint ?? SkyAtmosphereApplier.ToColor(state.CloudTint, _profile.Alpha);
        Color modulate = globe is not null
            ? new Color(
                _baseTint.R * _profile.TintScale,
                _baseTint.G * _profile.TintScale,
                _baseTint.B * _profile.TintScale,
                _profile.Alpha)
            : _baseTint;

        Vector3 sunDir;
        if (sunDirection is { } explicitSun)
        {
            sunDir = explicitSun.Normalized();
        }
        else
        {
            (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
            sunDir = new Vector3(sx, sy, sz).Normalized();
        }

        float halfTex = TextureSize * 0.5f;
        var quad = new QuadMesh
        {
            Size = new Vector2(TextureSize, TextureSize),
            CustomAabb = new Aabb(
                new Vector3(-halfTex, -halfTex, -halfTex),
                new Vector3(TextureSize, TextureSize, TextureSize)),
        };

        if (globe is not null)
        {
            _globeMode = true;
            _quad = quad;
            _nearMaterial = BuildMaterial(texture, modulate, state, sunDir, _regionalClouds);
            _farMaterial = BuildMaterial(texture, modulate, state, sunDir, _regionalClouds);
            _hasAppliedNightLighting = false;
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
            return;
        }

        ShaderMaterial material = BuildMaterial(texture, modulate, state, sunDir, _regionalClouds);
        _flatMaterial = material;
        _hasAppliedNightLighting = false;

        if (_regionalClouds && weather is not null)
        {
            BuildFlatRegionalClouds(quad, material, weather, origin);
            return;
        }

        var random = new RandomNumberGenerator { Seed = 19440606 };
        for (int i = 0; i < clouds; i++)
        {
            var center = new Vector3(
                random.RandfRange(-14_000.0f, 14_000.0f),
                random.RandfRange(1_400.0f, 3_000.0f),
                random.RandfRange(-14_000.0f, 14_000.0f));
            float size = random.RandfRange(600.0f, 1_700.0f);
            AddCloud(quad, material, center, size, random);
        }
    }

    internal static bool HasSpatialOrLayeredClouds(WeatherPreset? weather) =>
        weather is not null
        && (weather.HasRegions
            || weather.CloudLayers.Count > 0
            || weather.PrecipitationIntensity > 1e-6
            || weather.ThunderstormActivity > 1e-6);

    internal void SetQualityDetailScale(double detailScale)
    {
        double clamped = Math.Clamp(detailScale, 0.25, 2.0);
        bool changed = Math.Abs(clamped - _detailScale) > 1e-3;
        _detailScale = clamped;

        if (_flatPuffs.Count > 0)
        {
            int threshold = Math.Clamp((int)Math.Round(16.0 * Math.Min(_detailScale, 1.0)), 1, 16);
            for (int i = 0; i < _flatPuffs.Count; i++)
            {
                _flatPuffs[i].Visible = (i & 15) < threshold;
            }
        }

        if (changed && _globeMode)
        {
            RetireAllGlobeTiles();
            _lastOuterMeters = double.NaN;
        }
    }

    private void RetireAllGlobeTiles()
    {
        foreach (List<GlobePuff> puffs in _activeTiles.Values)
        {
            for (int i = 0; i < puffs.Count; i++)
            {
                MeshInstance3D node = puffs[i].Node;
                node.Visible = false;
                _puffPool.Push(node);
            }
        }
        _activeTiles.Clear();

        foreach (GlobeRegionalTile tile in _activeRegionalTiles.Values)
        {
            tile.Node.Visible = false;
            _regionalTilePool.Push(tile.Node);
        }
        _activeRegionalTiles.Clear();
    }

    internal void UpdateAtmosphere(
        SkyAtmosphereState state,
        Vector3 sunDirection,
        float lightningFlash)
    {
        Vector3 sunDir = sunDirection.Normalized();
        float tintScale = _regionalClouds ? 1.0f : _profile.TintScale;
        Color tint = new(
            state.CloudTint.R * tintScale,
            state.CloudTint.G * tintScale,
            state.CloudTint.B * tintScale,
            1.0f);

        if (_nearMaterial is not null)
        {
            ApplyAtmosphereToMaterial(_nearMaterial, tint, state, sunDir, lightningFlash);
        }

        if (_farMaterial is not null)
        {
            ApplyAtmosphereToMaterial(_farMaterial, tint, state, sunDir, lightningFlash);
        }

        if (_flatMaterial is not null)
        {
            ApplyAtmosphereToMaterial(_flatMaterial, tint, state, sunDir, lightningFlash);
        }
    }

    private static void ApplyAtmosphereToMaterial(
        ShaderMaterial material,
        Color cloudTint,
        SkyAtmosphereState state,
        Vector3 sunDir,
        float lightningFlash)
    {
        material.SetShaderParameter(ParamCloudTint, cloudTint);
        material.SetShaderParameter(ParamSunDirection, sunDir);
        material.SetShaderParameter(ParamSunColor, SkyAtmosphereApplier.ToColor(state.DirectionalLightColor));
        material.SetShaderParameter(ParamSunDiscColor, SkyAtmosphereApplier.ToColor(state.SunDiscColor));
        material.SetShaderParameter(ParamSunEnergy, state.DirectionalLightEnergy);
        material.SetShaderParameter(ParamSkyTop, SkyAtmosphereApplier.ToColor(state.SkyTopColor));
        material.SetShaderParameter(ParamSkyHorizon, SkyAtmosphereApplier.ToColor(state.SkyHorizonColor));
        material.SetShaderParameter(ParamSkySolarHorizon, SkyAtmosphereApplier.ToColor(state.SkySolarHorizonColor));
        material.SetShaderParameter(ParamSkyAntiSolarHorizon, SkyAtmosphereApplier.ToColor(state.SkyAntiSolarHorizonColor));
        material.SetShaderParameter(ParamLowSunWeight, state.LowSunFactor * (1.0f - state.NightFactor));
        material.SetShaderParameter(ParamOvercastWeight, state.OvercastFactor);
        material.SetShaderParameter(ParamFogLightColor, SkyAtmosphereApplier.ToColor(state.FogLightColor));
        material.SetShaderParameter(ParamLightningFlash, lightningFlash);
    }

    /// <summary>
    /// Applies nocturnal cloud scattering uniforms (lunar silver lining, high-latitude aurora
    /// bounce, and volumetric storm sheet-lightning core lift) across flat and globe cloud
    /// materials with dirty-checking and zero per-frame managed heap allocations.
    /// </summary>
    internal void UpdateNightLighting(
        in CloudLightingModel.NightCloudLightingParams night,
        bool force = false)
    {
        if (_nearMaterial is null && _farMaterial is null && _flatMaterial is null)
        {
            return;
        }

        if (!night.Active)
        {
            if (!force && _hasAppliedNightLighting && !_lastNightActive)
            {
                return;
            }

            ApplyInactiveNightToMaterial(_nearMaterial);
            ApplyInactiveNightToMaterial(_farMaterial);
            ApplyInactiveNightToMaterial(_flatMaterial);
            _hasAppliedNightLighting = true;
            _lastNightActive = false;
            _lastNightWeight = 0.0f;
            _lastMoonIllum = 0.0f;
            _lastMoonSilver = 0.0f;
            _lastAuroraGlow = 0.0f;
            _lastNightLightningCore = 0.0f;
            return;
        }

        bool writeAll = force || !_hasAppliedNightLighting || !_lastNightActive;
        bool writeNightWeight = writeAll || MathF.Abs(night.NightWeight - _lastNightWeight) > 1e-4f;
        bool writeMoonDir = writeAll
            || MathF.Abs(night.MoonDirX - _lastMoonDirX) > 1e-4f
            || MathF.Abs(night.MoonDirY - _lastMoonDirY) > 1e-4f
            || MathF.Abs(night.MoonDirZ - _lastMoonDirZ) > 1e-4f;
        bool writeMoonIllum = writeAll || MathF.Abs(night.MoonIllumination - _lastMoonIllum) > 1e-4f;
        bool writeMoonSilver = writeAll || MathF.Abs(night.MoonSilverStrength - _lastMoonSilver) > 1e-4f;
        bool writeAurora = writeAll || MathF.Abs(night.AuroraCloudGlow - _lastAuroraGlow) > 1e-4f;
        bool writeLightning = writeAll || MathF.Abs(night.LightningCoreGlow - _lastNightLightningCore) > 1e-4f;

        if (!writeNightWeight
            && !writeMoonDir
            && !writeMoonIllum
            && !writeMoonSilver
            && !writeAurora
            && !writeLightning)
        {
            return;
        }

        Vector3 moonDir = new(night.MoonDirX, night.MoonDirY, night.MoonDirZ);
        ApplyNightToMaterial(
            _nearMaterial, in night, moonDir,
            writeNightWeight, writeMoonDir, writeMoonIllum, writeMoonSilver, writeAurora, writeLightning);
        ApplyNightToMaterial(
            _farMaterial, in night, moonDir,
            writeNightWeight, writeMoonDir, writeMoonIllum, writeMoonSilver, writeAurora, writeLightning);
        ApplyNightToMaterial(
            _flatMaterial, in night, moonDir,
            writeNightWeight, writeMoonDir, writeMoonIllum, writeMoonSilver, writeAurora, writeLightning);

        _hasAppliedNightLighting = true;
        _lastNightActive = true;
        if (writeNightWeight) _lastNightWeight = night.NightWeight;
        if (writeMoonDir)
        {
            _lastMoonDirX = night.MoonDirX;
            _lastMoonDirY = night.MoonDirY;
            _lastMoonDirZ = night.MoonDirZ;
        }
        if (writeMoonIllum) _lastMoonIllum = night.MoonIllumination;
        if (writeMoonSilver) _lastMoonSilver = night.MoonSilverStrength;
        if (writeAurora) _lastAuroraGlow = night.AuroraCloudGlow;
        if (writeLightning) _lastNightLightningCore = night.LightningCoreGlow;
    }

    private static void ApplyInactiveNightToMaterial(ShaderMaterial? material)
    {
        if (material is null)
        {
            return;
        }

        material.SetShaderParameter(ParamNightCloudWeight, 0.0f);
        material.SetShaderParameter(ParamMoonIllumination, 0.0f);
        material.SetShaderParameter(ParamMoonSilverStrength, 0.0f);
        material.SetShaderParameter(ParamAuroraCloudGlow, 0.0f);
        material.SetShaderParameter(ParamNightLightningCore, 0.0f);
    }

    private static void ApplyNightToMaterial(
        ShaderMaterial? material,
        in CloudLightingModel.NightCloudLightingParams night,
        Vector3 moonDir,
        bool writeNightWeight,
        bool writeMoonDir,
        bool writeMoonIllum,
        bool writeMoonSilver,
        bool writeAurora,
        bool writeLightning)
    {
        if (material is null)
        {
            return;
        }

        if (writeNightWeight) material.SetShaderParameter(ParamNightCloudWeight, night.NightWeight);
        if (writeMoonDir) material.SetShaderParameter(ParamMoonDirection, moonDir);
        if (writeMoonIllum) material.SetShaderParameter(ParamMoonIllumination, night.MoonIllumination);
        if (writeMoonSilver) material.SetShaderParameter(ParamMoonSilverStrength, night.MoonSilverStrength);
        if (writeAurora) material.SetShaderParameter(ParamAuroraCloudGlow, night.AuroraCloudGlow);
        if (writeLightning) material.SetShaderParameter(ParamNightLightningCore, night.LightningCoreGlow);
    }

    internal void SetFogParameters(
        float fogBegin,
        float fogEnd,
        float fogCurve,
        float fogDensity,
        float fogSkyAffect,
        float fogAerialPerspective)
    {
        ApplyFogToMaterial(_nearMaterial, fogBegin, fogEnd, fogCurve, fogDensity, fogSkyAffect, fogAerialPerspective);
        ApplyFogToMaterial(_farMaterial, fogBegin, fogEnd, fogCurve, fogDensity, fogSkyAffect, fogAerialPerspective);
        ApplyFogToMaterial(_flatMaterial, fogBegin, fogEnd, fogCurve, fogDensity, fogSkyAffect, fogAerialPerspective);
    }

    private static void ApplyFogToMaterial(
        ShaderMaterial? material,
        float fogBegin,
        float fogEnd,
        float fogCurve,
        float fogDensity,
        float fogSkyAffect,
        float fogAerialPerspective)
    {
        if (material is null)
        {
            return;
        }

        material.SetShaderParameter(ParamFogBegin, fogBegin);
        material.SetShaderParameter(ParamFogEnd, fogEnd);
        material.SetShaderParameter(ParamFogCurve, fogCurve);
        material.SetShaderParameter(ParamFogDensity, fogDensity);
        material.SetShaderParameter(ParamFogSkyAffect, fogSkyAffect);
        material.SetShaderParameter(ParamFogAerialPerspective, fogAerialPerspective);
    }

    internal void UpdateGlobe(
        GlobeRender globe,
        double centerEast,
        double centerNorth,
        double outerMeters)
    {
        if (!_globeMode || _quad is null || _nearMaterial is null || _farMaterial is null)
        {
            return;
        }

        double clampedOuter = DeterministicMath.Clamp(outerMeters, 30_000.0, 380_000.0);
        _lastOuterMeters = clampedOuter;
        _lastCenterEast = centerEast;
        _lastCenterNorth = centerNorth;

        double fadeOutEnd = Math.Min(clampedOuter * 0.96, MaxFadeEndMeters);
        double fadeOutBegin = fadeOutEnd * 0.68;
        double nearFadeEnd = Math.Min(NearFadeOutEndMeters, fadeOutEnd);
        double nearFadeBegin = Math.Min(NearFadeOutBeginMeters, nearFadeEnd * 0.70);

        _nearMaterial.SetShaderParameter(ParamGlobeFadeInBegin, 0.0f);
        _nearMaterial.SetShaderParameter(ParamGlobeFadeInEnd, 0.0f);
        _nearMaterial.SetShaderParameter(ParamGlobeFadeOutBegin, (float)nearFadeBegin);
        _nearMaterial.SetShaderParameter(ParamGlobeFadeOutEnd, (float)nearFadeEnd);

        bool includeFar = clampedOuter > 34_000.0;
        _farMaterial.SetShaderParameter(ParamGlobeFadeInBegin, (float)FarFadeInBeginMeters);
        _farMaterial.SetShaderParameter(ParamGlobeFadeInEnd, (float)FarFadeInEndMeters);
        _farMaterial.SetShaderParameter(ParamGlobeFadeOutBegin, (float)fadeOutBegin);
        _farMaterial.SetShaderParameter(ParamGlobeFadeOutEnd, (float)fadeOutEnd);

        Frame centerSurface = globe.SurfaceAt(centerEast, centerNorth);
        Vec3 centerEcef = centerSurface.Origin;

        double nearRadius = Math.Min(NearLoadRadiusMeters, fadeOutEnd + 8_000.0);
        double farRadius = includeFar
            ? Math.Min(clampedOuter * 1.06, MaxCloudRadiusMeters)
            : 0.0;

        RetireOutOfRangeTiles(globe, centerEcef, nearRadius, farRadius);
        EnsureTierTiles(globe, centerEast, centerNorth, centerEcef, NearTileSizeMeters, 0, nearRadius);
        if (includeFar)
        {
            EnsureTierTiles(globe, centerEast, centerNorth, centerEcef, FarTileSizeMeters, 1, farRadius);
        }

        foreach (List<GlobePuff> puffs in _activeTiles.Values)
        {
            for (int i = 0; i < puffs.Count; i++)
            {
                GlobePuff puff = puffs[i];
                puff.Node.Position = globe.EcefPosition(puff.EcefPos);
            }
        }

        foreach (GlobeRegionalTile tile in _activeRegionalTiles.Values)
        {
            tile.Node.GlobalTransform = globe.MeshTransform(tile.Anchor);
        }
    }

    internal void SetOuterRange(
        GlobeRender globe,
        double centerEast,
        double centerNorth,
        double outerMeters)
    {
        if (!_globeMode)
        {
            return;
        }

        if (double.IsNaN(_lastOuterMeters)
            || Math.Abs(outerMeters - _lastOuterMeters) > 1_000.0)
        {
            double e = double.IsNaN(_lastCenterEast) ? centerEast : _lastCenterEast;
            double n = double.IsNaN(_lastCenterNorth) ? centerNorth : _lastCenterNorth;
            UpdateGlobe(globe, e, n, outerMeters);
        }
    }

    internal void SetWeather(WeatherPreset? weather, GlobeRender? globe = null, double outerMeters = 100_000.0)
    {
        _weather = weather;
        _regionalClouds = HasSpatialOrLayeredClouds(weather);
        _profile = ProfileFor(weather);

        if (!_globeMode || _nearMaterial is null || _farMaterial is null)
        {
            return;
        }

        float tintScale = _regionalClouds ? 1.0f : _profile.TintScale;
        var tint = new Color(
            _baseTint.R * tintScale,
            _baseTint.G * tintScale,
            _baseTint.B * tintScale,
            1.0f);
        _nearMaterial.SetShaderParameter(ParamCloudTint, tint);
        _nearMaterial.SetShaderParameter(ParamCloudAlpha, _profile.Alpha);
        _nearMaterial.SetShaderParameter(ParamUseVertexColor, _regionalClouds);
        _farMaterial.SetShaderParameter(ParamCloudTint, tint);
        _farMaterial.SetShaderParameter(ParamCloudAlpha, _profile.Alpha);
        _farMaterial.SetShaderParameter(ParamUseVertexColor, _regionalClouds);

        RetireAllGlobeTiles();

        if (globe is not null && !double.IsNaN(_lastCenterEast) && !double.IsNaN(_lastCenterNorth))
        {
            UpdateGlobe(globe, _lastCenterEast, _lastCenterNorth, outerMeters);
        }
    }

    private void RetireOutOfRangeTiles(
        GlobeRender globe, Vec3 centerEcef, double nearRadius, double farRadius)
    {
        _retiredKeys.Clear();
        double nearCutoff = nearRadius + NearTileSizeMeters * 0.85;
        double farCutoff = farRadius + FarTileSizeMeters * 0.85;

        RetireDictionaryKeys(_activeTiles, globe, centerEcef, nearCutoff, farCutoff, farRadius, _retiredKeys);
        for (int i = 0; i < _retiredKeys.Count; i++)
        {
            TileKey key = _retiredKeys[i];
            if (_activeTiles.Remove(key, out List<GlobePuff>? puffs))
            {
                for (int j = 0; j < puffs.Count; j++)
                {
                    MeshInstance3D node = puffs[j].Node;
                    node.Visible = false;
                    _puffPool.Push(node);
                }
            }
        }

        _retiredKeys.Clear();
        RetireDictionaryKeys(_activeRegionalTiles, globe, centerEcef, nearCutoff, farCutoff, farRadius, _retiredKeys);
        for (int i = 0; i < _retiredKeys.Count; i++)
        {
            TileKey key = _retiredKeys[i];
            if (_activeRegionalTiles.Remove(key, out GlobeRegionalTile tile))
            {
                tile.Node.Visible = false;
                _regionalTilePool.Push(tile.Node);
            }
        }
    }

    private static void RetireDictionaryKeys<T>(
        Dictionary<TileKey, T> map,
        GlobeRender globe,
        Vec3 centerEcef,
        double nearCutoff,
        double farCutoff,
        double farRadius,
        List<TileKey> retired)
    {
        foreach (TileKey key in map.Keys)
        {
            if (key.Tier == 1 && farRadius <= 0.0)
            {
                retired.Add(key);
                continue;
            }

            double tileSize = key.Tier == 0 ? NearTileSizeMeters : FarTileSizeMeters;
            double cutoff = key.Tier == 0 ? nearCutoff : farCutoff;
            double tileEast = (key.Tx + 0.5) * tileSize;
            double tileNorth = (key.Ty + 0.5) * tileSize;
            if (!TrySurfaceOrigin(globe, tileEast, tileNorth, out Vec3 tileEcef)
                || (tileEcef - centerEcef).Length > cutoff)
            {
                retired.Add(key);
            }
        }
    }

    private void EnsureTierTiles(
        GlobeRender globe,
        double centerEast,
        double centerNorth,
        Vec3 centerEcef,
        double tileSize,
        int tier,
        double loadRadius)
    {
        double halfDiag = tileSize * 0.85;
        double cutoff = loadRadius + halfDiag;
        // Pad grid span by 1.25 to compensate for UTM scale distortion (k <= 1.22 in Europe).
        int span = (int)Math.Ceiling(cutoff * 1.25 / tileSize);
        long centerTx = (long)Math.Floor(centerEast / tileSize);
        long centerTy = (long)Math.Floor(centerNorth / tileSize);

        for (long ty = centerTy - span; ty <= centerTy + span; ty++)
        {
            for (long tx = centerTx - span; tx <= centerTx + span; tx++)
            {
                var key = new TileKey(tx, ty, tier);
                if (_regionalClouds)
                {
                    if (_activeRegionalTiles.ContainsKey(key))
                    {
                        continue;
                    }
                }
                else if (_activeTiles.ContainsKey(key))
                {
                    continue;
                }

                double tileCenterE = (tx + 0.5) * tileSize;
                double tileCenterN = (ty + 0.5) * tileSize;
                if (!TrySurfaceOrigin(globe, tileCenterE, tileCenterN, out Vec3 tileOrigin))
                {
                    continue;
                }

                if ((tileOrigin - centerEcef).Length > cutoff)
                {
                    continue;
                }

                if (_regionalClouds && _weather is not null)
                {
                    GlobeRegionalTile regionalTile = BuildRegionalGlobeTile(globe, key, tileSize, _weather);
                    _activeRegionalTiles.Add(key, regionalTile);
                }
                else
                {
                    List<GlobePuff> puffs = BuildGlobeTile(globe, key, tileSize);
                    _activeTiles.Add(key, puffs);
                }
            }
        }
    }

    private GlobeRegionalTile BuildRegionalGlobeTile(
        GlobeRender globe,
        TileKey key,
        double tileSize,
        WeatherPreset weather)
    {
        int baseLow = key.Tier == 0 ? 22 : 12;
        int baseMid = key.Tier == 0 ? 10 : 5;
        int baseHigh = key.Tier == 0 ? 6 : 3;
        int lowSlots = Math.Max(1, (int)Math.Round(baseLow * _detailScale));
        int midSlots = Math.Max(1, (int)Math.Round(baseMid * _detailScale));
        int highSlots = Math.Max(1, (int)Math.Round(baseHigh * _detailScale));
        int totalSlots = lowSlots + midSlots + highSlots;
        ShaderMaterial material = key.Tier == 0 ? _nearMaterial! : _farMaterial!;

        double originE = _origin?.Easting ?? 0.0;
        double originN = _origin?.Northing ?? 0.0;
        Frame tileAnchor = globe.SurfaceAt((key.Tx + 0.5) * tileSize, (key.Ty + 0.5) * tileSize);

        ulong baseSeed = HashTile(key.Tx, key.Ty, key.Tier);
        _regionalScratch.Clear();

        for (int i = 0; i < totalSlots; i++)
        {
            ulong seed = SplitMix64(baseSeed ^ unchecked((ulong)(i + 1) * 0x9E3779B97F4A7C15UL));
            double u = NextUnit(ref seed);
            double v = NextUnit(ref seed);
            double altT = NextUnit(ref seed);
            double sizeT = NextUnit(ref seed);
            double threshold = NextUnit(ref seed);

            double east = (key.Tx + u) * tileSize;
            double north = (key.Ty + v) * tileSize;
            Geodetic geo = Unproject(originE + east, originN + north, 0.0);
            WeatherSample sample = weather.SampleAt(
                geo.Latitude / Degrees,
                geo.Longitude / Degrees,
                1_500.0,
                0.0,
                0.0);

            int band = i < lowSlots ? 0 : (i < lowSlots + midSlots ? 1 : 2);
            CloudLayerSpec layer = band switch
            {
                0 => sample.LowCloud,
                1 => sample.MidCloud,
                _ => sample.HighCloud,
            };

            WeatherVisualParams.ComputeCloudAppearance(
                in sample, in layer, threshold,
                out double tr, out double tg, out double tb,
                out double alphaScale, out double sizeScale);
            if (alphaScale <= 0.02)
            {
                continue;
            }

            double layerSpan = Math.Max(220.0, layer.TopMslM - layer.BaseMslM);
            double altMsl = layer.BaseMslM + layerSpan * altT;

            (float minSize, float maxSize) = (key.Tier, band) switch
            {
                (0, 0) => (950.0f, 2_250.0f),
                (0, 1) => (1_200.0f, 2_700.0f),
                (0, _) => (1_500.0f, 3_300.0f),
                (_, 0) => (2_600.0f, 5_400.0f),
                (_, 1) => (3_200.0f, 6_400.0f),
                (_, _) => (4_000.0f, 7_600.0f),
            };
            float size = (minSize + (maxSize - minSize) * (float)sizeT) * (float)sizeScale;
            float yAspect = band == 2 ? 0.36f : (layer.IsStormCell ? 0.74f : 0.56f);

            Frame surface = globe.SurfaceAt(east, north);
            Vec3 centerEcef = surface.ToEcef(new Vec3(0.0, 0.0, altMsl));

            int puffCount = key.Tier == 0
                ? 2 + (int)(NextUnit(ref seed) * 3.0)
                : 1 + (int)(NextUnit(ref seed) * 2.0);
            if (puffCount > 4) puffCount = 4;

            var color = new Color((float)tr, (float)tg, (float)tb, (float)alphaScale);
            for (int p = 0; p < puffCount; p++)
            {
                double ox = (NextUnit(ref seed) * 0.90 - 0.45) * size;
                double oy = (NextUnit(ref seed) * 0.24 - 0.10) * size * (band == 2 ? 0.45 : 1.0);
                double oz = (NextUnit(ref seed) * 0.90 - 0.45) * size;
                float puffScale = size * (0.65f + 0.35f * (float)NextUnit(ref seed));

                Vec3 puffEcef = centerEcef
                    + surface.East * ox
                    + surface.North * (-oz)
                    + surface.Up * oy;
                Vector3 localPos = SimBridge.ToGodot(tileAnchor.ToLocal(puffEcef));
                Vector3 scale = new(puffScale / TextureSize, puffScale * yAspect / TextureSize, 1.0f);
                _regionalScratch.Add(new RegionalPuffData(localPos, scale, color));
            }
        }

        MultiMeshInstance3D node = RentRegionalTileNode(material, tileSize, _regionalScratch);
        node.GlobalTransform = globe.MeshTransform(tileAnchor);
        return new GlobeRegionalTile(node, tileAnchor);
    }

    private MultiMeshInstance3D RentRegionalTileNode(
        ShaderMaterial material,
        double tileSize,
        List<RegionalPuffData> puffs)
    {
        MultiMeshInstance3D node;
        MultiMesh multiMesh;
        if (_regionalTilePool.Count > 0)
        {
            node = _regionalTilePool.Pop();
            multiMesh = node.Multimesh;
            node.MaterialOverride = material;
            node.Visible = puffs.Count > 0;
        }
        else
        {
            multiMesh = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                UseColors = true,
                Mesh = _quad,
            };
            float ext = (float)tileSize * 1.4f;
            node = new MultiMeshInstance3D
            {
                Multimesh = multiMesh,
                MaterialOverride = material,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                TopLevel = true,
                CustomAabb = new Aabb(new Vector3(-ext, -2_000.0f, -ext), new Vector3(ext * 2.0f, 18_000.0f, ext * 2.0f)),
                ExtraCullMargin = 4_000.0f,
                Visible = puffs.Count > 0,
            };
            AddChild(node);
        }

        multiMesh.InstanceCount = puffs.Count;
        for (int i = 0; i < puffs.Count; i++)
        {
            RegionalPuffData p = puffs[i];
            multiMesh.SetInstanceTransform(i, new Transform3D(Basis.Identity.Scaled(p.Scale), p.LocalPos));
            multiMesh.SetInstanceColor(i, p.Modulate);
        }

        return node;
    }

    private List<GlobePuff> BuildGlobeTile(GlobeRender globe, TileKey key, double tileSize)
    {
        int baseCount = key.Tier == 0 ? _profile.NearCloudsPerTile : _profile.FarCloudsPerTile;
        int count = Math.Max(1, (int)Math.Round(baseCount * _detailScale));
        float minSize = key.Tier == 0 ? _profile.NearMinSize : _profile.FarMinSize;
        float maxSize = key.Tier == 0 ? _profile.NearMaxSize : _profile.FarMaxSize;
        ShaderMaterial material = key.Tier == 0 ? _nearMaterial! : _farMaterial!;

        ulong seed = HashTile(key.Tx, key.Ty, key.Tier);
        var puffs = new List<GlobePuff>(count * 3);

        for (int i = 0; i < count; i++)
        {
            double u = NextUnit(ref seed);
            double v = NextUnit(ref seed);
            double altT = NextUnit(ref seed);
            double sizeT = NextUnit(ref seed);

            double east = (key.Tx + u) * tileSize;
            double north = (key.Ty + v) * tileSize;
            double altMsl = _profile.MinAltitudeMsl
                + (_profile.MaxAltitudeMsl - _profile.MinAltitudeMsl) * altT;
            float size = minSize + (maxSize - minSize) * (float)sizeT;

            Frame surface = globe.SurfaceAt(east, north);
            Vec3 centerEcef = surface.ToEcef(new Vec3(0.0, 0.0, altMsl));

            int puffCount = key.Tier == 0
                ? 2 + (int)(NextUnit(ref seed) * 3.0) // 2..4
                : 1 + (int)(NextUnit(ref seed) * 2.0); // 1..2
            if (puffCount > 4) puffCount = 4;

            for (int p = 0; p < puffCount; p++)
            {
                double ox = (NextUnit(ref seed) * 0.90 - 0.45) * size;
                double oy = (NextUnit(ref seed) * 0.26 - 0.10) * size;
                double oz = (NextUnit(ref seed) * 0.90 - 0.45) * size;
                float puffScale = size * (0.65f + 0.35f * (float)NextUnit(ref seed));

                Vec3 puffEcef = centerEcef
                    + surface.East * ox
                    + surface.North * (-oz)
                    + surface.Up * oy;

                MeshInstance3D puffMesh = RentPuffNode(material, puffScale);
                puffs.Add(new GlobePuff(puffMesh, puffEcef));
            }
        }

        return puffs;
    }

    private void BuildFlatRegionalClouds(
        QuadMesh quad,
        ShaderMaterial material,
        WeatherPreset weather,
        TerrainOrigin? origin)
    {
        double originE = origin?.Easting ?? 0.0;
        double originN = origin?.Northing ?? 0.0;
        const int lowSlots = 180;
        const int midSlots = 80;
        const int highSlots = 40;
        const int totalSlots = lowSlots + midSlots + highSlots;

        _regionalScratch.Clear();
        for (int i = 0; i < totalSlots; i++)
        {
            ulong seed = SplitMix64(19440606UL ^ unchecked((ulong)(i + 1) * 0x9E3779B97F4A7C15UL));
            double eastLocal = (NextUnit(ref seed) * 2.0 - 1.0) * 24_000.0;
            double northLocal = (NextUnit(ref seed) * 2.0 - 1.0) * 24_000.0;
            double altT = NextUnit(ref seed);
            double sizeT = NextUnit(ref seed);
            double threshold = NextUnit(ref seed);

            Geodetic geo = Unproject(originE + eastLocal, originN + northLocal, 0.0);
            WeatherSample sample = weather.SampleAt(
                geo.Latitude / Degrees,
                geo.Longitude / Degrees,
                1_500.0,
                0.0,
                0.0);

            int band = i < lowSlots ? 0 : (i < lowSlots + midSlots ? 1 : 2);
            CloudLayerSpec layer = band switch
            {
                0 => sample.LowCloud,
                1 => sample.MidCloud,
                _ => sample.HighCloud,
            };

            WeatherVisualParams.ComputeCloudAppearance(
                in sample, in layer, threshold,
                out double tr, out double tg, out double tb,
                out double alphaScale, out double sizeScale);
            if (alphaScale <= 0.02)
            {
                continue;
            }

            double layerSpan = Math.Max(220.0, layer.TopMslM - layer.BaseMslM);
            float altMsl = (float)(layer.BaseMslM + layerSpan * altT);
            float baseSize = (850.0f + 1_350.0f * (float)sizeT) * (float)sizeScale;
            float yAspect = band == 2 ? 0.36f : 0.54f;
            var center = new Vector3((float)eastLocal, altMsl, -(float)northLocal);
            var color = new Color((float)tr, (float)tg, (float)tb, (float)alphaScale);

            int puffCount = 2 + (int)(NextUnit(ref seed) * 3.0);
            if (puffCount > 4) puffCount = 4;
            for (int p = 0; p < puffCount; p++)
            {
                float ox = ((float)NextUnit(ref seed) * 0.90f - 0.45f) * baseSize;
                float oy = ((float)NextUnit(ref seed) * 0.24f - 0.10f) * baseSize * (band == 2 ? 0.45f : 1.0f);
                float oz = ((float)NextUnit(ref seed) * 0.90f - 0.45f) * baseSize;
                float puff = baseSize * (0.65f + 0.35f * (float)NextUnit(ref seed));

                Vector3 pos = center + new Vector3(ox, oy, oz);
                Vector3 scale = new(puff / TextureSize, puff * yAspect / TextureSize, 1.0f);
                _regionalScratch.Add(new RegionalPuffData(pos, scale, color));
            }
        }

        if (_regionalScratch.Count == 0)
        {
            return;
        }

        var multiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            Mesh = quad,
            InstanceCount = _regionalScratch.Count,
        };
        for (int i = 0; i < _regionalScratch.Count; i++)
        {
            RegionalPuffData p = _regionalScratch[i];
            multiMesh.SetInstanceTransform(i, new Transform3D(Basis.Identity.Scaled(p.Scale), p.LocalPos));
            multiMesh.SetInstanceColor(i, p.Modulate);
        }

        var node = new MultiMeshInstance3D
        {
            Name = "FlatRegionalClouds",
            Multimesh = multiMesh,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = new Aabb(new Vector3(-30_000f, -1_000f, -30_000f), new Vector3(60_000f, 18_000f, 60_000f)),
        };
        AddChild(node);
    }

    private MeshInstance3D RentPuffNode(ShaderMaterial material, float puffScale)
    {
        MeshInstance3D node;
        if (_puffPool.Count > 0)
        {
            node = _puffPool.Pop();
            node.MaterialOverride = material;
            node.Visible = true;
        }
        else
        {
            node = new MeshInstance3D
            {
                Mesh = _quad,
                MaterialOverride = material,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            };
            AddChild(node);
        }

        node.Scale = new Vector3(puffScale / TextureSize, puffScale * 0.62f / TextureSize, 1.0f);
        return node;
    }

    private static bool TrySurfaceOrigin(GlobeRender globe, double east, double north, out Vec3 origin)
    {
        try
        {
            origin = globe.SurfaceAt(east, north).Origin;
            return true;
        }
        catch (ArgumentOutOfRangeException)
        {
            origin = default;
            return false;
        }
    }

    private static CloudProfile ProfileFor(WeatherPreset? weather)
    {
        if (HasSpatialOrLayeredClouds(weather))
        {
            return new CloudProfile(
                NearCloudsPerTile: 38,
                FarCloudsPerTile: 20,
                MinAltitudeMsl: 650.0f,
                MaxAltitudeMsl: 7_500.0f,
                NearMinSize: 950.0f,
                NearMaxSize: 2_600.0f,
                FarMinSize: 2_600.0f,
                FarMaxSize: 6_000.0f,
                TintScale: 1.00f,
                Alpha: 0.94f);
        }

        string name = weather?.Name ?? "calm";
        return name.ToLowerInvariant() switch
        {
            "stormy" => new CloudProfile(
                NearCloudsPerTile: 38,
                FarCloudsPerTile: 22,
                MinAltitudeMsl: 1_100.0f,
                MaxAltitudeMsl: 2_450.0f,
                NearMinSize: 1_250.0f,
                NearMaxSize: 2_900.0f,
                FarMinSize: 3_200.0f,
                FarMaxSize: 6_400.0f,
                TintScale: 0.72f,
                Alpha: 0.96f),
            "gusty" => new CloudProfile(
                NearCloudsPerTile: 28,
                FarCloudsPerTile: 18,
                MinAltitudeMsl: 1_300.0f,
                MaxAltitudeMsl: 2_850.0f,
                NearMinSize: 900.0f,
                NearMaxSize: 2_250.0f,
                FarMinSize: 2_800.0f,
                FarMaxSize: 5_600.0f,
                TintScale: 0.92f,
                Alpha: 0.93f),
            "breezy" => new CloudProfile(
                NearCloudsPerTile: 22,
                FarCloudsPerTile: 15,
                MinAltitudeMsl: 1_450.0f,
                MaxAltitudeMsl: 3_050.0f,
                NearMinSize: 800.0f,
                NearMaxSize: 2_050.0f,
                FarMinSize: 2_600.0f,
                FarMaxSize: 5_200.0f,
                TintScale: 1.00f,
                Alpha: 0.92f),
            _ => new CloudProfile(
                NearCloudsPerTile: 18,
                FarCloudsPerTile: 12,
                MinAltitudeMsl: 1_500.0f,
                MaxAltitudeMsl: 3_100.0f,
                NearMinSize: 750.0f,
                NearMaxSize: 1_900.0f,
                FarMinSize: 2_400.0f,
                FarMaxSize: 4_800.0f,
                TintScale: 1.00f,
                Alpha: 0.90f),
        };
    }

    private static ulong HashTile(long tx, long ty, int tier)
    {
        ulong h = 0x9E3779B97F4A7C15UL ^ (ulong)tier * 0xBF58476D1CE4E5B9UL;
        h = SplitMix64(h ^ unchecked((ulong)tx));
        h = SplitMix64(h ^ unchecked((ulong)ty * 0x94D049BB133111EBUL));
        return h == 0 ? 19440606UL : h;
    }

    private static ulong SplitMix64(ulong x)
    {
        x += 0x9E3779B97F4A7C15UL;
        x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9UL;
        x = (x ^ (x >> 27)) * 0x94D049BB133111EBUL;
        return x ^ (x >> 31);
    }

    private static double NextUnit(ref ulong state)
    {
        state = SplitMix64(state);
        return (state >> 11) * (1.0 / (1UL << 53));
    }

    private static ShaderMaterial BuildMaterial(
        Texture2D texture, Color modulate, SkyAtmosphereState state, Vector3 sunDir, bool useVertexColor)
    {
        var material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/cloud_billboard.gdshader"),
        };
        material.SetShaderParameter(ParamCloudTex, texture);
        material.SetShaderParameter(ParamCloudTint, new Color(modulate.R, modulate.G, modulate.B, 1.0f));
        material.SetShaderParameter(ParamCloudAlpha, modulate.A);
        material.SetShaderParameter(ParamSunDirection, sunDir);
        material.SetShaderParameter(ParamSunColor, SkyAtmosphereApplier.ToColor(state.DirectionalLightColor));
        material.SetShaderParameter(ParamSunDiscColor, SkyAtmosphereApplier.ToColor(state.SunDiscColor));
        material.SetShaderParameter(ParamSunEnergy, state.DirectionalLightEnergy);
        material.SetShaderParameter(ParamSkyTop, SkyAtmosphereApplier.ToColor(state.SkyTopColor));
        material.SetShaderParameter(ParamSkyHorizon, SkyAtmosphereApplier.ToColor(state.SkyHorizonColor));
        material.SetShaderParameter(ParamSkySolarHorizon, SkyAtmosphereApplier.ToColor(state.SkySolarHorizonColor));
        material.SetShaderParameter(ParamSkyAntiSolarHorizon, SkyAtmosphereApplier.ToColor(state.SkyAntiSolarHorizonColor));
        material.SetShaderParameter(ParamLowSunWeight, state.LowSunFactor * (1.0f - state.NightFactor));
        material.SetShaderParameter(ParamOvercastWeight, state.OvercastFactor);
        material.SetShaderParameter(ParamFogLightColor, SkyAtmosphereApplier.ToColor(state.FogLightColor));
        material.SetShaderParameter(ParamLightningFlash, state.LightningFlash);
        material.SetShaderParameter(ParamUseVertexColor, useVertexColor);

        CloudLightingModel.NightCloudLightingParams initialNight =
            CloudLightingModel.EvaluateNightCloudLighting(
                sunElevationDeg: state.SunElevationDegrees,
                moonDirection: SkyAtmosphereModel.CurrentMoonDirection,
                moonIllumination: state.MoonIllumination > 0.0f
                    ? state.MoonIllumination
                    : SkyAtmosphereModel.CurrentMoonIllumination,
                auroraStrength: AuroraSkyModel.Current.Strength,
                overcastWeight: state.OvercastFactor,
                lightningFlash: state.LightningFlash);
        if (initialNight.Active)
        {
            Vector3 initialMoonDir = new(initialNight.MoonDirX, initialNight.MoonDirY, initialNight.MoonDirZ);
            ApplyNightToMaterial(
                material, in initialNight, initialMoonDir,
                writeNightWeight: true,
                writeMoonDir: true,
                writeMoonIllum: true,
                writeMoonSilver: true,
                writeAurora: true,
                writeLightning: true);
        }
        else
        {
            ApplyInactiveNightToMaterial(material);
        }

        return material;
    }

    private void AddCloud(
        QuadMesh quad, ShaderMaterial material, Vector3 center, float size, RandomNumberGenerator random)
    {
        int puffs = random.RandiRange(2, 4);
        for (int i = 0; i < puffs; i++)
        {
            var puffMesh = new MeshInstance3D
            {
                Mesh = quad,
                MaterialOverride = material,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                Position = center + new Vector3(
                    random.RandfRange(-0.45f, 0.45f) * size,
                    random.RandfRange(-0.10f, 0.16f) * size,
                    random.RandfRange(-0.45f, 0.45f) * size),
            };

            float puff = size * random.RandfRange(0.65f, 1.0f);
            puffMesh.Scale = new Vector3(puff / TextureSize, puff * 0.62f / TextureSize, 1.0f);
            int flatIndex = _flatPuffs.Count;
            int threshold = Math.Clamp((int)Math.Round(16.0 * Math.Min(_detailScale, 1.0)), 1, 16);
            puffMesh.Visible = (flatIndex & 15) < threshold;
            _flatPuffs.Add(puffMesh);
            AddChild(puffMesh);
        }
    }

    private static Texture2D BuildTexture()
    {
        var noise = new FastNoiseLite
        {
            NoiseType = FastNoiseLite.NoiseTypeEnum.SimplexSmooth,
            Seed = 1944,
            Frequency = 0.018f,
            FractalType = FastNoiseLite.FractalTypeEnum.Fbm,
            FractalOctaves = 4,
        };

        Image image = Image.CreateEmpty(TextureSize, TextureSize, false, Image.Format.Rgba8);
        for (int y = 0; y < TextureSize; y++)
        {
            for (int x = 0; x < TextureSize; x++)
            {
                float n = noise.GetNoise2D(x, y) * 0.5f + 0.5f;
                float alpha = Mathf.SmoothStep(0.48f, 0.78f, n);

                float dx = (x + 0.5f) / TextureSize * 2.0f - 1.0f;
                float dy = (y + 0.5f) / TextureSize * 2.0f - 1.0f;
                float radial = Mathf.Clamp(1.0f - Mathf.Sqrt(dx * dx + dy * dy), 0.0f, 1.0f);
                alpha *= radial * radial;

                image.SetPixel(x, y, new Color(1.0f, 1.0f, 1.0f, alpha));
            }
        }

        image.GenerateMipmaps();
        return ImageTexture.CreateFromImage(image);
    }
}
