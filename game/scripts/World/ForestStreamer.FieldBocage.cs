using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Tier B zero-allocation 3D rural field-border bocage hedgerows and emergent hedgerow trees
/// (spec 0079). Mirrors <c>terrain_fields.gdshaderinc</c> 1:1 on the 10,240 m wrap period via
/// <see cref="FieldBocageModel"/> on the <see cref="RoadsideJob"/> worker thread, excluding
/// airfields (<c>field_gap</c>), towns/buildings/roads, water, woods, and steep/alpine slopes,
/// and hands off seamlessly into Tier A normal-mapped terrain hedges at ~1.55–1.95 km.
/// </summary>
public sealed partial class ForestStreamer
{
    private const int FieldHedgeNear0Cap = 3072;
    private const int FieldHedgeNear1Cap = 18432;
    private const int FieldHedgeShadowCap = 4096;
    private const int FieldTreeBucketCount = 5; // 0=Oak, 1=Elm, 2=Ash, 3=OrchardApple, 4=Beech/Lime
    private const int FieldTreeNear0Cap = 1024;
    private const int FieldTreeNear1Cap = 3072;
    private const int FieldTreeShadowCap = 2048;
    private const double BaseFieldHedgeRadiusMeters = 1950.0;
    private const double FieldHedgeShadowMaxMeters = 420.0;
    private const double FieldAirfieldClearanceMeters = 450.0;
    private const double FieldMaxElevationMeters = 550.0;
    private const double FieldMaxSlopeRiseOver8m = 1.95; // ~13.7 deg, matches terrain_common smoothstep(0.17, 0.26)

    private static readonly int[] FieldTreeBucketSpecies =
    {
        ForestSpeciesCatalog.Oak,
        ForestSpeciesCatalog.Elm,
        ForestSpeciesCatalog.Ash,
        ForestSpeciesCatalog.OrchardApple,
        ForestSpeciesCatalog.Lime,
    };

    private ForestLayer? _fieldHedgeNear0A;
    private ForestLayer? _fieldHedgeNear0B;
    private ForestLayer? _fieldHedgeNear1;
    private ForestLayer? _shadowFieldHedge;
    private readonly ForestLayer?[] _fieldTreeNear0 = new ForestLayer?[FieldTreeBucketCount];
    private readonly ForestLayer?[] _fieldTreeNear1 = new ForestLayer?[FieldTreeBucketCount];
    private ForestLayer? _shadowFieldTree;

    private readonly List<FieldBocageCandidate> _fieldBocageScratch = new(16384);
    private readonly List<Instance> _fieldHedgeNear0AList = new(1536);
    private readonly List<Instance> _fieldHedgeNear0BList = new(1536);
    private readonly List<Instance> _fieldHedgeNear1List = new(8192);
    private readonly List<Instance> _shadowFieldHedgeList = new(1536);
    private readonly List<Instance>[] _fieldTreeNear0Lists = new List<Instance>[FieldTreeBucketCount];
    private readonly List<Instance>[] _fieldTreeNear1Lists = new List<Instance>[FieldTreeBucketCount];
    private readonly List<Instance> _shadowFieldTreeList = new(512);

