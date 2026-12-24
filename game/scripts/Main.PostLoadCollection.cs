using System;

namespace IronSkies.Game;

// One background collection once the flight has settled (spec 0094).
//
// Loading drops about 2,000 native resources only after the hand-off: some with the first frame, the
// rest when the last aircraft type is preloaded. CompactHeapForFlight is too early for them, and the next
// natural Gen2 comes minutes later, possibly in a fight, where releasing them all costs a frame of
// about 24 ms. Right after the preload that frame is one among many.
public sealed partial class Main
{
    private const double PostLoadCollectionMinSeconds = 5.0;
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
