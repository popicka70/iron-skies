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
    private static readonly string[] RoofNodeNames = BuildRoofNodeNames();

    private static string[] BuildRoofNodeNames()
    {
        var names = new string[StructureCell.RoofCount];
        for (int r = 0; r < names.Length; r++)
        {
            names[r] = $"Roof{(StructureCell.Roof)r}";
        }
        return names;
    }

    private RoadUrbanGrid? _bridgeUrbanGrid;
    private StructureCell.Data? _bridgeUrbanGridData;

    // ---------------------------------------------------------------- finishing

    private Job? StartJob(Decoded decoded, long key)
    {
        if (decoded.Data is null)
        {
            GD.PushError($"Structures: {decoded.Request.Path}: {decoded.Error}");
            return null;
        }

        bool isCell = decoded.Request.Kind == Kind.Cell;
        bool trackDestruction = _destructionState is not null && isCell;
        bool trackBlock = !isCell;
        uint initRev = 0;
        RazedSectorMask initRazed = default;
        bool initHasDamage = false;
        if (trackDestruction)
        {
            initRev = _destructionState!.GetCellRevision(decoded.Request.X, decoded.Request.Y);
            initRazed = _destructionState.GetRazedMask(decoded.Request.X, decoded.Request.Y);
            initHasDamage = initRev > 0 || !initRazed.IsEmpty;
        }

        // All buffers and vertex lists were allocated on the worker thread in
        // Decode; this only wires them to the job (spec 0009 step 16c).
        return new Job
        {
            Decoded = decoded,
            Key = key,
            Buffers = decoded.Buffers,
            Filled = new int[StructureCell.RoofCount],
            Vertices = decoded.Vertices,
            Uv = decoded.Uv,
            Uv2 = decoded.Uv2,
            Colors = decoded.Colors,
            Roads = decoded.Roads,
            Bridges = decoded.Bridges,
            InitialRevision = initRev,
            InitialRazedMask = initRazed,
            InitialHasDamage = initHasDamage,
            BlockQuadrants = decoded.BlockQuadrants,
            BridgeQuadrants = decoded.BridgeQuadrants,
            RoadQuadrants = decoded.RoadQuadrants,
            RoadQuadMinX = decoded.RoadQuadMinX,
            RoadQuadMaxX = decoded.RoadQuadMaxX,
            RoadQuadMinZ = decoded.RoadQuadMinZ,
            RoadQuadMaxZ = decoded.RoadQuadMaxZ,
            // Null only for a cell decoded before the destruction state arrived.
            RawRecords = trackDestruction
                ? decoded.RawRecords ?? new ResidentRecordRef[decoded.Data.Records.Length]
                : null,
            ExtrudedSlices = trackDestruction && decoded.Data.Meshes.Length > 0
                ? new List<ResidentExtrudedSlice>(decoded.Data.Meshes.Length)
                : null,
            RoofInstances = (trackDestruction || trackBlock)
                ? new MultiMeshInstance3D?[StructureCell.RoofCount]
                : null,
            CellRoofInstances = isCell ? new MultiMeshInstance3D?[StructureCell.RoofCount] : null,
            CellRoofAabbs = isCell ? new Aabb[StructureCell.RoofCount] : null,
            FurnitureBuffers = isCell ? decoded.FurnitureBuffers : null,
            FurnitureFilled = isCell && decoded.FurnitureBuffers is not null
                ? new int[BuildingRoofFurniturePlanner.KindCount]
                : null,
            FurnitureParentRecords = isCell ? decoded.FurnitureParentRecords : null,
            FurnitureInstances = isCell && decoded.FurnitureBuffers is not null
                ? new MultiMeshInstance3D?[BuildingRoofFurniturePlanner.KindCount]
                : null,
            ExtrudedInstances = trackDestruction && decoded.Data.Meshes.Length > 0
                ? new List<MeshInstance3D>()
                : null,
            InitialOverlays = initHasDamage ? new List<InitialOverlayItem>[4] : null,
            InitialStates = initHasDamage
                ? new List<(bool, int, DamageStage, byte, DamagedMeshKind, int)>()
                : null,
            InitialOverlayLayers = initHasDamage ? new DamageOverlayLayer?[4] : null,
            BlockTowers = trackBlock ? new List<BlockTowerRef>() : null,
            BlockMeshInstances = trackBlock ? new List<MeshInstance3D>(4) : null,
        };
    }

    /// <summary>Advances a job within the budget; returns true once committed.</summary>
    private bool StepJob(Job job, double budgetMilliseconds)
    {
        if (!MeasureCells || job.Decoded.Request.Kind != Kind.Cell)
            return AdvanceJob(job, budgetMilliseconds);
        long started = Stopwatch.GetTimestamp();
        bool finished = AdvanceJob(job, budgetMilliseconds);
        job.MainMilliseconds += Elapsed(started);
        if (finished)
        {
            CellLoadSamples.Add(job.Decoded.LoadMilliseconds);
            CellCommitSamples.Add(job.MainMilliseconds);
        }
        return finished;
    }

    private bool AdvanceJob(Job job, double budgetMilliseconds)
    {
        long start = Stopwatch.GetTimestamp();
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
            // Check after every 8 records: a single record is cheap, but a cold
            // first batch must not overrun the budget by a 32-record chunk.
            if ((job.RecordIndex & 3) == 0 && Elapsed(start) >= budgetMilliseconds)
            {
                return false;
            }
        }

        while (job.MeshIndex < data.Meshes.Length)
        {
            bool meshInWater = job.Decoded.MeshInWater is { } mw && mw[job.MeshIndex];
            AddBakedMesh(job, data.Records.Length + job.MeshIndex, data.Meshes[job.MeshIndex], request.Kind, originEast,
                originNorth, centreEast, centreNorth, meshInWater);
            job.MeshIndex++;
            if (Elapsed(start) >= budgetMilliseconds)
            {
                return false;
            }
        }

        var frame = new StructureNetwork.Frame(originEast, originNorth, centreEast, centreNorth);
        bool isBlock = request.Kind == Kind.Block;
        RoadRegionStyle bridgeRoadRegion = RoadSurfaceModel.RegionFromKitId(PaletteOf(request).Kit.Id);
        while (job.LineIndex < data.Lines.Length)
        {
            StructureCell.Line line = data.Lines[job.LineIndex];
            // Roads and rails arrive built from the worker; bridges depend on live damage.
            if (IsBridge(line) && !LineInClearZone(line, originEast, originNorth))
            {
                int cellX = request.Kind == Kind.Cell ? request.X : 0;
                int cellY = request.Kind == Kind.Cell ? request.Y : 0;
                if (request.Kind == Kind.Cell)
                {
                    job.BridgeIds ??= new HashSet<ulong>();
                    job.BridgeIds.Add(BridgeGeometry.ComputeCellBridgeId(cellX, cellY, line));
                }

                if (!ReferenceEquals(_bridgeUrbanGridData, data))
                {
                    _bridgeUrbanGrid ??= new RoadUrbanGrid();
                    _bridgeUrbanGrid.Populate(data, originEast, originNorth, size, isBlock);
                    _bridgeUrbanGridData = data;
                }

                var bridgeSurface = new StructureNetwork.RoadSurfaceContext(bridgeRoadRegion, _bridgeUrbanGrid);
                ITerrainSource bridgeHeightMap = HeightSourceFor(request.Kind);
                StructureNetwork.AddLine(
                    job.Roads, job.Bridges, line, frame, bridgeHeightMap,
                    isBlock: isBlock,
                    cellX: cellX, cellY: cellY, segmentedDamage: _destructionState,
                    surface: bridgeSurface);
                job.LineIndex++;
                if (Elapsed(start) >= budgetMilliseconds)
                {
                    return false;
                }

                continue;
            }

            job.LineIndex++;
        }

        if (ReferenceEquals(_bridgeUrbanGridData, data))
        {
            _bridgeUrbanGridData = null;
        }

        if (request.Kind == Kind.Block && !StepPartitionNetworkQuadrants(
                ref job.Bridges, ref job.BridgeQuadrants, ref job.BridgeQuadMinX, ref job.BridgeQuadMaxX,
                ref job.BridgeQuadMinZ, ref job.BridgeQuadMaxZ, ref job.BridgeQuadVertexCursor,
                start, budgetMilliseconds))
        {
            return false;
        }

        if (job.CommitSteps is null)
        {
            if (Elapsed(start) >= budgetMilliseconds)
            {
                return false;
            }

            PrepareCommit(job, centreEast, centreNorth);
            if (Elapsed(start) >= budgetMilliseconds)
            {
                return false;
            }
        }

        while (job.CommitIndex < job.CommitSteps!.Count)
        {
            job.CommitSteps[job.CommitIndex++]();
            if (Elapsed(start) >= budgetMilliseconds)
            {
                return false;
            }
        }

        FinishCommit(job, centreEast, centreNorth);
        return true;
    }

    private static bool LineInClearZone(StructureCell.Line line, double originEast,
        double originNorth)
    {
        for (int i = 0; i < line.Points.Length; i += 2)
        {
            if (Airfield.IsInClearZone(originEast + line.Points[i],
                    originNorth + line.Points[i + 1]))
            {
                return true;
            }
        }

        return false;
    }

    private static bool EmbankmentInClearZone(
        in RailEmbankmentRun run, List<RailEmbankmentNode> nodes)
    {
        for (int i = 0; i < run.NodeCount; i++)
        {
            RailEmbankmentNode n = nodes[run.StartNode + i];
            if (Airfield.IsInClearZone(n.East, n.North))
            {
                return true;
            }
        }

        return false;
    }

    private void AddInstance(Job job, int sourceIndex, StructureCell.Record record, double originEast,
        double originNorth, double centreEast, double centreNorth, bool inWater = false)
    {
        int roof = (int)record.Roof;
        int slot = job.Filled[roof];
        float[] buffer = job.Buffers[roof];
        double east = originEast + record.East;
        double north = originNorth + record.North;

        int recIndex = -1;
        ulong canonicalId = 0;
        if (job.RawRecords is not null)
        {
            canonicalId = StructureIdentity.CanonicalId(in record);
            byte subSector = (byte)WorldDestructionState.ComputeSubSector(record.East, record.North);
            byte recFlags = StructureIdentity.IsChurchTower(canonicalId)
                ? ResidentRecordRef.FlagChurchTower
                : (byte)0;
            bool skipped = Airfield.IsInClearZone(east, north, AirfieldMargin)
                || Precincts.Contains(east, north) || inWater;
            if (skipped)
            {
                recFlags |= ResidentRecordRef.FlagSkipped;
            }
            recIndex = job.RawRecordWrite++;
            job.RawRecords[recIndex] = new ResidentRecordRef(
                canonicalId, slot, (byte)roof, subSector, record.Archetype, recFlags);
            if (skipped)
            {
                Array.Clear(buffer, slot * FloatsPerInstance, FloatsPerInstance);
                job.Filled[roof] = slot + 1;
                WriteFurnitureForRecord(job, sourceIndex, skipRecord: true,
                    originEast, originNorth, centreEast, centreNorth, 0.0f, Colors.Black, 0.0f);
                return;
            }
        }
        else if (Airfield.IsInClearZone(east, north, AirfieldMargin)
            || Precincts.Contains(east, north) || inWater)
        {
            // Zero-scale instance: keeps buffer layout simple, draws nothing.
            Array.Clear(buffer, slot * FloatsPerInstance, FloatsPerInstance);
            job.Filled[roof] = slot + 1;
            WriteFurnitureForRecord(job, sourceIndex, skipRecord: true,
                originEast, originNorth, centreEast, centreNorth, 0.0f, Colors.Black, 0.0f);
            return;
        }
        else if (job.BlockTowers is not null)
        {
            canonicalId = StructureIdentity.CanonicalId(in record);
            if (StructureIdentity.IsChurchTower(canonicalId))
            {
                job.BlockTowers.Add(new BlockTowerRef
                {
                    CanonicalId = canonicalId,
                    Roof = (byte)roof,
                    Slot = slot,
                    EastInBlockM = record.East,
                    NorthInBlockM = record.North,
                });
            }
        }

        ITerrainSource heightMap = HeightSourceFor(job.Decoded.Request.Kind);
        float c = MathF.Cos(record.Yaw), s = MathF.Sin(record.Yaw);
        double hl = record.Length * 0.5, hw = record.Width * 0.5;
        double minGround = double.MaxValue, maxGround = double.MinValue;
        for (int k = 0; k < 4; k++)
        {
            double dl = (k & 1) == 0 ? -hl : hl;
            double dw = (k & 2) == 0 ? -hw : hw;
            double h = heightMap.HeightAt(east + dl * c - dw * s, north + dl * s + dw * c);
            minGround = Math.Min(minGround, h);
            maxGround = Math.Max(maxGround, h);
        }

        double baseY = minGround - 0.4;
        float eaveTopY = (float)(maxGround + record.Eave);
        float height = (float)(eaveTopY - baseY);
        // Godot: X = east, Z = −north. Rotation about +Y by yaw maps the local
        // long axis (+X) to (cos, 0, −sin), i.e. east·cos + north·sin.
        var xAxis = new Vector3(c, 0.0f, -s) * record.Length;
        var yAxis = new Vector3(0.0f, height, 0.0f);
        var zAxis = new Vector3(s, 0.0f, c) * record.Width;
        var origin = new Vector3((float)(east - centreEast), (float)baseY,
            (float)-(north - centreNorth));
        PaletteSet recPalette = PaletteOf(job.Decoded.Request);
        byte effectiveVariant = job.Decoded.ClusterInfo is { } clusters && sourceIndex < clusters.Length
            ? clusters[sourceIndex].CanonicalVariant
            : record.Variant;
        Color colour = PaletteColour(recPalette, record.Archetype,
            effectiveVariant, record.Id);
        if (!recPalette.Kit.IsNorthAfrica && job.Decoded.Request.Kind == Kind.Cell)
        {
            if (record.Roof == StructureCell.Roof.Flat)
            {
                int[] flatCols = recPalette.FlatRoofIndices;
                colour.G = flatCols[effectiveVariant % flatCols.Length] / 15.0f;
            }
            else
            {
                int rIdx = Math.Clamp((int)MathF.Round(colour.G * 15.0f), 0, 15);
                if (recPalette.RoofMaterialTable[rIdx] == BuildingPaletteResolver.SliceTarGravel)
                {
                    int wIdx = Math.Clamp((int)MathF.Round(colour.R * 15.0f), 0, 15);
                    int pitchedIdx = BuildingPaletteResolver.PickContrastingPitchedRoof(
                        wIdx, effectiveVariant, recPalette.PitchedRoofIndices,
                        recPalette.Data.Walls, recPalette.Data.Roofs,
                        recPalette.RoofMaterialTable, isNorthAfrica: false);
                    colour.G = pitchedIdx / 15.0f;
                }
            }
        }
        int o = slot * FloatsPerInstance;

        float scorchF = 0.0f;
        if (job.InitialHasDamage && recIndex >= 0)
        {
            BuildingDamageFlags initFlags = _destructionState!.GetBuildingFlags(
                job.Decoded.Request.X, job.Decoded.Request.Y,
                canonicalId, record.East, record.North);
            if (initFlags.Stage >= DamageStage.Gutted)
            {
                Array.Clear(buffer, o, FloatsPerInstance);
                job.Filled[roof] = slot + 1;
                WriteFurnitureForRecord(job, sourceIndex, skipRecord: true,
                    originEast, originNorth, centreEast, centreNorth, eaveTopY, colour, 0.0f);

                DamagedMeshKind kind = StructureDestructionMapping.SelectDamagedMeshKind(
                    initFlags.Stage, canonicalId);
                scorchF = StructureDestructionMapping.ScorchFactor(initFlags);
                Transform3D overlayTransform = BuildDamagedTransform(
                    xAxis, yAxis, zAxis, origin, kind, initFlags.BreachVariant,
                    record.Archetype, _destructionState);
                var list = job.InitialOverlays![(int)kind] ??= new List<InitialOverlayItem>();
                int overlaySlot = list.Count;
                list.Add(new InitialOverlayItem(kind, overlayTransform, colour, scorchF, false, recIndex));
                job.InitialStates!.Add((false, recIndex, initFlags.Stage,
                    StructureDestructionMapping.QuantizeScorch(scorchF), kind, overlaySlot));
                return;
            }

            if (initFlags.Stage == DamageStage.Light)
            {
                scorchF = StructureDestructionMapping.ScorchFactor(initFlags);
                job.InitialStates!.Add((false, recIndex, DamageStage.Light,
                    StructureDestructionMapping.QuantizeScorch(scorchF), DamagedMeshKind.None, -1));
            }
        }

        // MultiMesh Transform3D buffer layout: 3×4 row-major (basis rows + origin).
        buffer[o + 0] = xAxis.X; buffer[o + 1] = yAxis.X; buffer[o + 2] = zAxis.X; buffer[o + 3] = origin.X;
        buffer[o + 4] = xAxis.Y; buffer[o + 5] = yAxis.Y; buffer[o + 6] = zAxis.Y; buffer[o + 7] = origin.Y;
        buffer[o + 8] = xAxis.Z; buffer[o + 9] = yAxis.Z; buffer[o + 10] = zAxis.Z; buffer[o + 11] = origin.Z;
        buffer[o + 12] = colour.R; buffer[o + 13] = colour.G; buffer[o + 14] = colour.B; buffer[o + 15] = colour.A;
        buffer[o + 16] = StructureKit.RoofHeight(record.Roof, record.Length, record.Width, record.Pitch);
        buffer[o + 17] = scorchF; buffer[o + 18] = 0.0f; buffer[o + 19] = 0.0f;
        job.Filled[roof] = slot + 1;
        WriteFurnitureForRecord(job, sourceIndex, skipRecord: false,
            originEast, originNorth, centreEast, centreNorth, eaveTopY, colour, scorchF);
    }

    private void AddBakedMesh(Job job, int furnitureParentKey, StructureCell.Mesh mesh, Kind kind, double originEast,
        double originNorth, double centreEast, double centreNorth, bool inWater = false)
    {
        if (inWater)
        {
            if (kind == Kind.Cell)
                WriteFurnitureForRecord(job, furnitureParentKey, skipRecord: true,
                    originEast, originNorth, centreEast, centreNorth, 0.0f, Colors.Black, 0.0f);
            return;
        }
        int points = mesh.Points.Length / 2;
        if (points < 3 || mesh.Triangles.Length < 3)
        {
            if (kind == Kind.Cell)
                WriteFurnitureForRecord(job, furnitureParentKey, skipRecord: true,
                    originEast, originNorth, centreEast, centreNorth, 0.0f, Colors.Black, 0.0f);
            return;
        }

        double sumE = 0.0, sumN = 0.0;
        for (int i = 0; i < points; i++)
        {
            sumE += mesh.Points[i * 2];
            sumN += mesh.Points[i * 2 + 1];
        }

        if (Airfield.IsInClearZone(originEast + sumE / points, originNorth + sumN / points,
                AirfieldMargin))
        {
            if (kind == Kind.Cell)
                WriteFurnitureForRecord(job, furnitureParentKey, skipRecord: true,
                    originEast, originNorth, centreEast, centreNorth, 0.0f, Colors.Black, 0.0f);
            return;
        }

        // Ground: min/max over the outer ring (≤ 24 samples on big L2 prisms).
        int outer = mesh.RingSizes.Length > 0 ? mesh.RingSizes[0] : points;
        if (outer >= 3 && Precincts.ContainsFootprintCentre(mesh.Points, outer, originEast, originNorth))
        {
            if (kind == Kind.Cell)
                WriteFurnitureForRecord(job, furnitureParentKey, skipRecord: true,
                    originEast, originNorth, centreEast, centreNorth, 0.0f, Colors.Black, 0.0f);
            return;
        }

        ITerrainSource heightMap = HeightSourceFor(kind);
        int step = Math.Max(1, outer / 24);
        double minGround = double.MaxValue, maxGround = double.MinValue;
        for (int i = 0; i < outer; i += step)
        {
            double h = heightMap.HeightAt(originEast + mesh.Points[i * 2],
                originNorth + mesh.Points[i * 2 + 1]);
            minGround = Math.Min(minGround, h);
            maxGround = Math.Max(maxGround, h);
        }

        float baseY = (float)(minGround - (kind == Kind.Block ? 2.0 : 0.4));
        float bodyTop = (float)(maxGround - baseY + mesh.Eave);
        float topY = baseY + bodyTop;
        PaletteSet palette = PaletteOf(job.Decoded.Request);
        // Merged L2 prisms carry their dominant member's archetype and variant (spec 0009
        // / build_structures.py dominant_palette_key), so they use the same wall/roof
        // palette lookup as instanced and extruded buildings rather than one flat block row.
        Color colour = PaletteColour(palette, mesh.Archetype, mesh.Variant, mesh.Id);
        ExtrudedRoofBuilder.BuildResult extrudedRoofResult = default;
        List<ExtrudedRoofBuilder.RoofVertex>? extrudedRoofScratch = null;
        if (kind == Kind.Cell)
        {
            extrudedRoofScratch = GetExtrudedRoofScratch();
            extrudedRoofScratch.Clear();
            BuildingKitProfile cellKit = palette.Kit;
            extrudedRoofResult = ExtrudedRoofBuilder.BuildRoof(
                mesh, originEast, originNorth, centreEast, centreNorth,
                topY, bodyTop, in cellKit, extrudedRoofScratch, GetExtrudedRoofWorkspace());
            if (!extrudedRoofResult.UsedPitchedRoof)
            {
                // Flat industrial/commercial roofs use each palette's resolved tar/slate/zinc
                // flat-deck colours (or limewashed terraces in North Africa); pitched courtyard
                // roofs preserve their regional clay/slate/zinc roof colour!
                int[] flatCols = palette.FlatRoofIndices;
                colour.G = flatCols[mesh.Variant % flatCols.Length] / 15.0f;
            }
            else if (!palette.Kit.IsNorthAfrica)
            {
                // Pitched courtyard roofs (including upgraded Roman apartments and historic
                // multi-courtyard civic palaces) must never inherit black tarred-felt decks!
                int rIdx = Math.Clamp((int)MathF.Round(colour.G * 15.0f), 0, 15);
                if (palette.RoofMaterialTable[rIdx] == BuildingPaletteResolver.SliceTarGravel)
                {
                    int wIdx = Math.Clamp((int)MathF.Round(colour.R * 15.0f), 0, 15);
                    int pitchedIdx = BuildingPaletteResolver.PickContrastingPitchedRoof(
                        wIdx, mesh.Variant, palette.PitchedRoofIndices,
                        palette.Data.Walls, palette.Data.Roofs,
                        palette.RoofMaterialTable, isNorthAfrica: false);
                    colour.G = pitchedIdx / 15.0f;
                }
            }
        }

        float scorchF = 0.0f;
        ulong canonicalId = 0;
        byte subSector = 0;
        float obbCe = 0.0f, obbCn = 0.0f, obbLen = 0.0f, obbWid = 0.0f, obbYaw = 0.0f;
        bool trackExtruded = kind == Kind.Cell && job.ExtrudedSlices is not null;
        if (trackExtruded)
        {
            canonicalId = StructureIdentity.CanonicalId(mesh);
            double localCentroidE = sumE / points;
            double localCentroidN = sumN / points;
            subSector = (byte)WorldDestructionState.ComputeSubSector(localCentroidE, localCentroidN);
            StructureDestructionMapping.ComputeOrientedBox2D(
                mesh.Points, outer, originEast, originNorth, centreEast, centreNorth,
                out obbCe, out obbCn, out obbLen, out obbWid, out obbYaw);

            if (job.InitialHasDamage)
            {
                BuildingDamageFlags initFlags = _destructionState!.GetBuildingFlags(
                    job.Decoded.Request.X, job.Decoded.Request.Y,
                    canonicalId, localCentroidE, localCentroidN);
                scorchF = StructureDestructionMapping.ScorchFactor(initFlags);
                if (initFlags.Stage >= DamageStage.Gutted)
                {
                    if (kind == Kind.Cell)
                        WriteFurnitureForRecord(job, furnitureParentKey, skipRecord: true,
                            originEast, originNorth, centreEast, centreNorth, topY, colour, 0.0f);
                    int extIdx = job.ExtrudedSlices!.Count;
                    job.ExtrudedSlices.Add(new ResidentExtrudedSlice(
                        canonicalId, 0, 0, 0, subSector, mesh.Archetype,
                        obbCe, obbCn, baseY, bodyTop, obbLen, obbWid, obbYaw, PackColor(colour)));
                    DamagedMeshKind dmgKind = StructureDestructionMapping.SelectDamagedMeshKind(
                        initFlags.Stage, canonicalId);
                    Transform3D overlayTransform = BuildExtrudedDamagedTransform(
                        obbCe, obbCn, baseY, bodyTop, obbLen, obbWid, obbYaw,
                        dmgKind, initFlags.BreachVariant, mesh.Archetype, _destructionState);
                    var list = job.InitialOverlays![(int)dmgKind] ??= new List<InitialOverlayItem>();
                    int overlaySlot = list.Count;
                    list.Add(new InitialOverlayItem(dmgKind, overlayTransform, colour, scorchF, true, extIdx));
                    job.InitialStates!.Add((true, extIdx, initFlags.Stage,
                        StructureDestructionMapping.QuantizeScorch(scorchF), dmgKind, overlaySlot));
                    return;
                }
            }
        }

        int vertStart = kind == Kind.Cell ? job.Vertices.Count : 0;
        NetMesh? blockDst = null;
        int blockQuad = 0;
        float qMinX = 0.0f, qMaxX = 0.0f, qMinZ = 0.0f, qMaxZ = 0.0f;
        if (kind == Kind.Block)
        {
            job.BlockQuadrants ??= new NetMesh?[4];
            if (job.BlockQuadMinX is null)
            {
                job.BlockQuadMinX = new[] { float.MaxValue, float.MaxValue, float.MaxValue, float.MaxValue };
                job.BlockQuadMaxX = new[] { float.MinValue, float.MinValue, float.MinValue, float.MinValue };
                job.BlockQuadMinZ = new[] { float.MaxValue, float.MaxValue, float.MaxValue, float.MaxValue };
                job.BlockQuadMaxZ = new[] { float.MinValue, float.MinValue, float.MinValue, float.MinValue };
            }

            float localX = (float)(originEast + sumE / points - centreEast);
            float localZ = (float)-(originNorth + sumN / points - centreNorth);
            blockQuad = (localX >= 0.0f ? 1 : 0) | (localZ >= 0.0f ? 2 : 0);
            blockDst = job.BlockQuadrants[blockQuad] ??= RentNetMesh(MinBlockQuadrantVertices);
            qMinX = job.BlockQuadMinX![blockQuad];
            qMaxX = job.BlockQuadMaxX![blockQuad];
            qMinZ = job.BlockQuadMinZ![blockQuad];
            qMaxZ = job.BlockQuadMaxZ![blockQuad];
        }

        List<Vector3> dstVerts = blockDst?.Vertices ?? job.Vertices;
        List<Vector2> dstUv = blockDst?.Uv ?? job.Uv;
        List<Vector2> dstUv2 = blockDst?.Uv2 ?? job.Uv2;
        List<Color> dstColors = blockDst?.Colors ?? job.Colors;
        Vector2 uv2Val = new(bodyTop, scorchF);

        void EmitVertex(Vector3 pos, Vector2 uvCoord)
        {
            dstVerts.Add(pos);
            dstUv.Add(uvCoord);
            dstUv2.Add(uv2Val);
            dstColors.Add(colour);
            if (blockDst is not null)
            {
                if (pos.X < qMinX) qMinX = pos.X;
                if (pos.X > qMaxX) qMaxX = pos.X;
                if (pos.Z < qMinZ) qMinZ = pos.Z;
                if (pos.Z > qMaxZ) qMaxZ = pos.Z;
            }
        }

        Vector3 Local(int index, float y) => new(
            (float)(originEast + mesh.Points[index * 2] - centreEast), y,
            (float)-(originNorth + mesh.Points[index * 2 + 1] - centreNorth));

        // Walls: every ring edge, UV = (metres along the wall, metres above base).
        // Canonicalized to Godot 4 CW outward winding for cull_back.
        int ringStart = 0;
        for (int ringIndex = 0; ringIndex < mesh.RingSizes.Length; ringIndex++)
        {
            int ringSize = mesh.RingSizes[ringIndex];
            if (ringSize < 3)
            {
                ringStart += ringSize;
                continue;
            }

            double area2 = StructureStreamingMath.ComputeRingSignedArea2(mesh.Points, ringStart, ringSize);
            bool flipToCw = StructureStreamingMath.ShouldFlipWallQuadToCw(area2, isHole: ringIndex > 0);
            int wallStyle = palette.Style[Math.Min((int)mesh.Archetype, palette.Style.Length - 1)];
            float styleBay = wallStyle == 4 ? 4.4f : wallStyle == 3 ? 3.8f : wallStyle == 2 ? 3.0f : 3.1f;
            float along = 0.0f;
            for (int i = 0; i < ringSize; i++)
            {
                int a = ringStart + i;
                int b = ringStart + (i + 1) % ringSize;
                Vector3 a0 = Local(a, baseY), b0 = Local(b, baseY);
                Vector3 a1 = Local(a, topY), b1 = Local(b, topY);
                float length = a0.DistanceTo(b0);
                // On 2 km cell extruded walls, snap each wall edge to an integer bay multiple so
                // windows never slice at polygon corners, and mark <2.2 m jogs as blank masonry piers.
                float u0, u1;
                if (kind == Kind.Cell)
                {
                    if (length < 2.2f)
                    {
                        u0 = -100.0f - along;
                        u1 = -100.0f - (along + length);
                    }
                    else
                    {
                        int nBays = Math.Max(1, (int)MathF.Round((length - 0.55f) / styleBay));
                        u0 = 0.0f;
                        u1 = nBays * styleBay;
                    }
                }
                else
                {
                    u0 = along;
                    u1 = along + length;
                }
                Vector2 ua0 = new(u0, 0.0f);
                Vector2 ub0 = new(u1, 0.0f);
                Vector2 ub1 = new(u1, bodyTop);
                Vector2 ua1 = new(u0, bodyTop);
                if (flipToCw)
                {
                    EmitVertex(a0, ua0);
                    EmitVertex(b1, ub1);
                    EmitVertex(b0, ub0);
                    EmitVertex(a0, ua0);
                    EmitVertex(a1, ua1);
                    EmitVertex(b1, ub1);
                }
                else
                {
                    EmitVertex(a0, ua0);
                    EmitVertex(b0, ub0);
                    EmitVertex(b1, ub1);
                    EmitVertex(a0, ua0);
                    EmitVertex(b1, ub1);
                    EmitVertex(a1, ua1);
                }
                along += length;
            }

            ringStart += ringSize;
        }

        // Roof: pitched inset-ridge or parapeted deck for 2 km cell meshes (ADR-0043);
        // flat triangulation for far 8 km L2 merged blocks.
        if (kind == Kind.Cell && extrudedRoofScratch is { Count: >= 3 })
        {
            WriteFurnitureForRecord(job, furnitureParentKey, skipRecord: false,
                originEast, originNorth, centreEast, centreNorth, topY, colour, scorchF);
            for (int i = 0; i < extrudedRoofScratch.Count; i++)
            {
                ExtrudedRoofBuilder.RoofVertex rv = extrudedRoofScratch[i];
                float vCoord = rv.IsRoofSurface
                    ? MathF.Max(rv.V, bodyTop + 0.06f)
                    : MathF.Min(rv.V, bodyTop - 0.08f);
                EmitVertex(new Vector3(rv.X, rv.Y, rv.Z), new Vector2(rv.U, vCoord));
            }
            extrudedRoofScratch.Clear();
        }
        else
        {
            for (int t = 0; t + 2 < mesh.Triangles.Length; t += 3)
            {
                Vector3 p0 = Local(mesh.Triangles[t], topY);
                Vector3 p1 = Local(mesh.Triangles[t + 1], topY);
                Vector3 p2 = Local(mesh.Triangles[t + 2], topY);
                if (StructureStreamingMath.ShouldFlipTopFacingToCw(p0.X, p0.Z, p1.X, p1.Z, p2.X, p2.Z))
                {
                    (p1, p2) = (p2, p1);
                }

                EmitVertex(p0, new Vector2(p0.X, bodyTop));
                EmitVertex(p1, new Vector2(p1.X, bodyTop));
                EmitVertex(p2, new Vector2(p2.X, bodyTop));
            }
        }

        if (blockDst is not null)
        {
            job.BlockQuadMinX![blockQuad] = qMinX;
            job.BlockQuadMaxX![blockQuad] = qMaxX;
            job.BlockQuadMinZ![blockQuad] = qMinZ;
            job.BlockQuadMaxZ![blockQuad] = qMaxZ;
        }

        if (trackExtruded)
        {
            int vertCount = job.Vertices.Count - vertStart;
            int pos = vertStart;
            int remaining = vertCount;
            bool firstSlice = true;
            uint packed = PackColor(colour);
            while (remaining > 0)
            {
                int surfIdx = pos / MaxVerticesPerSurface;
                int localStart = pos % MaxVerticesPerSurface;
                int chunk = Math.Min(remaining, MaxVerticesPerSurface - localStart);
                int extIdx = job.ExtrudedSlices!.Count;
                job.ExtrudedSlices.Add(new ResidentExtrudedSlice(
                    canonicalId, surfIdx, localStart, chunk, subSector, mesh.Archetype,
                    obbCe, obbCn, baseY, bodyTop, firstSlice ? obbLen : 0.0f, obbWid, obbYaw, packed));
                if (job.InitialHasDamage && scorchF > 0.0f)
                {
                    job.InitialStates!.Add((true, extIdx, DamageStage.Light,
                        StructureDestructionMapping.QuantizeScorch(scorchF), DamagedMeshKind.None, -1));
                }
                pos += chunk;
                remaining -= chunk;
                firstSlice = false;
            }
        }
    }

    private static void AddVertex(Job job, Vector3 position, Vector2 uv, float bodyTop, Color colour,
        float scorch = 0.0f)
    {
        job.Vertices.Add(position);
        job.Uv.Add(uv);
        job.Uv2.Add(new Vector2(bodyTop, scorch));
        job.Colors.Add(colour);
    }

    /// <summary>
    /// Creates the cell node and queues its GPU uploads as small steps (one
    /// MultiMesh or ≤ <see cref="MaxVerticesPerUpload"/> vertices each) so a busy
    /// block never uploads 100k+ vertices in one frame.
    /// </summary>
    private void PrepareCommit(Job job, double centreEast, double centreNorth)
    {
        Request request = job.Decoded.Request;
        PaletteSet palette = PaletteOf(request);
        bool block = request.Kind == Kind.Block;
        if (!_buildNodes.TryGetValue(job.Key, out Node3D? node))
        {
            node = new Node3D
            {
                Name = $"{(block ? "Block" : "Cell")}_{request.X}_{request.Y}",
                Position = new Vector3((float)centreEast, 0.0f, (float)-centreNorth),
            };
            _buildNodes.Add(job.Key, node);
            AddChild(node);
            Globe?.Place(node, centreEast, centreNorth);
        }

        job.Node = node;
        job.CommitSteps = new List<Action>();
        Vector4 fade = CurrentBuildingFade(block);
        // Roads and railways stay visible from 0 m: minor roads (cells) to the L1
        // band, major roads and railways (blocks) to the far band.
        Vector4 networkFade = CurrentNetworkFade(block);
        float size = (float)(block ? _blockSize : _cellSize);
        float agl = TryGetCameraAgl(out float camAgl) && float.IsFinite(camAgl) ? camAgl : _currentAgl;
        float rangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
            block ? EffectiveFarFadeEnd : EffectiveNearFadeEnd, size, agl);
        float networkRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
            block ? EffectiveFarFadeEnd : EffectiveNetworkNearFadeEnd, size, agl);
        float roofBeginHalfDiag = block ? size * 0.75f : 0.0f;
        float fullHalfDiag = size * 0.70710678f;
        VisibilityGroup buildingGroup = block ? VisibilityGroup.BlockBuilding : VisibilityGroup.CellBuilding;
        VisibilityGroup networkGroup = block ? VisibilityGroup.BlockNetwork : VisibilityGroup.CellNetwork;
        job.CommitFade = fade;
        job.CommitRangeEnd = rangeEnd;

        bool startNear = !block && IsCellInNearDetailRange(request.X, request.Y);
        job.StartedNear = startNear;
        for (int roof = 0; roof < StructureCell.RoofCount; roof++)
        {
            int r = roof;
            int count = job.Filled[r];
            if (count == 0)
            {
                continue;
            }

            job.CommitSteps.Add(() =>
            {
                ArrayMesh chosenMesh = startNear && _nearKit.Length > r ? _nearKit[r] : _kit[r];
                Aabb roofAabb = ComputeMultiMeshAabb(job.Buffers[r], count);
                var multiMesh = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    UseColors = true,
                    UseCustomData = true,
                    Mesh = chosenMesh,
                    CustomAabb = roofAabb,
                };
                multiMesh.InstanceCount = count;
                multiMesh.Buffer = job.Buffers[r];
                bool startOpaque = IsNodeStrictlyOpaque(buildingGroup, centreEast, centreNorth, fullHalfDiag, agl);
                var instance = new MultiMeshInstance3D
                {
                    Name = RoofNodeNames[r],
                    Layers = block ? BlockLayer : VisualLayer,
                    Multimesh = multiMesh,
                    CustomAabb = roofAabb,
                    MaterialOverride = startOpaque ? palette.InstancedMaterialOpaque : palette.InstancedMaterial,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                    VisibilityRangeEnd = rangeEnd,
                    VisibilityRangeEndMargin = 200.0f,
                };
                instance.SetInstanceShaderParameter(ParamFade, fade);
                node.AddChild(instance);
                job.TrackedGeometries.Add(new TrackedGeometry(
                    instance, buildingGroup, size, roofBeginHalfDiag,
                    centreEast, centreNorth, fullHalfDiag, palette,
                    OpaqueMaterialKind.Instanced, startOpaque));
                if (job.RoofInstances is not null)
                {
                    job.RoofInstances[r] = instance;
                }
                if (job.CellRoofInstances is not null)
                {
                    job.CellRoofInstances[r] = instance;
                    job.CellRoofAabbs![r] = roofAabb;
                }
                job.Instances += count;
                job.GeometryInstances++;
                job.TrianglesInstanced += (long)count * (startNear && _nearKitTriangles.Length > r ? _nearKitTriangles[r] : _kitTriangles[r]);
                job.Bytes += job.Buffers[r].Length * sizeof(float);
            });
        }

        if (!block)
        {
            QueueFurnitureCommits(job, node, palette, centreEast, centreNorth, size, fullHalfDiag, agl, startNear);
        }

        if (job.InitialOverlays is not null)
        {
            for (int k = 1; k < job.InitialOverlays.Length; k++)
            {
                List<InitialOverlayItem>? items = job.InitialOverlays[k];
                if (items is null || items.Count == 0)
                {
                    continue;
                }

                DamagedMeshKind kind = (DamagedMeshKind)k;
                job.CommitSteps.Add(() =>
                {
                    int cap = NextOverlayCapacity(items.Count);
                    var layer = CreateOverlayLayer(node, kind, cap, palette, fade, rangeEnd, shadows: false);
                    job.TrackedGeometries.Add(new TrackedGeometry(
                        layer.Instance, VisibilityGroup.CellBuilding, size, 0.0f,
                        centreEast, centreNorth, fullHalfDiag, palette,
                        OpaqueMaterialKind.None, isOpaque: false));
                    layer.Count = items.Count;
                    for (int i = 0; i < items.Count; i++)
                    {
                        InitialOverlayItem item = items[i];
                        WriteOverlayBufferSlot(layer.Buffer, i, item.Transform, item.Colour, item.Scorch);
                        layer.Refs[i] = new OverlayBackRef(item.IsExtruded, item.ItemIndex);
                    }
                    layer.MultiMesh.Buffer = layer.Buffer;
                    layer.MultiMesh.VisibleInstanceCount = items.Count;
                    layer.Dirty = false;
                    job.InitialOverlayLayers![(int)kind] = layer;
                    job.Instances += items.Count;
                    job.GeometryInstances++;
                    job.TrianglesInstanced += (long)items.Count * _damagedKitTriangles[(int)kind];
                    job.Bytes += (long)layer.Buffer.Length * sizeof(float);
                });
            }
        }

        GlobeGeodesy.Unit? networkAnchor = Globe?.UnitAt(centreEast, centreNorth);
        if (block)
        {
            job.QuadrantMeshes ??= new List<NetMesh>(12);

            if (job.BlockQuadrants is not null)
            {
                for (int q = 0; q < 4; q++)
                {
                    if (job.BlockQuadrants[q] is not { } qMesh || qMesh.Count < 3)
                    {
                        continue;
                    }

                    job.QuadrantMeshes.Add(qMesh);
                    job.BlockQuadrants[q] = null;
                    float spanX = MathF.Max(0.0f, job.BlockQuadMaxX![q] - job.BlockQuadMinX![q]);
                    float spanZ = MathF.Max(0.0f, job.BlockQuadMaxZ![q] - job.BlockQuadMinZ![q]);
                    float maxSide = MathF.Max(spanX, spanZ);
                    float halfDiag = 0.5f * MathF.Sqrt(spanX * spanX + spanZ * spanZ);
                    double quadCenterEast = centreEast + 0.5 * (job.BlockQuadMinX[q] + job.BlockQuadMaxX[q]);
                    double quadCenterNorth = centreNorth - 0.5 * (job.BlockQuadMinZ[q] + job.BlockQuadMaxZ[q]);
                    float quadRangeBegin = Math.Max(EffectiveNearFadeStart - halfDiag, 0.0f);
                    float quadRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
                        EffectiveFarFadeEnd, maxSide, agl);
                    QueueMeshUploads(job, qMesh.Vertices, qMesh.Uv, qMesh.Uv2, qMesh.Colors,
                        $"Blocks_Q{q}", palette.BakedMaterial, fade, false,
                        quadRangeBegin, quadRangeEnd, false, VisibilityGroup.BlockBuilding,
                        networkAnchor, centreEast, centreNorth, maxSide, halfDiag,
                        quadCenterEast, quadCenterNorth, halfDiag, palette, OpaqueMaterialKind.Block);
                }
            }

            QueueNetworkQuadrants(job, job.RoadQuadrants, job.RoadQuadMinX, job.RoadQuadMaxX,
                job.RoadQuadMinZ, job.RoadQuadMaxZ, "Network_Q", _networkRoadMaterial,
                networkFade, networkAnchor, centreEast, centreNorth, agl, OpaqueMaterialKind.NetworkRoad);
            QueueNetworkQuadrants(job, job.BridgeQuadrants, job.BridgeQuadMinX, job.BridgeQuadMaxX,
                job.BridgeQuadMinZ, job.BridgeQuadMaxZ, "Bridges_Q", _networkMaterial,
                networkFade, networkAnchor, centreEast, centreNorth, agl, OpaqueMaterialKind.NetworkBridge);
        }
        else
        {
            QueueMeshUploads(job, job.Vertices, job.Uv, job.Uv2, job.Colors,
                "Extruded", palette.BakedMaterial, fade, false,
                0.0f, rangeEnd, false, buildingGroup,
                null, centreEast, centreNorth, size, 0.0f,
                centreEast, centreNorth, fullHalfDiag, palette, OpaqueMaterialKind.Baked);
            QueueMeshUploads(job, job.Roads.Vertices, job.Roads.Uv, job.Roads.Uv2, job.Roads.Colors,
                "Network", _networkRoadMaterial, networkFade, false, 0.0f, networkRangeEnd, true, networkGroup,
                networkAnchor, centreEast, centreNorth, size, 0.0f,
                centreEast, centreNorth, fullHalfDiag, opaquePalette: null, OpaqueMaterialKind.NetworkRoad);
            QueueMeshUploads(job, job.Bridges.Vertices, job.Bridges.Uv, job.Bridges.Uv2,
                job.Bridges.Colors, "Bridges", _networkMaterial, networkFade, false, 0.0f, networkRangeEnd,
                true, networkGroup, networkAnchor, centreEast, centreNorth, size, 0.0f,
                centreEast, centreNorth, fullHalfDiag, opaquePalette: null, OpaqueMaterialKind.NetworkBridge);
        }
    }

}
