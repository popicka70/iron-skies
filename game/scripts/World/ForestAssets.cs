using System;
using System.Collections.Generic;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>One procedural tree species (spec 0017).</summary>
public sealed class ForestSpecies
{
    public string Id { get; set; } = "";
    public string Leaf { get; set; } = "broadleaf";
    public float Height { get; set; } = 24.0f;
    public float CrownWidth { get; set; } = 10.0f;
    public float TrunkRadius { get; set; } = 0.35f;
    public float TrunkFraction { get; set; } = 0.4f;
    public int Tiers { get; set; } = 4;
    public int Cards { get; set; } = 8;
    public int AtlasCell { get; set; }
    public float[] Palette { get; set; } = Array.Empty<float>();
}

/// <summary>
/// Procedural near volumetric meshes and mid 3-plane + top-cap billboards for
/// the six forest species (spec 0017). Geometry is generated at runtime by
/// MIT-licensed code; the leaf/impostor atlases are original in-house work
/// (LICENSE-ASSETS.md). Both near crowns and mid billboards share spherical
/// outward crown normals and matched vertical AO so the handover ring holds
/// consistent lighting and colour from every view angle.
/// </summary>
public sealed partial class ForestAssets
{
    public const int SpeciesCount = 6;
    public const int PoplarAtlasColumn = 6;

    // Cross-fade ranges shared between ForestAssets materials and ForestStreamer.
    public const float NearFadeStart = 380.0f;
    public const float NearFadeEnd = 520.0f;
    public const float MidHandoverStart = 1800.0f;
    public const float MidHandoverEnd = 2000.0f;

