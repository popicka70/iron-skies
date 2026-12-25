using System;

namespace IronSkies.Game;

// One background collection right after the hand-off (specs 0094 and 0095).
//
// About 1,300 native resources of the loading are dropped only with the first frame, so CompactHeapForFlight
// is too early for them, and the next natural Gen2 comes minutes later, possibly in a fight, where releasing
// them all costs a frame of about 24 ms. In the first second of flight nobody notices it.
public sealed partial class Main
{
    private const double PostLoadCollectionMinSeconds = 0.5;
    private double _postLoadCollectionIn;

    // Headless runs have no such frame to protect, and --alloc-probe counts every collection.
    private void SchedulePostLoadCollection() =>
        _postLoadCollectionIn = _isHeadlessDisplay || _allocProbe ? 0.0 : PostLoadCollectionMinSeconds;

    private void TickPostLoadCollection(double delta)
    {
        if (_postLoadCollectionIn <= 0.0)
        {
            return;
        }

        _postLoadCollectionIn -= delta;
        if (_postLoadCollectionIn > 0.0)
        {
            return;
        }

        if (_airAsyncPreloadPending.Count > 0)
        {
            _postLoadCollectionIn = 1.0;
            return;
        }

        GC.Collect(2, GCCollectionMode.Forced, blocking: false);
    }
}
