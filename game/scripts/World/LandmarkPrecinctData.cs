namespace IronSkies.Game.World;

using Godot;

public sealed partial class LandmarkPrecinctData : Resource
{
    [Export] public Godot.Collections.Dictionary<string, Vector2[]> Polygons { get; set; } = new();
}
