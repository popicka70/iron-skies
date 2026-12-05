using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// One route point followed by a formation leader.
/// </summary>
public readonly record struct FormationRouteWaypoint(
    Vec3 Position,
    double TargetAirspeedMs,
    double ClimbRateMs);

/// <summary>
/// Gentle route-following autopilot for heavy aircraft. It banks toward each waypoint,
/// limits climb/descent and holds the waypoint airspeed with throttle.
/// </summary>
public sealed class FormationLeaderPilot
{
    private readonly FormationRouteWaypoint[] _route;
    private readonly double _commandBankLimitRad;
    private readonly double _waypointPassRadiusMeters;
    private readonly double _turnLookAheadScale;
    private readonly IFlightNavigation? _navigation;
    private readonly bool _controlFlightPathAngle;
    private double _throttleIntegral;
    private int _waypointIndex;

    public FormationLeaderPilot(
        FormationRouteWaypoint[] route,
        double bankLimitRad = 20.0 * DeterministicMath.DegToRad,
        double waypointPassRadiusMeters = 300.0,
        double turnLookAheadScale = 1.0,
        IFlightNavigation? navigation = null,
        bool controlFlightPathAngle = false)
    {
        if (route is not { Length: > 0 })
        {
            throw new ArgumentException("A formation route needs at least one waypoint.", nameof(route));
        }

        if (!double.IsFinite(bankLimitRad)
            || bankLimitRad <= 0.0
            || bankLimitRad > 20.0 * DeterministicMath.DegToRad)
        {
            throw new ArgumentOutOfRangeException(
                nameof(bankLimitRad), "Heavy-aircraft bank limit must be in (0, 20] degrees.");
        }

        if (!double.IsFinite(waypointPassRadiusMeters)
            || waypointPassRadiusMeters <= 0.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(waypointPassRadiusMeters),
                "Waypoint pass radius must be finite and positive.");
        }