    internal static readonly StringName ParamForestPageStrength = "forest_page_strength";
    internal static readonly StringName ParamForestUnderstoryStrength = "forest_understory_strength";
    internal static readonly StringName ParamForestPageCenter = "forest_page_center";
    internal static readonly StringName ParamForestPageVisible = "forest_page_visible";
    internal static readonly StringName ParamForestPages = "forest_pages";

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
    };

    private sealed class SpeciesFile
    {
        public ForestSpecies[] Species { get; set; } = Array.Empty<ForestSpecies>();
    }

    private readonly List<ForestSpecies> _species = new();
    private Texture2D? _leafAtlas;
    private Texture2D? _impostorAtlas;
    private Texture2D? _leafWinterAtlas;
    private Texture2D? _impostorWinterAtlas;
    private ShaderMaterial? _trunkMaterial;
    private ShaderMaterial? _leafMaterial;
    private ShaderMaterial? _nearImpostorMaterial;
    private ShaderMaterial? _midImpostorMaterial;
    private ShaderMaterial? _shadowMaterial;

    private static readonly StringName ParamAlbedoTex = "albedo_tex";
    private static readonly StringName ParamAlphaScissor = "alpha_scissor";
    private static readonly StringName ParamWindDir = "wind_dir";
    private static readonly StringName ParamWindStrength = "wind_strength";
    private static readonly StringName ParamWindLean = "wind_lean";
    private static readonly StringName ParamWindTime = "wind_time";
    private static readonly StringName ParamSeasonMode = "season_mode";
    private static readonly StringName ParamAutumnAmount = "autumn_amount";
    private static readonly StringName ParamWinterAmount = "winter_amount";
    private static readonly StringName ParamFoliageDesat = "foliage_desaturate";
    private static readonly StringName ParamFoliageTint = "foliage_tint";
    private static readonly StringName ParamNightGain = "night_gain";
    private static readonly StringName ParamShadowFadeStart = "shadow_fade_start";
    private static readonly StringName ParamShadowFadeEnd = "shadow_fade_end";
    private static readonly StringName ParamShadowAlphaScissor = "shadow_alpha_scissor";
    private ArrayMesh?[] _nearLod0 = Array.Empty<ArrayMesh?>();
    private ArrayMesh?[] _nearImpostor = Array.Empty<ArrayMesh?>();
    private ArrayMesh?[] _mid = Array.Empty<ArrayMesh?>();
    private ArrayMesh? _poplarNearLod0;
    private ArrayMesh? _poplarNearImpostor;
    private ArrayMesh? _poplarMid;
    private ArrayMesh? _broadleafShadowProxy;
    private ArrayMesh? _coniferShadowProxy;
    private ArrayMesh? _poplarShadowProxy;
    private int _impostorColumns = SpeciesCount;
    private float _midHandoverEnd = MidHandoverEnd;

    public IReadOnlyList<ForestSpecies> Species => _species;
    public ShaderMaterial? TrunkMaterial => _trunkMaterial;
    public ShaderMaterial? LeafMaterial => _leafMaterial;
    public ShaderMaterial? NearImpostorMaterial => _nearImpostorMaterial;
    public ShaderMaterial? MidImpostorMaterial => _midImpostorMaterial;
    public ArrayMesh? PoplarNearLod0 => _poplarNearLod0;
    public ArrayMesh? PoplarNearImpostor => _poplarNearImpostor;
    public ArrayMesh? PoplarMid => _poplarMid;
    public ArrayMesh? BroadleafShadowProxy => _broadleafShadowProxy;
    public ArrayMesh? ConiferShadowProxy => _coniferShadowProxy;
    public ArrayMesh? PoplarShadowProxy => _poplarShadowProxy;

    public ArrayMesh? NearLod0(int species) =>
        species >= 0 && species < _nearLod0.Length ? _nearLod0[species] : null;

    public ArrayMesh? NearImpostor(int species) =>
        species >= 0 && species < _nearImpostor.Length ? _nearImpostor[species] : null;

    public ArrayMesh? Mid(int species) =>
        species >= 0 && species < _mid.Length ? _mid[species] : null;

    public void SetLodRanges(
        float nearFadeStart,
        float nearFadeEnd,
        float midHandoverStart,
        float midHandoverEnd)
    {
        _midHandoverEnd = midHandoverEnd;
        if (_trunkMaterial is not null)
        {
            _trunkMaterial.SetShaderParameter("fade_start", nearFadeStart);
            _trunkMaterial.SetShaderParameter("fade_end", nearFadeEnd);
        }

        if (_leafMaterial is not null)
        {
            _leafMaterial.SetShaderParameter("fade_start", nearFadeStart);
            _leafMaterial.SetShaderParameter("fade_end", nearFadeEnd);
        }

        if (_nearImpostorMaterial is not null)
        {
            _nearImpostorMaterial.SetShaderParameter("fade_in_start", nearFadeStart);
            _nearImpostorMaterial.SetShaderParameter("fade_in_end", nearFadeEnd);
            _nearImpostorMaterial.SetShaderParameter("fade_out_start", midHandoverStart);
            _nearImpostorMaterial.SetShaderParameter("fade_out_end", midHandoverEnd);
        }

        if (_midImpostorMaterial is not null)
        {
            _midImpostorMaterial.SetShaderParameter("fade_in_start", midHandoverStart);
            _midImpostorMaterial.SetShaderParameter("fade_in_end", midHandoverEnd);
        }
    }

    public void SetMidFarFade(float midRadius)
    {
        if (_midImpostorMaterial is null)
        {
            return;
        }

        _midImpostorMaterial.SetShaderParameter("fade_out_start", MathF.Max(_midHandoverEnd + 200.0f, midRadius - 600.0f));
        _midImpostorMaterial.SetShaderParameter("fade_out_end", midRadius);
    }

    public void SetLodDebug(bool enabled)
    {
        _trunkMaterial?.SetShaderParameter("lod_debug", enabled);
        _leafMaterial?.SetShaderParameter("lod_debug", enabled);
        _nearImpostorMaterial?.SetShaderParameter("lod_debug", enabled);
        _midImpostorMaterial?.SetShaderParameter("lod_debug", enabled);
    }

    public void SetSeason(ForestSeason season)
    {
        int mode = (int)season;
        float autumn = season == ForestSeason.Autumn ? 1.0f : 0.0f;
        float winter = season == ForestSeason.Winter ? 1.0f : 0.0f;

        if (season == ForestSeason.Winter)
        {
            _leafWinterAtlas ??= LoadPng("res://assets/forest/textures/leaf_winter_atlas.png");
            _impostorWinterAtlas ??= LoadPng("res://assets/forest/textures/impostor_winter_atlas.png");
        }

        Texture2D? leafTex = season == ForestSeason.Winter && _leafWinterAtlas is not null
            ? _leafWinterAtlas
            : _leafAtlas;
        Texture2D? impTex = season == ForestSeason.Winter && _impostorWinterAtlas is not null
            ? _impostorWinterAtlas
            : _impostorAtlas;

        if (_trunkMaterial is not null)
        {
            _trunkMaterial.SetShaderParameter(ParamSeasonMode, mode);
            _trunkMaterial.SetShaderParameter(ParamWinterAmount, winter);
        }

        if (_leafMaterial is not null)
        {
            if (leafTex is not null)
            {
                _leafMaterial.SetShaderParameter(ParamAlbedoTex, leafTex);
            }

            _leafMaterial.SetShaderParameter(ParamSeasonMode, mode);
            _leafMaterial.SetShaderParameter(ParamAutumnAmount, autumn);
            _leafMaterial.SetShaderParameter(ParamWinterAmount, winter);
        }

        if (_nearImpostorMaterial is not null)
        {
            if (impTex is not null)
            {
                _nearImpostorMaterial.SetShaderParameter(ParamAlbedoTex, impTex);
            }

            _nearImpostorMaterial.SetShaderParameter(ParamSeasonMode, mode);
            _nearImpostorMaterial.SetShaderParameter(ParamAutumnAmount, autumn);
            _nearImpostorMaterial.SetShaderParameter(ParamWinterAmount, winter);
            _nearImpostorMaterial.SetShaderParameter(ParamAlphaScissor,
                season == ForestSeason.Winter ? 0.36f : 0.38f);
        }

        if (_midImpostorMaterial is not null)
        {
            if (impTex is not null)
            {
                _midImpostorMaterial.SetShaderParameter(ParamAlbedoTex, impTex);
            }

            _midImpostorMaterial.SetShaderParameter(ParamSeasonMode, mode);
            _midImpostorMaterial.SetShaderParameter(ParamAutumnAmount, autumn);
            _midImpostorMaterial.SetShaderParameter(ParamWinterAmount, winter);
            _midImpostorMaterial.SetShaderParameter(ParamAlphaScissor,
                season == ForestSeason.Winter ? 0.26f : 0.28f);
        }
    }

    public void SetWind(in ForestWindState wind)
    {
        var dir = new Vector2(wind.WindDirX, wind.WindDirZ);
        if (_trunkMaterial is not null)
        {
            _trunkMaterial.SetShaderParameter(ParamWindDir, dir);
            _trunkMaterial.SetShaderParameter(ParamWindStrength, wind.NearWindStrength);
            _trunkMaterial.SetShaderParameter(ParamWindLean, wind.LeanStrength);
        }

        if (_leafMaterial is not null)
        {
            _leafMaterial.SetShaderParameter(ParamWindDir, dir);
            _leafMaterial.SetShaderParameter(ParamWindStrength, wind.NearWindStrength);
            _leafMaterial.SetShaderParameter(ParamWindLean, wind.LeanStrength);
        }

        if (_nearImpostorMaterial is not null)
        {
            _nearImpostorMaterial.SetShaderParameter(ParamWindDir, dir);
            _nearImpostorMaterial.SetShaderParameter(ParamWindStrength, wind.MidWindStrength);
            _nearImpostorMaterial.SetShaderParameter(ParamWindLean, wind.LeanStrength);
        }

        if (_midImpostorMaterial is not null)
        {
            _midImpostorMaterial.SetShaderParameter(ParamWindDir, dir);
            _midImpostorMaterial.SetShaderParameter(ParamWindStrength, wind.MidWindStrength);
            _midImpostorMaterial.SetShaderParameter(ParamWindLean, wind.LeanStrength);
        }
    }

    public void UpdateWindTime(float windTime)
    {
        _trunkMaterial?.SetShaderParameter(ParamWindTime, windTime);
        _leafMaterial?.SetShaderParameter(ParamWindTime, windTime);
        _nearImpostorMaterial?.SetShaderParameter(ParamWindTime, windTime);
        _midImpostorMaterial?.SetShaderParameter(ParamWindTime, windTime);
    }

    public void SetLighting(in ForestLightingState lighting)
    {
        var tint = new Vector3(lighting.FoliageTintR, lighting.FoliageTintG, lighting.FoliageTintB);
        if (_trunkMaterial is not null)
        {
            _trunkMaterial.SetShaderParameter(ParamFoliageDesat, lighting.FoliageDesaturation);
            _trunkMaterial.SetShaderParameter(ParamFoliageTint, tint);
            _trunkMaterial.SetShaderParameter(ParamNightGain, lighting.TrunkGain);
        }

        if (_leafMaterial is not null)
        {
            _leafMaterial.SetShaderParameter(ParamFoliageDesat, lighting.FoliageDesaturation);
            _leafMaterial.SetShaderParameter(ParamFoliageTint, tint);
            _leafMaterial.SetShaderParameter(ParamNightGain, lighting.NearCrownGain);
        }

        if (_nearImpostorMaterial is not null)
        {
            _nearImpostorMaterial.SetShaderParameter(ParamFoliageDesat, lighting.FoliageDesaturation);
            _nearImpostorMaterial.SetShaderParameter(ParamFoliageTint, tint);
            _nearImpostorMaterial.SetShaderParameter(ParamNightGain, lighting.NearImpostorGain);
        }

        if (_midImpostorMaterial is not null)
        {
            _midImpostorMaterial.SetShaderParameter(ParamFoliageDesat, lighting.FoliageDesaturation);
            _midImpostorMaterial.SetShaderParameter(ParamFoliageTint, tint);
            _midImpostorMaterial.SetShaderParameter(ParamNightGain, lighting.MidBillboardGain);
        }
    }

    public void SetVolumetricCloudShadowMap(in VolumetricCloudShadowBinding binding)
    {
        binding.ApplyTo(_trunkMaterial);
        binding.ApplyTo(_leafMaterial);
        binding.ApplyTo(_nearImpostorMaterial);
        binding.ApplyTo(_midImpostorMaterial);
    }

    public void SetShadowParams(in ForestShadowParams shadows)
    {
        _shadowMaterial?.SetShaderParameter(ParamShadowFadeEnd, shadows.ShadowCullDistanceMeters);
        if (_trunkMaterial is not null)
        {
            _trunkMaterial.SetShaderParameter(ParamShadowFadeStart, shadows.FadeStartMeters);
            _trunkMaterial.SetShaderParameter(ParamShadowFadeEnd, shadows.ShadowCullDistanceMeters);
        }

        if (_leafMaterial is not null)
        {
            _leafMaterial.SetShaderParameter(ParamShadowFadeStart, shadows.FadeStartMeters);
            _leafMaterial.SetShaderParameter(ParamShadowFadeEnd, shadows.ShadowCullDistanceMeters);
            _leafMaterial.SetShaderParameter(ParamShadowAlphaScissor, shadows.AlphaScissor);
        }
    }

    public bool Load()
    {
        try
        {
            string json = FileAccess.GetFileAsString("res://assets/forest/species.json");
            SpeciesFile? file = JsonSerializer.Deserialize<SpeciesFile>(json, JsonOptions);
            if (file is null || file.Species.Length < SpeciesCount)
            {
                GD.PushError("Forest: species.json is incomplete");
                return false;
            }

            _species.Clear();
            _species.AddRange(file.Species);
            _leafAtlas = LoadPng("res://assets/forest/textures/leaf_atlas.png");
            _impostorAtlas = LoadPng("res://assets/forest/textures/impostor_atlas.png");
            if (_leafAtlas is null || _impostorAtlas is null)
            {
                return false;
            }

            Shader trunkShader = GD.Load<Shader>("res://assets/shaders/tree_trunk.gdshader");
            Shader treeShader = GD.Load<Shader>("res://assets/shaders/tree.gdshader");
            Shader impostorShader =
                GD.Load<Shader>("res://assets/shaders/tree_impostor.gdshader");
            Shader shadowShader =
                GD.Load<Shader>("res://assets/shaders/tree_shadow.gdshader");
            _shadowMaterial = new ShaderMaterial { Shader = shadowShader };
            _shadowMaterial.SetShaderParameter(ParamShadowFadeEnd, ForestVisualParams.DefaultShadowCullDistanceMeters);

            _trunkMaterial = new ShaderMaterial { Shader = trunkShader };
            WorldDrawOrder.Set(_trunkMaterial, WorldDrawOrder.Tree);
            _trunkMaterial.SetShaderParameter("fade_start", NearFadeStart);
            _trunkMaterial.SetShaderParameter("fade_end", NearFadeEnd);

            _leafMaterial = new ShaderMaterial { Shader = treeShader };
            WorldDrawOrder.Set(_leafMaterial, WorldDrawOrder.Tree);
            _leafMaterial.SetShaderParameter("albedo_tex", _leafAtlas);
            _leafMaterial.SetShaderParameter("fade_start", NearFadeStart);
            _leafMaterial.SetShaderParameter("fade_end", NearFadeEnd);

            // Near impostor ring (380-2000 m): complements NearLod0 fade-out
            // and hands over smoothly into the Mid ring at 1800-2000 m.
            _nearImpostorMaterial = new ShaderMaterial { Shader = impostorShader };
            WorldDrawOrder.Set(_nearImpostorMaterial, WorldDrawOrder.Tree);
            _nearImpostorMaterial.SetShaderParameter("albedo_tex", _impostorAtlas);
            _nearImpostorMaterial.SetShaderParameter("fade_in_start", NearFadeStart);
            _nearImpostorMaterial.SetShaderParameter("fade_in_end", NearFadeEnd);
            _nearImpostorMaterial.SetShaderParameter("fade_out_start", MidHandoverStart);
            _nearImpostorMaterial.SetShaderParameter("fade_out_end", MidHandoverEnd);
            _nearImpostorMaterial.SetShaderParameter("colour_gain", 0.71f);
            _nearImpostorMaterial.SetShaderParameter("alpha_scissor", 0.38f);
            _nearImpostorMaterial.SetShaderParameter("lod_debug_color", new Vector3(1.0f, 0.0f, 0.85f));

            // Mid impostor ring (1800-6000/8000 m): complements NearImpostor fade-out.
            // Slightly lower alpha scissor + gain compensates for mipmap averaging
            // of dark trunks/edges and the absence of the horizontal top cap at >= 2 km.
            _midImpostorMaterial = new ShaderMaterial { Shader = impostorShader };
            WorldDrawOrder.Set(_midImpostorMaterial, WorldDrawOrder.Tree);
            _midImpostorMaterial.SetShaderParameter("albedo_tex", _impostorAtlas);
            _midImpostorMaterial.SetShaderParameter("fade_in_start", MidHandoverStart);
            _midImpostorMaterial.SetShaderParameter("fade_in_end", MidHandoverEnd);
            _midImpostorMaterial.SetShaderParameter("fade_out_start", 5400.0f);
            _midImpostorMaterial.SetShaderParameter("fade_out_end", 6000.0f);
            _midImpostorMaterial.SetShaderParameter("colour_gain", 0.80f);
            _midImpostorMaterial.SetShaderParameter("alpha_scissor", 0.28f);
            _midImpostorMaterial.SetShaderParameter("lod_debug_color", new Vector3(1.0f, 0.62f, 0.0f));

            _nearLod0 = new ArrayMesh?[SpeciesCount];
            _nearImpostor = new ArrayMesh?[SpeciesCount];
            _mid = new ArrayMesh?[SpeciesCount];
            _impostorColumns = Math.Max(SpeciesCount, _impostorAtlas.GetWidth() / 256);
            for (int i = 0; i < SpeciesCount; i++)
            {
                _nearLod0[i] = BuildNear(_species[i], i);
                // NearImpostor (380-2000 m) keeps the horizontal top crown cap
                // (6 tris) so steep angles never read as X-planes; Mid (1800-8000 m)
                // is viewed at shallow angles and drops the cap (4 tris) to save
                // ~130k triangles with identical spherical crown lighting.
                _nearImpostor[i] = BuildMid(_species[i], i, _impostorColumns, _nearImpostorMaterial, sidePlanes: 2, topCap: true);
                _mid[i] = BuildMid(_species[i], i, _impostorColumns, _midImpostorMaterial, sidePlanes: 2, topCap: false);
                if (_nearLod0[i] is not null)
                {
                    if (_nearLod0[i]!.GetSurfaceCount() > 0)
                    {
                        _nearLod0[i]!.SurfaceSetMaterial(0, _trunkMaterial);
                    }

                    if (_nearLod0[i]!.GetSurfaceCount() > 1)
                    {
                        _nearLod0[i]!.SurfaceSetMaterial(1, _leafMaterial);
                    }
                }
            }

            if (_impostorColumns > PoplarAtlasColumn)
            {
                _poplarNearLod0 = BuildPoplarNear();
                if (_poplarNearLod0.GetSurfaceCount() > 0)
                {
                    _poplarNearLod0.SurfaceSetMaterial(0, _trunkMaterial);
                }

                if (_poplarNearLod0.GetSurfaceCount() > 1)
                {
                    _poplarNearLod0.SurfaceSetMaterial(1, _leafMaterial);
                }

                _poplarNearImpostor = BuildPoplarMid(_nearImpostorMaterial, sidePlanes: 2, topCap: true);
                _poplarMid = BuildPoplarMid(_midImpostorMaterial, sidePlanes: 2, topCap: false);
            }

            _broadleafShadowProxy = BuildShadowProxy(_shadowMaterial, trunkTop: 0.44f, crownBottom: 0.34f, crownMid: 0.66f, crownTop: 1.00f, crownRadius: 0.44f, trunkRadius: 0.035f);
            _coniferShadowProxy = BuildShadowProxy(_shadowMaterial, trunkTop: 0.34f, crownBottom: 0.16f, crownMid: 0.38f, crownTop: 1.00f, crownRadius: 0.44f, trunkRadius: 0.032f);
            _poplarShadowProxy = BuildShadowProxy(_shadowMaterial, trunkTop: 0.24f, crownBottom: 0.14f, crownMid: 0.50f, crownTop: 1.00f, crownRadius: 0.48f, trunkRadius: 0.065f);

            LoadNormalAtlasesAndBuildBocage();

            return true;
        }
        catch (Exception error)
        {
            GD.PushError($"Forest assets failed: {error.Message}");
            return false;
        }
    }

    private static Texture2D? LoadPng(string path)
    {
        byte[] bytes = FileAccess.GetFileAsBytes(path);
        if (bytes.Length == 0)
        {
            GD.PushError($"Forest texture missing: {path}");
            return null;
        }

        var image = new Image();
        Error error = image.LoadPngFromBuffer(bytes);
        if (error != Error.Ok)
        {
            GD.PushError($"Forest texture decode failed ({error}): {path}");
            return null;
        }

        image.FixAlphaEdges();
        image.GenerateMipmaps();
        return ImageTexture.CreateFromImage(image);
    }

    private static Color BarkColour(string speciesId) => speciesId switch
    {
        "birch" => new Color(0.74f, 0.72f, 0.67f),
        "pine" => new Color(0.45f, 0.30f, 0.19f),
        "spruce" or "fir" => new Color(0.28f, 0.21f, 0.15f),
        "poplar" => new Color(0.30f, 0.27f, 0.23f),
        _ => new Color(0.32f, 0.25f, 0.19f),
    };

    private static Vector3 CrownNormal(Vector3 pos, Vector3 crownCenter, float crownHeight)
    {
        Vector3 d = pos - crownCenter;
        // Bias upward so diffuse_lambert catches sun and sky smoothly without needing BACKLIGHT.
        d.Y += crownHeight * 0.34f;
        return d.LengthSquared() > 1e-4f ? d.Normalized() : Vector3.Up;
    }

    private static float CrownAo(float y, float trunkHeight, float treeHeight, float radialFrac)
    {
        float hNorm = Mathf.Clamp((y - trunkHeight) / MathF.Max(1.0f, treeHeight - trunkHeight), 0.0f, 1.0f);
        // Matches the vertical brightness curve baked into the impostor atlas.
        return 0.78f + 0.24f * hNorm + 0.06f * Mathf.Clamp(radialFrac, 0.0f, 1.0f);
    }

    /// <summary>
    /// Horizontal crown-spread fullness multiplier shared across NearLod0, NearImpostor
    /// and Mid so closed-canopy stands interlock from straight above without breaking
    /// silhouette/coverage continuity across the 380–520 m or 1,800–2,000 m handovers.
    /// </summary>
    public static float SpeciesCrownSpreadScale(ForestSpecies species) =>
        species.Id is "spruce" or "fir" ? 1.48f : 1.38f;

    private static float CrownSpreadScale(ForestSpecies species) =>
        SpeciesCrownSpreadScale(species);

    private static ArrayMesh BuildShadowProxy(
        Material? material,
        float trunkTop,
        float crownBottom,
        float crownMid,
        float crownTop,
        float crownRadius,
        float trunkRadius)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);
        AddTaperedCylinder(tool, Vector3.Zero, new Vector3(0.0f, trunkTop, 0.0f),
            trunkRadius, trunkRadius * 0.45f, 4, Colors.White, Colors.White);

        const int sides = 5;
        var ring = new Vector3[sides];
        for (int i = 0; i < sides; i++)
        {
            float a = Mathf.Tau * i / sides;
            ring[i] = new Vector3(Mathf.Cos(a) * crownRadius, crownMid, Mathf.Sin(a) * crownRadius);
        }

        var top = new Vector3(0.0f, crownTop, 0.0f);
        var bot = new Vector3(0.0f, crownBottom, 0.0f);
        for (int i = 0; i < sides; i++)
        {
            int next = (i + 1) % sides;
            AddVertex(tool, top, Vector3.Up, Vector2.Zero, Colors.White);
            AddVertex(tool, ring[next], Vector3.Up, Vector2.Zero, Colors.White);
            AddVertex(tool, ring[i], Vector3.Up, Vector2.Zero, Colors.White);

            AddVertex(tool, bot, Vector3.Down, Vector2.Zero, Colors.White);
            AddVertex(tool, ring[i], Vector3.Down, Vector2.Zero, Colors.White);
            AddVertex(tool, ring[next], Vector3.Down, Vector2.Zero, Colors.White);
        }

        var mesh = new ArrayMesh();
        AddSurface(mesh, tool, material);
        return mesh;
    }

    private static ArrayMesh BuildNear(ForestSpecies species, int speciesIndex)
    {
        var trunk = new SurfaceTool();
        trunk.Begin(Mesh.PrimitiveType.Triangles);
        var leaves = new SurfaceTool();
        leaves.Begin(Mesh.PrimitiveType.Triangles);

        var random = new Rng(0x9E3779B9u * (uint)(speciesIndex + 1) ^ 0x85EBCA6Bu);
        float height = species.Height;
        float crownWidth = species.CrownWidth * CrownSpreadScale(species);
        float trunkHeight = height * species.TrunkFraction;
        float crownHeight = height - trunkHeight;
        float trunkRadius = species.TrunkRadius;
        Color bark = BarkColour(species.Id);
        Color barkBase = new Color(bark.R * 0.72f, bark.G * 0.72f, bark.B * 0.72f);

        // Tapered trunk extending partway into the crown for clean grounding.
        float stemTop = species.Id is "spruce" or "fir"
            ? height * 0.85f
            : trunkHeight + crownHeight * 0.32f;
        AddTaperedCylinder(trunk, new Vector3(0, 0, 0), new Vector3(0, stemTop, 0),
            trunkRadius, trunkRadius * 0.38f, 5, barkBase, bark);

        int baseCell = species.AtlasCell;
        var crownCenter = new Vector3(0, trunkHeight + crownHeight * 0.45f, 0);

        if (species.Id is "spruce" or "fir")
        {
            BuildConiferSpireCrown(leaves, species, crownWidth, crownCenter, trunkHeight,
                crownHeight, baseCell, ref random);
        }
        else if (species.Id == "pine")
        {
            AddPrimaryLimbs(trunk, trunkHeight, crownWidth, trunkRadius, 3, bark, ref random);
            BuildBroadleafVolumetricCrown(leaves, species, crownWidth, crownCenter, trunkHeight,
                crownHeight, baseCell, lobeCount: 3, frondCount: 6,
                lobeSquash: 0.78f, ref random);
        }
        else
        {
            AddPrimaryLimbs(trunk, trunkHeight, crownWidth, trunkRadius, 3, bark, ref random);
            BuildBroadleafVolumetricCrown(leaves, species, crownWidth, crownCenter, trunkHeight,
                crownHeight, baseCell, lobeCount: 3, frondCount: 8,
                lobeSquash: 0.92f, ref random);
        }

        var mesh = new ArrayMesh();
        AddSurface(mesh, trunk, null);
        AddSurface(mesh, leaves, null);
        return mesh;
    }

    private static void AddPrimaryLimbs(
        SurfaceTool trunk, float trunkHeight, float crownWidth,
        float trunkRadius, int count, Color bark, ref Rng random)
    {
        for (int i = 0; i < count; i++)
        {
            float angle = Mathf.Tau * (i + 0.35f * random.NextFloat()) / count;
            float y0 = trunkHeight * (0.72f + 0.24f * (i / (float)Math.Max(1, count)));
            float reach = crownWidth * (0.24f + 0.08f * random.NextFloat());
            var start = new Vector3(0, y0, 0);
            var end = start + new Vector3(
                Mathf.Cos(angle) * reach,
                crownWidth * (0.20f + 0.10f * random.NextFloat()),
                Mathf.Sin(angle) * reach);
            AddTaperedCylinder(trunk, start, end,
                trunkRadius * 0.34f, trunkRadius * 0.14f, 3, bark, bark);
        }
    }

    private static void BuildBroadleafVolumetricCrown(
        SurfaceTool leaves, ForestSpecies species, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, int baseCell,
        int lobeCount, int frondCount, float lobeSquash, ref Rng random)
    {
        float halfW = crownWidth * 0.5f;
        // 1. Overlapping volumetric 3D crown lobes (5-sided deformed bipyramids)
        // sampling the opaque leafy core of the species atlas cell. Provides solid
        // 3D mass from above, side, and below with zero visible card edges.
        for (int lobe = 0; lobe < lobeCount; lobe++)
        {
            Vector3 center;
            float rx, ry, rz;
            if (lobe == lobeCount - 1)
            {
                // Upper crest lobe.
                center = new Vector3(
                    (random.NextFloat() - 0.5f) * halfW * 0.18f,
                    trunkHeight + crownHeight * 0.70f,
                    (random.NextFloat() - 0.5f) * halfW * 0.18f);
                rx = halfW * 0.70f;
                ry = crownHeight * 0.34f * lobeSquash;
                rz = halfW * 0.68f;
            }
            else
            {
                int ringCount = lobeCount - 1;
                float ang = Mathf.Tau * (lobe + 0.28f * random.NextFloat()) / ringCount;
                float dist = halfW * (0.28f + 0.18f * random.NextFloat());
                float hFrac = 0.26f + 0.26f * ((lobe % 2) * 0.7f + 0.3f * random.NextFloat());
                center = new Vector3(
                    Mathf.Cos(ang) * dist,
                    trunkHeight + crownHeight * hFrac,
                    Mathf.Sin(ang) * dist);
                rx = halfW * (0.70f + 0.14f * random.NextFloat());
                ry = crownHeight * (0.34f + 0.08f * random.NextFloat()) * lobeSquash;
                rz = halfW * (0.68f + 0.14f * random.NextFloat());
            }

            int cell = baseCell + (lobe & 1);
            AddVolumetricLobe(leaves, center, rx, ry, rz, crownCenter,
                trunkHeight, species.Height, halfW, cell, ref random);
        }

        // 2. Outer silhouette foliage tufts wrapping around the lobes at varied
        // pitches (top crest, shoulders, lower boughs) so the outline breaks into
        // organic leaves while preserving spherical outward crown normals.
        for (int f = 0; f < frondCount; f++)
        {
            float frac = (f + 0.5f) / frondCount;
            float elevFrac = 0.14f + 0.80f * frac;
            float profile = Mathf.Sin(Mathf.Pi * (0.10f + 0.82f * elevFrac));
            float ang = f * 2.3999632f + random.NextFloat() * 0.45f; // golden angle
            float rad = halfW * (0.48f + 0.42f * profile) * (0.85f + 0.22f * random.NextFloat());
            var pos = new Vector3(
                Mathf.Cos(ang) * rad,
                trunkHeight + crownHeight * elevFrac + (random.NextFloat() - 0.5f) * crownHeight * 0.06f,
                Mathf.Sin(ang) * rad);
            Vector3 outDir = (pos - crownCenter).Normalized();
            // Tilt cards roughly tangent to the outer crown shell, never edge-on from above.
            Vector3 cardNormal = (outDir * 0.72f + Vector3.Up * 0.55f
                + new Vector3(random.NextFloat() - 0.5f, 0.0f, random.NextFloat() - 0.5f) * 0.35f)
                .Normalized();
            float cardSize = crownWidth * (0.42f + 0.14f * random.NextFloat());
            int cell = baseCell + random.NextInt(0, 2);
            AddCrownTuftCard(leaves, pos, cardNormal, cardSize, cardSize * 0.92f,
                crownCenter, trunkHeight, species.Height, halfW, cell,
                random.NextFloat() * Mathf.Tau);
        }
    }

    private static void BuildConiferSpireCrown(
        SurfaceTool leaves, ForestSpecies species, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, int baseCell, ref Rng random)
    {
        float halfW = crownWidth * 0.5f;
        int tiers = 5;
        // 1. Stacked drooping 5-sided evergreen bough-skirt cones (25 tris total).
        for (int tier = 0; tier < tiers; tier++)
        {
            float t = tier / (float)tiers;
            float yBase = trunkHeight + crownHeight * (0.04f + 0.84f * t);
            float yPeak = trunkHeight + crownHeight * MathF.Min(1.0f, 0.28f + 0.78f * t);
            float skirtRadius = halfW * (1.12f - 0.78f * t);
            float twist = tier * 0.62f + random.NextFloat() * 0.2f;
            int cell = baseCell + (tier & 1);
            AddConiferSkirtCone(leaves, yBase, yPeak, skirtRadius, twist,
                crownCenter, trunkHeight, species.Height, halfW, cell, ref random);
        }

        // 2. Outer angled evergreen bough tufts breaking up the cone silhouette.
        int boughCards = 6;
        for (int i = 0; i < boughCards; i++)
        {
            float t = (i + 0.5f) / boughCards;
            float y = trunkHeight + crownHeight * (0.08f + 0.82f * t);
            float rad = halfW * (0.85f - 0.68f * t) * (0.78f + 0.30f * random.NextFloat());
            float ang = i * 2.3999632f + random.NextFloat() * 0.4f;
            var pos = new Vector3(Mathf.Cos(ang) * rad, y, Mathf.Sin(ang) * rad);
            Vector3 cardNormal = new Vector3(
                Mathf.Cos(ang) * 0.60f, 0.78f, Mathf.Sin(ang) * 0.60f).Normalized();
            float size = crownWidth * (0.46f - 0.22f * t) * (0.90f + 0.20f * random.NextFloat());
            int cell = baseCell + random.NextInt(0, 2);
            AddCrownTuftCard(leaves, pos, cardNormal, size, size * 0.88f,
                crownCenter, trunkHeight, species.Height, halfW, cell,
                random.NextFloat() * Mathf.Tau);
        }
    }

    /// <summary>
    /// Procedural Lombardy poplar (Populus nigra 'Italica') near volumetric mesh:
    /// tall narrow columnar flame silhouette (~25 m tall, ~4.2 m crown width),
    /// short bole, steeply ascending limbs, and warm olive-green foliage reusing
    /// leaf_atlas.png (spec 0017).
    /// </summary>
    private static ArrayMesh BuildPoplarNear()
    {
        var trunk = new SurfaceTool();
        trunk.Begin(Mesh.PrimitiveType.Triangles);
        var leaves = new SurfaceTool();
        leaves.Begin(Mesh.PrimitiveType.Triangles);

        var random = new Rng(0x7F4A7C15u);
        const float height = 25.0f;
        const float crownWidth = 4.2f;
        const float halfW = crownWidth * 0.5f;
        const float trunkHeight = height * 0.14f;
        const float crownHeight = height - trunkHeight;
        const float trunkRadius = 0.34f;
        Color bark = BarkColour("poplar");
        Color barkBase = new Color(bark.R * 0.72f, bark.G * 0.72f, bark.B * 0.72f);

        AddTaperedCylinder(trunk, Vector3.Zero, new Vector3(0.0f, height * 0.88f, 0.0f),
            trunkRadius, trunkRadius * 0.28f, 5, barkBase, bark);

        // Steeply ascending fastigiate limbs tucked inside the narrow column.
        for (int i = 0; i < 4; i++)
        {
            float angle = Mathf.Tau * (i + 0.25f * random.NextFloat()) / 4.0f;
            float y0 = trunkHeight + crownHeight * (0.04f + 0.16f * i);
            float reach = halfW * (0.36f + 0.12f * random.NextFloat());
            var start = new Vector3(0.0f, y0, 0.0f);
            var end = start + new Vector3(
                Mathf.Cos(angle) * reach,
                4.5f + 2.5f * random.NextFloat(),
                Mathf.Sin(angle) * reach);
            AddTaperedCylinder(trunk, start, end,
                trunkRadius * 0.28f, trunkRadius * 0.10f, 3, bark, bark);
        }

        var crownCenter = new Vector3(0.0f, trunkHeight + crownHeight * 0.45f, 0.0f);
        var tint = new Color(1.08f, 1.07f, 0.89f);

        // Five stacked narrow vertical crown lobes forming the tapering flame column.
        (float elevFrac, float widthFrac, float heightFrac)[] lobeSpecs =
        {
            (0.16f, 0.86f, 0.20f),
            (0.36f, 1.00f, 0.22f),
            (0.56f, 0.92f, 0.22f),
            (0.76f, 0.72f, 0.20f),
            (0.90f, 0.44f, 0.14f),
        };
        for (int i = 0; i < lobeSpecs.Length; i++)
        {
            (float elevFrac, float widthFrac, float heightFrac) = lobeSpecs[i];
            float ang = i * 2.3999632f + random.NextFloat() * 0.3f;
            float offR = halfW * 0.12f * widthFrac;
            var center = new Vector3(
                Mathf.Cos(ang) * offR,
                trunkHeight + crownHeight * elevFrac,
                Mathf.Sin(ang) * offR);
            float rx = halfW * widthFrac * (0.94f + 0.12f * random.NextFloat());
            float ry = crownHeight * heightFrac;
            float rz = halfW * widthFrac * (0.94f + 0.12f * random.NextFloat());
            int cell = i == 4 ? 0 : (i & 1);
            AddVolumetricLobe(leaves, center, rx, ry, rz, crownCenter,
                trunkHeight, height, halfW, cell, ref random, tint);
        }

        // Outer foliage tufts breaking the columnar outline while keeping narrow proportions.
        const int tuftCount = 10;
        for (int f = 0; f < tuftCount; f++)
        {
            float frac = (f + 0.5f) / tuftCount;
            float elevFrac = 0.08f + 0.84f * frac;
            float profile = MathF.Pow(MathF.Sin(MathF.PI * (0.14f + 0.84f * elevFrac)), 0.72f)
                * (1.0f - 0.30f * elevFrac * elevFrac);
            float ang = f * 2.3999632f + random.NextFloat() * 0.35f;
            float rad = halfW * (0.52f + 0.36f * profile);
            var pos = new Vector3(
                Mathf.Cos(ang) * rad,
                trunkHeight + crownHeight * elevFrac,
                Mathf.Sin(ang) * rad);
            Vector3 outDir = (pos - crownCenter).Normalized();
            Vector3 cardNormal = (outDir * 0.78f + Vector3.Up * 0.48f).Normalized();
            float cardSize = crownWidth * (0.68f - 0.22f * frac) * (0.92f + 0.16f * random.NextFloat());
            int cell = (f & 1) == 0 ? 0 : 1;
            AddCrownTuftCard(leaves, pos, cardNormal, cardSize, cardSize * 1.15f,
                crownCenter, trunkHeight, height, halfW, cell,
                random.NextFloat() * Mathf.Tau, tint);
        }

        var mesh = new ArrayMesh();
        AddSurface(mesh, trunk, null);
        AddSurface(mesh, leaves, null);
        return mesh;
    }

    private ArrayMesh BuildPoplarMid(Material? material, int sidePlanes, bool topCap)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);
        const float height = 25.0f;
        const float width = 6.0f;
        const float trunkHeight = height * 0.14f;
        const float crownHeight = height - trunkHeight;
        var crownCenter = new Vector3(0.0f, trunkHeight + crownHeight * 0.45f, 0.0f);

        for (int p = 0; p < sidePlanes; p++)
        {
            float angle = p * (Mathf.Pi / sidePlanes);
            var rightAxis = new Vector3(Mathf.Cos(angle), 0.0f, Mathf.Sin(angle));
            AddImpostorSideQuad(tool, rightAxis, height, width, crownCenter, crownHeight,
                PoplarAtlasColumn, _impostorColumns, view: p & 1);
        }

        if (topCap)
        {
            AddImpostorTopCap(tool, trunkHeight + crownHeight * 0.50f, 4.6f,
                crownCenter, crownHeight, PoplarAtlasColumn, _impostorColumns);
        }

        var mesh = new ArrayMesh();
        AddSurface(mesh, tool, material);
        return mesh;
    }

    private static void AddVolumetricLobe(
        SurfaceTool tool, Vector3 center, float rx, float ry, float rz,
        Vector3 crownCenter, float trunkHeight, float treeHeight, float crownHalfW,
        int atlasCell, ref Rng random, Color? tint = null)
    {
        const int sides = 5;
        (float uMin, float vMin, float uMax, float vMax) = AtlasCellUv(atlasCell, coreOnly: true);
        float uMid = 0.5f * (uMin + uMax);
        float vMid = 0.5f * (vMin + vMax);
        float uRad = 0.48f * (uMax - uMin);
        float vRad = 0.48f * (vMax - vMin);

        Vector3 top = center + new Vector3(0, ry, 0);
        Vector3 bot = center + new Vector3(0, -ry * 0.72f, 0);
        var ring = new Vector3[sides];
        var ringUv = new Vector2[sides];
        float phase = random.NextFloat() * Mathf.Tau;
        for (int i = 0; i < sides; i++)
        {
            float a = phase + Mathf.Tau * i / sides;
            float j = 0.86f + 0.28f * random.NextFloat();
            float yOff = (random.NextFloat() - 0.5f) * ry * 0.24f;
            ring[i] = center + new Vector3(Mathf.Cos(a) * rx * j, yOff, Mathf.Sin(a) * rz * j);
            ringUv[i] = new Vector2(uMid + Mathf.Cos(a) * uRad, vMid + Mathf.Sin(a) * vRad);
        }

        Vector2 poleUv = new Vector2(uMid, vMid);
        float crownH = treeHeight - trunkHeight;
        for (int i = 0; i < sides; i++)
        {
            int next = (i + 1) % sides;
            EmitCrownVertex(tool, top, poleUv, crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
            EmitCrownVertex(tool, ring[next], ringUv[next], crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
            EmitCrownVertex(tool, ring[i], ringUv[i], crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);

            EmitCrownVertex(tool, bot, poleUv, crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
            EmitCrownVertex(tool, ring[i], ringUv[i], crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
            EmitCrownVertex(tool, ring[next], ringUv[next], crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        }
    }

    private static void AddConiferSkirtCone(
        SurfaceTool tool, float yBase, float yPeak, float radius, float twist,
        Vector3 crownCenter, float trunkHeight, float treeHeight, float crownHalfW,
        int atlasCell, ref Rng random)
    {
        const int sides = 5;
        (float uMin, float vMin, float uMax, float vMax) = AtlasCellUv(atlasCell, coreOnly: false);
        float uMid = 0.5f * (uMin + uMax);
        float vMid = 0.5f * (vMin + vMax);
        float uRad = 0.46f * (uMax - uMin);
        float vRad = 0.46f * (vMax - vMin);

        Vector3 apex = new Vector3(0, yPeak, 0);
        Vector2 apexUv = new Vector2(uMid, vMid);
        var ring = new Vector3[sides];
        var ringUv = new Vector2[sides];
        for (int i = 0; i < sides; i++)
        {
            float a = twist + Mathf.Tau * i / sides;
            float r = radius * (0.86f + 0.26f * random.NextFloat());
            float droop = (random.NextFloat() - 0.5f) * 0.6f;
            ring[i] = new Vector3(Mathf.Cos(a) * r, yBase + droop, Mathf.Sin(a) * r);
            ringUv[i] = new Vector2(uMid + Mathf.Cos(a) * uRad, vMid + Mathf.Sin(a) * vRad);
        }

        float crownH = treeHeight - trunkHeight;
        for (int i = 0; i < sides; i++)
        {
            int next = (i + 1) % sides;
            EmitCrownVertex(tool, apex, apexUv, crownCenter, trunkHeight, treeHeight, crownH, crownHalfW);
            EmitCrownVertex(tool, ring[next], ringUv[next], crownCenter, trunkHeight, treeHeight, crownH, crownHalfW);
            EmitCrownVertex(tool, ring[i], ringUv[i], crownCenter, trunkHeight, treeHeight, crownH, crownHalfW);
        }
    }

    private static void AddCrownTuftCard(
        SurfaceTool tool, Vector3 centre, Vector3 cardNormal,
        float width, float height, Vector3 crownCenter,
        float trunkHeight, float treeHeight, float crownHalfW,
        int atlasCell, float roll, Color? tint = null)
    {
        Vector3 helper = Mathf.Abs(cardNormal.Y) > 0.92f ? Vector3.Right : Vector3.Up;
        Vector3 right0 = cardNormal.Cross(helper).Normalized();
        Vector3 up0 = right0.Cross(cardNormal).Normalized();
        float cr = Mathf.Cos(roll), sr = Mathf.Sin(roll);
        Vector3 right = right0 * cr + up0 * sr;
        Vector3 up = -right0 * sr + up0 * cr;

        (float u0, float v0, float u1, float v1) = AtlasCellUv(atlasCell, coreOnly: false);
        Vector3 a = centre - right * (width * 0.5f) - up * (height * 0.5f);
        Vector3 b = centre + right * (width * 0.5f) - up * (height * 0.5f);
        Vector3 c = centre + right * (width * 0.5f) + up * (height * 0.5f);
        Vector3 d = centre - right * (width * 0.5f) + up * (height * 0.5f);

        float crownH = treeHeight - trunkHeight;
        EmitCrownVertex(tool, a, new Vector2(u0, v1), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b, new Vector2(u1, v1), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, c, new Vector2(u1, v0), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a, new Vector2(u0, v1), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, c, new Vector2(u1, v0), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, d, new Vector2(u0, v0), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
    }

    private static void EmitCrownVertex(
        SurfaceTool tool, Vector3 pos, Vector2 uv, Vector3 crownCenter,
        float trunkHeight, float treeHeight, float crownHeight, float crownHalfW, Color? tint = null)
    {
        Vector3 normal = CrownNormal(pos, crownCenter, crownHeight);
        float radialFrac = MathF.Sqrt(pos.X * pos.X + pos.Z * pos.Z) / MathF.Max(1.0f, crownHalfW);
        float ao = CrownAo(pos.Y, trunkHeight, treeHeight, radialFrac);
        Color c = tint is { } t
            ? new Color(ao * t.R, ao * t.G, ao * t.B)
            : new Color(ao, ao, ao);
        AddVertex(tool, pos, normal, uv, c);
    }

    private static (float u0, float v0, float u1, float v1) AtlasCellUv(int atlasCell, bool coreOnly)
    {
        int column = atlasCell % 4;
        int row = atlasCell / 4;
        // Core-only samples the opaque inner foliage disc (zero holes inside 3D lobes);
        // full-cell samples the feathery outer leaf silhouette.
        float inset = coreOnly ? 0.056f : 0.008f;
        float u0 = column * 0.25f + inset;
        float u1 = (column + 1) * 0.25f - inset;
        float v0 = row * 0.25f + inset;
        float v1 = (row + 1) * 0.25f - inset;
        return (u0, v0, u1, v1);
    }

    /// <summary>
    /// 3-plane star (0/60/120 deg) + horizontal top crown cap (8 tris total).
    /// Every vertex uses the same spherical outward crown normal as BuildNear so
    /// lighting matches across the handover and steep top-down views read as round
    /// crowns rather than X-shaped crossed planes.
    /// </summary>
    private static ArrayMesh BuildMid(ForestSpecies species, int speciesIndex, int impostorColumns,
        Material? material, int sidePlanes, bool topCap)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);
        float height = species.Height;
        float spread = CrownSpreadScale(species);
        float effectiveCrown = species.CrownWidth * spread;
        float trunkHeight = height * species.TrunkFraction;
        float crownHeight = height - trunkHeight;
        // Matches gen_forest_textures.py quad_w_m = max(crownWidth * 1.15, height * 0.46),
        // scaled horizontally by the same CrownSpreadScale as BuildNear.
        float width = Mathf.Max(species.CrownWidth * 1.15f, height * 0.46f) * spread;
        var crownCenter = new Vector3(0, trunkHeight + crownHeight * 0.45f, 0);

        for (int p = 0; p < sidePlanes; p++)
        {
            float angle = p * (Mathf.Pi / sidePlanes);
            var rightAxis = new Vector3(Mathf.Cos(angle), 0, Mathf.Sin(angle));
            AddImpostorSideQuad(tool, rightAxis, height, width, crownCenter, crownHeight,
                speciesIndex, impostorColumns, view: p & 1);
        }

        if (topCap)
        {
            // Top-down horizontal crown cap (eliminates X-cross look and matches fuller 3D crowns).
            float capY = trunkHeight + crownHeight * (species.Id is "spruce" or "fir" ? 0.42f : 0.56f);
            float capSize = effectiveCrown * (species.Id is "spruce" or "fir" ? 1.12f : 1.22f);
            AddImpostorTopCap(tool, capY, capSize, crownCenter, crownHeight, speciesIndex, impostorColumns);
        }

        var mesh = new ArrayMesh();
        AddSurface(mesh, tool, material);
        return mesh;
    }

    private static void AddImpostorSideQuad(
        SurfaceTool tool, Vector3 rightAxis, float height, float width,
        Vector3 crownCenter, float crownHeight, int speciesIndex, int impostorColumns, int view)
    {
        Vector3 right = rightAxis * (width * 0.5f);
        Vector3 up = new Vector3(0, height, 0);
        // Atlas layout: (impostorColumns * 256) x 1280 = N cols x (512 side0 + 512 side1 + 256 top).
        const float uPad = 0.002f;
        float u0 = speciesIndex / (float)impostorColumns + uPad;
        float u1 = (speciesIndex + 1) / (float)impostorColumns - uPad;
        float v0 = view * 0.4f + 0.001f;
        float v1 = (view + 1) * 0.4f - 0.001f;

        Vector3 a = -right;
        Vector3 b = right;
        Vector3 c = right + up;
        Vector3 d = -right + up;

        Vector3 nA = CrownNormal(a, crownCenter, crownHeight);
        Vector3 nB = CrownNormal(b, crownCenter, crownHeight);
        Vector3 nC = CrownNormal(c, crownCenter, crownHeight);
        Vector3 nD = CrownNormal(d, crownCenter, crownHeight);

        // Mild vertical shading reinforcement matching NearLod0's CrownAo.
        var botCol = new Color(0.90f, 0.90f, 0.90f);
        var topCol = new Color(1.02f, 1.02f, 1.02f);

        AddVertex(tool, a, nA, new Vector2(u0, v1), botCol);
        AddVertex(tool, b, nB, new Vector2(u1, v1), botCol);
        AddVertex(tool, c, nC, new Vector2(u1, v0), topCol);
        AddVertex(tool, a, nA, new Vector2(u0, v1), botCol);
        AddVertex(tool, c, nC, new Vector2(u1, v0), topCol);
        AddVertex(tool, d, nD, new Vector2(u0, v0), topCol);
    }

    private static void AddImpostorTopCap(
        SurfaceTool tool, float y, float size,
        Vector3 crownCenter, float crownHeight, int speciesIndex, int impostorColumns)
    {
        float h = size * 0.5f;
        const float uPad = 0.002f;
        float u0 = speciesIndex / (float)impostorColumns + uPad;
        float u1 = (speciesIndex + 1) / (float)impostorColumns - uPad;
        const float v0 = 0.801f;
        const float v1 = 0.999f;

        Vector3 a = new Vector3(-h, y, -h);
        Vector3 b = new Vector3(h, y, -h);
        Vector3 c = new Vector3(h, y, h);
        Vector3 d = new Vector3(-h, y, h);

        Vector3 nA = CrownNormal(a, crownCenter, crownHeight);
        Vector3 nB = CrownNormal(b, crownCenter, crownHeight);
        Vector3 nC = CrownNormal(c, crownCenter, crownHeight);
        Vector3 nD = CrownNormal(d, crownCenter, crownHeight);
        var col = new Color(0.80f, 0.80f, 0.80f);

        AddVertex(tool, a, nA, new Vector2(u0, v0), col);
        AddVertex(tool, b, nB, new Vector2(u1, v0), col);
        AddVertex(tool, c, nC, new Vector2(u1, v1), col);
        AddVertex(tool, a, nA, new Vector2(u0, v0), col);
        AddVertex(tool, c, nC, new Vector2(u1, v1), col);
        AddVertex(tool, d, nD, new Vector2(u0, v1), col);
    }

    private static void AddSurface(ArrayMesh mesh, SurfaceTool tool, Material? material)
    {
        tool.Index();
        ArrayMesh part = tool.Commit();
        if (part.GetSurfaceCount() == 0)
        {
            return;
        }

        Godot.Collections.Array arrays = part.SurfaceGetArrays(0);
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        mesh.SurfaceSetMaterial(mesh.GetSurfaceCount() - 1, material);
    }

    private static void AddTaperedCylinder(
        SurfaceTool tool, Vector3 start, Vector3 end,
        float startRadius, float endRadius, int sides,
        Color startColour, Color endColour)
    {
        Vector3 axis = (end - start).Normalized();
        Vector3 helper = Mathf.Abs(axis.Y) > 0.92f
            ? Vector3.Right : Vector3.Up;
        Vector3 right = axis.Cross(helper).Normalized();
        Vector3 forward = right.Cross(axis).Normalized();
        for (int side = 0; side < sides; side++)
        {
            float a0 = Mathf.Tau * side / sides;
            float a1 = Mathf.Tau * (side + 1) / sides;
            Vector3 n0 = right * Mathf.Cos(a0) + forward * Mathf.Sin(a0);
            Vector3 n1 = right * Mathf.Cos(a1) + forward * Mathf.Sin(a1);
            Vector3 s0 = start + n0 * startRadius;
            Vector3 s1 = start + n1 * startRadius;
            Vector3 e0 = end + n0 * endRadius;
            Vector3 e1 = end + n1 * endRadius;
            AddVertex(tool, s0, n0, new Vector2(0, 1), startColour);
            AddVertex(tool, e0, n0, new Vector2(0, 0), endColour);
            AddVertex(tool, e1, n1, new Vector2(1, 0), endColour);
            AddVertex(tool, s0, n0, new Vector2(0, 1), startColour);
            AddVertex(tool, e1, n1, new Vector2(1, 0), endColour);
            AddVertex(tool, s1, n1, new Vector2(1, 1), startColour);
        }
    }

    private static void AddVertex(
        SurfaceTool tool, Vector3 position, Vector3 normal, Vector2 uv, Color colour)
    {
        tool.SetNormal(normal);
        tool.SetUV(uv);
        tool.SetColor(colour);
        tool.AddVertex(position);
    }

    private struct Rng
    {
        private uint _state;

        public Rng(uint seed)
        {
            _state = seed == 0 ? 0x9E3779B9u : seed;
        }

        public uint Next()
        {
            _state ^= _state << 13;
            _state ^= _state >> 17;
            _state ^= _state << 5;
            return _state;
        }

        public float NextFloat() => (Next() & 0xFFFFFF) / 16777216.0f;

        public int NextInt(int min, int maxExclusive) =>
            min + (int)(Next() % (uint)(maxExclusive - min));
    }
}
