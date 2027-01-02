using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

public sealed partial class TerrainWorld : Node3D
{
    public void SetFocus(Vector3 focus, bool immediatePatches = false)
    {
        _focus = focus;
        ApplyTerrainFocus();
        if (IsUniversalGlobe)
        {
            _universalImagery?.SetFocus(focus.X, -focus.Z, immediatePatches);
            ApplyUniversalSeaParameters();
        }
        else
        {
            ApplyCoastalCliffUniforms();
            ApplyFieldGaps();
            _geodeticImagery?.SetFocus(focus.X, -focus.Z, immediatePatches);
            if (!immediatePatches)
            {
                GeographicTerrain?.QueueInset30Prefetch(focus.X, -focus.Z, _insetPrefetchStop.Token);
                GeographicCollision?.QueueInset30Prefetch(focus.X, -focus.Z, _insetPrefetchStop.Token);
            }
            _waterways?.SetFocus(focus.X, -focus.Z);
            _farWater?.SetFocus(focus.X, -focus.Z, _outerViewMeters);
            GroundMaskCache.SetFocus(focus.X, -focus.Z);
            BakedLodCache.SetFocus(focus.X, -focus.Z);
        }

        if (_patchManager is not null)
        {
            long start = Stopwatch.GetTimestamp();
            bool changed = _patchManager.SetFocus(
                focus.X, -focus.Z, immediatePatches);
            double elapsedMs = ElapsedMilliseconds(start);
            // Stream-stall: the patch-manager focus update (mountain patch loads) is
            // main-thread; count it against the shared budget and trace it so a focus
            // hitch names the terrain in --perf-trace.
            StreamBudget.Consume(elapsedMs);
            PerfTrace.AddTerrain(elapsedMs);
            if (elapsedMs > _worstFocusUpdateMs)
            {
                _worstFocusUpdateMs = elapsedMs;
            }

            if (elapsedMs > SlowFocusUpdateMilliseconds)
            {
                GD.Print($"[stream] focus update {elapsedMs:0.0} ms "
                         + $"(changed={changed})");
            }

            if (changed)
            {
                OnTerrainSetChanged();
            }
        }

        if (!IsUniversalGlobe)
            UpdateInsets();
        _farTerrain?.SetFocus(focus.X, -focus.Z);
        if (_ready)
        {
            double nearE = TerrainLodMath.SnapNearCenter(focus.X);
            double nearN = TerrainLodMath.SnapNearCenter(-focus.Z);
            if (nearE != _lastNearCenterEast || nearN != _lastNearCenterNorth)
            {
                _lastNearCenterEast = nearE;
                _lastNearCenterNorth = nearN;
                _updateTimer = 0.0;
                RefreshChunks();
            }
        }
        if (_seaNode is not null && Globe is null)
        {
            // Keep the curved sea centred on the player. A fixed continental-size
            // plane would have 100 km cells at 16,000 km and linear-interpolate the
            // curvature into visible ridges.
            _seaNode.Position = new Vector3(focus.X, 0.3f, focus.Z);
        }
    }

    /// <summary>
    /// Altitude-dependent visible range in metres (spec 0015). The far mesh and the
    /// fog follow it; the camera far plane is set by the caller.
    /// </summary>
    public void SetViewRange(double outerMeters)
    {
        double clamped = FarTerrainLod.ClampOuter(outerMeters, Globe);
        bool changed = Math.Abs(clamped - _outerViewMeters) > 1.0;
        _outerViewMeters = clamped;
        _farTerrain?.SetOuterRadius(_outerViewMeters);
        if (changed && _seaNode is not null && Globe is null)
        {
            _seaNode.Mesh = BuildSeaMesh();
        }
        _seaMaterial?.SetShaderParameter("globe_outer_m", (float)_outerViewMeters);
    }

    public double OuterViewMeters => _outerViewMeters;
    public FarTerrainLod? FarTerrain => _farTerrain;

    private static double ElapsedMilliseconds(long startTimestamp) =>
        (Stopwatch.GetTimestamp() - startTimestamp) * 1000.0 / Stopwatch.Frequency;

