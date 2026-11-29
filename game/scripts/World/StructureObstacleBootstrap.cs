using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Builds the engine-free obstacle field from the installed structure bundles
/// (spec 0009 step 15). Discovery lives in the flight model; only the bundle path,
/// the airfield clear zone and the log line are game concerns.
/// </summary>
public static class StructureObstacleBootstrap
{
    private const double AirfieldMargin = 25.0;

    public static IObstacleField Build(IGroundSurface terrain, bool enabled)
    {
        if (!enabled)
        {
            GD.Print("Obstacles: disabled (--no-structures)");
            return NoObstacles.Instance;
        }

        string root = ProjectSettings.GlobalizePath("res://assets/terrain");
        StructureObstacleField? field = StructureObstacleField.Discover(
            root, terrain, (east, north) => Airfield.IsInClearZone(east, north, AirfieldMargin));
        if (field is null)
        {
            GD.Print("Obstacles: no structure bundle installed");
            return NoObstacles.Instance;
        }

        GD.Print(field.Describe());
        return field;
    }
}
