using System;
using IronSkies.FlightModel.Aircraft;
using GroundMaterial = IronSkies.FlightModel.Aircraft.GroundSurfaceKind;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

internal readonly record struct GlobeFlightDiagnostics(
    bool FlatGravity = false,
    bool NoCoriolis = false,
    bool FlatAtmosphere = false,
    bool FlatContact = false,
    bool FlatSpawn = false,
    bool TrackGrid = false);

// Flight and contact own ECEF state. Terrain/visual callers see the mirrored
// UTM state; navigation takes a separate WGS84/MSL position and true-local pose.
internal sealed class GlobeFlight : ICurvedGroundSurface, ISurfaceMaterialQuery
{
    private static readonly Frame EcefIdentityFrame = new(Vec3.Zero, Vec3.UnitX, Vec3.UnitY, Vec3.UnitZ);

    private readonly TerrainOrigin _origin;
    private readonly GlobeDatum _datum;
    private readonly GlobeCoordinateMode _mode;
    private readonly Func<GlobeTangentAnchor>? _anchorProvider;
    private readonly GlobeContactSurface _ground;
    private readonly IGroundSurface _sourceGround;
    private readonly GlobeFlightDiagnostics _diagnostics;
    private readonly bool _radialGravity;
    private readonly GlobeCombatFrame _combatFrame;
    private readonly Vec3 _flatUpEcef;
    private GlobeTangentAnchor _tangentAnchor;
    private Vec3 _position, _velocity;
    private Vec3 _trackPoint;
    private Vec3 _forward, _right, _down;
    private Quat _orientationEcef = Quat.Identity;
    private Frame _integrationFrame, _gridFrame;
    private Geodetic _geodetic;
    private int _boundPageWest = int.MinValue;
    private int _boundPageSouth = int.MinValue;
    private Vec3 _boundAnchorPos;
    private bool _hasBoundAnchor;
    private double _lastGridEast, _lastGridNorth;
    private bool _gridTrackInitialized;
    private double _convergence;

    internal GlobeFlight(TerrainOrigin origin, IGroundSurface ground, AircraftState state,
        AircraftDefinition definition, bool airborne, bool radialGravity = false,
        GlobeFlightDiagnostics diagnostics = default)
    {
        _origin = origin;
        _datum = GlobeRender.Datum;
        _mode = GlobeCoordinateMode.RegionalUtm;
        _sourceGround = ground;
        _ground = new GlobeContactSurface(origin.Easting, origin.Northing, ground, _datum);
        Geodetic flatOrigin = _datum.ToEllipsoidal(
            Unproject(origin.Easting, origin.Northing, 0.0));
        _flatUpEcef = Tangent(flatOrigin, Project(flatOrigin).Convergence).Up;
        _combatFrame = new GlobeCombatFrame(
            _ground,
            radialGravity,
            diagnostics,
            _flatUpEcef,
            diagnostics.FlatContact ? FlatContactAtEcef : null);
        _diagnostics = diagnostics;
        _radialGravity = radialGravity;
        Geodetic p = _datum.ToEllipsoidal(Unproject(origin.Easting + state.Position.X,
            origin.Northing + state.Position.Y, state.Position.Z));
        _gridFrame = Tangent(p, Project(p).Convergence);
        _position = _gridFrame.Origin;
        _velocity = _gridFrame.ToEcefVector(state.VelocityEnu);
        StoreAttitude(_gridFrame, state.Orientation);
        if (!airborne && !_diagnostics.FlatSpawn)
            PlaceOnGround(state, definition);
        _geodetic = FromEcef(_position);
        _trackPoint = ToEcef(_geodetic with { Height = 0 });
        _hasBoundAnchor = false;
        _combatFrame.HasOriginAtmosphere = false;
        Publish(state);
    }

