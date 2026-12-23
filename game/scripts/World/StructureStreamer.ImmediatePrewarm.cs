using System;
using System.Collections.Generic;
using System.Threading.Tasks;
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
        ITerrainSource uncarved = map is CarvedTerrain carved ? carved.UncarvedBase : map;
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
    }
}
