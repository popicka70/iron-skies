using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

/// <summary>
/// Pure-C# deterministic projection helpers mapping WGS84 ECEF or local tangent frames
/// into flat theatre-local UTM + orthometric MSL obstacle space (spec 0021).
/// Zero allocations and zero Godot dependencies.
/// </summary>
internal static class GlobeObstacleMapping
{
    internal static bool TryEcefToObstacleSpace(
        Vec3 ecef,
        double originEasting,
        double originNorthing,
        GlobeDatum datum,
        out Vec3 obstaclePoint,
        out double horizontalScale)
    {
        if (!double.IsFinite(ecef.X) || !double.IsFinite(ecef.Y) || !double.IsFinite(ecef.Z)
            || (ecef.X == 0.0 && ecef.Y == 0.0 && ecef.Z == 0.0))
        {
            obstaclePoint = default;
            horizontalScale = 0.0;
            return false;
        }

        Geodetic geo = FromEcef(ecef);
        if (!TryProject(geo, out Utm utm)
            || !datum.TryOrthometricHeight(geo, out double msl))
        {
            obstaclePoint = default;
            horizontalScale = 0.0;
            return false;
        }

        obstaclePoint = new Vec3(
            utm.East - originEasting,
            utm.North - originNorthing,
            msl);
        horizontalScale = utm.Scale;
        return true;
    }
}

/// <summary>
/// Maps WGS84 ECEF coordinates directly into theatre-local UTM + orthometric MSL obstacle space.
/// </summary>
internal sealed class GlobeEcefObstacleMapper : IObstacleCoordinateMapper
{
    private readonly double _originEasting;
    private readonly double _originNorthing;
    private readonly GlobeDatum _datum;

    internal GlobeEcefObstacleMapper(double originEasting, double originNorthing, GlobeDatum datum)
    {
        ArgumentNullException.ThrowIfNull(datum);
        _originEasting = originEasting;
        _originNorthing = originNorthing;
        _datum = datum;
    }

    public bool TryToObstacleSpace(
        Vec3 callerPoint,
        out Vec3 obstaclePoint,
        out double horizontalScale) =>
        GlobeObstacleMapping.TryEcefToObstacleSpace(
            callerPoint, _originEasting, _originNorthing, _datum,
            out obstaclePoint, out horizontalScale);
}

/// <summary>
/// Maps local ENU coordinates in a <see cref="GlobeGeodesy.Frame"/> tangent frame
/// into theatre-local UTM + orthometric MSL obstacle space.
/// </summary>
internal sealed class GlobeTangentObstacleMapper : IObstacleCoordinateMapper
{
    private readonly double _originEasting;
    private readonly double _originNorthing;
    private readonly GlobeDatum _datum;

    internal GlobeTangentObstacleMapper(
        Frame frame,
        double originEasting,
        double originNorthing,
        GlobeDatum datum)
    {
        ArgumentNullException.ThrowIfNull(datum);
        Frame = frame;
        _originEasting = originEasting;
        _originNorthing = originNorthing;
        _datum = datum;
    }

    internal Frame Frame { get; set; }

    public bool TryToObstacleSpace(
        Vec3 callerPoint,
        out Vec3 obstaclePoint,
        out double horizontalScale) =>
        GlobeObstacleMapping.TryEcefToObstacleSpace(
            Frame.ToEcef(callerPoint), _originEasting, _originNorthing, _datum,
            out obstaclePoint, out horizontalScale);
}