    /// <summary>
    /// Re-syncs inset textures, rebuilds the far mesh and invalidates affected near
    /// chunks after the resident patch set or the detail tile ring changed. Called
    /// only on an actual load/unload, never per frame.
    /// </summary>
    private void OnTerrainSetChanged()
    {
        if (_patchManager is null)
        {
            return;
        }

        bool patchesChanged = _patchManager.Changes.Count > 0;
        bool detailChanged = _patchManager.DetailChanged;
        bool detailFocusChanged = _patchManager.DetailFocusChanged;
        if (detailChanged && Globe is not null && _patchManager.Detail is { IsFullMode: false } detail)
        {
            // Prefetch evictions can oscillate with heading jitter. Outside the
            // focus 3x3, the detail height has zero weight in both mesh builders.
            // A focus-tile change still invalidates the meshes.
            detailChanged = false;
            for (int i = 0; i < detail.Changes.Count; i++)
            {
                DetailTileChange change = detail.Changes[i];
                if (Math.Abs(change.X - detail.FocusTileX) <= 1
                    && Math.Abs(change.Y - detail.FocusTileY) <= 1)
                {
                    detailChanged = true;
                    break;
                }
            }
        }

        if (patchesChanged)
        {
            foreach (PatchChange change in _patchManager.Changes)
            {
                InvalidatePatchArea(change.Patch);
            }

            SyncInsets();
        }

        if (detailFocusChanged || detailChanged)
        {
            // Only the 20 km neighbourhood depends on the new fade ring / newly
            // resident tiles; the rest of the (already coarse) theatre is left alone.
            MarkChunksStale(_focus.X, -_focus.Z, DetailInvalidateRadiusMeters);
        }

        if (patchesChanged || detailFocusChanged || detailChanged)
        {
            if (_legacyFar)
            {
                RebuildBaseMesh();
            }
            else
            {
                // Patch/tile heights changed under the far field; re-sample it.
                _farTerrain?.Invalidate();
            }
        }

        if (patchesChanged)
        {
            GD.Print($"Terrain: resident patches {_patchManager.ResidentPatchCount}/"
                     + $"{MountainPatchManager.MaxResidentPatches}, "
                     + $"{_patchManager.ResidentHeightmapMegabytes:0.0} MB heightmaps");
        }

        if (_patchManager.DetailOrthoChanged)
        {
            ApplyDetailOrtho();
        }

        if (detailChanged)
        {
            GD.Print($"Terrain: detail tiles resident "
                     + $"{_patchManager.ResidentDetailTileCount}/"
                     + $"{TiledDetailTerrain.MaxResidentTiles}, "
                     + $"{_patchManager.ResidentDetailMegabytes:0.0} MB");
        }
    }

    /// <summary>
    /// Marks nearby near-mesh chunks for a rebuild without removing their nodes.
    /// The old mesh stays visible until the rebuild budget replaces it, so a
    /// detail focus-tile change never leaves a hole in the near field.
    /// </summary>
    private void MarkChunksStale(double east, double north, double radius)
    {
        Interlocked.Increment(ref _chunkGeneration);
        _inFlightChunks.Clear();
        foreach ((Vector2I key, Chunk chunk) in _chunks)
        {
            double chunkEast = -_mapHalfMeters + (key.X + 0.5) * ChunkSizeMeters;
            double chunkNorth = -_mapHalfMeters + (key.Y + 0.5) * ChunkSizeMeters;
            if (Math.Abs(chunkEast - east) <= radius
                && Math.Abs(chunkNorth - north) <= radius)
            {
                chunk.Lod = -1;
            }
        }
    }

