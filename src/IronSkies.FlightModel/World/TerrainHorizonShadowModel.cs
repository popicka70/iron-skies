using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Engine-free coarse-DEM mountain horizon shadow-map solver (Spec 0166).
///
/// Computes a north-up <see cref="MapSize"/>×<see cref="MapSize"/> R8 shadow map covering
/// <c>±64 km</c> around a world-snapped centre (<see cref="TexelMeters"/> = 500 m/texel) by
/// ray-marching a padded height grid toward the sun with soft angular penumbra and Earth
/// curvature drop. Strictly <c>double</c> + <see cref="DeterministicMath"/>, zero managed
/// allocations in steady-state updates using a reusable <see cref="Workspace"/>.
/// </summary>
public static class TerrainHorizonShadowModel
{
    /// <summary>Output shadow texture width and height in texels.</summary>
    public const int MapSize = 256;

    /// <summary>World spacing (m) per shadow texel.</summary>
    public const double TexelMeters = 500.0;

    /// <summary>Total width and height (m) covered by the shadow map (128 km).</summary>
    public const double ExtentMeters = MapSize * TexelMeters;

    /// <summary>Half-width (m) covered on each side of the snapped centre (64 km).</summary>
    public const double HalfExtentMeters = ExtentMeters * 0.5;

    /// <summary>Extra border cells around the 256×256 output for 18 km sun-march padding (+1 bilinear margin).</summary>
    public const int PadCells = 37;

    /// <summary>Padded DEM height grid width and height in cells (330×330).</summary>
    public const int PaddedSize = MapSize + 2 * PadCells;

    /// <summary>Half-width (m) of the padded DEM height grid.</summary>
    public const double PaddedHalfExtentMeters = PaddedSize * TexelMeters * 0.5;

    /// <summary>World-grid centre snap stride (2 km = 4 texels) so texels stay world-locked across shifts.</summary>
    public const double CenterSnapMeters = 2_000.0;

    /// <summary>Minimum terrain relief (m) inside the window to enable far mountain shadows (skips flat lowlands).</summary>
    public const double MinReliefMeters = 80.0;

    /// <summary>Camera shift threshold (m) triggering an async shadow window refresh.</summary>
    public const double CameraShiftUpdateThresholdMeters = 2_000.0;

    /// <summary>Cosine of the 1.0° sun-direction angular change threshold.</summary>
    public const double SunAngleUpdateCosThreshold = 0.9998476951563913; // cos(1 deg)

    /// <summary>sin(1°): below this sun elevation, daytime ridge shadows are disabled.</summary>
    public const double MinSunSinElevation = 0.01745240643728351;

    /// <summary>sin(3°): ramp-in completion for very low horizon sun.</summary>
    public const double SunFadeInEndSin = 0.052335956242943835;

    /// <summary>sin(40°): smooth attenuation start approaching high midday sun.</summary>
    public const double SunFadeOutStartSin = 0.6427876096865393;

    /// <summary>sin(45°): above this sun elevation, far ridge-horizon shadows disable cleanly.</summary>
    public const double MaxSunSinElevation = 0.7071067811865476;

    /// <summary>Small elevation bias (m) preventing false self-shadowing on sunlit coarse grid cells.</summary>
    public const double SelfShadowBiasMeters = 12.0;

    /// <summary>Angular penumbra width (rad, ~2.3°) inside the geometric shadow boundary.</summary>
    public const double PenumbraAngleRad = 0.040;

    /// <summary>Earth curvature drop factor 1 / (2 * R_earth) in 1/m.</summary>
    public const double InvTwoEarthRadius = 1.0 / (2.0 * 6_371_000.0);

    // 26 progressive steps covering 500 m .. 18,000 m (<= 36 texels, strictly inside PadCells = 37).
    private static readonly double[] StepTexels =
    {
        1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0,
        9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0,
        18.0, 20.0, 22.0, 24.0, 26.0, 28.0, 30.0, 32.0, 34.0, 36.0,
    };

    /// <summary>Render-space rectangle matching <c>terrain_common.gdshaderinc</c> <c>map_rect</c> convention.</summary>
    public readonly record struct RenderRect(double X, double Y, double Width, double Height);