    internal GlobeFlight(
        GlobeTangentAnchor initialAnchor,
        GeodeticTerrain? geodeticTerrain,
        IGroundSurface ground,
        AircraftState state,
        AircraftDefinition definition,
        bool airborne,
        GlobeDatum datum,
        Func<GlobeTangentAnchor>? anchorProvider = null,
        bool radialGravity = false,
        GlobeFlightDiagnostics diagnostics = default)
    {
        _origin = new TerrainOrigin();
        _datum = datum;
        _mode = GlobeCoordinateMode.UniversalTangent;
        _tangentAnchor = initialAnchor;
        _anchorProvider = anchorProvider;
        _sourceGround = ground;
        _ground = new GlobeContactSurface(
            geodeticTerrain is null
                ? null
                : (latDeg, lonDeg) => geodeticTerrain.HeightAtLatLon(latDeg, lonDeg, GeodeticTerrain.Fine),
            geodeticTerrain,
            ground,
            _datum,
            anchorProvider ?? (() => _tangentAnchor));
        _flatUpEcef = initialAnchor.Up;
        _combatFrame = new GlobeCombatFrame(
            _ground,
            radialGravity,
            diagnostics,
            _flatUpEcef,
            diagnostics.FlatContact ? FlatContactAtEcef : null);
        _diagnostics = diagnostics;
        _radialGravity = radialGravity;
        if (!initialAnchor.TryUnproject(state.Position.X, state.Position.Y, out _, out double latRad, out double lonRad))
        {
            latRad = initialAnchor.LatitudeRad;
            lonRad = initialAnchor.LongitudeRad;
        }
        double ellipH = state.Position.Z + _datum.Undulation(latRad, lonRad);
        _geodetic = new Geodetic(latRad, lonRad, ellipH);
        _gridFrame = AnchorTangent(_geodetic);
        _position = _gridFrame.Origin;
        _velocity = _gridFrame.ToEcefVector(state.VelocityEnu);
        StoreAttitude(_gridFrame, state.Orientation);
        if (!airborne && !_diagnostics.FlatSpawn)
            PlaceOnGround(state, definition);
        GlobeTangentAnchor.FromEcefGeodetic(_position, out double fLat, out double fLon, out double fH);
        _geodetic = new Geodetic(fLat, fLon, fH);
        _trackPoint = GlobeTangentAnchor.ToEcef(fLat, fLon, 0.0);
        _hasBoundAnchor = false;
        _combatFrame.HasOriginAtmosphere = false;
        Publish(state);
    }

    internal GlobeCoordinateMode Mode => _mode;
    internal GlobeTangentAnchor TangentAnchor => _tangentAnchor;

    internal void RebaseAnchor(GlobeTangentAnchor newAnchor, AircraftState state)
    {
        if (_mode != GlobeCoordinateMode.UniversalTangent)
            throw new InvalidOperationException("RebaseAnchor requires UniversalTangent mode.");
        _tangentAnchor = newAnchor;
        _hasBoundAnchor = false;
        _combatFrame.HasOriginAtmosphere = false;
        Publish(state);
    }

    internal void SetGeodeticPose(
        AircraftState state,
        double latitudeDeg,
        double longitudeDeg,
        double heightMsl,
        Vec3 velocityEnu,
        Quat orientationEnu)
    {
        double latRad = latitudeDeg * GlobeTangentAnchor.DegToRad;
        double lonRad = GlobeTangentAnchor.WrapLonRad(longitudeDeg * GlobeTangentAnchor.DegToRad);
        double ellipH = heightMsl + _datum.Undulation(latRad, lonRad);
        _geodetic = new Geodetic(latRad, lonRad, ellipH);
        Frame frame = _mode == GlobeCoordinateMode.UniversalTangent
            ? AnchorTangent(_geodetic)
            : Tangent(_geodetic, Project(_geodetic).Convergence);
        _position = frame.Origin;
        _velocity = frame.ToEcefVector(velocityEnu);
        StoreAttitude(frame, orientationEnu);
        _trackPoint = GlobeTangentAnchor.ToEcef(latRad, lonRad, 0.0);
        _hasBoundAnchor = false;
        _combatFrame.HasOriginAtmosphere = false;
        Publish(state);
    }

