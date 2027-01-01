using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// The C# wrappers of the engine objects that describe one rendered view. The engine makes new objects for
/// every frame. Left to their finalizers, thousands of wrappers wait at each garbage collection and make it
/// up to three times as long (spec 0174). All effects of a frame share them, so the next frame gives them back.
/// Render thread only.
/// </summary>
internal static class FrameWrappers
{
    private static RenderData? s_data;
    private static RenderSceneData? s_scene;
    private static RenderData? s_sceneOwner;

    /// <summary>First call of every render callback, also of one that has nothing to draw.</summary>
    internal static void Begin(RenderData data)
    {
        if (!ReferenceEquals(s_data, data))
        {
            Replace(ref s_data, data);
            Replace(ref s_scene, null);
            s_sceneOwner = null;
        }
    }

    internal static RenderSceneDataRD? SceneOf(RenderDataRD data)
    {
        if (ReferenceEquals(s_sceneOwner, data) && s_scene is RenderSceneDataRD cached)
        {
            return cached;
        }

        RenderSceneData? scene = data.GetRenderSceneData();
        Replace(ref s_scene, scene);
        s_sceneOwner = data;
        return scene as RenderSceneDataRD;
    }

    private static void Replace<T>(ref T? kept, T? current)
        where T : GodotObject
    {
        if (!ReferenceEquals(kept, current))
        {
            kept?.Dispose(); // the engine object is gone or not ours; this only drops the wrapper
            kept = current;
        }
    }
}
