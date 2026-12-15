namespace IronSkies.FlightModel.World;

/// <summary>
/// Preload eviction hysteresis for streamed detail height tiles (spec 0042).
/// Keeps already-resident tiles just outside the 3×3 active ring while the aircraft
/// manoeuvres near a tile edge, ignoring instantaneous turn heading so circling near
/// a boundary does not evict and re-decode the same tiles every turn.
/// </summary>
public static class DetailPreloadPolicy
{
    /// <summary>Distance from a focus-tile edge where next-ring tiles begin preloading.</summary>
    public const double DefaultPreloadMarginMeters = 8_000.0;

    /// <summary>Extra hysteresis buffer beyond <see cref="DefaultPreloadMarginMeters"/> before eviction.</summary>
    public const double DefaultEvictHysteresisMeters = 4_000.0;

    /// <summary>Combined edge distance inside which already-loaded preload tiles remain resident.</summary>
    public const double DefaultPreloadEvictMarginMeters =
        DefaultPreloadMarginMeters + DefaultEvictHysteresisMeters;

    /// <summary>Maximum non-desired preload tiles kept resident outside the 3×3 active ring.</summary>
    public const int DefaultMaxRetainedPreloadTiles = 6;

    /// <summary>
    /// True when a tile outside the 3×3 active ring belongs to the immediate edge band of
    /// (<paramref name="focusTileX"/>, <paramref name="focusTileY"/>) and the focus point is still
    /// within <paramref name="evictMarginMeters"/> of that edge.
    /// </summary>
    public static bool ShouldKeepPreloadTile(
        int tileX,
        int tileY,
        int focusTileX,
        int focusTileY,
        double focusEastMeters,
        double focusNorthMeters,
        double halfExtentMeters,
        double strideMeters,
        double evictMarginMeters = DefaultPreloadEvictMarginMeters)
    {
        if (focusTileX < 0 || focusTileY < 0 || !(strideMeters > 0.0) || !(evictMarginMeters >= 0.0))
        {
            return false;
        }

        int dx = tileX - focusTileX;
        int dy = tileY - focusTileY;
        double west = -halfExtentMeters + focusTileX * strideMeters;
        double north = halfExtentMeters - focusTileY * strideMeters;
        double east = west + strideMeters;
        double south = north - strideMeters;

        if (dx == 2 && System.Math.Abs(dy) <= 1 && (east - focusEastMeters) <= evictMarginMeters)
        {
            return true;
        }

        if (dx == -2 && System.Math.Abs(dy) <= 1 && (focusEastMeters - west) <= evictMarginMeters)
        {
            return true;
        }

        if (dy == -2 && System.Math.Abs(dx) <= 1 && (north - focusNorthMeters) <= evictMarginMeters)
        {
            return true;
        }

        if (dy == 2 && System.Math.Abs(dx) <= 1 && (focusNorthMeters - south) <= evictMarginMeters)
        {
            return true;
        }

        return false;
    }
}
