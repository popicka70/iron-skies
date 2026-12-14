using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Spec 0038 L1: draw the simulation at render time instead of the latest 240 Hz tick.
///
/// Godot runs the frame's physics ticks, then the idle pass, then draws. Its fixed-step
/// remainder (<see cref="Engine.GetPhysicsInterpolationFraction"/>, set before the physics
/// ticks of the frame) says how far past the latest tick the frame is. Every tick's visual
/// update (<see cref="StepPhysicsTick"/>) places the player aircraft, the AI aircraft, the
/// camera and everything derived from them (cockpit, world-space FX, contrails, stores) at
/// that render time; tracers and falling stores are shifted by the same time offset. The
/// last tick of the frame therefore leaves the scene at render time, and the effects emitted
/// by earlier ticks are shifted by the same offset. Frames without a tick (above 240 fps)
/// re-pose in the idle pass. <c>--pose-mode latest</c> keeps the pre-0038 frames exactly.
/// The simulation state is only read.
/// </summary>
public partial class Main
{
    /// <summary>Mode used when <c>--pose-mode</c> is absent.</summary>
    private const RenderPoseMode DefaultRenderPoseMode = RenderPoseMode.Extrapolate;

    private RenderPoseMode _poseMode = RenderPoseMode.Latest;
    private RenderPoseTrack _playerPose;
    private double _poseAlpha;
    private bool _posedThisFrame;

    // The pose the camera follows (UpdateCamera): the player's render pose, or the latest
    // tick in Latest mode. _viewTimeOffset is render time minus the latest tick's time.
    private Vec3 _viewPosition;
    private Quat _viewOrientation = Quat.Identity;
    private Vec3 _viewVelocity;
    private double _viewTimeOffset;

    /// <summary>
    /// <c>--pose-mode latest|interpolate|extrapolate</c> (diagnostic for the A/B). Headless runs
    /// keep Latest. Interpolate/extrapolate also set Godot's physics jitter fix to 0 (override
    /// with <c>--physics-jitter-fix &lt;v&gt;</c>): the jitter fix bends the frame delta toward
    /// whole ticks, which a render-time pose would then show as uneven motion.
    /// </summary>
    private void ConfigureRenderPose()
    {
        RenderPoseMode mode = DefaultRenderPoseMode;
        if (ReadUserOption("--pose-mode") is { } option && !RenderPoseModel.TryParse(option, out mode))
        {
            GD.PushWarning($"--pose-mode must be latest|interpolate|extrapolate, got '{option}'; "
                + $"using {RenderPoseModel.ToConfigString(DefaultRenderPoseMode)}");
            mode = DefaultRenderPoseMode;
        }

        if (DisplayServer.GetName() == "headless")
        {
            mode = RenderPoseMode.Latest;
        }

        _poseMode = mode;
        if (mode != RenderPoseMode.Latest)
        {
            Engine.PhysicsJitterFix = 0.0;
        }

        if (double.TryParse(ReadUserOption("--physics-jitter-fix"), System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out double jitterFix)
            && double.IsFinite(jitterFix))
        {
            Engine.PhysicsJitterFix = jitterFix;
        }

        // Diagnostic: Godot's frame-delta smoothing (VSync only) can lock onto the mean frame
        // interval when frames are not refresh multiples; --frame-delta-smoothing on|off A/Bs it.
        string? smoothing = ReadUserOption("--frame-delta-smoothing");
        if (smoothing is "on" or "off")
        {
            OS.DeltaSmoothing = smoothing == "on";
        }

        GD.Print(System.FormattableString.Invariant(
            $"[pose] mode={RenderPoseModel.ToConfigString(_poseMode)} physics_jitter_fix={Engine.PhysicsJitterFix:0.###} delta_smoothing={OS.DeltaSmoothing}"));
    }

    /// <summary>Before the physics callback's tick: record the previous-tick states.</summary>
    private void BeginRenderPoseTick()
    {
        if (_poseMode == RenderPoseMode.Latest)
        {
            return;
        }

        _playerPose.BeginTick(_sim.State.Position, _sim.State.Orientation);
        foreach (Enemy enemy in _enemies)
        {
            enemy.Pose.BeginTick(enemy.Sim.State.Position, enemy.Sim.State.Orientation);
        }

        foreach (Bomber bomber in _bombers)
        {
            bomber.Pose.BeginTick(bomber.Sim.State.Position, bomber.Sim.State.Orientation);
        }

        foreach (Wingman wingman in _wingmen)
        {
            wingman.Pose.BeginTick(wingman.Sim.State.Position, wingman.Sim.State.Orientation);
        }
    }

