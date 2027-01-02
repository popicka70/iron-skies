using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Allocation-free query interface for <see cref="GeodeticBoundaryFeather"/>.
/// Implemented as a value-type struct at call sites so the JIT devirtualizes all
/// boundary checks with zero heap allocations.
/// </summary>
public interface IGeodeticBoundaryQuery
{
    bool HasPage(int west, int south);
    double SamplePageEdgeMsl(int pageWest, int pageSouth, double edgeFx, double edgeFy);
    double SampleFallbackMsl(double latDeg, double lonDeg);
}

/// <summary>
/// Pure-double, deterministic boundary feathering between mounted 1°×1° geodetic terrain
/// pages and the coarse global fallback DEM (ETOPO1 / -10 m ocean) for sparse v2 packs
/// (Spec 0190, Spec 0206, ADR-0076).
///
/// <para>Ocean-bounded sparse island pages (where both the current page's nearest boundary
/// edge and the fallback DEM at that boundary edge are sea, &lt;= <see cref="SeaThresholdMeters"/>)
/// skip feathering completely so islands near a 1° cell border retain razor-sharp, un-eroded
/// GLO-90 coastlines. Inland pack cuts (such as Europe 42° E) continue feathering smoothly
/// into the fallback DEM so zero vertical seam cliffs appear.</para>
/// </summary>
public static class GeodeticBoundaryFeather
{
    public const double DefaultFeatherDeg = 0.15;
    public const double SeaThresholdMeters = 1.0;
    public const double InlandFullFeatherMeters = 5.0;
    public const double MeshSeaFloorCutoffMeters = 0.5;
    public const double MeshOceanFloorMeters = -10.0;

    /// <summary>
    /// Sinks Copernicus GLO-90 ocean surface posts (<c>0.0 m</c> MSL, &lt;= <see cref="MeshSeaFloorCutoffMeters"/>)
    /// to <see cref="MeshOceanFloorMeters"/> below the sea plane so Universal Globe far clipmap rings
    /// match near-chunk <c>MeshWaterHeight</c> and never form 10 m vertical cliff trenches along
    /// 1°×1° sparse page boundaries, while preserving low island terrain (&gt; 0.5 m).
    /// </summary>
    public static double SinkOceanSurfaceForMesh(double heightMsl) =>
        heightMsl <= MeshSeaFloorCutoffMeters ? MeshOceanFloorMeters : heightMsl;

    /// <summary>Wraps an integer degree longitude into <c>[-180, 179]</c>.</summary>
    public static int WrapLonDeg(int west) => ((west + 180) % 360 + 360) % 360 - 180;

    /// <summary>Wraps a continuous longitude in degrees into <c>[-180, 180)</c>.</summary>
    public static double WrapLonDeg(double lonDeg)
    {
        double wrapped = (((lonDeg + 180.0) % 360.0) + 360.0) % 360.0 - 180.0;
        return wrapped >= 180.0 ? wrapped - 360.0 : wrapped;
    }

    /// <summary>
    /// Computes the seam feather weight in <c>[0, 1]</c> from the elevations on both sides of
    /// a missing boundary edge. Returns <c>0.0</c> whenever both sides of the boundary are sea
    /// (&lt;= <see cref="SeaThresholdMeters"/>), ramping smoothly to <c>1.0</c> by
    /// <see cref="InlandFullFeatherMeters"/> so inland cuts feather completely without creating
    /// a lateral discontinuity where a coastline crosses a pack boundary.
    /// </summary>
    public static double ComputeSeamWeight(double edgePageHeightMsl, double edgeFallbackHeightMsl)
    {
        double edgeLand = DeterministicMath.Max(edgePageHeightMsl, edgeFallbackHeightMsl);
        if (edgeLand <= SeaThresholdMeters)
        {
            return 0.0;
        }

        if (edgeLand >= InlandFullFeatherMeters)
        {
            return 1.0;
        }

        double t = (edgeLand - SeaThresholdMeters) / (InlandFullFeatherMeters - SeaThresholdMeters);
        return t * t * (3.0 - 2.0 * t);
    }

