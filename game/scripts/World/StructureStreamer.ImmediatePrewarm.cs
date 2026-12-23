using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Parallel CPU-side immediate prewarm and uncarved mid-resolution L2 block height
/// sampling for <see cref="StructureStreamer"/> (ADR-0044 / Spec 0089 P0-2).
/// </summary>
public sealed partial class StructureStreamer
{
    private ITerrainSource _blockMap = null!;

    private sealed class BlockHeightSource : ITerrainSource
    {
        private readonly ITerrainSource _source;
        private readonly GeodeticTerrain? _geodetic;

        public BlockHeightSource(ITerrainSource source)
        {
            _source = source;
            _geodetic = source as GeodeticTerrain;
        }

        public TerrainMeta Meta => _source.Meta;
        public int Width => _source.Width;
        public int Height => _source.Height;
        public double Spacing => _source.Spacing;
        public double HalfExtent => _source.HalfExtent;
        public IReadOnlyList<TerrainLayer> Layers => _source.Layers;

        public double HeightAt(double eastMeters, double northMeters) =>
            _geodetic is not null
                ? _geodetic.HeightAt(eastMeters, northMeters, GeodeticTerrain.Mid, includeInset30: false)
                : _source.HeightAt(eastMeters, northMeters);
    }

    private static ITerrainSource CreateBlockHeightSource(ITerrainSource map)
    {
        ITerrainSource uncarved = map;
        while (true)
        {
            if (uncarved is CarvedTerrain carved)
            {
                uncarved = carved.UncarvedBase;
                continue;
            }

            if (uncarved is MountainPatchManager patches)
            {
                uncarved = patches.BaseSource;
                continue;
            }

            break;
        }

        return new BlockHeightSource(uncarved);
    }

    private ITerrainSource HeightSourceFor(Kind kind) =>
        kind == Kind.Block && _blockMap is not null ? _blockMap : _map;

    /// <summary>
    /// Runs pure-C# decode and geometry/instance assembly across worker threads for
    /// immediate-mode spawn prewarm, then commits Godot resources on the main thread in
    /// deterministic sorted order (ADR-0044).
    /// </summary>
    private void BuildImmediateParallel(List<(Request Request, long Key)> immediateRequests)
    {
        int count = immediateRequests.Count;
        if (count == 0)
        {
            return;
        }

        var jobs = new Job?[count];
        if (count == 1)
        {
            jobs[0] = PrepareImmediateJob(immediateRequests[0].Request, immediateRequests[0].Key);
        }
        else
        {
            Parallel.For(0, count, i =>
            {
                (Request request, long key) = immediateRequests[i];
                jobs[i] = PrepareImmediateJob(request, key);
            });
        }

        for (int i = 0; i < count; i++)
        {
            Job? job = jobs[i];
            if (job is null)
            {
                continue;
            }

            Request request = job.Decoded.Request;
            double size = request.Kind == Kind.Cell ? _cellSize : _blockSize;
            double centreEast = request.X * size + size * 0.5;
            double centreNorth = request.Y * size + size * 0.5;
            PrepareCommit(job, centreEast, centreNorth);
            while (job.CommitIndex < job.CommitSteps!.Count)
            {
                job.CommitSteps[job.CommitIndex++]();
            }
            FinishCommit(job, centreEast, centreNorth);
        }
    }

    private Job? PrepareImmediateJob(Request request, long key)
    {
        Decoded decoded = Decode(request);
        Job? job = StartJob(decoded, key);
        if (job is null)
        {
            ReturnDecodedBuffers(decoded);
            return null;
        }

        BuildJobGeometryOnly(job);
        return job;
    }

