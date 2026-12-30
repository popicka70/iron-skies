using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Ground surface that replaces the sea floor with a flat water surface.
///
/// The terrain height map keeps the real bathymetry (or the polder height)
/// everywhere. The simulator must collide with the water surface at 0 m over
/// the sea/IJsselmeer, but with the real ground (for example -5 m) over a
/// polder. The shared <see cref="WaterMask"/> decides which is which.
/// </summary>
public sealed class WaterGround : IGroundSurface, IWaterSurfaceProvider, IGroundSurfaceBounds, IGeodeticHeightBounds
{
    private readonly IGroundSurface _terrain;
    private readonly WaterMask _mask;
    private readonly double _waterLevel;

    public WaterGround(IGroundSurface terrain, WaterMask mask, double waterLevel = 0.0)
    {
        _terrain = terrain;
        _mask = mask;
        _waterLevel = waterLevel;
    }

    public double HeightAt(double eastMeters, double northMeters)
    {
        double ground = _terrain.HeightAt(eastMeters, northMeters);
        if (!_mask.IsWater(eastMeters, northMeters, ground))
        {
            return ground;
        }

        return DeterministicMath.Max(ground, _waterLevel);
    }

    public double UpperBoundHeightAt(double eastMeters, double northMeters)
    {
        if (_terrain is IGroundSurfaceBounds bounds)
        {
            double upper = bounds.UpperBoundHeightAt(eastMeters, northMeters);
            return double.IsFinite(upper) ? DeterministicMath.Max(upper, _waterLevel) : double.PositiveInfinity;
        }

        return double.PositiveInfinity;
    }

    public double ComputeNeighborhoodMslUpperBound(double latitudeRad, double longitudeRad)
    {
        if (_terrain is IGeodeticHeightBounds bounds)
        {
            double upper = bounds.ComputeNeighborhoodMslUpperBound(latitudeRad, longitudeRad);
            return double.IsFinite(upper) ? DeterministicMath.Max(upper, _waterLevel) : double.PositiveInfinity;
        }

        return double.PositiveInfinity;
    }

    public double ComputeLocalMslUpperBound(
        double latitudeRad, double longitudeRad, out double safeRadiusMeters)
    {
        if (_terrain is IGeodeticHeightBounds bounds)
        {
            double upper = bounds.ComputeLocalMslUpperBound(latitudeRad, longitudeRad, out safeRadiusMeters);
            return double.IsFinite(upper) ? DeterministicMath.Max(upper, _waterLevel) : double.PositiveInfinity;
        }

        safeRadiusMeters = 0.0;
        return double.PositiveInfinity;
    }

    public bool TryGetWaterSurface(double eastMeters, double northMeters, out double waterSurfaceMeters)
    {
        double ground = _terrain.HeightAt(eastMeters, northMeters);
        bool water = _mask.IsWater(eastMeters, northMeters, ground);
        waterSurfaceMeters = water ? DeterministicMath.Max(ground, _waterLevel) : 0.0;
        return water;
    }
}
