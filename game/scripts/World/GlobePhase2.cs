using System;
using System.Security.Cryptography;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using static IronSkies.FlightModel.Math.DeterministicMath;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

internal static class GlobePhase2
{
    internal const string NormandyRunway = "normandy-airfield-north";
    private const string RunwayHash = "6f39cc8bdff978e8aad1f1a7d0bbf71c100a20afe1dc2f7da2c166a76c75e62b";
    private const string MetaHash = "d9e75b814210cf1f5ac69808045e16f4735f93b700fd62b9620b87c55cf2f73e";
    private const int Hz = 240;
    private const double Dt = 1.0 / Hz, Seam = 5600;
    private const double StartNorth = Airfield.SouthThreshold + 120;
    private const string Spitfire = "spitfire-mk9";
    private static readonly TerrainOrigin Origin = new() { Easting = 691506.364, Northing = 5455241.9 };

    private sealed class Fixture(double grade, double crossfall, bool tiled) : IGroundSurface
    {
        public double HeightAt(double east, double north)
        {
            double y = north - Seam;
            return 42 + crossfall * (east - Airfield.East)
                + (tiled && y >= 0 ? y * (grade + 0.005) : y * grade);
        }
    }

    internal static bool Check()
    {
        GlobeDatum datum = GlobeRender.Datum;
        double geoidError = 0, roundTrip = 0;
        // PROJ cct vgridshift on the full float32 TIFF (positive multiplier).
        foreach (var (latitude, longitude, undulation) in new[]
        {
            (49.22, -0.37, 47.003313), (45.46, 9.19, 43.242904), (55.7558, 37.6189, 14.538620),
            (25.0, -50.0, -26.218637), (72.0, 50.0, 2.466031),
            (25.0, 50.0, -26.423582), (72.0, -50.0, 34.818085),
            (25 - 1.0 / 24, -50 - 1.0 / 24, -26.473202),
            (72 + 1.0 / 24, 50 + 1.0 / 24, 2.443122),
        })
        {
            Geodetic p = Geodetic.FromDegrees(latitude, longitude, 1500);
            geoidError = Max(geoidError, Abs(datum.Undulation(p.Latitude, p.Longitude) - undulation));
            Utm grid = Project(p);
            Vec3 ecef = ToEcef(datum.ToEllipsoidal(p));
            Geodetic restored = FromEcef(ecef);
            roundTrip = Max(roundTrip, Abs(datum.OrthometricHeight(restored) - p.Height));
            roundTrip = Max(roundTrip, (ToEcef(Unproject(grid.East, grid.North, p.Height)) - ToEcef(p)).Length);
        }

        double gravityError = 0;
        foreach (var (latitude, gravity) in new[] { (0, 9.7803253359), (45, 9.8061977694), (90, 9.8321849379) })
            gravityError = Max(gravityError, Abs(GlobeDatum.NormalGravity(latitude * Degrees, 0) - gravity));
        double heightGradient = GlobeDatum.NormalGravity(49 * Degrees, 1000) -
            GlobeDatum.NormalGravity(49 * Degrees, 0);
        double coriolisError = (GlobeDatum.Coriolis(new Vec3(150, 0, 0)) - new Vec3(0, -0.021876345, 0)).Length;
        bool pass = geoidError < 0.0051 && roundTrip < 0.001 && gravityError < 1e-9
            && Abs(heightGradient + 0.003086) < 0.000010 && coriolisError < 1e-12
            && GlobeDatum.GeopotentialAltitude(49 * Degrees, 0, 47) == 0
            && Abs(GlobeDatum.GeopotentialAltitude(49 * Degrees, 1000, 47) - 1000) < 1;
        GD.Print(FormattableString.Invariant($"[globe-phase2] datum maxError={geoidError:F6}m roundTrip={roundTrip:F6}m gravityMaxError={gravityError:E3}m/s² gravityDeltaAt1km={heightGradient:F8}m/s² coriolisError={coriolisError:E3}m/s²"));

        foreach (var (name, grade, crossfall, tiled) in new[]
        {
            ("level", 0.0, 0.0, false), ("graded", 0.01, 0.0, false),
            ("crossfall", 0.0, 0.02, false), ("tile-edge", 0.01, 0.02, true),
        })
        {
            var fixture = new Fixture(grade, crossfall, tiled);
            using TiledDetailTerrain? tiles = tiled ? OpenRunwayTiles() : null;
            IGroundSurface ground = tiles is null ? fixture : tiles;
            var surface = new GlobeContactSurface(Origin.Easting, Origin.Northing, ground, datum);
            var (e, n) = (Airfield.East + 0.5, Seam - 0.5);
            Geodetic p = Unproject(Origin.Easting + e, Origin.Northing + n, fixture.HeightAt(e, n));
            Utm u = Project(p);
            Frame local = Tangent(datum.ToEllipsoidal(p), u.Convergence);
            GroundContact contact = surface.AtGrid(e, n);
            double pointError = (contact.Point - local.Origin).Length;
            double normalError = (local.ToLocalVector(contact.Normal)
                - new Vec3(-crossfall * u.Scale, -grade * u.Scale, 1).NormalizedOrZero()).Length;
            GroundContact south = surface.AtGrid(e, Seam - 0.000001);
            GroundContact north = surface.AtGrid(e, Seam + 0.000001);
            double gap = (north.Point - south.Point).Length;
            double normalJump = (north.Normal - south.Normal).Length;
            var run = Takeoff(LoadAircraft(Spitfire), ground);
            bool ok = pointError < 0.0001 && normalError < 0.00015 && gap < 0.000003
                && Abs(normalJump - (tiled ? 0.005 * u.Scale : 0)) < 0.00005
                && run.Success && (!tiled || run.CrossedOnGround);
            pass &= ok;
            GD.Print(FormattableString.Invariant(
                $"[globe-fixture] {name} {(ok ? "PASS" : "FAIL")} pointError={pointError:F8}m normalError={normalError:F8} seam={gap:F8}m normalJump={normalJump:F8} onGroundCrossing={run.CrossedOnGround} distance={run.Flight.GroundTrackMetres:F3}m tick={run.Tick}"));
        }
        GD.Print($"[globe-phase2] {(pass ? "PASS" : "FAIL")}");
        return pass;
    }

