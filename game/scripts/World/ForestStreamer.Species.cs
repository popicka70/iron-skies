using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Expanded 10-forest-species × 3 crown-variant streaming layers and regional species
/// routing for <see cref="ForestStreamer"/> (spec 0079). Keeps <c>ForestStreamer.cs</c>
/// under its file-size ratchet while reusing pooled lists and cached-RID
/// <see cref="RenderingServer.MultimeshSetBuffer"/> bulk uploads (0 B/frame steady state).
/// </summary>
public sealed partial class ForestStreamer
{
    private const int ExpandedForestSpeciesCount = ForestSpeciesCatalog.TotalSpeciesCount;
    private const int ExpandedVariantCount = ForestSpeciesCatalog.CrownVariantCount;
    private const int ExpandedNear0SlotCount = ExpandedForestSpeciesCount * ExpandedVariantCount;
    private const int ExpandedNear0Capacity = 3072;
    private const int ExpandedNear1Capacity = 24576;
    private const int ExpandedMidCapacity = 49152;

    private readonly List<Instance>[] _spNear0Lists = new List<Instance>[ExpandedNear0SlotCount];
    private readonly List<Instance>[] _spNear1Lists = new List<Instance>[ExpandedForestSpeciesCount];
    private readonly List<Instance>[] _spMidLists = new List<Instance>[ExpandedForestSpeciesCount];
    private readonly ForestLayer?[] _spNear0Layers = new ForestLayer?[ExpandedNear0SlotCount];
    private readonly ForestLayer?[] _spNear1Layers = new ForestLayer?[ExpandedForestSpeciesCount];
    private readonly ForestLayer?[] _spMidLayers = new ForestLayer?[ExpandedForestSpeciesCount];
    private readonly float[] _spShadowWidth = new float[ExpandedForestSpeciesCount];
    private readonly float[] _spShadowHeight = new float[ExpandedForestSpeciesCount];

    private void InitExpandedSpeciesLayers()
    {
        if (_assets is null)
        {
            return;
        }

        for (int s = 0; s < ExpandedForestSpeciesCount; s++)
        {
            ref readonly ForestSpeciesProfile profile = ref ForestSpeciesCatalog.GetProfile(s);
            float spread = profile.IsConifer ? 1.44f : 1.32f;
            _spShadowWidth[s] = (float)profile.CrownWidthMeters * spread;
            _spShadowHeight[s] = (float)profile.HeightMeters;

            for (int v = 0; v < ExpandedVariantCount; v++)
            {
                int slot = s * ExpandedVariantCount + v;
                _spNear0Lists[slot] = new List<Instance>(1024);
                if (_assets.NearLod0Variant(s, v) is { } nearMesh)
                {
                    _spNear0Layers[slot] = new ForestLayer(
                        this, $"ForestNear0_{s}_{v}", nearMesh, ExpandedNear0Capacity,
                        _uploadBufferPool, aabbHalfExtent: 1050.0f);
                }
            }

            _spNear1Lists[s] = new List<Instance>(4096);
            if (_assets.NearImpostorSpecies(s) is { } nearImp)
            {
                _spNear1Layers[s] = new ForestLayer(
                    this, $"ForestNear1_{s}", nearImp, ExpandedNear1Capacity,
                    _uploadBufferPool, aabbHalfExtent: 2600.0f);
            }

            _spMidLists[s] = new List<Instance>(8192);
            if (_assets.MidSpeciesMesh(s) is { } midMesh)
            {
                _spMidLayers[s] = new ForestLayer(
                    this, $"ForestMid_{s}", midMesh, ExpandedMidCapacity,
                    _uploadBufferPool, aabbHalfExtent: 11000.0f);
            }
        }
    }

    private void ClearExpandedNearLists()
    {
        for (int i = 0; i < ExpandedNear0SlotCount; i++)
        {
            _spNear0Lists[i]?.Clear();
        }

        for (int s = 0; s < ExpandedForestSpeciesCount; s++)
        {
            _spNear1Lists[s]?.Clear();
        }
    }

    private void ClearExpandedMidLists()
    {
        for (int s = 0; s < ExpandedForestSpeciesCount; s++)
        {
            _spMidLists[s]?.Clear();
        }
    }

