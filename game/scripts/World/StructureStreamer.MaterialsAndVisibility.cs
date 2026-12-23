using System;
using System.Buffers;
using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Threading;
using Godot;
using FileAccess = Godot.FileAccess;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class StructureStreamer : Node3D
{
    // ------------------------------------------------------------------ palette

    private PaletteSet LoadPaletteSet(string name)
    {
        string path = $"res://assets/structures/palettes/{name}.json";
        if (!FileAccess.FileExists(path))
        {
            GD.PushWarning($"Structures palette {path} missing; using normandy");
            path = "res://assets/structures/palettes/normandy.json";
        }

        var palette = new PaletteSet { Name = name };
        palette.Data = JsonSerializer.Deserialize<Palette>(
            FileAccess.GetFileAsString(path), Options) ?? new Palette();
        PaletteBinding? binding = GetPaletteBinding(name);
        palette.Kit = LoadBuildingKit(palette.Data.Kit ?? binding?.Kit);
        palette.WallMaterialTable = BuildMaterialIndexTable(palette.Data.WallMaterials ?? binding?.WallMaterials, fallbackSlice: 0);
        palette.RoofMaterialTable = BuildMaterialIndexTable(palette.Data.RoofMaterials ?? binding?.RoofMaterials, fallbackSlice: 5);
        int archetypes = StructureCell.Archetypes.Length;
        palette.WallIndex = new int[archetypes][];
        palette.RoofIndex = new int[archetypes][];
        palette.Style = new int[archetypes];
        for (int i = 0; i < archetypes; i++)
        {
            ArchetypePalette entry = palette.Data.Archetypes.TryGetValue(
                StructureCell.Archetypes[i], out ArchetypePalette? found)
                ? found : new ArchetypePalette();
            palette.WallIndex[i] = entry.Walls.Length > 0 ? entry.Walls : new[] { 0 };
            palette.RoofIndex[i] = entry.Roofs.Length > 0 ? entry.Roofs : new[] { 0 };
            palette.Style[i] = entry.Style;
        }

        return palette;
    }

    private void UpdateNightBlackout()
    {
        float blackout = SkyAtmosphereModel.ComputeBlackoutLightFactor(
            SkyAtmosphereModel.Current.SunElevationDegrees);
        if (MathF.Abs(blackout - _appliedNightBlackout) <= 1e-4f)
        {
            return;
        }

        _appliedNightBlackout = blackout;
        foreach (PaletteSet palette in _palettes.Values)
        {
            palette.InstancedMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.InstancedMaterialOpaque?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.DamagedInstancedMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.FurnitureMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.BakedMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.BakedMaterialOpaque?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.BlockMaterialOpaque?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.BakedDoubleSidedMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
        }

        foreach (Resident resident in _resident.Values)
        {
            if (resident.BlockBatches is not { } blockBatches)
            {
                continue;
            }

            for (int i = 0; i < blockBatches.Count; i++)
            {
                blockBatches[i].DamagedMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
            }
        }
    }

    public void SetVolumetricCloudShadowMap(in VolumetricCloudShadowBinding binding, bool force = false)
    {
        if (!force && _hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.IsEffectivelyEqual(in binding))
        {
            return;
        }

        _volumetricCloudShadow = binding;
        _hasAppliedVolumetricCloudShadow = true;
        foreach (PaletteSet palette in _palettes.Values)
        {
            binding.ApplyTo(palette.InstancedMaterial);
            binding.ApplyTo(palette.InstancedMaterialOpaque);
            binding.ApplyTo(palette.DamagedInstancedMaterial);
            binding.ApplyTo(palette.FurnitureMaterial);
            binding.ApplyTo(palette.BakedMaterial);
            binding.ApplyTo(palette.BakedMaterialOpaque);
            binding.ApplyTo(palette.BlockMaterialOpaque);
            binding.ApplyTo(palette.BakedDoubleSidedMaterial);
        }

        binding.ApplyTo(_networkMaterial);
        binding.ApplyTo(_networkBridgeOpaqueMaterial);
        binding.ApplyTo(_networkRoadMaterial);
        binding.ApplyTo(_networkRoadOpaqueMaterial);

        foreach (Resident resident in _resident.Values)
        {
            if (resident.BlockBatches is not { } blockBatches)
            {
                continue;
            }

            for (int i = 0; i < blockBatches.Count; i++)
            {
                binding.ApplyTo(blockBatches[i].DamagedMaterial);
            }
        }
    }

    private static readonly StringName ParamStructWetness = new("weather_wetness");
    private static readonly StringName ParamStructPuddles = new("weather_puddles");
    private static readonly StringName ParamStructSnow = new("weather_snow");
    private static readonly StringName ParamStructFlowTime = new("weather_flow_time");
    private bool _structWeatherWasInactive = true;
    private float _lastStructWetness;
    private float _lastStructPuddles;
    private float _lastStructSnow;
    private float _lastStructFlowTime;

    public void SetSurfaceWeather(
        float wetness, float puddles, float snow, float flowTimeSec, bool force = false)
    {
        bool anyActive = wetness > 0.001f || snow > 0.001f;
        if (!anyActive)
        {
            if (!force && _structWeatherWasInactive)
            {
                return;
            }

            _structWeatherWasInactive = true;
            _lastStructWetness = 0.0f;
            _lastStructPuddles = 0.0f;
            _lastStructSnow = 0.0f;
            _lastStructFlowTime = 0.0f;
            ApplySurfaceWeather(0.0f, 0.0f, 0.0f, 0.0f);
            return;
        }

        if (!force
            && !_structWeatherWasInactive
            && MathF.Abs(wetness - _lastStructWetness) < 0.004f
            && MathF.Abs(puddles - _lastStructPuddles) < 0.004f
            && MathF.Abs(snow - _lastStructSnow) < 0.004f
            && MathF.Abs(flowTimeSec - _lastStructFlowTime) < 0.05f)
        {
            return;
        }

        _structWeatherWasInactive = false;
        _lastStructWetness = wetness;
        _lastStructPuddles = puddles;
        _lastStructSnow = snow;
        _lastStructFlowTime = flowTimeSec;
        ApplySurfaceWeather(wetness, puddles, snow, flowTimeSec);
    }

    private void ApplySurfaceWeather(float wetness, float puddles, float snow, float flowTimeSec)
    {
        foreach (PaletteSet palette in _palettes.Values)
        {
            SetStructureMatWeather(palette.InstancedMaterial, wetness, snow);
            SetStructureMatWeather(palette.InstancedMaterialOpaque, wetness, snow);
            SetStructureMatWeather(palette.DamagedInstancedMaterial, wetness, snow);
            SetStructureMatWeather(palette.FurnitureMaterial, wetness, snow);
            SetStructureMatWeather(palette.BakedMaterial, wetness, snow);
            SetStructureMatWeather(palette.BakedMaterialOpaque, wetness, snow);
            SetStructureMatWeather(palette.BlockMaterialOpaque, wetness, snow);
            SetStructureMatWeather(palette.BakedDoubleSidedMaterial, wetness, snow);
        }

        SetNetworkMatWeather(_networkMaterial, wetness, puddles, snow, flowTimeSec);
        SetNetworkMatWeather(_networkBridgeOpaqueMaterial, wetness, puddles, snow, flowTimeSec);
        SetNetworkMatWeather(_networkRoadMaterial, wetness, puddles, snow, flowTimeSec);
        SetNetworkMatWeather(_networkRoadOpaqueMaterial, wetness, puddles, snow, flowTimeSec);

        foreach (Resident resident in _resident.Values)
        {
            if (resident.BlockBatches is not { } blockBatches)
            {
                continue;
            }

            for (int i = 0; i < blockBatches.Count; i++)
            {
                SetStructureMatWeather(blockBatches[i].DamagedMaterial, wetness, snow);
            }
        }
    }

    private static void SetStructureMatWeather(ShaderMaterial? mat, float wetness, float snow)
    {
        if (mat is null)
        {
            return;
        }

        mat.SetShaderParameter(ParamStructWetness, wetness);
        mat.SetShaderParameter(ParamStructSnow, snow);
    }

    private static void SetNetworkMatWeather(
        ShaderMaterial? mat, float wetness, float puddles, float snow, float flowTimeSec)
    {
        if (mat is null)
        {
            return;
        }

        mat.SetShaderParameter(ParamStructWetness, wetness);
        mat.SetShaderParameter(ParamStructPuddles, puddles);
        mat.SetShaderParameter(ParamStructSnow, snow);
        mat.SetShaderParameter(ParamStructFlowTime, flowTimeSec);
    }

    private static readonly string[] StructTextureNames =
    {
        "struct_0_plaster", "struct_1_brick", "struct_2_stone", "struct_3_timber",
        "struct_4_clay_tile", "struct_5_slate", "struct_6_corrugated", "struct_7_concrete",
        "struct_8_zinc", "struct_9_tar_gravel", "struct_10_beavertail", "struct_11_stucco",
    };

    private static readonly string[] NetTextureNames =
    {
        "net_0_tarmac", "net_1_gravel", "net_2_ballast", "net_3_masonry",
    };

    private static bool _structTexLoadAttempted;
    private static Texture2DArray? _cachedStructAlbedo;
    private static Texture2DArray? _cachedStructNormal;
    private static bool _netTexLoadAttempted;
    private static Texture2DArray? _cachedNetAlbedo;
    private static Texture2DArray? _cachedNetNormal;

    private static (Texture2DArray? Albedo, Texture2DArray? Normal) GetOrLoadTextureArrays(
        string[] sliceNames,
        ref bool attempted,
        ref Texture2DArray? cachedAlbedo,
        ref Texture2DArray? cachedNormal,
        string label)
    {
        if (DisplayServer.GetName() == "headless")
        {
            return (null, null);
        }

        if (attempted)
        {
            return (cachedAlbedo, cachedNormal);
        }

        attempted = true;
        var albedoLayers = new Godot.Collections.Array<Image>();
        var normalLayers = new Godot.Collections.Array<Image>();
        var ownedImages = new List<Image>(sliceNames.Length * 2);
        try
        {
            foreach (string sliceName in sliceNames)
            {
                string albPath = $"res://assets/structures/textures/{sliceName}.png";
                string nrmPath = $"res://assets/structures/textures/{sliceName}_normal.png";
                Texture2D? albTex = GD.Load<Texture2D>(albPath);
                Texture2D? nrmTex = GD.Load<Texture2D>(nrmPath);
                if (albTex is null || nrmTex is null)
                {
                    GD.PushWarning($"Structures: {label} texture missing ({albPath}); falling back to flat palette.");
                    return (null, null);
                }

                Image? albImg = albTex.GetImage();
                Image? nrmImg = nrmTex.GetImage();
                if (albImg is null || nrmImg is null)
                {
                    GD.PushWarning($"Structures: failed to read image data for {label} slice '{sliceName}'.");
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
            if (albedoArr.CreateFromImages(albedoLayers) != Error.Ok)
            {
                albedoArr.Dispose();
                return (null, null);
            }

            var normalArr = new Texture2DArray();
            if (normalArr.CreateFromImages(normalLayers) != Error.Ok)
            {
                albedoArr.Dispose();
                normalArr.Dispose();
                return (null, null);
            }

            cachedAlbedo = albedoArr;
            cachedNormal = normalArr;
            return (cachedAlbedo, cachedNormal);
        }
        finally
        {
            foreach (Image img in ownedImages)
            {
                img.Dispose();
            }
        }
    }

    private static void ApplyStructureTextures(ShaderMaterial material)
    {
        (Texture2DArray? alb, Texture2DArray? nrm) = GetOrLoadTextureArrays(
            StructTextureNames, ref _structTexLoadAttempted,
            ref _cachedStructAlbedo, ref _cachedStructNormal, "structure");
        if (alb is null || nrm is null)
        {
            return;
        }

        material.SetShaderParameter("struct_albedo_arr", alb);
        material.SetShaderParameter("struct_normal_arr", nrm);
        material.SetShaderParameter("struct_textures_enabled", 1.0f);
    }

    private static void ApplyNetworkTextures(ShaderMaterial material)
    {
        (Texture2DArray? alb, Texture2DArray? nrm) = GetOrLoadTextureArrays(
            NetTextureNames, ref _netTexLoadAttempted,
            ref _cachedNetAlbedo, ref _cachedNetNormal, "network");
        if (alb is null || nrm is null)
        {
            return;
        }

        material.SetShaderParameter("net_albedo_arr", alb);
        material.SetShaderParameter("net_normal_arr", nrm);
        material.SetShaderParameter("net_textures_enabled", 1.0f);
    }

    private static ShaderMaterial NewMaterial(Shader shader, PaletteSet palette,
        bool instanced, bool applyTextures = true)
    {
        var material = new ShaderMaterial { Shader = shader };
        material.SetShaderParameter("instanced", instanced);
        material.SetShaderParameter("wall_colors", ColourTable(palette.Data.Walls));
        material.SetShaderParameter("roof_colors", ColourTable(palette.Data.Roofs));
        material.SetShaderParameter(
            ParamNightBlackout,
            SkyAtmosphereModel.ComputeBlackoutLightFactor(
                SkyAtmosphereModel.Current.SunElevationDegrees));
        if (applyTextures)
        {
            ApplyStructureTextures(material);
            ApplyKitAndMaterialUniforms(material, palette);
        }
        return material;
    }

    private static Vector3[] ColourTable(float[][] source)
    {
        var table = new Vector3[16];
        for (int i = 0; i < table.Length; i++)
        {
            float[] c = i < source.Length && source[i].Length >= 3
                ? source[i] : new[] { 0.7f, 0.7f, 0.7f };
            float r = Math.Clamp(c[0], 0.0f, 1.0f);
            float g = Math.Clamp(c[1], 0.0f, 1.0f);
            float b = Math.Clamp(c[2], 0.0f, 1.0f);

            // Subtle physical aerial weathering (ADR-0025 / Spec 0043): softly compress stark
            // whitewash (> 0.72) and restrain synthetic hyper-saturated roofs/walls while keeping
            // regional palette hues intact.
            float luma = 0.299f * r + 0.587f * g + 0.114f * b;
            float maxC = MathF.Max(r, MathF.Max(g, b));
            float minC = MathF.Min(r, MathF.Min(g, b));
            float sat = maxC > 0.001f ? (maxC - minC) / maxC : 0.0f;
            if (sat > 0.32f)
            {
                float pull = Math.Clamp((sat - 0.32f) * 0.45f, 0.0f, 0.22f);
                r += (luma - r) * pull;
                g += (luma - g) * pull;
                b += (luma - b) * pull;
            }

            if (luma > 0.66f)
            {
                float targetLuma = 0.66f + (luma - 0.66f) * 0.40f;
                float scale = targetLuma / MathF.Max(luma, 0.001f);
                r *= scale;
                g *= scale;
                b *= scale;
            }

            table[i] = new Vector3(
                MathF.Pow(MathF.Max(r, 0.0f), 2.2f),
                MathF.Pow(MathF.Max(g, 0.0f), 2.2f),
                MathF.Pow(MathF.Max(b, 0.0f), 2.2f));
        }

        return table;
    }

    private static Color PaletteColour(PaletteSet palette, byte archetype, byte variant,
        ulong id)
    {
        int a = Math.Min((int)archetype, palette.WallIndex.Length - 1);
        int[] walls = palette.WallIndex[a], roofs = palette.RoofIndex[a];
        int wall = walls[variant % walls.Length];
        int roof = roofs[variant % roofs.Length];
        // Seed from the stable ID: per-building weathering and window variation.
        ulong mixed = (id ^ (id >> 29)) * 0xBF58476D1CE4E5B9UL;
        float seed = ((mixed >> 40) & 255) / 255.0f;
        return new Color(wall / 15.0f, roof / 15.0f, palette.Style[a] / 15.0f, seed);
    }

    private PaletteSet PaletteOf(Request request) => request.Palette ?? _defaultPalette;

    /// <summary>
    /// Guards the hand-written MultiMesh buffer layout against an engine change:
    /// writes one known transform and reads it back.
    /// </summary>
    private static void VerifyBufferLayout()
    {
        if (DisplayServer.GetName() == "headless")
        {
            return;   // the dummy renderer keeps no MultiMesh data to read back
        }

        var multiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = 1,
        };
        float[] buffer =
        {
            1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12,
            0.1f, 0.2f, 0.3f, 0.4f, 13, 0, 0, 0,
        };
        multiMesh.Buffer = buffer;
        Transform3D t = multiMesh.GetInstanceTransform(0);
        bool ok = Mathf.IsEqualApprox(t.Basis.X.X, 1) && Mathf.IsEqualApprox(t.Basis.Y.X, 2)
            && Mathf.IsEqualApprox(t.Basis.X.Y, 5) && Mathf.IsEqualApprox(t.Origin.X, 4)
            && Mathf.IsEqualApprox(t.Origin.Z, 12)
            && Mathf.IsEqualApprox(multiMesh.GetInstanceCustomData(0).R, 13);
        if (!ok)
        {
            GD.PushError($"Structures: unexpected MultiMesh buffer layout ({t}); "
                         + "buildings will render distorted");
        }
    }

    // ------------------------------------------------------------------ helpers

    private Vector4 CurrentBuildingFade(bool block) => block
        ? new Vector4(EffectiveNearFadeStart, EffectiveNearFadeEnd, EffectiveFarFadeStart, EffectiveFarFadeEnd)
        : new Vector4(-2.0f, -1.0f, EffectiveNearFadeStart, EffectiveNearFadeEnd);

    private Vector4 CurrentNetworkFade(bool block) => block
        ? new Vector4(-2.0f, -1.0f, EffectiveNetworkFarFadeStart, EffectiveFarFadeEnd)
        : new Vector4(-2.0f, -1.0f, EffectiveNetworkNearFadeStart, EffectiveNetworkNearFadeEnd);

    private bool TryGetCameraAgl(out float agl)
    {
        if (!IsInsideTree() || GetViewport()?.GetCamera3D() is not { } camera || _map is null)
        {
            agl = 0.0f;
            return false;
        }

        if (Globe is { } globe)
        {
            Vec3 grid = globe.GridPosition(camera.GlobalPosition);
            agl = MathF.Max(0.0f, (float)(grid.Z - _map.HeightAt(grid.X, grid.Y)));
            return true;
        }

        Vector3 local = ToLocal(camera.GlobalPosition);
        agl = MathF.Max(0.0f, local.Y - (float)_map.HeightAt(local.X, -local.Z));
        return true;
    }

    private void RefreshVisibilityRanges(bool updateFadeAndBegin)
    {
        float cellSize = (float)_cellSize;
        float blockSize = (float)_blockSize;
        float cellBuildingEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveNearFadeEnd, cellSize, _currentAgl);
        float cellNetworkEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveNetworkNearFadeEnd, cellSize, _currentAgl);
        float blockBuildingEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveFarFadeEnd, blockSize, _currentAgl);
        float blockNetworkEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveFarFadeEnd, blockSize, _currentAgl);
        Vector4 cellBuildingFade = CurrentBuildingFade(block: false);
        Vector4 cellNetworkFade = CurrentNetworkFade(block: false);
        Vector4 blockBuildingFade = CurrentBuildingFade(block: true);
        Vector4 blockNetworkFade = CurrentNetworkFade(block: true);

        foreach (Resident resident in _resident.Values)
        {
            ApplyVisibilityToGeometries(
                resident.TrackedGeometries,
                updateFadeAndBegin,
                _currentAgl,
                EffectiveNearFadeStart,
                EffectiveNearFadeEnd,
                EffectiveNetworkNearFadeEnd,
                EffectiveFarFadeEnd,
                cellSize,
                blockSize,
                cellBuildingEnd,
                cellNetworkEnd,
                blockBuildingEnd,
                blockNetworkEnd,
                cellBuildingFade,
                cellNetworkFade,
                blockBuildingFade,
                blockNetworkFade);

            if (resident.Batches is { } batches)
            {
                for (int i = 0; i < batches.Count; i++)
                {
                    batches[i].RangeEnd = cellBuildingEnd;
                    if (updateFadeAndBegin)
                    {
                        batches[i].Fade = cellBuildingFade;
                    }
                }
            }
        }

        UpdateOpaqueMaterials();
    }

    private void UpdateOpaqueMaterials()
    {
        if (!_enabled || double.IsNaN(_focusEast) || double.IsNaN(_focusNorth))
        {
            return;
        }

        foreach (Resident resident in _resident.Values)
        {
            UpdateOpaqueMaterialsForGeometries(
                resident.TrackedGeometries, resident, _focusEast, _focusNorth, _currentAgl);
        }
    }

    private void UpdateOpaqueMaterialsForGeometries(
        List<TrackedGeometry> geometries,
        Resident? resident,
        double camEast,
        double camNorth,
        float agl)
    {
        Span<TrackedGeometry> span = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(geometries);
        for (int i = 0; i < span.Length; i++)
        {
            ref TrackedGeometry tg = ref span[i];
            if (tg.OpaqueKind == OpaqueMaterialKind.None || !GodotObject.IsInstanceValid(tg.Instance))
            {
                continue;
            }

            if (resident is { Kind: Kind.Block, BlockBatches: { } blockBatches }
                && (tg.OpaqueKind == OpaqueMaterialKind.Baked || tg.OpaqueKind == OpaqueMaterialKind.Block)
                && IsBlockInstanceMaskApplied(blockBatches, tg.Instance))
            {
                tg.OpaqueKind = OpaqueMaterialKind.None;
                continue;
            }

            bool wantOpaque = IsNodeStrictlyOpaque(
                tg.Group, tg.CenterEast, tg.CenterNorth, tg.OpaqueHalfDiagMeters, agl, camEast, camNorth);
            if (wantOpaque == tg.IsOpaque)
            {
                continue;
            }

            ShaderMaterial? target = ResolveMaterial(tg.Palette, tg.OpaqueKind, wantOpaque);
            if (target is not null)
            {
                tg.Instance.MaterialOverride = target;
                tg.IsOpaque = wantOpaque;
            }
        }
    }

    private static bool IsBlockInstanceMaskApplied(
        List<BlockGeometryBatch> blockBatches,
        GeometryInstance3D instance)
    {
        for (int b = 0; b < blockBatches.Count; b++)
        {
            BlockGeometryBatch batch = blockBatches[b];
            if (!batch.HasMaskApplied)
            {
                continue;
            }

            for (int m = 0; m < batch.BlockMeshInstances.Count; m++)
            {
                if (ReferenceEquals(batch.BlockMeshInstances[m], instance))
                {
                    return true;
                }
            }
        }

        return false;
    }

    private bool IsNodeStrictlyOpaque(
        VisibilityGroup group,
        double centerEast,
        double centerNorth,
        float halfDiagMeters,
        float agl)
    {
        if (double.IsNaN(_focusEast) || double.IsNaN(_focusNorth))
        {
            return false;
        }

        return IsNodeStrictlyOpaque(
            group, centerEast, centerNorth, halfDiagMeters, agl, _focusEast, _focusNorth);
    }

    private bool IsNodeStrictlyOpaque(
        VisibilityGroup group,
        double centerEast,
        double centerNorth,
        float halfDiagMeters,
        float agl,
        double camEast,
        double camNorth)
    {
        GetFadeBand(group, out double fadeInEnd, out double fadeOutStart);
        double de = camEast - centerEast;
        double dn = camNorth - centerNorth;
        double horizDist = Math.Sqrt(de * de + dn * dn);
        return StructureStreamingMath.IsStrictlyOpaque(
            horizDist, halfDiagMeters, agl, fadeInEnd, fadeOutStart);
    }

    private void GetFadeBand(VisibilityGroup group, out double fadeInEnd, out double fadeOutStart)
    {
        switch (group)
        {
            case VisibilityGroup.CellBuilding:
                fadeInEnd = -1.0;
                fadeOutStart = EffectiveNearFadeStart;
                break;
            case VisibilityGroup.CellNetwork:
                fadeInEnd = -1.0;
                fadeOutStart = EffectiveNetworkNearFadeStart;
                break;
            case VisibilityGroup.BlockBuilding:
                fadeInEnd = EffectiveNearFadeEnd;
                fadeOutStart = EffectiveFarFadeStart;
                break;
            case VisibilityGroup.BlockNetwork:
                fadeInEnd = -1.0;
                fadeOutStart = EffectiveNetworkFarFadeStart;
                break;
            default:
                fadeInEnd = 0.0;
                fadeOutStart = 0.0;
                break;
        }
    }

    private ShaderMaterial? ResolveMaterial(
        PaletteSet? palette,
        OpaqueMaterialKind kind,
        bool opaque) => kind switch
    {
        OpaqueMaterialKind.Instanced => opaque ? palette?.InstancedMaterialOpaque : palette?.InstancedMaterial,
        OpaqueMaterialKind.Baked => opaque ? palette?.BakedMaterialOpaque : palette?.BakedMaterial,
        OpaqueMaterialKind.Block => opaque ? palette?.BlockMaterialOpaque : palette?.BakedMaterial,
        OpaqueMaterialKind.NetworkRoad => opaque ? _networkRoadOpaqueMaterial : _networkRoadMaterial,
        OpaqueMaterialKind.NetworkBridge => opaque ? _networkBridgeOpaqueMaterial : _networkMaterial,
        _ => null,
    };

    private void ApplyVisibilityToGeometries(List<TrackedGeometry> geometries, bool updateFadeAndBegin)
    {
        float cellSize = (float)_cellSize;
        float blockSize = (float)_blockSize;
        ApplyVisibilityToGeometries(
            geometries,
            updateFadeAndBegin,
            _currentAgl,
            EffectiveNearFadeStart,
            EffectiveNearFadeEnd,
            EffectiveNetworkNearFadeEnd,
            EffectiveFarFadeEnd,
            cellSize,
            blockSize,
            StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveNearFadeEnd, cellSize, _currentAgl),
            StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveNetworkNearFadeEnd, cellSize, _currentAgl),
            StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveFarFadeEnd, blockSize, _currentAgl),
            StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveFarFadeEnd, blockSize, _currentAgl),
            CurrentBuildingFade(block: false),
            CurrentNetworkFade(block: false),
            CurrentBuildingFade(block: true),
            CurrentNetworkFade(block: true));
    }

    private static void ApplyVisibilityToGeometries(
        List<TrackedGeometry> geometries,
        bool updateFadeAndBegin,
        float agl,
        float nearFadeStart,
        float nearFadeEnd,
        float networkNearFadeEnd,
        float farFadeEnd,
        float cellSize,
        float blockSize,
        float cellBuildingEnd,
        float cellNetworkEnd,
        float blockBuildingEnd,
        float blockNetworkEnd,
        Vector4 cellBuildingFade,
        Vector4 cellNetworkFade,
        Vector4 blockBuildingFade,
        Vector4 blockNetworkFade)
    {
        for (int i = 0; i < geometries.Count; i++)
        {
            TrackedGeometry tg = geometries[i];
            if (!GodotObject.IsInstanceValid(tg.Instance))
            {
                continue;
            }

            switch (tg.Group)
            {
                case VisibilityGroup.CellBuilding:
                    tg.Instance.VisibilityRangeEnd = tg.RangeSizeMeters == cellSize
                        ? cellBuildingEnd
                        : StructureStreamingMath.ComputeVisibilityRangeEnd(nearFadeEnd, tg.RangeSizeMeters, agl);
                    if (updateFadeAndBegin)
                    {
                        tg.Instance.SetInstanceShaderParameter("fade", cellBuildingFade);
                    }
                    break;
                case VisibilityGroup.CellNetwork:
                    tg.Instance.VisibilityRangeEnd = tg.RangeSizeMeters == cellSize
                        ? cellNetworkEnd
                        : StructureStreamingMath.ComputeVisibilityRangeEnd(networkNearFadeEnd, tg.RangeSizeMeters, agl);
                    if (updateFadeAndBegin)
                    {
                        tg.Instance.SetInstanceShaderParameter("fade", cellNetworkFade);
                    }
                    break;
                case VisibilityGroup.BlockBuilding:
                    tg.Instance.VisibilityRangeEnd = tg.RangeSizeMeters == blockSize
                        ? blockBuildingEnd
                        : StructureStreamingMath.ComputeVisibilityRangeEnd(farFadeEnd, tg.RangeSizeMeters, agl);
                    if (updateFadeAndBegin)
                    {
                        tg.Instance.VisibilityRangeBegin = Math.Max(nearFadeStart - tg.BeginHalfDiagMeters, 0.0f);
                        tg.Instance.SetInstanceShaderParameter("fade", blockBuildingFade);
                    }
                    break;
                case VisibilityGroup.BlockNetwork:
                    tg.Instance.VisibilityRangeEnd = tg.RangeSizeMeters == blockSize
                        ? blockNetworkEnd
                        : StructureStreamingMath.ComputeVisibilityRangeEnd(farFadeEnd, tg.RangeSizeMeters, agl);
                    if (updateFadeAndBegin)
                    {
                        tg.Instance.SetInstanceShaderParameter("fade", blockNetworkFade);
                    }
                    break;
            }
        }
    }

}