    internal static bool Replay()
    {
        using TiledDetailTerrain tiles = OpenRunwayTiles();
        var run = Takeoff(LoadAircraft(Spitfire), tiles, printTicks: true);
        var (flight, sim, tick, rolling, success, crossed) = run;
        if (!success || !crossed)
        {
            GD.PushError("[globe-replay] Failed to complete takeoff with a ground tile crossing.");
            return false;
        }

        int end = tick + 60 * Hz;
        for (; tick < end;)
        {
            flight.Step(sim, ClimbControls(sim.State), Dt);
            rolling = PrintTick(++tick, flight, sim.State, rolling);
            if (!sim.State.IsFinite || sim.Crashed || sim.Destroyed || sim.Telemetry.OnGround)
            {
                GD.PushError($"[globe-replay] Aircraft left controlled flight at tick {tick}.");
                return false;
            }
        }
        GD.Print(FormattableString.Invariant(
            $"[globe-replay] takeoff={run.Tick} flightTicks={60 * Hz} ticks={tick} reanchors={flight.Reanchors} tileCrossing={crossed} final={flight.StateHash(sim.State):X16} rolling={rolling:X16}"));
        return flight.Reanchors == tick && GlobeCombatCheck.Dive(globe: true, replay: true);
    }

    private static TiledDetailTerrain OpenRunwayTiles() => new(
        Heightmap.Load(TheatreCatalog.Directory(TheatreCatalog.EuropeId)), "res://tests/globe", full: true);

    internal static bool Golden(string aircraft)
    {
        string directory = TheatreCatalog.Directory(TheatreCatalog.DefaultId);
        VerifyFile($"{directory}/meta.json", MetaHash, normalizeNewlines: true);
        VerifyFile($"{directory}/heightmap.r16", RunwayHash);
        var run = Takeoff(LoadAircraft(aircraft), new AirfieldSurface(Heightmap.Load(directory)));
        if (!run.Success)
        {
            GD.PushError($"[globe-takeoff] {aircraft} did not finish at tick {run.Tick}.");
            return false;
        }
        GD.Print(FormattableString.Invariant(
            $"[globe-golden] aircraft={aircraft} runway={NormandyRunway} terrain={RunwayHash} datum={GlobeDatum.PayloadHash} distance={run.Flight.GroundTrackMetres:F3}m tick={run.Tick} hash={run.Flight.StateHash(run.Sim.State):X16}"));
        return true;
    }

