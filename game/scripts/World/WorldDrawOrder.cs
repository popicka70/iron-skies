using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Draw priorities of the opaque world materials (spec 0074, budget follow-up). Godot sorts opaque
/// objects front to back in only 16 steps over the camera's far distance. With a far plane of 120 km
/// everything within 7.5 km falls into one step and is drawn in material order, so terrain and
/// hidden houses were shaded in full behind the cockpit, twice when SSAO or SSIL needs normals.
/// The priority sorts before that step: the aircraft and its cockpit keep the default 0 and are drawn
/// first, then the world from what usually hides to what is usually hidden. It changes no pixel.
/// Never put a transparent material here: there the priority decides which one lies on top.
/// </summary>
internal static class WorldDrawOrder
{
    internal const int Building = 10;
    internal const int BuildingFading = 14;
    internal const int Tree = 18;
    internal const int Network = 22;
    internal const int BuildingBlock = 26;
    internal const int Airfield = 30;
    internal const int AlpineOutcrop = Terrain - 2;
    internal const int Terrain = 34;

    /// <summary><c>--no-draw-order</c> measures the build without these priorities.</summary>
    internal static void Set(Material material, int priority) =>
        material.RenderPriority = GpuBudgetDiagnostics.NoDrawOrder ? 0 : priority;
}
