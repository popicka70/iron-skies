using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Converts between the simulation's ENU frame (X east, Y north, Z up) and
/// Godot's right-handed Y-up frame (X right, Y up, −Z forward).
/// The simulation is double precision; Godot's transform is float32.
/// </summary>
public static class SimBridge
{
    public static Vector3 ToGodot(Vec3 v) => new((float)v.X, (float)v.Z, (float)-v.Y);

    /// <summary>Absolute ENU to camera-relative float render space (ADR-0006).</summary>
    public static Vector3 ToGodot(Vec3 v, RenderOrigin origin) => origin.Globe?.Position(v) ?? new(
        (float)(v.X - origin.East), (float)v.Z, (float)-(v.Y - origin.North));

    public static Vec3 ToSim(Vector3 v) => new(v.X, -v.Z, v.Y);

    /// <summary>Render-space Godot position back to absolute ENU (height preserved).</summary>
    public static Vec3 ToSim(Vector3 v, RenderOrigin origin) => origin.Globe?.GridPosition(v) ?? new(
        v.X + origin.East, origin.North - v.Z, v.Y);

    /// <summary>
    /// Builds the Godot basis from the body axes. Local +X is right, +Y is up and
    /// +Z is backward, so the aircraft's nose points along Godot's forward (−Z).
    /// </summary>
    public static Basis ToGodot(Quat orientation)
    {
        Vec3 right = orientation.Rotate(Vec3.UnitY);
        Vec3 up = -orientation.Rotate(Vec3.UnitZ);
        Vec3 back = -orientation.Rotate(Vec3.UnitX);
        return new Basis(ToGodot(right), ToGodot(up), ToGodot(back));
    }

    public static Transform3D ToGodot(Quat orientation, Vec3 position) =>
        new(ToGodot(orientation), ToGodot(position));

    public static Transform3D ToGodot(
        Quat orientation, Vec3 position, RenderOrigin origin) =>
        new(origin.Globe?.Orientation(position, ToGodot(orientation)) ?? ToGodot(orientation),
            ToGodot(position, origin));

    /// <summary>
    /// Returns the active <see cref="IObstacleField"/>, wrapping <see cref="GlobeFlight"/>'s
    /// per-tick local tangent integration frame when running in round-Earth mode so
    /// aircraft crash queries project into theatre-local UTM + orthometric MSL space.
    /// </summary>
    internal static IObstacleField ObstaclesFor(
        IObstacleField obstacles, GlobeFlight? globe = null)
    {
        if (globe is null || obstacles is NoObstacles)
        {
            return obstacles;
        }

        if (obstacles is IDestructibleObstacleField destructible)
        {
            return new FrameProjectedObstacleField(
                destructible, new GlobeFlightObstacleMapper(globe));
        }

        return obstacles;
    }

    private sealed class GlobeFlightObstacleMapper : IObstacleCoordinateMapper
    {
        private readonly GlobeFlight _globe;

        public GlobeFlightObstacleMapper(GlobeFlight globe)
        {
            _globe = globe;
        }

        public bool TryToObstacleSpace(
            Vec3 callerPoint, out Vec3 obstaclePoint, out double horizontalScale) =>
            _globe.TryIntegrationLocalToObstacleSpace(
                callerPoint, out obstaclePoint, out horizontalScale);
    }

    /// <summary>
    /// Returns the active <see cref="IForestCanopyQuery"/> when forests are enabled,
    /// wrapping <see cref="GlobeFlight"/>'s local integration frame when running in
    /// round-Earth mode, or <c>null</c> when forests are disabled (<c>--no-forests</c>
    /// or missing bundle).
    /// </summary>
    internal static IForestCanopyQuery? ForestCanopyFor(
        ForestStreamer? forests, GlobeFlight? globe = null)
    {
        if (forests is null || !forests.Enabled)
        {
            return null;
        }

        return globe is null ? forests : new GlobeForestCanopyQuery(forests, globe);
    }

    private sealed class GlobeForestCanopyQuery : IForestCanopyQuery
    {
        private readonly ForestStreamer _forests;
        private readonly GlobeFlight _globe;

        public GlobeForestCanopyQuery(ForestStreamer forests, GlobeFlight globe)
        {
            _forests = forests;
            _globe = globe;
        }

        public double CanopyHeightAt(double eastMeters, double northMeters)
        {
            (double east, double north) = _globe.IntegrationLocalToGrid(eastMeters, northMeters);
            return _forests.CanopyHeightAt(east, north);
        }
    }
}
