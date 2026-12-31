using System.Collections.Generic;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class DeferredTextureRetirerTests
{
    private sealed class FakeOwner(int initialRefs)
    {
        public int Refs { get; set; } = initialRefs;
        public bool NativeDisposed { get; private set; }

        public bool TryRelease()
        {
            if (NativeDisposed)
            {
                return true;
            }

            if (Refs > 1)
            {
                return false;
            }

            NativeDisposed = true;
            return true;
        }
    }

    private static readonly Func<FakeOwner, bool> TryReleaseOwner = static owner => owner.TryRelease();
    private static readonly Action<List<int>, int> RecordFree = static (list, rid) => list.Add(rid);

    [Fact]
    public void KeepsOwnerAndGpuResourceAliveWhileExternallyReferenced()
    {
        var retirer = new DeferredTextureRetirer<FakeOwner, int>(graceFrames: 6);
        var owner = new FakeOwner(initialRefs: 3); // wrapper + 2 terrain materials
        var freed = new List<int>();

        retirer.Enqueue(owner, resource: 42);

        for (int frame = 0; frame < 30; frame++)
        {
            retirer.Step(freed, TryReleaseOwner, RecordFree);
        }

        Assert.False(owner.NativeDisposed);
        Assert.Empty(freed);
        Assert.Equal(1, retirer.PendingCount);

        // Once both materials drop their refs, native owner disposes cleanly and grace starts.
        owner.Refs = 1;
        retirer.Step(freed, TryReleaseOwner, RecordFree);
        Assert.True(owner.NativeDisposed);
        Assert.Empty(freed);

        for (int i = 0; i < 5; i++)
        {
            retirer.Step(freed, TryReleaseOwner, RecordFree);
            Assert.Empty(freed);
        }

        // On the 6th frame after native release, the GPU RID is freed.
        retirer.Step(freed, TryReleaseOwner, RecordFree);
        Assert.Equal([42], freed);
        Assert.Equal(0, retirer.PendingCount);
    }

    [Fact]
    public void WaitsFullGraceWindowWhenUnownedOrAlreadyAtSingleRef()
    {
        var retirer = new DeferredTextureRetirer<FakeOwner, int>(graceFrames: 6);
        var owner = new FakeOwner(initialRefs: 1);
        var freed = new List<int>();

        retirer.Enqueue(owner: null, resource: 7);
        retirer.Enqueue(owner, resource: 8);

        for (int i = 0; i < 6; i++)
        {
            retirer.Step(freed, TryReleaseOwner, RecordFree);
            Assert.Empty(freed);
        }

        Assert.True(owner.NativeDisposed);
        retirer.Step(freed, TryReleaseOwner, RecordFree);
        Assert.Equal(2, freed.Count);
        Assert.Contains(7, freed);
        Assert.Contains(8, freed);
        Assert.Equal(0, retirer.PendingCount);
    }

    [Fact]
    public void TracksMultipleResourcesIndependently()
    {
        var retirer = new DeferredTextureRetirer<FakeOwner, int>(graceFrames: 2);
        var owner1 = new FakeOwner(initialRefs: 2);
        var owner2 = new FakeOwner(initialRefs: 2);
        var freed = new List<int>();

        retirer.Enqueue(owner1, resource: 10);
        retirer.Enqueue(owner2, resource: 20);

        retirer.Step(freed, TryReleaseOwner, RecordFree);
        Assert.Empty(freed);

        owner1.Refs = 1;
        retirer.Step(freed, TryReleaseOwner, RecordFree); // releases owner1, starts +2 grace
        Assert.True(owner1.NativeDisposed);
        Assert.False(owner2.NativeDisposed);
        retirer.Step(freed, TryReleaseOwner, RecordFree); // +1
        Assert.Empty(freed);

        retirer.Step(freed, TryReleaseOwner, RecordFree); // +2 -> frees 10
        Assert.Equal([10], freed);
        Assert.Equal(1, retirer.PendingCount);

        owner2.Refs = 1;
        retirer.Step(freed, TryReleaseOwner, RecordFree);
        retirer.Step(freed, TryReleaseOwner, RecordFree);
        Assert.Equal([10], freed);

        retirer.Step(freed, TryReleaseOwner, RecordFree);
        Assert.Equal([10, 20], freed);
        Assert.Equal(0, retirer.PendingCount);
    }

    [Fact]
    public void SteadyStateStepAllocatesZeroBytes()
    {
        var retirer = new DeferredTextureRetirer<FakeOwner, int>(graceFrames: 6);
        var owner = new FakeOwner(initialRefs: 2);
        var freed = new List<int>();

        long emptyAlloc = AllocationProbe.MinAllocatedBytes(() => retirer.Step(freed, TryReleaseOwner, RecordFree));
        Assert.Equal(0L, emptyAlloc);

        retirer.Enqueue(owner, resource: 1);
        retirer.Step(freed, TryReleaseOwner, RecordFree); // drains incoming once into internal list

        long pendingAlloc = AllocationProbe.MinAllocatedBytes(() => retirer.Step(freed, TryReleaseOwner, RecordFree));
        Assert.Equal(0L, pendingAlloc);
    }

    [Fact]
    public void FlushDeadReleasesOnlyUnreferencedOwnersImmediately()
    {
        var retirer = new DeferredTextureRetirer<FakeOwner, int>(graceFrames: 6);
        var busyOwner = new FakeOwner(initialRefs: 2);
        var freeOwner = new FakeOwner(initialRefs: 1);
        var freed = new List<int>();

        retirer.Enqueue(busyOwner, resource: 1);
        retirer.Enqueue(freeOwner, resource: 2);
        retirer.Enqueue(owner: null, resource: 3);

        retirer.FlushDead(freed, TryReleaseOwner, RecordFree);
        Assert.False(busyOwner.NativeDisposed);
        Assert.True(freeOwner.NativeDisposed);
        Assert.Equal(2, freed.Count);
        Assert.Contains(2, freed);
        Assert.Contains(3, freed);
        Assert.DoesNotContain(1, freed);
        Assert.Equal(1, retirer.PendingCount);
    }
}
