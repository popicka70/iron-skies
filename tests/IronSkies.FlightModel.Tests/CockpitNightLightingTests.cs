using System;
using System.Collections.Generic;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public class CockpitNightLightingTests
{
    private static readonly (string Id, SpitfireCockpitMotionModel.CockpitLightingNation Nation)[] ExpectedFleetNations =
    [
        // RAF (7)
        ("hurricane-mk2b", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("spitfire-mk2a", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("spitfire-mk9", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("spitfire-mk14", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("typhoon-1b", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("tempest-v", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("mosquito-fb6", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("lancaster-b1", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("halifax-b3", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("wellington-bx", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        // USAAF (10)
        ("p51d-25", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        ("p47b", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        ("p47d-25", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        ("p38j", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        ("p39q", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        ("a20g", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        ("b25j", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        ("b26b", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        ("b17g", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        ("b24j", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        ("c47", SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf),
        // Luftwaffe (10)
        ("bf109-f2", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("bf109-g6", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("bf109-k4", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("fw190-a8", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("fw190-d9", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("bf110-g4", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("hs129", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("ju87d", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("ju88-a4", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("he111-h16", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("he177", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("ju52-3m", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("me262-a1a", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("ar234-b2", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("ho229-v3", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("me163-b1a", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        // VVS (10)
        ("la5fn", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("la7", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("yak1", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("yak9", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("yak3", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("i16", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("il2m3", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("pe2", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("po2", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("fokker-dr1", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("albatros-dva", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("nieuport-17", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("sopwith-triplane", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("sopwith-camel", SpitfireCockpitMotionModel.CockpitLightingNation.Raf),
        ("tu2", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("il4", SpitfireCockpitMotionModel.CockpitLightingNation.Vvs),
        ("a6m2", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("a6m5", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("d3a1", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("g4m1", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("cr42", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("ki43", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("mc202", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
        ("sm79", SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe),
    ];

    [Fact]
    public void All26Aircraft_MapToExpectedHistoricalNationProfiles()
    {
        Assert.Equal(61, ExpectedFleetNations.Length);
        Assert.Equal(61, SpitfireCockpitMotionModel.AllFleetAircraftIds.Length);

        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach ((string id, SpitfireCockpitMotionModel.CockpitLightingNation expectedNation) in ExpectedFleetNations)
        {
            Assert.True(seen.Add(id), $"Duplicate aircraft id {id}");
            Assert.Contains(id, SpitfireCockpitMotionModel.AllFleetAircraftIds);

            var nation = SpitfireCockpitMotionModel.GetNightLightingNation(id);
            Assert.Equal(expectedNation, nation);

            var profile = SpitfireCockpitMotionModel.GetNightLightingProfile(id);
            Assert.Equal(expectedNation, profile.Nation);
            AssertValidRgb(profile.FloodColor);
            AssertValidRgb(profile.DialLumeColor);
            AssertValidRgb(profile.NeedleLumeColor);
            AssertValidRgb(profile.HorizonLumeColor);
            AssertValidRgb(profile.NightBounceTint);
            Assert.InRange(profile.FloodMaxEnergy, 0.25f, 1.50f);
            Assert.InRange(profile.DialLumeMaxEnergy, 0.30f, 1.00f);
            Assert.InRange(profile.NeedleLumeMaxEnergy, 0.20f, 0.90f);
            Assert.InRange(profile.HorizonLumeMaxEnergy, 0.25f, 0.95f);
            Assert.InRange(profile.ReflectorNightDimMax, 0.20f, 0.65f);
        }

        // Verify distinct authentic nation colour signatures:
        var raf = SpitfireCockpitMotionModel.GetNightLightingProfile("spitfire-mk9");
        var usaaf = SpitfireCockpitMotionModel.GetNightLightingProfile("p51d-25");
        var lw = SpitfireCockpitMotionModel.GetNightLightingProfile("bf110-g4");

        // RAF: crimson/amber-red flood (red-dominant) + pale radium green-white dials
        Assert.True(raf.FloodColor.R > raf.FloodColor.G * 2.5f && raf.FloodColor.R > raf.FloodColor.B * 3.0f);
        Assert.True(raf.DialLumeColor.G > raf.DialLumeColor.R && raf.DialLumeColor.B > 0.65f);

        // USAAF: warmer amber-red flood (more green than RAF) + yellow-green fluorescent dials (low blue)
        Assert.True(usaaf.FloodColor.R > usaaf.FloodColor.G && usaaf.FloodColor.G > raf.FloodColor.G);
        Assert.True(usaaf.DialLumeColor.G > usaaf.DialLumeColor.B * 2.0f && usaaf.DialLumeColor.R > 0.75f);

        // Luftwaffe: cool UV-violet/slate flood (blue-dominant) + crisp pale-green Leuchtfarbe dials
        Assert.True(lw.FloodColor.B > lw.FloodColor.R && lw.FloodColor.B > lw.FloodColor.G);
        Assert.True(lw.DialLumeColor.G > lw.DialLumeColor.R && lw.DialLumeColor.G > lw.DialLumeColor.B);
    }

    [Fact]
    public void MiddayAndAboveFiveDegrees_StrictlyZeroNightInvariance()
    {
        var dayBounce = new SpitfireCockpitMotionModel.NightRgb(0.85f, 0.88f, 0.92f);
        const float dayEnergy = 0.22f;

        float[] daytimeElevations = [5.0f, 5.01f, 8.0f, 15.0f, 42.0f, 75.0f, 90.0f];
        foreach (string id in SpitfireCockpitMotionModel.AllFleetAircraftIds)
        {
            var profile = SpitfireCockpitMotionModel.GetNightLightingProfile(id);
            foreach (float elev in daytimeElevations)
            {
                Assert.Equal(0.0f, SpitfireCockpitMotionModel.ComputeNightLightingFactor(elev));
                var state = SpitfireCockpitMotionModel.EvaluateNightLighting(
                    in profile, elev, dayBounce, dayEnergy, floodEnergyScale: 1.25f);

                Assert.Equal(0.0f, state.NightFactor);
                Assert.Equal(dayBounce, state.BounceColor);
                Assert.Equal(dayEnergy, state.BounceEnergy);
                Assert.False(state.FloodVisible);
                Assert.Equal(0.0f, state.FloodEnergy);
                Assert.False(state.LumeEnabled);
                Assert.Equal(0.0f, state.DialLumeEnergy);
                Assert.Equal(0.0f, state.NeedleLumeEnergy);
                Assert.Equal(0.0f, state.HorizonLumeEnergy);
                Assert.Equal(0.0f, state.ReflectorTransparency);
            }
        }
    }

    [Fact]
    public void TwilightToNightRamp_IsMonotonicAndContinuousAcrossZeroDegrees()
    {
        var profile = SpitfireCockpitMotionModel.GetNightLightingProfile("spitfire-mk9");
        var dayBounce = new SpitfireCockpitMotionModel.NightRgb(0.84f, 0.86f, 0.84f);
        const float dayEnergy = 0.24f;

        float prevFactor = -1.0f;
        float prevFlood = -1.0f;
        float prevDial = -1.0f;
        float prevNeedle = -1.0f;
        float prevHorizon = -1.0f;
        float prevRefl = -1.0f;

        // Sweep from +5.0 deg down to -10.0 deg in 0.25 deg steps.
        for (int step = 0; step <= 60; step++)
        {
            float elev = 5.0f - step * 0.25f;
            float factor = SpitfireCockpitMotionModel.ComputeNightLightingFactor(elev);
            var state = SpitfireCockpitMotionModel.EvaluateNightLighting(in profile, elev, dayBounce, dayEnergy);

            Assert.InRange(factor, 0.0f, 1.0f);
            Assert.Equal(factor, state.NightFactor);

            if (step > 0)
            {
                Assert.True(factor >= prevFactor, $"Factor regressed at {elev} deg: {factor} < {prevFactor}");
                Assert.True(state.FloodEnergy >= prevFlood, $"Flood energy regressed at {elev} deg");
                Assert.True(state.DialLumeEnergy >= prevDial, $"Dial lume regressed at {elev} deg");
                Assert.True(state.NeedleLumeEnergy >= prevNeedle, $"Needle lume regressed at {elev} deg");
                Assert.True(state.HorizonLumeEnergy >= prevHorizon, $"Horizon lume regressed at {elev} deg");
                Assert.True(state.ReflectorTransparency >= prevRefl, $"Reflector dimming regressed at {elev} deg");
            }

            if (elev <= -6.0f)
            {
                Assert.Equal(1.0f, factor);
            }

            prevFactor = factor;
            prevFlood = state.FloodEnergy;
            prevDial = state.DialLumeEnergy;
            prevNeedle = state.NeedleLumeEnergy;
            prevHorizon = state.HorizonLumeEnergy;
            prevRefl = state.ReflectorTransparency;
        }

        // Specifically verify no discontinuous jump at 0.0 deg (smooth twilight through horizon).
        float justAboveZero = SpitfireCockpitMotionModel.ComputeNightLightingFactor(0.05f);
        float atZero = SpitfireCockpitMotionModel.ComputeNightLightingFactor(0.0f);
        float justBelowZero = SpitfireCockpitMotionModel.ComputeNightLightingFactor(-0.05f);

        Assert.InRange(atZero, 0.35f, 0.55f);
        Assert.True(MathF.Abs(atZero - justAboveZero) < 0.02f, $"Jump above 0 deg: {justAboveZero} -> {atZero}");
        Assert.True(MathF.Abs(justBelowZero - atZero) < 0.02f, $"Jump below 0 deg: {atZero} -> {justBelowZero}");
    }

    [Fact]
    public void All26Aircraft_LightPlacementsWithin1_2mOfPilotEyeAndWideDeckRadii()
    {
        string[] wideMultiEngine =
        [
            "mosquito-fb6", "ju88-a4", "he111-h16", "b25j", "b26b",
            "c47", "b17g", "b24j", "lancaster-b1", "halifax-b3", "ju52-3m",
        ];

        foreach (string id in SpitfireCockpitMotionModel.AllFleetAircraftIds)
        {
            (float ex, float ey, float ez) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum(id);
            var placement = SpitfireCockpitMotionModel.ComputeLightPlacement(id, ex, ey, ez);

            float bounceDist = Distance3D(placement.BounceX, placement.BounceY, placement.BounceZ, ex, ey, ez);
            float floodDist = Distance3D(placement.FloodX, placement.FloodY, placement.FloodZ, ex, ey, ez);

            Assert.True(float.IsFinite(bounceDist) && bounceDist <= 1.2f,
                $"{id} bounce distance {bounceDist:F3} m exceeds 1.2 m from pilot eye ({ex},{ey},{ez})");
            Assert.True(float.IsFinite(floodDist) && floodDist <= 1.2f,
                $"{id} flood distance {floodDist:F3} m exceeds 1.2 m from pilot eye ({ex},{ey},{ez})");

            Assert.InRange(placement.BounceRange, 1.50f, 3.25f);
            Assert.InRange(placement.FloodRange, 1.40f, 3.30f);
            Assert.InRange(placement.FloodAttenuation, 0.70f, 1.50f);
            Assert.InRange(placement.FloodEnergyScale, 0.90f, 1.75f);

            // Directional panel-hooded SpotLight3D aim & cone invariants:
            Assert.True(float.IsFinite(placement.FloodTargetX)
                && float.IsFinite(placement.FloodTargetY)
                && float.IsFinite(placement.FloodTargetZ),
                $"{id} flood target is non-finite");
            float aimDx = placement.FloodTargetX - placement.FloodX;
            float aimDy = placement.FloodTargetY - placement.FloodY;
            float aimDz = placement.FloodTargetZ - placement.FloodZ;
            float aimLen = MathF.Sqrt(aimDx * aimDx + aimDy * aimDy + aimDz * aimDz);
            Assert.InRange(aimLen, 0.25f, 1.25f);
            // Aim strictly downward (-Y) and forward (-Z) onto the instrument panel & lower pedestal
            // so upper windscreen arches and canopy mullions stay naturally dark at night.
            Assert.True(aimDy < -0.15f, $"{id} flood spot must aim downward onto panel (dy={aimDy:F3})");
            Assert.True(aimDz < -0.25f, $"{id} flood spot must aim forward onto panel (dz={aimDz:F3})");
            float pitchDeg = MathF.Atan2(aimDy, -aimDz) * (180.0f / MathF.PI);
            Assert.InRange(pitchDeg, -52.0f, -24.0f);
            Assert.InRange(placement.FloodSpotAngleDeg, 54.0f, 64.0f);
            Assert.InRange(placement.FloodSpotAttenuation, 1.50f, 1.80f);
        }

        // Verify side-by-side multi-engine / bomber flight decks get widened 2.4-3.2 m radii and wider cones
        foreach (string id in wideMultiEngine)
        {
            (float ex, float ey, float ez) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum(id);
            var placement = SpitfireCockpitMotionModel.ComputeLightPlacement(id, ex, ey, ez);
            Assert.InRange(placement.BounceRange, 2.40f, 3.20f);
            Assert.InRange(placement.FloodRange, 2.40f, 3.20f);
            Assert.InRange(placement.FloodSpotAngleDeg, 60.0f, 64.0f);
        }

        // Verify single-seat fighters keep tighter panel-hooded cones (54-58 deg)
        foreach (string id in new[] { "spitfire-mk9", "bf109-f2", "bf109-g6", "p47d-25", "tempest-v", "p51d-25" })
        {
            (float ex, float ey, float ez) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum(id);
            var placement = SpitfireCockpitMotionModel.ComputeLightPlacement(id, ex, ey, ez);
            Assert.InRange(placement.FloodSpotAngleDeg, 54.0f, 58.0f);
        }

        // Verify Spitfire Mk IX midday bounce placement stays bit-identical
        var spitEye = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum("spitfire-mk9");
        var spitPlacement = SpitfireCockpitMotionModel.ComputeLightPlacement("spitfire-mk9", spitEye.X, spitEye.Y, spitEye.Z);
        Assert.Equal(0.0f, spitPlacement.BounceX);
        Assert.Equal(0.58f, spitPlacement.BounceY);
        Assert.Equal(-0.08f, spitPlacement.BounceZ);
        Assert.Equal(1.60f, spitPlacement.BounceRange);
    }

    [Fact]
    public void NonFiniteInputs_ProduceFiniteBoundedOutputs()
    {
        var profile = SpitfireCockpitMotionModel.GetNightLightingProfile("lancaster-b1");
        var dayBounce = new SpitfireCockpitMotionModel.NightRgb(0.87f, 0.91f, 0.99f);

        foreach (float badVal in new[] { float.NaN, float.PositiveInfinity, float.NegativeInfinity })
        {
            var placement = SpitfireCockpitMotionModel.ComputeLightPlacement("c47", badVal, badVal, badVal);
            Assert.True(float.IsFinite(placement.BounceX) && float.IsFinite(placement.BounceY) && float.IsFinite(placement.BounceZ));
            Assert.True(float.IsFinite(placement.FloodX) && float.IsFinite(placement.FloodY) && float.IsFinite(placement.FloodZ));
            Assert.True(float.IsFinite(placement.FloodTargetX) && float.IsFinite(placement.FloodTargetY) && float.IsFinite(placement.FloodTargetZ));
            Assert.InRange(placement.FloodSpotAngleDeg, 54.0f, 64.0f);
            Assert.InRange(placement.FloodSpotAttenuation, 1.50f, 1.80f);
            float aimLen = Distance3D(
                placement.FloodX, placement.FloodY, placement.FloodZ,
                placement.FloodTargetX, placement.FloodTargetY, placement.FloodTargetZ);
            Assert.True(float.IsFinite(aimLen) && aimLen > 0.25f);
        }

        foreach (float badElev in new[] { float.NaN, float.PositiveInfinity, float.NegativeInfinity })
        {
            Assert.Equal(0.0f, SpitfireCockpitMotionModel.ComputeNightLightingFactor(badElev));
            var state = SpitfireCockpitMotionModel.EvaluateNightLighting(in profile, badElev, dayBounce, float.NaN, float.NaN);
            AssertValidRgb(state.BounceColor);
            AssertValidRgb(state.FloodColor);
            AssertValidRgb(state.DialLumeColor);
            AssertValidRgb(state.NeedleLumeColor);
            AssertValidRgb(state.HorizonLumeColor);
            Assert.True(float.IsFinite(state.BounceEnergy) && state.BounceEnergy >= 0.0f);
            Assert.True(float.IsFinite(state.FloodEnergy) && state.FloodEnergy >= 0.0f);
            Assert.True(float.IsFinite(state.DialLumeEnergy) && state.DialLumeEnergy >= 0.0f);
            Assert.True(float.IsFinite(state.NeedleLumeEnergy) && state.NeedleLumeEnergy >= 0.0f);
            Assert.True(float.IsFinite(state.HorizonLumeEnergy) && state.HorizonLumeEnergy >= 0.0f);
            Assert.True(float.IsFinite(state.ReflectorTransparency) && state.ReflectorTransparency >= 0.0f);
        }
    }

    [Fact]
    public void EvaluateNightLighting_DoesNotAllocate()
    {
        var profile = SpitfireCockpitMotionModel.GetNightLightingProfile("bf110-g4");
        var dayBounce = new SpitfireCockpitMotionModel.NightRgb(0.87f, 0.91f, 0.99f);

        for (int i = 0; i < 1_000; i++)
        {
            _ = SpitfireCockpitMotionModel.EvaluateNightLighting(in profile, -4.0f, dayBounce, 0.20f, 1.08f);
            _ = SpitfireCockpitMotionModel.ComputeLightPlacement("bf110-g4", 0.0f, 0.905f, -1.040f);
        }

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0.0f;
            for (int i = 0; i < 10_000; i++)
            {
                float elev = 8.0f - (i % 200) * 0.1f;
                var s = SpitfireCockpitMotionModel.EvaluateNightLighting(in profile, elev, dayBounce, 0.20f, 1.08f);
                var p = SpitfireCockpitMotionModel.ComputeLightPlacement(
                    SpitfireCockpitMotionModel.AllFleetAircraftIds[i % SpitfireCockpitMotionModel.AllFleetAircraftIds.Length],
                    0.0f, 0.72f, 0.05f);
                sink += s.NightFactor + s.BounceEnergy + s.FloodEnergy
                    + s.DialLumeEnergy + s.NeedleLumeEnergy + s.HorizonLumeEnergy + s.ReflectorTransparency
                    + p.FloodTargetY + p.FloodSpotAngleDeg;
            }
        });

        Assert.True(float.IsFinite(sink));
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void VvsNightLightingProfile_IsDistinctBlueWhiteAndCyanGreen_WithZeroAlloc()
    {
        foreach (string id in new[] { "la5fn", "la7", "yak1", "yak9", "yak3", "i16", "il2m3", "pe2", "tu2", "il4" })
        {
            Assert.Equal(SpitfireCockpitMotionModel.CockpitLightingNation.Vvs,
                SpitfireCockpitMotionModel.GetNightLightingNation(id));
            var byId = SpitfireCockpitMotionModel.GetNightLightingProfile(id);
            Assert.Equal(SpitfireCockpitMotionModel.CockpitLightingNation.Vvs, byId.Nation);
        }

        var vvs = SpitfireCockpitMotionModel.GetNightLightingProfile(SpitfireCockpitMotionModel.CockpitLightingNation.Vvs);
        var lw = SpitfireCockpitMotionModel.GetNightLightingProfile(SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe);
        AssertValidRgb(vvs.FloodColor);
        AssertValidRgb(vvs.DialLumeColor);
        AssertValidRgb(vvs.NeedleLumeColor);
        AssertValidRgb(vvs.HorizonLumeColor);
        AssertValidRgb(vvs.NightBounceTint);

        // VVS authentic blue-white flood (B > G > R, greener than Luftwaffe UV-violet) + UV cyan-green phosphor dials.
        Assert.True(vvs.FloodColor.B > vvs.FloodColor.G && vvs.FloodColor.G > vvs.FloodColor.R);
        Assert.True(vvs.FloodColor.G > lw.FloodColor.G + 0.20f);
        Assert.True(vvs.DialLumeColor.G > vvs.DialLumeColor.R && vvs.DialLumeColor.B > 0.75f);

        // Midday invariance & full-night glow.
        var dayBounce = new SpitfireCockpitMotionModel.NightRgb(0.85f, 0.88f, 0.92f);
        var midday = SpitfireCockpitMotionModel.EvaluateNightLighting(in vvs, 25.0f, dayBounce, 0.22f);
        Assert.False(midday.FloodVisible);
        Assert.False(midday.LumeEnabled);
        Assert.Equal(0.0f, midday.DialLumeEnergy);

        var night = SpitfireCockpitMotionModel.EvaluateNightLighting(in vvs, -10.0f, dayBounce, 0.22f);
        Assert.True(night.FloodVisible && night.LumeEnabled);
        Assert.Equal(vvs.FloodColor, night.FloodColor);
        Assert.Equal(vvs.DialLumeMaxEnergy, night.DialLumeEnergy, 5);
    }

    private static float Distance3D(float x1, float y1, float z1, float x2, float y2, float z2)
    {
        float dx = x1 - x2;
        float dy = y1 - y2;
        float dz = z1 - z2;
        return MathF.Sqrt(dx * dx + dy * dy + dz * dz);
    }

    private static void AssertValidRgb(SpitfireCockpitMotionModel.NightRgb rgb)
    {
        Assert.True(float.IsFinite(rgb.R) && rgb.R >= 0.0f && rgb.R <= 1.0f, $"Invalid R: {rgb.R}");
        Assert.True(float.IsFinite(rgb.G) && rgb.G >= 0.0f && rgb.G <= 1.0f, $"Invalid G: {rgb.G}");
        Assert.True(float.IsFinite(rgb.B) && rgb.B >= 0.0f && rgb.B <= 1.0f, $"Invalid B: {rgb.B}");
    }

    [Theory]
    [InlineData("HoodPane", false)]
    [InlineData("ArmourPane", false)]
    [InlineData("RearArmourPane", false)]
    [InlineData("QuarterPanes", false)]
    [InlineData("ReflectorPane", false)]
    [InlineData("CockpitStructure", true)]
    [InlineData("ControlColumn", true)]
    [InlineData("GaugeGlazing", true)]
    public void CockpitLampsDoNotShineOnCanopyGlass(string meshName, bool lit) =>
        Assert.Equal(lit, SpitfireCockpitMotionModel.IsLitByCockpitLamps(meshName));
}
