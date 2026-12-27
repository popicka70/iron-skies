using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Spec 0038 L1 for the multiplayer client: the local predicted aircraft, its camera,
/// stores and tracers are drawn at render time like in single player (see
/// <c>Main.RenderPose.cs</c>). Remote aircraft keep their <c>RemotePoseInterpolator</c>,
/// evaluated once per frame on the same monotonic clock (microsecond resolution); their
/// timeline is behind the local one by the snapshot interpolation delay, by design.
/// </summary>
public sealed partial class MultiplayerMain
{
    private const RenderPoseMode DefaultRenderPoseMode = RenderPoseMode.Extrapolate;

    private RenderPoseMode _poseMode = RenderPoseMode.Latest;
    // Grid-frame state (camera, flat-world visual) and, in --globe, the ECEF state the
    // aircraft visual is placed from (LocalTransform).
    private RenderPoseTrack _localPose;
    private RenderPoseTrack _localEcefPose;
    private Vec3 _viewPosition;
    private Quat _viewOrientation = Quat.Identity;

    private void ConfigureRenderPose()
    {
        RenderPoseMode mode = DefaultRenderPoseMode;
        if (ReadOption("--pose-mode") is { } option && !RenderPoseModel.TryParse(option, out mode))
        {
            GD.PushWarning($"--pose-mode must be latest|interpolate|extrapolate, got '{option}'; "
                + $"using {RenderPoseModel.ToConfigString(DefaultRenderPoseMode)}");
            mode = DefaultRenderPoseMode;
        }

        if (_serverMode || _headlessClient || DisplayServer.GetName() == "headless")
        {
            mode = RenderPoseMode.Latest;
        }

        _poseMode = mode;
        if (mode != RenderPoseMode.Latest)
        {
            Engine.PhysicsJitterFix = 0.0;
        }

        if (double.TryParse(ReadOption("--physics-jitter-fix"), System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out double jitterFix)
            && double.IsFinite(jitterFix))
        {
            Engine.PhysicsJitterFix = jitterFix;
        }

        if (!_serverMode)
        {
            GD.Print(System.FormattableString.Invariant(
                $"[pose] mode={RenderPoseModel.ToConfigString(_poseMode)} physics_jitter_fix={Engine.PhysicsJitterFix:0.###}"));
        }
    }

    private void BeginRenderPoseTick()
    {
        if (_poseMode == RenderPoseMode.Latest || _localSim is null)
        {
            return;
        }

        _localPose.BeginTick(_localSim.State.Position, _localSim.State.Orientation);
        if (_localGlobe is { } flight)
        {
            _localEcefPose.BeginTick(flight.PositionEcef, flight.OrientationEcef);
        }
    }

    /// <summary>
    /// Records the latest local state at the end of a physics tick batch without evaluating
    /// visuals or transforms (those run once per rendered frame in <see cref="EvaluateLocalRenderTransform"/>).
    /// </summary>
    private void RecordRenderPoseTickEnd()
    {
        if (_poseMode == RenderPoseMode.Latest || _localSim is null)
        {
            return;
        }

        AircraftState state = _localSim.State;
        _localPose.EndTick(state.Position, state.Orientation, state.VelocityEnu, state.AngularVelocityBody);
        if (_localGlobe is { } flight)
        {
            _localEcefPose.EndTick(flight.PositionEcef, flight.OrientationEcef, flight.VelocityEcef,
                state.AngularVelocityBody);
        }
    }

    /// <summary>
    /// Resets the render-pose interpolation endpoints cleanly to the current physics pose
    /// after a hard snap, respawn, or reconciliation rewind so extrapolation never overshoots.
    /// </summary>
    private void ResetRenderPoseTrackToCurrent()
    {
        if (_localSim is null)
        {
            return;
        }

        AircraftState state = _localSim.State;
        _localPose.BeginTick(state.Position, state.Orientation);
        _localPose.EndTick(state.Position, state.Orientation, state.VelocityEnu, state.AngularVelocityBody);
        if (_localGlobe is { } flight)
        {
            _localEcefPose.BeginTick(flight.PositionEcef, flight.OrientationEcef);
            _localEcefPose.EndTick(
                flight.PositionEcef, flight.OrientationEcef, flight.VelocityEcef, state.AngularVelocityBody);
        }
    }

    /// <summary>
    /// Evaluates the local aircraft's render transform once per rendered frame and sets
    /// the camera pose and tracer/store render time offset (spec 0042 S2 + ADR-0066 Pillar 2).
    /// </summary>
    private Transform3D EvaluateLocalRenderTransform()
    {
        AircraftState state = _localSim!.State;
        if (_poseMode == RenderPoseMode.Latest || !_localPose.HasLatest)
        {
            _gridErrorSmoother.Apply(state.Position, state.Orientation, out _viewPosition, out _viewOrientation);
            if (_combat is not null)
            {
                _combat.RenderTimeOffsetSeconds = 0.0;
            }
            if (_storeVisual is not null)
            {
                _storeVisual.RenderTimeOffsetSeconds = 0.0;
            }
            if (_localGlobe is { } latestGlobe)
            {
                _ecefErrorSmoother.Apply(
                    latestGlobe.PositionEcef, latestGlobe.OrientationEcef, out Vec3 smEcefPos, out Quat smEcefOri);
                return _renderOrigin.Globe!.EcefTransform(smEcefOri, smEcefPos);
            }
            return SimBridge.ToGodot(_viewOrientation, _viewPosition, _renderOrigin);
        }

        double alpha = Engine.GetPhysicsInterpolationFraction();
        RenderPose pose = _localPose.Evaluate(_poseMode, alpha, PhysicsDt);
        _gridErrorSmoother.Apply(pose.Position, pose.Orientation, out _viewPosition, out _viewOrientation);
        double offset = RenderPoseModel.TimeOffsetSeconds(_poseMode, alpha, PhysicsDt);
        if (_combat is not null)
        {
            _combat.RenderTimeOffsetSeconds = offset;
        }

        if (_storeVisual is not null)
        {
            _storeVisual.RenderTimeOffsetSeconds = offset;
        }

        if (_localGlobe is not null && _localEcefPose.HasLatest)
        {
            RenderPose ecef = _localEcefPose.Evaluate(_poseMode, alpha, PhysicsDt);
            _ecefErrorSmoother.Apply(ecef.Position, ecef.Orientation, out Vec3 smEcefPos, out Quat smEcefOri);
            return _renderOrigin.Globe!.EcefTransform(smEcefOri, smEcefPos);
        }

        return SimBridge.ToGodot(_viewOrientation, _viewPosition, _renderOrigin);
    }

    /// <summary>Remote-pose clock, read once per frame: microsecond resolution with a render-time
    /// pose mode (the millisecond clock alone moves remotes in 1 ms steps), unchanged in Latest.</summary>
    private double RemotePoseClockSeconds() => _poseMode == RenderPoseMode.Latest
        ? Time.GetTicksMsec() / 1000.0
        : Time.GetTicksUsec() / 1_000_000.0;
}
