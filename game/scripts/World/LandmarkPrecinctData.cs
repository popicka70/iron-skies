namespace IronSkies.Game.World;

using Godot;

public sealed partial class LandmarkPrecinctData : Resource
{
    [Export] public Godot.Collections.Dictionary<string, Vector2[]> Polygons { get; set; } = new();
    // Representative feature width in metres, maximum horizontal/vertical scale.
    [Export] public Godot.Collections.Dictionary<string, Vector2> Silhouettes { get; set; } = new();

    internal static LandmarkPrecinctData? Load()
    {
        const string path = "res://assets/landmarks/precincts.tres";
        return ResourceLoader.Exists(path) ? ResourceLoader.Load<LandmarkPrecinctData>(path) : null;
    }
}