    internal static bool TakeoffGap()
    {
        string directory = TheatreCatalog.Directory(TheatreCatalog.DefaultId);
        VerifyFile($"{directory}/meta.json", MetaHash, normalizeNewlines: true);
        VerifyFile($"{directory}/heightmap.r16", RunwayHash);
        AircraftDefinition definition = LoadAircraft(Spitfire);
        IGroundSurface ground = new AirfieldSurface(Heightmap.Load(directory));
        double startHeight = ground.HeightAt(Airfield.East, StartNorth);
        Geodetic ellipsoid = GlobeRender.Datum.ToEllipsoidal(
            Unproject(Origin.Easting + Airfield.East, Origin.Northing + StartNorth, startHeight));
        double undulation = GlobeRender.Datum.Undulation(
            ellipsoid.Latitude, ellipsoid.Longitude);
        double latitudeGravity = GlobeDatum.NormalGravity(ellipsoid.Latitude, ellipsoid.Height);
        double latitude = ellipsoid.Latitude / Degrees;
        double geopotential = GlobeDatum.GeopotentialAltitude(
            ellipsoid.Latitude, startHeight, undulation);
        AtmosphereSample flatIsa = Isa.Sample(startHeight);
        AtmosphereSample globeIsa = Isa.Sample(geopotential);
        double minimumHeight = startHeight, maximumHeight = startHeight;
        double minimumGrade = double.PositiveInfinity, maximumGrade = double.NegativeInfinity;
        double minimumCrossfall = double.PositiveInfinity, maximumCrossfall = double.NegativeInfinity;
        for (double north = StartNorth; north <= StartNorth + 620; north += 10)
        {
            double h = ground.HeightAt(Airfield.East, north);
            minimumHeight = Min(minimumHeight, h);
            maximumHeight = Max(maximumHeight, h);
            double grade = ground.HeightAt(Airfield.East, north + 0.5)
                - ground.HeightAt(Airfield.East, north - 0.5);
            double crossfall = ground.HeightAt(Airfield.East + 0.5, north)
                - ground.HeightAt(Airfield.East - 0.5, north);
            minimumGrade = Min(minimumGrade, grade);
            maximumGrade = Max(maximumGrade, grade);
            minimumCrossfall = Min(minimumCrossfall, crossfall);
            maximumCrossfall = Max(maximumCrossfall, crossfall);
        }
        GD.Print(FormattableString.Invariant(
            $"[globe-gap-input] east={Airfield.East:F0}m north={StartNorth:F0}m msl={startHeight:F6}m ellipsoid={ellipsoid.Height:F6}m geoid={undulation:F6}m latitude={latitude:F6}deg gravity={latitudeGravity:F9}m/s2 flatGravity={Isa.Gravity:F9}m/s2"));
        GD.Print(FormattableString.Invariant(
            $"[globe-gap-atmosphere] flatAltitude={flatIsa.AltitudeMeters:F9}m globeAltitude={globeIsa.AltitudeMeters:F9}m flatDensity={flatIsa.DensityKgM3:F12}kg/m3 globeDensity={globeIsa.DensityKgM3:F12}kg/m3 flatTemperature={flatIsa.TemperatureK:F9}K globeTemperature={globeIsa.TemperatureK:F9}K"));
        GD.Print(FormattableString.Invariant(
            $"[globe-gap-runway] heightMin={minimumHeight:F6}m heightMax={maximumHeight:F6}m gradeMin={minimumGrade:F9} gradeMax={maximumGrade:F9} crossfallMin={minimumCrossfall:F9} crossfallMax={maximumCrossfall:F9}"));
        var contactSurface = new GlobeContactSurface(Origin.Easting, Origin.Northing,
            ground, GlobeRender.Datum);
        foreach (double north in new[] { StartNorth, StartNorth + 300, StartNorth + 615 })
        {
            double eastRise = ground.HeightAt(Airfield.East + 0.5, north)
                - ground.HeightAt(Airfield.East - 0.5, north);
            double northRise = ground.HeightAt(Airfield.East, north + 0.5)
                - ground.HeightAt(Airfield.East, north - 0.5);
            Geodetic point = GlobeRender.Datum.ToEllipsoidal(Unproject(
                Origin.Easting + Airfield.East, Origin.Northing + north,
                ground.HeightAt(Airfield.East, north)));
            Utm grid = Project(point);
            Frame frame = Tangent(point, grid.Convergence);
            GroundContact contact = contactSurface.AtGrid(Airfield.East, north);
            Vec3 curvedNormal = frame.ToLocalVector(contact.Normal);
            Vec3 planeNormal = new Vec3(-eastRise, -northRise, 1).NormalizedOrZero();
            GD.Print(FormattableString.Invariant(
                $"[globe-gap-contact] north={north:F3}m pointError={(contact.Point - frame.Origin).Length:F9}m normalError={(curvedNormal - planeNormal).Length:F9} curvedNormal={curvedNormal} planeNormal={planeNormal}"));
        }

        RunGap("globe", definition, ground, new GlobeFlightDiagnostics(TrackGrid: true));
        RunGap("globe-seed-0", definition, ground, new GlobeFlightDiagnostics(TrackGrid: true), 0);
        RunGap("flat-gravity", definition, ground,
            new GlobeFlightDiagnostics(FlatGravity: true, TrackGrid: true));
        RunGap("no-coriolis", definition, ground,
            new GlobeFlightDiagnostics(NoCoriolis: true, TrackGrid: true));
        RunGap("flat-atmosphere", definition, ground,
            new GlobeFlightDiagnostics(FlatAtmosphere: true, TrackGrid: true));
        RunGap("flat-contact", definition, ground,
            new GlobeFlightDiagnostics(FlatContact: true, TrackGrid: true));
        RunGap("flat-spawn", definition, ground,
            new GlobeFlightDiagnostics(FlatSpawn: true, TrackGrid: true));
        RunGap("flat-g-no-coriolis", definition, ground, new GlobeFlightDiagnostics(
            FlatGravity: true, NoCoriolis: true, TrackGrid: true));
        RunGap("flat-g-no-coriolis-altitude", definition, ground, new GlobeFlightDiagnostics(
            FlatGravity: true, NoCoriolis: true, FlatAtmosphere: true, TrackGrid: true));
        RunGap("flat-g-no-coriolis-altitude-contact", definition, ground, new GlobeFlightDiagnostics(
            FlatGravity: true, NoCoriolis: true, FlatAtmosphere: true,
            FlatContact: true, TrackGrid: true));
        RunGap("flat-environment", definition, ground, new GlobeFlightDiagnostics(
            FlatGravity: true,
            NoCoriolis: true,
            FlatAtmosphere: true,
            FlatContact: true,
            FlatSpawn: true,
            TrackGrid: true));
        RunGap("flat-plane", definition, ground, diagnostics: null);
        GD.Print("[globe-gap] COMPLETE");
        return true;
    }

