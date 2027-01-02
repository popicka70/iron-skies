using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Headless end-to-end verification for Spec 0191 (<c>--universal-globe-transit-check</c>):
/// steps across Eurasia, the Equator, the Solomon Islands, both sides of the ±180°
/// Antimeridian/Date Line, Pearl Harbor, and the North Pole using projection-free
/// <see cref="GlobeTangentAnchor"/>, global EGM2008, sparse multi-pack + ETOPO1 DEM,
/// <see cref="GlobeContactSurface"/>, <see cref="GlobeFlight"/>, <see cref="GlobeRender"/>,
/// <see cref="RenderOrigin"/>, and <see cref="CloudFields"/> — asserting zero UTM calls,
/// zero NaNs, finite undulations/heights/contacts, and bit-identical ECEF pose across a
/// 320 km super-anchor recenter.
/// </summary>
internal static class GlobeUniversalCheck
{
    private readonly record struct Waypoint(string Name, double LatDeg, double LonDeg, double ExpectedMinN, double ExpectedMaxN);

    private static readonly Waypoint[] Route =
    [
        new("London",         51.50,   -0.12,  35.0,  58.0),
        new("Moscow",         55.75,   37.62,   5.0,  28.0),
        new("Central Asia",   45.00,   85.00, -70.0,  10.0),
        new("Equator",         0.00,  125.00,  20.0,  80.0),
        new("Guadalcanal",    -9.43,  160.05,  50.0,  75.0),
        new("DateLine West",   0.00,  179.90,   5.0,  60.0),
        new("DateLine East",   0.00, -179.90,   5.0,  60.0),
        new("Pearl Harbor",   21.35, -157.95,   0.0,  35.0),
        new("North Pole",     89.50,    0.00,   0.0,  30.0),
    ];

