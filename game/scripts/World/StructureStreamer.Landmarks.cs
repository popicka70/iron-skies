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
    // --------------------------------------------------------------- landmarks

    /// <summary>
    /// Reads one region's landmark list (spec 0009 steps 13a/13b, union in spec
    /// 0010 P7). The file is written by build_structures.py next to manifest.json;
    /// a region without landmarks simply has no file.
    /// </summary>
    private static void LoadLandmarks(string directory, LandmarkPrecinctData? precinctData,
        HashSet<ulong> landmarkKeys, LandmarkPrecincts precincts,
        List<Landmark>? landmarks = null, PaletteSet? palette = null,
        Dictionary<string, bool>? existsCache = null)
    {
        string path = $"{directory}/landmarks.json";
        if (!FileAccess.FileExists(path))
        {
            return;
        }

        LandmarkFile? file;
        try
        {
            file = JsonSerializer.Deserialize<LandmarkFile>(
                FileAccess.GetFileAsString(path), Options);
        }
        catch (JsonException error)
        {
            GD.PushError($"Structures: landmark file unreadable: {error.Message}");
            return;
        }

        if (file is null)
        {
            return;
        }

        foreach (LandmarkEntry entry in file.Landmarks)
        {
            if (entry.Ring.Length < 3 || entry.Centre.Length < 2)
            {
                GD.PushWarning($"Structures: landmark {entry.Id} has no usable footprint");
                continue;
            }

            if (!landmarkKeys.Add(entry.Key))
            {
                GD.PushWarning($"Structures: landmark {entry.Id} is also in an earlier "
                               + "region; keeping the earlier one");
                continue;
            }

            var ring = new Vector2[entry.Ring.Length];
            bool valid = true;
            for (int i = 0; i < ring.Length; i++)
            {
                if (entry.Ring[i].Length < 2)
                {
                    valid = false;
                    break;
                }

                ring[i] = new Vector2(entry.Ring[i][0] - entry.Centre[0],
                    entry.Ring[i][1] - entry.Centre[1]);
            }

            if (!valid)
            {
                landmarkKeys.Remove(entry.Key);
                GD.PushWarning($"Structures: landmark {entry.Id} has a malformed ring");
                continue;
            }

            if (entry.Model is { } model && precinctData is not null && ValidModelPlacement(model)
                && precinctData.Polygons.TryGetValue(model.Id, out Vector2[]? polygon) && polygon is not null
                && LandmarkResourceExists($"res://assets/landmarks/{model.Id}.glb", existsCache))
            {
                double angle = (90.0 - model.Heading) * DeterministicMath.DegToRad;
                double c = DeterministicMath.Cos(angle), s = DeterministicMath.Sin(angle);
                double e = (double)entry.Centre[0] + model.Offset[0];
                double n = (double)entry.Centre[1] + model.Offset[1];
                var precinct = new (double E, double N)[polygon.Length];
                for (int i = 0; i < precinct.Length; i++)
                {
                    double x = polygon[i].X * model.Size[0];
                    double y = polygon[i].Y * model.Size[1];
                    precinct[i] = (e + x * c - y * s, n + x * s + y * c);
                }
                if (!precincts.Add(precinct))
                    GD.PushWarning($"Structures: landmark {entry.Id} has an invalid precinct");
            }
            else if (string.Equals(entry.Kind, "works", StringComparison.OrdinalIgnoreCase) && entry.Ring.Length >= 3)
            {
                // Suppress overlapping modern OSM generic buildings, trees, and grass inside industrial works
                // footprints at runtime without requiring offline ISST v2 cell rebuilds (Spec 0212).
                var precinct = new (double E, double N)[entry.Ring.Length];
                for (int i = 0; i < precinct.Length; i++)
                {
                    precinct[i] = (entry.Ring[i][0], entry.Ring[i][1]);
                }
                precincts.Add(precinct);
            }

            if (landmarks is null || palette is null)
                continue;

            landmarks.Add(new Landmark
            {
                Key = entry.Key,
                Id = entry.Id,
                Kind = entry.Kind,
                Model = entry.Model,
                GroundFit = entry.GroundFit ?? "",
                Style = entry.Style,
                Height = entry.HeightMeters,
                WestTowersMeters = entry.WestTowersMeters,
                CrossingMeters = entry.CrossingMeters,
                CrossingSpire = entry.CrossingSpire ?? true,
                WestSpire = entry.WestSpire ?? true,
                WestTowerSide = entry.WestTowerSide ?? "both",
                CrossingDome = entry.CrossingDome ?? false,
                KeepMeters = entry.KeepMeters,
                ChimneyMeters = entry.ChimneyMeters,
                WidthMeters = entry.WidthMeters,
                ShaftMeters = entry.ShaftMeters,
                Top = entry.Top ?? "spire",
                UpstreamDegrees = entry.Params?.UpstreamDeg,
                Spans = entry.Params?.Spans ?? 1,
                Towers = entry.Params?.Towers ?? 0,
                TowerMeters = entry.TowersMeters,
                RoofMeters = entry.Params?.RoofMeters,
                Bays = entry.Params?.Bays ?? 0,
                WaterDegrees = entry.Params?.WaterDeg,
                Centre = new Vector2(entry.Centre[0], entry.Centre[1]),
                Ring = ring,
                Chimneys = entry.Params?.Chimneys ?? 2,
                Palette = palette,
            });
        }

        if (landmarks is not null)
            GD.Print($"Structures: {file.Landmarks.Count} landmark(s) from {directory}");
    }

    internal static LandmarkPrecincts LoadObstaclePrecincts(StructureWorldBounds? bounds = null)
    {
        var precincts = new LandmarkPrecincts();
        LandmarkPrecinctData? data = LandmarkPrecinctData.Load();
        if (data is null || data.Polygons.Count == 0)
            return precincts;

        var keys = new HashSet<ulong>();
        var existsCache = new Dictionary<string, bool>(StringComparer.Ordinal);
        List<string> directories = _orderedDirectoriesHandoff
            ?? OrderBundles(DiscoverBundles(bounds)).ConvertAll(bundle => bundle.Directory);
        _orderedDirectoriesHandoff = null;
        foreach (string directory in directories)
            LoadLandmarks(directory, data, keys, precincts, existsCache: existsCache);
        return precincts;
    }

    // One-shot: set by Build, consumed by the next LoadObstaclePrecincts (same load).
    private static List<string>? _orderedDirectoriesHandoff;

    private static bool LandmarkResourceExists(string path, Dictionary<string, bool>? cache)
    {
        if (cache is not null && cache.TryGetValue(path, out bool exists))
        {
            return exists;
        }

        exists = ResourceLoader.Exists(path, "PackedScene");
        if (cache is not null)
        {
            cache[path] = exists;
        }

        return exists;
    }

    private bool LandmarkResourceExists(string path) =>
        LandmarkResourceExists(path, _landmarkExistsCache);

    private bool TryResolveAuthoredGlbTarget(
        Landmark landmark,
        out LandmarkVisualMode visualMode,
        out string? glbPath,
        out bool invalidOrMissingModel)
    {
        invalidOrMissingModel = false;
        DamageStage effectiveStage = DamageStage.Intact;
        if (_destructionState is not null)
        {
            if (DestructionConfig.IsBridgeOrDamKind(landmark.Kind))
            {
                if (_destructionState.TryGetSegmentedState(landmark.Key, out SegmentedStructureSnapshot seg))
                {
                    effectiveStage = seg.HasAnyCollapsedSection ? DamageStage.Gutted
                        : (seg.StageBits != 0 || seg.PierCollapsedMask != 0) ? DamageStage.Light : DamageStage.Intact;
                }
            }
            else
            {
                effectiveStage = _destructionState.GetLandmarkFlags(landmark.Key).Stage;
            }
        }

        bool hasRuinGlb = landmark.Model is { } m
            && LandmarkResourceExists($"res://assets/landmarks/{m.Id}_ruin.glb");
        visualMode = LandmarkDamageSelector.SelectVisualMode(
            landmark.Kind, landmark.Model is not null, hasRuinGlb, effectiveStage);

        if (landmark.Model is not { } model
            || (visualMode is not (LandmarkVisualMode.AuthoredIntact
                or LandmarkVisualMode.AuthoredScorched
                or LandmarkVisualMode.AuthoredRuinGlb)))
        {
            glbPath = null;
            return false;
        }

        if (!ValidModelPlacement(model))
        {
            invalidOrMissingModel = true;
            glbPath = null;
            return false;
        }

        string candidate = visualMode == LandmarkVisualMode.AuthoredRuinGlb
            ? $"res://assets/landmarks/{model.Id}_ruin.glb"
            : $"res://assets/landmarks/{model.Id}.glb";
        if (!LandmarkResourceExists(candidate))
        {
            invalidOrMissingModel = true;
            glbPath = candidate;
            return false;
        }

        glbPath = candidate;
        return true;
    }

    private void ClearLandmarkAsyncState(Landmark landmark)
    {
        if (landmark.LoadInProgress)
        {
            _loadingLandmarks.Remove(landmark);
        }

        if (landmark.LoadReady)
        {
            _readyLandmarks.Remove(landmark);
        }

        landmark.LoadInProgress = false;
        landmark.LoadReady = false;
        landmark.LoadedScene = null;
        landmark.RequestedPath = null;
    }

    private void QueueOrPrefetchLandmark(Landmark landmark, double distance)
    {
        if (landmark.Built)
        {
            return;
        }

        if (TryResolveAuthoredGlbTarget(landmark, out LandmarkVisualMode visualMode, out string? glbPath, out bool invalidOrMissingModel)
            && glbPath is not null
            && !_failedModelPaths.Contains(glbPath))
        {
            if (landmark.LoadInProgress)
            {
                if (string.Equals(landmark.RequestedPath, glbPath, StringComparison.Ordinal))
                {
                    return;
                }

                ClearLandmarkAsyncState(landmark);
            }
            else if (landmark.LoadReady)
            {
                if (string.Equals(landmark.RequestedPath, glbPath, StringComparison.Ordinal)
                    && landmark.LoadedScene is not null)
                {
                    return;
                }

                ClearLandmarkAsyncState(landmark);
            }

            landmark.Queued = false;
            RequestLandmarkGlbAsync(landmark, glbPath, visualMode);
            return;
        }

        if (invalidOrMissingModel)
        {
            if (glbPath is null)
            {
                if (_warnedInvalidPlacementLandmarks.Add(landmark.Id))
                {
                    GD.PushWarning($"Structures: landmark {landmark.Id} has invalid model placement; using recipe");
                }
            }
            else if (_failedModelPaths.Add(glbPath))
            {
                GD.PushWarning($"Structures: landmark {landmark.Id} model {glbPath} missing or invalid; using recipe");
            }
        }

        ClearLandmarkAsyncState(landmark);
        if (distance <= landmark.BuildRadius && !landmark.Queued)
        {
            landmark.Queued = true;
            _pendingLandmarks.Enqueue(landmark);
        }
    }

    private void EnsureLandmarkTerrainWarmup(Landmark landmark)
    {
        if (Volatile.Read(ref landmark.TerrainWarmed) || landmark.TerrainWarmQueued)
        {
            return;
        }

        if (_worker is null || !_worker.IsAlive || _requests.IsAddingCompleted)
        {
            Volatile.Write(ref landmark.TerrainWarmed, true);
            return;
        }

        landmark.TerrainWarmQueued = true;
        _requests.Add(new Request(Kind.Cell, 0, 0, "", WarmLandmark: landmark));
    }

    private bool IsLandmarkTerrainReady(Landmark landmark) =>
        Volatile.Read(ref landmark.TerrainWarmed) || _worker is null || !_worker.IsAlive;

    private void WarmLandmarkTerrain(Landmark landmark)
    {
        try
        {
            if (landmark.Model is { } model && ValidModelPlacement(model))
            {
                _map.HeightAt(
                    landmark.Centre.X + model.Offset[0],
                    landmark.Centre.Y + model.Offset[1]);
            }
            else
            {
                _map.HeightAt(landmark.Centre.X, landmark.Centre.Y);
            }

            if (landmark.GroundFit == "max_skirt" || landmark.Model is null)
            {
                for (int i = 0; i < landmark.Ring.Length; i++)
                {
                    Vector2 point = landmark.Ring[i];
                    _map.HeightAt(landmark.Centre.X + point.X, landmark.Centre.Y + point.Y);
                }
            }
        }
        finally
        {
            Volatile.Write(ref landmark.TerrainWarmed, true);
        }
    }

    private void RequestLandmarkGlbAsync(Landmark landmark, string path, LandmarkVisualMode visualMode)
    {
        EnsureLandmarkTerrainWarmup(landmark);

        for (int i = 0; i < _readyLandmarks.Count; i++)
        {
            Landmark ready = _readyLandmarks[i];
            if (string.Equals(ready.RequestedPath, path, StringComparison.Ordinal)
                && ready.LoadedScene is { } alreadyReady)
            {
                landmark.RequestedPath = path;
                landmark.RequestedVisualMode = visualMode;
                landmark.LoadedScene = alreadyReady;
                if (IsLandmarkTerrainReady(landmark))
                {
                    landmark.LoadReady = true;
                    _readyLandmarks.Add(landmark);
                }
                else
                {
                    landmark.LoadInProgress = true;
                    _loadingLandmarks.Add(landmark);
                }
                return;
            }
        }

        for (int i = 0; i < _loadingLandmarks.Count; i++)
        {
            Landmark loading = _loadingLandmarks[i];
            if (string.Equals(loading.RequestedPath, path, StringComparison.Ordinal))
            {
                landmark.RequestedPath = path;
                landmark.RequestedVisualMode = visualMode;
                landmark.LoadedScene = loading.LoadedScene;
                if (landmark.LoadedScene is not null && IsLandmarkTerrainReady(landmark))
                {
                    landmark.LoadReady = true;
                    _readyLandmarks.Add(landmark);
                }
                else
                {
                    landmark.LoadInProgress = true;
                    _loadingLandmarks.Add(landmark);
                }
                return;
            }
        }

        ResourceLoader.ThreadLoadStatus status = ResourceLoader.LoadThreadedGetStatus(path);
        if (status == ResourceLoader.ThreadLoadStatus.Loaded)
        {
            if (ResourceLoader.LoadThreadedGet(path) is PackedScene scene)
            {
                landmark.RequestedPath = path;
                landmark.RequestedVisualMode = visualMode;
                landmark.LoadedScene = scene;
                if (IsLandmarkTerrainReady(landmark))
                {
                    landmark.LoadReady = true;
                    _readyLandmarks.Add(landmark);
                }
                else
                {
                    landmark.LoadInProgress = true;
                    _loadingLandmarks.Add(landmark);
                }
                return;
            }

            if (_failedModelPaths.Add(path))
            {
                GD.PushWarning($"Structures: landmark {landmark.Id} model {path} loaded null/non-PackedScene; using recipe");
            }

            if (DistanceToFocus(landmark.Centre) <= landmark.BuildRadius && !landmark.Queued)
            {
                landmark.Queued = true;
                _pendingLandmarks.Enqueue(landmark);
            }

            return;
        }

        if (status == ResourceLoader.ThreadLoadStatus.InProgress)
        {
            landmark.RequestedPath = path;
            landmark.RequestedVisualMode = visualMode;
            landmark.LoadInProgress = true;
            _loadingLandmarks.Add(landmark);
            return;
        }

        Error err = ResourceLoader.LoadThreadedRequest(
            path, "PackedScene", useSubThreads: false, ResourceLoader.CacheMode.Reuse);
        if (err == Error.Ok)
        {
            landmark.RequestedPath = path;
            landmark.RequestedVisualMode = visualMode;
            landmark.LoadInProgress = true;
            _loadingLandmarks.Add(landmark);
            return;
        }

        if (_failedModelPaths.Add(path))
        {
            GD.PushWarning($"Structures: landmark {landmark.Id} async load request failed for {path} ({err}); using recipe");
        }

        if (DistanceToFocus(landmark.Centre) <= landmark.BuildRadius && !landmark.Queued)
        {
            landmark.Queued = true;
            _pendingLandmarks.Enqueue(landmark);
        }
    }

    private void PollLoadingLandmarks()
    {
        if (_loadingLandmarks.Count == 0)
        {
            return;
        }

        _pollCache.Clear();
        int write = 0;
        for (int i = 0; i < _loadingLandmarks.Count; i++)
        {
            Landmark landmark = _loadingLandmarks[i];
            string? path = landmark.RequestedPath;
            double distance = DistanceToFocus(landmark.Centre);
            if (landmark.Built || !landmark.LoadInProgress || path is null
                || distance > landmark.BuildRadius + 6000.0)
            {
                landmark.LoadInProgress = false;
                landmark.LoadedScene = null;
                landmark.RequestedPath = null;
                continue;
            }

            if (!TryResolveAuthoredGlbTarget(landmark, out LandmarkVisualMode targetMode, out string? targetPath, out _)
                || targetPath is null
                || _failedModelPaths.Contains(targetPath))
            {
                landmark.LoadInProgress = false;
                landmark.LoadedScene = null;
                landmark.RequestedPath = null;
                if (distance <= landmark.BuildRadius && !landmark.Queued)
                {
                    landmark.Queued = true;
                    _pendingLandmarks.Enqueue(landmark);
                }

                continue;
            }

            if (!string.Equals(targetPath, path, StringComparison.Ordinal))
            {
                landmark.LoadInProgress = false;
                landmark.LoadedScene = null;
                landmark.RequestedPath = null;
                _requeueLandmarks.Add((landmark, targetPath, targetMode));
                continue;
            }

            if (landmark.LoadedScene is not null)
            {
                if (IsLandmarkTerrainReady(landmark))
                {
                    landmark.LoadInProgress = false;
                    landmark.LoadReady = true;
                    _readyLandmarks.Add(landmark);
                }
                else
                {
                    _loadingLandmarks[write++] = landmark;
                }

                continue;
            }

            if (!_pollCache.TryGetValue(path, out var polled))
            {
                ResourceLoader.ThreadLoadStatus status = ResourceLoader.LoadThreadedGetStatus(path);
                PackedScene? loaded = null;
                if (status == ResourceLoader.ThreadLoadStatus.Loaded)
                {
                    loaded = ResourceLoader.LoadThreadedGet(path) as PackedScene;
                }

                polled = (status, loaded);
                _pollCache[path] = polled;
            }

            switch (polled.Status)
            {
                case ResourceLoader.ThreadLoadStatus.InProgress:
                    _loadingLandmarks[write++] = landmark;
                    break;

                case ResourceLoader.ThreadLoadStatus.Loaded when polled.Scene is not null:
                    landmark.LoadedScene = polled.Scene;
                    if (IsLandmarkTerrainReady(landmark))
                    {
                        landmark.LoadInProgress = false;
                        landmark.LoadReady = true;
                        _readyLandmarks.Add(landmark);
                    }
                    else
                    {
                        _loadingLandmarks[write++] = landmark;
                    }
                    break;

                case ResourceLoader.ThreadLoadStatus.Loaded:
                case ResourceLoader.ThreadLoadStatus.Failed:
                case ResourceLoader.ThreadLoadStatus.InvalidResource:
                default:
                    landmark.LoadInProgress = false;
                    landmark.RequestedPath = null;
                    if (_failedModelPaths.Add(path))
                    {
                        GD.PushWarning($"Structures: landmark {landmark.Id} model {path} failed async load ({polled.Status}); using recipe");
                    }

                    if (distance <= landmark.BuildRadius && !landmark.Queued)
                    {
                        landmark.Queued = true;
                        _pendingLandmarks.Enqueue(landmark);
                    }

                    break;
            }
        }

        if (write < _loadingLandmarks.Count)
        {
            _loadingLandmarks.RemoveRange(write, _loadingLandmarks.Count - write);
        }

        _pollCache.Clear();

        if (_requeueLandmarks.Count > 0)
        {
            for (int i = 0; i < _requeueLandmarks.Count; i++)
            {
                (Landmark landmark, string targetPath, LandmarkVisualMode targetMode) = _requeueLandmarks[i];
                RequestLandmarkGlbAsync(landmark, targetPath, targetMode);
            }

            _requeueLandmarks.Clear();
        }
    }

    /// <summary>
    /// Queues or prefetches landmarks within build range (or builds them now for
    /// a synchronous spawn/snapshot). Authored silhouettes must also load for
    /// distant starts.
    /// </summary>
    private void RefreshLandmarks(bool immediate)
    {
        foreach (Landmark landmark in _landmarks)
        {
            if (landmark.Built)
            {
                continue;
            }

            double distance = DistanceToFocus(landmark.Centre);
            if (immediate)
            {
                if (distance > landmark.BuildRadius)
                {
                    continue;
                }

                PackedScene? preloaded = null;
                if (landmark.LoadReady && landmark.LoadedScene is not null
                    && TryResolveAuthoredGlbTarget(landmark, out _, out string? currentPath, out _)
                    && string.Equals(landmark.RequestedPath, currentPath, StringComparison.Ordinal))
                {
                    preloaded = landmark.LoadedScene;
                }

                ClearLandmarkAsyncState(landmark);
                landmark.Queued = false;
                BuildLandmark(landmark, preloaded, allowSyncLoad: true);
                continue;
            }

            if (distance <= landmark.BuildRadius + 4000.0)
            {
                QueueOrPrefetchLandmark(landmark, distance);
            }
        }

        UpdateLandmarkShadows();
    }

    private void ResetLandmarkVisual(Landmark landmark)
    {
        ClearPendingLandmarkTransition(landmark.Key);
        ClearLandmarkAsyncState(landmark);
        landmark.Queued = false;

        if (landmark.HasSilhouette && landmark.Coarse is not null)
        {
            MeshInstance3D coarseRef = landmark.Coarse;
            _silhouettes.RemoveAll(s => ReferenceEquals(s.Mesh, coarseRef));
            landmark.HasSilhouette = false;
        }

        if (landmark.Node is not null)
        {
            landmark.Node.QueueFree();
            landmark.Node = null;
        }

        _landmarkBytes -= landmark.Bytes;
        ResidentGeometryInstances -= landmark.GeometryInstances;
        ResidentTrianglesBaked -= landmark.Triangles;

        landmark.Near = null;
        landmark.Mid = null;
        landmark.NearDeck = null;
        landmark.Coarse = null;
        landmark.CoarseDeck = null;
        landmark.GeometryInstances = 0;
        landmark.Triangles = 0;
        landmark.Bytes = 0;
        landmark.Built = false;
    }

}
