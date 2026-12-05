using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

// Solo prototype: only the aircraft and terrain contact are frame-aware. The legacy
// UI and streaming callers see a mirrored UTM position and local grid orientation.
internal sealed class GlobeFlight : IGroundSurface
{
    private readonly GlobeRender _world;
    private readonly IGroundSurface _ground;
    private readonly bool _normalGravity;
    private readonly Vec3 _startSurface;
    private Vec3 _position, _velocity;
    private Vec3 _forward, _right, _down;
    private Frame _integrationFrame, _gridFrame;
    private double _height;

    internal GlobeFlight(GlobeRender world, IGroundSurface ground, AircraftState state, bool normalGravity)
    {
        _world = world;
        _ground = ground;
        _normalGravity = normalGravity;
        var p = world.GeodeticAt(state.Position.X, state.Position.Y, state.Position.Z);
        _height = state.Position.Z;
        _position = ToEcef(p);
        _startSurface = ToEcef(p with { Height = 0 });
        _gridFrame = Tangent(p, Project(p).Convergence);
        _velocity = _gridFrame.ToEcefVector(state.VelocityEnu);
        StoreAttitude(_gridFrame, state.Orientation);
    }

    internal int Reanchors { get; private set; }
    internal double MaxRebaseError { get; private set; }
    internal double SurfaceDisplacement => (_startSurface - ToEcef(FromEcef(_position) with { Height = 0 })).Length;

    internal void Step(AircraftSimulator sim, Controls controls, double dt)
    {
        // Put down on the geocentric radius for the requested central-gravity
        // experiment, but retain H for the simulator's atmosphere lookup. The
        // plane's origin is not the geodetic foot of the aircraft.
        Frame axes = _gridFrame;
        if (!_normalGravity)
        {
            var geodetic = FromEcef(_position);
            double latitude = Math.Atan2(_position.Z, Math.Sqrt(_position.X * _position.X + _position.Y * _position.Y));
            axes = Tangent(geodetic with { Latitude = latitude }, Project(geodetic).Convergence);
        }
        _integrationFrame = axes with { Origin = _position - axes.Up * _height };
        Vec3 local = _integrationFrame.ToLocal(_position);
        MaxRebaseError = Math.Max(MaxRebaseError, (_integrationFrame.ToEcef(local) - _position).Length);
        Reanchors++;
        sim.ReframePose(local, _integrationFrame.ToLocalVector(_velocity), AttitudeIn(_integrationFrame));
        Vec3 gridWind = sim.WindVelocityEnu;
        sim.WindVelocityEnu = _integrationFrame.ToLocalVector(_gridFrame.ToEcefVector(gridWind));
        sim.Step(controls with { Fire = false, Release = false, Jettison = false }, dt);
        sim.WindVelocityEnu = gridWind;

        _position = _integrationFrame.ToEcef(sim.State.Position);
        _velocity = _integrationFrame.ToEcefVector(sim.State.VelocityEnu);
        StoreAttitude(_integrationFrame, sim.State.Orientation);
        var p = FromEcef(_position);
        _gridFrame = Tangent(p, Project(p).Convergence);
        sim.State.Position = _world.GridAt(p);
        _height = sim.State.Position.Z;
        sim.State.VelocityEnu = _gridFrame.ToLocalVector(_velocity);
        sim.State.Orientation = AttitudeIn(_gridFrame);
    }

    public double HeightAt(double east, double north)
    {
        double up = 0;
        // Intersect the local up ray with the source surface. The second query
        // corrects the small horizontal offset caused by radial vs geodetic up.
        for (int i = 0; i < 2; i++)
        {
            Geodetic p = FromEcef(_integrationFrame.ToEcef(new Vec3(east, north, up)));
            Vec3 grid = _world.GridAt(p);
            double height = _ground.HeightAt(grid.X, grid.Y);
            up = _integrationFrame.ToLocal(ToEcef(_world.GeodeticAt(grid.X, grid.Y, height))).Z;
        }
        return up;
    }

    private void StoreAttitude(Frame frame, Quat q)
    {
        _forward = frame.ToEcefVector(q.Rotate(Vec3.UnitX));
        _right = frame.ToEcefVector(q.Rotate(Vec3.UnitY));
        _down = frame.ToEcefVector(q.Rotate(Vec3.UnitZ));
    }

    private Quat AttitudeIn(Frame frame)
    {
        Vec3 x = frame.ToLocalVector(_forward);
        Vec3 y = frame.ToLocalVector(_right);
        Vec3 z = frame.ToLocalVector(_down);
        // Largest-component form works for headings near a half turn, too.
        double trace = x.X + y.Y + z.Z;
        if (trace > 0)
        {
            double s = 2 * Math.Sqrt(1 + trace);
            return new Quat((y.Z - z.Y) / s, (z.X - x.Z) / s, (x.Y - y.X) / s, s / 4).Normalized();
        }
        if (x.X >= y.Y && x.X >= z.Z)
        {
            double s = 2 * Math.Sqrt(1 + x.X - y.Y - z.Z);
            return new Quat(s / 4, (x.Y + y.X) / s, (x.Z + z.X) / s, (y.Z - z.Y) / s).Normalized();
        }
        if (y.Y >= z.Z)
        {
            double s = 2 * Math.Sqrt(1 + y.Y - x.X - z.Z);
            return new Quat((x.Y + y.X) / s, s / 4, (y.Z + z.Y) / s, (z.X - x.Z) / s).Normalized();
        }
        else
        {
            double s = 2 * Math.Sqrt(1 + z.Z - x.X - y.Y);
            return new Quat((x.Z + z.X) / s, (y.Z + z.Y) / s, s / 4, (x.Y - y.X) / s).Normalized();
        }
    }
}