    private bool TryAddExpandedNearTree(
        NearJob job,
        int baseTileSpecies,
        uint speciesHash,
        bool isSwamp,
        double east,
        double north,
        float ground,
        double distance,
        float scale,
        float yaw,
        float phase,
        bool wantLod0,
        bool wantImpostor)
    {
        if (!TryEvaluateAlpineTree(
                ref _nearAlpineGeo, job.Globe, job.East, job.North,
                east, north, ground, speciesHash,
                out double lonDeg, out double latDeg, out AlpineTreeEvaluation alpine))
        {
            return false;
        }

        int species = ForestSpeciesCatalog.ResolveRegionalSpecies(
            baseTileSpecies, lonDeg, latDeg, ground, speciesHash, isSwamp);
        species = AlpineTreelineModel.ResolveAlpineSpecies(
            species, alpine.ConiferBias, alpine.KrummholzFactor, alpine.Range, speciesHash);
        int variant = ForestSpeciesCatalog.PickCrownVariant(speciesHash);
        float nomHeight = (float)ForestSpeciesCatalog.NominalHeightMeters(species);
        float scaleW = scale * (float)alpine.WidthScale;
        float scaleH = scale * (float)alpine.HeightScale;

        var basis = Basis.Identity.Rotated(Vector3.Up, yaw)
            .Scaled(new Vector3(scaleW, scaleH, scaleW));
        var instance = new Instance
        {
            Transform = TreeTransform(job.Globe, job.Anchor, east, north, ground, basis),
            Custom = new Color(
                phase,
                ForestSpeciesCatalog.IsDeciduous(species) ? 1.0f : 0.0f,
                (float)ForestSpeciesCatalog.EncodeShaderSpecies(species),
                (float)ForestSpeciesCatalog.EncodeShaderHeight(nomHeight)),
        };

        bool placedAny = false;
        if (wantLod0)
        {
            int slot = species * ExpandedVariantCount + variant;
            ForestLayer? layer0 = _spNear0Layers[slot];
            List<Instance>? list0 = _spNear0Lists[slot];
            if (layer0 is not null && list0 is not null && list0.Count < layer0.Capacity)
            {
                list0.Add(instance);
                placedAny = true;
                if (job.ShadowsEnabled
                    && alpine.HeightScale >= 0.40
                    && distance <= ForestVisualParams.DefaultShadowCullDistanceMeters + NearRefocus)
                {
                    float sw = _spShadowWidth[species] * scaleW;
                    float sh = _spShadowHeight[species] * scaleH;
                    var shadowBasis = Basis.Identity.Rotated(Vector3.Up, yaw)
                        .Scaled(new Vector3(sw, sh, sw));
                    var shadowInst = new Instance
                    {
                        Transform = TreeTransform(job.Globe, job.Anchor, east, north, ground, shadowBasis),
                    };
                    if (species is ForestSpeciesCatalog.Spruce or ForestSpeciesCatalog.SilverFir)
                    {
                        if (_shadowConifer is not null && _shadowConiferList.Count < _shadowConifer.Capacity)
                        {
                            _shadowConiferList.Add(shadowInst);
                        }
                    }
                    else if (_shadowBroadleaf is not null && _shadowBroadleafList.Count < _shadowBroadleaf.Capacity)
                    {
                        _shadowBroadleafList.Add(shadowInst);
                    }
                }
            }
        }

        if (wantImpostor)
        {
            ForestLayer? layer1 = _spNear1Layers[species];
            List<Instance>? list1 = _spNear1Lists[species];
            if (layer1 is not null && list1 is not null && list1.Count < layer1.Capacity)
            {
                list1.Add(instance);
                placedAny = true;
            }
        }

        return placedAny;
    }

    private bool TryAddExpandedMidTree(
        MidJob job,
        ForestTile tile,
        int cell,
        int cx,
        int cy,
        int baseTileSpecies,
        uint speciesHash,
        bool isSwamp,
        double east,
        double north,
        float ground,
        double distance,
        float scale,
        float yaw,
        float phase)
    {
        // Pillar 4 (spec 0079): beyond 3.2 km our continuous bumpy crown-dome canopy surface
        // carries closed forest interiors; preserve full density along wood edges/clearings
        // while trimming deep interior billboard overdraw by 50%.
        if (distance > 3200.0 && IsDeepInteriorForestCell(tile, cell, cx, cy)
            && ((speciesHash >> 4) & 1u) != 0u)
        {
            return false;
        }

        if (!TryEvaluateAlpineTree(
                ref _midAlpineGeo, job.Globe, job.East, job.North,
                east, north, ground, speciesHash,
                out double lonDeg, out double latDeg, out AlpineTreeEvaluation alpine))
        {
            return false;
        }

        int species = ForestSpeciesCatalog.ResolveRegionalSpecies(
            baseTileSpecies, lonDeg, latDeg, ground, speciesHash, isSwamp);
        species = AlpineTreelineModel.ResolveAlpineSpecies(
            species, alpine.ConiferBias, alpine.KrummholzFactor, alpine.Range, speciesHash);
        ForestLayer? layer = _spMidLayers[species];
        List<Instance>? list = _spMidLists[species];
        if (layer is null || list is null || list.Count >= layer.Capacity)
        {
            return false;
        }

        float farFill = distance > 3800.0 ? 1.16f : (distance > 2700.0 ? 1.07f : 1.0f);
        float nomHeight = (float)ForestSpeciesCatalog.NominalHeightMeters(species);
        float scaleW = scale * farFill * (float)alpine.WidthScale;
        float scaleH = scale * (float)alpine.HeightScale;
        var basis = Basis.Identity.Rotated(Vector3.Up, yaw)
            .Scaled(new Vector3(scaleW, scaleH, scaleW));
        list.Add(new Instance
        {
            Transform = TreeTransform(job.Globe, job.Anchor, east, north, ground, basis),
            Custom = new Color(
                phase,
                ForestSpeciesCatalog.IsDeciduous(species) ? 1.0f : 0.0f,
                (float)ForestSpeciesCatalog.EncodeShaderSpecies(species),
                (float)ForestSpeciesCatalog.EncodeShaderHeight(nomHeight)),
        });
        return true;
    }

