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
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class StructureStreamer : Node3D
{
    internal void SetGroundMaskCache(TerrainGroundMaskCache? cache)
    {
        _groundMaskCache = cache;
        if (cache is not null && _cellSize > 0.0)
        {
            cache.SetCellSize(_cellSize);
        }
    }

    internal void SetGroundPlanQuality(GraphicsQualityPreset preset) => _groundMaskCache?.Plans.SetQuality(preset);

    internal void CopyRoadsideBlocks(List<RoadsideBlockData> dest)
    {
        dest.Clear();
        foreach (List<RoadsideBlockData> list in _roadsideBlocks.Values)
        {
            for (int i = 0; i < list.Count; i++)
            {
                dest.Add(list[i]);
            }
        }
    }

    internal void CopyRoadsideExclusions(RoadsideExclusionSnapshot dest) =>
        dest.CopyFrom(_cellSize, _roadsideCells, _blockSize, _roadsideBlocks);

    internal bool IsRoadsideBlocked(double east, double north) =>
        IsBlockedInTables(east, north, _cellSize, _roadsideCells, _blockSize, _roadsideBlocks);

    private static bool IsBlockedInTables(
        double east,
        double north,
        double cellSize,
        Dictionary<long, List<RoadsideExclusionIndex>> roadsideCells,
        double blockSize,
        Dictionary<long, List<RoadsideBlockData>> roadsideBlocks)
    {
        const double borderMargin = 24.0;
        if (cellSize > 0.0)
        {
            int cx = (int)Math.Floor(east / cellSize);
            int cy = (int)Math.Floor(north / cellSize);
            double localE = east - cx * cellSize;
            double localN = north - cy * cellSize;
            int minDx = localE < borderMargin ? -1 : 0;
            int maxDx = cellSize - localE < borderMargin ? 1 : 0;
            int minDy = localN < borderMargin ? -1 : 0;
            int maxDy = cellSize - localN < borderMargin ? 1 : 0;
            for (int dy = minDy; dy <= maxDy; dy++)
            {
                for (int dx = minDx; dx <= maxDx; dx++)
                {
                    if (!roadsideCells.TryGetValue(Key(Kind.Cell, cx + dx, cy + dy), out List<RoadsideExclusionIndex>? cells))
                    {
                        continue;
                    }

                    for (int i = 0; i < cells.Count; i++)
                    {
                        if (cells[i].IsBlocked(east, north))
                        {
                            return true;
                        }
                    }
                }
            }
        }

        if (blockSize > 0.0)
        {
            int bx = (int)Math.Floor(east / blockSize);
            int by = (int)Math.Floor(north / blockSize);
            double localE = east - bx * blockSize;
            double localN = north - by * blockSize;
            int minDx = localE < borderMargin ? -1 : 0;
            int maxDx = blockSize - localE < borderMargin ? 1 : 0;
            int minDy = localN < borderMargin ? -1 : 0;
            int maxDy = blockSize - localN < borderMargin ? 1 : 0;
            for (int dy = minDy; dy <= maxDy; dy++)
            {
                for (int dx = minDx; dx <= maxDx; dx++)
                {
                    if (!roadsideBlocks.TryGetValue(Key(Kind.Block, bx + dx, by + dy), out List<RoadsideBlockData>? blocks))
                    {
                        continue;
                    }

                    for (int i = 0; i < blocks.Count; i++)
                    {
                        RoadsideExclusionIndex ex = blocks[i].Exclusion;
                        if (ex.IsUrban(east, north) || ex.IsNearBuilding(east, north) || ex.IsNearBridge(east, north))
                        {
                            return true;
                        }
                    }
                }
            }
        }

        return false;
    }

    internal static byte[]? ReadStructureFileBytes(string path)
    {
        bool isVirtual = path.StartsWith("res://", StringComparison.OrdinalIgnoreCase)
            || path.StartsWith("user://", StringComparison.OrdinalIgnoreCase);
        string global = isVirtual ? ProjectSettings.GlobalizePath(path) : path;
        if (!string.IsNullOrEmpty(global)
            && !global.StartsWith("res://", StringComparison.OrdinalIgnoreCase)
            && !global.StartsWith("user://", StringComparison.OrdinalIgnoreCase)
            && File.Exists(global))
        {
            return File.ReadAllBytes(global);
        }

        if (!isVirtual)
        {
            return null;
        }

        lock (GodotFileReadLock)
        {
            if (!FileAccess.FileExists(path))
            {
                return null;
            }

            byte[] bytes = FileAccess.GetFileAsBytes(path);
            return bytes.Length > 0 ? bytes : null;
        }
    }

    internal StructureObstacleField? TryCreateObstacleField(
        IGroundSurface ground,
        Func<double, double, bool>? excluded,
        IStructureBuildingFilter? buildingFilter = null,
        IBuildingDamageReader? damageReader = null,
        int maxLoadedCells = StructureObstacleField.DefaultMaxCells)
    {
        if (!_enabled || _preloadedObstacleRegions is null)
        {
            return null;
        }

        List<StructureObstacleField.PreloadedRegion> regions = _preloadedObstacleRegions;
        _preloadedObstacleRegions = null;
        return StructureObstacleField.FromPreloaded(
            regions, _cellCatalog, ground, excluded, buildingFilter, damageReader, maxLoadedCells,
            ReadStructureFileBytes);
    }

    internal static StructureObstacleField? DiscoverObstacleField(
        IGroundSurface ground,
        Func<double, double, bool>? excluded,
        StructureWorldBounds? bounds,
        out LandmarkPrecincts precincts,
        IBuildingDamageReader? damageReader = null,
        int maxLoadedCells = StructureObstacleField.DefaultMaxCells)
    {
        List<Bundle> bundles = DiscoverBundles(bounds);
        if (bundles.Count == 0)
        {
            precincts = new LandmarkPrecincts();
            return null;
        }

        List<Bundle> ordered = OrderBundles(bundles);
        _orderedDirectoriesHandoff = ordered.ConvertAll(bundle => bundle.Directory);
        precincts = LoadObstaclePrecincts(bounds);

        var cellBuilder = new CompactStructureCatalog.Builder(isBlock: false);
        var regions = new List<StructureObstacleField.PreloadedRegion>(ordered.Count);
        for (int regionIndex = 0; regionIndex < ordered.Count; regionIndex++)
        {
            Bundle bundle = ordered[regionIndex];
            regions.Add(new StructureObstacleField.PreloadedRegion
            {
                Id = bundle.Id,
                Directory = bundle.Directory,
                CellSizeMeters = bundle.Manifest.CellSizeMeters,
                Registry = bundle.Manifest.Registry,
                Era = bundle.Manifest.Era,
                Year = bundle.Manifest.Year,
                Sources = bundle.Manifest.Sources,
            });
            foreach (Entry entry in bundle.Manifest.Cells)
            {
                cellBuilder.Add(
                    StructureObstacleField.MakeKey(entry.X, entry.Y),
                    entry.X,
                    entry.Y,
                    (ushort)regionIndex,
                    entry.File);
            }

            bundle.Manifest.Cells.Clear();
            bundle.Manifest.Cells.TrimExcess();
            bundle.Manifest.Blocks.Clear();
            bundle.Manifest.Blocks.TrimExcess();
        }

        return StructureObstacleField.FromPreloaded(
            regions,
            cellBuilder.Build(),
            ground,
            excluded,
            precincts.Count == 0 ? null : precincts,
            damageReader,
            maxLoadedCells,
            ReadStructureFileBytes);
    }

    private static List<Bundle> DiscoverBundles(
        StructureWorldBounds? bounds = null,
        HashSet<string>? allowedIds = null,
        HashSet<string>? excludedIds = null)
    {
        var bundles = new List<Bundle>();
        string[] directories;
        try
        {
            directories = DirAccess.GetDirectoriesAt("res://assets/terrain");
        }
        catch (Exception error)
        {
            GD.PushError($"Structures: cannot list terrain bundles: {error.Message}");
            return bundles;
        }

        Array.Sort(directories, StringComparer.Ordinal);
        var osCandidates = new List<(string Id, string Directory, string ManifestPath, string GlobalPath)>();
        var godotCandidates = new List<(string Id, string Directory, string ManifestPath)>();

        foreach (string id in directories)
        {
            if (allowedIds is not null && !allowedIds.Contains(id))
            {
                continue;
            }

            if (excludedIds is not null && excludedIds.Contains(id))
            {
                continue;
            }
            string directory = $"res://assets/terrain/{id}/structures";
            string manifestPath = $"{directory}/manifest.json";
            if (!FileAccess.FileExists(manifestPath))
            {
                continue;
            }

            string globalPath = ProjectSettings.GlobalizePath(manifestPath);
            if (File.Exists(globalPath))
            {
                if (bounds.HasValue
                    && StructureObstacleField.TryReadManifestBounds(globalPath, out StructureWorldBounds regionBounds)
                    && !bounds.Value.Intersects(regionBounds))
                {
                    continue;
                }

                osCandidates.Add((id, directory, manifestPath, globalPath));
            }
            else
            {
                if (bounds.HasValue)
                {
                    using FileAccess? fa = FileAccess.Open(manifestPath, FileAccess.ModeFlags.Read);
                    if (fa is not null)
                    {
                        byte[] prefix = fa.GetBuffer(16 * 1024);
                        if (StructureObstacleField.TryReadManifestBounds(prefix, out StructureWorldBounds regionBounds)
                            && !bounds.Value.Intersects(regionBounds))
                        {
                            continue;
                        }
                    }
                }

                godotCandidates.Add((id, directory, manifestPath));
            }
        }

        if (osCandidates.Count > 0)
        {
            var parsed = new Bundle?[osCandidates.Count];
            var errors = new string?[osCandidates.Count];
            System.Threading.Tasks.Parallel.For(0, osCandidates.Count, i =>
            {
                (string id, string directory, string manifestPath, string globalPath) = osCandidates[i];
                Manifest? manifest;
                try
                {
                    manifest = JsonSerializer.Deserialize<Manifest>(
                        File.ReadAllText(globalPath), Options);
                }
                catch (JsonException error)
                {
                    errors[i] = $"Structures manifest unreadable: {manifestPath}: {error.Message}";
                    return;
                }
                catch (IOException error)
                {
                    errors[i] = $"Structures manifest unreadable: {manifestPath}: {error.Message}";
                    return;
                }

                if (manifest is null || manifest.Version != StructureCell.FormatVersion
                    || manifest.CellSizeMeters <= 0.0)
                {
                    errors[i] = $"Structures manifest invalid or wrong version: {manifestPath}";
                    return;
                }

                parsed[i] = new Bundle(id, directory, manifest);
            });

            for (int i = 0; i < parsed.Length; i++)
            {
                if (errors[i] is { } err)
                {
                    GD.PushError(err);
                }
                else if (parsed[i] is { } bundle)
                {
                    bundles.Add(bundle);
                }
            }
        }

        if (godotCandidates.Count > 0)
        {
            var rawJson = new string[godotCandidates.Count];
            for (int i = 0; i < godotCandidates.Count; i++)
            {
                if ((i & 15) == 0)
                {
                    LoadingScreen.Step(LocalizationService.Tr("loading.step.structures_region", godotCandidates[i].Id));
                }

                rawJson[i] = FileAccess.GetFileAsString(godotCandidates[i].ManifestPath);
            }

            var parsed = new Bundle?[godotCandidates.Count];
            var errors = new string?[godotCandidates.Count];
            System.Threading.Tasks.Parallel.For(0, godotCandidates.Count, i =>
            {
                (string id, string directory, string manifestPath) = godotCandidates[i];
                Manifest? manifest;
                try
                {
                    manifest = JsonSerializer.Deserialize<Manifest>(rawJson[i], Options);
                }
                catch (JsonException error)
                {
                    errors[i] = $"Structures manifest unreadable: {manifestPath}: {error.Message}";
                    return;
                }

                if (manifest is null || manifest.Version != StructureCell.FormatVersion
                    || manifest.CellSizeMeters <= 0.0)
                {
                    errors[i] = $"Structures manifest invalid or wrong version: {manifestPath}";
                    return;
                }

                parsed[i] = new Bundle(id, directory, manifest);
            });

            for (int i = 0; i < parsed.Length; i++)
            {
                if (errors[i] is { } err)
                {
                    GD.PushError(err);
                }
                else if (parsed[i] is { } bundle)
                {
                    bundles.Add(bundle);
                }
            }
        }

        return bundles;
    }

    /// <summary>
    /// Orders region bundles by the registry lists in their manifests: every entry
    /// precedes the regions after it, and ids break ties (spec 0010 P7).
    /// </summary>
    private static List<Bundle> OrderBundles(List<Bundle> bundles)
    {
        var byId = new Dictionary<string, Bundle>(StringComparer.Ordinal);
        foreach (Bundle bundle in bundles)
        {
            byId[bundle.Id] = bundle;
        }

        var predecessors = new Dictionary<string, HashSet<string>>(StringComparer.Ordinal);
        foreach (Bundle bundle in bundles)
        {
            predecessors[bundle.Id] = new HashSet<string>(StringComparer.Ordinal);
        }

        foreach (Bundle bundle in bundles)
        {
            List<string> registry = bundle.Manifest.Registry;
            for (int i = 0; i < registry.Count; i++)
            {
                if (!byId.ContainsKey(registry[i]))
                {
                    continue;
                }

                for (int j = i + 1; j < registry.Count; j++)
                {
                    if (byId.ContainsKey(registry[j]))
                    {
                        predecessors[registry[j]].Add(registry[i]);
                    }
                }
            }
        }

        var ready = new SortedSet<string>(StringComparer.Ordinal);
        foreach (Bundle bundle in bundles)
        {
            if (predecessors[bundle.Id].Count == 0)
            {
                ready.Add(bundle.Id);
            }
        }

        var ordered = new List<Bundle>(bundles.Count);
        var done = new HashSet<string>(StringComparer.Ordinal);
        while (done.Count < bundles.Count)
        {
            if (ready.Count == 0)
            {
                GD.PushWarning("Structures: region registry order is cyclic; using id order");
                var remaining = new SortedSet<string>(StringComparer.Ordinal);
                foreach (Bundle bundle in bundles)
                {
                    if (!done.Contains(bundle.Id))
                    {
                        remaining.Add(bundle.Id);
                    }
                }

                foreach (string id in remaining)
                {
                    done.Add(id);
                    ordered.Add(byId[id]);
                }

                break;
            }

            string next = ready.Min!;
            ready.Remove(next);
            done.Add(next);
            ordered.Add(byId[next]);
            foreach (Bundle bundle in bundles)
            {
                if (!done.Contains(bundle.Id) && predecessors[bundle.Id].Remove(next)
                    && predecessors[bundle.Id].Count == 0)
                {
                    ready.Add(bundle.Id);
                }
            }
        }

        return ordered;
    }

    private static void WarnConflictingSharedKey(
        Region[] regions,
        ReadOnlySpan<CompactStructureCatalog.EntryRef> entries,
        string kind)
    {
        if (entries.Length < 2)
        {
            return;
        }

        // Shared keys are expected and legal between extract-outline regions.
        // A bounds-owned region sharing a key means two whole-cell writers may
        // disagree, which is the one case worth a warning (spec 0010 P7).
        for (int i = 0; i < entries.Length; i++)
        {
            ref readonly CompactStructureCatalog.EntryRef entry = ref entries[i];
            Region region = regions[entry.RegionIndex];
            if (region.Manifest.Ownership != "extracts")
            {
                GD.PushWarning($"Structures: region {region.Id} uses bounds "
                               + $"ownership but shares {kind} ({entry.X}, {entry.Y}) "
                               + $"with {entries.Length - 1} other bundle(s); contents "
                               + "may overlap");
                return;
            }
        }
    }

    /// <summary>
    /// Runs the hot streaming paths once on throwaway data so the first cell that
    /// enters the ring never pays for JIT mid-stream (spec 0009 step 16c). The
    /// synthetic record and lines sit beside the airfield, outside its clear zone,
    /// and nothing they produce is kept.
    /// </summary>
    private void WarmUp()
    {
        // Pre-warm main-thread extruded roof scratch buffers before CompactHeapForFlight()
        // so the first async-streamed cell never allocates them in flight (--only alloc).
        _ = GetExtrudedRoofScratch();
        _ = GetExtrudedRoofWorkspace();

        const double east = 1500.0, north = 5900.0;
        _map.HeightAt(east, north);
        _map.HeightAt(east + 4.0, north - 3.0);

        var job = new Job
        {
            Decoded = new Decoded { Request = new Request(Kind.Cell, 0, 0, "") },
            Key = 0,
            Buffers = new float[StructureCell.RoofCount][],
            Filled = new int[StructureCell.RoofCount],
        };
        for (int roof = 0; roof < StructureCell.RoofCount; roof++)
        {
            job.Buffers[roof] = new float[FloatsPerInstance];
        }

        var record = new StructureCell.Record
        {
            Id = 1,
            East = (float)east,
            North = (float)north,
            Yaw = 0.3f,
            Length = 9.0f,
            Width = 7.0f,
            Eave = 6.0f,
            Roof = StructureCell.Roof.Gable,
            Pitch = 45,
            Archetype = 0,
            Variant = 0,
        };
        AddInstance(job, 0, record, 0.0, 0.0, 0.0, 0.0);

        var roads = new NetMesh();
        var bridges = new NetMesh();
        var frame = new StructureNetwork.Frame(0.0, 0.0, 0.0, 0.0);
        var road = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Tertiary,
            Width = 6.0f,
            Points = new[] { (float)east, (float)north, (float)east + 80.0f, (float)north },
        };
        StructureNetwork.AddLine(roads, bridges, road, frame, _map);
        var bridge = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Secondary,
            Flags = StructureCell.LineBridge,
            Bridge = StructureCell.Bridge.StoneArch,
            Width = 8.0f,
            Points = new[]
            {
                (float)east, (float)north, (float)east + 60.0f, (float)north + 10.0f,
            },
        };
        StructureNetwork.AddLine(roads, bridges, bridge, frame, _map);
        var warmData = new StructureCell.Data
        {
            Lines = new[]
            {
                road,
                new StructureCell.Line
                {
                    Kind = StructureCell.LineKind.Primary,
                    Width = 7.5f,
                    Points = new[] { (float)east + 40.0f, (float)north - 30.0f, (float)east + 40.0f, (float)north + 30.0f },
                },
                new StructureCell.Line
                {
                    Kind = StructureCell.LineKind.Rail,
                    Width = 3.8f,
                    Points = new[] { (float)east + 20.0f, (float)north - 30.0f, (float)east + 20.0f, (float)north + 30.0f },
                },
            },
        };
        var warmPlan = NetworkPolishPlanner.Plan(warmData);
        if (warmPlan.JunctionCaps.Count > 0)
            StructureNetwork.AddJunctionCap(roads, warmPlan.JunctionCaps[0], frame, _map);
        if (warmPlan.LevelCrossings.Count > 0)
            StructureNetwork.AddLevelCrossing(roads, warmPlan.LevelCrossings[0], frame, _map);
        if (warmPlan.Embankments.Count > 0)
            StructureNetwork.AddRailEmbankment(roads, warmPlan.Embankments[0], warmPlan.EmbankmentNodes, frame, _map);
        WarmLandmarks();

        // Warm damage index/mapping JIT paths at load time so first-bomb frames never spike.
        var warmRecords = new[]
        {
            new ResidentRecordRef(8UL, 0, 0, 0, 0),
            new ResidentRecordRef(16UL, 1, 0, 1, 0),
        };
        var warmIndex = new StructureCellDamageIndex(warmRecords, Array.Empty<ResidentExtrudedSlice>());
        warmIndex.FindRecordRange(8UL, out _, out _);
        warmIndex.GetSubSectorRange(0, out _, out _);
        _ = StructureDestructionMapping.ScorchFactor(new BuildingDamageFlags(DamageStage.Light));
        _ = StructureDestructionMapping.SelectDamagedMeshKind(DamageStage.Gutted, 8UL);
    }

    /// <summary>
    /// Compiles every landmark recipe before the first one streams in. The works
    /// recipe in particular is a few thousand triangles and several helpers; a
    /// cold JIT on first approach would otherwise show up as a streaming spike
    /// (spec 0009 step 13c review).
    /// </summary>
    private static void WarmLandmarks()
    {
        var ring = new[]
        {
            new Vector2(-20.0f, -15.0f), new Vector2(20.0f, -15.0f),
            new Vector2(20.0f, 15.0f), new Vector2(-20.0f, 15.0f),
        };
        Color palette = new(3.0f / 15.0f, 5.0f / 15.0f, 4.0f / 15.0f, 0.5f);
        var parameters = new LandmarkKit.Params { Chimneys = 2, Key = 1UL };
        var parts = new Dictionary<string, int>();
        var road = new NetMesh(64);
        LandmarkKit.GroundHeight flat = (_, _) => 0.0f;
        string[] kinds =
        {
            "castle", "chateau", "church", "abbey", "cathedral", "lighthouse",
            "works", "bridge_bascule", "dam", "tower",
        };
        foreach (string kind in kinds)
        {
            string style = kind switch
            {
                "works" => "steelworks",
                "abbey" => "romanesque",
                "cathedral" => "gothic",
                "dam" => "arch",
                _ => "",
            };
            LandmarkKit.Build(kind, ring, 20.0f, style, parameters, palette,
                coarse: false, flat, parts, road);
            LandmarkKit.Build(kind, ring, 20.0f, style, parameters, palette,
                coarse: true, flat, parts, road);
        }
    }

    // ------------------------------------------------------------------ loading

    private void Collect(Kind kind, CompactStructureCatalog catalog, double size,
        double radius, List<(double, Request, long)> wanted)
    {
        bool isBlock = kind == Kind.Block;
        int x0 = (int)Math.Floor((_focusEast - radius) / size);
        int x1 = (int)Math.Floor((_focusEast + radius) / size);
        int y0 = (int)Math.Floor((_focusNorth - radius) / size);
        int y1 = (int)Math.Floor((_focusNorth + radius) / size);
        for (int y = y0; y <= y1; y++)
        {
            for (int x = x0; x <= x1; x++)
            {
                long key = Key(kind, x, y);
                long catalogKey = isBlock ? key : StructureObstacleField.MakeKey(x, y);
                if (!catalog.TryGetEntries(catalogKey, out ReadOnlySpan<CompactStructureCatalog.EntryRef> entries)
                    || _resident.ContainsKey(key) || _requested.ContainsKey(key)
                    || JobPending(key))
                {
                    continue;
                }

                double distance = RectDistance(x, y, size);
                if (distance > radius)
                {
                    continue;
                }

                // A border cell has one entry per owning region; load them all
                // (each with its own palette). Interior cells still cost one.
                for (int i = 0; i < entries.Length; i++)
                {
                    ref readonly CompactStructureCatalog.EntryRef entry = ref entries[i];
                    Region region = _regions[entry.RegionIndex];
                    string relPath = catalog.ResolveRelativePath(in entry, isBlock);
                    wanted.Add((distance, new Request(kind, x, y,
                        $"{region.Directory}/{relPath}", region.Palette), key));
                }
            }
        }
    }

    private bool JobPending(long key)
    {
        foreach (Job job in _jobs)
        {
            if (job.Key == key)
            {
                return true;
            }
        }

        return false;
    }

    // Every mesh and multimesh below a cell or block node was made for that node.
    private static void ReleaseResidentGeometry(Resident resident)
    {
        foreach (TrackedGeometry geometry in resident.TrackedGeometries)
        {
            MeshRelease.ReleaseOwnedGeometry(geometry.Instance);
        }

        if (resident.FurnitureBatches is not { } furniture)
        {
            return;
        }

        for (int b = 0; b < furniture.Count; b++)
        {
            MultiMeshInstance3D?[] instances = furniture[b].Instances;
            for (int k = 0; k < instances.Length; k++)
            {
                if (instances[k] is { } instance)
                {
                    MeshRelease.ReleaseOwnedGeometry(instance);
                    instances[k] = null;
                }
            }
        }
    }

    private void UnloadOutside()
    {
        _dropScratch.Clear();
        foreach ((long key, Resident resident) in _resident)
        {
            double radius = resident.Kind == Kind.Cell ? EffectiveCellLoadRadius : EffectiveBlockLoadRadius;
            double size = resident.Kind == Kind.Cell ? _cellSize : _blockSize;
            (int x, int y) = Unkey(key);
            if (RectDistance(x, y, size) > radius + UnloadHysteresis
                && !JobPending(key))
            {
                _dropScratch.Add(key);
            }
        }

        foreach (long key in _dropScratch)
        {
            Resident resident = _resident[key];
            ReleaseResidentGeometry(resident);
            resident.TrackedGeometries.Clear();
            if (resident.Batches is not null)
            {
                for (int i = 0; i < resident.Batches.Count; i++)
                {
                    CellGeometryBatch batch = resident.Batches[i];
                    if (batch.ExtrudedUv is not null)
                    {
                        ReturnVec2(batch.ExtrudedUv);
                        batch.ExtrudedUv = null;
                    }
                    if (batch.ExtrudedUv2 is not null)
                    {
                        ReturnVec2(batch.ExtrudedUv2);
                        batch.ExtrudedUv2 = null;
                    }
                    if (batch.ExtrudedColors is not null)
                    {
                        ReturnColor(batch.ExtrudedColors);
                        batch.ExtrudedColors = null;
                    }
                }
                resident.Batches.Clear();
                resident.Batches = null;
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
                _groundMaskCache?.EvictCellMask((int)Math.Floor(resident.Centre.X / _cellSize),
                    (int)Math.Floor(resident.Centre.Y / _cellSize));
                if (_roadsideCells.Remove(key) && DistanceToFocus(resident.Centre) <= 8_000.0)
                {
                    RoadsideRevision++;
                }
            }
            else
            {
                ResidentBlocks--;
                if (_roadsideBlocks.Remove(key) && DistanceToFocus(resident.Centre) <= 13_000.0)
                {
                    RoadsideRevision++;
                }
            }

            ResidentInstances -= resident.Instances;
            ResidentGeometryInstances -= resident.GeometryInstances;
            ResidentTrianglesInstanced -= resident.TrianglesInstanced;
            ResidentTrianglesBaked -= resident.TrianglesBaked;
            ResidentTrianglesNetwork -= resident.TrianglesNetwork;
        }

        // Pending work for cells that left the ring is discarded when it surfaces.
        _staleRequestsScratch.Clear();
        foreach ((long key, _) in _requested)
        {
            (int x, int y) = Unkey(key);
            bool isCell = (key & 1) == 0;
            double radius = isCell ? EffectiveCellLoadRadius : EffectiveBlockLoadRadius;
            if (RectDistance(x, y, isCell ? _cellSize : _blockSize) > radius + UnloadHysteresis)
            {
                _staleRequestsScratch.Add(key);
            }
        }

        foreach (long key in _staleRequestsScratch)
        {
            _requested.Remove(key);
        }
    }

    private double RectDistance(int x, int y, double size)
    {
        double minE = x * size, minN = y * size;
        double dx = Math.Max(Math.Max(minE - _focusEast, 0.0), _focusEast - (minE + size));
        double dy = Math.Max(Math.Max(minN - _focusNorth, 0.0), _focusNorth - (minN + size));
        return Math.Sqrt(dx * dx + dy * dy);
    }

    // Key layout: bit 0 = kind, bits 1..32 = y, bits 33..62 = x (both offset so
    // they stay positive for any theatre-sized index).
    private const long KeyOffset = 0x10000000;

    private static long Key(Kind kind, int x, int y) =>
        ((x + KeyOffset) << 33) | ((y + KeyOffset) << 1) | (long)kind;

    private static (int X, int Y) Unkey(long key) =>
        ((int)((key >> 33) - KeyOffset), (int)(((key >> 1) & 0xFFFFFFFFL) - KeyOffset));

    private static double Elapsed(long start) =>
        (Stopwatch.GetTimestamp() - start) * 1000.0 / Stopwatch.Frequency;
}
