namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Measures managed allocations of a hot-path loop on the current thread.
/// </summary>
/// <remarks>
/// A long loop can trigger tiered compilation (on-stack replacement) part-way through, and the
/// JIT's own bookkeeping is then charged to the measuring thread. That made the
/// <c>*_DoesNotAllocate</c> tests flaky under gate load (e.g. 7,920 B once in
/// <c>GearboxPower_DoesNotAllocate</c>). Code that really allocates does so on every pass, so the
/// smallest of a few measurements is still an honest check: a genuinely allocating hot path never
/// reports zero.
/// </remarks>
internal static class AllocationProbe
{
    /// <summary>Runs <paramref name="body"/> up to <paramref name="attempts"/> times and returns the
    /// smallest allocation (bytes) seen; stops early at zero.</summary>
    public static long MinAllocatedBytes(Action body, int attempts = 3) =>
        MinAllocatedBytes(null, body, attempts);

    /// <summary>Runs <paramref name="beforeAttempt"/> (unmeasured) then <paramref name="body"/>
    /// (measured) up to <paramref name="attempts"/> times and returns the smallest allocation
    /// (bytes) seen; stops early at zero.</summary>
    public static long MinAllocatedBytes(Action? beforeAttempt, Action body, int attempts = 3)
    {
        long best = long.MaxValue;
        for (int attempt = 0; attempt < attempts && best > 0; attempt++)
        {
            beforeAttempt?.Invoke();
            long before = GC.GetAllocatedBytesForCurrentThread();
            body();
            long allocated = GC.GetAllocatedBytesForCurrentThread() - before;
            if (allocated < best)
            {
                best = allocated;
            }
        }

        return best;
    }
}
