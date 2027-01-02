using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class StructureStreamer
{
    public readonly record struct DamLandmarkInfo(
        string Id,
        ulong Key,
        string Style,
        float Height,
        float? UpstreamDegrees,
        Vector2 Centre,
        Vector2[] Ring);

    internal List<DamLandmarkInfo> CollectLoadedDams()
    {
        var list = new List<DamLandmarkInfo>(8);
        foreach (Landmark lm in _landmarks)
        {
            if (string.Equals(lm.Kind, "dam", StringComparison.OrdinalIgnoreCase))
            {
                list.Add(new DamLandmarkInfo(
                    lm.Id, lm.Key, lm.Style, lm.Height, lm.UpstreamDegrees, lm.Centre, lm.Ring));
            }
        }

        return list;
    }

    internal bool TryGetLandmarkPosition(ulong key, out double eastM, out double northM, out float heightM)
    {
        foreach (Landmark lm in _landmarks)
        {
            if (lm.Key == key)
            {
                eastM = lm.Centre.X;
                northM = lm.Centre.Y;
                heightM = lm.Height;
                return true;
            }
        }

        eastM = 0.0;
        northM = 0.0;
        heightM = 0.0f;
        return false;
    }

    private const string CellBridgeMeshName = "BridgeMesh";

    private uint _lastObservedSegmentedRev;
    private int _bridgeCachePruneCounter;
    private readonly List<long> _segmentedDirtyKeys = new(16);
    private readonly Dictionary<ulong, uint> _appliedBridgeRevisions = new();
    private readonly Dictionary<ulong, ushort> _appliedBridgeStageBits = new();
    private readonly Dictionary<ulong, ushort> _appliedLandmarkSegStages = new();
    private readonly StructureNetwork.CellBridgeSpanGeometry[] _cellBridgeSpanScratch =
        new StructureNetwork.CellBridgeSpanGeometry[BridgeGeometry.MaxSections];

    private void ProcessSegmentedDestructionUpdates()
    {
        if (!_enabled)
        {
            return;
        }

        // Advance Spec 0088 collapse hooks (L2 mask blends, non-vanishing landmark swaps, epicenter clock).
        TickCollapseHooks(GetProcessDeltaTime());

        if (++_bridgeCachePruneCounter >= 240)
        {
            _bridgeCachePruneCounter = 0;
            StructureNetwork.PruneCellBridgeCache((cx, cy) => _resident.ContainsKey(Key(Kind.Cell, cx, cy)));
        }

        if (_destructionState is null)
        {
            return;
        }

        uint currentRev = _destructionState.SegmentedRevision;
        if (currentRev == _lastObservedSegmentedRev)
        {
            return;
        }

        _lastObservedSegmentedRev = currentRev;

        // 1. Update bridge/dam landmarks whose segmented snapshot revision changed — trigger
        //    animated span buckling / dam monolith calving and swap atomically without vanishing.
        foreach (Landmark landmark in _landmarks)
        {
            if (!DestructionConfig.IsBridgeOrDamKind(landmark.Kind))
            {
                continue;
            }

            if (!_destructionState.TryGetSegmentedState(landmark.Key, out SegmentedStructureSnapshot seg))
            {
                continue;
            }

            if (seg.Revision == landmark.AppliedSegmentedRev)
            {
                continue;
            }

            ushort prevStages = _appliedLandmarkSegStages.GetValueOrDefault(landmark.Key, (ushort)0);
            if (landmark.Built && _destructionAnimator is not null && !_visualProof)
            {
                TriggerLandmarkSegmentedCollapseFx(landmark, prevStages, in seg);
            }
            _appliedLandmarkSegStages[landmark.Key] = seg.StageBits;

            if (landmark.Built)
            {
                RebuildSegmentedLandmarkNonVanishing(landmark);
            }
            else if (landmark.LoadInProgress || landmark.LoadReady)
            {
                double distance = DistanceToFocus(landmark.Centre);
                if (distance <= landmark.BuildRadius + 4000.0)
                {
                    QueueOrPrefetchLandmark(landmark, distance);
                }
            }
        }

        // 2. Rebuild ONLY the lightweight per-cell BridgeMesh child (< 0.5 ms) for mutated
        //    generic cell bridges instead of evicting and re-streaming the entire 2 km cell!
        _segmentedDirtyKeys.Clear();
        foreach ((long key, Resident resident) in _resident)
        {
            if (resident.Kind != Kind.Cell || resident.BridgeIds is null)
            {
                continue;
            }

            bool cellHasMutatedBridge = false;
            (int cx, int cy) = Unkey(key);
            foreach (ulong bridgeId in resident.BridgeIds)
            {
                if (!_destructionState.TryGetSegmentedState(bridgeId, out SegmentedStructureSnapshot seg))
                {
                    continue;
                }

                uint prevRev = _appliedBridgeRevisions.GetValueOrDefault(bridgeId, 0u);
                if (seg.Revision == prevRev)
                {
                    continue;
                }

                ushort prevStages = _appliedBridgeStageBits.GetValueOrDefault(bridgeId, (ushort)0);
                if (_destructionAnimator is not null && !_visualProof)
                {
                    TriggerCellBridgeSpanCollapseFx(cx, cy, bridgeId, prevStages, in seg);
                }

                _appliedBridgeRevisions[bridgeId] = seg.Revision;
                _appliedBridgeStageBits[bridgeId] = seg.StageBits;
                cellHasMutatedBridge = true;
            }

            if (cellHasMutatedBridge)
            {
                _segmentedDirtyKeys.Add(key);
            }
        }

        for (int i = 0; i < _segmentedDirtyKeys.Count; i++)
        {
            long key = _segmentedDirtyKeys[i];
            if (!_resident.TryGetValue(key, out Resident? resident))
            {
                continue;
            }

            (int cx, int cy) = Unkey(key);
            RebuildCellBridgeMesh(resident, cx, cy);
        }
    }

    private void RebuildSegmentedLandmarkNonVanishing(Landmark landmark)
    {
        bool wantsGlb = TryResolveAuthoredGlbTarget(landmark, out _, out string? targetPath, out _)
            && targetPath is not null
            && !_failedModelPaths.Contains(targetPath);

        if (!wantsGlb)
        {
            // Procedural bridge/dam rebuilds synchronously on the exact same frame -> zero frames missing.
            ResetLandmarkVisual(landmark);
            double distance = DistanceToFocus(landmark.Centre);
            if (distance <= landmark.BuildRadius + 4000.0)
            {
                BuildLandmark(landmark, preloadedScene: null, allowSyncLoad: false);
            }
            return;
        }

        // Authored bridge GLB: never QueueFree intact before ruin GLB finishes loading.
        var trans = new PendingLandmarkTransition
        {
            Landmark = landmark,
            IsAnimated = false,
            IsAuthoredGlb = true,
            TargetGlbPath = targetPath,
            GlbReady = false,
            InitialNodePos = landmark.Node?.Position ?? Vector3.Zero,
            InitialNodeBasis = landmark.Node?.Basis ?? Basis.Identity,
        };
        PrefetchLandmarkRuinGlb(trans, targetPath!);
        if (trans.GlbReady || trans.GlbFailed)
        {
            PackedScene? scene = trans.GlbFailed ? null : trans.LoadedRuinScene;
            ResetLandmarkVisual(landmark);
            double distance = DistanceToFocus(landmark.Centre);
            if (distance <= landmark.BuildRadius + 4000.0)
            {
                BuildLandmark(landmark, preloadedScene: scene, allowSyncLoad: false);
            }
            return;
        }

        _landmarkTransitions[landmark.Key] = trans;
    }

    private void RebuildCellBridgeMesh(Resident resident, int cellX, int cellY)
    {
        double originEast = cellX * _cellSize;
        double originNorth = cellY * _cellSize;
        double centreEast = originEast + _cellSize * 0.5;
        double centreNorth = originNorth + _cellSize * 0.5;

        NetMesh bridgeNet = RentNetMesh(2048);
        try
        {
            StructureNetwork.BuildCellBridges(bridgeNet, cellX, cellY, _map, _destructionState);
            if (Globe is { } globe && bridgeNet.Count > 0)
            {
                GlobeGeodesy.Unit unit = UnitOnGlobe(centreEast, centreNorth)!.Value;
                ProjectOnGlobe(
                    globe,
                    centreEast, centreNorth, unit.Basis,
                    System.Runtime.InteropServices.CollectionsMarshal.AsSpan(bridgeNet.Vertices),
                    scale: unit.MetresPerGridMetre);
            }

            ArrayMesh? newMesh = bridgeNet.Count >= 3 ? bridgeNet.Commit() : null;
            long newTris = bridgeNet.Count / 3;

            MeshInstance3D? dedicated = null;
            for (int i = resident.TrackedGeometries.Count - 1; i >= 0; i--)
            {
                TrackedGeometry tg = resident.TrackedGeometries[i];
                if (tg.OpaqueKind != OpaqueMaterialKind.NetworkBridge)
                {
                    continue;
                }

                if (tg.Instance is MeshInstance3D mi && IsInstanceValid(mi))
                {
                    long oldTris = CountArrayMeshTriangles(mi.Mesh as ArrayMesh);
                    resident.TrianglesNetwork = Math.Max(0, resident.TrianglesNetwork - oldTris);
                    ResidentTrianglesNetwork = Math.Max(0, ResidentTrianglesNetwork - oldTris);

                    if (mi.Name == CellBridgeMeshName && dedicated is null)
                    {
                        dedicated = mi;
                    }
                    else
                    {
                        MeshRelease.ReleaseOwnedGeometry(mi);
                        mi.QueueFree();
                        resident.TrackedGeometries.RemoveAt(i);
                        resident.GeometryInstances = Math.Max(0, resident.GeometryInstances - 1);
                        ResidentGeometryInstances = Math.Max(0, ResidentGeometryInstances - 1);
                    }
                }
                else
                {
                    resident.TrackedGeometries.RemoveAt(i);
                }
            }

            if (newMesh is null)
            {
                if (dedicated is not null)
                {
                    MeshRelease.ReleaseOwnedGeometry(dedicated);
                    dedicated.Mesh = null;
                    dedicated.Visible = false;
                }
                return;
            }

            if (dedicated is null)
            {
                float size = (float)_cellSize;
                float fullHalfDiag = size * 0.70710678f;
                Vector4 networkFade = CurrentNetworkFade(block: false);
                float networkRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
                    EffectiveNetworkNearFadeEnd, size, _currentAgl);
                bool startOpaque = IsNodeStrictlyOpaque(
                    VisibilityGroup.CellNetwork, centreEast, centreNorth, fullHalfDiag, _currentAgl);
                dedicated = new MeshInstance3D
                {
                    Name = CellBridgeMeshName,
                    Layers = VisualLayer,
                    Mesh = newMesh,
                    MaterialOverride = startOpaque ? _networkBridgeOpaqueMaterial : _networkMaterial,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                    VisibilityRangeBegin = 0.0f,
                    VisibilityRangeEnd = networkRangeEnd,
                    VisibilityRangeEndMargin = 200.0f,
                    Visible = true,
                };
                dedicated.SetInstanceShaderParameter(ParamFade, networkFade);
                resident.Node.AddChild(dedicated);
                resident.TrackedGeometries.Add(new TrackedGeometry(
                    dedicated, VisibilityGroup.CellNetwork, size, 0.0f,
                    centreEast, centreNorth, fullHalfDiag,
                    palette: null, OpaqueMaterialKind.NetworkBridge, startOpaque));
                resident.GeometryInstances++;
                ResidentGeometryInstances++;
            }
            else
            {
                MeshRelease.ReleaseOwnedGeometry(dedicated);
                dedicated.Mesh = newMesh;
                dedicated.Visible = true;
            }

            resident.TrianglesNetwork += newTris;
            ResidentTrianglesNetwork += newTris;
        }
        finally
        {
            ReturnNetMesh(bridgeNet);
        }
    }

    private static long CountArrayMeshTriangles(ArrayMesh? mesh)
    {
        if (mesh is null)
        {
            return 0;
        }

        long tris = 0;
        for (int s = 0; s < mesh.GetSurfaceCount(); s++)
        {
            int idx = mesh.SurfaceGetArrayIndexLen(s);
            int verts = mesh.SurfaceGetArrayLen(s);
            tris += (idx > 0 ? idx : verts) / 3;
        }
        return tris;
    }

    private void TriggerCellBridgeSpanCollapseFx(
        int cellX, int cellY, ulong bridgeId, ushort prevStages, in SegmentedStructureSnapshot seg)
    {
        int secCount = Math.Clamp((int)seg.SectionCount, 1, BridgeGeometry.MaxSections);
        int spanCount = StructureNetwork.CollectCellBridgeSpans(
            cellX, cellY, bridgeId, _map, _cellBridgeSpanScratch.AsSpan(0, secCount));
        if (spanCount <= 0)
        {
            return;
        }

        for (int s = 0; s < spanCount; s++)
        {
            SectionStage cur = seg.StageAt(s);
            SectionStage prev = (SectionStage)((prevStages >> (s * 2)) & 0x3);
            if (cur != SectionStage.Collapsed || prev == SectionStage.Collapsed)
            {
                continue;
            }

            ref readonly StructureNetwork.CellBridgeSpanGeometry g = ref _cellBridgeSpanScratch[s];
            double midE = (g.StartEastM + g.EndEastM) * 0.5;
            double midN = (g.StartNorthM + g.EndNorthM) * 0.5;
            bool hasBlast = TryFindRecentEpicenter(midE, midN, out double blastE, out double blastN, out double tntKg);
            var spec = new BridgeSpanCollapseSpec
            {
                StartEastM = g.StartEastM,
                StartNorthM = g.StartNorthM,
                EndEastM = g.EndEastM,
                EndNorthM = g.EndNorthM,
                DeckYM = g.DeckYM,
                SurfaceYM = g.SurfaceYM,
                SurfaceResolved = true,
                OverWater = g.OverWater,
                WidthM = g.WidthM,
                ThicknessM = g.ThicknessM,
                IsMasonry = g.IsMasonry,
                BlastEastM = hasBlast ? blastE : midE,
                BlastNorthM = hasBlast ? blastN : midN,
                EquivalentTntKg = hasBlast ? tntKg : 250.0,
                Seed = bridgeId ^ (ulong)(s * 7919 + 17),
            };
            _destructionAnimator!.TriggerBridgeSpanCollapse(in spec);
        }
    }

    private void TriggerLandmarkSegmentedCollapseFx(
        Landmark landmark, ushort prevStages, in SegmentedStructureSnapshot seg)
    {
        if (string.Equals(landmark.Kind, "dam", StringComparison.OrdinalIgnoreCase))
        {
            TriggerLandmarkDamBreachFx(landmark, prevStages, in seg);
            return;
        }

        TriggerLandmarkBridgeSpanFx(landmark, prevStages, in seg);
    }

    private void TriggerLandmarkBridgeSpanFx(
        Landmark landmark, ushort prevStages, in SegmentedStructureSnapshot seg)
    {
        if (landmark.Ring.Length < 3)
        {
            return;
        }

        FitRingObb(landmark.Ring, out Vector2 obbCentre, out Vector2 dir, out float length, out float width);
        float halfLen = MathF.Max(4.0f, length * 0.5f);
        double westE = landmark.Centre.X + obbCentre.X - dir.X * halfLen;
        double westN = landmark.Centre.Y + obbCentre.Y - dir.Y * halfLen;
        double eastE = landmark.Centre.X + obbCentre.X + dir.X * halfLen;
        double eastN = landmark.Centre.Y + obbCentre.Y + dir.Y * halfLen;

        const double roadLift = 0.55;
        const double depth = 1.3;
        IWaterSurfaceProvider? water = _map as IWaterSurfaceProvider;
        BridgeGeometry.ComputeStraightDeckParameters(
            westE, westN, eastE, eastN, roadLift, depth,
            _map.HeightAt,
            water is not null
                ? (e, n) => water.TryGetWaterSurface(e, n, out double wz) ? wz : null
                : null,
            out double deckW, out double deckE, out double raise);

        int sectionCount = Math.Clamp(
            seg.SectionCount > 0 ? (int)seg.SectionCount : BridgeGeometry.ComputeLandmarkBridgeSectionCount(length, landmark.Spans),
            1, BridgeGeometry.MaxSections);

        for (int s = 0; s < sectionCount; s++)
        {
            SectionStage cur = seg.StageAt(s);
            SectionStage prev = (SectionStage)((prevStages >> (s * 2)) & 0x3);
            if (cur != SectionStage.Collapsed || prev == SectionStage.Collapsed)
            {
                continue;
            }

            double t0 = (double)s / sectionCount;
            double t1 = (double)(s + 1) / sectionCount;
            double tm = (t0 + t1) * 0.5;
            double sE = westE + (eastE - westE) * t0;
            double sN = westN + (eastN - westN) * t0;
            double eE = westE + (eastE - westE) * t1;
            double eN = westN + (eastN - westN) * t1;
            double mE = (sE + eE) * 0.5;
            double mN = (sN + eN) * 0.5;
            double deckY = deckW + (deckE - deckW) * tm + raise * Math.Sin(Math.PI * tm);

            bool hasBlast = TryFindRecentEpicenter(mE, mN, out double blastE, out double blastN, out double tntKg);
            var spec = new BridgeSpanCollapseSpec
            {
                StartEastM = sE,
                StartNorthM = sN,
                EndEastM = eE,
                EndNorthM = eN,
                DeckYM = deckY,
                SurfaceYM = double.NaN,
                SurfaceResolved = false,
                WidthM = Math.Clamp(width, 6.0f, 30.0f),
                ThicknessM = (float)depth,
                IsMasonry = landmark.Kind.Contains("viaduct", StringComparison.OrdinalIgnoreCase)
                    || landmark.Style.Contains("stone", StringComparison.OrdinalIgnoreCase),
                BlastEastM = hasBlast ? blastE : mE,
                BlastNorthM = hasBlast ? blastN : mN,
                EquivalentTntKg = hasBlast ? tntKg : 500.0,
                Seed = landmark.Key ^ (ulong)(s * 6151 + 31),
            };
            _destructionAnimator!.TriggerBridgeSpanCollapse(in spec);
        }
    }

    private void TriggerLandmarkDamBreachFx(
        Landmark landmark, ushort prevStages, in SegmentedStructureSnapshot seg)
    {
        if (landmark.Ring.Length < 3)
        {
            return;
        }

        var ringEN = new double[landmark.Ring.Length * 2];
        for (int i = 0; i < landmark.Ring.Length; i++)
        {
            ringEN[i * 2] = landmark.Centre.X + landmark.Ring[i].X;
            ringEN[i * 2 + 1] = landmark.Centre.Y + landmark.Ring[i].Y;
        }

        double? reservoirY = null;
        double? crestY = null;
        if (DamConfigCatalog.TryGet(landmark.Id, out DamConfig damCfg))
        {
            reservoirY = damCfg.ReservoirWaterLevelM;
            crestY = damCfg.CrestAltitudeM;
        }

        DamGeometry.Plan plan = DamGeometry.Compute(
            ringEN, _map.HeightAt, landmark.Height, landmark.Style == "arch",
            landmark.UpstreamDegrees, reservoirY, crestY);
        if (plan.Segments.Count == 0)
        {
            return;
        }

        int bayCount = Math.Clamp((int)seg.SectionCount, 1, BridgeGeometry.MaxSections);
        for (int bay = 0; bay < bayCount; bay++)
        {
            SectionStage cur = seg.StageAt(bay);
            SectionStage prev = (SectionStage)((prevStages >> (bay * 2)) & 0x3);
            if (cur != SectionStage.Collapsed || prev == SectionStage.Collapsed)
            {
                continue;
            }

            int segIdx = Math.Clamp((int)Math.Floor(((bay + 0.5) / bayCount) * plan.Segments.Count), 0, plan.Segments.Count - 1);
            DamGeometry.Segment dSeg = plan.Segments[segIdx];
            double headM = Math.Max(4.0, (reservoirY ?? dSeg.CrestY) - dSeg.BaseY);
            float bayWidthM = (float)Math.Max(6.0, plan.CrestLength / bayCount);
            bool hasRecentBlast = TryFindRecentEpicenter(dSeg.CentreEast, dSeg.CentreNorth, out _, out _, out _);

            var spec = new DamBreachCollapseSpec
            {
                BayCenterEastM = dSeg.CentreEast,
                BayCenterNorthM = dSeg.CentreNorth,
                CrestYM = dSeg.CrestY,
                RiverbedYM = dSeg.BaseY,
                HydraulicHeadM = headM,
                BayWidthM = bayWidthM,
                WallThicknessM = (float)(dSeg.CrestHalfWidth + dSeg.BaseHalfWidth),
                DownstreamDirEast = -dSeg.UpstreamEast,
                DownstreamDirNorth = -dSeg.UpstreamNorth,
                IsHydrostaticErosion = !hasRecentBlast,
                Seed = landmark.Key ^ (ulong)(bay * 8191 + 97),
            };
            _destructionAnimator!.TriggerDamBreachCollapse(in spec);
        }
    }

    private static void FitRingObb(
        Vector2[] ring, out Vector2 centre, out Vector2 longDir, out float length, out float width)
    {
        float bestArea = float.MaxValue;
        longDir = Vector2.Right;
        length = 20.0f;
        width = 8.0f;
        centre = Vector2.Zero;

        for (int i = 0; i < ring.Length; i++)
        {
            Vector2 edge = ring[(i + 1) % ring.Length] - ring[i];
            float elen = edge.Length();
            if (elen < 1e-3f) continue;

            Vector2 u = edge / elen;
            Vector2 v = new(-u.Y, u.X);
            float minU = float.MaxValue, maxU = float.MinValue;
            float minV = float.MaxValue, maxV = float.MinValue;
            for (int k = 0; k < ring.Length; k++)
            {
                float pu = ring[k].Dot(u);
                float pv = ring[k].Dot(v);
                if (pu < minU) minU = pu;
                if (pu > maxU) maxU = pu;
                if (pv < minV) minV = pv;
                if (pv > maxV) maxV = pv;
            }

            float du = maxU - minU;
            float dv = maxV - minV;
            float area = du * dv;
            if (area < bestArea)
            {
                bestArea = area;
                if (du >= dv)
                {
                    longDir = u.X >= 0.0f ? u : -u;
                    length = du;
                    width = dv;
                }
                else
                {
                    longDir = v.X >= 0.0f ? v : -v;
                    length = dv;
                    width = du;
                }
                centre = u * ((minU + maxU) * 0.5f) + v * ((minV + maxV) * 0.5f);
            }
        }
    }

    internal int CollectSegmentedSmokeCandidates(
        double focusEastM,
        double focusNorthM,
        double maxRangeM,
        Span<SmokeCandidate> dest,
        int alreadyWritten)
    {
        if (_destructionState is null || _destructionState.SegmentedRevision == 0 || alreadyWritten >= dest.Length)
        {
            return alreadyWritten;
        }

        int written = alreadyWritten;
        double maxRangeSq = maxRangeM * maxRangeM;

        foreach (Landmark lm in _landmarks)
        {
            if (written >= dest.Length || !DestructionConfig.IsBridgeOrDamKind(lm.Kind))
            {
                continue;
            }

            if (!_destructionState.TryGetSegmentedState(lm.Key, out SegmentedStructureSnapshot seg)
                || seg.FireMask == 0)
            {
                continue;
            }

            double de = lm.Centre.X - focusEastM;
            double dn = lm.Centre.Y - focusNorthM;
            if (de * de + dn * dn > maxRangeSq)
            {
                continue;
            }

            double groundZ = _map.HeightAt(lm.Centre.X, lm.Centre.Y);
            FireState fire = seg.HasAnyCollapsedSection ? FireState.ActiveFire : FireState.Smouldering;
            DamageStage stage = seg.HasAnyCollapsedSection ? DamageStage.Rubble : DamageStage.Light;
            dest[written++] = new SmokeCandidate(
                0, 0, 0, lm.Centre.X, lm.Centre.Y,
                groundZ + lm.Height * 0.45,
                Math.Max(lm.Height * 0.45f, 5.0f),
                stage, fire, lm.Key, IsLandmark: true);
        }

        return written;
    }
}