    /// <summary>
    /// Retains nearby meshes during a patch change until their replacements are ready.
    /// </summary>
    private void InvalidatePatchArea(MountainPatch patch)
    {
        Interlocked.Increment(ref _chunkGeneration);
        _inFlightChunks.Clear();
        if (_chunks.Count == 0)
        {
            return;
        }

        double minEast = patch.OffsetEast - patch.HalfExtent - ChunkSizeMeters;
        double maxEast = patch.OffsetEast + patch.HalfExtent + ChunkSizeMeters;
        double minNorth = patch.OffsetNorth - patch.HalfExtent - ChunkSizeMeters;
        double maxNorth = patch.OffsetNorth + patch.HalfExtent + ChunkSizeMeters;

        foreach (Vector2I key in _chunks.Keys)
        {
            double east = -_mapHalfMeters + (key.X + 0.5) * ChunkSizeMeters;
            double north = -_mapHalfMeters + (key.Y + 0.5) * ChunkSizeMeters;
            if (east < minEast || east > maxEast || north < minNorth || north > maxNorth)
            {
                continue;
            }

            _chunks[key].Lod = -1;
        }
    }

    private void RebuildBaseMesh()
    {
        if (_baseNode is null)
        {
            return;
        }

        _baseNode.Mesh = BuildGridMesh(
            -_mapHalfMeters, -_mapHalfMeters, _mapSizeMeters, _baseStepMeters);
    }

    /// <summary>
    /// Far-field height: the same carve/water rules as the near chunks, so a coastline
    /// or lake does not turn into land at 10 km. Coarse rows do not get the narrow
    /// bank shoulder; the rendered water plane covers the difference.
    /// </summary>
    private double FarMeshHeightAt(double east, double north)
    {
        if (IsUniversalGlobe)
            return UniversalHeightAt(east, north, GeodeticTerrain.Fine);
        double height = ProfileHeight(east, north, 0, out double raw);
        double seaHeight = _profiledTerrain?.Waterways?.Covers(east, north) == true
            ? raw : height;
        bool water = _profiledTerrain?.Waterways?.IsInland(east, north) == true
            ? _waterMask?.ClassAt(east, north) == WaterClass.Water
            : _waterMask?.IsWaterForMesh(east, north, seaHeight) ?? seaHeight <= 0.5;
        return water ? -10.0 : height;
    }

    /// <summary>
    /// World-stationary geodetic height source keyed by clipmap ring index:
    /// Ring 0 (400 m, 7.2–19.2 km) matches near chunks (h1200 + 30 m inset);
    /// Rings 1–2 (800/1,600 m, 19–77 km) sample the prefetched 3×3 h1200 pages;
    /// Ring 3 (3,200 m, 77–154 km) samples h300; Ring 4+ samples h75.
    /// </summary>
    private double GeographicFarRingHeightAt(double east, double north, int ringIndex)
    {
        if (IsUniversalGlobe)
            return UniversalFarRingHeightAt(east, north, ringIndex);
        if (ringIndex == 0)
            return FarMeshHeightAt(east, north);
        int density = ringIndex <= 2 ? GeodeticTerrain.Fine
            : ringIndex == 3 ? GeodeticTerrain.Mid
            : GeodeticTerrain.Coarse;
        double h = GeographicTerrain!.HeightAt(east, north, density, includeInset30: false);
        return MeshWaterHeight(east, north, h, h);
    }

    public override void _Process(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("terrain");
        if (!_ready)
        {
            return;
        }

        GroundMaskCache.Plans.Tick();
        if (delta > HitchThresholdSeconds)
        {
            _hitchCount++;
            _worstFrameMs = Math.Max(_worstFrameMs, delta * 1000.0);
            if (!IsHeadlessDisplay
                && (_hitchCount <= 5 || _hitchCount % 25 == 0))
            {
                GD.Print($"[stream] main-thread hitch {_hitchCount}: "
                         + $"{delta * 1000.0:0} ms since build "
                         + $"{ElapsedMilliseconds(_startedTimestamp) / 1000.0:0.0} s");
            }
        }

        _geodeticImagery?.Update();
        _universalImagery?.Update();
        RetireUniversalAnchorChunksIfReady();
        if (_patchManager is not null && _patchManager.CollectCompleted())
        {
            OnTerrainSetChanged();
        }
        DrainPendingInsets();
        BakedLodCache.DrainCommits();
        UpdateWaterNightAndWeather();
        SyncChunkShadowsForQuality();
        _updateTimer += delta;
        if (_updateTimer >= 0.75)
        {
            _updateTimer = 0.0;
            RefreshChunks();
        }

        UpdateChunks(); // each ApplyChunk consumes and traces its own time
    }