    private static bool IsDeepInteriorForestCell(ForestTile tile, int cell, int cx, int cy)
    {
        if (cx <= 0 || cx >= tile.MaskWidth - 1 || cy <= 0 || cy >= tile.MaskHeight - 1)
        {
            return false;
        }

        int w = tile.MaskWidth;
        return tile.Covered(cell - 1)
            && tile.Covered(cell + 1)
            && tile.Covered(cell - w)
            && tile.Covered(cell + w);
    }

    private (double LonDeg, double LatDeg) ResolveApproxLonLat(
        GlobeRender? globe, double east, double north)
    {
        if (globe is not null)
        {
            ZoneOrGlobeSurface(globe, east, north, out Vector2 geoUv);
            return (geoUv.X, -geoUv.Y);
        }

        return ForestSpeciesCatalog.ApproxLonLatFromLocalMeters(east, north);
    }

    private void StepExpandedNearUpload(NearJob job, long start)
    {
        int totalLayers = ExpandedNear0SlotCount + ExpandedForestSpeciesCount
            + (_shadowBroadleaf is not null ? 2 : 0);
        int bulkUploads = 0;
        while (job.UploadLayer < totalLayers)
        {
            ForestLayer? layer;
            List<Instance>? list;
            if (job.UploadLayer < ExpandedNear0SlotCount)
            {
                layer = _spNear0Layers[job.UploadLayer];
                list = _spNear0Lists[job.UploadLayer];
            }
            else if (job.UploadLayer < ExpandedNear0SlotCount + ExpandedForestSpeciesCount)
            {
                int sp = job.UploadLayer - ExpandedNear0SlotCount;
                layer = _spNear1Layers[sp];
                list = _spNear1Lists[sp];
            }
            else if (job.UploadLayer == ExpandedNear0SlotCount + ExpandedForestSpeciesCount)
            {
                layer = _shadowBroadleaf;
                list = _shadowBroadleafList;
            }
            else
            {
                layer = _shadowConifer;
                list = _shadowConiferList;
            }

            job.UploadLayer++;
            if (layer is null || list is null)
            {
                continue;
            }

            int buffer = layer.Inactive;
            BeginUpload(layer, buffer, job.East, job.North);
            layer.WriteBulk(buffer, list);
            if (list.Count > 0 && (list.Count > 512 || layer.Capacity >= 16384))
            {
                bulkUploads++;
            }

            if (start != long.MaxValue
                && job.UploadLayer < totalLayers
                && (bulkUploads >= 1 || (list.Count > 0 && Exceeded(start))))
            {
                return;
            }
        }

        NearInstances = SumNearInstances();
        _nearJob = null;
        if (_midDirty && !Exceeded(start))
        {
            StartMidJob(synchronous: start == long.MaxValue);
        }
    }

    private void StepExpandedMidUpload(MidJob job, long start)
    {
        int bulkUploads = 0;
        while (job.UploadLayer < ExpandedForestSpeciesCount)
        {
            ForestLayer? layer = _spMidLayers[job.UploadLayer];
            List<Instance>? list = _spMidLists[job.UploadLayer];
            job.UploadLayer++;
            if (layer is null || list is null)
            {
                continue;
            }

            int buffer = layer.Inactive;
            BeginUpload(layer, buffer, job.East, job.North);
            layer.WriteBulk(buffer, list);
            if (list.Count > 0 && (list.Count > 512 || layer.Capacity >= 16384))
            {
                bulkUploads++;
            }

            if (start != long.MaxValue
                && job.UploadLayer < ExpandedForestSpeciesCount
                && (bulkUploads >= 1 || (list.Count > 0 && Exceeded(start))))
            {
                return;
            }
        }

        MidInstances = SumMidInstances();
        _midJob = null;
    }

    private int SumExpandedNearInstances()
    {
        int total = 0;
        for (int i = 0; i < ExpandedNear0SlotCount; i++)
        {
            if (_spNear0Layers[i] is { } l) total += l.ActiveVisibleCount;
        }

        for (int s = 0; s < ExpandedForestSpeciesCount; s++)
        {
            if (_spNear1Layers[s] is { } l) total += l.ActiveVisibleCount;
        }

        return total;
    }

    private int SumExpandedMidInstances()
    {
        int total = 0;
        for (int s = 0; s < ExpandedForestSpeciesCount; s++)
        {
            if (_spMidLayers[s] is { } l) total += l.ActiveVisibleCount;
        }

        return total;
    }
}