    private void BuildJobGeometryOnly(Job job)
    {
        StructureCell.Data data = job.Decoded.Data!;
        Request request = job.Decoded.Request;
        double size = request.Kind == Kind.Cell ? _cellSize : _blockSize;
        double originEast = request.X * size;
        double originNorth = request.Y * size;
        double centreEast = originEast + size * 0.5;
        double centreNorth = originNorth + size * 0.5;

        while (job.RecordIndex < data.Records.Length)
        {
            bool inWater = job.Decoded.RecordInWater is { } rw && rw[job.RecordIndex];
            AddInstance(job, job.RecordIndex, data.Records[job.RecordIndex], originEast, originNorth,
                centreEast, centreNorth, inWater);
            job.RecordIndex++;
        }

        while (job.MeshIndex < data.Meshes.Length)
        {
            bool meshInWater = job.Decoded.MeshInWater is { } mw && mw[job.MeshIndex];
            AddBakedMesh(job, data.Records.Length + job.MeshIndex, data.Meshes[job.MeshIndex], request.Kind,
                originEast, originNorth, centreEast, centreNorth, meshInWater);
            job.MeshIndex++;
        }

        var frame = new StructureNetwork.Frame(originEast, originNorth, centreEast, centreNorth);
        while (job.LineIndex < data.Lines.Length)
        {
            StructureCell.Line line = data.Lines[job.LineIndex];
            if (IsBridge(line) && !LineInClearZone(line, originEast, originNorth))
            {
                int cellX = request.Kind == Kind.Cell ? request.X : 0;
                int cellY = request.Kind == Kind.Cell ? request.Y : 0;
                if (request.Kind == Kind.Cell)
                {
                    job.BridgeIds ??= new HashSet<ulong>();
                    job.BridgeIds.Add(BridgeGeometry.ComputeCellBridgeId(cellX, cellY, line));
                }

                StructureNetwork.AddLine(
                    job.Roads, job.Bridges, line, frame, _map,
                    isBlock: request.Kind == Kind.Block,
                    cellX: cellX, cellY: cellY, segmentedDamage: _destructionState);
            }

            job.LineIndex++;
        }

        if (request.Kind == Kind.Block)
        {
            while (!StepPartitionNetworkQuadrants(
                ref job.Roads, ref job.RoadQuadrants, ref job.RoadQuadMinX, ref job.RoadQuadMaxX,
                ref job.RoadQuadMinZ, ref job.RoadQuadMaxZ, ref job.RoadQuadVertexCursor,
                0, double.MaxValue))
            {
            }

            while (!StepPartitionNetworkQuadrants(
                ref job.Bridges, ref job.BridgeQuadrants, ref job.BridgeQuadMinX, ref job.BridgeQuadMaxX,
                ref job.BridgeQuadMinZ, ref job.BridgeQuadMaxZ, ref job.BridgeQuadVertexCursor,
                0, double.MaxValue))
            {
            }
        }

        PrebuildImmediateSurfaces(job, request.Kind == Kind.Block, centreEast, centreNorth);
    }

    private void PrebuildImmediateSurfaces(Job job, bool block, double centreEast, double centreNorth)
    {
        GlobeRender? globe = Globe;
        GlobeGeodesy.Unit? networkAnchor = globe?.UnitAt(centreEast, centreNorth);
        var prebuilt = new Dictionary<List<Vector3>, ImmediateSurfaceData[]>(ReferenceEqualityComparer.Instance);

        if (block)
        {
            PrebuildQuadrantGroup(job.BlockQuadrants, globe, networkAnchor, centreEast, centreNorth, prebuilt);
            PrebuildQuadrantGroup(job.RoadQuadrants, globe, networkAnchor, centreEast, centreNorth, prebuilt);
            PrebuildQuadrantGroup(job.BridgeQuadrants, globe, networkAnchor, centreEast, centreNorth, prebuilt);
        }
        else
        {
            // Cell extruded geometry uses anchor = null (matches PrepareCommit).
            PrebuildVertexList(job.Vertices, job.Uv, job.Uv2, job.Colors, null, null, centreEast, centreNorth, prebuilt);
            PrebuildVertexList(job.Roads.Vertices, job.Roads.Uv, job.Roads.Uv2, job.Roads.Colors,
                globe, networkAnchor, centreEast, centreNorth, prebuilt);
            PrebuildVertexList(job.Bridges.Vertices, job.Bridges.Uv, job.Bridges.Uv2, job.Bridges.Colors,
                globe, networkAnchor, centreEast, centreNorth, prebuilt);
        }

        if (prebuilt.Count > 0)
        {
            job.PrebuiltSurfaces = prebuilt;
        }
    }