    private void RefreshChunks()
    {
        ComputeDesired();
        QueueOutOfRangeChunks();

        _pendingChunks.Clear();
        _nextPendingChunk = 0;
        foreach ((Vector2I key, int lod) in _desired)
        {
            if ((!_chunks.TryGetValue(key, out Chunk? existing) || existing.Lod != lod)
                && !_inFlightChunks.Contains(key))
                _pendingChunks.Add(key);
        }
        // A stale mesh still covers the ground. Rebuilding it ahead of a missing
        // chunk can starve the moving edge of the near field after a ring change.
        _pendingChunks.Sort(ComparePendingChunks);
    }

    private void QueueOutOfRangeChunks()
    {
        foreach (Vector2I key in _chunks.Keys)
        {
            if (!_desired.ContainsKey(key) && _pendingRemovalsSet.Add(key))
            {
                _pendingRemovals.Enqueue(key);
            }
        }
    }

    private void EvictPendingChunks(int maxCount)
    {
        int evicted = 0;
        while (evicted < maxCount && _pendingRemovals.Count > 0)
        {
            Vector2I key = _pendingRemovals.Dequeue();
            _pendingRemovalsSet.Remove(key);
            if (_desired.ContainsKey(key))
            {
                continue;
            }

            if (_chunks.TryGetValue(key, out Chunk? chunk))
            {
                chunk.Node.Visible = false;
                chunk.Node.Mesh = null;
                _chunkNodePool.Push(chunk.Node);
                _chunks.Remove(key);
                evicted++;
            }
        }
    }

    private void UpdateChunks()
    {
        EvictPendingChunks(MaxChunkEvictionsPerFrame);
        long currentGen = Interlocked.Read(ref _chunkGeneration);
        while (_inFlightChunks.Count < MaxInFlightChunks && _nextPendingChunk < _pendingChunks.Count)
        {
            Vector2I key = _pendingChunks[_nextPendingChunk++];
            if (!_desired.TryGetValue(key, out int lod))
            {
                continue;
            }

            if (_chunks.TryGetValue(key, out Chunk? existing) && existing.Lod == lod)
            {
                continue;
            }

            if (!_inFlightChunks.Add(key))
            {
                continue;
            }

            try
            {
                _chunkWork.Add(new ChunkJob(key, lod, currentGen));
            }
            catch (InvalidOperationException)
            {
                _inFlightChunks.Remove(key);
                break;
            }
        }

        if (_chunkResults.IsEmpty)
        {
            return;
        }

        long buildStart = Stopwatch.GetTimestamp();
        double budget = StreamBudget.Clamp(ChunkApplyBudgetMilliseconds);
        int applied = 0;
        while (applied < BuildsPerUpdate && _chunkResults.TryDequeue(out BuiltChunkResult? result))
        {
            bool appliedThis = false;
            if (result.Generation == currentGen)
            {
                _inFlightChunks.Remove(result.Data.Key);
                if (_desired.TryGetValue(result.Data.Key, out int desiredLod)
                    && desiredLod == result.Data.Lod
                    && (!_chunks.TryGetValue(result.Data.Key, out Chunk? existing)
                        || existing.Lod != result.Data.Lod))
                {
                    ApplyChunkData(result.Data);
                    applied++;
                    appliedThis = true;
                }
            }

            if (!appliedThis)
            {
                ReturnChunkBuffers(result.Data);
            }

            if (ElapsedMilliseconds(buildStart) >= budget || StreamBudget.RemainingMilliseconds < 0.5)
            {
                break;
            }
        }

        double buildMs = ElapsedMilliseconds(buildStart);
        StreamBudget.Consume(buildMs);
        PerfTrace.AddTerrain(buildMs);
    }

