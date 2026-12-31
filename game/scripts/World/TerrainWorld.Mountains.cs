using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

public sealed partial class TerrainWorld : Node3D
{
    private const int MaxMountainZones = MountainLithologyCatalog.MaxActiveShaderZones;
    private const double MountainZoneSearchRadiusMeters = 150_000.0;

    private static readonly string[] RockCliffDetailPaths =
    [
        "res://assets/terrain/rock/rock_cliff_detail.png",
        "res://assets/terrain/rock/rock_cliff_limestone_detail.png",
        "res://assets/terrain/rock/rock_cliff_gneiss_detail.png",
        "res://assets/terrain/rock/rock_cliff_arid_detail.png",
    ];

    private static readonly string[] RockCliffNormalPaths =
    [
        "res://assets/terrain/rock/rock_cliff_normal.png",
        "res://assets/terrain/rock/rock_cliff_limestone_normal.png",
        "res://assets/terrain/rock/rock_cliff_gneiss_normal.png",
        "res://assets/terrain/rock/rock_cliff_arid_normal.png",
    ];

    private static readonly string[] RockScreeDetailPaths =
    [
        "res://assets/terrain/rock/rock_scree_detail.png",
        "res://assets/terrain/rock/rock_scree_calcareous_detail.png",
    ];

    private static readonly string[] RockScreeNormalPaths =
    [
        "res://assets/terrain/rock/rock_scree_normal.png",
        "res://assets/terrain/rock/rock_scree_calcareous_normal.png",
    ];

    private static Texture2DArray? _cachedRockCliffDetailArr;
    private static Texture2DArray? _cachedRockCliffNormalArr;
    private static Texture2DArray? _cachedRockScreeDetailArr;
    private static Texture2DArray? _cachedRockScreeNormalArr;
    private static bool _rockAtlasLoadAttempted;
    private static MountainLithologyCatalog? _sharedMountainLithology;
    private static bool _sharedMountainLithologyLoaded;

    private MountainLithologyCatalog? _mountainLithology;
    private bool _mountainLithologyLoaded;

    private readonly MountainLithologyCatalog.LithologyZone[] _mtnZoneScratch =
        new MountainLithologyCatalog.LithologyZone[MaxMountainZones];
    private readonly Vector4[] _mtnZoneGeom = new Vector4[MaxMountainZones];
    private readonly Vector4[] _mtnZoneShape = new Vector4[MaxMountainZones];
    private readonly Vector4[] _mtnZoneAlbedo = new Vector4[MaxMountainZones];
    private readonly Vector4[] _mtnZoneCrevice = new Vector4[MaxMountainZones];
    private readonly Vector4[] _mtnZoneScree = new Vector4[MaxMountainZones];
    private readonly Vector4[] _mtnZoneArch = new Vector4[MaxMountainZones];
    private readonly Vector4[] _mtnZoneEnv = new Vector4[MaxMountainZones];

    private int _lastMtnZoneCount = -1;
    private double _lastMtnFocusE = double.NaN;
    private double _lastMtnFocusN = double.NaN;
    private double _lastMtnOriginE = double.NaN;
    private double _lastMtnOriginN = double.NaN;
    private float _lastMtnPomEnabled = -1.0f;

    private static readonly StringName ParamMtnZoneCount = new("mtn_zone_count");
    private static readonly StringName ParamMtnZoneGeom = new("mtn_zone_geom");
    private static readonly StringName ParamMtnZoneShape = new("mtn_zone_shape");
    private static readonly StringName ParamMtnZoneAlbedo = new("mtn_zone_albedo");
    private static readonly StringName ParamMtnZoneCrevice = new("mtn_zone_crevice");
    private static readonly StringName ParamMtnZoneScree = new("mtn_zone_scree");
    private static readonly StringName ParamMtnZoneArch = new("mtn_zone_arch");
    private static readonly StringName ParamMtnZoneEnv = new("mtn_zone_env");
    private static readonly StringName ParamRockPomEnabled = new("rock_pom_enabled");

