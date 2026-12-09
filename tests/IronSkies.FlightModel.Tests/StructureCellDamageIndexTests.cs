using System;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class StructureCellDamageIndexTests
{
    [Fact]
    public void FindRecordRange_GroupsMultiPartCanonicalBuildingsAndKeepsChurchTowerSeparate()
    {
        ulong naveId = StructureIdentity.CanonicalId((100UL << 3) | 0UL, 0);
        ulong towerId = StructureIdentity.CanonicalId((100UL << 3) | 7UL, 0);
        ulong procId = StructureIdentity.CanonicalId((1UL << 63) | 0x1234567UL, StructureCell.FlagProcedural);

        var records = new[]
        {
            new ResidentRecordRef(towerId, slot: 0, roof: (byte)StructureCell.Roof.Spire, subSector: 10, archetype: 8,
                flags: ResidentRecordRef.FlagChurchTower),
            new ResidentRecordRef(naveId, slot: 3, roof: (byte)StructureCell.Roof.Gable, subSector: 10, archetype: 6),
            new ResidentRecordRef(procId, slot: 1, roof: (byte)StructureCell.Roof.Flat, subSector: 25, archetype: 0),
            new ResidentRecordRef(naveId, slot: 2, roof: (byte)StructureCell.Roof.Hip, subSector: 10, archetype: 6),
            new ResidentRecordRef(naveId, slot: 7, roof: (byte)StructureCell.Roof.Gable, subSector: 10, archetype: 6),
        };

        var index = new StructureCellDamageIndex(records, Array.Empty<ResidentExtrudedSlice>());

        Assert.True(index.FindRecordRange(naveId, out int naveStart, out int naveCount));
        Assert.Equal(3, naveCount);
        int[] foundSlots = new int[naveCount];
        for (int i = 0; i < naveCount; i++)
        {
            int idx = index.GetIdSortedRecordIndex(naveStart + i);
            Assert.Equal(naveId, index.GetRecord(idx).CanonicalId);
            foundSlots[i] = index.GetRecord(idx).Slot;
        }
        Array.Sort(foundSlots);
        Assert.Equal(new[] { 2, 3, 7 }, foundSlots);

        Assert.True(index.FindRecordRange(towerId, out int towerStart, out int towerCount));
        Assert.Equal(1, towerCount);
        Assert.True(index.GetRecord(index.GetIdSortedRecordIndex(towerStart)).IsChurchTower);

        Assert.True(index.FindRecordRange(procId, out int procStart, out int procCount));
        Assert.Equal(1, procCount);
        Assert.Equal(procId, index.GetRecord(index.GetIdSortedRecordIndex(procStart)).CanonicalId);

        Assert.False(index.FindRecordRange(999999UL, out _, out int missingCount));
        Assert.Equal(0, missingCount);
    }

    [Fact]
    public void SubSectorBucketsAndNewlyRazedEnumeration_CoverAllRecordsInSubSector()
    {
        var records = new[]
        {
            new ResidentRecordRef(800UL, 0, 1, subSector: 0, archetype: 0),
            new ResidentRecordRef(808UL, 1, 1, subSector: 42, archetype: 1),
            new ResidentRecordRef(816UL, 2, 2, subSector: 42, archetype: 1),
            new ResidentRecordRef(824UL, 3, 2, subSector: 255, archetype: 2),
        };

        var index = new StructureCellDamageIndex(records, Array.Empty<ResidentExtrudedSlice>());

        index.GetSubSectorRange(42, out int s42Start, out int s42Count);
        Assert.Equal(2, s42Count);
        for (int i = 0; i < s42Count; i++)
        {
            ref readonly ResidentRecordRef r = ref index.GetRecord(index.GetSubSectorRecordIndex(s42Start + i));
            Assert.Equal(42, r.SubSector);
        }

        index.GetSubSectorRange(100, out _, out int emptyCount);
        Assert.Equal(0, emptyCount);

        var targetMask = default(RazedSectorMask);
        targetMask.Set(42);
        targetMask.Set(255);

        Span<int> newlyRazed = stackalloc int[RazedSectorMask.SectorCount];
        int count = index.CollectNewlyRazedSubSectors(in targetMask, newlyRazed);
        Assert.Equal(2, count);
        Assert.Equal(42, newlyRazed[0]);
        Assert.Equal(255, newlyRazed[1]);

        index.AppliedRazedMask = targetMask;
        Assert.Equal(0, index.CollectNewlyRazedSubSectors(in targetMask, newlyRazed));
    }

    [Fact]
    public void ExtrudedSlicesAndOrientedBox2D_ResolveCorrectly()
    {
        // 20 m x 10 m rectangle rotated by 30 deg around (500, 700) in cell-local space.
        double angle = System.Math.PI / 6.0;
        double c = System.Math.Cos(angle), s = System.Math.Sin(angle);
        float[] pts = new float[8];
        (double u, double v)[] corners = { (-10, -5), (10, -5), (10, 5), (-10, 5) };
        for (int i = 0; i < 4; i++)
        {
            pts[i * 2] = (float)(500.0 + corners[i].u * c - corners[i].v * s);
            pts[i * 2 + 1] = (float)(700.0 + corners[i].u * s + corners[i].v * c);
        }

        StructureDestructionMapping.ComputeOrientedBox2D(
            pts, outerCount: 4,
            originEast: 0.0, originNorth: 0.0,
            centreEast: 1000.0, centreNorth: 1000.0,
            out float ce, out float cn, out float len, out float wid, out float yaw);

        Assert.InRange(ce, -500.01f, -499.99f);
        Assert.InRange(cn, -300.01f, -299.99f);
        Assert.InRange(len, 19.99f, 20.01f);
        Assert.InRange(wid, 9.99f, 10.01f);
        Assert.InRange(MathF.Abs(MathF.Cos(yaw - (float)angle)), 0.999f, 1.001f);

        ulong extId = 1234UL << 3;
        var slices = new[]
        {
            new ResidentExtrudedSlice(extId, 1, 100, 48, 12, 15, ce, cn, 10.0f, 12.0f, len, wid, yaw, 0xFFFFFFFFu),
            new ResidentExtrudedSlice(extId, 0, 47952, 48, 12, 15, ce, cn, 10.0f, 12.0f, len, wid, yaw, 0xFFFFFFFFu),
        };
        var index = new StructureCellDamageIndex(Array.Empty<ResidentRecordRef>(), slices);

        Assert.True(index.FindExtrudedRange(extId, out int start, out int count));
        Assert.Equal(2, count);
        Assert.Equal(0, index.GetExtrudedSlice(index.GetIdSortedExtrudedIndex(start)).SurfaceIndex);
        Assert.Equal(1, index.GetExtrudedSlice(index.GetIdSortedExtrudedIndex(start + 1)).SurfaceIndex);
    }

    [Fact]
    public void MappingHelpers_SelectExpectedMeshesAndScorchValues()
    {
        ulong genericId = (500UL << 3);
        ulong towerId = (500UL << 3) | 7UL;
        ulong procWithLow7 = (1UL << 63) | 7UL;

        Assert.Equal(0.0f, StructureDestructionMapping.ScorchFactor(BuildingDamageFlags.Intact));
        Assert.InRange(StructureDestructionMapping.ScorchFactor(new BuildingDamageFlags(DamageStage.Light)), 0.4f, 0.8f);
        Assert.True(StructureDestructionMapping.ScorchFactor(new BuildingDamageFlags(DamageStage.Rubble, FireState.ActiveFire))
            >= StructureDestructionMapping.ScorchFactor(new BuildingDamageFlags(DamageStage.Gutted)));

        Assert.Equal(DamagedMeshKind.None, StructureDestructionMapping.SelectDamagedMeshKind(DamageStage.Light, genericId));
        Assert.Equal(DamagedMeshKind.GuttedShell, StructureDestructionMapping.SelectDamagedMeshKind(DamageStage.Gutted, genericId));
        Assert.Equal(DamagedMeshKind.RuinedTower, StructureDestructionMapping.SelectDamagedMeshKind(DamageStage.Gutted, towerId));
        // Bit-63 procedural fill with random low 3 bits == 7 must NOT become a RuinedTower.
        Assert.Equal(DamagedMeshKind.GuttedShell, StructureDestructionMapping.SelectDamagedMeshKind(DamageStage.Gutted, procWithLow7));
        Assert.Equal(DamagedMeshKind.RubbleMound, StructureDestructionMapping.SelectDamagedMeshKind(DamageStage.Rubble, towerId));
    }

    [Fact]
    public void HotQueries_DoNotAllocate()
    {
        const int count = 512;
        var records = new ResidentRecordRef[count];
        for (int i = 0; i < count; i++)
        {
            records[i] = new ResidentRecordRef(
                canonicalId: ((ulong)(i + 1) << 3),
                slot: i,
                roof: (byte)(i % StructureCell.RoofCount),
                subSector: (byte)(i & 255),
                archetype: 0);
        }

        var slices = new[]
        {
            new ResidentExtrudedSlice(4000UL << 3, 0, 0, 36, 5, 1, 10f, 10f, 0f, 8f, 12f, 8f, 0f, 0xFFFFFFFFu),
        };
        var index = new StructureCellDamageIndex(records, slices);
        var targetMask = default(RazedSectorMask);
        targetMask.Set(17);
        targetMask.Set(99);
        float[] poly = { 0f, 0f, 12f, 0f, 12f, 8f, 0f, 8f };
        int[] razedScratch = new int[RazedSectorMask.SectorCount];

        // Warm JIT before probing.
        index.FindRecordRange(250UL << 3, out _, out _);
        index.FindExtrudedRange(4000UL << 3, out _, out _);
        index.GetSubSectorRange(17, out _, out _);
        index.CollectNewlyRazedSubSectors(in targetMask, razedScratch);
        StructureDestructionMapping.ComputeOrientedBox2D(poly, 4, 0, 0, 0, 0, out _, out _, out _, out _, out _);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int iter = 0; iter < 50; iter++)
            {
                index.FindRecordRange((ulong)((iter % count) + 1) << 3, out _, out _);
                index.FindExtrudedRange(4000UL << 3, out _, out _);
                index.GetSubSectorRange(iter & 255, out _, out _);
                index.CollectNewlyRazedSubSectors(in targetMask, razedScratch);
                StructureDestructionMapping.ComputeOrientedBox2D(poly, 4, 0, 0, 0, 0, out _, out _, out _, out _, out _);
            }
        });

        Assert.Equal(0L, allocated);
    }
}