    /// <summary>Preallocated reusable buffers for zero-allocation steady-state background updates.</summary>
    public sealed class Workspace
    {
        public double[] Heights { get; internal set; } = new double[PaddedSize * PaddedSize];
        public double[] ScratchHeights { get; internal set; } = new double[PaddedSize * PaddedSize];
        public byte[] ShadowBytes { get; } = new byte[MapSize * MapSize];

        public bool HasHeights { get; internal set; }
        public double CenterEast { get; internal set; }
        public double CenterNorth { get; internal set; }
        public long Generation { get; internal set; } = -1;
        public double MinHeight { get; internal set; }
        public double MaxHeight { get; internal set; }
        public bool HasRelief { get; internal set; }
    }

    /// <summary>Snaps a focus coordinate to an exact multiple of <see cref="CenterSnapMeters"/> (4 texels).</summary>
    public static double SnapCenter(double coordMeters) =>
        DeterministicMath.Floor(coordMeters / CenterSnapMeters + 0.5) * CenterSnapMeters;

    /// <summary>True when sun elevation lies inside the active far ridge-shadow band (1°..45°).</summary>
    public static bool IsSunInRange(double sunUp) =>
        sunUp > MinSunSinElevation && sunUp < MaxSunSinElevation;

    /// <summary>Smooth <c>[0..1]</c> shadow strength envelope across the 1°..3° and 40°..45° elevation transitions.</summary>
    public static double SunElevationAttenuation(double sunUp)
    {
        if (!IsSunInRange(sunUp))
            return 0.0;
        double fadeIn = TerrainLodMath.Smoothstep(MinSunSinElevation, SunFadeInEndSin, sunUp);
        double fadeOut = 1.0 - TerrainLodMath.Smoothstep(SunFadeOutStartSin, MaxSunSinElevation, sunUp);
        return fadeIn * fadeOut;
    }

    /// <summary>
    /// True when the far shadow map needs an async refresh because no valid map exists yet,
    /// the camera moved past <see cref="CameraShiftUpdateThresholdMeters"/>, or the sun rotated
    /// by more than 1°.
    /// </summary>
    public static bool NeedsUpdate(
        bool hasResult,
        double focusEast,
        double focusNorth,
        double builtCenterEast,
        double builtCenterNorth,
        double sunEast,
        double sunNorth,
        double sunUp,
        double builtSunEast,
        double builtSunNorth,
        double builtSunUp)
    {
        if (!hasResult)
            return true;

        if (DeterministicMath.Abs(focusEast - builtCenterEast) > CameraShiftUpdateThresholdMeters
            || DeterministicMath.Abs(focusNorth - builtCenterNorth) > CameraShiftUpdateThresholdMeters)
        {
            return true;
        }

        double dot = sunEast * builtSunEast + sunNorth * builtSunNorth + sunUp * builtSunUp;
        return dot < SunAngleUpdateCosThreshold;
    }

    /// <summary>
    /// Computes the render-space <c>mountain_shadow_rect</c> matching <c>terrain_common.gdshaderinc</c>'s
    /// <c>source_pos</c> / <c>map_rect</c> north-up convention in both flat and <c>--globe</c> modes:
    /// <c>uv = (source_pos - rect.xy) / rect.zw</c> with <c>uv.x: West→East</c>, <c>uv.y: North→South</c>.
    /// </summary>
    public static RenderRect ComputeRenderRect(
        double centerEast, double centerNorth, double renderOriginEast, double renderOriginNorth)
    {
        double minEast = centerEast - HalfExtentMeters;
        double maxNorth = centerNorth + HalfExtentMeters;
        return new RenderRect(
            minEast - renderOriginEast,
            -maxNorth + renderOriginNorth,
            ExtentMeters,
            ExtentMeters);
    }