    /// <summary>
    /// Start of the tick's visual update: records the latest states, reads this frame's
    /// fixed-step remainder and sets the player's render pose (<see cref="_viewPosition"/>)
    /// and the render time offset used by the tracers and falling stores.
    /// </summary>
    private void EndRenderPoseTick()
    {
        AircraftState state = _sim.State;
        if (_poseMode == RenderPoseMode.Latest)
        {
            _viewPosition = state.Position;
            _viewOrientation = state.Orientation;
            _viewVelocity = state.VelocityEnu;
            _viewTimeOffset = 0.0;
            return;
        }

        _playerPose.EndTick(state.Position, state.Orientation, state.VelocityEnu, state.AngularVelocityBody);
        _posedThisFrame = true;
        ApplyRenderTime(Engine.GetPhysicsInterpolationFraction());
    }

    private void ApplyRenderTime(double alpha)
    {
        _poseAlpha = alpha;
        RenderPose pose = _playerPose.Evaluate(_poseMode, alpha, PhysicsDt);
        _viewPosition = pose.Position;
        _viewOrientation = pose.Orientation;
        _viewVelocity = _sim.State.VelocityEnu;
        _viewTimeOffset = RenderPoseModel.TimeOffsetSeconds(_poseMode, alpha, PhysicsDt);
        if (_combat is not null)
        {
            _combat.RenderTimeOffsetSeconds = _viewTimeOffset;
        }

        if (_storeVisual is not null)
        {
            _storeVisual.RenderTimeOffsetSeconds = _viewTimeOffset;
        }
    }

    /// <summary>Render transform of an AI aircraft for this tick's visual update.</summary>
    private Transform3D AiRenderTransform(AircraftSimulator sim, ref RenderPoseTrack track)
    {
        AircraftState state = sim.State;
        if (_poseMode == RenderPoseMode.Latest)
        {
            return SimBridge.ToGodot(state.Orientation, state.Position, _renderOrigin);
        }

        track.EndTick(state.Position, state.Orientation, state.VelocityEnu, state.AngularVelocityBody);
        RenderPose pose = track.Evaluate(_poseMode, _poseAlpha, PhysicsDt);
        return SimBridge.ToGodot(pose.Orientation, pose.Position, _renderOrigin);
    }

    /// <summary>
    /// Idle pass: a frame that ran no physics tick (above 240 fps) re-poses the aircraft, the
    /// attached stores and the camera at its own render time; FX keep the last tick's update.
    /// </summary>
    private void RenderPoseWithoutTick()
    {
        bool posed = _posedThisFrame;
        _posedThisFrame = false;
        if (posed || _poseMode == RenderPoseMode.Latest || !_playerPose.HasLatest
            || _stepClock.Paused || _mapEditor is { IsEditing: true })
        {
            return;
        }

        ApplyRenderTime(Engine.GetPhysicsInterpolationFraction());
        Transform3D playerXform = SimBridge.ToGodot(_viewOrientation, _viewPosition, _renderOrigin);
        _aircraft.GlobalTransform = playerXform;
        _storeVisual.Update(_sim, playerXform, _renderOrigin, 0.0, _storeHud.StationRemaining);
        foreach (Enemy enemy in _enemies)
        {
            enemy.Visual.GlobalTransform = EvaluateAiTransform(in enemy.Pose, enemy.Sim);
        }

        foreach (Bomber bomber in _bombers)
        {
            bomber.Visual.GlobalTransform = EvaluateAiTransform(in bomber.Pose, bomber.Sim);
        }

        foreach (Wingman wingman in _wingmen)
        {
            wingman.Visual.GlobalTransform = EvaluateAiTransform(in wingman.Pose, wingman.Sim);
        }

        UpdateCamera(0.0);
    }

    /// <summary>An AI aircraft's position at render time, for cameras that aim at it.</summary>
    private Vec3 RenderTimePosition(AircraftSimulator sim) => _poseMode == RenderPoseMode.Latest
        ? sim.State.Position
        : sim.State.Position + sim.State.VelocityEnu * _viewTimeOffset;

    private Transform3D EvaluateAiTransform(in RenderPoseTrack track, AircraftSimulator sim)
    {
        if (!track.HasLatest)
        {
            return SimBridge.ToGodot(sim.State.Orientation, sim.State.Position, _renderOrigin);
        }

        RenderPose pose = track.Evaluate(_poseMode, _poseAlpha, PhysicsDt);
        return SimBridge.ToGodot(pose.Orientation, pose.Position, _renderOrigin);
    }
}