    internal int Reanchors { get; private set; }
    internal double MaxRebaseError { get; private set; }
    internal double GroundTrackMetres { get; private set; }
    internal double GridTrackMetres { get; private set; }
    internal double HeightAboveGround => _diagnostics.FlatContact
        ? -ContactAt(Vec3.Zero).DepthAt(Vec3.Zero)
        : -_ground.AtEcef(_position).DepthAt(_position);
    internal TerrainOrigin Origin => _origin;
    internal GlobeDatum Datum => _datum;
    internal Geodetic PositionMsl { get; private set; }
    internal Geodetic GeodeticPosition => _geodetic;
    internal double Convergence => _convergence;
    internal Frame Axes => _integrationFrame;
    internal Vec3 PositionEcef => _position;
    internal Vec3 VelocityEcef => _velocity;
    internal Quat OrientationEcef => _orientationEcef;

    internal Vec3 TrueEnuToLocal(Vec3 trueEnu) =>
        GlobeWindMapping.TrueEnuToFrame(trueEnu, _geodetic, _integrationFrame);

    internal void SetNetworkPose(AircraftState state, Vec3 position, Vec3 velocity, Quat orientation)
    {
        _position = position;
        _velocity = velocity;
        StoreAttitude(new Frame(Vec3.Zero, Vec3.UnitX, Vec3.UnitY, Vec3.UnitZ), orientation);
        _geodetic = FromEcef(position);
        _trackPoint = ToEcef(_geodetic with { Height = 0 });
        _hasBoundAnchor = false;
        _combatFrame.HasOriginAtmosphere = false;
        Publish(state);
    }

    internal GlobeReplayFrame CaptureReplay(long originEpoch, string terrainIdentity,
        double gear, double flap, string loadout) => new(
        GlobeReplayFrame.Ecef, GlobeReplayFrame.Egm2008, GlobeDatum.PayloadHash, terrainIdentity,
        originEpoch, _position, _velocity, _forward, _right, _down, _radialGravity, gear, flap, loadout);

    internal void RestoreReplayPose(AircraftState state, GlobeReplayFrame frame)
    {
        (_position, _velocity, _forward, _right, _down) =
            (frame.Position, frame.Velocity, frame.Forward, frame.Right, frame.Down);
        _orientationEcef = AttitudeIn(EcefIdentityFrame);
        _geodetic = FromEcef(_position);
        _trackPoint = ToEcef(_geodetic with { Height = 0 });
        _hasBoundAnchor = false;
        _combatFrame.HasOriginAtmosphere = false;
        Publish(state);
    }
    internal Vec3 GridDirectionTo(Vec3 ecef) => _gridFrame.ToLocalVector(ecef - _position);
    internal Vec3 GridNavigationTo(Geodetic point) =>
        GlobeNavigation.RotateHeading(GlobeNavigation.Displacement(PositionMsl, point), -_convergence);

    internal void PublishTarget(DamageTarget target)
    {
        target.Position = _position;
        target.Orientation = _orientationEcef;
        // Keep the solo gunner's legacy target observation; do not introduce
        // predictive target velocity as part of the coordinate migration.
    }

    internal void StepGunner(GunnerSystem gunner, AircraftState state, double dt)
    {
        _combatFrame.Axes = _gridFrame with { Origin = _position };
        SyncCombatFrameBounds();
        if (!_combatFrame.HasOriginAtmosphere)
        {
            double undulation = _datum.Undulation(_geodetic.Latitude, _geodetic.Longitude);
            _combatFrame.OriginUp = _radialGravity ? _position.NormalizedOrZero() : _gridFrame.Up;
            _combatFrame.OriginNormalGravity = _diagnostics.FlatGravity
                ? Isa.Gravity
                : GlobeDatum.NormalGravity(_geodetic.Latitude, _geodetic.Height);
            _combatFrame.OriginGeopotentialAlt = GlobeDatum.GeopotentialAltitude(
                _geodetic.Latitude, _geodetic.Height - undulation, undulation);
            _combatFrame.HasOriginAtmosphere = true;
        }
        gunner.Step(state.Orientation, Vec3.Zero, state.VelocityEnu, this, dt, _combatFrame);
    }

