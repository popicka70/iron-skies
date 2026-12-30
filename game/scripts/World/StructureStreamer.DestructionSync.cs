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
    internal DestructionRenderDiagnostics GetDestructionDiagnostics()
    {
        int cellsWithOverlays = 0;
        int overlayInstances = 0;
        int blocksWithMask = 0;
        foreach (Resident res in _resident.Values)
        {
            if (res.Kind == Kind.Cell && res.Batches is { } cellBatches)
            {
                bool anyOverlay = false;
                for (int b = 0; b < cellBatches.Count; b++)
                {
                    CellGeometryBatch cb = cellBatches[b];
                    for (int k = 0; k < cb.Overlays.Length; k++)
                    {
                        if (cb.Overlays[k] is { Count: > 0 } layer)
                        {
                            anyOverlay = true;
                            overlayInstances += layer.Count;
                        }
                    }
                }
                if (anyOverlay)
                {
                    cellsWithOverlays++;
                }
            }
            else if (res.Kind == Kind.Block && res.BlockBatches is { } blockBatches)
            {
                for (int b = 0; b < blockBatches.Count; b++)
                {
                    if (blockBatches[b].HasMaskApplied)
                    {
                        blocksWithMask++;
                        break;
                    }
                }
            }
        }

        int damagedLandmarks = 0;
        for (int i = 0; i < _landmarks.Count; i++)
        {
            Landmark lm = _landmarks[i];
            if (lm.Built && (lm.AppliedStage != DamageStage.Intact || lm.AppliedScorch > 0))
            {
                damagedLandmarks++;
            }
        }

        return new DestructionRenderDiagnostics(
            cellsWithOverlays,
            overlayInstances,
            blocksWithMask,
            damagedLandmarks,
            _dirtyDamageQueue.Count,
            _dirtyBlockQueue.Count);
    }

    /// <summary>
    /// Binds an authoritative or client-synced <see cref="WorldDestructionState"/> so
    /// L0/L1 buildings, L2 block masks/towers, and landmarks render live damage transitions.
    /// Passing <c>null</c> keeps intact streaming with zero overhead and zero allocations.
    /// </summary>
    public void SetDestructionState(WorldDestructionState? state)
    {
        if (ReferenceEquals(_destructionState, state))
        {
            return;
        }

        if (_destructionState is not null)
        {
            _destructionState.CellUpdated -= OnDestructionCellUpdated;
            _destructionState.LandmarksUpdated -= OnDestructionLandmarksUpdated;
        }

        _dirtyDamageQueue.Clear();
        _dirtyDamageSet.Clear();
        _dirtyBlockQueue.Clear();
        _dirtyBlockSet.Clear();
        _destructionState = state;

        if (_destructionState is null)
        {
            return;
        }

        _wireScratch ??= new BuildingWireEntry[WorldDestructionState.DefaultMaxTrackedPerCell];
        _razedSectorScratch ??= new int[RazedSectorMask.SectorCount];
        _blockMaskScratch ??= new byte[StructureBlockDamageMask.MaskByteCount];
        _blockSampleScratch ??= new CellBuildingDamageSample[WorldDestructionState.DefaultMaxTrackedPerCell];
        _destructionState.CellUpdated += OnDestructionCellUpdated;
        _destructionState.LandmarksUpdated += OnDestructionLandmarksUpdated;

        // Enqueue any already-resident cells and blocks that have non-default damage in the new state.
        foreach ((long key, Resident resident) in _resident)
        {
            if (resident.Kind == Kind.Cell && resident.Batches is not null)
            {
                (int cx, int cy) = Unkey(key);
                if (_destructionState.GetCellRevision(cx, cy) > 0
                    || !_destructionState.GetRazedMask(cx, cy).IsEmpty)
                {
                    EnqueueDirtyCell(cx, cy, key);
                }
            }
            else if (resident.Kind == Kind.Block && resident.BlockBatches is not null)
            {
                (int bx, int by) = Unkey(key);
                if (HasAnyBlockDamage(bx, by))
                {
                    EnqueueDirtyBlock(bx, by, key);
                }
            }
        }

        OnDestructionLandmarksUpdated(_destructionState.LandmarkRevision);
    }

    /// <summary>
    /// Binds a client network sync receiver so 8 km L2 block summaries
    /// (<see cref="DestructionClientSync.BlockSummarySynced"/>) update distant L2 block masks
    /// and hide destroyed L2 church towers before L0/L1 cells stream in (spec 0022 D5.1).
    /// </summary>
    public void SetDestructionSync(DestructionClientSync? sync)
    {
        if (ReferenceEquals(_destructionSync, sync))
        {
            return;
        }

        if (_destructionSync is not null)
        {
            _destructionSync.BlockSummarySynced -= OnDestructionBlockSummarySynced;
        }

        _destructionSync = sync;
        if (_destructionSync is null)
        {
            return;
        }

        _blockMaskScratch ??= new byte[StructureBlockDamageMask.MaskByteCount];
        _blockSampleScratch ??= new CellBuildingDamageSample[WorldDestructionState.DefaultMaxTrackedPerCell];
        _destructionSync.BlockSummarySynced += OnDestructionBlockSummarySynced;

        foreach ((long key, Resident resident) in _resident)
        {
            if (resident.Kind != Kind.Block || resident.BlockBatches is null)
            {
                continue;
            }

            (int bx, int by) = Unkey(key);
            if (_destructionSync.BlockSummaries.ContainsKey(StructureIdentity.PackCellKey(bx, by)))
            {
                EnqueueDirtyBlock(bx, by, key);
            }
        }
    }

    private void OnDestructionCellUpdated(int cellX, int cellY, uint rev)
    {
        long key = Key(Kind.Cell, cellX, cellY);
        if (_resident.ContainsKey(key) || JobPending(key))
        {
            EnqueueDirtyCell(cellX, cellY, key);
        }

        StructureBlockDamageMask.CellToBlock(cellX, cellY, out int bx, out int by, out _, out _);
        long bKey = Key(Kind.Block, bx, by);
        if (_resident.ContainsKey(bKey) || JobPending(bKey))
        {
            EnqueueDirtyBlock(bx, by, bKey);
        }
    }

    private void OnDestructionBlockSummarySynced(NetStructureBlockSummary summary)
    {
        long bKey = Key(Kind.Block, summary.BlockX, summary.BlockY);
        if (_resident.ContainsKey(bKey) || JobPending(bKey))
        {
            EnqueueDirtyBlock(summary.BlockX, summary.BlockY, bKey);
        }
    }

    private void OnDestructionLandmarksUpdated(uint rev)
    {
        if (_destructionState is null || !_enabled)
        {
            return;
        }

        foreach (Landmark landmark in _landmarks)
        {
            if (DestructionConfig.IsBridgeOrDamKind(landmark.Kind))
            {
                continue;
            }

            if (landmark.Built)
            {
                BuildingDamageFlags flags = _destructionState.GetLandmarkFlags(landmark.Key);
                byte scorch = StructureDestructionMapping.QuantizeScorch(
                    StructureDestructionMapping.ScorchFactor(flags));
                if (flags.Stage == landmark.AppliedStage
                    && scorch == landmark.AppliedScorch
                    && flags.BreachVariant == landmark.AppliedBreach)
                {
                    continue;
                }

                BeginNonVanishingLandmarkTransition(landmark, flags, scorch);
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
    }

    private void EnqueueDirtyCell(int cellX, int cellY, long key)
    {
        if (_dirtyDamageSet.Add(key))
        {
            _dirtyDamageQueue.Enqueue((cellX, cellY, key));
        }
    }

    private void EnqueueDirtyBlock(int blockX, int blockY, long key)
    {
        if (_dirtyBlockSet.Add(key))
        {
            _dirtyBlockQueue.Enqueue((blockX, blockY, key));
        }
    }

    // ------------------------------------------------------------------ destruction mutation

    internal bool TryGetFocus(out double east, out double north)
    {
        if (double.IsNaN(_focusEast) || double.IsNaN(_focusNorth))
        {
            east = 0.0;
            north = 0.0;
            return false;
        }

        east = _focusEast;
        north = _focusNorth;
        return true;
    }

    internal int CollectSmokeCandidates(
        double focusEastM,
        double focusNorthM,
        double maxRangeM,
        Span<SmokeCandidate> dest)
    {
        if (_destructionState is null || dest.Length == 0)
        {
            return 0;
        }

        _blockSampleScratch ??= new CellBuildingDamageSample[WorldDestructionState.DefaultMaxTrackedPerCell];
        int written = 0;
        double maxRangeSq = maxRangeM * maxRangeM;

        foreach ((long key, Resident resident) in _resident)
        {
            if (resident.Kind != Kind.Cell || resident.Batches is null)
            {
                continue;
            }

            (int cx, int cy) = Unkey(key);
            if (_destructionState.GetCellRevision(cx, cy) == 0)
            {
                continue;
            }

            double originE = cx * _cellSize;
            double originN = cy * _cellSize;
            double centreE = originE + _cellSize * 0.5;
            double centreN = originN + _cellSize * 0.5;
            double dce = centreE - focusEastM;
            double dcn = centreN - focusNorthM;
            if (dce * dce + dcn * dcn > (maxRangeM + _cellSize) * (maxRangeM + _cellSize))
            {
                continue;
            }

            int sampleCount = _destructionState.CopyCellBuildingDamageSamples(cx, cy, _blockSampleScratch);
            if (sampleCount == 0)
            {
                continue;
            }

            for (int b = 0; b < resident.Batches.Count && written < dest.Length; b++)
            {
                CellGeometryBatch batch = resident.Batches[b];
                StructureCellDamageIndex? index = batch.DamageIndex;
                for (int i = 0; i < sampleCount && written < dest.Length; i++)
                {
                    CellBuildingDamageSample sample = _blockSampleScratch[i];
                    if (sample.Flags.Fire != FireState.ActiveFire && sample.Flags.Fire != FireState.Smouldering)
                    {
                        continue;
                    }

                    if (index is not null && index.FindRecordRange(sample.CanonicalId, out int rStart, out int rCount) && rCount > 0)
                    {
                        int recIdx = index.GetIdSortedRecordIndex(rStart);
                        ref readonly ResidentRecordRef rec = ref index.GetRecord(recIdx);
                        if (rec.IsSkipped)
                        {
                            continue;
                        }

                        index.GetRecordState(recIdx, out DamageStage curStage, out _, out DamagedMeshKind overlayKind, out int overlaySlot);
                        Vector3 origin;
                        float topH;
                        if (curStage >= DamageStage.Gutted
                            && overlayKind != DamagedMeshKind.None
                            && overlaySlot >= 0
                            && batch.Overlays[(int)overlayKind] is { } layer
                            && overlaySlot < layer.Count)
                        {
                            ReadBufferInstance(layer.Buffer, overlaySlot * FloatsPerInstance,
                                out _, out Vector3 yAxis, out _, out origin, out _);
                            topH = MathF.Max(2.0f, MathF.Abs(yAxis.Y));
                        }
                        else
                        {
                            ReadBufferInstance(batch.RoofBuffers[rec.Roof], rec.Slot * FloatsPerInstance,
                                out _, out Vector3 yAxis, out _, out origin, out _);
                            topH = MathF.Max(2.0f, MathF.Abs(yAxis.Y));
                        }

                        double e = centreE + origin.X;
                        double n = centreN - origin.Z;
                        dest[written++] = new SmokeCandidate(
                            cx, cy, rec.SubSector, e, n, origin.Y, topH,
                            sample.Flags.Stage, sample.Flags.Fire, sample.CanonicalId, IsLandmark: false);
                        continue;
                    }

                    if (index is not null && index.FindExtrudedRange(sample.CanonicalId, out int eStart, out int eCount) && eCount > 0)
                    {
                        int extIdx = index.GetIdSortedExtrudedIndex(eStart);
                        ref readonly ResidentExtrudedSlice slice = ref index.GetExtrudedSlice(extIdx);
                        double e = centreE + slice.CentreEastOffset;
                        double n = centreN + slice.CentreNorthOffset;
                        dest[written++] = new SmokeCandidate(
                            cx, cy, slice.SubSector, e, n, slice.BaseY, slice.BodyTop,
                            sample.Flags.Stage, sample.Flags.Fire, sample.CanonicalId, IsLandmark: false);
                        continue;
                    }

                    if (sample.HasLocalSubSector)
                    {
                        int sx = sample.SubSector & 0x0F;
                        int sy = (sample.SubSector >> 4) & 0x0F;
                        double e = originE + (sx + 0.5) * WorldDestructionState.SubSectorSizeMeters;
                        double n = originN + (sy + 0.5) * WorldDestructionState.SubSectorSizeMeters;
                        double g = _map.HeightAt(e, n);
                        dest[written++] = new SmokeCandidate(
                            cx, cy, sample.SubSector, e, n, g, 8.0f,
                            sample.Flags.Stage, sample.Flags.Fire, sample.CanonicalId, IsLandmark: false);
                    }
                }
            }
        }

        if (_destructionState.LandmarkRevision > 0)
        {
            for (int i = 0; i < _landmarks.Count && written < dest.Length; i++)
            {
                Landmark lm = _landmarks[i];
                if (DestructionConfig.IsBridgeOrDamKind(lm.Kind))
                {
                    continue;
                }

                BuildingDamageFlags lmFlags = _destructionState.GetLandmarkFlags(lm.Key);
                if (lmFlags.Fire != FireState.ActiveFire && lmFlags.Fire != FireState.Smouldering)
                {
                    continue;
                }

                double de = lm.Centre.X - focusEastM;
                double dn = lm.Centre.Y - focusNorthM;
                if (de * de + dn * dn > maxRangeSq)
                {
                    continue;
                }

                double g = _map.HeightAt(lm.Centre.X, lm.Centre.Y);
                float topH = lmFlags.Stage == DamageStage.Rubble ? 3.0f : MathF.Max(6.0f, lm.Height * 0.72f);
                dest[written++] = new SmokeCandidate(
                    0, 0, 0, lm.Centre.X, lm.Centre.Y, g, topH,
                    lmFlags.Stage, lmFlags.Fire, lm.Key, IsLandmark: true);
            }
        }

        return written;
    }

    private bool HasAnyBlockDamage(int blockX, int blockY)
    {
        if (_destructionSync is not null
            && _destructionSync.BlockSummaries.ContainsKey(StructureIdentity.PackCellKey(blockX, blockY)))
        {
            return true;
        }

        return _destructionState is not null && _destructionState.HasAnyCellDamageInBlock(blockX, blockY);
    }

    private bool ProcessDirtyBlockQueue(long frameStart, double budgetMs)
    {
        if (_dirtyBlockQueue.Count == 0 || (_destructionState is null && _destructionSync is null))
        {
            return false;
        }

        _blockMaskScratch ??= new byte[StructureBlockDamageMask.MaskByteCount];
        _blockSampleScratch ??= new CellBuildingDamageSample[WorldDestructionState.DefaultMaxTrackedPerCell];

        bool didWork = false;
        while (_dirtyBlockQueue.Count > 0)
        {
            if (Elapsed(frameStart) >= budgetMs)
            {
                break;
            }

            (int bx, int by, long key) = _dirtyBlockQueue.Dequeue();
            _dirtyBlockSet.Remove(key);

            if (!_resident.TryGetValue(key, out Resident? resident) || resident.BlockBatches is null)
            {
                continue;
            }

            for (int b = 0; b < resident.BlockBatches.Count; b++)
            {
                ApplyBlockBatchDamage(resident.BlockBatches[b], bx, by);
                didWork = true;
            }
        }

        return didWork;
    }

    private void ApplyBlockBatchDamage(BlockGeometryBatch batch, int blockX, int blockY)
    {
        NetStructureBlockSummary summary = default;
        bool hasSummary = _destructionSync is not null
            && _destructionSync.BlockSummaries.TryGetValue(
                StructureIdentity.PackCellKey(blockX, blockY), out summary);

        // Collect exact resident building damage footprints from loaded 2 km cells inside this block.
        _residentBlockDamageScratch.Clear();
        double blockOriginE = blockX * _blockSize;
        double blockOriginN = blockY * _blockSize;
        int baseCx = blockX * 4;
        int baseCy = blockY * 4;
        if (_destructionState is not null)
        {
            for (int ly = 0; ly < 4; ly++)
            {
                for (int lx = 0; lx < 4; lx++)
                {
                    int cx = baseCx + lx;
                    int cy = baseCy + ly;
                    if (_destructionState.GetCellRevision(cx, cy) == 0)
                    {
                        continue;
                    }

                    long cellKey = Key(Kind.Cell, cx, cy);
                    if (!_resident.TryGetValue(cellKey, out Resident? cellRes) || cellRes.Batches is null)
                    {
                        continue;
                    }

                    int sampleCount = _destructionState.CopyCellBuildingDamageSamples(cx, cy, _blockSampleScratch!);
                    if (sampleCount == 0)
                    {
                        continue;
                    }

                    double cellCentreE = cx * _cellSize + _cellSize * 0.5;
                    double cellCentreN = cy * _cellSize + _cellSize * 0.5;
                    for (int cb = 0; cb < cellRes.Batches.Count; cb++)
                    {
                        CellGeometryBatch cellBatch = cellRes.Batches[cb];
                        StructureCellDamageIndex? idx = cellBatch.DamageIndex;
                        if (idx is null)
                        {
                            continue;
                        }

                        for (int i = 0; i < sampleCount; i++)
                        {
                            CellBuildingDamageSample sample = _blockSampleScratch![i];
                            if (sample.Flags.Stage == DamageStage.Intact)
                            {
                                continue;
                            }

                            if (idx.FindRecordRange(sample.CanonicalId, out int rStart, out int rCount) && rCount > 0)
                            {
                                int recIdx = idx.GetIdSortedRecordIndex(rStart);
                                ref readonly ResidentRecordRef rec = ref idx.GetRecord(recIdx);
                                if (!rec.IsSkipped)
                                {
                                    idx.GetRecordState(recIdx, out DamageStage st, out _, out DamagedMeshKind oKind, out int oSlot);
                                    Vector3 origin;
                                    if (st >= DamageStage.Gutted && oKind != DamagedMeshKind.None && oSlot >= 0
                                        && cellBatch.Overlays[(int)oKind] is { } layer && oSlot < layer.Count)
                                    {
                                        ReadBufferInstance(layer.Buffer, oSlot * FloatsPerInstance,
                                            out _, out _, out _, out origin, out _);
                                    }
                                    else
                                    {
                                        ReadBufferInstance(cellBatch.RoofBuffers[rec.Roof], rec.Slot * FloatsPerInstance,
                                            out _, out _, out _, out origin, out _);
                                    }

                                    float eInBlock = (float)(cellCentreE + origin.X - blockOriginE);
                                    float nInBlock = (float)(cellCentreN - origin.Z - blockOriginN);
                                    _residentBlockDamageScratch.Add(new ResidentBlockBuildingDamage(
                                        eInBlock, nInBlock, 12.0f, sample.Flags.Stage));
                                }
                            }
                            else if (idx.FindExtrudedRange(sample.CanonicalId, out int eStart, out int eCount) && eCount > 0)
                            {
                                ref readonly ResidentExtrudedSlice slice = ref idx.GetExtrudedSlice(
                                    idx.GetIdSortedExtrudedIndex(eStart));
                                float eInBlock = (float)(cellCentreE + slice.CentreEastOffset - blockOriginE);
                                float nInBlock = (float)(cellCentreN + slice.CentreNorthOffset - blockOriginN);
                                float rad = MathF.Max(slice.Length, slice.Width) * 0.5f;
                                _residentBlockDamageScratch.Add(new ResidentBlockBuildingDamage(
                                    eInBlock, nInBlock, rad, sample.Flags.Stage));
                            }
                        }
                    }
                }
            }
        }

        ReadOnlySpan<ResidentBlockBuildingDamage> residentSpan =
            System.Runtime.InteropServices.CollectionsMarshal.AsSpan(_residentBlockDamageScratch);
        bool hasMask = StructureBlockDamageMask.RasterizeBlockMask(
            blockX,
            blockY,
            _destructionState,
            in summary,
            hasSummary,
            residentSpan,
            _blockMaskScratch!,
            _blockSampleScratch!);

        if (hasMask)
        {
            PrepareBlockMaskSmoothBlend(batch, blockX, blockY);
            batch.MaskBytes ??= new byte[StructureBlockDamageMask.MaskByteCount];
            Buffer.BlockCopy(_blockMaskScratch!, 0, batch.MaskBytes, 0, StructureBlockDamageMask.MaskByteCount);
            if (batch.MaskImage is null)
            {
                batch.MaskImage = Image.CreateFromData(
                    StructureBlockDamageMask.MaskSize,
                    StructureBlockDamageMask.MaskSize,
                    useMipmaps: false,
                    Image.Format.R8,
                    batch.MaskBytes);
                batch.MaskTexture = ImageTexture.CreateFromImage(batch.MaskImage);
                batch.DamagedMaterial = (ShaderMaterial)batch.Palette.BakedMaterial.Duplicate();
                batch.DamagedMaterial.SetShaderParameter("has_damage_mask", true);
                batch.DamagedMaterial.SetShaderParameter("block_damage_mask", batch.MaskTexture);
                for (int i = 0; i < batch.BlockMeshInstances.Count; i++)
                {
                    batch.BlockMeshInstances[i].MaterialOverride = batch.DamagedMaterial;
                }
            }
            else
            {
                batch.MaskImage.SetData(
                    StructureBlockDamageMask.MaskSize,
                    StructureBlockDamageMask.MaskSize,
                    useMipmaps: false,
                    Image.Format.R8,
                    batch.MaskBytes);
                batch.MaskTexture!.Update(batch.MaskImage);
            }

            ApplyBlockMaskSmoothBlendUniforms(batch);
            batch.HasMaskApplied = true;
        }

        // Hide any destroyed L2 church towers inside this 8 km block (bulk upload, never SetInstanceTransform).
        Span<bool> dirtyTowerRoofs = stackalloc bool[StructureCell.RoofCount];
        for (int i = 0; i < batch.Towers.Count; i++)
        {
            BlockTowerRef tower = batch.Towers[i];
            if (tower.Hidden)
            {
                continue;
            }

            if (StructureBlockDamageMask.IsL2ChurchTowerDestroyed(
                    blockX, blockY, tower.CanonicalId,
                    tower.EastInBlockM, tower.NorthInBlockM,
                    _destructionState, in summary, hasSummary))
            {
                TryTriggerL2TowerCollapse(batch, blockX, blockY, tower);
                int o = tower.Slot * FloatsPerInstance;
                Array.Clear(batch.RoofBuffers[tower.Roof], o, 12);
                dirtyTowerRoofs[tower.Roof] = true;
                tower.Hidden = true;
            }
        }
        for (int r = 0; r < StructureCell.RoofCount; r++)
        {
            if (dirtyTowerRoofs[r] && batch.RoofInstances[r]?.Multimesh is { } mm)
            {
                RenderingServer.MultimeshSetBuffer(mm.GetRid(), batch.RoofBuffers[r]);
            }
        }

        if (hasSummary)
        {
            batch.AppliedSummaryRev = summary.BlockRev;
        }
    }

    private bool ProcessDirtyDamageQueue(long frameStart, double budgetMs)
    {
        if (_destructionState is null || _dirtyDamageQueue.Count == 0)
        {
            return false;
        }

        _wireScratch ??= new BuildingWireEntry[WorldDestructionState.DefaultMaxTrackedPerCell];
        _razedSectorScratch ??= new int[RazedSectorMask.SectorCount];

        bool didWork = false;
        while (_dirtyDamageQueue.Count > 0)
        {
            if (Elapsed(frameStart) >= budgetMs)
            {
                break;
            }

            (int cellX, int cellY, long key) = _dirtyDamageQueue.Peek();
            if (!_resident.TryGetValue(key, out Resident? resident) || resident.Batches is null)
            {
                _dirtyDamageQueue.Dequeue();
                _dirtyDamageSet.Remove(key);
                continue;
            }

            bool allBatchesDone = true;
            for (int b = 0; b < resident.Batches.Count; b++)
            {
                CellGeometryBatch batch = resident.Batches[b];
                if (!ApplyCellBatchDamage(resident, batch, cellX, cellY, frameStart, budgetMs, ref didWork))
                {
                    allBatchesDone = false;
                    break;
                }
            }

            if (!allBatchesDone)
            {
                break;
            }

            _dirtyDamageQueue.Dequeue();
            _dirtyDamageSet.Remove(key);

            // Re-check in case CellUpdated arrived while this cell was partially in flight.
            uint latestRev = _destructionState.GetCellRevision(cellX, cellY);
            RazedSectorMask latestMask = _destructionState.GetRazedMask(cellX, cellY);
            for (int b = 0; b < resident.Batches.Count; b++)
            {
                CellGeometryBatch batch = resident.Batches[b];
                if (batch.AppliedRevision != latestRev || !batch.AppliedRazedMask.Equals(latestMask))
                {
                    EnqueueDirtyCell(cellX, cellY, key);
                    break;
                }
            }
        }

        return didWork;
    }

    /// <summary>
    /// Visual review helper invoked only when <c>--destruction-visual-proof</c> is passed:
    /// seeds Caen landmark damage states (procedural castle/church/abbey + authored GLB) and
    /// bombed Caen sector masks so L2 8 km blocks and pooled smoke render even from distant views.
    /// </summary>
    private void ApplyVisualProofLandmarksAndBlocks()
    {
        if (_destructionState is null)
        {
            return;
        }

        var lmEntries = new List<BuildingWireEntry>();
        for (int i = 0; i < _landmarks.Count; i++)
        {
            Landmark lm = _landmarks[i];
            BuildingDamageFlags? flags = lm.Id switch
            {
                "caen-castle" => new BuildingDamageFlags(DamageStage.Gutted, FireState.ActiveFire, 1),
                "eglise-saint-pierre-caen" => new BuildingDamageFlags(DamageStage.Rubble, FireState.Smouldering, 0),
                "abbaye-aux-dames" => new BuildingDamageFlags(DamageStage.Gutted, FireState.ActiveFire, 2),
                "abbaye-aux-hommes" => new BuildingDamageFlags(DamageStage.Light, FireState.Smouldering, 0),
                _ => null,
            };

            if (flags is { } f)
            {
                lmEntries.Add(new BuildingWireEntry(lm.Key, f));
            }
        }

        if (lmEntries.Count > 0)
        {
            _destructionState.ApplyWireLandmarks(1U, isFullSnapshot: true,
                System.Runtime.InteropServices.CollectionsMarshal.AsSpan(lmEntries));
        }

        // Seed bombed Caen L2 swath in cell (0, -3) and cell (0, -2) around castle/abbey
        // so distant L2 views (8-12 km away) show the 256x256 R8 mask before L0/L1 cells load.
        var mask03 = default(RazedSectorMask);
        for (int sy = 10; sy <= 15; sy++)
        {
            for (int sx = 4; sx <= 14; sx++)
            {
                mask03.Set(sx, sy);
            }
        }
        _destructionState.ApplyWireCellFull(0, -3, 1U, in mask03, ReadOnlySpan<BuildingWireEntry>.Empty);

        var mask02 = default(RazedSectorMask);
        for (int sy = 0; sy <= 4; sy++)
        {
            for (int sx = 3; sx <= 13; sx++)
            {
                mask02.Set(sx, sy);
            }
        }
        _destructionState.ApplyWireCellFull(0, -2, 1U, in mask02, ReadOnlySpan<BuildingWireEntry>.Empty);
    }

    /// <summary>
    /// Visual review helper invoked only when <c>--destruction-visual-proof</c> is passed:
    /// paints side-by-side Intact, Light, Gutted (including RuinedTower), and Rubble bands
    /// across downtown Caen cell (0, -3) using the real <see cref="WorldDestructionState"/>
    /// wire-apply path, plus active WWII fire/smoke clusters.
    /// </summary>
    private void ApplyVisualProofPattern(StructureCell.Data data, int cellX, int cellY)
    {
        if (_destructionState is null)
        {
            return;
        }

        var entries = new List<BuildingWireEntry>();
        var seen = new HashSet<ulong>();
        int fireClusterCount = 0;
        foreach (StructureCell.Record rec in data.Records)
        {
            if (rec.North < 1380.0f || rec.North > 1920.0f || rec.East < 980.0f || rec.East >= 1250.0f)
            {
                continue;
            }

            ulong id = StructureIdentity.CanonicalId(in rec);
            if (!seen.Add(id))
            {
                continue;
            }

            // Downtown Caen band around church tower (1064, 1658):
            //   east < 980            -> Intact (control)
            //   980 <= east < 1045    -> Light scorch
            //   1045 <= east < 1125   -> GuttedShell + RuinedTower
            //   1125 <= east < 1250   -> RubbleMound
            //   east >= 1250          -> 125 m RazedSectorMask
            DamageStage stage = rec.East < 1045.0f ? DamageStage.Light
                : rec.East < 1125.0f ? DamageStage.Gutted
                : DamageStage.Rubble;

            FireState fire = FireState.BurnedOut;
            if (stage == DamageStage.Gutted && rec.North >= 1500.0f && rec.North < 1625.0f && fireClusterCount < 7)
            {
                fire = FireState.ActiveFire;
                fireClusterCount++;
            }
            else if (stage == DamageStage.Gutted && (id & 15UL) == 3UL)
            {
                fire = FireState.ActiveFire;
            }
            else if (stage == DamageStage.Rubble && (id & 31UL) == 5UL)
            {
                fire = FireState.Smouldering;
            }

            if (entries.Count < WorldDestructionState.DefaultMaxTrackedPerCell)
            {
                entries.Add(new BuildingWireEntry(id,
                    new BuildingDamageFlags(stage, fire, (byte)(id & 3UL))));
            }
        }

        foreach (StructureCell.Mesh mesh in data.Meshes)
        {
            int pts = mesh.Points.Length / 2;
            if (pts == 0) continue;
            float ce = 0.0f, cn = 0.0f;
            for (int i = 0; i < pts; i++)
            {
                ce += mesh.Points[i * 2];
                cn += mesh.Points[i * 2 + 1];
            }
            ce /= pts;
            cn /= pts;
            if (cn < 1380.0f || cn > 1920.0f || ce < 980.0f || ce >= 1250.0f)
            {
                continue;
            }

            ulong id = StructureIdentity.CanonicalId(mesh);
            if (!seen.Add(id))
            {
                continue;
            }

            DamageStage stage = ce < 1045.0f ? DamageStage.Light
                : ce < 1125.0f ? DamageStage.Gutted
                : DamageStage.Rubble;
            FireState fire = stage == DamageStage.Gutted && (id & 7UL) == 1UL
                ? FireState.ActiveFire
                : FireState.BurnedOut;

            if (entries.Count < WorldDestructionState.DefaultMaxTrackedPerCell)
            {
                entries.Add(new BuildingWireEntry(id,
                    new BuildingDamageFlags(stage, fire, (byte)(id & 3UL))));
            }
        }

        var razedMask = default(RazedSectorMask);
        for (int sy = 12; sy <= 14; sy++)
        {
            for (int sx = 10; sx <= 13; sx++)
            {
                razedMask.Set(sx, sy);
            }
        }
        if (entries.Count > 0)
        {
            _destructionState.ApplyWireCellFull(cellX, cellY, 2U, in razedMask,
                System.Runtime.InteropServices.CollectionsMarshal.AsSpan(entries));
        }
    }

}