    private void InitFieldBocageLayers()
    {
        if (!_roadsideEnabled || _assets is null)
        {
            return;
        }

        if (_assets.HedgeNearLod0 is { } hedge0A
            && _assets.HedgeNearLod0Alt is { } hedge0B
            && _assets.HedgeNearImpostor is { } hedge1)
        {
            _fieldHedgeNear0A = new ForestLayer(this, "FieldBocageHedgeNear0A", hedge0A, FieldHedgeNear0Cap,
                _uploadBufferPool, aabbHalfExtent: 1050.0f);
            _fieldHedgeNear0B = new ForestLayer(this, "FieldBocageHedgeNear0B", hedge0B, FieldHedgeNear0Cap,
                _uploadBufferPool, aabbHalfExtent: 1050.0f);
            _fieldHedgeNear1 = new ForestLayer(this, "FieldBocageHedgeNear1", hedge1, FieldHedgeNear1Cap,
                _uploadBufferPool, aabbHalfExtent: 2600.0f);
        }

        if (_assets.HedgeShadowProxy is { } hedgeShadow)
        {
            _shadowFieldHedge = new ForestLayer(this, "FieldBocageHedgeShadow", hedgeShadow, FieldHedgeShadowCap,
                _uploadBufferPool, aabbHalfExtent: 950.0f, useCustomData: false);
        }

        for (int b = 0; b < FieldTreeBucketCount; b++)
        {
            int sp = FieldTreeBucketSpecies[b];
            _fieldTreeNear0Lists[b] = new List<Instance>(256);
            _fieldTreeNear1Lists[b] = new List<Instance>(1024);
            if (_assets.NearLod0Variant(sp, b % ForestSpeciesCatalog.CrownVariantCount) is { } tNear0)
            {
                _fieldTreeNear0[b] = new ForestLayer(this, $"FieldBocageTreeNear0_{sp}", tNear0, FieldTreeNear0Cap,
                    _uploadBufferPool, aabbHalfExtent: 1050.0f);
            }
            if (_assets.NearImpostorSpecies(sp) is { } tNear1)
            {
                _fieldTreeNear1[b] = new ForestLayer(this, $"FieldBocageTreeNear1_{sp}", tNear1, FieldTreeNear1Cap,
                    _uploadBufferPool, aabbHalfExtent: 2600.0f);
            }
        }

        if (_assets.BroadleafShadowProxy is { } treeShadow)
        {
            _shadowFieldTree = new ForestLayer(this, "FieldBocageTreeShadow", treeShadow, FieldTreeShadowCap,
                _uploadBufferPool, aabbHalfExtent: 950.0f, useCustomData: false);
        }

        SyncFieldBocageRanges();
    }

    private void SyncFieldBocageRanges()
    {
        if (_assets is null)
        {
            return;
        }

        double rangeScale = Math.Clamp(_detailScale, 0.55, 1.15);
        float fadeEnd = (float)Math.Clamp(BaseFieldHedgeRadiusMeters * rangeScale, 1200.0, 2150.0);
        float fadeStart = MathF.Max((float)_lodRanges.NearFadeEnd + 180.0f, fadeEnd - 400.0f);
        _assets.SetFieldHedgeFadeRange(fadeStart, fadeEnd);
    }

    private void ClearFieldBocageLists()
    {
        _fieldHedgeNear0AList.Clear();
        _fieldHedgeNear0BList.Clear();
        _fieldHedgeNear1List.Clear();
        _shadowFieldHedgeList.Clear();
        _shadowFieldTreeList.Clear();
        for (int b = 0; b < FieldTreeBucketCount; b++)
        {
            _fieldTreeNear0Lists[b]?.Clear();
            _fieldTreeNear1Lists[b]?.Clear();
        }
    }

    private void SetFieldBocageShadowCasting(GeometryInstance3D.ShadowCastingSetting shadowSetting)
    {
        _shadowFieldHedge?.SetShadowCasting(shadowSetting);
        _shadowFieldTree?.SetShadowCasting(shadowSetting);
    }

