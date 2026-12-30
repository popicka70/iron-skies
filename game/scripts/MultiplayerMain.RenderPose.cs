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
    // Flat-world grid track or --globe authoritative ECEF track. Both _playerVisual and the local
    // camera consume the single _localRenderTransform evaluated once per rendered frame so the
    // cockpit and camera never separate under UTM scale distortion or reconciliation smoothing.
    private RenderPoseTrack _localPose;
    private RenderPoseTrack _localEcefPose;
    private Transform3D _localRenderTransform = Transform3D.Identity;
    private bool _hasLocalRenderTransform;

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

        if (_localGlobe is { } flight)
        {
            _localEcefPose.BeginTick(flight.PositionEcef, flight.OrientationEcef);
        }
        else
        {
            _localPose.BeginTick(_localSim.State.Position, _localSim.State.Orientation);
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
        if (_localGlobe is { } flight)
        {
            _localEcefPose.EndTick(flight.PositionEcef, flight.OrientationEcef, flight.VelocityEcef,
                state.AngularVelocityBody);
        }
        else
        {
            _localPose.EndTick(state.Position, state.Orientation, state.VelocityEnu, state.AngularVelocityBody);
        }
    }

    /// <summary>
    /// Resets the render-pose interpolation endpoints cleanly to the current physics pose
    /// after a hard snap, welcome, or respawn so extrapolation never overshoots across a teleport.
    /// </summary>
    private void ResetRenderPoseTrackToCurrent()
    {
        _hasLocalRenderTransform = false;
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
    /// Rebases the active render-pose track onto a reconciled physics pose while preserving
    /// velocity/rate continuity so <see cref="RenderPoseMode.Extrapolate"/> does not drop for
    /// one frame on every server replay.
    /// </summary>
    private void RebaseRenderPoseTrackContinuously()
    {
        if (_localSim is null)
        {
            return;
        }

        AircraftState state = _localSim.State;
        if (_localGlobe is { } flight)
        {
            _localEcefPose.RebaseContinuously(
                flight.PositionEcef, flight.OrientationEcef, flight.VelocityEcef,
                state.AngularVelocityBody, PhysicsDt);
        }
        else
        {
            _localPose.RebaseContinuously(
                state.Position, state.Orientation, state.VelocityEnu,
                state.AngularVelocityBody, PhysicsDt);
        }
    }

    private double CurrentRenderPoseAlpha() =>
        _poseMode == RenderPoseMode.Latest ? 0.0 : Engine.GetPhysicsInterpolationFraction();

    private RenderPose EvaluateLocalGridBasePose(double alpha)
    {
        AircraftState state = _localSim!.State;
        if (_poseMode == RenderPoseMode.Latest || !_localPose.HasLatest)
        {
            return new RenderPose(state.Position, state.Orientation);
        }

        return _localPose.Evaluate(_poseMode, alpha, PhysicsDt);
    }

    private RenderPose EvaluateLocalEcefBasePose(double alpha)
    {
        var flight = _localGlobe!;
        if (_poseMode == RenderPoseMode.Latest || !_localEcefPose.HasLatest)
        {
            return new RenderPose(flight.PositionEcef, flight.OrientationEcef);
        }

        return _localEcefPose.Evaluate(_poseMode, alpha, PhysicsDt);
    }

    /// <summary>
    /// Evaluates the local aircraft's single authoritative render transform once per rendered
    /// frame (shared identically by <c>_playerVisual</c> and <c>UpdateCamera</c>) and sets the
    /// tracer/store render time offset (spec 0042 S2 + ADR-0066 Pillar 2).
    /// </summary>
    private Transform3D EvaluateLocalRenderTransform()
    {
        double alpha = CurrentRenderPoseAlpha();
        bool useTrack = _poseMode != RenderPoseMode.Latest
            && (_localGlobe is not null ? _localEcefPose.HasLatest : _localPose.HasLatest);
        double offset = useTrack
            ? RenderPoseModel.TimeOffsetSeconds(_poseMode, alpha, PhysicsDt)
            : 0.0;
        if (_combat is not null)
        {
            _combat.RenderTimeOffsetSeconds = offset;
        }

        if (_storeVisual is not null)
        {
            _storeVisual.RenderTimeOffsetSeconds = offset;
        }

        Transform3D xform;
        if (_localGlobe is not null)
        {
            RenderPose ecef = EvaluateLocalEcefBasePose(alpha);
            _ecefErrorSmoother.Apply(ecef.Position, ecef.Orientation, out Vec3 smEcefPos, out Quat smEcefOri);
            xform = _renderOrigin.Globe!.EcefTransform(smEcefOri, smEcefPos);
        }
        else
        {
            RenderPose grid = EvaluateLocalGridBasePose(alpha);
            _gridErrorSmoother.Apply(grid.Position, grid.Orientation, out Vec3 smGridPos, out Quat smGridOri);
            xform = SimBridge.ToGodot(smGridOri, smGridPos, _renderOrigin);
        }

        _localRenderTransform = xform;
        _hasLocalRenderTransform = true;
        return xform;
    }

    /// <summary>Remote-pose clock, read once per frame: microsecond resolution with a render-time
    /// pose mode (the millisecond clock alone moves remotes in 1 ms steps), unchanged in Latest.</summary>
    private double RemotePoseClockSeconds() => _poseMode == RenderPoseMode.Latest
        ? Time.GetTicksMsec() / 1000.0
        : Time.GetTicksUsec() / 1_000_000.0;
}
