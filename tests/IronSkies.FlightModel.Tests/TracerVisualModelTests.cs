using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class TracerVisualModelTests
{
    [Fact]
    public void CaliberScaling_IsStrictlyMonotonicAcrossAllSixChannels()
    {
        double[] calibers = [7.7, 12.7, 15.0, 20.0, 23.0, 30.0, 37.0];

        foreach (float nightBoost in new[] { 1.0f, 1.65f })
        {
            TracerVisualSample prev = default;
            for (int i = 0; i < calibers.Length; i++)
            {
                TracerVisualSample cur = TracerVisualModel.Evaluate(
                    TracerColorKind.Orange,
                    ageS: 0.25,
                    ignitionDelayS: 0.025,
                    burnDurationS: 1.8,
                    speedMs: 800.0,
                    nightBoost: nightBoost,
                    caliberMm: calibers[i]);
                Assert.True(cur.Visible);

                if (i > 0)
                {
                    Assert.True(cur.ThicknessMeters > prev.ThicknessMeters,
                        $"World width not monotonic at {calibers[i]} mm");
                    Assert.True(cur.MinPixels > prev.MinPixels,
                        $"MinPixels not monotonic at {calibers[i]} mm (nightBoost={nightBoost})");
                    Assert.True(cur.HdrMultiplier > prev.HdrMultiplier,
                        $"HdrMultiplier not monotonic at {calibers[i]} mm (nightBoost={nightBoost})");
                    Assert.True(cur.HaloRadiusMultiplier > prev.HaloRadiusMultiplier,
                        $"HaloRadiusMultiplier not monotonic at {calibers[i]} mm");
                    Assert.True(cur.SmokeWidthMeters > prev.SmokeWidthMeters,
                        $"SmokeWidthMeters not monotonic at {calibers[i]} mm");
                    Assert.True(cur.SmokeLengthSeconds > prev.SmokeLengthSeconds,
                        $"SmokeLengthSeconds not monotonic at {calibers[i]} mm");
                }
                prev = cur;
            }
        }

        // Spec 0093 / 0132 / 0136 measurable criteria: 7.7 mm reads clearly in daylight while 30 mm stays much thicker & brighter.
        TracerVisualSample s77 = TracerVisualModel.Evaluate(
            TracerColorKind.Red, 0.25, 0.025, 0.90, speedMs: 745.0, nightBoost: 1.0f, caliberMm: 7.7);
        TracerVisualSample s30 = TracerVisualModel.Evaluate(
            TracerColorKind.Orange, 0.25, 0.025, 2.00, speedMs: 540.0, nightBoost: 1.0f, caliberMm: 30.0);

        Assert.Equal(0.062f, s77.ThicknessMeters, precision: 3);
        Assert.Equal(0.184f, s30.ThicknessMeters, precision: 3);
        Assert.True(s77.MinPixels >= 2.20f, $"7.7mm daylight px_min {s77.MinPixels} too thin for MSAA/HiDPI daylight sky");
        Assert.True(s30.MinPixels >= s77.MinPixels * 2.0f, $"30mm px_min {s30.MinPixels} < 2.0x 7.7mm {s77.MinPixels}");
        Assert.Equal(6.20f, s30.HdrMultiplier, precision: 2);
        Assert.Equal(3.60f, s77.HdrMultiplier, precision: 2);
        Assert.True(s30.SmokeWidthMeters > s77.SmokeWidthMeters * 3.5f);
        // Shutter tau = 0.042 s: slow 30 mm MK 108 still reads shorter and fatter than fast 7.7 mm / 12.7 mm.
        Assert.True(s30.TailLengthMeters < s77.TailLengthMeters);
        Assert.Equal(540.0f * TracerVisualModel.ShutterExposureSeconds, s30.TailLengthMeters, precision: 2);
        // Deep saturated strontium-red resists AgX / blue-sky washout.
        Assert.True(s77.R >= 0.98f && s77.G <= 0.10f && s77.B <= 0.03f);
    }

    [Fact]
    public void SpecialTracerChemistries_RedHeadlight_DimGlimmspur_AndNationalPalettes()
    {
        // USAAF .50 M21 Headlight: 5.15x HDR, 3.30 px day floor, bright crimson.
        TracerVisualSample m20 = TracerVisualModel.Evaluate(
            TracerColorKind.Red, 0.25, 0.060, 2.15, 880.0, nightBoost: 1.0f, caliberMm: 12.7);
        TracerVisualSample m21 = TracerVisualModel.Evaluate(
            TracerColorKind.RedHeadlight, 0.25, 0.020, 1.50, 880.0, nightBoost: 1.0f, caliberMm: 12.7);
        Assert.Equal(5.15f, m21.HdrMultiplier, precision: 2);
        Assert.True(m21.HdrMultiplier > m20.HdrMultiplier);
        Assert.True(m21.MinPixels > m20.MinPixels);
        Assert.True(m21.R > m21.G && m21.G > m21.B);

        // Luftwaffe Glimmspur: dark-ignition delay (0.120 s), 0.35x HDR, strictly muted even at full night.
        TracerVisualSample glimmDark = TracerVisualModel.Evaluate(
            TracerColorKind.DimGlimmspur, 0.080, 0.120, 2.20, 790.0, nightBoost: 1.65f, caliberMm: 20.0);
        Assert.False(glimmDark.Visible);

        TracerVisualSample glimmLit = TracerVisualModel.Evaluate(
            TracerColorKind.DimGlimmspur, 0.40, 0.120, 2.20, 790.0, nightBoost: 1.65f, caliberMm: 20.0);
        Assert.True(glimmLit.Visible);
        Assert.True(glimmLit.HdrMultiplier <= 0.55f);

        // Distinct national chromaticities: Green is G-dominant, Red is R-dominant, YellowWhite has rich golden R & G with low B.
        TracerVisualSample green = TracerVisualModel.Evaluate(
            TracerColorKind.Green, 0.25, 0.025, 2.40, 705.0, nightBoost: 1.0f, caliberMm: 20.0);
        TracerVisualSample yw = TracerVisualModel.Evaluate(
            TracerColorKind.YellowWhite, 0.25, 0.025, 1.35, 860.0, nightBoost: 1.0f, caliberMm: 20.0);
        Assert.True(green.G > green.R && green.G > green.B);
        Assert.True(yw.R > 0.9f && yw.G > 0.55f && yw.B < 0.10f);

        // Daylight smoke is prominent; night smoke attenuates sharply.
        TracerVisualSample day20 = TracerVisualModel.Evaluate(
            TracerColorKind.Orange, 0.25, 0.025, 2.00, 790.0, nightBoost: 1.0f, caliberMm: 20.0);
        TracerVisualSample night20 = TracerVisualModel.Evaluate(
            TracerColorKind.Orange, 0.25, 0.025, 2.00, 790.0, nightBoost: 1.65f, caliberMm: 20.0);
        Assert.True(day20.SmokeOpacity > night20.SmokeOpacity * 4.0f);
        Assert.True(night20.HdrMultiplier > day20.HdrMultiplier);
        Assert.True(night20.MinPixels > day20.MinPixels);
    }

    [Fact]
    public void DaylightCockpitAimingReadability_RetainsNonSubpixelCoreAndSmokeAtCombatRange()
    {
        // Regression guard against cockpit daylight tracers collapsing into faint 1-px dust beyond 150 m.
        TracerVisualSample raf303 = TracerVisualModel.Evaluate(
            TracerColorKind.Red, 0.35, 0.025, 0.90, speedMs: 745.0, nightBoost: 1.0f, caliberMm: 7.7);
        TracerVisualSample us50 = TracerVisualModel.Evaluate(
            TracerColorKind.Red, 0.45, 0.060, 2.15, speedMs: 880.0, nightBoost: 1.0f, caliberMm: 12.7);
        TracerVisualSample hispano20 = TracerVisualModel.Evaluate(
            TracerColorKind.YellowWhite, 0.50, 0.025, 1.35, speedMs: 860.0, nightBoost: 1.0f, caliberMm: 20.0);

        // At 450 m dogfight/deflection range, even rifle-caliber .303 retains >= 1.95 px 1080p core diameter
        // and still reads >= 1.60 px at 750 m long range (old 1.92 * 0.48 = 0.92 px collapsed into sub-pixel dust).
        Assert.True(TracerVisualModel.EvaluateEffectiveCorePixels1080p(raf303, 450.0f) >= 1.95f);
        Assert.True(TracerVisualModel.EvaluateEffectiveCorePixels1080p(raf303, 750.0f) >= 1.60f);
        Assert.True(TracerVisualModel.EvaluateEffectiveCorePixels1080p(us50, 450.0f) >= 2.35f);
        Assert.True(TracerVisualModel.EvaluateEffectiveCorePixels1080p(hispano20, 450.0f) >= 3.00f);

        // Streak persistence & daylight smoke ribbons bridge deflection trajectories clearly.
        Assert.True(raf303.TailLengthMeters >= 28.0f);
        Assert.True(hispano20.TailLengthMeters >= 34.0f);
        Assert.True(raf303.HdrMultiplier >= 3.5f);
        Assert.True(hispano20.HdrMultiplier >= 5.0f);
        Assert.True(raf303.SmokeLengthSeconds >= 0.16f && raf303.SmokeOpacity >= 0.24f);
        Assert.True(hispano20.SmokeLengthSeconds >= 0.28f && hispano20.SmokeOpacity >= 0.34f);

        // Distance taper stays strictly monotonic with depth perception (never inverted).
        Assert.Equal(1.0f, TracerVisualModel.ComputeDistanceTaper(100.0f), precision: 4);
        Assert.True(TracerVisualModel.ComputeDistanceTaper(450.0f) < 1.0f);
        Assert.True(TracerVisualModel.ComputeDistanceTaper(900.0f) < TracerVisualModel.ComputeDistanceTaper(450.0f));
        Assert.True(TracerVisualModel.ComputeDistanceTaper(900.0f) >= 0.65f);
    }

    [Fact]
    public void SteadyStateEvaluation_AllocatesZeroBytes()
    {
        float sink = 0.0f;
        void Run()
        {
            for (int i = 0; i < 300; i++)
            {
                var color = (TracerColorKind)(1 + (i % 8));
                double cal = (i % 5) switch { 0 => 7.7, 1 => 12.7, 2 => 15.0, 3 => 20.0, _ => 30.0 };
                var sample = TracerVisualModel.Evaluate(color, 0.25, 0.025, 1.8, 760.0, 1.0f + (i & 1) * 0.65f, cal);
                sink += sample.ThicknessMeters + sample.MinPixels + sample.HdrMultiplier + sample.SmokeOpacity;
            }
        }

        Run();
        long allocated = AllocationProbe.MinAllocatedBytes(Run);
        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }

    [Fact]
    public void MultiGunWingBattery_StaggersTracerBeltPhaseAcrossSlots()
    {
        var ammo = AmmunitionLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "weapons"));
        var hurricane = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "hurricane-mk2b"));
        var ws = new WeaponSystem(hurricane, randomSeed: 12345UL, ammoCatalogue: ammo);
        var ground = FlatGround.Instance;

        // Single first-shot tick: staggered 12-gun Hurricane battery emits tracers immediately
        // from both wings instead of waiting 5 shots and clumping all 12 into one pulse.
        ws.Step(fire: true, Quat.Identity, new Vec3(0, 0, 500), new Vec3(0, 120, 0), ground, 1.0 / 240.0);
        int firstShotTracers = ws.Projectiles.Count(p => p.TracerColor != TracerColorKind.None);
        Assert.True(firstShotTracers >= 2, $"Expected immediate staggered tracers on first shot, got {firstShotTracers}");
        Assert.Contains(ws.Projectiles, p => p.TracerColor == TracerColorKind.Red && p.SlotIndex < 6);
        Assert.Contains(ws.Projectiles, p => p.TracerColor == TracerColorKind.Red && p.SlotIndex >= 6);
    }
}
