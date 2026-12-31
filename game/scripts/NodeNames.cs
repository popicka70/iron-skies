using Godot;

namespace IronSkies.Game;

internal static class NodeNames
{
    /// <summary>
    /// The name of a node as text. <c>Node.Name</c> makes a new wrapper at each read; this gives it back at once
    /// instead of leaving it to its finalizer (spec 0174). Read it once per node, not once per comparison.
    /// </summary>
    internal static string NameText(this Node node)
    {
        using StringName name = node.Name;
        return name.ToString();
    }
}