    internal static bool Run(bool emptyOcean = false)
    {
        GlobeCoordinateMode previousMode = GlobeGeodesy.CoordinateMode;
        GlobeTangentAnchor? previousCloudAnchor = CloudFields.ActiveUniversalAnchor;
        bool pass = true;

        try
        {
            GlobeRender.SetCoordinateMode(GlobeCoordinateMode.UniversalTangent);
            GlobeGeodesy.ResetUniversalUtmCallCounter();

            GlobeDatum datum = GlobeRender.Datum;
            if (!string.Equals(datum.DatumHash, GlobeDatum.GlobalPayloadHash, StringComparison.OrdinalIgnoreCase))
            {
                GD.PushError($"[universal-globe-transit-check] Expected global EGM2008 hash, got {datum.DatumHash}");
                return false;
            }

            var meta = new TerrainMeta
            {
                Id = "earth-globe",
                Name = "Earth — Universal Globe",
                Crs = "EPSG:4326",
                HalfExtentMeters = GlobeTangentAnchor.WindowHalfExtentMeters,
            };
            GeodeticTerrain terrain = GeodeticTerrain.CreateMultiPack(
                meta,
                allowBaseDemFallback: !emptyOcean);

            var anchor0 = GlobeTangentAnchor.FromDegrees(Route[0].LatDeg, Route[0].LonDeg);
            var globe = GlobeRender.CreateUniversal(anchor0, showHorizon: true);
            var origin = new RenderOrigin { Globe = globe };
            var groundSource = new UniversalGlobeGroundSurface(terrain, () => globe.Anchor);
            var contactSurface = new GlobeContactSurface(
                (latDeg, lonDeg) => terrain.HeightAtLatLon(latDeg, lonDeg, GeodeticTerrain.Fine),
                terrain,
                groundSource,
                datum,
                () => globe.Anchor);

            // Minimal aircraft definition/state for stepping GlobeFlight at each waypoint.
            AircraftDefinition def = LoadProbeAircraft();
            AircraftState state = AircraftState.CreateAirborne(def, 3_000.0, 120.0);
            state.Position = new Vec3(0.0, 0.0, 3_000.0);
            var flight = new GlobeFlight(
                globe.Anchor,
                terrain,
                groundSource,
                state,
                def,
                airborne: true,
                datum,
                anchorProvider: () => globe.Anchor);
            var sim = new AircraftSimulator(def, state, flight);
            var cruise = new Controls(Throttle: 0.72, GearDown: 0.0);

            WeatherPreset weather = WeatherPresetLoader.CreateFallbackCalmPreset();
            Span<CloudColumnLayer> layers = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];

            GD.Print(FormattableString.Invariant(
                $"[universal-globe-transit-check] packs={terrain.MountedPacks.Count} baseDem={!emptyOcean} datum={datum.DatumHash[..12]}"));

            double dateLineWestUnwrapped = double.NaN;
            double dateLineEastUnwrapped = double.NaN;

            foreach (Waypoint wp in Route)
            {
                var wpAnchor = GlobeTangentAnchor.FromDegrees(wp.LatDeg, wp.LonDeg);
                globe.RebaseAnchor(wpAnchor, 0.0, 0.0);
                CloudFields.ActiveUniversalAnchor = wpAnchor;

                double latRad = wp.LatDeg * GlobeTangentAnchor.DegToRad;
                double lonRad = wp.LonDeg * GlobeTangentAnchor.DegToRad;
                double undulation = datum.Undulation(latRad, lonRad);
                double terrainMsl = terrain.HeightAtLatLon(wp.LatDeg, wp.LonDeg, GeodeticTerrain.Coarse);
                bool hasPack = terrain.HasPage(new GeodeticTerrain.Key(
                    GeodeticTerrain.WrapLonDeg((int)Math.Floor(wp.LonDeg)),
                    Math.Clamp((int)Math.Floor(wp.LatDeg), -90, 89)));

                double spawnMsl = Math.Max(3_000.0, terrainMsl + 1_500.0);
                flight.SetGeodeticPose(sim.State, wp.LatDeg, wp.LonDeg, spawnMsl, new Vec3(0.0, 120.0, 0.0), Quat.Identity);
                for (int tick = 0; tick < 20; tick++)
                {
                    flight.Step(sim, cruise, 1.0 / 240.0);
                }

                Vec3 contactProbe = GlobeTangentAnchor.ToEcef(latRad, lonRad, terrainMsl + undulation);
                GroundContact contact = contactSurface.AtEcef(contactProbe);
                double normalLen = contact.Normal.Length;

                // Validate geographicUv continuity across the Date Line relative to DateLine West.
                globe.SurfaceAt(0.0, 0.0, out Vector2 geoUv);
                if (wp.Name == "DateLine West")
                {
                    dateLineWestUnwrapped = wpAnchor.UnwrapLonDeg(179.9);
                    dateLineEastUnwrapped = wpAnchor.UnwrapLonDeg(-179.9);
                }

                // Validate CloudFields sampling without UTM calls.
                CloudFieldModel cloudModel = CloudFields.Create(weather, 0x0191UL, wpAnchor);
                int cloudCount = cloudModel.SampleColumn(0.0, 0.0, 120.0, layers);

                bool legOk = double.IsFinite(undulation)
                    && undulation >= wp.ExpectedMinN && undulation <= wp.ExpectedMaxN
                    && double.IsFinite(terrainMsl)
                    && (!emptyOcean || hasPack || Math.Abs(terrainMsl - GeodeticTerrain.FallbackHeightMeters) < 1e-6)
                    && double.IsFinite(contact.Point.X) && double.IsFinite(contact.Point.Y) && double.IsFinite(contact.Point.Z)
                    && double.IsFinite(normalLen) && Math.Abs(normalLen - 1.0) < 1e-9
                    && double.IsFinite(flight.PositionEcef.X) && double.IsFinite(flight.PositionEcef.Y) && double.IsFinite(flight.PositionEcef.Z)
                    && double.IsFinite(flight.PositionMsl.Height)
                    && double.IsFinite(geoUv.X) && double.IsFinite(geoUv.Y)
                    && cloudCount >= 0
                    && IsOrthonormal(wpAnchor.East, wpAnchor.North, wpAnchor.Up);

                GD.Print(FormattableString.Invariant(
                    $"  [{(legOk ? "OK" : "FAIL")}] {wp.Name,-14} ({wp.LatDeg,6:F2}, {wp.LonDeg,7:F2}) N={undulation,6:F2}m h={terrainMsl,7:F1}m pack={(hasPack ? 1 : 0)} nLen={normalLen:F9} alt={flight.PositionMsl.Height,7:F1}m uv=({geoUv.X,7:F2},{geoUv.Y,6:F2}) clouds={cloudCount}"));
                pass &= legOk;
            }

            // Check Antimeridian wrap continuity (179.9 -> -179.9 must step by +0.2°, not -359.8°).
            double dlDelta = dateLineEastUnwrapped - dateLineWestUnwrapped;
            bool dateLineOk = double.IsFinite(dlDelta) && Math.Abs(dlDelta - 0.2) < 1e-9;
            GD.Print(FormattableString.Invariant(
                $"  [{(dateLineOk ? "OK" : "FAIL")}] Antimeridian unwrap delta={dlDelta:F6}deg (expected +0.200000deg)"));
            pass &= dateLineOk;

            // Check pole-cap deterministic orthonormal basis (|lat| > 89.99° and -90°).
            bool poleOk = true;
            foreach ((string label, double pLat, double pLon) in new[]
            {
                ("NorthCap+89.995", 89.995, 137.0),
                ("NorthPole+90.0",  90.0,   0.0),
                ("SouthPole-90.0", -90.0,  45.0),
            })
            {
                var pAnchor = GlobeTangentAnchor.FromDegrees(pLat, pLon);
                bool ok = pAnchor.IsPolarCap && IsOrthonormal(pAnchor.East, pAnchor.North, pAnchor.Up);
                poleOk &= ok;
                GD.Print(FormattableString.Invariant(
                    $"  [{(ok ? "OK" : "FAIL")}] {label,-16} polarCap={pAnchor.IsPolarCap} up=({pAnchor.Up.X:F0},{pAnchor.Up.Y:F0},{pAnchor.Up.Z:F0})"));
            }
            pass &= poleOk;

            // Verify 320 km super-anchor recenter preserves exact ECEF pose (0.0 m drift).
            var londonAnchor = GlobeTangentAnchor.FromDegrees(51.50, -0.12);
            globe.RebaseAnchor(londonAnchor, 0.0, 0.0);
            origin.Reset();
            origin.Globe = globe;
            flight.RebaseAnchor(londonAnchor, sim.State);
            flight.SetGeodeticPose(sim.State, 51.50, -0.12, 3_000.0, new Vec3(120.0, 0.0, 0.0), Quat.Identity);
            bool noEarlyRecenter = !origin.UpdateAnchorIfNeeded(319_000.0, 0.0, out _);
            Vec3 ecefBefore = flight.PositionEcef;
            Vec3 velBefore = flight.VelocityEcef;
            Quat quatBefore = flight.OrientationEcef;
            bool didRecenter = origin.UpdateAnchorIfNeeded(321_000.0, 0.0, out GlobeTangentAnchor recenteredAnchor);
            flight.RebaseAnchor(recenteredAnchor, sim.State);
            double posDrift = (flight.PositionEcef - ecefBefore).Length;
            double velDrift = (flight.VelocityEcef - velBefore).Length;
            double qDot = Math.Abs(flight.OrientationEcef.X * quatBefore.X + flight.OrientationEcef.Y * quatBefore.Y
                + flight.OrientationEcef.Z * quatBefore.Z + flight.OrientationEcef.W * quatBefore.W);
            bool recenterOk = noEarlyRecenter && didRecenter && origin.AnchorEpoch == 1
                && posDrift == 0.0 && velDrift == 0.0 && Math.Abs(1.0 - qDot) < 1e-15;
            GD.Print(FormattableString.Invariant(
                $"  [{(recenterOk ? "OK" : "FAIL")}] SuperAnchor 320km recenter noEarly={noEarlyRecenter} fired={didRecenter} epoch={origin.AnchorEpoch} posDrift={posDrift:E3}m velDrift={velDrift:E3}m/s new=({recenteredAnchor.LatitudeDeg:F2},{recenteredAnchor.LongitudeDeg:F2})"));
            pass &= recenterOk;

            // Verify zero UTM calls across the entire transit run.
            long utmCalls = GlobeGeodesy.UniversalModeUtmCalls;
            bool zeroUtm = utmCalls == 0;
            GD.Print(FormattableString.Invariant(
                $"  [{(zeroUtm ? "OK" : "FAIL")}] UTM calls in UniversalTangent mode={utmCalls}"));
            pass &= zeroUtm;

            // Report exact closed-form ray-ellipsoid round-trip and scale distortion.
            double worstRoundTrip = 0.0;
            foreach (double r in new[] { -512_000.0, -320_000.0, 0.0, 320_000.0, 512_000.0 })
            {
                foreach (double s in new[] { -512_000.0, -320_000.0, 0.0, 320_000.0, 512_000.0 })
                {
                    if (londonAnchor.TryUnprojectSurface(r, s, out Vec3 p0)
                        && londonAnchor.TryProject(p0, out double rx, out double ry))
                    {
                        double err = Math.Sqrt((rx - r) * (rx - r) + (ry - s) * (ry - s));
                        if (err > worstRoundTrip) worstRoundTrip = err;
                    }
                }
            }
            londonAnchor.TryUnprojectSurface(320_000.0, 0.0, out Vec3 p320);
            londonAnchor.TryUnprojectSurface(320_000.0, 1.0, out Vec3 p320t);
            double tangDist320 = Math.Abs(1.0 - (p320t - p320).Length);
            GD.Print(FormattableString.Invariant(
                $"[universal-globe-transit-check] roundTripMax={worstRoundTrip:E3}m tangDist@320km={tangDist320 * 100.0:F4}% result={(pass ? "PASS" : "FAIL")}"));
            return pass;
        }
        catch (Exception error)
        {
            GD.PushError($"[universal-globe-transit-check] exception: {error}");
            return false;
        }
        finally
        {
            CloudFields.ActiveUniversalAnchor = previousCloudAnchor;
            GlobeRender.SetCoordinateMode(previousMode);
        }
    }

    private static bool IsOrthonormal(Vec3 e, Vec3 n, Vec3 u)
    {
        return Math.Abs(e.Length - 1.0) < 1e-12
            && Math.Abs(n.Length - 1.0) < 1e-12
            && Math.Abs(u.Length - 1.0) < 1e-12
            && Math.Abs(e.Dot(n)) < 1e-12
            && Math.Abs(e.Dot(u)) < 1e-12
            && Math.Abs(n.Dot(u)) < 1e-12
            && (Vec3.Cross(e, n) - u).Length < 1e-12;
    }

    private static AircraftDefinition LoadProbeAircraft()
    {
        string root = "res://assets/aircraft/spitfire-mk9";
        return AircraftLoader.Parse(
            FileAccess.GetFileAsString($"{root}/aircraft.json"),
            FileAccess.GetFileAsString($"{root}/aero.csv"),
            AircraftVisual.ReadDamageJson(root));
    }
}
