using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// One scripted fixed-AGL polyline path (spec 0010 P12 / spec 0017) in local
/// extended EPSG:32630 east/north metres, plus deterministic kinematic pose stepping
/// shared by flat and round-Earth (<c>--globe</c>) test modes.
/// </summary>
public sealed class StructuresFlightPath
{
    public const double DefaultAltitudeTauSeconds = 1.0;
    public const double MaxPitchRadians = 0.14;
    public const double MinimumLengthMeters = 100.0;

    private readonly (double East, double North)[] _points;
    private readonly double[] _cumulative;

    public readonly record struct SamplePoint(double East, double North, double HeadingRad);

    public readonly record struct FixedAglPose(
        double East,
        double North,
        double HeadingRad,
        double Altitude,
        Quat Orientation,
        Vec3 VelocityEnu);

    public readonly record struct FixedAglStep(
        double Distance,
        bool Finished,
        double East,
        double North,
        double HeadingRad,
        double Altitude,
        Quat Orientation,
        Vec3 VelocityEnu);

    private StructuresFlightPath(
        string name,
        (double East, double North)[] points,
        double[] cumulative)
    {
        Name = name;
        _points = points;
        _cumulative = cumulative;
    }

    public string Name { get; }

    public IReadOnlyList<(double East, double North)> Points => _points;

    public double Length => _cumulative[^1];

    public static StructuresFlightPath Create(
        string name,
        IReadOnlyList<(double East, double North)> points)
    {
        ArgumentNullException.ThrowIfNull(name);
        ArgumentNullException.ThrowIfNull(points);
        if (points.Count < 2)
        {
            throw new ArgumentException($"{name}: needs at least two points", nameof(points));
        }

        var copy = new (double East, double North)[points.Count];
        var cumulative = new double[points.Count];
        copy[0] = points[0];
        for (int i = 1; i < points.Count; i++)
        {
            copy[i] = points[i];
            double dx = copy[i].East - copy[i - 1].East;
            double dy = copy[i].North - copy[i - 1].North;
            cumulative[i] = cumulative[i - 1] + DeterministicMath.Sqrt(dx * dx + dy * dy);
        }

        if (cumulative[^1] < MinimumLengthMeters)
        {
            throw new ArgumentException($"{name}: path shorter than {MinimumLengthMeters:F0} m", nameof(points));
        }

        return new StructuresFlightPath(name, copy, cumulative);
    }

    public SamplePoint Sample(double distance)
    {
        double clamped = DeterministicMath.Clamp(distance, 0.0, Length);
        int segment = 0;
        while (segment < _points.Length - 2
            && clamped > _cumulative[segment + 1])
        {
            segment++;
        }

        (double East, double North) from = _points[segment];
        (double East, double North) to = _points[segment + 1];
        double segmentLength = _cumulative[segment + 1] - _cumulative[segment];
        double t = segmentLength > 1e-9
            ? (clamped - _cumulative[segment]) / segmentLength
            : 0.0;
        double dx = to.East - from.East;
        double dy = to.North - from.North;
        double heading = DeterministicMath.Atan2(dx, dy);
        return new SamplePoint(from.East + dx * t, from.North + dy * t, heading);
    }

    public static FixedAglPose StartFixedAgl(
        StructuresFlightPath path,
        double speedMs,
        double aglMeters,
        double groundHeightMeters)
    {
        ArgumentNullException.ThrowIfNull(path);
        SamplePoint start = path.Sample(0.0);
        double altitude = groundHeightMeters + aglMeters;
        Quat orientation = Quat.FromHeading(start.HeadingRad);
        Vec3 velocityEnu = orientation.Rotate(new Vec3(speedMs, 0.0, 0.0));
        return new FixedAglPose(
            start.East,
            start.North,
            start.HeadingRad,
            altitude,
            orientation,
            velocityEnu);
    }

    /// <summary>
    /// Advances one fixed-AGL kinematic step. <paramref name="gridScale"/> converts
    /// physical distance (<c>speedMs * dt</c>) into local EPSG:32630 grid metres
    /// (<c>1.0</c> in flat mode, <c>Utm.Scale</c> in <c>--globe</c> mode).
    /// </summary>
    public static FixedAglStep StepFixedAgl(
        StructuresFlightPath path,
        double currentDistance,
        double currentAltitude,
        double speedMs,
        double aglMeters,
        double dt,
        double gridScale,
        Func<double, double, double> groundHeightAt)
    {
        ArgumentNullException.ThrowIfNull(path);
        ArgumentNullException.ThrowIfNull(groundHeightAt);
        if (dt <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(dt), "Timestep must be positive.");
        }

        if (speedMs <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(speedMs), "Speed must be positive.");
        }

        if (gridScale <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(gridScale), "Grid scale must be positive.");
        }

        double nextDistance = currentDistance + speedMs * gridScale * dt;
        bool finished = nextDistance >= path.Length;
        double clamped = DeterministicMath.Min(nextDistance, path.Length);
        SamplePoint sample = path.Sample(clamped);

        double target = groundHeightAt(sample.East, sample.North) + aglMeters;
        double blend = 1.0 - DeterministicMath.Exp(-dt / DefaultAltitudeTauSeconds);
        double nextAltitude = currentAltitude + (target - currentAltitude) * blend;
        double climbRate = (nextAltitude - currentAltitude) / dt;
        double pitch = DeterministicMath.Clamp(
            DeterministicMath.Atan2(climbRate, speedMs),
            -MaxPitchRadians,
            MaxPitchRadians);
        Quat orientation = (Quat.FromHeading(sample.HeadingRad)
            * Quat.FromAxisAngle(Vec3.UnitY, pitch)).Normalized();
        Vec3 velocityEnu = orientation.Rotate(new Vec3(speedMs, 0.0, 0.0));

        return new FixedAglStep(
            nextDistance,
            finished,
            sample.East,
            sample.North,
            sample.HeadingRad,
            nextAltitude,
            orientation,
            velocityEnu);
    }
}