    private void BuildFieldBocageInstances(RoadsideJob job)
    {
        if (_fieldHedgeNear0A is null || job.Agl > 1650.0)
        {
            return;
        }

        double rangeScale = Math.Clamp(_detailScale, 0.55, 1.15);
        double hedgeFadeEnd = Math.Clamp(BaseFieldHedgeRadiusMeters * rangeScale, 1200.0, 2150.0);
        // Project 3D fade shell to horizontal placement radius + refocus drift buffer.
        double max3d = hedgeFadeEnd + 80.0;
        double minDy = Math.Max(0.0, job.Agl - 180.0);
        if (minDy >= max3d)
        {
            return;
        }

        double horizRadius = Math.Min(hedgeFadeEnd + NearRefocus, Math.Sqrt(max3d * max3d - minDy * minDy) + NearRefocus);
        double lod0MaxSq = job.NearLod0Radius * job.NearLod0Radius;
        double shadowMaxSq = (FieldHedgeShadowMaxMeters + NearRefocus) * (FieldHedgeShadowMaxMeters + NearRefocus);

        (double lonDeg, double latDeg) = ResolveApproxLonLat(job.Globe, job.East, job.North);
        double small = FieldBocageModel.ComputeBocageSmallFactor(lonDeg, latDeg);
        double approxGround = _map.HeightAt(job.East, job.North);

        FieldBocageModel.GenerateCandidates(
            job.East, job.North, horizRadius, small, lonDeg, latDeg, approxGround, _fieldBocageScratch);

        for (int i = 0; i < _fieldBocageScratch.Count; i++)
        {
            FieldBocageCandidate c = _fieldBocageScratch[i];
            if (Airfield.IsInClearZone(c.East, c.North, FieldAirfieldClearanceMeters)
                || _precincts?.Contains(c.East, c.North) == true
                || job.Exclusions.IsBlocked(c.East, c.North)
                || IsInResidentForest(job.TileMap, c.East, c.North))
            {
                continue;
            }

            if (c.Kind == FieldBocageKind.HedgeSegment)
            {
                // Keep 7 m hedge banks clear of farmhouse footprints and rural roads at both ends.
                double tx = Math.Cos(c.YawRad) * 3.1;
                double tn = Math.Sin(c.YawRad) * 3.1;
                if (job.Exclusions.IsBlocked(c.East + tx, c.North + tn)
                    || job.Exclusions.IsBlocked(c.East - tx, c.North - tn))
                {
                    continue;
                }
            }

            double ground = _map.HeightAt(c.East, c.North);
            if (ground < 3.5 || ground > FieldMaxElevationMeters || IsWaterAt(c.East, c.North, ground)
                || ShouldSkipAlpineRoadside(job.Globe, job.East, job.North, c.East, c.North, ground))
            {
                continue;
            }

            // Skip steep hill/cliff slopes (matching terrain_common.gdshaderinc's field_w slope cutoff).
            double hE = _map.HeightAt(c.East + 4.0, c.North);
            double hW = _map.HeightAt(c.East - 4.0, c.North);
            double hN = _map.HeightAt(c.East, c.North + 4.0);
            double hS = _map.HeightAt(c.East, c.North - 4.0);
            if (Math.Abs(hE - hW) > FieldMaxSlopeRiseOver8m || Math.Abs(hN - hS) > FieldMaxSlopeRiseOver8m)
            {
                continue;
            }

            double de = c.East - job.East;
            double dn = c.North - job.North;
            double distSq = de * de + dn * dn;

            if (c.Kind == FieldBocageKind.HedgeSegment)
            {
                var basis = Basis.Identity.Rotated(Vector3.Up, c.YawRad)
                    .Scaled(new Vector3(c.LengthScale, c.HeightScale, c.WidthScale));
                // Pass unscaled local mesh height (3.45 m) matching VERTEX.y in tree.gdshader.
                float hedgeHeightNorm = (float)ForestSpeciesCatalog.EncodeShaderHeight(3.45);
                var inst = new Instance
                {
                    Transform = TreeTransform(job.Globe, job.Anchor, c.East, c.North, (float)ground, basis),
                    Custom = new Color(
                        c.Phase,
                        1.0f,
                        (float)ForestSpeciesCatalog.EncodeShaderSpecies(ForestSpeciesCatalog.Oak),
                        hedgeHeightNorm),
                };

                if (distSq <= lod0MaxSq)
                {
                    if (c.VariantIndex == 0)
                    {
                        if (_fieldHedgeNear0AList.Count < FieldHedgeNear0Cap)
                        {
                            _fieldHedgeNear0AList.Add(inst);
                        }
                    }
                    else if (_fieldHedgeNear0BList.Count < FieldHedgeNear0Cap)
                    {
                        _fieldHedgeNear0BList.Add(inst);
                    }

                    if (job.ShadowsEnabled && distSq <= shadowMaxSq
                        && _shadowFieldHedge is not null
                        && _shadowFieldHedgeList.Count < FieldHedgeShadowCap)
                    {
                        _shadowFieldHedgeList.Add(new Instance { Transform = inst.Transform });
                    }
                }

                if (_fieldHedgeNear1List.Count < FieldHedgeNear1Cap)
                {
                    _fieldHedgeNear1List.Add(inst);
                }
            }
            else
            {
                int bucket = MapFieldTreeBucket(c.SpeciesIndex);
                int sp = FieldTreeBucketSpecies[bucket];
                float nomH = (float)ForestSpeciesCatalog.NominalHeightMeters(sp);
                float nomW = (float)ForestSpeciesCatalog.CrownWidthMeters(sp) * 1.28f;
                var basis = Basis.Identity.Rotated(Vector3.Up, c.YawRad)
                    .Scaled(new Vector3(c.WidthScale, c.HeightScale, c.WidthScale));
                var inst = new Instance
                {
                    Transform = TreeTransform(job.Globe, job.Anchor, c.East, c.North, (float)ground, basis),
                    Custom = new Color(
                        c.Phase,
                        ForestSpeciesCatalog.IsDeciduous(sp) ? 1.0f : 0.0f,
                        (float)ForestSpeciesCatalog.EncodeShaderSpecies(sp),
                        (float)ForestSpeciesCatalog.EncodeShaderHeight(nomH)),
                };

                if (distSq <= lod0MaxSq)
                {
                    List<Instance>? list0 = _fieldTreeNear0Lists[bucket];
                    if (list0 is not null && list0.Count < FieldTreeNear0Cap)
                    {
                        list0.Add(inst);
                        if (job.ShadowsEnabled && distSq <= shadowMaxSq
                            && _shadowFieldTree is not null
                            && _shadowFieldTreeList.Count < FieldTreeShadowCap)
                        {
                            var shadowBasis = Basis.Identity.Rotated(Vector3.Up, c.YawRad)
                                .Scaled(new Vector3(nomW * c.WidthScale, nomH * c.HeightScale, nomW * c.WidthScale));
                            _shadowFieldTreeList.Add(new Instance
                            {
                                Transform = TreeTransform(job.Globe, job.Anchor, c.East, c.North, (float)ground, shadowBasis),
                            });
                        }
                    }
                }

                List<Instance>? list1 = _fieldTreeNear1Lists[bucket];
                if (list1 is not null && list1.Count < FieldTreeNear1Cap)
                {
                    list1.Add(inst);
                }
            }
        }
    }