    /// <summary>
    /// Prepares <paramref name="ws"/> for a height-grid refresh, swapping buffers so overlapping
    /// world-locked cells can be copied without re-sampling the DEM. Returns false when the
    /// height grid is already cached for the exact snapped centre and generation.
    /// </summary>
    public static bool PrepareHeightUpdate(
        Workspace ws,
        double centerEast,
        double centerNorth,
        long generation,
        out int shiftCol,
        out int shiftRow,
        out bool reuseOverlap)
    {
        if (ws.HasHeights
            && ws.Generation == generation
            && ws.CenterEast == centerEast
            && ws.CenterNorth == centerNorth)
        {
            shiftCol = 0;
            shiftRow = 0;
            reuseOverlap = false;
            return false;
        }

        if (ws.HasHeights && ws.Generation == generation)
        {
            double dc = (centerEast - ws.CenterEast) / TexelMeters;
            double dr = (ws.CenterNorth - centerNorth) / TexelMeters;
            shiftCol = (int)DeterministicMath.Floor(dc + 0.5);
            shiftRow = (int)DeterministicMath.Floor(dr + 0.5);
            reuseOverlap = DeterministicMath.Abs(shiftCol) < PaddedSize
                && DeterministicMath.Abs(shiftRow) < PaddedSize;
            if (reuseOverlap)
            {
                (ws.Heights, ws.ScratchHeights) = (ws.ScratchHeights, ws.Heights);
            }
        }
        else
        {
            shiftCol = 0;
            shiftRow = 0;
            reuseOverlap = false;
        }

        return true;
    }

    /// <summary>
    /// Populates one row (<c>0..PaddedSize-1</c>) of <paramref name="ws"/>.<see cref="Workspace.Heights"/>.
    /// Thread-safe across distinct <paramref name="row"/> indices for parallel worker execution.
    /// </summary>
    public static void UpdateHeightsRow(
        Workspace ws,
        int row,
        double centerEast,
        double centerNorth,
        int shiftCol,
        int shiftRow,
        bool reuseOverlap,
        Func<double, double, double> sampleHeight,
        out double rowMin,
        out double rowMax)
    {
        double[] dst = ws.Heights;
        double[] src = ws.ScratchHeights;
        double minEast = centerEast - PaddedHalfExtentMeters;
        double maxNorth = centerNorth + PaddedHalfExtentMeters;
        double north = maxNorth - (row + 0.5) * TexelMeters;
        int dstRowOff = row * PaddedSize;

        int srcRow = row + shiftRow;
        bool rowInOverlap = reuseOverlap && (uint)srcRow < PaddedSize;
        int srcRowOff = srcRow * PaddedSize;

        double rMin = double.PositiveInfinity;
        double rMax = double.NegativeInfinity;

        for (int col = 0; col < PaddedSize; col++)
        {
            double h;
            int srcCol = col + shiftCol;
            if (rowInOverlap && (uint)srcCol < PaddedSize)
            {
                h = src[srcRowOff + srcCol];
            }
            else
            {
                double east = minEast + (col + 0.5) * TexelMeters;
                h = sampleHeight(east, north);
                if (h <= TerrainLodMath.WaterFloorMeters)
                    h = 0.0;
            }

            dst[dstRowOff + col] = h;
            if (h < rMin) rMin = h;
            if (h > rMax) rMax = h;
        }

        rowMin = rMin;
        rowMax = rMax;
    }

    /// <summary>Records height-grid bounds and relief flag after all rows finish.</summary>
    public static void FinalizeHeightUpdate(
        Workspace ws,
        double centerEast,
        double centerNorth,
        long generation,
        double minHeight,
        double maxHeight)
    {
        ws.CenterEast = centerEast;
        ws.CenterNorth = centerNorth;
        ws.Generation = generation;
        ws.MinHeight = minHeight;
        ws.MaxHeight = maxHeight;
        ws.HasRelief = double.IsFinite(minHeight) && double.IsFinite(maxHeight)
            && (maxHeight - minHeight) >= MinReliefMeters;
        ws.HasHeights = true;
    }

