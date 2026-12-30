using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Which simulated instant a rendered frame shows (spec 0038 L1, <c>--pose-mode</c>). The
/// simulation steps at a fixed rate; a frame falls a fraction <c>alpha</c> of a tick past
/// the latest tick (Godot's fixed-step remainder).
/// </summary>
public enum RenderPoseMode
{
    /// <summary>The latest whole tick (behaviour before spec 0038): motion per frame is a
    /// whole number of ticks, so it judders against the real frame interval.</summary>
    Latest,

    /// <summary>Between the previous and the latest tick at <c>alpha</c>: exact past states,
    /// even motion, <c>(1 − alpha)</c> of a tick of added visual latency.</summary>
    Interpolate,

    /// <summary>The latest tick advanced by its velocity and body rate over <c>alpha</c> of a
    /// tick: no added latency, a small error under acceleration.</summary>
    Extrapolate,
}

/// <summary>A render-side pose in the simulation frame (double precision).</summary>
public readonly record struct RenderPose(Vec3 Position, Quat Orientation);

/// <summary>
/// The last two tick states of one simulated body, kept for drawing it at render time
/// (spec 0038 L1). The host records the state before a physics callback's tick
/// (<see cref="BeginTick"/>) and after it (<see cref="EndTick"/>); <see cref="Evaluate"/>
/// is a pure read. The simulation state is never written. Value type, zero allocations.
/// </summary>
public struct RenderPoseTrack
{
    /// <summary>A step longer than this (respawn, reset, network correction) is not
    /// interpolated: the latest state is drawn.</summary>
    public const double SnapDistanceMeters = 50.0;

    /// <summary>Same for a rotation of more than about 30 degrees in one step.</summary>
    public const double SnapMinQuatDot = 0.9659258;

    private Vec3 _previousPosition;
    private Quat _previousOrientation;
    private Vec3 _position;
    private Quat _orientation;
    private Vec3 _velocity;
    private Vec3 _angularVelocityBody;
    private bool _hasPrevious;
    private bool _hasLatest;

    public readonly bool HasLatest => _hasLatest;

    /// <summary>The state before this physics callback's tick: the previous tick.</summary>
    public void BeginTick(Vec3 position, Quat orientation)
    {
        _previousPosition = position;
        _previousOrientation = orientation;
        _hasPrevious = true;
    }

    /// <summary>The state after the callback's tick: the latest tick. When no tick ran in
    /// the callback, both states are equal and the body is drawn still.</summary>
    public void EndTick(Vec3 position, Quat orientation, Vec3 velocity, Vec3 angularVelocityBody)
    {
        _position = position;
        _orientation = orientation;
        _velocity = velocity;
        _angularVelocityBody = angularVelocityBody;
        _hasLatest = true;
    }

    /// <summary>
    /// Rebases the track onto a reconciled physics pose while preserving velocity/rate continuity
    /// so render-time extrapolation or interpolation does not drop for one frame after a network
    /// replay. When the body is stationary (zero velocity and angular rate), both endpoints stay
    /// equal so the body stays still.
    /// </summary>
    public void RebaseContinuously(
        Vec3 position, Quat orientation, Vec3 velocity, Vec3 angularVelocityBody, double stepSeconds)
    {
        const double epsSq = 1e-8;
        if (double.IsFinite(stepSeconds) && stepSeconds > 0.0
            && (velocity.LengthSquared > epsSq || angularVelocityBody.LengthSquared > epsSq))
        {
            _previousPosition = position - velocity * stepSeconds;
            _previousOrientation = Quat.Integrate(orientation, -angularVelocityBody, stepSeconds);
        }
        else
        {
            _previousPosition = position;
            _previousOrientation = orientation;
        }

        _position = position;
        _orientation = orientation;
        _velocity = velocity;
        _angularVelocityBody = angularVelocityBody;
        _hasPrevious = true;
        _hasLatest = true;
    }

    public void Reset()
    {
        _hasPrevious = false;
        _hasLatest = false;
    }