    private void SyncCombatFrameBounds()
    {
        _combatFrame.OriginEllipsoidalHeight = _geodetic.Height;
        int west = (int)DeterministicMath.Floor(_geodetic.Longitude / Degrees);
        int south = (int)DeterministicMath.Floor(_geodetic.Latitude / Degrees);
        if (!_hasBoundAnchor
            || west != _boundPageWest
            || south != _boundPageSouth
            || (_position - _boundAnchorPos).LengthSquared > 2_000.0 * 2_000.0)
        {
            _boundPageWest = west;
            _boundPageSouth = south;
            _boundAnchorPos = _position;
            _hasBoundAnchor = true;
            _combatFrame.LocalMaxEllipsoidalHeight = _ground.ComputeLocalEllipsoidalUpperBound(
                _geodetic, out double safeRadiusMeters);
            _combatFrame.LocalBoundRadiusSq = safeRadiusMeters > 0.0
                ? safeRadiusMeters * safeRadiusMeters
                : 0.0;
        }
    }

    // Scripted test setup only: the grid mirror is never authoritative during a tick.
    internal void ResetPoseFromGrid(AircraftState state, AircraftDefinition? groundDefinition = null)
    {
        Geodetic point;
        Frame frame;
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            if (!_tangentAnchor.TryUnproject(state.Position.X, state.Position.Y, out _, out double latRad, out double lonRad))
            {
                latRad = _tangentAnchor.LatitudeRad;
                lonRad = _tangentAnchor.LongitudeRad;
            }
            point = new Geodetic(latRad, lonRad, state.Position.Z + _datum.Undulation(latRad, lonRad));
            frame = AnchorTangent(point);
        }
        else
        {
            point = _datum.ToEllipsoidal(Unproject(_origin.Easting + state.Position.X,
                _origin.Northing + state.Position.Y, state.Position.Z));
            frame = Tangent(point, Project(point).Convergence);
        }
        _position = frame.Origin;
        _velocity = frame.ToEcefVector(state.VelocityEnu);
        StoreAttitude(frame, state.Orientation);
        if (groundDefinition is not null)
            PlaceOnGround(state, groundDefinition);
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            GlobeTangentAnchor.FromEcefGeodetic(_position, out double fLat, out double fLon, out double fH);
            _geodetic = new Geodetic(fLat, fLon, fH);
            _trackPoint = GlobeTangentAnchor.ToEcef(fLat, fLon, 0.0);
        }
        else
        {
            _geodetic = FromEcef(_position);
            _trackPoint = ToEcef(_geodetic with { Height = 0 });
        }
        _hasBoundAnchor = false;
        _combatFrame.HasOriginAtmosphere = false;
        Publish(state);
    }
    internal double TrueHeading => GlobeGeodesic.Wrap(
        PreciseAtan2(_forward.Dot(_gridFrame.East), _forward.Dot(_gridFrame.North)) + _convergence);
    internal void CopyNavigationState(AircraftState source, AircraftState destination)
    {
        destination.Position = GlobeNavigation.Encode(PositionMsl);
        destination.VelocityEnu = GlobeNavigation.RotateHeading(source.VelocityEnu, _convergence);
        var (sin, cos) = SinCos(-_convergence / 2);
        destination.Orientation = new Quat(0, 0, sin, cos) * source.Orientation;
        destination.AngularVelocityBody = source.AngularVelocityBody;
    }

    private bool _hasStepOriginContact;
    private GroundContact _cachedStepOriginContact;
    private double _cachedOriginClearanceM;
    private double _publishedGridEast;
    private double _publishedGridNorth;
    private double _publishedGridScale = 1.0;
    private bool _hasPublishedGrid;

    internal void Step(AircraftSimulator sim, Controls controls, double dt)
    {
        double flatAtmosphereAltitude = sim.State.Position.Z;
        _integrationFrame = _gridFrame with { Origin = _position };
        _hasStepOriginContact = false;
        Reanchors++;
        Vec3 localVelocity = _integrationFrame.ToLocalVector(_velocity);
        MaxRebaseError = Math.Max(MaxRebaseError,
            (_integrationFrame.ToEcefVector(localVelocity * dt) - _velocity * dt).Length);
        sim.ReframePose(Vec3.Zero, localVelocity, AttitudeIn(_integrationFrame));
        double g = GlobeDatum.NormalGravity(_geodetic.Latitude, _geodetic.Height);
        if (_diagnostics.FlatGravity)
            g = Isa.Gravity;
        Vec3 gravity = _radialGravity
            ? _integrationFrame.ToLocalVector(-_position.NormalizedOrZero() * g)
            : _diagnostics.FlatGravity
                ? _integrationFrame.ToLocalVector(-_flatUpEcef * g)
                : new Vec3(0, 0, -g);
        Vec3 coriolis = _diagnostics.NoCoriolis
            ? Vec3.Zero
            : _integrationFrame.ToLocalVector(GlobeDatum.Coriolis(_velocity));
        double undulation = _datum.Undulation(_geodetic.Latitude, _geodetic.Longitude);
        double geopotentialAltitude = GlobeDatum.GeopotentialAltitude(_geodetic.Latitude,
            _geodetic.Height - undulation, undulation);
        double altitude = _diagnostics.FlatAtmosphere
            ? flatAtmosphereAltitude
            : geopotentialAltitude;
        _combatFrame.Axes = _integrationFrame;
        _combatFrame.OriginUp = _radialGravity ? _position.NormalizedOrZero() : _integrationFrame.Up;
        _combatFrame.OriginNormalGravity = g;
        _combatFrame.OriginGeopotentialAlt = geopotentialAltitude;
        _combatFrame.HasOriginAtmosphere = true;
        SyncCombatFrameBounds();
        sim.Step(controls, dt, new LocalFlightEnvironment(altitude, gravity, coriolis, g), _combatFrame);

        _position = _integrationFrame.ToEcef(sim.State.Position);
        _velocity = _integrationFrame.ToEcefVector(sim.State.VelocityEnu);
        StoreAttitude(_integrationFrame, sim.State.Orientation);
        Vec3 trackPoint;
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            GlobeTangentAnchor.FromEcefGeodetic(_position, out double fLat, out double fLon, out double fH);
            _geodetic = new Geodetic(fLat, fLon, fH);
            trackPoint = GlobeTangentAnchor.ToEcef(fLat, fLon, 0.0);
        }
        else
        {
            _geodetic = FromEcef(_position);
            trackPoint = ToEcef(_geodetic with { Height = 0 });
        }
        GroundTrackMetres += (trackPoint - _trackPoint).Length;
        _trackPoint = trackPoint;
        _hasStepOriginContact = false;
        Publish(sim.State);
    }

    private void Publish(AircraftState state)
    {
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            if (_anchorProvider is not null)
            {
                _tangentAnchor = _anchorProvider();
            }
            _convergence = 0.0;
            _gridFrame = AnchorTangent(_geodetic);
            _integrationFrame = _gridFrame with { Origin = _position };
            PositionMsl = _geodetic with { Height = _datum.OrthometricHeight(_geodetic) };
            if (!_tangentAnchor.TryProjectGeodetic(_geodetic.Latitude, _geodetic.Longitude, out double tx, out double ty))
            {
                tx = 0.0;
                ty = 0.0;
            }
            _publishedGridEast = tx;
            _publishedGridNorth = ty;
            _publishedGridScale = 1.0;
            _hasPublishedGrid = true;
            state.Position = new Vec3(tx, ty, PositionMsl.Height);
            state.VelocityEnu = _gridFrame.ToLocalVector(_velocity);
            state.Orientation = AttitudeIn(_gridFrame);
            if (_diagnostics.TrackGrid)
            {
                if (_gridTrackInitialized)
                    GridTrackMetres += DeterministicMath.Sqrt(
                        (tx - _lastGridEast) * (tx - _lastGridEast)
                        + (ty - _lastGridNorth) * (ty - _lastGridNorth));
                _lastGridEast = tx;
                _lastGridNorth = ty;
                _gridTrackInitialized = true;
            }
            return;
        }

        Utm grid = Project(_geodetic);
        _convergence = grid.Convergence;
        _gridFrame = Tangent(_geodetic, grid.Convergence);
        _integrationFrame = _gridFrame with { Origin = _position };
        PositionMsl = _geodetic with { Height = _datum.OrthometricHeight(_geodetic) };
        _publishedGridEast = grid.East - _origin.Easting;
        _publishedGridNorth = grid.North - _origin.Northing;
        _publishedGridScale = grid.Scale;
        _hasPublishedGrid = true;
        state.Position = new Vec3(_publishedGridEast, _publishedGridNorth,
            PositionMsl.Height);
        state.VelocityEnu = _gridFrame.ToLocalVector(_velocity);
        state.Orientation = AttitudeIn(_gridFrame);
        if (_diagnostics.TrackGrid)
        {
            if (_gridTrackInitialized)
                GridTrackMetres += DeterministicMath.Sqrt(
                    (grid.East - _lastGridEast) * (grid.East - _lastGridEast)
                    + (grid.North - _lastGridNorth) * (grid.North - _lastGridNorth));
            _lastGridEast = grid.East;
            _lastGridNorth = grid.North;
            _gridTrackInitialized = true;
        }
    }

    private void PlaceOnGround(AircraftState state, AircraftDefinition definition)
    {
        GroundContact surface = _mode == GlobeCoordinateMode.UniversalTangent
            ? _ground.AtEcef(_position)
            : _ground.AtGrid(state.Position.X, state.Position.Y);
        _down = -surface.Normal;
        _forward = (_forward - _down * _forward.Dot(_down)).NormalizedOrZero();
        _right = Vec3.Cross(_down, _forward);
        _orientationEcef = AttitudeIn(EcefIdentityFrame);
        _position = surface.Point;
        double lift = 0.05;
        foreach (GearLeg leg in definition.GearLegs)
        {
            Vec3 r = leg.ContactBody;
            Vec3 wheel = _position + _forward * r.X + _right * r.Y + _down * r.Z;
            GroundContact contact = _ground.AtEcef(wheel);
            lift = Math.Max(lift, (contact.DepthAt(wheel) + 0.05) / contact.Normal.Dot(surface.Normal));
        }
        _position += surface.Normal * lift;
    }

    public GroundContact ContactAt(Vec3 point)
    {
        if (!_diagnostics.FlatContact && _hasStepOriginContact)
        {
            if (point == Vec3.Zero || (_cachedOriginClearanceM > 80.0 && point.LengthSquared < 25.0))
                return _cachedStepOriginContact;
        }
        else if (point == Vec3.Zero && _hasStepOriginContact)
        {
            return _cachedStepOriginContact;
        }

        GroundContact local;
        if (_diagnostics.FlatContact)
        {
            GroundContact contact = FlatContactAt(point);
            local = new(_integrationFrame.ToLocal(contact.Point), _integrationFrame.ToLocalVector(contact.Normal));
            if (point == Vec3.Zero)
            {
                _cachedStepOriginContact = local;
                _cachedOriginClearanceM = double.NaN;
                _hasStepOriginContact = true;
            }
            return local;
        }

        double clearance = double.NaN;
        GroundContact contactEcef;
        bool usePrecomputed = _mode == GlobeCoordinateMode.RegionalUtm
            && _hasPublishedGrid && point.LengthSquared <= 400.0;
        if (usePrecomputed)
        {
            double invR = 1.0 / (A + _geodetic.Height);
            double horizScale = _publishedGridScale * (1.0 - point.Z * invR);
            double localEast = _publishedGridEast + point.X * horizScale;
            double localNorth = _publishedGridNorth + point.Y * horizScale;
            double localAltMsl = PositionMsl.Height + point.Z
                + (point.X * point.X + point.Y * point.Y) * 0.5 * invR;
            contactEcef = _ground.AtPrecomputed(_geodetic, localEast, localNorth, localAltMsl, out clearance);
        }
        else
        {
            contactEcef = _ground.AtEcef(_integrationFrame.ToEcef(point));
        }

        if (point == Vec3.Zero && _hasPublishedGrid)
        {
            local = new(_integrationFrame.ToLocal(contactEcef.Point), _integrationFrame.ToLocalVector(contactEcef.Normal));
            _cachedStepOriginContact = local;
            _cachedOriginClearanceM = clearance;
            _hasStepOriginContact = true;
            return local;
        }
        return new(_integrationFrame.ToLocal(contactEcef.Point), _integrationFrame.ToLocalVector(contactEcef.Normal));
    }

    /// <summary>Surface material under an integration-frame point, looked up in the source grid.</summary>
    public SurfaceSample SurfaceAt(double localEast, double localNorth)
    {
        if (_sourceGround is not ISurfaceMaterialQuery source)
            return new SurfaceSample(GroundMaterial.Default);
        (double east, double north) = IntegrationLocalToGrid(localEast, localNorth);
        return source.SurfaceAt(east, north);
    }

    // External callers (LearnedPilot / PolicyObservationBuilder / AiDamageResponse) call
    // sim.GroundHeightAt(state.Position.X, state.Position.Y) after Publish() with theatre-local
    // grid metres and expect terrain elevation in metres MSL. Route through _sourceGround
    // (altitude-gated Mid when high above terrain) instead of ContactAt, which expects
    // integration-local offsets around (0, 0) and returns local Z rather than MSL.
    double IGroundSurface.HeightAt(double east, double north) =>
        _sourceGround is IAltitudeAwareGroundSurface aware
            ? aware.HeightAtForAltitude(east, north, PositionMsl.Height)
            : _sourceGround.HeightAt(east, north);

    internal (double East, double North) IntegrationLocalToGrid(double localEast, double localNorth)
    {
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            _tangentAnchor.TryProject(_integrationFrame.ToEcef(new Vec3(localEast, localNorth, 0.0)), out double tx, out double ty);
            return (tx, ty);
        }

        Utm grid = Project(FromEcef(_integrationFrame.ToEcef(new Vec3(localEast, localNorth, 0.0))));
        return (grid.East - _origin.Easting, grid.North - _origin.Northing);
    }

    internal bool TryIntegrationLocalToObstacleSpace(
        Vec3 localPoint, out Vec3 obstaclePoint, out double horizontalScale)
    {
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            obstaclePoint = default;
            horizontalScale = 1.0;
            return false;
        }

        Vec3 ecef = _integrationFrame.ToEcef(localPoint);
        return GlobeObstacleMapping.TryEcefToObstacleSpace(
            ecef, _origin.Easting, _origin.Northing, _datum,
            out obstaclePoint, out horizontalScale);
    }

    private GroundContact FlatContactAt(Vec3 point)
    {
        Vec3 ecef = _integrationFrame.ToEcef(point);
        GroundContact contact = FlatContactAtEcef(ecef);
        return new(_integrationFrame.ToLocal(contact.Point), _integrationFrame.ToLocalVector(contact.Normal));
    }

    private GroundContact FlatContactAtEcef(Vec3 ecef)
    {
        Utm grid = Project(FromEcef(ecef));
        double east = grid.East - _origin.Easting, north = grid.North - _origin.Northing;
        double height = _sourceGround.HeightAt(east, north);
        Geodetic ground = Unproject(grid.East, grid.North, height);
        Geodetic ellipsoid = _datum.ToEllipsoidal(ground);
        Frame local = Tangent(ellipsoid, grid.Convergence);
        double eastRise = _sourceGround.HeightAt(east + 0.5, north)
            - _sourceGround.HeightAt(east - 0.5, north);
        double northRise = _sourceGround.HeightAt(east, north + 0.5)
            - _sourceGround.HeightAt(east, north - 0.5);
        Vec3 normal = local.ToEcefVector(
            new Vec3(-eastRise, -northRise, 1.0).NormalizedOrZero());
        return new GroundContact(ToEcef(ellipsoid), normal);
    }

    internal ulong StateHash(AircraftState state)
    {
        ulong hash = 1469598103934665603UL;
        void Mix(double x) => hash = unchecked((hash ^ (ulong)BitConverter.DoubleToInt64Bits(x)) * 1099511628211UL);
        void Vector(Vec3 p) { Mix(p.X); Mix(p.Y); Mix(p.Z); }
        Vector(_position); Vector(_velocity);
        Vector(_forward); Vector(_right); Vector(_down);
        Vector(state.AngularVelocityBody);
        Mix(state.MassKg); Mix(state.FuelKg);
        return hash;
    }

    private void StoreAttitude(Frame frame, Quat q)
    {
        _forward = frame.ToEcefVector(q.Rotate(Vec3.UnitX));
        _right = frame.ToEcefVector(q.Rotate(Vec3.UnitY));
        _down = frame.ToEcefVector(q.Rotate(Vec3.UnitZ));
        _orientationEcef = AttitudeIn(EcefIdentityFrame);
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