    private sealed record GapSnapshot(
        int Tick, double PathM, double GridPathM, double GridProgressM, double EastM,
        double NorthM, double AltitudeMsl, double AglM, double SpeedMs, double VerticalMs,
        bool OnGround, ulong Hash);

    private static void RunGap(
        string name, AircraftDefinition definition, IGroundSurface ground,
        GlobeFlightDiagnostics? diagnostics, ulong seed = 0x1F2E3D4C5B6A7988UL)
    {
        AircraftState state = AircraftState.CreateOnGround(
            definition, ground.HeightAt(Airfield.East, StartNorth),
            eastMeters: Airfield.East, northMeters: StartNorth);
        GlobeFlight? flight = diagnostics is { } options
            ? new GlobeFlight(Origin, ground, state, definition, airborne: false,
                diagnostics: options)
            : null;
        var sim = new AircraftSimulator(
            definition, state, flight ?? ground, randomSeed: seed);
        var pilot = new TakeoffPilot(definition);
        double path = 0;
        GapSnapshot? finish = null;
        GapSnapshot? tick5123 = null;
        GapSnapshot? tick5141 = null;
        double previousEast = state.Position.X, previousNorth = state.Position.Y;
        for (int tick = 1; tick <= 5200; tick++)
        {
            Controls controls = pilot.Compute(state, sim.Telemetry, Dt);
            if (flight is not null)
                flight.Step(sim, controls, Dt);
            else
                sim.Step(controls, Dt);
            path += Math.Sqrt(
                (state.Position.X - previousEast) * (state.Position.X - previousEast)
                + (state.Position.Y - previousNorth) * (state.Position.Y - previousNorth));
            previousEast = state.Position.X;
            previousNorth = state.Position.Y;
            double agl = flight?.HeightAboveGround
                ?? state.Position.Z - ground.HeightAt(state.Position.X, state.Position.Y);
            GapSnapshot snapshot = new(
                tick,
                flight?.GroundTrackMetres ?? path,
                flight?.GridTrackMetres ?? path,
                state.Position.Y - StartNorth,
                state.Position.X,
                state.Position.Y,
                state.Position.Z,
                agl,
                sim.Telemetry.SpeedMs,
                state.VelocityEnu.Z,
                sim.Telemetry.OnGround,
                flight?.StateHash(state) ?? state.StateHash());
            if (finish is null && !sim.Telemetry.OnGround && agl > 15
                && sim.Telemetry.SpeedMs >= pilot.RotateSpeedMs && state.VelocityEnu.Z > 0)
                finish = snapshot;
            if (tick == 5123)
                tick5123 = snapshot;
            if (tick == 5141)
                tick5141 = snapshot;
        }
        PrintGapSnapshot(name, finish is null ? "never" : "finish", finish ?? tick5141!);
        PrintGapSnapshot(name, "tick-5123", tick5123!);
        PrintGapSnapshot(name, "tick-5141", tick5141!);
    }

