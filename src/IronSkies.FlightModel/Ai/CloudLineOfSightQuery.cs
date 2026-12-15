using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Engine-free, zero-allocation cloud-slab line-of-sight query (spec 0036 step 2e).
/// Integrates optical depth across active low/mid/high <see cref="CloudLayerSpec"/> decks
/// along the line of sight from observer to target using Koschmieder 5% contrast occlusion.
/// </summary>
public sealed class CloudSlabLineOfSight : ILineOfSightQuery
{
    /// <summary>Koschmieder visual contrast extinction threshold (<c>tau &gt;= 3.0</c> = occluded).</summary>
    public const double OpticalDepthOcclusionThreshold = 3.0;

    private const double LowExtinctionPerMeter = 0.010;
    private const double MidExtinctionPerMeter = 0.007;
    private const double HighExtinctionPerMeter = 0.0012;
    private const double StormGain = 1.5;

    private CloudLayerSpec _low;
    private CloudLayerSpec _mid;
    private CloudLayerSpec _high;
    private bool _hasStormCell;

    /// <summary>Updates the active cloud decks in place with zero heap allocation.</summary>
    public void UpdateLayers(
        in CloudLayerSpec low,
        in CloudLayerSpec mid,
        in CloudLayerSpec high,
        bool hasStormCell)
    {
        _low = low;
        _mid = mid;
        _high = high;
        _hasStormCell = hasStormCell;
    }

    /// <inheritdoc />
    public bool IsClear(Vec3 observerPosition, Vec3 displacement) =>
        IsClearSegment(observerPosition, displacement, in _low, in _mid, in _high, _hasStormCell);

    /// <summary>
    /// Returns <c>true</c> when the line segment from <paramref name="observerPosition"/> to
    /// <paramref name="observerPosition"/> + <paramref name="displacement"/> stays below
    /// <see cref="OpticalDepthOcclusionThreshold"/> across the supplied cloud layers.
    /// </summary>
    public static bool IsClearSegment(
        Vec3 observerPosition,
        Vec3 displacement,
        in CloudLayerSpec low,
        in CloudLayerSpec mid,
        in CloudLayerSpec high,
        bool hasStormCell)
    {
        double len = displacement.Length;
        if (len < 1e-6 || !double.IsFinite(len))
        {
            return true;
        }

        double z0 = observerPosition.Z;
        double dz = displacement.Z;
        if (!double.IsFinite(z0) || !double.IsFinite(dz))
        {
            return true;
        }

        double storm = hasStormCell ? StormGain : 1.0;
        double tau = 0.0;
        tau += LayerOpticalDepth(z0, dz, len, in low, LowExtinctionPerMeter, storm);
        if (tau >= OpticalDepthOcclusionThreshold)
        {
            return false;
        }

        tau += LayerOpticalDepth(z0, dz, len, in mid, MidExtinctionPerMeter, storm);
        if (tau >= OpticalDepthOcclusionThreshold)
        {
            return false;
        }

        tau += LayerOpticalDepth(z0, dz, len, in high, HighExtinctionPerMeter, storm);
        return tau < OpticalDepthOcclusionThreshold;
    }

    private static double LayerOpticalDepth(
        double z0,
        double dz,
        double segmentLengthM,
        in CloudLayerSpec layer,
        double extinctionPerM,
        double stormGain)
    {
        if (layer.Coverage <= VolumetricCloudModel.MinActiveCoverage || layer.TopMslM <= layer.BaseMslM)
        {
            return 0.0;
        }

        double tEnter;
        double tExit;
        if (DeterministicMath.Abs(dz) < 1e-9)
        {
            if (z0 < layer.BaseMslM || z0 > layer.TopMslM)
            {
                return 0.0;
            }

            tEnter = 0.0;
            tExit = 1.0;
        }
        else
        {
            double invDz = 1.0 / dz;
            double tA = (layer.BaseMslM - z0) * invDz;
            double tB = (layer.TopMslM - z0) * invDz;
            tEnter = DeterministicMath.Max(0.0, DeterministicMath.Min(tA, tB));
            tExit = DeterministicMath.Min(1.0, DeterministicMath.Max(tA, tB));
            if (tExit <= tEnter)
            {
                return 0.0;
            }
        }

        double pathM = segmentLengthM * (tExit - tEnter);
        return pathM * extinctionPerM * layer.Coverage * layer.Coverage * stormGain;
    }
}
