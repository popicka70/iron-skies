using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Spec 0038: brackets Godot's physics and idle passes for <see cref="PacingTrace"/>. The
/// start probe runs first in each pass (lowest priority value), the end probe last, so the
/// pair measures every <c>_PhysicsProcess</c> and <c>_Process</c> callback of the frame.
/// Only created with <c>--pacing-trace</c>.
/// </summary>
public partial class PacingTraceProbe : Node
{
    private PacingTrace? _trace;
    private bool _isEnd;

    internal static PacingTraceProbe Create(PacingTrace trace, bool isEnd)
    {
        var probe = new PacingTraceProbe
        {
            Name = isEnd ? "PacingTraceEnd" : "PacingTraceStart",
            ProcessMode = ProcessModeEnum.Always,
            ProcessPriority = isEnd ? int.MaxValue : int.MinValue,
            ProcessPhysicsPriority = isEnd ? int.MaxValue : int.MinValue,
        };
        probe._trace = trace;
        probe._isEnd = isEnd;
        return probe;
    }

    public override void _PhysicsProcess(double delta)
    {
        if (_trace is null)
        {
            return;
        }

        if (_isEnd)
        {
            _trace.PhysicsEnd();
        }
        else
        {
            _trace.PhysicsBegin();
        }
    }

    public override void _Process(double delta)
    {
        if (_trace is null)
        {
            return;
        }

        if (_isEnd)
        {
            _trace.ProcessEnd();
        }
        else
        {
            _trace.ProcessBegin();
        }
    }
}
