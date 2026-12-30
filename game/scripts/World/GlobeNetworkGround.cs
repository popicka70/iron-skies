namespace IronSkies.Game.World;

using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;

internal sealed record GlobeNetworkGround(
    GeodeticTerrain Terrain,
    IGroundSurface Surface,
    IGroundSurface AirborneSurface)
{
    internal sealed class MidElevationSurface(GeodeticTerrain terrain) : IGroundSurface, IGeodeticHeightBounds
    {
        internal GeodeticTerrain Terrain => terrain;

        public double HeightAt(double eastMeters, double northMeters) =>
            terrain.HeightAtMid(eastMeters, northMeters);

        public double ComputeNeighborhoodMslUpperBound(double latitudeRad, double longitudeRad) =>
            terrain.ComputeNeighborhoodMslUpperBound(latitudeRad, longitudeRad);

        public double ComputeLocalMslUpperBound(
            double latitudeRad, double longitudeRad, out double safeRadiusMeters) =>
            terrain.ComputeLocalMslUpperBound(latitudeRad, longitudeRad, out safeRadiusMeters);
    }

    internal static GlobeNetworkGround Create(
        GeodeticTerrain terrain,
        RiverData rivers,
        WaterMask? mask,
        AirfieldPlacementSpec[]? airfields = null)
    {
        ITerrainSource source = rivers.Lines.Count > 0 || rivers.Waterways is not null
            ? new CarvedTerrain(terrain, new RiverCarver(rivers)) : terrain;
        var detailed = new AirfieldSurface(CarvedTerrain.GroundSurface(source, mask), airfields);
        var airborne = new AltitudeGatedGroundSurface(
            new MidElevationSurface(terrain),
            detailed,
            AltitudeGatedGroundSurface.DefaultDetailThresholdAglMeters);
        return new(terrain, detailed, airborne);
    }

    internal void ReplaceAirfields(AirfieldPlacementSpec[] airfields) =>
        (Surface as AirfieldSurface)?.ReplaceAirfields(airfields);

    internal int WarmAoMidBounds(double minLatDeg, double maxLatDeg, double minLonDeg, double maxLonDeg) =>
        Terrain.WarmMidBounds(minLatDeg, maxLatDeg, minLonDeg, maxLonDeg);
}