    private void ChunkWorkerLoop()
    {
        while (!_chunkStopping)
        {
            ChunkJob job;
            try
            {
                job = _chunkWork.Take();
            }
            catch (ObjectDisposedException)
            {
                break;
            }
            catch (InvalidOperationException)
            {
                break;
            }

            if (job.Generation != Interlocked.Read(ref _chunkGeneration))
            {
                continue;
            }

            try
            {
                double east = -_mapHalfMeters + job.Key.X * ChunkSizeMeters;
                double north = -_mapHalfMeters + job.Key.Y * ChunkSizeMeters;
                BuiltChunkData data = BuildChunkData(
                    job.Key, job.Lod, east, north, ChunkSizeMeters, 25 << job.Lod, _workerScratch);
                _chunkResults.Enqueue(new BuiltChunkResult { Data = data, Generation = job.Generation });
            }
            catch (Exception error)
            {
                GD.PushError($"Terrain chunk build failed {job.Key}: {error}");
            }
        }
    }

    private int ComparePendingChunks(Vector2I a, Vector2I b)
    {
        int coverage = _chunks.ContainsKey(a).CompareTo(_chunks.ContainsKey(b));
        return coverage != 0 ? coverage : ChunkDistanceSquared(a).CompareTo(ChunkDistanceSquared(b));
    }

    private double ChunkDistanceSquared(Vector2I key)
    {
        double dx = -_mapHalfMeters + (key.X + 0.5) * ChunkSizeMeters - _focus.X;
        double dz = -_mapHalfMeters + (key.Y + 0.5) * ChunkSizeMeters + _focus.Z;
        return dx * dx + dz * dz;
    }

    private void ApplyChunk(Vector2I key, int lod)
    {
        double east = -_mapHalfMeters + key.X * ChunkSizeMeters;
        double north = -_mapHalfMeters + key.Y * ChunkSizeMeters;
        BuiltChunkData data = BuildChunkData(key, lod, east, north, ChunkSizeMeters, 25 << lod);
        ApplyChunkData(data);
    }

    private static readonly StringName ParamRockChunkEnable = new("rock_chunk_enable");
    private static readonly StringName ParamCurvature = new("curvature");

    private void ApplyChunkData(BuiltChunkData data)
    {
        Vector2I key = data.Key;
        int lod = data.Lod;
        double east = -_mapHalfMeters + key.X * ChunkSizeMeters;
        double north = -_mapHalfMeters + key.Y * ChunkSizeMeters;
        using ArrayMesh mesh = CreateChunkMesh(data); // the node keeps it; a replaced mesh goes at once
        bool hasRockPotential = data.HasRockPotential;
        ReturnChunkBuffers(data);

        ShaderMaterial chunkMaterial = hasRockPotential ? _material : _lowlandMaterial;
        float chunkCurvature = !_legacyFar && Globe is null ? 1.0f : 0.0f;
        GraphicsQualityPreset shadowQuality = GameSettings.GraphicsQuality;
        _appliedChunkShadowQuality = shadowQuality;
        GeometryInstance3D.ShadowCastingSetting castShadow =
            ComputeChunkShadowSetting(hasRockPotential, lod, shadowQuality);
        if (_chunks.TryGetValue(key, out Chunk? chunk))
        {
            chunk.Node.Mesh = mesh;
            chunk.Lod = lod;
            chunk.Node.MaterialOverride = chunkMaterial;
            chunk.Node.GIMode = GeometryInstance3D.GIModeEnum.Disabled;
            chunk.Node.SetInstanceShaderParameter(ParamRockChunkEnable, hasRockPotential ? 1.0f : 0.0f);
            chunk.Node.SetInstanceShaderParameter(ParamCurvature, chunkCurvature);
            if (_lodDebug == 1)
                SetChunkLodTint(chunk.Node, lod);
            chunk.Node.CastShadow = castShadow;
            return;
        }

        MeshInstance3D node = _chunkNodePool.Count > 0 ? _chunkNodePool.Pop() : new MeshInstance3D();
        node.Name = $"Chunk_{key.X}_{key.Y}";
        node.Mesh = mesh;
        node.MaterialOverride = chunkMaterial;
        node.Layers = 1u | TerrainDecalLayer;
        node.GIMode = GeometryInstance3D.GIModeEnum.Disabled;
        node.CastShadow = castShadow;
        node.Position = new Vector3(0.0f, ChunkLiftMeters, 0.0f);
        node.Visible = true;
        node.SetInstanceShaderParameter(ParamRockChunkEnable, hasRockPotential ? 1.0f : 0.0f);
        node.SetInstanceShaderParameter(ParamCurvature, chunkCurvature);
        if (node.GetParent() is null)
            AddChild(node);
        Globe?.Place(node, east + ChunkSizeMeters / 2.0, north + ChunkSizeMeters / 2.0,
            gridUv: true, exactMesh: true);
        if (_lodDebug == 1)
            SetChunkLodTint(node, lod);
        _chunks[key] = new Chunk { Node = node, Lod = lod };
    }

