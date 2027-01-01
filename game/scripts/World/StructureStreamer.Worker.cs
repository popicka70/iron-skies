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
    private void WorkerLoop()
    {
        try
        {
            foreach (Request request in _requests.GetConsumingEnumerable())
            {
                if (request.WarmLandmark is { } warmLandmark)
                {
                    WarmLandmarkTerrain(warmLandmark);
                    continue;
                }

                _results.Enqueue(Decode(request));
            }
        }
        catch (InvalidOperationException)
        {
            // Collection completed during shutdown.
        }
    }

    private Decoded Decode(Request request)
    {
        long started = MeasureCells ? Stopwatch.GetTimestamp() : 0;
        List<Vector3>? vertices = null;
        List<Vector2>? uv = null;
        List<Vector2>? uv2 = null;
        List<Color>? colors = null;
        NetMesh? roads = null;
        NetMesh? bridges = null;
        NetMesh?[]? blockQuadrants = null;
        NetMesh?[]? roadQuadrants = null;
        NetMesh?[]? bridgeQuadrants = null;
        bool[]? recordInWater = null;
        bool[]? meshInWater = null;
        RecordClusterInfo[]? clusterInfo = null;
        List<RoofFurniturePlacement>? furniture = null;
        float[]?[]? furnitureBuffers = null;
        int[]?[]? furnitureParentRecords = null;
        byte[]? groundMaskMips = null;
        try
        {
            (byte[] compressed, int compressedLength, bool pooledCompressed) = ReadFileBytesPooled(request.Path);
            StructureCell.Data data;
            try
            {
                data = StructureCell.Decode(compressed, compressedLength);
            }
            finally
            {
                if (pooledCompressed)
                {
                    ArrayPool<byte>.Shared.Return(compressed);
                }
            }
            // Enrich excessive European residential flat roofs deterministically before roof sorting
            // and buffer sizing (zero ISST v2 / .pck rebuilds; StructureObstacles stays untouched).
            if (request.Kind == Kind.Cell && data.Records.Length > 0)
            {
                BuildingKitProfile cellKit = PaletteOf(request).Kit;
                BuildingRoofEnricher.EnrichRecordRoofs(data.Records, in cellKit);
            }

            // Group records by roof so each roof type fills one contiguous buffer.
            // Compared as bytes: Enum.CompareTo boxes on every comparison.
            Array.Sort(data.Records, static (a, b) => ((byte)a.Roof).CompareTo((byte)b.Roof));
            var start = new int[StructureCell.RoofCount];
            var count = new int[StructureCell.RoofCount];
            for (int i = 0; i < data.Records.Length; i++)
            {
                int roof = (int)data.Records[i].Roof;
                if (count[roof]++ == 0)
                {
                    start[roof] = i;
                }
            }

            // Instance buffers are allocated here on the worker thread; the main
            // thread only fills them (spec 0009 step 16c).
            var buffers = new float[StructureCell.RoofCount][];
            for (int roof = 0; roof < StructureCell.RoofCount; roof++)
            {
                int n = count[roof];
                buffers[roof] = n == 0 ? Array.Empty<float>() : new float[n * FloatsPerInstance];
            }

            // Upper bound for the baked-vertex lists (walls 6 per ring edge plus
            // the roof triangulation); pre-sizing avoids list regrowth on the
            // main thread. Block prisms emit directly into quadrant NetMeshes.
            int[]? blockQuadCapacities = null;
            if (request.Kind == Kind.Cell)
            {
                BuildingKitProfile bakedKit = PaletteOf(request).Kit;
                int baked = 0;
                foreach (StructureCell.Mesh mesh in data.Meshes)
                {
                    bool pitched = ExtrudedRoofBuilder.ShouldUsePitchedRoof(mesh, in bakedKit);
                    int perEdge = pitched ? 6 : (mesh.Eave >= 3.5f ? 24 : 6);
                    foreach (int ring in mesh.RingSizes)
                    {
                        baked += ring * perEdge;
                    }

                    // Medial-subdivision pitched roofs emit at most 6 sub-triangles per triangulation
                    // triangle (3-way junction); exact upper bound avoids main-thread list regrowth.
                    baked += pitched ? mesh.Triangles.Length * 6 : mesh.Triangles.Length;
                }

                vertices = RentVec3(baked);
                uv = RentVec2(baked);
                uv2 = RentVec2(baked);
                colors = RentColor(baked);
            }
            else
            {
                vertices = EmptyVec3;
                uv = EmptyVec2;
                uv2 = EmptyVec2;
                colors = EmptyColor;
                if (data.Meshes.Length > 0)
                {
                    blockQuadCapacities = new int[4];
                    double halfBlock = _blockSize * 0.5;
                    foreach (StructureCell.Mesh mesh in data.Meshes)
                    {
                        int points = mesh.Points.Length / 2;
                        if (points < 3 || mesh.Triangles.Length < 3)
                        {
                            continue;
                        }

                        double sumE = 0.0, sumN = 0.0;
                        for (int i = 0; i < points; i++)
                        {
                            sumE += mesh.Points[i * 2];
                            sumN += mesh.Points[i * 2 + 1];
                        }

                        float localX = (float)(sumE / points - halfBlock);
                        float localZ = (float)-(sumN / points - halfBlock);
                        int q = (localX >= 0.0f ? 1 : 0) | (localZ >= 0.0f ? 2 : 0);
                        int meshVerts = mesh.Triangles.Length;
                        foreach (int ring in mesh.RingSizes)
                        {
                            if (ring >= 3)
                            {
                                meshVerts += ring * 6;
                            }
                        }

                        blockQuadCapacities[q] += meshVerts;
                    }
                }
            }

            double size = request.Kind == Kind.Cell ? _cellSize : _blockSize;
            double originEast = request.X * size;
            double originNorth = request.Y * size;
            if (_waterways is { } waterways)
            {
                Vector2I tileKey = WaterwayData.Key(originEast, originNorth);
                WaterwayData.Tile? waterTile = waterways.Get(tileKey);
                double tileOriginE = tileKey.X * (double)WaterwayData.TileSize;
                double tileOriginN = tileKey.Y * (double)WaterwayData.TileSize;

                bool PointInWater(double worldE, double worldN)
                {
                    if (Airfield.IsInClearZone(worldE, worldN, 40.0))
                    {
                        return false;
                    }
                    double lx = worldE - tileOriginE;
                    double ly = worldN - tileOriginN;
                    if (lx >= 0.0 && lx < WaterwayData.TileSize
                        && ly >= 0.0 && ly < WaterwayData.TileSize)
                    {
                        return waterTile is not null && waterTile.ContainsPoint(lx, ly);
                    }
                    return waterways.IsWater(worldE, worldN);
                }

                for (int i = 0; i < data.Records.Length; i++)
                {
                    ref readonly StructureCell.Record rec = ref data.Records[i];
                    if (PointInWater(originEast + rec.East, originNorth + rec.North))
                    {
                        if (recordInWater is null)
                        {
                            recordInWater = ArrayPool<bool>.Shared.Rent(data.Records.Length);
                            Array.Clear(recordInWater, 0, data.Records.Length);
                        }
                        recordInWater[i] = true;
                    }
                }

                for (int i = 0; i < data.Meshes.Length; i++)
                {
                    StructureCell.Mesh mesh = data.Meshes[i];
                    int points = mesh.Points.Length / 2;
                    int outer = mesh.RingSizes.Length > 0 ? Math.Min(mesh.RingSizes[0], points) : points;
                    if (outer >= 3)
                    {
                        double sumE = 0.0, sumN = 0.0;
                        for (int p = 0; p < outer; p++)
                        {
                            sumE += mesh.Points[p * 2];
                            sumN += mesh.Points[p * 2 + 1];
                        }
                        if (PointInWater(originEast + sumE / outer, originNorth + sumN / outer))
                        {
                            if (meshInWater is null)
                            {
                                meshInWater = ArrayPool<bool>.Shared.Rent(data.Meshes.Length);
                                Array.Clear(meshInWater, 0, data.Meshes.Length);
                            }
                            meshInWater[i] = true;
                        }
                    }
                }
            }

            if (request.Kind == Kind.Cell && (data.Records.Length > 0 || data.Meshes.Length > 0))
            {
                PaletteSet cellPalette = PaletteOf(request);
                PlanCellNearDetailOnWorker(
                    data, cellPalette, recordInWater, meshInWater,
                    out clusterInfo, out furniture, out int[]? furnCounts);
                if (furnCounts is not null)
                {
                    furnitureBuffers = new float[]?[BuildingRoofFurniturePlanner.KindCount];
                    furnitureParentRecords = new int[]?[BuildingRoofFurniturePlanner.KindCount];
                    for (int k = 0; k < BuildingRoofFurniturePlanner.KindCount; k++)
                    {
                        int fc = furnCounts[k];
                        if (fc > 0)
                        {
                            furnitureBuffers[k] = new float[fc * FloatsPerInstance];
                            furnitureParentRecords[k] = new int[fc];
                        }
                    }
                }
            }

            NetworkPolishPlan polish = t_polishPlan ??= new NetworkPolishPlan();
            polish.Clear();
            t_polishWorkspace ??= new NetworkPolishWorkspace();
            NetworkPolishPlanner.Plan(data, originEast, originNorth, polish, t_polishWorkspace);
            int[]? bridgeQuadCapacities = request.Kind == Kind.Block ? new int[4] : null;
            (int roadVerts, int bridgeVerts) = NetworkCapacity(data, polish, bridgeQuadCapacities, size * 0.5);
            RoadsideBlockData? roadsideBlock = request.Kind == Kind.Block
                ? RoadsideAvenuePlanner.PlanBlock(
                    request.X, request.Y, _blockSize, data,
                    Precincts, static (e, n) => Airfield.IsInClearZone(e, n, 40.0))
                : null;
            RoadsideExclusionIndex? roadsideCell = request.Kind == Kind.Cell
                ? RoadsideAvenuePlanner.BuildCellExclusion(request.X, request.Y, _cellSize, data)
                : null;
            if (request.Kind == Kind.Cell && _groundMaskCache is { Enabled: true } gmCache)
            {
                byte[] rented = gmCache.RentMipBuffer();
                if (GroundSurfaceMaskRasterizer.TryRasterizeCell(data, _cellSize, rented))
                {
                    groundMaskMips = rented;
                }
                else
                {
                    gmCache.ReturnMipBuffer(rented);
                }
            }
            roads = RentNetMesh(roadVerts);
            bridges = RentNetMesh(bridgeVerts);
            RoadRegionStyle roadRegion = RoadSurfaceModel.RegionFromKitId(PaletteOf(request).Kit.Id);
            BuildRoadsAndRails(roads, data, polish, originEast, originNorth, size, request.Kind == Kind.Block, roadRegion);
            // Warm terrain height pages covering this cell/block on the worker thread so the main
            // thread's AddInstance/AddBakedMesh never triggers a synchronous 100+ ms DEM page decode
            // when a cell has few/no roads or straddles a 1-degree / 30 m tile boundary.
            ITerrainSource warmMap = HeightSourceFor(request.Kind);
            double halfSize = size * 0.5;
            for (int sy = 0; sy <= 2; sy++)
            {
                double sn = originNorth + sy * halfSize;
                for (int sx = 0; sx <= 2; sx++)
                {
                    warmMap.HeightAt(originEast + sx * halfSize, sn);
                }
            }
            for (int i = 0; i < data.Lines.Length; i++)
            {
                StructureCell.Line line = data.Lines[i];
                if (IsBridge(line) && line.Points.Length >= 4)
                {
                    warmMap.HeightAt(originEast + line.Points[0], originNorth + line.Points[1]);
                    int last = line.Points.Length - 2;
                    warmMap.HeightAt(originEast + line.Points[last], originNorth + line.Points[last + 1]);
                }
            }
            float[]? roadMinX = null, roadMaxX = null, roadMinZ = null, roadMaxZ = null;
            if (request.Kind == Kind.Block)
            {
                // Roads never change after this point; bridges depend on live damage and stay on the main thread.
                int cursor = 0;
                StepPartitionNetworkQuadrants(ref roads, ref roadQuadrants,
                    ref roadMinX, ref roadMaxX, ref roadMinZ, ref roadMaxZ, ref cursor, 0, double.MaxValue);
                blockQuadrants = RentQuadrants(blockQuadCapacities, MinBlockQuadrantVertices);
                bridgeQuadrants = RentQuadrants(bridgeQuadCapacities, 1);
            }

            return new Decoded
            {
                Request = request,
                Data = data,
                RoofStart = start,
                RoofCount = count,
                Buffers = buffers,
                Vertices = vertices,
                Uv = uv,
                Uv2 = uv2,
                Colors = colors,
                Roads = roads,
                Bridges = bridges,
                BlockQuadrants = blockQuadrants,
                BridgeQuadrants = bridgeQuadrants,
                RoadQuadrants = roadQuadrants,
                RoadQuadMinX = roadMinX,
                RoadQuadMaxX = roadMaxX,
                RoadQuadMinZ = roadMinZ,
                RoadQuadMaxZ = roadMaxZ,
                RawRecords = request.Kind == Kind.Cell && _destructionState is not null
                    ? new ResidentRecordRef[data.Records.Length]
                    : null,
                RecordInWater = recordInWater,
                MeshInWater = meshInWater,
                ClusterInfo = clusterInfo,
                Furniture = furniture,
                FurnitureBuffers = furnitureBuffers,
                FurnitureParentRecords = furnitureParentRecords,
                RoadsideBlock = roadsideBlock,
                RoadsideCell = roadsideCell,
                GroundMaskMips = groundMaskMips,
                LoadMilliseconds = started == 0 ? 0 : Elapsed(started),
            };
        }
        catch (Exception error)
        {
            if (vertices is not null) ReturnVec3(vertices);
            if (uv is not null) ReturnVec2(uv);
            if (uv2 is not null) ReturnVec2(uv2);
            if (colors is not null) ReturnColor(colors);
            if (roads is not null) ReturnNetMesh(roads);
            if (bridges is not null) ReturnNetMesh(bridges);
            ReturnQuadrantMeshes(blockQuadrants);
            ReturnQuadrantMeshes(roadQuadrants);
            ReturnQuadrantMeshes(bridgeQuadrants);
            if (recordInWater is not null) ArrayPool<bool>.Shared.Return(recordInWater);
            if (meshInWater is not null) ArrayPool<bool>.Shared.Return(meshInWater);
            if (clusterInfo is not null) ArrayPool<RecordClusterInfo>.Shared.Return(clusterInfo);
            if (furniture is not null) ReturnFurnitureList(furniture);
            if (groundMaskMips is not null) _groundMaskCache?.ReturnMipBuffer(groundMaskMips);
            return new Decoded { Request = request, Error = error.Message };
        }
    }

    private NetMesh?[]? RentQuadrants(int[]? capacities, int minimum)
    {
        if (capacities is null)
        {
            return null;
        }

        var quadrants = new NetMesh?[4];
        for (int q = 0; q < 4; q++)
        {
            if (capacities[q] > 0)
            {
                quadrants[q] = RentNetMesh(Math.Max(minimum, capacities[q]));
            }
        }

        return quadrants;
    }

    private static bool IsBridge(StructureCell.Line line) =>
        (line.Flags & StructureCell.LineBridge) != 0 && line.Bridge != StructureCell.Bridge.None;

    /// <summary>
    /// Everything of the network that does not change in play. Laying it on the terrain takes
    /// milliseconds per line near water, too long for the main thread (spec 0070).
    /// </summary>
    private void BuildRoadsAndRails(NetMesh roads, StructureCell.Data data, NetworkPolishPlan polish,
        double originEast, double originNorth, double size, bool isBlock, RoadRegionStyle roadRegion)
    {
        ITerrainSource heightMap = HeightSourceFor(isBlock ? Kind.Block : Kind.Cell);
        var frame = new StructureNetwork.Frame(
            originEast, originNorth, originEast + size * 0.5, originNorth + size * 0.5);
        RoadUrbanGrid urbanGrid = t_urbanGrid ??= new RoadUrbanGrid();
        urbanGrid.Populate(data, originEast, originNorth, size, isBlock);
        var roadSurface = new StructureNetwork.RoadSurfaceContext(roadRegion, urbanGrid);
        StructureNetwork.SetThreadTileSurfaceContext(originEast, originNorth, isBlock, in roadSurface);

        foreach (StructureCell.Line line in data.Lines)
        {
            if (!IsBridge(line) && !LineInClearZone(line, originEast, originNorth))
            {
                StructureNetwork.AddLine(roads, roads, line, frame, heightMap, isBlock, surface: roadSurface);
            }
        }

        foreach (JunctionCapPlan cap in polish.JunctionCaps)
        {
            if (!Airfield.IsInClearZone(cap.East, cap.North))
            {
                StructureNetwork.AddJunctionCap(roads, cap, frame, heightMap, roadSurface);
            }
        }

        foreach (LevelCrossingPlan crossing in polish.LevelCrossings)
        {
            if (!Airfield.IsInClearZone(crossing.CenterEast, crossing.CenterNorth))
            {
                StructureNetwork.AddLevelCrossing(roads, crossing, frame, heightMap);
            }
        }

        foreach (RailEmbankmentRun run in polish.Embankments)
        {
            if (!EmbankmentInClearZone(run, polish.EmbankmentNodes))
            {
                StructureNetwork.AddRailEmbankment(roads, run, polish.EmbankmentNodes, frame, heightMap, isBlock);
            }
        }
    }

    /// <summary>
    /// Upper-bound vertex counts for the road and bridge accumulators, from the
    /// same densify step and segment cap as <see cref="StructureNetwork"/>. Sizing
    /// the lists here (worker thread) keeps large network meshes from regrowing
    /// and copying on the main thread.
    /// </summary>
    [ThreadStatic]
    private static NetworkPolishWorkspace? t_polishWorkspace;
    [ThreadStatic]
    private static NetworkPolishPlan? t_polishPlan; // read only while its tile is decoded
    [ThreadStatic]
    private static RoadUrbanGrid? t_urbanGrid;

    private static (int Roads, int Bridges) NetworkCapacity(
        StructureCell.Data data, NetworkPolishPlan polish, int[]? bridgeQuadrants, double halfBlock)
    {
        bool isBlock = bridgeQuadrants is not null;
        int roads = 0, bridges = 0;
        foreach (StructureCell.Line line in data.Lines)
        {
            if (line.Points.Length < 4)
            {
                continue;
            }

            bool bridge = IsBridge(line);
            int samples = NetworkSamples(
                line, bridge ? StructureNetwork.DeckStep
                    : line.IsRail ? RailBed.SampleStepM : StructureNetwork.RoadPointSpacing);
            if (samples < 2)
            {
                continue;
            }

            if (bridge)
            {
                int vertices = StructureNetwork.BridgeVertexCapacity(line.Bridge, samples, LineLength(line));
                bridges += vertices;
                if (bridgeQuadrants is not null)
                {
                    AddToTouchedQuadrants(bridgeQuadrants, line, halfBlock, vertices);
                }
            }
            else
            {
                roads += (samples - 1) * 6;
            }
        }

        roads += polish.JunctionCaps.Count * StructureNetwork.JunctionCapVertices
            + polish.LevelCrossings.Count * StructureNetwork.LevelCrossingVertices;
        for (int i = 0; i < polish.Embankments.Count; i++)
        {
            roads += (polish.Embankments[i].NodeCount - 1)
                * StructureNetwork.EmbankmentVerticesPerSegment;
        }

        // Blocks simplify their roads: over London they keep between a seventh and 30 % of the samples.
        // A block that keeps more grows its lists once.
        return (isBlock ? roads / 3 : roads, bridges);
    }

    // A bridge over a quadrant border counts in full on both sides: where it is cut is not known yet.
    private static void AddToTouchedQuadrants(
        int[] quadrants, StructureCell.Line line, double halfBlock, int vertices)
    {
        int touched = 0;
        for (int i = 0; i + 1 < line.Points.Length; i += 2)
        {
            // Same numbering as StepPartitionNetworkQuadrants: x is east, z is south.
            int q = (line.Points[i] >= halfBlock ? 1 : 0) | (line.Points[i + 1] <= halfBlock ? 2 : 0);
            touched |= 1 << q;
        }

        for (int q = 0; q < 4; q++)
        {
            if ((touched & (1 << q)) != 0)
            {
                quadrants[q] += vertices;
            }
        }
    }

    private static double LineLength(StructureCell.Line line)
    {
        double length = 0.0;
        for (int i = 0; i + 3 < line.Points.Length; i += 2)
        {
            double de = line.Points[i + 2] - line.Points[i], dn = line.Points[i + 3] - line.Points[i + 1];
            length += Math.Sqrt(de * de + dn * dn);
        }

        return length;
    }

    private static int NetworkSamples(StructureCell.Line line, double step)
    {
        int samples = 0;
        int points = line.Points.Length / 2;
        for (int i = 0; i < points - 1; i++)
        {
            double e0 = line.Points[i * 2], n0 = line.Points[i * 2 + 1];
            double e1 = line.Points[i * 2 + 2], n1 = line.Points[i * 2 + 3];
            double length = Math.Sqrt((e1 - e0) * (e1 - e0) + (n1 - n0) * (n1 - n0));
            if (length < 0.05)
            {
                continue;
            }

            int steps = Math.Clamp((int)Math.Ceiling(length / step), 1, 200);
            samples += samples == 0 ? steps + 1 : steps;
        }

        return samples;
    }

    private static readonly object GodotFileReadLock = new();

    private static (byte[] Buffer, int Length, bool Pooled) ReadFileBytesPooled(string path)
    {
        string global = ProjectSettings.GlobalizePath(path);
        if (!string.IsNullOrEmpty(global)
            && !global.StartsWith("res://", StringComparison.Ordinal)
            && File.Exists(global))
        {
            using var fs = new FileStream(
                global,
                FileMode.Open,
                System.IO.FileAccess.Read,
                FileShare.Read,
                bufferSize: 16384);
            int length = checked((int)fs.Length);
            if (length == 0)
            {
                return (Array.Empty<byte>(), 0, false);
            }

            byte[] buffer = ArrayPool<byte>.Shared.Rent(length);
            try
            {
                fs.ReadExactly(buffer.AsSpan(0, length));
                return (buffer, length, true);
            }
            catch
            {
                ArrayPool<byte>.Shared.Return(buffer);
                throw;
            }
        }

        lock (GodotFileReadLock)
        {
            byte[] bytes = FileAccess.GetFileAsBytes(path);
            return (bytes, bytes.Length, false);
        }
    }

}
