using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Builds the engine-free obstacle field from the installed structure bundles
/// (spec 0009 step 15). Discovery lives in the flight model; only the bundle path,
/// the airfield clear zone, authored precincts and logging are game concerns.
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
        LandmarkPrecincts precincts = StructureStreamer.LoadObstaclePrecincts();
        StructureObstacleField? field = StructureObstacleField.Discover(
            root, terrain, (east, north) => Airfield.IsInClearZone(east, north, AirfieldMargin),
            precincts.Count == 0 ? null : precincts);
        if (field is null)
        {
            GD.Print("Obstacles: no structure bundle installed");
            return NoObstacles.Instance;
        }

        GD.Print(field.Describe());
        if (precincts.Count > 0)
            GD.Print($"Obstacles: {precincts.Count} authored precinct(s)");
        return field;
    }

    internal static DestructionConfig LoadDestructionConfig()
    {
        const string path = "res://assets/structures/destruction.json";
        if (!FileAccess.FileExists(path))
        {
            return DestructionConfig.CreateDefault();
        }

        try
        {
            return DestructionConfigLoader.Parse(FileAccess.GetFileAsString(path));
        }
        catch (System.Exception error)
        {
            GD.PushError($"Could not load {path}: {error.Message}; using defaults");
            return DestructionConfig.CreateDefault();
        }
    }
}