    private void PrebuildQuadrantGroup(
        NetMesh?[]? quadrants,
        GlobeRender? globe,
        GlobeGeodesy.Unit? anchor,
        double centreEast,
        double centreNorth,
        Dictionary<List<Vector3>, ImmediateSurfaceData[]> prebuilt)
    {
        if (quadrants is null)
        {
            return;
        }

        for (int q = 0; q < quadrants.Length; q++)
        {
            if (quadrants[q] is { } qMesh && qMesh.Count >= 3)
            {
                PrebuildVertexList(qMesh.Vertices, qMesh.Uv, qMesh.Uv2, qMesh.Colors,
                    globe, anchor, centreEast, centreNorth, prebuilt);
            }
        }
    }

    private void PrebuildVertexList(
        List<Vector3> vertices,
        List<Vector2> uv,
        List<Vector2> uv2,
        List<Color> colors,
        GlobeRender? globe,
        GlobeGeodesy.Unit? anchor,
        double east,
        double north,
        Dictionary<List<Vector3>, ImmediateSurfaceData[]> prebuilt)
    {
        int total = vertices.Count;
        if (total == 0)
        {
            return;
        }

        if (globe is not null && anchor is { } unit)
        {
            const int chunkSize = 4096;
            if (total >= chunkSize * 2)
            {
                int chunks = (total + chunkSize - 1) / chunkSize;
                Parallel.For(0, chunks, c =>
                {
                    int first = c * chunkSize;
                    int len = Math.Min(chunkSize, total - first);
                    globe.ProjectMesh(
                        east,
                        north,
                        unit.Basis,
                        System.Runtime.InteropServices.CollectionsMarshal.AsSpan(vertices).Slice(first, len),
                        scale: unit.MetresPerGridMetre);
                });
            }
            else
            {
                globe.ProjectMesh(
                    east,
                    north,
                    unit.Basis,
                    System.Runtime.InteropServices.CollectionsMarshal.AsSpan(vertices),
                    scale: unit.MetresPerGridMetre);
            }
        }

        int surfaceCount = (total + MaxVerticesPerSurface - 1) / MaxVerticesPerSurface;
        var surfaces = new ImmediateSurfaceData[surfaceCount];
        if (surfaceCount > 1)
        {
            Parallel.For(0, surfaceCount, s =>
            {
                int from = s * MaxVerticesPerSurface;
                int count = Math.Min(MaxVerticesPerSurface, total - from);
                Aabb aabb = SurfaceBounds(vertices, from, count);
                var vertexBytes = new byte[count * _vertexStride];
                var attributeBytes = new byte[count * _attributeStride];
                EncodeVertices(vertices, from, count, vertexBytes);
                EncodeAttributes(uv, uv2, colors, from, count, attributeBytes);
                surfaces[s] = new ImmediateSurfaceData
                {
                    VertexCount = count,
                    Bounds = aabb,
                    VertexBytes = vertexBytes,
                    AttributeBytes = attributeBytes,
                };
            });
        }
        else
        {
            Aabb aabb = SurfaceBounds(vertices, 0, total);
            var vertexBytes = new byte[total * _vertexStride];
            var attributeBytes = new byte[total * _attributeStride];
            EncodeVertices(vertices, 0, total, vertexBytes);
            EncodeAttributes(uv, uv2, colors, 0, total, attributeBytes);
            surfaces[0] = new ImmediateSurfaceData
            {
                VertexCount = total,
                Bounds = aabb,
                VertexBytes = vertexBytes,
                AttributeBytes = attributeBytes,
            };
        }

        prebuilt[vertices] = surfaces;
    }
}
