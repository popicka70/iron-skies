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

    private float _surfaceWetness;
    private float _surfaceSnow;
    private float _surfaceSssScale = 1.0f;

    public void SetSurfaceWeather(float wetness, float snow, float sssScale, bool force = false)
    {
        _surfaceWetness = wetness;
        _surfaceSnow = snow;
        _surfaceSssScale = sssScale;
        _assets?.SetSurfaceWeather(wetness, snow, sssScale, force);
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

        if (_assets.NearLod0(0) is { } oakNear0
            && _assets.NearImpostor(0) is { } oakNear1
            && _assets.Mid(0) is { } oakMid)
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

        _assets.SetSurfaceWeather(_surfaceWetness, _surfaceSnow, _surfaceSssScale, force: true);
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
            float sx = c.Scale * (0.92f + 0.22f * ((c.Phase * 7.13f) % 1.0f));
            float sy = c.Scale * (0.85f + 0.28f * ((c.Phase * 3.71f) % 1.0f));
            var basis = Basis.Identity.Rotated(Vector3.Up, c.Yaw).Scaled(new Vector3(sx, sy, sx));
            var instance = new Instance
            {
                Transform = TreeTransform(job.Globe, job.Anchor, c.East, c.North, ground, basis),
                Custom = new Color(c.Phase, 1.0f, 0.0f, 0.0f),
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
            Custom = new Color(c.Phase, 1.0f, 0.0f, 0.0f),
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
        const int TotalLayers = 11;
        int bulkUploads = 0;
        while (job.UploadLayer < TotalLayers)
        {
            (ForestLayer? layer, List<Instance>? list) = job.UploadLayer switch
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
            };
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
        if (_hedgeNear0 is { Active: >= 0 }) total += _hedgeNear0.Buffers[_hedgeNear0.Active].VisibleInstanceCount;
        if (_hedgeNear1 is { Active: >= 0 }) total += _hedgeNear1.Buffers[_hedgeNear1.Active].VisibleInstanceCount;
        if (_roadBroadleafNear0 is { Active: >= 0 }) total += _roadBroadleafNear0.Buffers[_roadBroadleafNear0.Active].VisibleInstanceCount;
        if (_roadBroadleafNear1 is { Active: >= 0 }) total += _roadBroadleafNear1.Buffers[_roadBroadleafNear1.Active].VisibleInstanceCount;
        return total;
    }

    private int SumBocageMidInstances()
    {
        int total = 0;
        if (_hedgeMid is { Active: >= 0 }) total += _hedgeMid.Buffers[_hedgeMid.Active].VisibleInstanceCount;
        if (_roadBroadleafMid is { Active: >= 0 }) total += _roadBroadleafMid.Buffers[_roadBroadleafMid.Active].VisibleInstanceCount;
        return total;
    }
}