    internal static MountainLithologyCatalog? GetSharedMountainLithology()
    {
        if (!_sharedMountainLithologyLoaded)
        {
            _sharedMountainLithologyLoaded = true;
            const string path = "res://assets/terrain/rock/mountain_lithology.json";
            if (FileAccess.FileExists(path))
            {
                try
                {
                    _sharedMountainLithology = MountainLithologyCatalog.FromJson(FileAccess.GetFileAsString(path));
                    GD.Print($"Terrain: loaded {_sharedMountainLithology.ZoneCount} regional mountain lithology zones");
                }
                catch (Exception error)
                {
                    GD.PushWarning($"Terrain: failed to load {path}: {error.Message}");
                }
            }
        }

        return _sharedMountainLithology;
    }

    internal static bool TryGetRockCliffAtlas(out Texture2DArray? detailArr, out Texture2DArray? normalArr)
    {
        if (DisplayServer.GetName() == "headless")
        {
            detailArr = null;
            normalArr = null;
            return false;
        }

        EnsureRockAtlasLoaded();
        detailArr = _cachedRockCliffDetailArr;
        normalArr = _cachedRockCliffNormalArr;
        return detailArr is not null && normalArr is not null;
    }

    private void EnsureMountainLithologyLoaded()
    {
        if (_mountainLithologyLoaded)
            return;
        _mountainLithologyLoaded = true;
        if (_map is not null && string.Equals(_map.Meta.Crs, AirfieldCatalog.SolomonsCrs, StringComparison.OrdinalIgnoreCase))
        {
            const string path = "res://assets/terrain/rock/mountain_lithology.json";
            if (FileAccess.FileExists(path))
            {
                try
                {
                    _mountainLithology = MountainLithologyCatalog.FromJson(
                        FileAccess.GetFileAsString(path),
                        _map.Meta.Origin.Easting,
                        _map.Meta.Origin.Northing,
                        _map.Meta.Crs);
                    GD.Print($"Terrain: loaded {_mountainLithology.ZoneCount} regional mountain lithology zones ({_map.Meta.Crs})");
                    return;
                }
                catch (Exception error)
                {
                    GD.PushWarning($"Terrain: failed to load {path} for {_map.Meta.Crs}: {error.Message}");
                }
            }
        }

        _mountainLithology = GetSharedMountainLithology();
    }

    private void ApplyMountainDefaultProfile(ShaderMaterial material)
    {
        EnsureMountainLithologyLoaded();
        MountainLithologyCatalog.LithologyProfile p =
            _mountainLithology?.DefaultProfile ?? MountainLithologyCatalog.FallbackAlpineProfile;

        material.SetShaderParameter("mtn_def_albedo",
            new Vector4((float)p.BaseR, (float)p.BaseG, (float)p.BaseB, (float)p.StrataStrength));
        material.SetShaderParameter("mtn_def_crevice",
            new Vector4((float)p.CreviceR, (float)p.CreviceG, (float)p.CreviceB, (float)p.StrataDip));
        material.SetShaderParameter("mtn_def_scree",
            new Vector4((float)p.ScreeR, (float)p.ScreeG, (float)p.ScreeB, (float)p.WaterStreakIntensity));
        material.SetShaderParameter("mtn_def_arch",
            new Vector4((float)p.WeightGranite, (float)p.WeightLimestone,
                (float)p.WeightDarkGneiss, (float)p.WeightAridSedimentary));
        material.SetShaderParameter("mtn_def_env",
            new Vector4((float)p.SnowShedSinSlope, (float)p.TreelineElevMeters,
                (float)p.KrummholzSpanMeters, (float)p.ScreeBoost));
    }