    /// <summary>Single-threaded height-grid refresh (reuses overlapping world-locked cells).</summary>
    public static void UpdateHeights(
        Workspace ws,
        double centerEast,
        double centerNorth,
        long generation,
        Func<double, double, double> sampleHeight)
    {
        if (!PrepareHeightUpdate(ws, centerEast, centerNorth, generation,
                out int shiftCol, out int shiftRow, out bool reuseOverlap))
        {
            return;
        }

        double minH = double.PositiveInfinity;
        double maxH = double.NegativeInfinity;
        for (int row = 0; row < PaddedSize; row++)
        {
            UpdateHeightsRow(ws, row, centerEast, centerNorth, shiftCol, shiftRow, reuseOverlap,
                sampleHeight, out double rMin, out double rMax);
            if (rMin < minH) minH = rMin;
            if (rMax > maxH) maxH = rMax;
        }

        FinalizeHeightUpdate(ws, centerEast, centerNorth, generation, minH, maxH);
    }

    /// <summary>
    /// Computes one output shadow row (<c>0..MapSize-1</c>) into <paramref name="ws"/>.<see cref="Workspace.ShadowBytes"/>.
    /// Thread-safe across distinct <paramref name="row"/> indices for parallel worker execution.
    /// </summary>
    public static void ComputeShadowRow(
        Workspace ws,
        int row,
        double sunEast,
        double sunNorth,
        double sunUp)
    {
        byte[] output = ws.ShadowBytes;
        int outRowOff = row * MapSize;

        double sunAtten = SunElevationAttenuation(sunUp);
        double horizLenSq = sunEast * sunEast + sunNorth * sunNorth;
        if (!ws.HasHeights || !ws.HasRelief || sunAtten <= 0.0 || horizLenSq <= 1e-12)
        {
            output.AsSpan(outRowOff, MapSize).Fill(255);
            return;
        }

        double horizLen = System.Math.Sqrt(horizLenSq);
        double dirX = sunEast / horizLen;
        double dirY = -sunNorth / horizLen; // north-up image: +north moves toward smaller row index
        double tanSun = sunUp / horizLen;

        double[] heights = ws.Heights;
        double[] steps = StepTexels;
        int stepCount = steps.Length;
        int gy = row + PadCells;
        int hRowOff = gy * PaddedSize;

        for (int col = 0; col < MapSize; col++)
        {
            int gx = col + PadCells;
            double h0 = heights[hRowOff + gx];
            double baseRayH = h0 + SelfShadowBiasMeters;
            double maxExcess = 0.0;

            for (int s = 0; s < stepCount; s++)
            {
                double stepT = steps[s];
                double dist = stepT * TexelMeters;
                double fx = gx + stepT * dirX;
                double fy = gy + stepT * dirY;
                int x0 = (int)fx;
                int y0 = (int)fy;
                double tx = fx - x0;
                double ty = fy - y0;
                int idx0 = y0 * PaddedSize + x0;
                int idx1 = idx0 + PaddedSize;
                double hTop = heights[idx0] + (heights[idx0 + 1] - heights[idx0]) * tx;
                double hBot = heights[idx1] + (heights[idx1 + 1] - heights[idx1]) * tx;
                double hSample = hTop + (hBot - hTop) * ty;

                double rayH = baseRayH + dist * tanSun + dist * dist * InvTwoEarthRadius;
                double excess = (hSample - rayH) / dist;
                if (excess > maxExcess)
                {
                    maxExcess = excess;
                    if (maxExcess >= PenumbraAngleRad)
                        break;
                }
            }

            double occ = TerrainLodMath.Smoothstep(0.0, PenumbraAngleRad, maxExcess) * sunAtten;
            double lit = 1.0 - occ;
            output[outRowOff + col] = (byte)System.Math.Clamp(
                (int)DeterministicMath.Floor(lit * 255.0 + 0.5), 0, 255);
        }
    }

    /// <summary>
    /// Computes the complete <see cref="MapSize"/>×<see cref="MapSize"/> R8 shadow map on a
    /// single thread. Returns true when shadows are active (terrain has relief and sun is in range).
    /// </summary>
    public static bool ComputeShadows(
        Workspace ws, double sunEast, double sunNorth, double sunUp)
    {
        bool active = ws.HasHeights && ws.HasRelief && IsSunInRange(sunUp);
        if (!active)
        {
            ws.ShadowBytes.AsSpan().Fill(255);
            return false;
        }

        for (int row = 0; row < MapSize; row++)
        {
            ComputeShadowRow(ws, row, sunEast, sunNorth, sunUp);
        }

        return true;
    }
}
