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
    private bool ApplyCellBatchDamage(
        Resident resident,
        CellGeometryBatch batch,
        int cellX,
        int cellY,
        long frameStart,
        double budgetMs,
        ref bool didWork)
    {
        uint targetRev = _destructionState!.GetCellRevision(cellX, cellY);
        RazedSectorMask targetMask = _destructionState.GetRazedMask(cellX, cellY);
        if (targetRev == batch.AppliedRevision && targetMask.Equals(batch.AppliedRazedMask))
        {
            return true;
        }

        if (batch.DamageIndex is null)
        {
            batch.DamageIndex = new StructureCellDamageIndex(batch.RawRecords, batch.ExtrudedSlices);
            didWork = true;
            if (Elapsed(frameStart) >= budgetMs)
            {
                return false;
            }
        }
        StructureCellDamageIndex index = batch.DamageIndex;

        Span<int> roofMutations = stackalloc int[StructureCell.RoofCount];
        Span<bool> furnitureDirty = stackalloc bool[BuildingRoofFurniturePlanner.KindCount];

        // Step A: Newly promoted 125 m razed sub-sectors (O(records in sub-sector)).
        if (!targetMask.Equals(batch.AppliedRazedMask))
        {
            int newlyRazedCount = index.CollectNewlyRazedSubSectors(in targetMask, _razedSectorScratch!);
            for (int p = batch.DirtyRazedPos; p < newlyRazedCount; p++)
            {
                int subSector = _razedSectorScratch![p];
                index.GetSubSectorRange(subSector, out int sStart, out int sCount);
                for (int k = batch.DirtyRazedRecordCursor; k < sCount; k++)
                {
                    int recIdx = index.GetSubSectorRecordIndex(sStart + k);
                    ulong id = index.GetRecord(recIdx).CanonicalId;
                    BuildingDamageFlags razedFlags = WorldDestructionState.RazedBuildingFlags(id);
                    ApplyRecordDamage(resident, batch, index, recIdx, razedFlags, roofMutations, furnitureDirty);
                    didWork = true;

                    if ((k & 3) == 3 && Elapsed(frameStart) >= budgetMs)
                    {
                        FlushBatchMutations(batch, roofMutations, furnitureDirty);
                        batch.DirtyRazedPos = p;
                        batch.DirtyRazedRecordCursor = k + 1;
                        return false;
                    }
                }

                batch.DirtyRazedRecordCursor = sCount;

                for (int e = batch.DirtyRazedExtrudedCursor; e < index.ExtrudedCount; e++)
                {
                    if (index.GetExtrudedSlice(e).SubSector == subSector)
                    {
                        ulong id = index.GetExtrudedSlice(e).CanonicalId;
                        BuildingDamageFlags razedFlags = WorldDestructionState.RazedBuildingFlags(id);
                        ApplyExtrudedDamage(resident, batch, index, e, razedFlags);
                        didWork = true;
                        if (Elapsed(frameStart) >= budgetMs)
                        {
                            FlushBatchMutations(batch, roofMutations, furnitureDirty);
                            batch.DirtyRazedPos = p;
                            batch.DirtyRazedExtrudedCursor = e + 1;
                            return false;
                        }
                    }
                }

                batch.DirtyRazedRecordCursor = 0;
                batch.DirtyRazedExtrudedCursor = 0;

                if (Elapsed(frameStart) >= budgetMs)
                {
                    FlushBatchMutations(batch, roofMutations, furnitureDirty);
                    batch.DirtyRazedPos = p + 1;
                    return false;
                }
            }

            batch.AppliedRazedMask = targetMask;
            batch.DirtyRazedPos = 0;
            batch.DirtyRazedRecordCursor = 0;
            batch.DirtyRazedExtrudedCursor = 0;
        }

        // Step B: Individual non-default tracked buildings in this cell.
        int wireCount = _destructionState.CopyCellWireEntries(cellX, cellY, _wireScratch!);
        for (int i = batch.DirtyWireCursor; i < wireCount; i++)
        {
            BuildingWireEntry entry = _wireScratch![i];
            if (index.FindRecordRange(entry.Id, out int rStart, out int rCount))
            {
                for (int r = 0; r < rCount; r++)
                {
                    int recIdx = index.GetIdSortedRecordIndex(rStart + r);
                    ApplyRecordDamage(resident, batch, index, recIdx, entry.Flags, roofMutations, furnitureDirty);
                    didWork = true;
                }
            }

            if (index.FindExtrudedRange(entry.Id, out int eStart, out int eCount))
            {
                for (int e = 0; e < eCount; e++)
                {
                    int extIdx = index.GetIdSortedExtrudedIndex(eStart + e);
                    ApplyExtrudedDamage(resident, batch, index, extIdx, entry.Flags);
                    didWork = true;
                }
            }

            if ((i & 3) == 3 && Elapsed(frameStart) >= budgetMs)
            {
                FlushBatchMutations(batch, roofMutations, furnitureDirty);
                batch.DirtyWireCursor = i + 1;
                return false;
            }
        }

        FlushBatchMutations(batch, roofMutations, furnitureDirty);
        batch.DirtyWireCursor = 0;
        batch.AppliedRevision = targetRev;

        StructureBlockDamageMask.CellToBlock(cellX, cellY, out int bx, out int by, out _, out _);
        long bKey = Key(Kind.Block, bx, by);
        if (_resident.ContainsKey(bKey))
        {
            EnqueueDirtyBlock(bx, by, bKey);
        }

        return true;
    }

    private static void FlushBatchMutations(
        CellGeometryBatch batch,
        Span<int> roofMutations,
        Span<bool> furnitureDirty)
    {
        // Always bulk-upload dirty roof, furniture, and overlay buffers via RenderingServer.MultimeshSetBuffer.
        // Calling MultiMesh.SetInstance* on buffer-backed MultiMeshes in Godot Forward+ triggers
        // _multimesh_make_local -> RD::buffer_get_data() (a 12-16 ms synchronous GPU readback stall).
        for (int r = 0; r < StructureCell.RoofCount; r++)
        {
            if (roofMutations[r] <= 0)
            {
                continue;
            }

            if (batch.RoofInstances[r] is { } inst && GodotObject.IsInstanceValid(inst) && inst.Multimesh is { } mm)
            {
                RenderingServer.MultimeshSetBuffer(mm.GetRid(), batch.RoofBuffers[r]);
            }
            roofMutations[r] = 0;
        }

        if (batch.FurnitureInstances is not null && batch.FurnitureBuffers is not null)
        {
            for (int k = 0; k < BuildingRoofFurniturePlanner.KindCount; k++)
            {
                if (!furnitureDirty[k])
                {
                    continue;
                }

                MultiMeshInstance3D? inst = batch.FurnitureInstances[k];
                float[]? buf = batch.FurnitureBuffers[k];
                if (inst is not null && GodotObject.IsInstanceValid(inst) && inst.Multimesh is { } mm && buf is not null)
                {
                    RenderingServer.MultimeshSetBuffer(mm.GetRid(), buf);
                }
                furnitureDirty[k] = false;
            }
        }

        for (int k = 0; k < batch.Overlays.Length; k++)
        {
            DamageOverlayLayer? layer = batch.Overlays[k];
            if (layer is null || !layer.Dirty)
            {
                continue;
            }

            RenderingServer.MultimeshSetBuffer(layer.MultiMeshRid, layer.Buffer);
            RenderingServer.MultimeshSetVisibleInstances(layer.MultiMeshRid, layer.Count);
            layer.Dirty = false;
        }
    }

    private void ApplyRecordDamage(
        Resident resident,
        CellGeometryBatch batch,
        StructureCellDamageIndex index,
        int recordIndex,
        BuildingDamageFlags flags,
        Span<int> roofMutations,
        Span<bool> furnitureDirty)
    {
        ref readonly ResidentRecordRef rec = ref index.GetRecord(recordIndex);
        if (rec.IsSkipped)
        {
            return;
        }

        DamageStage targetStage = flags.Stage;
        float scorchF = StructureDestructionMapping.ScorchFactor(flags);
        byte targetScorch = StructureDestructionMapping.QuantizeScorch(scorchF);
        index.GetRecordState(recordIndex, out DamageStage curStage, out byte curScorch,
            out DamagedMeshKind curKind, out int curOverlaySlot);
        if (targetStage < curStage)
        {
            targetStage = curStage;
        }

        if (targetStage == curStage && targetScorch == curScorch)
        {
            return;
        }

        if (targetStage == DamageStage.Intact)
        {
            return;
        }

        float[] roofBuffer = batch.RoofBuffers[rec.Roof];
        int o = rec.Slot * FloatsPerInstance;

        if (targetStage == DamageStage.Light)
        {
            roofBuffer[o + 17] = scorchF;
            roofMutations[rec.Roof]++;
            index.SetRecordState(recordIndex, DamageStage.Light, targetScorch, DamagedMeshKind.None, -1);
            return;
        }

        DamagedMeshKind targetKind = StructureDestructionMapping.SelectDamagedMeshKind(
            targetStage, rec.CanonicalId);

        if (curStage < DamageStage.Gutted)
        {
            ReadBufferInstance(roofBuffer, o, out Vector3 xAxis, out Vector3 yAxis, out Vector3 zAxis,
                out Vector3 origin, out Color colour);

            // Collapse intact instance in the roof MultiMesh.
            Array.Clear(roofBuffer, o, 12);
            roofMutations[rec.Roof]++;
            HideFurnitureForDestroyedRecord(batch, recordIndex, furnitureDirty);

            Transform3D overlayTransform = BuildDamagedTransform(
                xAxis, yAxis, zAxis, origin, targetKind, flags.BreachVariant,
                rec.Archetype, _destructionState!);
            int newSlot = AddOverlayInstance(
                resident, batch, targetKind, overlayTransform, colour, scorchF,
                isExtruded: false, itemIndex: recordIndex);
            index.SetRecordState(recordIndex, targetStage, targetScorch, targetKind, newSlot);
            TryTriggerInstancedBuildingCollapse(
                resident, batch, in rec, recordIndex, xAxis, yAxis, zAxis, origin, colour,
                targetKind, newSlot, scorchF);
            return;
        }

        if (curKind == targetKind && curOverlaySlot >= 0)
        {
            DamageOverlayLayer? layer = batch.Overlays[(int)curKind];
            if (layer is not null && curOverlaySlot < layer.Count)
            {
                int oo = curOverlaySlot * FloatsPerInstance;
                layer.Buffer[oo + 17] = scorchF;
                layer.Dirty = true;
                index.SetRecordState(recordIndex, targetStage, targetScorch, curKind, curOverlaySlot);
            }
            return;
        }

        // Gutted (GuttedShell / RuinedTower) -> Rubble (RubbleMound): migrate overlay slot.
        if (curKind != DamagedMeshKind.None && curOverlaySlot >= 0)
        {
            DamageOverlayLayer? oldLayer = batch.Overlays[(int)curKind];
            if (oldLayer is not null && curOverlaySlot < oldLayer.Count)
            {
                ReadBufferInstance(oldLayer.Buffer, curOverlaySlot * FloatsPerInstance,
                    out Vector3 xAxis, out Vector3 yAxis, out Vector3 zAxis,
                    out Vector3 origin, out Color colour);
                SwapRemoveOverlayInstance(batch, curKind, curOverlaySlot);
                Transform3D overlayTransform = BuildDamagedTransform(
                    xAxis, yAxis, zAxis, origin, targetKind, flags.BreachVariant,
                    rec.Archetype, _destructionState!);
                int newSlot = AddOverlayInstance(
                    resident, batch, targetKind, overlayTransform, colour, scorchF,
                    isExtruded: false, itemIndex: recordIndex);
                index.SetRecordState(recordIndex, targetStage, targetScorch, targetKind, newSlot);
            }
        }
    }

    private void ApplyExtrudedDamage(
        Resident resident,
        CellGeometryBatch batch,
        StructureCellDamageIndex index,
        int extrudedIndex,
        BuildingDamageFlags flags)
    {
        ref readonly ResidentExtrudedSlice slice = ref index.GetExtrudedSlice(extrudedIndex);
        DamageStage targetStage = flags.Stage;
        float scorchF = StructureDestructionMapping.ScorchFactor(flags);
        byte targetScorch = StructureDestructionMapping.QuantizeScorch(scorchF);
        index.GetExtrudedState(extrudedIndex, out DamageStage curStage, out byte curScorch,
            out DamagedMeshKind curKind, out int curOverlaySlot);
        if (targetStage < curStage)
        {
            targetStage = curStage;
        }

        if (targetStage == curStage && targetScorch == curScorch)
        {
            return;
        }

        if (targetStage == DamageStage.Intact)
        {
            return;
        }

        if (targetStage == DamageStage.Light)
        {
            if (slice.VertexCount > 0 && slice.SurfaceIndex < batch.ExtrudedInstances.Length
                && batch.ExtrudedUv is not null && batch.ExtrudedUv2 is not null && batch.ExtrudedColors is not null)
            {
                int globalStart = slice.SurfaceIndex * MaxVerticesPerSurface + slice.LocalVertexStart;
                for (int i = 0; i < slice.VertexCount; i++)
                {
                    Vector2 uv2 = batch.ExtrudedUv2[globalStart + i];
                    batch.ExtrudedUv2[globalStart + i] = new Vector2(uv2.X, scorchF);
                }

                if (batch.ExtrudedInstances[slice.SurfaceIndex].Mesh is ArrayMesh extMesh)
                {
                    byte[] attr = RentBuffer(slice.VertexCount * _attributeStride);
                    EncodeAttributes(batch.ExtrudedUv, batch.ExtrudedUv2, batch.ExtrudedColors,
                        globalStart, slice.VertexCount, attr);
                    RenderingServer.MeshSurfaceUpdateAttributeRegion(
                        extMesh.GetRid(), 0, slice.LocalVertexStart * _attributeStride, attr);
                    ReturnBuffer(attr);
                }
            }

            index.SetExtrudedState(extrudedIndex, DamageStage.Light, targetScorch, DamagedMeshKind.None, -1);
            return;
        }

        if (curStage < DamageStage.Gutted && slice.VertexCount > 0
            && slice.SurfaceIndex < batch.ExtrudedInstances.Length)
        {
            if (batch.ExtrudedInstances[slice.SurfaceIndex].Mesh is ArrayMesh extMesh)
            {
                byte[] zeroVerts = RentBuffer(slice.VertexCount * _vertexStride);
                Array.Clear(zeroVerts, 0, zeroVerts.Length);
                RenderingServer.MeshSurfaceUpdateVertexRegion(
                    extMesh.GetRid(), 0, slice.LocalVertexStart * _vertexStride, zeroVerts);
                ReturnBuffer(zeroVerts);
            }
        }

        // Only the primary slice (Length > 0) owns the overlay instance for multi-surface meshes.
        if (slice.Length <= 0.0f)
        {
            index.SetExtrudedState(extrudedIndex, targetStage, targetScorch, DamagedMeshKind.None, -1);
            return;
        }

        DamagedMeshKind targetKind = StructureDestructionMapping.SelectDamagedMeshKind(
            targetStage, slice.CanonicalId);

        if (curStage < DamageStage.Gutted)
        {
            Transform3D overlayTransform = BuildExtrudedDamagedTransform(
                slice.CentreEastOffset, slice.CentreNorthOffset, slice.BaseY, slice.BodyTop,
                slice.Length, slice.Width, slice.Yaw, targetKind, flags.BreachVariant,
                slice.Archetype, _destructionState!);
            Color colour = UnpackColor(slice.PackedColorRgba);
            int newSlot = AddOverlayInstance(
                resident, batch, targetKind, overlayTransform, colour, scorchF,
                isExtruded: true, itemIndex: extrudedIndex);
            index.SetExtrudedState(extrudedIndex, targetStage, targetScorch, targetKind, newSlot);
            TryTriggerExtrudedBuildingCollapse(
                resident, batch, in slice, extrudedIndex, colour, targetKind, newSlot, scorchF);
            return;
        }

        if (curKind == targetKind && curOverlaySlot >= 0)
        {
            DamageOverlayLayer? layer = batch.Overlays[(int)curKind];
            if (layer is not null && curOverlaySlot < layer.Count)
            {
                int oo = curOverlaySlot * FloatsPerInstance;
                layer.Buffer[oo + 17] = scorchF;
                layer.Dirty = true;
                index.SetExtrudedState(extrudedIndex, targetStage, targetScorch, curKind, curOverlaySlot);
            }
            return;
        }

        if (curKind != DamagedMeshKind.None && curOverlaySlot >= 0)
        {
            SwapRemoveOverlayInstance(batch, curKind, curOverlaySlot);
            Transform3D overlayTransform = BuildExtrudedDamagedTransform(
                slice.CentreEastOffset, slice.CentreNorthOffset, slice.BaseY, slice.BodyTop,
                slice.Length, slice.Width, slice.Yaw, targetKind, flags.BreachVariant,
                slice.Archetype, _destructionState!);
            Color colour = UnpackColor(slice.PackedColorRgba);
            int newSlot = AddOverlayInstance(
                resident, batch, targetKind, overlayTransform, colour, scorchF,
                isExtruded: true, itemIndex: extrudedIndex);
            index.SetExtrudedState(extrudedIndex, targetStage, targetScorch, targetKind, newSlot);
        }
    }

    private int AddOverlayInstance(
        Resident resident,
        CellGeometryBatch batch,
        DamagedMeshKind kind,
        Transform3D transform,
        Color colour,
        float scorch,
        bool isExtruded,
        int itemIndex)
    {
        DamageOverlayLayer? layer = batch.Overlays[(int)kind];
        if (layer is null)
        {
            const int initialCap = 16;
            Vector4 cellFade = CurrentBuildingFade(block: false);
            float cellRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
                EffectiveNearFadeEnd, (float)_cellSize, _currentAgl);
            batch.Fade = cellFade;
            batch.RangeEnd = cellRangeEnd;
            layer = CreateOverlayLayer(
                resident.Node, kind, initialCap, batch.Palette, cellFade, cellRangeEnd, resident.Shadows);
            resident.TrackedGeometries.Add(new TrackedGeometry(
                layer.Instance, VisibilityGroup.CellBuilding, (float)_cellSize, 0.0f,
                resident.Centre.X, resident.Centre.Y, (float)_cellSize * 0.70710678f,
                batch.Palette, OpaqueMaterialKind.None, isOpaque: false));
            batch.Overlays[(int)kind] = layer;
            resident.GeometryInstances++;
            ResidentGeometryInstances++;
            long bytes = (long)layer.Buffer.Length * sizeof(float);
            resident.Bytes += bytes;
        }

        int slot = layer.Count;
        if (slot >= layer.Capacity)
        {
            int newCap = layer.Capacity * 2;
            long oldBytes = (long)layer.Buffer.Length * sizeof(float);
            Array.Resize(ref layer.Buffer, newCap * FloatsPerInstance);
            Array.Resize(ref layer.Refs, newCap);
            layer.Capacity = newCap;
            resident.Bytes += (long)layer.Buffer.Length * sizeof(float) - oldBytes;

            WriteOverlayBufferSlot(layer.Buffer, slot, transform, colour, scorch);
            layer.Refs[slot] = new OverlayBackRef(isExtruded, itemIndex);
            layer.Count = slot + 1;

            layer.MultiMesh.InstanceCount = newCap;
            layer.Dirty = true;
        }
        else
        {
            WriteOverlayBufferSlot(layer.Buffer, slot, transform, colour, scorch);
            layer.Refs[slot] = new OverlayBackRef(isExtruded, itemIndex);
            layer.Count = slot + 1;
            layer.Dirty = true;
        }

        resident.Instances++;
        ResidentInstances++;
        long tri = _damagedKitTriangles[(int)kind];
        resident.TrianglesInstanced += tri;
        ResidentTrianglesInstanced += tri;
        return slot;
    }

    private static void SwapRemoveOverlayInstance(
        CellGeometryBatch batch,
        DamagedMeshKind kind,
        int slot)
    {
        DamageOverlayLayer? layer = batch.Overlays[(int)kind];
        if (layer is null || slot < 0 || slot >= layer.Count)
        {
            return;
        }

        int last = layer.Count - 1;
        if (slot != last)
        {
            int srcOff = last * FloatsPerInstance;
            int dstOff = slot * FloatsPerInstance;
            Array.Copy(layer.Buffer, srcOff, layer.Buffer, dstOff, FloatsPerInstance);
            OverlayBackRef moved = layer.Refs[last];
            layer.Refs[slot] = moved;
            if (batch.DamageIndex is { } index)
            {
                if (moved.IsExtruded)
                {
                    index.SetExtrudedOverlaySlot(moved.Index, slot);
                }
                else
                {
                    index.SetRecordOverlaySlot(moved.Index, slot);
                }
            }

            layer.Dirty = true;
        }

        layer.Count = last;
        layer.Dirty = true;
    }

    private DamageOverlayLayer CreateOverlayLayer(
        Node3D parent,
        DamagedMeshKind kind,
        int capacity,
        PaletteSet palette,
        Vector4 fade,
        float rangeEnd,
        bool shadows)
    {
        float halfCell = (float)(_cellSize * 0.5) + 120.0f;
        var overlayAabb = new Aabb(
            new Vector3(-halfCell, -300.0f, -halfCell),
            new Vector3(halfCell * 2.0f, 1500.0f, halfCell * 2.0f));
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            Mesh = _damagedKit[(int)kind],
            CustomAabb = overlayAabb,
            InstanceCount = capacity,
            VisibleInstanceCount = 0,
        };
        var buffer = new float[capacity * FloatsPerInstance];
        mm.Buffer = buffer;
        var instance = new MultiMeshInstance3D
        {
            Name = $"DamageOverlay_{kind}",
            Layers = VisualLayer,
            Multimesh = mm,
            CustomAabb = overlayAabb,
            MaterialOverride = palette.DamagedInstancedMaterial,
            CastShadow = shadows
                ? GeometryInstance3D.ShadowCastingSetting.On
                : GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            VisibilityRangeEnd = rangeEnd,
            VisibilityRangeEndMargin = 200.0f,
        };
        instance.SetInstanceShaderParameter(ParamFade, fade);
        parent.AddChild(instance);
        return new DamageOverlayLayer
        {
            MultiMesh = mm,
            MultiMeshRid = mm.GetRid(),
            Instance = instance,
            Buffer = buffer,
            Refs = new OverlayBackRef[capacity],
            Capacity = capacity,
            Count = 0,
            Dirty = false,
        };
    }

    private static int NextOverlayCapacity(int count)
    {
        int cap = 16;
        while (cap < count)
        {
            cap *= 2;
        }
        return cap;
    }

    private static void WriteOverlayBufferSlot(
        float[] buffer, int slot, Transform3D transform, Color colour, float scorch)
    {
        int o = slot * FloatsPerInstance;
        Vector3 x = transform.Basis.X;
        Vector3 y = transform.Basis.Y;
        Vector3 z = transform.Basis.Z;
        Vector3 p = transform.Origin;
        buffer[o + 0] = x.X; buffer[o + 1] = y.X; buffer[o + 2] = z.X; buffer[o + 3] = p.X;
        buffer[o + 4] = x.Y; buffer[o + 5] = y.Y; buffer[o + 6] = z.Y; buffer[o + 7] = p.Y;
        buffer[o + 8] = x.Z; buffer[o + 9] = y.Z; buffer[o + 10] = z.Z; buffer[o + 11] = p.Z;
        buffer[o + 12] = colour.R; buffer[o + 13] = colour.G; buffer[o + 14] = colour.B; buffer[o + 15] = colour.A;
        buffer[o + 16] = 0.0f; buffer[o + 17] = scorch; buffer[o + 18] = 0.0f; buffer[o + 19] = 0.0f;
    }

    private static void ReadBufferInstance(
        float[] buffer, int offset,
        out Vector3 xAxis, out Vector3 yAxis, out Vector3 zAxis,
        out Vector3 origin, out Color colour)
    {
        xAxis = new Vector3(buffer[offset + 0], buffer[offset + 4], buffer[offset + 8]);
        yAxis = new Vector3(buffer[offset + 1], buffer[offset + 5], buffer[offset + 9]);
        zAxis = new Vector3(buffer[offset + 2], buffer[offset + 6], buffer[offset + 10]);
        origin = new Vector3(buffer[offset + 3], buffer[offset + 7], buffer[offset + 11]);
        colour = new Color(buffer[offset + 12], buffer[offset + 13], buffer[offset + 14], buffer[offset + 15]);
    }

    private static Transform3D BuildDamagedTransform(
        Vector3 xAxis, Vector3 yAxis, Vector3 zAxis, Vector3 origin,
        DamagedMeshKind kind, byte breachVariant, byte archetype, WorldDestructionState state)
    {
        if (kind == DamagedMeshKind.GuttedShell || kind == DamagedMeshKind.RubbleMound)
        {
            if ((breachVariant & 1) != 0) xAxis = -xAxis;
            if ((breachVariant & 2) != 0) zAxis = -zAxis;
        }

        if (kind == DamagedMeshKind.RubbleMound)
        {
            float intactH = MathF.Abs(yAxis.Y);
            float rubbleH = (float)state.GetRubbleHeightM(archetype);
            float h = MathF.Max(0.8f, MathF.Min(intactH, rubbleH + 0.4f));
            yAxis = new Vector3(0.0f, h, 0.0f);
        }

        return new Transform3D(new Basis(xAxis, yAxis, zAxis), origin);
    }

    private static Transform3D BuildExtrudedDamagedTransform(
        float ce, float cn, float baseY, float bodyTop, float len, float wid, float yaw,
        DamagedMeshKind kind, byte breachVariant, byte archetype, WorldDestructionState state)
    {
        float c = MathF.Cos(yaw), s = MathF.Sin(yaw);
        var xAxis = new Vector3(c, 0.0f, -s) * len;
        var yAxis = new Vector3(0.0f, bodyTop, 0.0f);
        var zAxis = new Vector3(s, 0.0f, c) * wid;
        var origin = new Vector3(ce, baseY, -cn);
        return BuildDamagedTransform(xAxis, yAxis, zAxis, origin, kind, breachVariant, archetype, state);
    }

    private static uint PackColor(Color c)
    {
        uint r = (uint)Math.Clamp(c.R * 255.0, 0.0, 255.0);
        uint g = (uint)Math.Clamp(c.G * 255.0, 0.0, 255.0);
        uint b = (uint)Math.Clamp(c.B * 255.0, 0.0, 255.0);
        uint a = (uint)Math.Clamp(c.A * 255.0, 0.0, 255.0);
        return r | (g << 8) | (b << 16) | (a << 24);
    }

    private static Color UnpackColor(uint packed) =>
        new((packed & 0xFF) / 255.0f, ((packed >> 8) & 0xFF) / 255.0f,
            ((packed >> 16) & 0xFF) / 255.0f, ((packed >> 24) & 0xFF) / 255.0f);

}
