using Godot;

namespace IronSkies.Game;

/// <summary>
/// Spec 0038: runs the Spitfire rear-view mirror scheduler at the very end of Godot's idle
/// pass (just before the pacing-trace end probe), after the host scene has placed the aircraft
/// and the camera, so the frustum test and the mirror camera use the pose that is drawn next.
/// Processes while paused too, so a look around the paused cockpit never shows a stale mirror.
/// </summary>
public partial class CockpitMirrorDriver : Node
{
    private IMirrorHostCockpit? _cockpit;

    internal static CockpitMirrorDriver Create(IMirrorHostCockpit cockpit)
    {
        var driver = new CockpitMirrorDriver
        {
            Name = "RearViewMirrorDriver",
            ProcessMode = ProcessModeEnum.Always,
            ProcessPriority = int.MaxValue - 1,
        };
        driver._cockpit = cockpit;
        return driver;
    }

    public override void _Process(double delta) => _cockpit?.StepMirror(delta);

    public override void _ExitTree() => _cockpit?.ReportMirror();
}
