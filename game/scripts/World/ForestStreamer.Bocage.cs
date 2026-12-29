using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class ForestStreamer
{
    private const int MaxHedgeNear0 = 8192;
    private const int MaxHedgeNear1 = 8192;
    private const int MaxHedgeMid = 16384;
    private const int MaxRoadBroadleafNear0 = 2048;
    private const int MaxRoadBroadleafNear1 = 4096;
    private const int MaxRoadBroadleafMid = 8192;
    private const double HedgeMidMaxSq = 2600.0 * 2600.0;

    private ForestLayer? _hedgeNear0;
    private ForestLayer? _hedgeNear1;
    private ForestLayer? _hedgeMid;
    private ForestLayer? _roadBroadleafNear0;
    private ForestLayer? _roadBroadleafNear1;
    private ForestLayer? _roadBroadleafMid;
    private ForestLayer? _shadowRoadBroadleaf;

    private readonly List<Instance> _hedgeNear0List = new(2048);
    private readonly List<Instance> _hedgeNear1List = new(2048);
    private readonly List<Instance> _hedgeMidList = new(4096);
    private readonly List<Instance> _roadBroadleafNear0List = new(512);
    private readonly List<Instance> _roadBroadleafNear1List = new(1024);
    private readonly List<Instance> _roadBroadleafMidList = new(2048);
    private readonly List<Instance> _shadowRoadBroadleafList = new(512);

    private float _surfaceSssScale = 1.0f;

    /// <summary>Share of the light through leaves that the clouds leave.</summary>
    public void SetSssScale(float sssScale, bool force = false)
    {
        _surfaceSssScale = sssScale;
        _assets?.SetSssScale(sssScale, force);
    }

    private void InitBocageLayers()
    {
        if (!_roadsideEnabled || _assets is null)
        {
            return;
        }

        if (_assets.HedgeNearLod0 is { } hedgeNear0
            && _assets.HedgeNearImpostor is { } hedgeNear1
            && _assets.HedgeMid is { } hedgeMid)
        {
            _hedgeNear0 = new ForestLayer(this, "RoadsideHedgeNear0", hedgeNear0, MaxHedgeNear0,
                _uploadBufferPool, aabbHalfExtent: 1050.0f);
            _hedgeNear1 = new ForestLayer(this, "RoadsideHedgeNear1", hedgeNear1, MaxHedgeNear1,
                _uploadBufferPool, aabbHalfExtent: 2600.0f);
            _hedgeMid = new ForestLayer(this, "RoadsideHedgeMid", hedgeMid, MaxHedgeMid,
                _uploadBufferPool, aabbHalfExtent: 3200.0f);
        }

        if (_assets.NearLod0Variant(ForestSpeciesCatalog.Oak, 0) is { } oakNear0
            && _assets.NearImpostorSpecies(ForestSpeciesCatalog.Oak) is { } oakNear1
            && _assets.MidSpeciesMesh(ForestSpeciesCatalog.Oak) is { } oakMid)
        {
            _roadBroadleafNear0 = new ForestLayer(this, "RoadsideOakNear0", oakNear0, MaxRoadBroadleafNear0,
                _uploadBufferPool, aabbHalfExtent: 1050.0f);
            _roadBroadleafNear1 = new ForestLayer(this, "RoadsideOakNear1", oakNear1, MaxRoadBroadleafNear1,
                _uploadBufferPool, aabbHalfExtent: 2600.0f);
            _roadBroadleafMid = new ForestLayer(this, "RoadsideOakMid", oakMid, MaxRoadBroadleafMid,
                _uploadBufferPool, aabbHalfExtent: 9500.0f);
        }

        if (_assets.BroadleafShadowProxy is { } oakShadow)
        {
            _shadowRoadBroadleaf = new ForestLayer(this, "RoadsideOakShadow", oakShadow, MaxRoadBroadleafNear0,
                _uploadBufferPool, aabbHalfExtent: 950.0f, useCustomData: false);
        }

        InitFieldBocageLayers();
        _assets.SetSssScale(_surfaceSssScale, force: true);
    }

    private void ClearBocageRoadsideLists()
    {
        _hedgeNear0List.Clear();
        _hedgeNear1List.Clear();
        _hedgeMidList.Clear();
        _roadBroadleafNear0List.Clear();
        _roadBroadleafNear1List.Clear();
        _roadBroadleafMidList.Clear();
        _shadowRoadBroadleafList.Clear();
        ClearFieldBocageLists();
    }

    private void AddBocageRoadsideCandidate(
        RoadsideJob job,
        in RoadsideTreeCandidate c,
        double distSq,
        double lod0MaxSq,
        bool wantNear,
        bool wantMid,
        float ground)
    {
        if (c.Kind == RoadsideAvenuePlanner.KindHedgerow)
        {
            float sx = c.Scale * (0.94f + 0.22f * ((c.Phase * 7.13f) % 1.0f));
            float sy = c.Scale * (0.86f + 0.28f * ((c.Phase * 3.71f) % 1.0f));
            var basis = Basis.Identity.Rotated(Vector3.Up, c.Yaw).Scaled(new Vector3(sx, sy, sx));
            var instance = new Instance
            {
                Transform = TreeTransform(job.Globe, job.Anchor, c.East, c.North, ground, basis),
                Custom = new Color(
                    c.Phase,
                    1.0f,
                    (float)ForestSpeciesCatalog.EncodeShaderSpecies(ForestSpeciesCatalog.Oak),
                    (float)ForestSpeciesCatalog.EncodeShaderHeight(3.45)),
            };
            if (wantNear)
            {
                if (distSq <= lod0MaxSq && _hedgeNear0List.Count < MaxHedgeNear0)
                {
                    _hedgeNear0List.Add(instance);
                }

                if (_hedgeNear1List.Count < MaxHedgeNear1)
                {
                    _hedgeNear1List.Add(instance);
                }
            }

            if (wantMid && distSq <= HedgeMidMaxSq && _hedgeMidList.Count < MaxHedgeMid)
            {
                _hedgeMidList.Add(instance);
            }

            return;
        }

        var oakBasis = Basis.Identity.Rotated(Vector3.Up, c.Yaw).Scaled(new Vector3(c.Scale, c.Scale, c.Scale));
        var oakInst = new Instance
        {
            Transform = TreeTransform(job.Globe, job.Anchor, c.East, c.North, ground, oakBasis),
            Custom = new Color(
                c.Phase,
                1.0f,
                (float)ForestSpeciesCatalog.EncodeShaderSpecies(ForestSpeciesCatalog.Oak),
                (float)ForestSpeciesCatalog.EncodeShaderHeight(ForestSpeciesCatalog.NominalHeightMeters(ForestSpeciesCatalog.Oak))),
        };
        if (wantNear)
        {
            if (distSq <= lod0MaxSq && _roadBroadleafNear0List.Count < MaxRoadBroadleafNear0)
            {
                _roadBroadleafNear0List.Add(oakInst);
                if (job.ShadowsEnabled && _shadowRoadBroadleaf is not null
                    && _shadowRoadBroadleafList.Count < _shadowRoadBroadleaf.Capacity)
                {
                    var shadowBasis = Basis.Identity.Rotated(Vector3.Up, c.Yaw)
                        .Scaled(new Vector3(8.5f * c.Scale, 22.0f * c.Scale, 8.5f * c.Scale));
                    _shadowRoadBroadleafList.Add(new Instance
                    {
                        Transform = TreeTransform(job.Globe, job.Anchor, c.East, c.North, ground, shadowBasis),
                    });
                }
            }

            if (_roadBroadleafNear1List.Count < MaxRoadBroadleafNear1)
            {
                _roadBroadleafNear1List.Add(oakInst);
            }
        }

        if (wantMid && _roadBroadleafMidList.Count < MaxRoadBroadleafMid)
        {
            _roadBroadleafMidList.Add(oakInst);
        }
    }

    private void StepRoadsideUploadAll(RoadsideJob job, long start)
    {
        const int RoadsideBaseLayers = 11;
        const int TotalLayers = RoadsideBaseLayers + FieldBocageUploadLayerCount;
        int bulkUploads = 0;
        while (job.UploadLayer < TotalLayers)
        {
            (ForestLayer? layer, List<Instance>? list) = job.UploadLayer < RoadsideBaseLayers
                ? job.UploadLayer switch
                {
                    0 => (_poplarNear0, _poplarNear0List),
                    1 => (_poplarNear1, _poplarNear1List),
                    2 => (_poplarMid, _poplarMidList),
                    3 => (_shadowPoplar, _shadowPoplarList),
                    4 => (_hedgeNear0, _hedgeNear0List),
                    5 => (_hedgeNear1, _hedgeNear1List),
                    6 => (_hedgeMid, _hedgeMidList),
                    7 => (_roadBroadleafNear0, _roadBroadleafNear0List),
                    8 => (_roadBroadleafNear1, _roadBroadleafNear1List),
                    9 => (_roadBroadleafMid, _roadBroadleafMidList),
                    _ => (_shadowRoadBroadleaf, _shadowRoadBroadleafList),
                }
                : GetFieldBocageUploadTarget(job.UploadLayer - RoadsideBaseLayers);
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
                && job.UploadLayer < TotalLayers
                && (bulkUploads >= 1 || (list.Count > 0 && Exceeded(start))))
            {
                return;
            }
        }

        NearInstances = SumNearInstances();
        MidInstances = SumMidInstances();
        _roadsideJob = null;
    }

    private int SumBocageNearInstances()
    {
        int total = 0;
        if (_hedgeNear0 is not null) total += _hedgeNear0.ActiveVisibleCount;
        if (_hedgeNear1 is not null) total += _hedgeNear1.ActiveVisibleCount;
        if (_roadBroadleafNear0 is not null) total += _roadBroadleafNear0.ActiveVisibleCount;
        if (_roadBroadleafNear1 is not null) total += _roadBroadleafNear1.ActiveVisibleCount;
        return total + SumFieldBocageNearInstances();
    }

    private int SumBocageMidInstances()
    {
        int total = 0;
        if (_hedgeMid is not null) total += _hedgeMid.ActiveVisibleCount;
        if (_roadBroadleafMid is not null) total += _roadBroadleafMid.ActiveVisibleCount;
        return total;
    }
}
