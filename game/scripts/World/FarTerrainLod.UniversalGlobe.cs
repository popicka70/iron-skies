using System.Collections.Generic;
using System.Threading;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class FarTerrainLod : Node3D
{
    private readonly List<MeshInstance3D> _retainedUniversalNodes = new();

    internal bool IsUniversalGlobe => Globe?.Mode == GlobeCoordinateMode.UniversalTangent;

    /// <summary>
    /// Detaches visible clipmap land/sea nodes into a retained ECEF-anchored list during a
    /// 320 km super-anchor recenter so zero gaps or pops appear while the new anchor's rings
    /// build and upload.
    /// </summary>
    internal void BeginUniversalAnchorRebase()
    {
        if (!IsUniversalGlobe)
        {
            return;
        }

        Interlocked.Increment(ref _cacheGeneration);
        for (int k = 0; k < MaxRings; k++)
        {
            if (_pendingRingResults[k] is { } pending)
            {
                RecycleRingBuildResult(pending);
                _pendingRingResults[k] = null;
            }

            if (_ringNodes[k] is { } landNode)
            {
                _retainedUniversalNodes.Add(landNode);
                _ringNodes[k] = null;
            }

            if (_seaRingNodes[k] is { } seaNode)
            {
                _retainedUniversalNodes.Add(seaNode);
                _seaRingNodes[k] = null;
            }

            _ringMeshes[k, 0] = null;
            _ringMeshes[k, 1] = null;
            _seaRingMeshes[k, 0] = null;
            _seaRingMeshes[k, 1] = null;
            _builtSignatures[k] = null;
            if (_builtLayouts[k] is { } layout)
            {
                layout.ReturnPooled();
                _builtLayouts[k] = null;
            }

            _ringVertices[k] = 0;
            _ringNonSkirtVertices[k] = 0;
            _ringTriangles[k] = 0;
            _ringGlobeBytes[k] = 0;
        }

        _deferredMeshClears.Clear();
        _hasMesh = false;
        _builtRingCount = 0;
        _builtOuter = double.NaN;
        _pendingJobMeta = null;
        _pendingJobRebuiltAny = false;
        RecomputeResidentTotals();
    }

    private void OnUniversalBatchCommitted()
    {
        if (_retainedUniversalNodes.Count == 0)
        {
            return;
        }

        for (int i = 0; i < _retainedUniversalNodes.Count; i++)
        {
            MeshInstance3D node = _retainedUniversalNodes[i];
            if (GodotObject.IsInstanceValid(node))
            {
                node.Visible = false;
                node.Mesh = null;
                node.GetParent()?.RemoveChild(node);
                node.QueueFree();
            }
        }

        _retainedUniversalNodes.Clear();
    }

    private static Vector2[]? BuildUniversalSeaGeoUv(
        GlobeRender globe,
        Vector2[]? landGeoUv,
        int seaInnerCount,
        int nonSkirtCount,
        System.Collections.Generic.List<double> seaInnerEast,
        System.Collections.Generic.List<double> seaInnerNorth)
    {
        if (globe.Mode != GlobeCoordinateMode.UniversalTangent || landGeoUv is null)
        {
            return null;
        }

        var seaGeoUv = new Vector2[seaInnerCount + nonSkirtCount];
        for (int idx = 0; idx < seaInnerCount; idx++)
        {
            globe.SurfaceAt(seaInnerEast[idx], seaInnerNorth[idx], out Vector2 geoUv);
            seaGeoUv[idx] = geoUv;
        }

        System.Array.Copy(landGeoUv, 0, seaGeoUv, seaInnerCount, nonSkirtCount);
        return seaGeoUv;
    }
}