    private void ApplyMountainLithologyUniforms(bool force = false)
    {
        if (_material is null)
            return;

        float pomEnabled = GameSettings.GraphicsQuality == GraphicsQualityPreset.Low ? 0.0f : 1.0f;
        if (force || pomEnabled != _lastMtnPomEnabled)
        {
            _lastMtnPomEnabled = pomEnabled;
            _material.SetShaderParameter(ParamRockPomEnabled, pomEnabled);
        }

        EnsureMountainLithologyLoaded();
        if (_mountainLithology is null)
            return;

        double oe = _renderOrigin?.East ?? 0.0;
        double on = _renderOrigin?.North ?? 0.0;
        double fe = _focus.X;
        double fn = -_focus.Z;
        if (!force
            && _lastMtnZoneCount >= 0
            && oe == _lastMtnOriginE && on == _lastMtnOriginN
            && Math.Abs(fe - _lastMtnFocusE) < 4000.0
            && Math.Abs(fn - _lastMtnFocusN) < 4000.0)
        {
            return;
        }

        _lastMtnFocusE = fe;
        _lastMtnFocusN = fn;
        _lastMtnOriginE = oe;
        _lastMtnOriginN = on;

        int count = _mountainLithology.SelectActiveZones(
            fe, fn, MountainZoneSearchRadiusMeters, _mtnZoneScratch);
        if (count == 0 && _lastMtnZoneCount == 0 && !force)
            return;

        _lastMtnZoneCount = count;
        for (int i = 0; i < count; i++)
        {
            ref readonly MountainLithologyCatalog.LithologyZone z = ref _mtnZoneScratch[i];
            MountainLithologyCatalog.LithologyProfile p = z.Profile;
            // Render-space center matching terrain_common.gdshaderinc source_pos = (East - oe, -(North - on)).
            _mtnZoneGeom[i] = new Vector4(
                (float)(z.CenterEast - oe),
                (float)-(z.CenterNorth - on),
                (float)(1.0 / z.RadiusEastMeters),
                (float)(1.0 / z.RadiusNorthMeters));
            _mtnZoneShape[i] = new Vector4(
                (float)z.CosRotation,
                (float)z.SinRotation,
                (float)z.InnerFalloffFraction,
                (float)MountainLithologyCatalog.PriorityWeight(z.Priority));
            _mtnZoneAlbedo[i] = new Vector4((float)p.BaseR, (float)p.BaseG, (float)p.BaseB, (float)p.StrataStrength);
            _mtnZoneCrevice[i] = new Vector4((float)p.CreviceR, (float)p.CreviceG, (float)p.CreviceB, (float)p.StrataDip);
            _mtnZoneScree[i] = new Vector4((float)p.ScreeR, (float)p.ScreeG, (float)p.ScreeB, (float)p.WaterStreakIntensity);
            _mtnZoneArch[i] = new Vector4(
                (float)p.WeightGranite, (float)p.WeightLimestone,
                (float)p.WeightDarkGneiss, (float)p.WeightAridSedimentary);
            _mtnZoneEnv[i] = new Vector4(
                (float)p.SnowShedSinSlope, (float)p.TreelineElevMeters,
                (float)p.KrummholzSpanMeters, (float)p.ScreeBoost);
        }

        _material.SetShaderParameter(ParamMtnZoneCount, count);
        if (count > 0)
        {
            _material.SetShaderParameter(ParamMtnZoneGeom, _mtnZoneGeom);
            _material.SetShaderParameter(ParamMtnZoneShape, _mtnZoneShape);
            _material.SetShaderParameter(ParamMtnZoneAlbedo, _mtnZoneAlbedo);
            _material.SetShaderParameter(ParamMtnZoneCrevice, _mtnZoneCrevice);
            _material.SetShaderParameter(ParamMtnZoneScree, _mtnZoneScree);
            _material.SetShaderParameter(ParamMtnZoneArch, _mtnZoneArch);
            _material.SetShaderParameter(ParamMtnZoneEnv, _mtnZoneEnv);
        }
    }

    private static void EnsureRockAtlasLoaded()
    {
        if (_rockAtlasLoadAttempted)
            return;
        _rockAtlasLoadAttempted = true;
        _cachedRockCliffDetailArr = BuildCompressedTextureArray(RockCliffDetailPaths, "rock cliff detail");
        _cachedRockCliffNormalArr = BuildCompressedTextureArray(RockCliffNormalPaths, "rock cliff normal");
        _cachedRockScreeDetailArr = BuildCompressedTextureArray(RockScreeDetailPaths, "rock scree detail");
        _cachedRockScreeNormalArr = BuildCompressedTextureArray(RockScreeNormalPaths, "rock scree normal");
    }

