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

    private uint _lastObservedSegmentedRev;
    private readonly List<long> _segmentedDirtyKeys = new(16);

    private void ProcessSegmentedDestructionUpdates()
    {
        if (_destructionState is null || !_enabled)
        {
            return;
        }

        uint currentRev = _destructionState.SegmentedRevision;
        if (currentRev == _lastObservedSegmentedRev)
        {
            return;
        }

        _lastObservedSegmentedRev = currentRev;

        // 1. Invalidate any built bridge/dam landmarks whose segmented snapshot revision changed.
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

            if (landmark.Built)
            {
                ResetLandmarkVisual(landmark);
                double distance = DistanceToFocus(landmark.Centre);
                if (distance <= landmark.BuildRadius + 4000.0)
                {
                    QueueOrPrefetchLandmark(landmark, distance);
                }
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

        // 2. Evict and re-queue any resident cell or block containing a mutated cell bridge.
        _segmentedDirtyKeys.Clear();
        foreach ((long key, Resident resident) in _resident)
        {
            if (resident.BridgeIds is null)
            {
                continue;
            }

            foreach (ulong bridgeId in resident.BridgeIds)
            {
                if (_destructionState.TryGetSegmentedState(bridgeId, out _))
                {
                    _segmentedDirtyKeys.Add(key);
                    break;
                }
            }
        }

        for (int i = 0; i < _segmentedDirtyKeys.Count; i++)
        {
            long key = _segmentedDirtyKeys[i];
            if (!_resident.TryGetValue(key, out Resident? resident))
            {
                continue;
            }

            if (resident.BlockBatches is not null)
            {
                foreach (BlockGeometryBatch bb in resident.BlockBatches)
                {
                    bb.MaskTexture?.Dispose();
                    bb.MaskImage?.Dispose();
                    bb.DamagedMaterial?.Dispose();
                }

                resident.BlockBatches.Clear();
                resident.BlockBatches = null;
            }

            _dirtyDamageSet.Remove(key);
            _dirtyBlockSet.Remove(key);
            resident.Node.QueueFree();
            _resident.Remove(key);
            if (resident.Kind == Kind.Cell)
            {
                ResidentCells--;
                _roadsideCells.Remove(key);
            }
            else
            {
                ResidentBlocks--;
                _roadsideBlocks.Remove(key);
            }

            ResidentInstances -= resident.Instances;
            ResidentGeometryInstances -= resident.GeometryInstances;
            ResidentTrianglesInstanced -= resident.TrianglesInstanced;
            ResidentTrianglesBaked -= resident.TrianglesBaked;
            ResidentTrianglesNetwork -= resident.TrianglesNetwork;
        }

        if (_segmentedDirtyKeys.Count > 0 && !double.IsNaN(_focusEast) && !double.IsNaN(_focusNorth))
        {
            ApplyFocus(_focusEast, _focusNorth, immediate: false);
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