    private static void SetChunkLodTint(MeshInstance3D node, int lod)
    {
        node.SetInstanceShaderParameter("lod_tint", lod switch
        {
            0 => new Vector3(0.1f, 0.8f, 0.2f),
            1 => new Vector3(0.7f, 0.8f, 0.1f),
            2 => new Vector3(0.9f, 0.35f, 0.1f),
            _ => new Vector3(0.8f, 0.1f, 0.1f),
        });
    }

    private GraphicsQualityPreset _appliedChunkShadowQuality = (GraphicsQualityPreset)(-1);

    private static GeometryInstance3D.ShadowCastingSetting ComputeChunkShadowSetting(
        bool hasRockPotential, int lod, GraphicsQualityPreset preset)
    {
        if (!hasRockPotential)
            return GeometryInstance3D.ShadowCastingSetting.Off;
        if (lod == 0)
            return GeometryInstance3D.ShadowCastingSetting.On;
        if (lod == 1 && preset >= GraphicsQualityPreset.High)
            return GeometryInstance3D.ShadowCastingSetting.On;
        if (lod == 2 && preset >= GraphicsQualityPreset.Ultra)
            return GeometryInstance3D.ShadowCastingSetting.On;
        return GeometryInstance3D.ShadowCastingSetting.Off;
    }

    private void SyncChunkShadowsForQuality()
    {
        GraphicsQualityPreset preset = GameSettings.GraphicsQuality;
        if (preset == _appliedChunkShadowQuality)
            return;
        _appliedChunkShadowQuality = preset;
        foreach (Chunk chunk in _chunks.Values)
        {
            bool hasRockPotential = ReferenceEquals(chunk.Node.MaterialOverride, _material);
            chunk.Node.CastShadow = ComputeChunkShadowSetting(hasRockPotential, chunk.Lod, preset);
        }
    }

