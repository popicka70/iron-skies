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

    public static IObstacleField Build(
        IGroundSurface terrain,
        bool enabled,
        StructureStreamer? preloaded = null,
        ITerrainSource? terrainSource = null)
    {
        if (!enabled)
        {
            GD.Print("Obstacles: disabled (--no-structures)");
            return NoObstacles.Instance;
        }

        if (preloaded is { IsEnabled: true })
        {
            LandmarkPrecincts preloadedPrecincts = preloaded.Precincts;
            StructureObstacleField? preloadedField = preloaded.TryCreateObstacleField(
                terrain,
                (east, north) => Airfield.IsInClearZone(east, north, AirfieldMargin),
                preloadedPrecincts.Count == 0 ? null : preloadedPrecincts);
            if (preloadedField is not null)
            {
                GD.Print(preloadedField.Describe());
                if (preloadedPrecincts.Count > 0)
                {
                    GD.Print($"Obstacles: {preloadedPrecincts.Count} authored precinct(s)");
                }
                return preloadedField;
            }
        }

        StructureWorldBounds? bounds = terrainSource is { HalfExtent: < 1_000_000.0 } map
            ? new StructureWorldBounds(
                map.Meta.Origin.Easting - map.HalfExtent - 48_000.0,
                map.Meta.Origin.Northing - map.HalfExtent - 48_000.0,
                map.Meta.Origin.Easting + map.HalfExtent + 48_000.0,
                map.Meta.Origin.Northing + map.HalfExtent + 48_000.0)
            : null;

        string root = ProjectSettings.GlobalizePath("res://assets/terrain");
        LandmarkPrecincts precincts = StructureStreamer.LoadObstaclePrecincts(bounds);
        StructureObstacleField? field = StructureObstacleField.Discover(
            root, terrain, (east, north) => Airfield.IsInClearZone(east, north, AirfieldMargin),
            precincts.Count == 0 ? null : precincts,
            damageReader: null,
            maxLoadedCells: StructureObstacleField.DefaultMaxCells,
            bounds: bounds);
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
        LoadDamCatalog();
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

    internal static void LoadDamCatalog()
    {
        const string damPath = "res://assets/structures/dams.json";
        if (!FileAccess.FileExists(damPath))
        {
            return;
        }

        try
        {
            var configs = DamConfigCatalog.Parse(FileAccess.GetFileAsString(damPath));
            DamConfigCatalog.Register(configs);
        }
        catch (System.Exception error)
        {
            GD.PushError($"Could not load {damPath}: {error.Message}; using built-in dam defaults");
        }
    }
}