    private static void ApplyMountainRockAtlas(ShaderMaterial material)
    {
        if (DisplayServer.GetName() == "headless")
            return;

        EnsureRockAtlasLoaded();

        if (_cachedRockCliffDetailArr is not null
            && _cachedRockCliffNormalArr is not null
            && _cachedRockScreeDetailArr is not null
            && _cachedRockScreeNormalArr is not null)
        {
            material.SetShaderParameter("rock_cliff_detail_arr", _cachedRockCliffDetailArr);
            material.SetShaderParameter("rock_cliff_normal_arr", _cachedRockCliffNormalArr);
            material.SetShaderParameter("rock_scree_detail_arr", _cachedRockScreeDetailArr);
            material.SetShaderParameter("rock_scree_normal_arr", _cachedRockScreeNormalArr);
            material.SetShaderParameter("rock_atlas_enabled", 1.0f);
        }
    }

    /// <summary>
    /// Packs imported GPU-compressed (BC7/BC5) textures into a <see cref="Texture2DArray"/>
    /// without decompressing whenever all layers share format, dimensions, and mipmaps,
    /// keeping total rock+scree atlas VRAM within 16 MiB.
    /// </summary>
    private static Texture2DArray? BuildCompressedTextureArray(string[] paths, string label)
    {
        var layers = new Godot.Collections.Array<Image>();
        var owned = new List<Image>(paths.Length);
        try
        {
            Image.Format? expectedFormat = null;
            int expectedW = 0, expectedH = 0;
            bool allMatchCompressed = true;

            for (int i = 0; i < paths.Length; i++)
            {
                Texture2D? tex = GD.Load<Texture2D>(paths[i]);
                if (tex is null)
                {
                    GD.PushWarning($"Terrain: missing {label} layer {paths[i]}");
                    return null;
                }
                Image? img = tex.GetImage();
                if (img is null)
                {
                    GD.PushWarning($"Terrain: failed reading image data for {paths[i]}");
                    return null;
                }
                owned.Add(img);
                if (i == 0)
                {
                    expectedFormat = img.GetFormat();
                    expectedW = img.GetWidth();
                    expectedH = img.GetHeight();
                    if (!img.HasMipmaps())
                        allMatchCompressed = false;
                }
                else if (img.GetFormat() != expectedFormat
                    || img.GetWidth() != expectedW
                    || img.GetHeight() != expectedH
                    || !img.HasMipmaps())
                {
                    allMatchCompressed = false;
                }
            }

            if (!allMatchCompressed)
            {
                for (int i = 0; i < owned.Count; i++)
                {
                    Image img = owned[i];
                    if (img.IsCompressed())
                        img.Decompress();
                    if (img.GetWidth() != expectedW || img.GetHeight() != expectedH)
                        img.Resize(expectedW, expectedH, Image.Interpolation.Bilinear);
                    if (img.GetFormat() != Image.Format.Rgba8)
                        img.Convert(Image.Format.Rgba8);
                    if (!img.HasMipmaps())
                        img.GenerateMipmaps();
                }
            }

            for (int i = 0; i < owned.Count; i++)
                layers.Add(owned[i]);

            var arr = new Texture2DArray();
            Error err = arr.CreateFromImages(layers);
            if (err != Error.Ok)
            {
                GD.PushWarning($"Terrain: failed to build {label} Texture2DArray ({err})");
                arr.Dispose();
                return null;
            }

            GD.Print($"Terrain: built {label} Texture2DArray ({owned.Count}x {expectedW}x{expectedH}, format={owned[0].GetFormat()})");
            return arr;
        }
        finally
        {
            for (int i = 0; i < owned.Count; i++)
                owned[i].Dispose();
        }
    }
}