    private void ComputeDesired()
    {
        _desired.Clear();
        double nearCenterE = TerrainLodMath.SnapNearCenter(_focus.X);
        double nearCenterN = TerrainLodMath.SnapNearCenter(-_focus.Z);
        double minE = nearCenterE - TerrainLodMath.NearHalfMeters;
        double maxE = nearCenterE + TerrainLodMath.NearHalfMeters;
        double minN = nearCenterN - TerrainLodMath.NearHalfMeters;
        double maxN = nearCenterN + TerrainLodMath.NearHalfMeters;

        int minCx = Math.Clamp((int)Math.Round((minE + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis);
        int maxCx = Math.Clamp((int)Math.Round((maxE + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis);
        int minCy = Math.Clamp((int)Math.Round((minN + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis);
        int maxCy = Math.Clamp((int)Math.Round((maxN + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis);

        for (int cy = minCy; cy < maxCy; cy++)
        {
            double chunkNorth = -_mapHalfMeters + (cy + 0.5) * ChunkSizeMeters;
            double dn = Math.Abs(chunkNorth + _focus.Z);
            for (int cx = minCx; cx < maxCx; cx++)
            {
                double chunkEast = -_mapHalfMeters + (cx + 0.5) * ChunkSizeMeters;
                double dBox = Math.Max(Math.Abs(chunkEast - _focus.X), dn);
                _desired[new Vector2I(cx, cy)] = TerrainLodMath.NearLodForBoxDistance(dBox);
            }
        }
    }

    private Vector2I ChunkCenter(Vector3 focus)
    {
        int cx = (int)Math.Clamp(
            Math.Floor((focus.X + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis - 1);
        int cy = (int)Math.Clamp(
            Math.Floor((-focus.Z + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis - 1);
        return new Vector2I(cx, cy);
    }

    private const Mesh.ArrayFormat MorphVertexFormat = (Mesh.ArrayFormat)(
        ((ulong)Mesh.ArrayCustomFormat.RgbaFloat << (int)Mesh.ArrayFormat.FormatCustom0Shift) |
        ((ulong)Mesh.ArrayCustomFormat.RgbaFloat << (int)Mesh.ArrayFormat.FormatCustom1Shift));

    private void ApplyTerrainFocus()
    {
        if (_material is null)
            return;
        double originE = _renderOrigin?.East ?? 0.0;
        double originN = _renderOrigin?.North ?? 0.0;
        float fx = (float)(_focus.X - originE);
        float fz = (float)(_focus.Z + originN);
        SetTerrainParameter(ParamTerrainFocus, new Vector2(fx, fz));
        _farTerrain?.SetMountainShadowOrigin(originE, originN);
    }

    // SampleNearLevel runs for every vertex, so its samplers are made once. Two worker threads may
    // both make one; either is good. 200 m is the only chunk step (25 << lod) that uses the second.
    private Func<double, double, double>? _farMeshSampler;
    private Func<double, double, double>? _grid200Sampler;
    private Func<double, double, double>? _mountainAttrSampler;

    private Func<double, double, double> MountainAttrSampler() =>
        _mountainAttrSampler ??= SampleMountainAttrHeight;

    private double SampleMountainAttrHeight(double east, double north)
    {
        if (IsUniversalGlobe)
            return UniversalHeightAt(east, north, GeodeticTerrain.Fine);
        if (GeographicTerrain is { } geo)
            return geo.HeightAt(east, north, GeodeticTerrain.Fine);
        ITerrainSource src = _profiledTerrain?.UncarvedBase ?? _map;
        return src.HeightAt(east, north);
    }

    private Func<double, double, double> GridSampler(int stepMeters) =>
        stepMeters == 200
            ? _grid200Sampler ??= NewGridSampler(200)
            : NewGridSampler(stepMeters);

    private Func<double, double, double> NewGridSampler(int stepMeters) =>
        (e, n) => GridVertexHeight(e, n, stepMeters);

    private double SampleNearLevel(double east, double north, int stepMeters, out Vector3 normalGodot)
    {
        if (stepMeters >= 400)
        {
            double h = TerrainLodMath.SampleCrestAndNormal(
                _farMeshSampler ??= FarMeshHeightAt, east, north, stepMeters, out Vec3 nEnu);
            normalGodot = new Vector3((float)nEnu.X, (float)nEnu.Z, (float)-nEnu.Y).Normalized();
            return h;
        }

        if (stepMeters >= 200)
        {
            double h = TerrainLodMath.SampleCrestAndNormal(
                GridSampler(stepMeters), east, north, stepMeters, out Vec3 nEnu);
            normalGodot = new Vector3((float)nEnu.X, (float)nEnu.Z, (float)-nEnu.Y).Normalized();
            return h;
        }

        double height = GridVertexHeight(east, north, stepMeters);
        int normalStep = Math.Min(stepMeters, 50);
        double west = ProfileHeight(east - normalStep, north, normalStep, out _);
        double eastH = ProfileHeight(east + normalStep, north, normalStep, out _);
        double south = ProfileHeight(east, north - normalStep, normalStep, out _);
        double northH = ProfileHeight(east, north + normalStep, normalStep, out _);
        normalGodot = new Vector3(
            (float)(-(eastH - west) / (2.0 * normalStep)),
            1.0f,
            (float)((northH - south) / (2.0 * normalStep))).Normalized();
        return height;
    }

}
