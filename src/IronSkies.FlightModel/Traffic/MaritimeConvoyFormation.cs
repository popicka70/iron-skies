using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.FlightModel.Traffic;

/// <summary>Resolved length-scaled formation geometry for a merchant convoy and its escorts.</summary>
public readonly record struct ConvoyFormationLayout(
    int Columns,
    int Rows,
    double ColumnSpacingM,
    double RowSpacingM,
    double SafeMaxLateralM,
    double FlankScreenOffsetM,
    double VanLeadOffsetM,
    double RearTrailOffsetM);

/// <summary>
/// Engine-free, zero-allocation WW2 convoy and naval patrol spacing helpers (ADR-0075).
/// Prevents large ships (135–251 m) from sailing unnaturally close or colliding in tight columns.
/// </summary>
public static class MaritimeConvoyFormation
{
    public const double ExtraCrippledStandOffM = 140.0;

    /// <summary>Minimum safe center-to-center distance between two underway ships.</summary>
    public static double MinSafeSeparationM(MaritimeVesselSpec a, MaritimeVesselSpec b)
    {
        double lengthTerm = (a.LengthM + b.LengthM) * 1.45;
        double beamTerm = (a.BeamM + b.BeamM) * 2.5;
        return DeterministicMath.Max(240.0, lengthTerm + beamTerm);
    }

    /// <summary>Line-ahead longitudinal spacing for naval patrol groups.</summary>
    public static double ComputePatrolLineAheadSpacingM(double maxShipLengthM) =>
        DeterministicMath.Max(650.0, maxShipLengthM * 3.6 + 220.0);

    /// <summary>
    /// Computes realistic merchant convoy spacing scaled by hull length and automatically
    /// narrows columns (<c>3 -> 2 -> 1</c>) when channel width or navigable water probes are tight.
    /// </summary>
    public static ConvoyFormationLayout ComputeConvoyLayout(
        int merchantCount,
        double maxMerchantLenM,
        double maxEscortLenM,
        double channelWidthM,
        MaritimeLaneCatalog? lanes = null,
        int laneIndex = -1,
        double centerProgressM = 0.0,
        INavigableWaterQuery? waterQuery = null,
        double probeDraftM = 8.0)
    {
        double safeMerchantLen = DeterministicMath.Max(30.0, maxMerchantLenM);
        double safeEscortLen = DeterministicMath.Max(30.0, maxEscortLenM > 0.0 ? maxEscortLenM : safeMerchantLen * 0.65);

        double rowSpacingM = DeterministicMath.Max(520.0, safeMerchantLen * 3.8 + 160.0);
        double colSpacingM = DeterministicMath.Max(480.0, safeMerchantLen * 3.2 + 150.0);
        double safeMaxLat = DeterministicMath.Clamp(channelWidthM * 0.34, 0.0, 2400.0);

        int desiredCols = merchantCount >= 7 ? 3 : (merchantCount >= 2 ? 2 : 1);
        int cols = desiredCols;
        while (cols > 1)
        {
            double outerLat = ((cols - 1) * 0.5) * colSpacingM;
            bool fitsWidth = outerLat <= safeMaxLat;
            bool fitsWater = true;

            if (fitsWidth && lanes is not null && waterQuery is not null && laneIndex >= 0 && laneIndex < lanes.LaneCount)
            {
                lanes.SampleLanePosition(laneIndex, centerProgressM, reverse: false, out double ce, out double cn, out double course, out _);
                double rightE = DeterministicMath.Cos(course);
                double rightN = -DeterministicMath.Sin(course);
                double minDepth = probeDraftM + 2.0;

                waterQuery.SampleWater(ce + rightE * outerLat, cn + rightN * outerLat, out WaterSample stbd);
                waterQuery.SampleWater(ce - rightE * outerLat, cn - rightN * outerLat, out WaterSample port);
                fitsWater = stbd.IsWater && !stbd.IsInlandWaterway && stbd.WaterDepthM >= minDepth
                    && port.IsWater && !port.IsInlandWaterway && port.WaterDepthM >= minDepth;
            }

            if (fitsWidth && fitsWater)
            {
                break;
            }

            cols--;
        }

        int rows = merchantCount > 0 ? (merchantCount + cols - 1) / cols : 0;
        double outerColLat = ((cols - 1) * 0.5) * colSpacingM;
        double flankOffsetM = outerColLat + DeterministicMath.Max(550.0, safeEscortLen * 4.5 + 220.0);
        double vanLeadM = DeterministicMath.Max(600.0, safeMerchantLen * 4.0);
        double rearTrailM = DeterministicMath.Max(600.0, safeMerchantLen * 4.0);

        return new ConvoyFormationLayout(
            cols,
            rows,
            colSpacingM,
            rowSpacingM,
            safeMaxLat,
            flankOffsetM,
            vanLeadM,
            rearTrailM);
    }

    /// <summary>Computes escort station offset around a merchant formation box.</summary>
    public static void GetEscortStationOffset(
        int escortSlot,
        in ConvoyFormationLayout layout,
        double frontRowOffM,
        double rearRowOffM,
        out double progressOffsetM,
        out double rawLateralM)
    {
        double outerColLat = ((layout.Columns - 1) * 0.5) * layout.ColumnSpacingM;
        double flankLat = layout.FlankScreenOffsetM;
        switch (escortSlot)
        {
            case 0:
                progressOffsetM = frontRowOffM + layout.VanLeadOffsetM;
                rawLateralM = 0.0;
                break;
            case 1:
                progressOffsetM = 0.0;
                rawLateralM = flankLat;
                break;
            case 2:
                progressOffsetM = 0.0;
                rawLateralM = -flankLat;
                break;
            case 3:
                progressOffsetM = rearRowOffM - layout.RearTrailOffsetM;
                rawLateralM = DeterministicMath.Max(layout.ColumnSpacingM * 0.75, outerColLat);
                break;
            case 4:
                progressOffsetM = rearRowOffM - layout.RearTrailOffsetM;
                rawLateralM = -DeterministicMath.Max(layout.ColumnSpacingM * 0.75, outerColLat);
                break;
            default:
                progressOffsetM = rearRowOffM - layout.RearTrailOffsetM - ((escortSlot - 5) / 2) * 520.0;
                rawLateralM = ((escortSlot & 1) == 0 ? 1.0 : -1.0) * flankLat;
                break;
        }
    }
}