    private static int MapFieldTreeBucket(int speciesIndex) => speciesIndex switch
    {
        ForestSpeciesCatalog.Elm => 1,
        ForestSpeciesCatalog.Ash => 2,
        ForestSpeciesCatalog.OrchardApple => 3,
        ForestSpeciesCatalog.Lime or ForestSpeciesCatalog.Beech or ForestSpeciesCatalog.Birch => 4,
        _ => 0, // Oak
    };

    private (ForestLayer? Layer, List<Instance>? List) GetFieldBocageUploadTarget(int idx) => idx switch
    {
        0 => (_fieldHedgeNear0A, _fieldHedgeNear0AList),
        1 => (_fieldHedgeNear0B, _fieldHedgeNear0BList),
        2 => (_fieldHedgeNear1, _fieldHedgeNear1List),
        3 => (_shadowFieldHedge, _shadowFieldHedgeList),
        4 => (_shadowFieldTree, _shadowFieldTreeList),
        >= 5 and < 5 + FieldTreeBucketCount => (_fieldTreeNear0[idx - 5], _fieldTreeNear0Lists[idx - 5]),
        >= 5 + FieldTreeBucketCount and < 5 + FieldTreeBucketCount * 2 =>
            (_fieldTreeNear1[idx - (5 + FieldTreeBucketCount)], _fieldTreeNear1Lists[idx - (5 + FieldTreeBucketCount)]),
        _ => (null, null),
    };

    private const int FieldBocageUploadLayerCount = 5 + FieldTreeBucketCount * 2;

    private int SumFieldBocageNearInstances()
    {
        int total = 0;
        if (_fieldHedgeNear0A is not null) total += _fieldHedgeNear0A.ActiveVisibleCount;
        if (_fieldHedgeNear0B is not null) total += _fieldHedgeNear0B.ActiveVisibleCount;
        if (_fieldHedgeNear1 is not null) total += _fieldHedgeNear1.ActiveVisibleCount;
        for (int b = 0; b < FieldTreeBucketCount; b++)
        {
            if (_fieldTreeNear0[b] is { } l0) total += l0.ActiveVisibleCount;
            if (_fieldTreeNear1[b] is { } l1) total += l1.ActiveVisibleCount;
        }
        return total;
    }
}