    /// <summary>
    /// Bilinearly samples a north-to-south <c>(density + 1) × (density + 1)</c> geodetic
    /// height page at normalized cell coordinates <paramref name="fx"/> (0 = west, 1 = east)
    /// and <paramref name="fy"/> (0 = south, 1 = north).
    /// </summary>
    public static double SampleGridBilinear(short[] page, int density, double fx, double fy)
    {
        double gx = DeterministicMath.Clamp(fx * density, 0.0, density);
        double gy = DeterministicMath.Clamp((1.0 - fy) * density, 0.0, density);
        int i = (int)gx;
        if (i >= density)
        {
            i = density - 1;
        }

        int j = (int)gy;
        if (j >= density)
        {
            j = density - 1;
        }

        int stride = density + 1;
        int k = j * stride + i;
        double tx = gx - i;
        double ty = gy - j;
        double top = page[k] + (page[k + 1] - page[k]) * tx;
        k += stride;
        double bottom = page[k] + (page[k + 1] - page[k]) * tx;
        return top + (bottom - top) * ty;
    }

    /// <summary>
    /// Applies boundary feathering toward the coarse fallback DEM for a sample at
    /// (<paramref name="latDeg"/>, <paramref name="lonDeg"/>) inside page
    /// (<paramref name="pageWest"/>, <paramref name="pageSouth"/>).
    /// </summary>
    public static double Apply<TQuery>(
        in TQuery query,
        int pageWest,
        int pageSouth,
        double latDeg,
        double lonDeg,
        double height,
        double featherDeg = DefaultFeatherDeg)
        where TQuery : struct, IGeodeticBoundaryQuery
    {
        double lonOffset = WrapLonDeg(lonDeg) - pageWest;
        if (lonOffset < 0.0)
        {
            lonOffset += 360.0;
        }
        else if (lonOffset >= 359.0)
        {
            lonOffset -= 360.0;
        }

        double fx = DeterministicMath.Clamp(lonOffset, 0.0, 1.0);
        double fy = DeterministicMath.Clamp(latDeg - pageSouth, 0.0, 1.0);
        if (fx >= featherDeg && 1.0 - fx >= featherDeg
            && fy >= featherDeg && 1.0 - fy >= featherDeg)
        {
            return height;
        }

        double maxBlendToFallback = 0.0;
        for (int dy = -1; dy <= 1; dy++)
        {
            int neighborSouth = pageSouth + dy;
            if (neighborSouth < -90 || neighborSouth >= 90)
            {
                continue;
            }

            for (int dx = -1; dx <= 1; dx++)
            {
                if (dx == 0 && dy == 0)
                {
                    continue;
                }

                int neighborWest = WrapLonDeg(pageWest + dx);
                if (query.HasPage(neighborWest, neighborSouth))
                {
                    continue;
                }

                double ex = dx < 0 ? fx : dx > 0 ? 1.0 - fx : 0.0;
                double ey = dy < 0 ? fy : dy > 0 ? 1.0 - fy : 0.0;
                double dist = DeterministicMath.Sqrt(ex * ex + ey * ey);
                if (dist >= featherDeg)
                {
                    continue;
                }

                double edgeFx = dx < 0 ? 0.0 : dx > 0 ? 1.0 : fx;
                double edgeFy = dy < 0 ? 0.0 : dy > 0 ? 1.0 : fy;
                double edgeLat = DeterministicMath.Clamp(pageSouth + edgeFy, -90.0, 90.0);
                double edgeLon = WrapLonDeg(pageWest + edgeFx);
                double edgeFallback = query.SampleFallbackMsl(edgeLat, edgeLon);
                double edgePageHeight = query.SamplePageEdgeMsl(pageWest, pageSouth, edgeFx, edgeFy);
                double seamWeight = ComputeSeamWeight(edgePageHeight, edgeFallback);
                if (seamWeight <= 0.0)
                {
                    continue;
                }

                double t = DeterministicMath.Clamp(dist / featherDeg, 0.0, 1.0);
                double smooth = t * t * (3.0 - 2.0 * t);
                double blendToFallback = (1.0 - smooth) * seamWeight;
                if (blendToFallback > maxBlendToFallback)
                {
                    maxBlendToFallback = blendToFallback;
                }
            }
        }

        if (maxBlendToFallback <= 0.0)
        {
            return height;
        }

        double fallback = query.SampleFallbackMsl(latDeg, lonDeg);
        return height + (fallback - height) * maxBlendToFallback;
    }
}