        if (!double.IsFinite(turnLookAheadScale)
            || turnLookAheadScale <= 0.0
            || turnLookAheadScale > 1.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(turnLookAheadScale),
                "Turn look-ahead scale must be in (0, 1].");
        }

        for (int i = 0; i < route.Length; i++)
        {
            if (!route[i].Position.IsFinite
                || !double.IsFinite(route[i].TargetAirspeedMs)
                || route[i].TargetAirspeedMs <= 0.0
                || !double.IsFinite(route[i].ClimbRateMs)
                || route[i].ClimbRateMs <= 0.0)
            {
                throw new ArgumentException(
                    "Route positions, airspeeds and climb rates must be finite and positive.",
                    nameof(route));
            }
        }

        _route = new FormationRouteWaypoint[route.Length];
        Array.Copy(route, _route, route.Length);
        _commandBankLimitRad = DeterministicMath.Max(
            bankLimitRad - 2.0 * DeterministicMath.DegToRad,
            bankLimitRad * 0.5);
        _waypointPassRadiusMeters = waypointPassRadiusMeters;
        _turnLookAheadScale = turnLookAheadScale;
        _navigation = navigation;
        _controlFlightPathAngle = controlFlightPathAngle;
    }

    public int WaypointIndex => _waypointIndex;
    public int WaypointsRemaining => _route.Length - _waypointIndex;
    public bool RouteComplete => _waypointIndex >= _route.Length;
    public double DesiredBankRad { get; private set; }
    public double DesiredThrottle { get; private set; } = 0.68;

    /// <summary>
    /// Returns pilot controls for the next deterministic simulation tick.
    /// </summary>
    public Controls Compute(
        AircraftState self,
        double dt,
        double targetAirspeedScale = 1.0)
    {
        if (dt <= 0.0 || !double.IsFinite(dt))
        {
            throw new ArgumentOutOfRangeException(nameof(dt), "Tick duration must be positive.");
        }

        if (!double.IsFinite(targetAirspeedScale)
            || targetAirspeedScale <= 0.0
            || targetAirspeedScale > 1.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(targetAirspeedScale), "Target airspeed scale must be in (0, 1].");
        }

        Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = self.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -self.Orientation.Rotate(Vec3.UnitZ);
        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(
            forward.Z,
            DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        Vec3 toWaypoint = Difference(self.Position,
            (RouteComplete ? _route[^1] : CurrentWaypoint).Position);
        while (!RouteComplete && toWaypoint.Length <= _waypointPassRadiusMeters)
        {
            _waypointIndex++;
            if (!RouteComplete)
                toWaypoint = Difference(self.Position, CurrentWaypoint.Position);
        }

        FormationRouteWaypoint waypoint = RouteComplete
            ? _route[_route.Length - 1]
            : CurrentWaypoint;
        Vec3 toAim = toWaypoint;
        if (RouteComplete)
        {
            Vec3 finalDirection = _route.Length > 1
                ? Difference(_route[_route.Length - 2].Position, _route[_route.Length - 1].Position)
                    .NormalizedOrZero()
                : self.Orientation.Rotate(Vec3.UnitX);
            toAim = _navigation is null
                ? self.Position + finalDirection * 10_000.0 - self.Position
                : (_route.Length > 1
                    ? _navigation.Transport(_route[_route.Length - 2].Position, self.Position, finalDirection)
                    : finalDirection) * 10_000.0;
        }
        else if (_waypointIndex + 1 < _route.Length)
        {
            double distance = toWaypoint.Length;
            double speed = DeterministicMath.Max(self.VelocityEnu.Length, 35.0);
            double tanBank = DeterministicMath.Sin(_commandBankLimitRad)
                / DeterministicMath.Cos(_commandBankLimitRad);
            double lookAheadMeters = speed * speed
                / (9.80665 * tanBank)
                * _turnLookAheadScale;
            if (distance < lookAheadMeters)
            {
                double blend = (1.0 - distance / lookAheadMeters) * 0.35;
                Vec3 next = _route[_waypointIndex + 1].Position;
                toAim = _navigation is null
                    ? waypoint.Position * (1.0 - blend) + next * blend - self.Position
                    : toWaypoint * (1.0 - blend) + Difference(self.Position, next) * blend;
            }
        }

        double desiredHeading = DeterministicMath.Atan2(toAim.X, toAim.Y);
        double headingError = NormalizeAngle(desiredHeading - heading);
        DesiredBankRad = DeterministicMath.Clamp(
            headingError * 1.3,
            -_commandBankLimitRad,
            _commandBankLimitRad);

        double horizontalSpeed = DeterministicMath.Sqrt(
            self.VelocityEnu.X * self.VelocityEnu.X
            + self.VelocityEnu.Y * self.VelocityEnu.Y);
        double airspeed = self.VelocityEnu.Length;
        double altitudeError = waypoint.Position.Z - self.Position.Z;
        double climbRate = DeterministicMath.Clamp(
            altitudeError * 0.08,
            -waypoint.ClimbRateMs,
            waypoint.ClimbRateMs);
        double desiredPitch = DeterministicMath.Atan2(
            climbRate,
            DeterministicMath.Max(horizontalSpeed, 20.0));
        if (_controlFlightPathAngle)
        {
            // A flight-path angle is not pitch. Preserve the observed lift
            // angle in globe cruise instead of descending to establish it.
            double flightPath = DeterministicMath.Atan2(self.VelocityEnu.Z, horizontalSpeed);
            desiredPitch += pitch - flightPath;
        }

        if (self.Position.Z < 300.0)
        {
            DesiredBankRad *= 0.5;
            desiredPitch = 0.3;
        }

        double targetAirspeed = waypoint.TargetAirspeedMs * targetAirspeedScale;
        double speedError = targetAirspeed - airspeed;
        _throttleIntegral = DeterministicMath.Clamp(
            _throttleIntegral + speedError * dt,
            -100.0,
            250.0);
        DesiredThrottle = DeterministicMath.Clamp(
            0.68 + speedError * 0.012 + _throttleIntegral * 0.001,
            0.08,
            1.0);

        double aileron = DeterministicMath.Clamp(
            (DesiredBankRad - bank) * 5.5 - self.AngularVelocityBody.X * 1.20,
            -1.0,
            1.0);
        double elevator = DeterministicMath.Clamp(
            (desiredPitch - pitch) * 2.6 - self.AngularVelocityBody.Y * 0.55,
            -1.0,
            1.0);
        double rudder = DeterministicMath.Clamp(
            headingError * 0.30 - self.AngularVelocityBody.Z * 0.50,
            -0.6,
            0.6);

        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: DesiredThrottle,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            Mixture: 0.9,
            Fire: false);
    }

    private FormationRouteWaypoint CurrentWaypoint => _route[_waypointIndex];

    private Vec3 Difference(Vec3 from, Vec3 to) => _navigation?.Displacement(from, to) ?? (to - from);

    private static double NormalizeAngle(double angle)
    {
        while (angle > DeterministicMath.Pi)
        {
            angle -= DeterministicMath.TwoPi;
        }

        while (angle < -DeterministicMath.Pi)
        {
            angle += DeterministicMath.TwoPi;
        }

        return angle;
    }
}
