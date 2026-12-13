namespace IronSkies.Game.World;

using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;

internal sealed record GlobeNetworkGround(GeodeticTerrain Terrain, IGroundSurface Surface)
{
    internal static GlobeNetworkGround Create(
        GeodeticTerrain terrain,
        RiverData rivers,
        WaterMask? mask,
        AirfieldPlacementSpec[]? airfields = null)
    {
        ITerrainSource source = rivers.Lines.Count > 0 || rivers.Waterways is not null
            ? new CarvedTerrain(terrain, new RiverCarver(rivers)) : terrain;
        return new(terrain, new AirfieldSurface(CarvedTerrain.GroundSurface(source, mask), airfields));
    }
}
