using System;
using System.Collections.Generic;
using IronSkies.Game;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class NightAirfieldAndNavLightsTests
{
    private static readonly AirfieldSurfaceProfile[] AllProfiles =
    [
        AirfieldSurfaceProfile.NormandyAlg,
        AirfieldSurfaceProfile.RafBomberClassA,
        AirfieldSurfaceProfile.LuftwaffeFliegerhorst,
        AirfieldSurfaceProfile.LuftwaffeFeldflugplatz,
        AirfieldSurfaceProfile.DesertAlg,
        AirfieldSurfaceProfile.RafFighterSector,
        AirfieldSurfaceProfile.VvsPermanent,
        AirfieldSurfaceProfile.VvsForwardSteppe,
        AirfieldSurfaceProfile.RegiaAeronauticaMed,
        AirfieldSurfaceProfile.NordicForestStrip,
        AirfieldSurfaceProfile.AlpineValleyBase,
        AirfieldSurfaceProfile.WinterSnowStrip,
    ];

    [Fact]
    public void All26Aircraft_HaveValidNonNanNavAndLandingLightAnchors()
    {
        Assert.Equal(58, FleetExhaustAndPropModel.All26Aircraft.Length);

        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach (string id in FleetExhaustAndPropModel.All26Aircraft)
        {
            Assert.True(seen.Add(id), $"Duplicate aircraft id '{id}'.");
            Assert.True(
                FleetExhaustAndPropModel.TryGetCanonicalNavLightAnchors(id, out var canonical),
                $"Missing canonical nav-light anchors for '{id}'.");

            var resolved = FleetExhaustAndPropModel.ResolveNavLightAnchors(id);
            Assert.Equal(canonical, resolved);

            AssertFiniteVec3(resolved.PortPosition, $"{id}.Port");
            AssertFiniteVec3(resolved.StarboardPosition, $"{id}.Starboard");
            AssertFiniteVec3(resolved.TailPosition, $"{id}.Tail");
            AssertFiniteVec3(resolved.LandingLightPosition, $"{id}.Landing");

            // Port is negative X, starboard is positive X, symmetric across centerline
            // except Macchi C.202 Folgore (Castoldi's historical +0.20 m port wing extension).
            Assert.True(resolved.PortPosition.X < -3.2f, $"{id} port X={resolved.PortPosition.X}");
            Assert.True(resolved.StarboardPosition.X > 3.2f, $"{id} stbd X={resolved.StarboardPosition.X}");
            if (string.Equals(id, "mc202", StringComparison.Ordinal))
            {
                Assert.Equal(0.20f, -resolved.PortPosition.X - resolved.StarboardPosition.X, precision: 2);
                Assert.InRange(resolved.PortPosition.Y - resolved.StarboardPosition.Y, 0.0f, 0.015f);
                Assert.InRange(MathF.Abs(resolved.PortPosition.Z - resolved.StarboardPosition.Z), 0.0f, 0.015f);
            }
            else
            {
                Assert.Equal(-resolved.PortPosition.X, resolved.StarboardPosition.X, precision: 3);
                Assert.Equal(resolved.PortPosition.Y, resolved.StarboardPosition.Y, precision: 3);
                Assert.Equal(resolved.PortPosition.Z, resolved.StarboardPosition.Z, precision: 3);
            }

            // Tail white light sits near centerline aft of the CG (short-coupled flying wings sit ~3.0-3.6 m aft).
            Assert.InRange(resolved.TailPosition.X, -0.25f, 0.25f);
            Assert.True(resolved.TailPosition.Z > 2.5f, $"{id} tail Z={resolved.TailPosition.Z}");

            // Landing light sits on port wing forward of CG.
            Assert.True(resolved.LandingLightPosition.X < -1.2f, $"{id} landing X={resolved.LandingLightPosition.X}");
            Assert.True(resolved.LandingLightPosition.Z < 0.0f, $"{id} landing Z={resolved.LandingLightPosition.Z}");

            Assert.InRange(resolved.BulbRadiusM, 0.024f, 0.080f);
            Assert.InRange(resolved.HaloDiameterM, 0.40f, 1.40f);
            Assert.InRange(resolved.LandingLightPitchDeg, -14.0f, -4.0f);
            Assert.InRange(resolved.LandingLightRangeM, 120.0f, 250.0f);
            Assert.InRange(resolved.LandingLightAngleDeg, 22.0f, 38.0f);
        }
    }

    [Fact]
    public void NavLightAnchorResolution_PrefersValidGlbNodesAndFallsBackCleanly()
    {
        var customPort = new FleetExhaustAndPropModel.Vec3F(-6.12f, 0.24f, -1.30f);
        var customStbd = new FleetExhaustAndPropModel.Vec3F(6.12f, 0.24f, -1.30f);
        var customTail = new FleetExhaustAndPropModel.Vec3F(0.0f, 0.48f, 5.95f);
        var customLanding = new FleetExhaustAndPropModel.Vec3F(-3.10f, -0.15f, -1.40f);

        var overridden = FleetExhaustAndPropModel.ResolveNavLightAnchors(
            "spitfire-mk9",
            measuredPort: customPort,
            measuredStarboard: customStbd,
            measuredTail: customTail,
            measuredLanding: customLanding);
        Assert.Equal(customPort, overridden.PortPosition);
        Assert.Equal(customStbd, overridden.StarboardPosition);
        Assert.Equal(customTail, overridden.TailPosition);
        Assert.Equal(customLanding, overridden.LandingLightPosition);

        // Fallback for an unknown aircraft using ExteriorStatic / AircraftDefinition dimensions.
        var fallback = FleetExhaustAndPropModel.ResolveNavLightAnchors(
            "experimental-twin",
            boundsWingtipX: 9.2f,
            boundsWingtipY: 0.45f,
            boundsWingtipZ: -0.35f,
            boundsTailY: 0.60f,
            boundsMaxZ: 8.4f,
            boundsMinZ: -5.1f);
        AssertFiniteVec3(fallback.PortPosition, "fallback.Port");
        AssertFiniteVec3(fallback.StarboardPosition, "fallback.Stbd");
        AssertFiniteVec3(fallback.TailPosition, "fallback.Tail");
        AssertFiniteVec3(fallback.LandingLightPosition, "fallback.Landing");
        Assert.Equal(-9.2f, fallback.PortPosition.X, precision: 3);
        Assert.Equal(9.2f, fallback.StarboardPosition.X, precision: 3);
        Assert.Equal(8.4f, fallback.TailPosition.Z, precision: 3);
    }

    [Fact]
    public void MiddayAndAboveFiveDegrees_StrictlyZeroInvarianceForAirfieldAndNavLights()
    {
        float[] middayElevations = [5.0f, 5.001f, 8.0f, 18.0f, 42.0f, 75.0f, 90.0f, float.NaN, float.PositiveInfinity];
        foreach (float elev in middayElevations)
        {
            Assert.Equal(0.0f, AirfieldNightLightingModel.ComputeNightFactor(elev));
            var airfieldFrame = AirfieldNightLightingModel.EvaluateFrame(elev);
            Assert.False(airfieldFrame.Active);
            Assert.Equal(0.0f, airfieldFrame.NightFactor);
            Assert.Equal(0.0f, airfieldFrame.TowerWindowEnergy);
            Assert.Equal(0.0f, airfieldFrame.HutWindowEnergy);
            Assert.Equal(0.0f, airfieldFrame.BalconyLightEnergy);

            Assert.Equal(0.0f, FleetExhaustAndPropModel.ComputeNavLightFactor(elev));
            var navState = FleetExhaustAndPropModel.EvaluateNavAndLandingLights(elev, gearPosition: 1.0, isPlayerAircraft: true);
            Assert.False(navState.NavVisible);
            Assert.Equal(0.0f, navState.NavIntensity);
            Assert.False(navState.LandingLightVisible);
            Assert.Equal(0.0f, navState.LandingLightFactor);
            Assert.Equal(0.0f, navState.LandingSpotEnergy);
        }
    }

    [Fact]
    public void TwilightToNightRamp_IsSmoothAndMonotonicFromPlus5ToMinus6Degrees()
    {
        float prevAirfield = 0.0f;
        float prevNav = 0.0f;
        for (float elev = 5.0f; elev >= -6.0f; elev -= 0.25f)
        {
            float af = AirfieldNightLightingModel.ComputeNightFactor(elev);
            float nav = FleetExhaustAndPropModel.ComputeNavLightFactor(elev);
            Assert.InRange(af, 0.0f, 1.0f);
            Assert.InRange(nav, 0.0f, 1.0f);
            Assert.True(af >= prevAirfield - 1e-6f, $"Airfield ramp regressed at {elev} deg: {af} < {prevAirfield}");
            Assert.True(nav >= prevNav - 1e-6f, $"Nav ramp regressed at {elev} deg: {nav} < {prevNav}");

            if (elev < 4.9f && elev > -4.9f)
            {
                Assert.True(af > prevAirfield, $"Expected strictly rising airfield twilight at {elev} deg.");
                Assert.True(nav > prevNav, $"Expected strictly rising nav twilight at {elev} deg.");
            }

            prevAirfield = af;
            prevNav = nav;
        }

        Assert.Equal(1.0f, AirfieldNightLightingModel.ComputeNightFactor(-5.0f));
        Assert.Equal(1.0f, AirfieldNightLightingModel.ComputeNightFactor(-6.0f));
        Assert.Equal(1.0f, AirfieldNightLightingModel.ComputeNightFactor(-12.0f));
        Assert.Equal(1.0f, FleetExhaustAndPropModel.ComputeNavLightFactor(-5.0f));
        Assert.Equal(1.0f, FleetExhaustAndPropModel.ComputeNavLightFactor(-6.0f));
        Assert.Equal(0.5f, AirfieldNightLightingModel.ComputeNightFactor(0.0f), precision: 4);
        Assert.Equal(0.5f, FleetExhaustAndPropModel.ComputeNavLightFactor(0.0f), precision: 4);
    }

    [Fact]
    public void LandingLight_GatesStrictlyOnGearAbove070LowSunAndPlayerFlag()
    {
        // Gear <= 0.70 must be strictly off even at midnight.
        foreach (double gear in new[] { -0.1, 0.0, 0.25, 0.50, 0.69, 0.70, double.NaN })
        {
            Assert.Equal(0.0f, FleetExhaustAndPropModel.ComputeLandingLightFactor(gear, -8.0f));
            var st = FleetExhaustAndPropModel.EvaluateNavAndLandingLights(-8.0f, gear, isPlayerAircraft: true);
            Assert.False(st.LandingLightVisible);
            Assert.Equal(0.0f, st.LandingLightFactor);
            Assert.Equal(0.0f, st.LandingSpotEnergy);
            Assert.True(st.NavVisible);
        }

        // Sun >= 3.0 deg must keep landing light strictly off even with gear locked down.
        foreach (float elev in new[] { 3.0f, 3.01f, 5.0f, 42.0f, float.NaN })
        {
            Assert.Equal(0.0f, FleetExhaustAndPropModel.ComputeLandingLightFactor(1.0, elev));
            var st = FleetExhaustAndPropModel.EvaluateNavAndLandingLights(elev, 1.0, isPlayerAircraft: true);
            Assert.False(st.LandingLightVisible);
            Assert.Equal(0.0f, st.LandingSpotEnergy);
        }

        // AI aircraft (isPlayerAircraft == false) keep nav lights on at night but never enable SpotLight3D.
        var aiNight = FleetExhaustAndPropModel.EvaluateNavAndLandingLights(-7.0f, 1.0, isPlayerAircraft: false);
        Assert.True(aiNight.NavVisible);
        Assert.Equal(1.0f, aiNight.NavIntensity);
        Assert.False(aiNight.LandingLightVisible);
        Assert.Equal(0.0f, aiNight.LandingSpotEnergy);

        // Smooth monotonic increase for player aircraft with gear > 0.70 and sun < 3.0 deg.
        float prev = 0.0f;
        for (double gear = 0.70; gear <= 1.001; gear += 0.05)
        {
            float cur = FleetExhaustAndPropModel.ComputeLandingLightFactor(gear, -7.0f);
            Assert.True(cur >= prev);
            prev = cur;
        }
        Assert.Equal(1.0f, FleetExhaustAndPropModel.ComputeLandingLightFactor(1.0, -7.0f));

        var playerNightGround = FleetExhaustAndPropModel.EvaluateNavAndLandingLights(-7.0f, 1.0, isPlayerAircraft: true);
        Assert.True(playerNightGround.LandingLightVisible);
        Assert.Equal(1.0f, playerNightGround.LandingLightFactor);
        Assert.True(playerNightGround.LandingSpotEnergy > 10.0f);
    }

    [Fact]
    public void AirfieldFlarePathLayouts_AreValidDeterministicAndRunwayClearAcrossAllProfiles()
    {
        const double runwayLength = 1200.0;
        const double runwayWidth = 44.0;
        const double runwayHalfW = runwayWidth * 0.5;

        foreach (AirfieldSurfaceProfile profile in AllProfiles)
        {
            var plannedA = AirfieldNightLightingModel.PlanNightLights(profile, runwayLength, runwayWidth, profile.Id);
            var plannedB = AirfieldNightLightingModel.PlanNightLights(profile, runwayLength, runwayWidth, profile.Id);
            var summary = AirfieldNightLightingModel.SummarizeNightLights(profile, runwayLength, runwayWidth, profile.Id);

            Assert.Equal(plannedA.Count, plannedB.Count);
            Assert.Equal(plannedA.Count, summary.TotalLights);
            Assert.True(summary.RunwayFlares >= 36, $"{profile.Id} runway flares={summary.RunwayFlares}");
            Assert.True(summary.ThresholdGreen >= 6, $"{profile.Id} green threshold={summary.ThresholdGreen}");
            Assert.True(summary.StopBarRed >= 6, $"{profile.Id} red stop bar={summary.StopBarRed}");
            Assert.True(summary.TaxiBlue >= 10, $"{profile.Id} blue taxi={summary.TaxiBlue}");
            Assert.True(summary.ControlBeacons >= 1, $"{profile.Id} control beacons={summary.ControlBeacons}");
            Assert.True(summary.WindowGlows >= 1, $"{profile.Id} window glows={summary.WindowGlows}");
            Assert.True(summary.WindsockAccents >= 1, $"{profile.Id} windsock accents={summary.WindsockAccents}");
            Assert.True(summary.GroundPots >= 50, $"{profile.Id} ground pots={summary.GroundPots}");

            for (int i = 0; i < plannedA.Count; i++)
            {
                AirfieldNightLightPlacement a = plannedA[i];
                Assert.Equal(a, plannedB[i]);
                Assert.True(double.IsFinite(a.EastOffset) && double.IsFinite(a.Along) && double.IsFinite(a.HeightAboveGroundMeters));
                Assert.True(a.HeightAboveGroundMeters > 0.1);
                Assert.True(a.SizeMeters > 0.2f && a.Intensity > 0.2f);
                Assert.InRange(a.PhaseSeed, 0.0f, 1.0f);

                if (a.Kind == AirfieldNightLightKind.RunwayGooseneckFlare)
                {
                    // Must stay strictly outside the active runway deck width.
                    Assert.True(
                        System.Math.Abs(a.EastOffset) > runwayHalfW + 1.5,
                        $"{profile.Id} flare '{a.Tag}' encroaches on runway at x={a.EastOffset:F2}");
                    Assert.InRange(a.Along, 40.0, runwayLength - 40.0);
                    Assert.True(a.HasGroundPot);
                }
                else if (a.Kind == AirfieldNightLightKind.ApproachThresholdGreen)
                {
                    Assert.True(a.Along <= 0.0, $"{profile.Id} green threshold '{a.Tag}' at along={a.Along}");
                }
                else if (a.Kind == AirfieldNightLightKind.StopBarRed)
                {
                    Assert.True(a.Along >= runwayLength, $"{profile.Id} red stop bar '{a.Tag}' at along={a.Along}");
                }
            }
        }
    }

    [Fact]
    public void SteadyStateEvaluation_AllocatesZeroBytes()
    {
        // Warm up JIT before measuring.
        _ = AirfieldNightLightingModel.EvaluateFrame(-7.0f);
        _ = FleetExhaustAndPropModel.EvaluateNavAndLandingLights(-7.0f, 1.0, true);

        long airfieldBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            float accum = 0.0f;
            for (int i = 0; i < 4000; i++)
            {
                float elev = 12.0f - (i % 24);
                var frame = AirfieldNightLightingModel.EvaluateFrame(elev);
                accum += frame.NightFactor + frame.TowerWindowEnergy + frame.BalconyLightEnergy;
            }
            if (accum < -1.0f) throw new InvalidOperationException();
        });
        Assert.Equal(0L, airfieldBytes);

        long navBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            float accum = 0.0f;
            for (int i = 0; i < 4000; i++)
            {
                float elev = 10.0f - (i % 20);
                double gear = (i & 1) == 0 ? 1.0 : 0.0;
                var state = FleetExhaustAndPropModel.EvaluateNavAndLandingLights(elev, gear, (i & 3) == 0);
                accum += state.NavIntensity + state.LandingSpotEnergy;
            }
            if (accum < -1.0f) throw new InvalidOperationException();
        });
        Assert.Equal(0L, navBytes);
    }

    private static void AssertFiniteVec3(FleetExhaustAndPropModel.Vec3F v, string label)
    {
        Assert.True(
            float.IsFinite(v.X) && float.IsFinite(v.Y) && float.IsFinite(v.Z),
            $"Non-finite vector for {label}: ({v.X}, {v.Y}, {v.Z})");
    }
}