    /// <summary>
    /// Pose at <paramref name="alpha"/> (clamped to [0, 1]) of a tick of
    /// <paramref name="stepSeconds"/> past the latest tick: the latest tick itself for
    /// <see cref="RenderPoseMode.Latest"/>, the previous-to-latest blend (one tick behind) for
    /// <see cref="RenderPoseMode.Interpolate"/>, the latest tick advanced by its rates for
    /// <see cref="RenderPoseMode.Extrapolate"/>. Falls back to the latest state on a snap
    /// (see <see cref="SnapDistanceMeters"/>), without a previous state, and while the body
    /// stands still.
    /// </summary>
    public readonly RenderPose Evaluate(RenderPoseMode mode, double alpha, double stepSeconds)
    {
        var latest = new RenderPose(_position, _orientation);
        if (mode == RenderPoseMode.Latest || !_hasPrevious || !_hasLatest || IsSnap())
        {
            return latest;
        }

        double a = double.IsFinite(alpha) ? DeterministicMath.Clamp(alpha, 0.0, 1.0) : 1.0;
        if (mode == RenderPoseMode.Interpolate)
        {
            return new RenderPose(
                _previousPosition + (_position - _previousPosition) * a,
                RenderPoseModel.Slerp(_previousOrientation, _orientation, a));
        }

        // Extrapolate. A body that did not move in its latest tick (crashed, frozen, paused
        // replay) keeps its pose even if a stale velocity remains in its state.
        if (_position.Equals(_previousPosition) && _orientation.Equals(_previousOrientation))
        {
            return latest;
        }

        double h = a * stepSeconds;
        return new RenderPose(
            _position + _velocity * h,
            Quat.Integrate(_orientation, _angularVelocityBody, h));
    }

    private readonly bool IsSnap()
    {
        Vec3 step = _position - _previousPosition;
        if (!(step.LengthSquared <= SnapDistanceMeters * SnapDistanceMeters))
        {
            return true;
        }

        double dot = _previousOrientation.X * _orientation.X + _previousOrientation.Y * _orientation.Y
            + _previousOrientation.Z * _orientation.Z + _previousOrientation.W * _orientation.W;
        return !(DeterministicMath.Abs(dot) >= SnapMinQuatDot);
    }
}

/// <summary>Spec 0038 L1 helpers shared by single player, multiplayer and the tracers.</summary>
public static class RenderPoseModel
{
    /// <summary>Parses <c>latest|interpolate|extrapolate</c> (case-insensitive).</summary>
    public static bool TryParse(string? text, out RenderPoseMode mode)
    {
        switch (text?.Trim().ToLowerInvariant())
        {
            case "latest":
                mode = RenderPoseMode.Latest;
                return true;
            case "interpolate":
            case "interp":
                mode = RenderPoseMode.Interpolate;
                return true;
            case "extrapolate":
            case "extrap":
                mode = RenderPoseMode.Extrapolate;
                return true;
            default:
                mode = RenderPoseMode.Latest;
                return false;
        }
    }

    public static string ToConfigString(RenderPoseMode mode) => mode switch
    {
        RenderPoseMode.Interpolate => "interpolate",
        RenderPoseMode.Extrapolate => "extrapolate",
        _ => "latest",
    };

    /// <summary>
    /// Render time minus the latest tick's time, in seconds: 0 for
    /// <see cref="RenderPoseMode.Latest"/>, <c>(alpha − 1) · step</c> (≤ 0) for
    /// <see cref="RenderPoseMode.Interpolate"/>, <c>alpha · step</c> (≥ 0) for
    /// <see cref="RenderPoseMode.Extrapolate"/>. Bodies without a two-tick history
    /// (projectiles, falling stores) are drawn at <c>position + velocity · offset</c>.
    /// </summary>
    public static double TimeOffsetSeconds(RenderPoseMode mode, double alpha, double stepSeconds)
    {
        double a = double.IsFinite(alpha) ? DeterministicMath.Clamp(alpha, 0.0, 1.0) : 1.0;
        return mode switch
        {
            RenderPoseMode.Interpolate => (a - 1.0) * stepSeconds,
            RenderPoseMode.Extrapolate => a * stepSeconds,
            _ => 0.0,
        };
    }

    /// <summary>Shortest-arc spherical interpolation, <paramref name="t"/> in [0, 1].</summary>
    public static Quat Slerp(Quat a, Quat b, double t)
    {
        double dot = a.X * b.X + a.Y * b.Y + a.Z * b.Z + a.W * b.W;
        if (dot < 0.0)
        {
            b = new Quat(-b.X, -b.Y, -b.Z, -b.W);
            dot = -dot;
        }

        // Below ~0.4 degrees apart (every per-tick step) slerp and nlerp agree to 1e-12.
        if (dot > 0.999995)
        {
            return Quat.Nlerp(a, b, t);
        }

        double halfTheta = DeterministicMath.Acos(DeterministicMath.Clamp(dot, -1.0, 1.0));
        double sinHalfTheta = DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - dot * dot));
        if (sinHalfTheta <= 1e-9)
        {
            return Quat.Nlerp(a, b, t);
        }

        double w0 = DeterministicMath.Sin((1.0 - t) * halfTheta) / sinHalfTheta;
        double w1 = DeterministicMath.Sin(t * halfTheta) / sinHalfTheta;
        return new Quat(
            a.X * w0 + b.X * w1,
            a.Y * w0 + b.Y * w1,
            a.Z * w0 + b.Z * w1,
            a.W * w0 + b.W * w1).Normalized();
    }
}
