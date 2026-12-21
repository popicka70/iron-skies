namespace IronSkies.FlightModel.Vehicles;

/// <summary>
/// Single-point navigable water query result for maritime vessel grounding, keel clearance,
/// inland-waterway classification, and submarine dive-depth gating (ADR-0034).
/// Strictly uses <see cref="double"/>; value type with zero heap allocations.
/// </summary>
public readonly record struct WaterSample(
    bool IsWater,
    double SurfaceElevationM,
    double BedElevationM,
    double WaterDepthM,
    double ShoreClearanceM,
    bool IsInlandWaterway);

/// <summary>
/// Engine-free navigable water interface unifying coastal SDF masks (<c>WaterMask</c> /
/// <c>FarWaterMask</c>), inland hydrography (<c>WaterwayData</c>), and bathymetry/ETOPO1 height
/// (ADR-0026, ADR-0034, Spec 0014).
/// </summary>
public interface INavigableWaterQuery
{
    void SampleWater(double eastMeters, double northMeters, out WaterSample sample);
}

/// <summary>
/// Fixed-response <see cref="INavigableWaterQuery"/> for unit tests, headless scenarios,
/// and open-ocean baselines with zero heap allocations per query.
/// </summary>
public sealed class ConstantWaterQuery : INavigableWaterQuery
{
    public static readonly ConstantWaterQuery OpenOcean = new(
        isWater: true,
        surfaceElevationM: 0.0,
        bedElevationM: -80.0,
        shoreClearanceM: 5000.0,
        isInlandWaterway: false);

    public static readonly ConstantWaterQuery ShallowShoal = new(
        isWater: true,
        surfaceElevationM: 0.0,
        bedElevationM: -8.0,
        shoreClearanceM: 200.0,
        isInlandWaterway: false);

    public static readonly ConstantWaterQuery DryLand = new(
        isWater: false,
        surfaceElevationM: 0.0,
        bedElevationM: 12.0,
        shoreClearanceM: -250.0,
        isInlandWaterway: false);

    public static readonly ConstantWaterQuery InlandRiver = new(
        isWater: true,
        surfaceElevationM: 4.0,
        bedElevationM: -0.5,
        shoreClearanceM: 45.0,
        isInlandWaterway: true);

    private readonly WaterSample _sample;

    public ConstantWaterQuery(
        bool isWater,
        double surfaceElevationM,
        double bedElevationM,
        double shoreClearanceM,
        bool isInlandWaterway)
    {
        double depth = isWater && surfaceElevationM > bedElevationM
            ? surfaceElevationM - bedElevationM
            : 0.0;
        _sample = new WaterSample(
            isWater,
            surfaceElevationM,
            bedElevationM,
            depth,
            shoreClearanceM,
            isInlandWaterway);
    }

    public void SampleWater(double eastMeters, double northMeters, out WaterSample sample) =>
        sample = _sample;
}