    private static void PrintGapSnapshot(string name, string point, GapSnapshot snapshot)
    {
        GD.Print(FormattableString.Invariant(
            $"[globe-gap] variant={name} point={point} tick={snapshot.Tick} path={snapshot.PathM:F9}m gridPath={snapshot.GridPathM:F9}m gridProgress={snapshot.GridProgressM:F9}m east={snapshot.EastM:F6}m north={snapshot.NorthM:F6}m msl={snapshot.AltitudeMsl:F6}m agl={snapshot.AglM:F6}m speed={snapshot.SpeedMs:F6}m/s vertical={snapshot.VerticalMs:F6}m/s ground={snapshot.OnGround} hash={snapshot.Hash:X16}"));
    }

    private static void VerifyFile(string path, string hash, bool normalizeNewlines = false)
    {
        byte[] bytes = normalizeNewlines
            ? Encoding.UTF8.GetBytes(FileAccess.GetFileAsString(path).Replace("\r\n", "\n"))
            : FileAccess.GetFileAsBytes(path);
        if (!string.Equals(Convert.ToHexString(SHA256.HashData(bytes)), hash, StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException($"Globe golden input SHA-256 mismatch: {path}");
    }

    private static AircraftDefinition LoadAircraft(string id)
    {
        string root = $"res://assets/aircraft/{id}";
        return AircraftLoader.Parse(FileAccess.GetFileAsString($"{root}/aircraft.json"),
            FileAccess.GetFileAsString($"{root}/aero.csv"), AircraftVisual.ReadDamageJson(root));
    }

    private static (GlobeFlight Flight, AircraftSimulator Sim, int Tick, ulong Rolling, bool Success, bool CrossedOnGround)
        Takeoff(AircraftDefinition definition, IGroundSurface ground, bool printTicks = false)
    {
        AircraftState state = AircraftState.CreateOnGround(definition, ground.HeightAt(Airfield.East, StartNorth),
            eastMeters: Airfield.East, northMeters: StartNorth);
        var flight = new GlobeFlight(Origin, ground, state, definition, airborne: false);
        var sim = new AircraftSimulator(definition, state, flight);
        var pilot = new TakeoffPilot(definition);
        ulong rolling = 1469598103934665603UL;
        bool crossedOnGround = false;
        for (int tick = 1; tick <= 60 * Hz; tick++)
        {
            double north = state.Position.Y;
            flight.Step(sim, pilot.Compute(state, sim.Telemetry, Dt), Dt);
            if (printTicks)
                rolling = PrintTick(tick, flight, state, rolling);
            crossedOnGround |= sim.Telemetry.OnGround && north < Seam && state.Position.Y >= Seam;
            bool success = !sim.Telemetry.OnGround && sim.Telemetry.SpeedMs >= pilot.RotateSpeedMs
                && state.VelocityEnu.Z > 0 && flight.HeightAboveGround > 15;
            if (success || !state.IsFinite || sim.Crashed || sim.Destroyed ||
                state.Position.Y > Airfield.SouthThreshold + Airfield.LengthMeters + 150)
                return (flight, sim, tick, rolling, success, crossedOnGround);
        }
        return (flight, sim, 60 * Hz, rolling, false, crossedOnGround);
    }

    private static ulong PrintTick(int tick, GlobeFlight flight, AircraftState state, ulong rolling)
    {
        ulong hash = flight.StateHash(state);
        GD.Print($"[globe-tick] {tick} {hash:X16}");
        return unchecked((rolling ^ hash) * 1099511628211UL);
    }

    private static Controls ClimbControls(AircraftState state)
    {
        Vec3 forward = state.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = state.Orientation.Rotate(Vec3.UnitY);
        double heading = Atan2(forward.X, forward.Y);
        double pitch = Atan2(forward.Z, Sqrt(forward.X * forward.X + forward.Y * forward.Y));
        double targetPitch = Clamp((350 - state.Position.Z) * 0.002, -0.08, 0.14);
        double targetBank = Clamp(heading, -0.20, 0.20);
        return new Controls(
            Throttle: 0.8, GearDown: 0, Flaps: 0, Radiator: 0.5, Mixture: 0.9,
            Aileron: Clamp((right.Z - targetBank) * 3 - state.AngularVelocityBody.X * 0.8, -1, 1),
            Elevator: Clamp((targetPitch - pitch) * 4 - state.AngularVelocityBody.Y, -1, 1),
            Rudder: Clamp(-heading * 0.2 - state.AngularVelocityBody.Z * 0.5, -1, 1));
    }
}
