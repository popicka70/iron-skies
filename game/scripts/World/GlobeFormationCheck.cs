using System;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

// The same controllers and ECEF integration as the sortie, with a portable
// sea-level surface fixture so the navigation check does not require map packs.
internal static class GlobeFormationCheck
{
    private const int Hz = 240;
    private const double Dt = 1.0 / Hz;

    private sealed class Ground(double height = 0) : IGroundSurface
    {
        public double HeightAt(double east, double north) => height;
    }

    internal static bool Run(bool replay, bool strike = false)
    {
        string aircraft = replay ? "b26b" : GlobeNavigation.MilanAircraft;
        double cruiseSpeed = replay ? 85 : GlobeNavigation.MilanCruiseMs;
        string folder = $"res://assets/aircraft/{aircraft}";
        AircraftDefinition definition = AircraftLoader.Parse(FileAccess.GetFileAsString($"{folder}/aircraft.json"),
            FileAccess.GetFileAsString($"{folder}/aero.csv"), AircraftVisual.ReadDamageJson(folder));
        var origin = new TerrainOrigin { Easting = 691506.364, Northing = 5455241.9 };
        var navigation = new GlobeNavigation(origin);
        const double rangeHeight = 5750;
        var ground = new Ground(strike ? rangeHeight : 0);
        Geodetic destination = GlobeNavigation.Milan;
        Geodetic departure = Geodetic.FromDegrees(49.223, -0.370, destination.Height);
        const double course = 70 * Degrees;
        const double releaseDistance = 410_000;
        const double targetDistance = 410_725;
        Geodetic release = GlobeGeodesic.Direct(departure, course, releaseDistance).Point;
        Geodetic targetPoint = GlobeNavigation.Offset(
            GlobeGeodesic.Direct(departure, course, targetDistance).Point, new Vec3(-17, 19, 0))
            with { Height = rangeHeight + 1.5 };
        if (strike)
            destination = GlobeGeodesic.Direct(departure, course, 412_000).Point;
        var route = GlobeGeodesic.Inverse(departure, destination);
        var target = new DamageTarget
        {
            Position = ToEcef(GlobeRender.Datum.ToEllipsoidal(targetPoint)),
            Radius = 2,
            MaxHealth = 100,
            Health = 100,
        };
        LoadoutDefinition? loadout = strike ? StoreCatalog.Find(aircraft, "12x500lb")
            ?? throw new InvalidOperationException("Missing formation range fixture loadout.") : null;
        var catalog = FormationCatalog.Parse(FileAccess.GetFileAsString("res://assets/ai/formations.json"));
        FormationGeometry geometry = catalog.CreateGeometry("combat-box", 2, definition.WingSpanM, 0xA11CE51UL);
        FormationTypeProfile profile = catalog.TypeProfileFor(aircraft);
        var formation = new Formation(geometry,
            [new FormationRouteWaypoint(GlobeNavigation.Encode(destination), cruiseSpeed, 4)],
            leaderBankLimitRad: profile.LeaderBankLimitDeg * Degrees,
            slotAileronGain: profile.SlotAileronGain, navigation: navigation,
            controlFlightPathAngle: !replay);

        var sims = new AircraftSimulator[geometry.Slots.Length];
        var flights = new GlobeFlight[sims.Length];
        var states = new AircraftState[sims.Length];
        var controls = new Controls[sims.Length];
        var destroyed = new bool[sims.Length];
        for (int i = 0; i < sims.Length; i++)
        {
            FormationSlot slot = geometry.Slots[i];
            Vec3 offset = GlobeNavigation.RotateHeading(
                new Vec3(slot.RightMeters, -slot.BackMeters, -slot.DownMeters), route.InitialAzimuth);
            Geodetic start = GlobeNavigation.Offset(departure, offset);
            var station = GlobeGeodesic.Inverse(departure, start);
            double heading = GlobeNavigation.TrueToGrid(
                route.InitialAzimuth + station.FinalAzimuth - station.InitialAzimuth, start);
            Vec3 grid = navigation.ToGrid(start);
            AircraftState state = AircraftState.CreateAirborne(definition, grid.Z, cruiseSpeed, heading, grid.X, grid.Y);
            flights[i] = new GlobeFlight(origin, ground, state, definition, airborne: true);
            sims[i] = new AircraftSimulator(definition, state, flights[i],
                loadout: i == 0 ? loadout : null, storeCatalogue: strike ? StoreCatalog.Catalogue : null);
            states[i] = new AircraftState();
        }
        if (strike)
            sims[0].AddTarget(target);

        int end = (replay ? 60 : 12_000) * Hz, ticks = 0;
        ulong rolling = 1469598103934665603UL;
        double maxCrossTrack = 0, maxStation = 0, minSeparation = double.MaxValue;
        bool safe = true;
        int releaseTick = -1, detonations = 0;
        double closest = double.PositiveInfinity;
        Vec3 closestImpact = default;
        var releaseFrame = Tangent(GlobeRender.Datum.ToEllipsoidal(release));
        var (azSin, azCos) = SinCos(GlobeGeodesic.Inverse(release, destination).InitialAzimuth);
        Vec3 releaseAxis = releaseFrame.ToEcefVector(new(azSin, azCos, 0));
        for (; ticks < end && !formation.RouteComplete; ticks++)
        {
            if (ticks % GlobeNavigation.FormationControlTicks == 0)
            {
                for (int i = 0; i < sims.Length; i++)
                    flights[i].CopyNavigationState(sims[i].State, states[i]);
                formation.Compute(states, destroyed, controls, Dt * GlobeNavigation.FormationControlTicks);
            }
            for (int i = 0; i < sims.Length; i++)
            {
                bool releaseNow = strike && i == 0 && releaseTick < 0
                    && (flights[0].PositionEcef - releaseFrame.Origin).Dot(releaseAxis) >= 0;
                if (releaseNow)
                {
                    releaseTick = ticks;
                    GD.Print(FormattableString.Invariant(
                        $"[globe-range-release] tick={ticks} h={flights[0].PositionMsl.Height:F3} velocity={sims[0].State.VelocityEnu}"));
                }
                flights[i].Step(sims[i], releaseNow ? controls[i] with { Release = true } : controls[i], Dt);
                if (strike && i == 0)
                {
                    StoreSystem stores = sims[0].Stores;
                    detonations += stores.DetonationCount;
                    for (int e = 0; e < stores.DetonationCount; e++)
                    {
                        Vec3 impact = stores.DetonationAt(e).Position;
                        double distance = (impact - target.Position).Length;
                        if (distance < closest)
                        {
                            closest = distance;
                            closestImpact = impact;
                        }
                    }
                }
                safe &= sims[i].State.IsFinite && !sims[i].Crashed && !sims[i].Destroyed && !sims[i].Telemetry.OnGround;
                if (replay)
                    rolling = unchecked((rolling ^ flights[i].StateHash(sims[i].State)) * 1099511628211UL);
                maxStation = Math.Max(maxStation, formation.StationErrorFor(i));
            }
            if (!safe) break;
            if (ticks % Hz == 0 || formation.RouteComplete)
            {
                Geodetic lead = flights[0].PositionMsl;
                var progress = GlobeGeodesic.Inverse(departure, lead);
                Geodetic reference = GlobeGeodesic.Direct(departure, route.InitialAzimuth, progress.Metres).Point;
                maxCrossTrack = Math.Max(maxCrossTrack, GlobeGeodesic.Inverse(reference, lead).Metres);
                minSeparation = Math.Min(minSeparation,
                    GlobeNavigation.Displacement(lead, flights[1].PositionMsl).Length);
            }
            if (replay)
                GD.Print($"[globe-formation-tick] {ticks + 1} {rolling:X16}");
            else if ((ticks + 1) % (600 * Hz) == 0)
                GD.Print(FormattableString.Invariant(
                    $"[globe-formation-progress] t={(ticks + 1) / Hz}s remaining={GlobeGeodesic.Inverse(flights[0].PositionMsl, destination).Metres / 1000:F1}km leader={sims[0].State.VelocityEnu.Length:F1}m/s/{sims[0].State.AltitudeMeters:F0}m/{sims[0].State.FuelKg:F0}kg wing={sims[1].State.VelocityEnu.Length:F1}m/s/{sims[1].State.AltitudeMeters:F0}m/{sims[1].State.FuelKg:F0}kg maxStation={maxStation:F1}m"));
        }

        double remaining = GlobeGeodesic.Inverse(flights[0].PositionMsl, destination).Metres;
        double wingRemaining = GlobeGeodesic.Inverse(flights[1].PositionMsl, destination).Metres;
        bool pass = safe && (replay ? ticks == end : formation.RouteComplete && remaining < 300 && wingRemaining < 500)
            && maxCrossTrack < 1000 && maxStation < 100 && minSeparation > geometry.MinimumSeparationMeters;
        if (strike)
        {
            double range = GlobeGeodesic.Inverse(departure, targetPoint).Metres;
            pass &= range >= 400_000 && releaseTick >= 0 && detonations == 12 && !target.Alive;
            Vec3 offset = double.IsFinite(closest)
                ? Tangent(GlobeRender.Datum.ToEllipsoidal(targetPoint)).ToLocal(closestImpact) : default;
            GD.Print(FormattableString.Invariant(
                $"[globe-strike-route] {(pass ? "PASS" : "FAIL")} targetRange={range:F3}m release={releaseTick} detonations={detonations} closest={closest:F3}m impactEnu={offset} hits={(target.Alive ? 0 : 1)}/1"));
        }
        GD.Print(FormattableString.Invariant(
            $"[globe-formation-route] {(pass ? "PASS" : "FAIL")} replay={replay} ticks={ticks} route={route.Metres:F3}m remaining={remaining:F3}m wingRemaining={wingRemaining:F3}m maxCrossTrack={maxCrossTrack:F3}m maxStation={maxStation:F3}m minSeparation={minSeparation:F3}m rolling={rolling:X16}"));
        return pass;
    }
}
