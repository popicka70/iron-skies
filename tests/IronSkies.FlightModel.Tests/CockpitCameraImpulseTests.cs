using System;
using IronSkies.Game;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class CockpitCameraImpulseTests
{
    private const double Dt60 = 1.0 / 60.0;

    private static CockpitCameraImpulseInput CruiseInput(
        double dt = Dt60,
        bool inCockpit = true,
        bool lockedView = false,
        double buffet = 0.0,
        int rounds = 0,
        double caliberMm = 20.0) => new(
            DeltaSeconds: dt,
            InCockpit: inCockpit,
            LockedView: lockedView,
            OnGround: false,
            GroundSpeedMs: 135.0,
            VerticalSpeedMs: 0.0,
            BuffetIntensity: buffet,
            CumulativeRoundsFired: rounds,
            WeaponCaliberMm: caliberMm,
            GroundSurface: GroundSurfaceKind.UnpavedPsp);

    private static CockpitCameraImpulseInput GroundInput(
        double dt = Dt60,
        double groundSpeedMs = 0.0,
        double verticalSpeedMs = 0.0,
        GroundSurfaceKind surface = GroundSurfaceKind.UnpavedPsp,
        bool inCockpit = true,
        bool lockedView = false,
        int rounds = 0) => new(
            DeltaSeconds: dt,
            InCockpit: inCockpit,
            LockedView: lockedView,
            OnGround: true,
            GroundSpeedMs: groundSpeedMs,
            VerticalSpeedMs: verticalSpeedMs,
            BuffetIntensity: 0.0,
            CumulativeRoundsFired: rounds,
            WeaponCaliberMm: 20.0,
            GroundSurface: surface);

    private static void AssertStrictlyZero(in CockpitCameraImpulseSample s)
    {
        Assert.False(s.Active);
        Assert.Equal(0.0f, s.EyeOffsetRightM);
        Assert.Equal(0.0f, s.EyeOffsetUpM);
        Assert.Equal(0.0f, s.EyeOffsetFwdM);
        Assert.Equal(0.0f, s.PitchOffsetDeg);
        Assert.Equal(0.0f, s.RollOffsetDeg);
        Assert.Equal(0.0f, s.YawOffsetDeg);
    }

    private static void AssertWithinHardBounds(in CockpitCameraImpulseSample s)
    {
        Assert.True(float.IsFinite(s.EyeOffsetRightM));
        Assert.True(float.IsFinite(s.EyeOffsetUpM));
        Assert.True(float.IsFinite(s.EyeOffsetFwdM));
        Assert.True(float.IsFinite(s.PitchOffsetDeg));
        Assert.True(float.IsFinite(s.RollOffsetDeg));
        Assert.True(float.IsFinite(s.YawOffsetDeg));

        Assert.InRange(s.EyeOffsetRightM, -CockpitCameraImpulseModel.MaxEyeOffsetMeters, CockpitCameraImpulseModel.MaxEyeOffsetMeters);
        Assert.InRange(s.EyeOffsetUpM, -CockpitCameraImpulseModel.MaxEyeOffsetMeters, CockpitCameraImpulseModel.MaxEyeOffsetMeters);
        Assert.InRange(s.EyeOffsetFwdM, -CockpitCameraImpulseModel.MaxEyeOffsetMeters, CockpitCameraImpulseModel.MaxEyeOffsetMeters);
        Assert.InRange(s.PitchOffsetDeg, -CockpitCameraImpulseModel.MaxAngleOffsetDegrees, CockpitCameraImpulseModel.MaxAngleOffsetDegrees);
        Assert.InRange(s.RollOffsetDeg, -CockpitCameraImpulseModel.MaxAngleOffsetDegrees, CockpitCameraImpulseModel.MaxAngleOffsetDegrees);
        Assert.InRange(s.YawOffsetDeg, -CockpitCameraImpulseModel.MaxAngleOffsetDegrees, CockpitCameraImpulseModel.MaxAngleOffsetDegrees);
    }

    [Fact]
    public void SmoothCruiseAndStationaryGround_AreStrictlyInvariantZero()
    {
        var airModel = new CockpitCameraImpulseModel();
        for (int i = 0; i < 180; i++)
        {
            var input = CruiseInput(buffet: i % 2 == 0 ? 0.0 : 0.01);
            CockpitCameraImpulseSample sample = airModel.Step(in input);
            AssertStrictlyZero(in sample);
        }

        var groundModel = new CockpitCameraImpulseModel();
        for (int i = 0; i < 180; i++)
        {
            var input = GroundInput(groundSpeedMs: i % 2 == 0 ? 0.0 : 1.5, surface: GroundSurfaceKind.UnpavedGrass);
            CockpitCameraImpulseSample sample = groundModel.Step(in input);
            AssertStrictlyZero(in sample);
        }
    }

    [Fact]
    public void OutsideCockpitAndLockedView_ForceExactZeroWithoutPhantomPopOnReentry()
    {
        var model = new CockpitCameraImpulseModel();

        // Active hazards while outside cockpit must produce exact zero.
        for (int i = 0; i < 30; i++)
        {
            var outside = new CockpitCameraImpulseInput(
                DeltaSeconds: Dt60,
                InCockpit: false,
                LockedView: false,
                OnGround: i >= 15,
                GroundSpeedMs: 40.0,
                VerticalSpeedMs: -4.0,
                BuffetIntensity: 0.95,
                CumulativeRoundsFired: i * 2,
                WeaponCaliberMm: 30.0,
                GroundSurface: GroundSurfaceKind.UnpavedGrass);
            CockpitCameraImpulseSample sample = model.Step(in outside);
            AssertStrictlyZero(in sample);
        }

        // Entering cockpit stationary at same round count must not fire a phantom recoil or touchdown.
        var reenter = GroundInput(groundSpeedMs: 0.0, rounds: 58);
        AssertStrictlyZero(model.Step(in reenter));

        // Locked view inside cockpit must also return exact zero under heavy stimulation.
        for (int i = 0; i < 20; i++)
        {
            var locked = CruiseInput(lockedView: true, buffet: 0.95, rounds: 58 + i * 2, caliberMm: 20.0);
            AssertStrictlyZero(model.Step(in locked));
        }
    }

    [Fact]
    public void Determinism_TwoModelsProduceBitIdenticalSequence()
    {
        var a = new CockpitCameraImpulseModel();
        var b = new CockpitCameraImpulseModel();

        int rounds = 0;
        for (int tick = 0; tick < 240; tick++)
        {
            if (tick >= 40 && tick < 90 && tick % 4 == 0)
            {
                rounds += 2;
            }

            bool onGround = tick >= 150;
            double vz = tick < 150 ? -2.8 : 0.0;
            double buffet = tick < 120 ? 0.65 : 0.0;
            var input = new CockpitCameraImpulseInput(
                DeltaSeconds: Dt60,
                InCockpit: true,
                LockedView: false,
                OnGround: onGround,
                GroundSpeedMs: onGround ? 30.0 : 120.0,
                VerticalSpeedMs: vz,
                BuffetIntensity: buffet,
                CumulativeRoundsFired: rounds,
                WeaponCaliberMm: 20.0,
                GroundSurface: GroundSurfaceKind.UnpavedPsp);

            CockpitCameraImpulseSample sa = a.Step(in input);
            CockpitCameraImpulseSample sb = b.Step(in input);

            Assert.Equal(sa, sb);
            AssertWithinHardBounds(in sa);
        }
    }

    [Fact]
    public void StallBuffet_ScalesSmoothlyAndSettlesCleanlyToZero()
    {
        double MeasureRms(double buffetIntensity)
        {
            var m = new CockpitCameraImpulseModel();
            double sumSq = 0.0;
            int n = 120;
            for (int i = 0; i < n; i++)
            {
                var input = CruiseInput(buffet: buffetIntensity);
                CockpitCameraImpulseSample s = m.Step(in input);
                AssertWithinHardBounds(in s);
                if (buffetIntensity > CockpitCameraImpulseModel.BuffetActiveThreshold)
                {
                    Assert.True(s.Active);
                }

                sumSq += s.EyeOffsetRightM * s.EyeOffsetRightM + s.EyeOffsetUpM * s.EyeOffsetUpM;
            }

            return System.Math.Sqrt(sumSq / n);
        }

        double rmsZero = MeasureRms(0.01);
        double rmsMild = MeasureRms(0.25);
        double rmsMid = MeasureRms(0.60);
        double rmsDeep = MeasureRms(1.00);

        Assert.Equal(0.0, rmsZero);
        Assert.True(rmsMild > 0.0002, $"Expected audible/visible mild stall buffet, got {rmsMild:F6}");
        Assert.True(rmsMid > rmsMild * 1.8, $"Expected mid buffet ({rmsMid:F6}) > mild ({rmsMild:F6})");
        Assert.True(rmsDeep > rmsMid * 1.5, $"Expected deep buffet ({rmsDeep:F6}) > mid ({rmsMid:F6})");

        // Verify clean settling back to exact zero when buffet ends.
        var settleModel = new CockpitCameraImpulseModel();
        for (int i = 0; i < 45; i++)
        {
            var high = CruiseInput(buffet: 0.90);
            Assert.True(settleModel.Step(in high).Active);
        }

        CockpitCameraImpulseSample finalSample = default;
        for (int i = 0; i < 90; i++)
        {
            var calm = CruiseInput(buffet: 0.0);
            finalSample = settleModel.Step(in calm);
        }

        AssertStrictlyZero(in finalSample);
    }

    [Fact]
    public void GunfireRecoil_KicksAftAndPitchUp_ScalesByCaliber_AndDecaysCriticallyDamped()
    {
        (float peakAft, float peakPitch, float maxPositiveFwd) MeasureSingleShot(double caliberMm)
        {
            var m = new CockpitCameraImpulseModel();
            var baseline = CruiseInput(rounds: 0, caliberMm: caliberMm);
            AssertStrictlyZero(m.Step(in baseline));

            float minFwd = 0.0f;
            float maxPitch = 0.0f;
            float maxFwd = 0.0f;

            for (int i = 0; i < 60; i++)
            {
                var input = CruiseInput(rounds: 1, caliberMm: caliberMm);
                CockpitCameraImpulseSample s = m.Step(in input);
                AssertWithinHardBounds(in s);
                minFwd = System.Math.Min(minFwd, s.EyeOffsetFwdM);
                maxFwd = System.Math.Max(maxFwd, s.EyeOffsetFwdM);
                maxPitch = System.Math.Max(maxPitch, s.PitchOffsetDeg);
            }

            // Must settle back to exact zero within 1 second after a single shot.
            CockpitCameraImpulseSample settled = m.Step(in baseline);
            for (int i = 0; i < 60; i++)
            {
                var calm = CruiseInput(rounds: 1, caliberMm: caliberMm);
                settled = m.Step(in calm);
            }

            AssertStrictlyZero(in settled);
            return (-minFwd, maxPitch, maxFwd);
        }

        var mg77 = MeasureSingleShot(7.7);
        var hmg127 = MeasureSingleShot(12.7);
        var cannon20 = MeasureSingleShot(20.0);
        var cannon30 = MeasureSingleShot(30.0);

        // Aft kick (EyeOffsetFwdM < 0) and subtle pitch-up (PitchOffsetDeg > 0).
        Assert.True(mg77.peakAft > 0.0005f, $"7.7 mm aft kick too small: {mg77.peakAft}");
        Assert.True(hmg127.peakAft > mg77.peakAft * 1.5f);
        Assert.True(cannon20.peakAft > hmg127.peakAft * 1.5f);
        Assert.True(cannon30.peakAft > cannon20.peakAft * 1.4f);

        Assert.True(cannon20.peakPitch > 0.15f && cannon20.peakPitch < 0.50f,
            $"20 mm pitch kick should be subtle and legible, got {cannon20.peakPitch:F3} deg");

        // Critically damped recovery: aft channel must NEVER overshoot positive forward.
        Assert.Equal(0.0f, cannon20.maxPositiveFwd);
        Assert.Equal(0.0f, cannon30.maxPositiveFwd);
    }

    [Fact]
    public void TouchdownThump_ScalesBySinkRate_HasDownwardCompressionAndDampedRebound()
    {
        (float minUp, float maxReboundUp, float minPitch) RunTouchdown(double sinkRateMs)
        {
            var m = new CockpitCameraImpulseModel();

            // Approach airborne with given sink rate.
            for (int i = 0; i < 15; i++)
            {
                var air = new CockpitCameraImpulseInput(
                    DeltaSeconds: Dt60,
                    InCockpit: true,
                    LockedView: false,
                    OnGround: false,
                    GroundSpeedMs: 42.0,
                    VerticalSpeedMs: -sinkRateMs,
                    BuffetIntensity: 0.0,
                    CumulativeRoundsFired: 0,
                    WeaponCaliberMm: 20.0,
                    GroundSurface: GroundSurfaceKind.PavedConcrete);
                AssertStrictlyZero(m.Step(in air));
            }

            // Touch down onto stationary contact (speed 0 isolates pure touchdown spring response).
            float minUp = 0.0f;
            float maxUp = 0.0f;
            float minPitch = 0.0f;
            CockpitCameraImpulseSample last = default;
            for (int i = 0; i < 120; i++)
            {
                var td = GroundInput(
                    groundSpeedMs: 0.0,
                    verticalSpeedMs: i == 0 ? -sinkRateMs : 0.0,
                    surface: GroundSurfaceKind.PavedConcrete);
                last = m.Step(in td);
                AssertWithinHardBounds(in last);
                minUp = System.Math.Min(minUp, last.EyeOffsetUpM);
                maxUp = System.Math.Max(maxUp, last.EyeOffsetUpM);
                minPitch = System.Math.Min(minPitch, last.PitchOffsetDeg);
            }

            AssertStrictlyZero(in last);
            return (minUp, maxUp, minPitch);
        }

        var gentle = RunTouchdown(0.9);
        var normal = RunTouchdown(2.2);
        var hard = RunTouchdown(4.8);

        // Downward compression (-Up) and nose-down nod (-Pitch).
        Assert.True(gentle.minUp < -0.001f);
        Assert.True(normal.minUp < gentle.minUp * 1.6f);
        Assert.True(hard.minUp < normal.minUp * 1.5f);
        Assert.True(hard.minPitch < -0.4f);

        // Damped upward rebound (+Up) much smaller than initial downward compression.
        Assert.True(hard.maxReboundUp > 0.0003f, $"Expected gentle damped rebound, got {hard.maxReboundUp:F6}");
        Assert.True(hard.maxReboundUp < System.Math.Abs(hard.minUp) * 0.20f);
    }

    [Fact]
    public void SurfaceRollRumble_DifferentiatesConcreteVsPspAndGrass_AndFadesOnLiftoff()
    {
        double MeasureSurfaceRms(GroundSurfaceKind surface)
        {
            var m = new CockpitCameraImpulseModel();
            double sumSq = 0.0;
            const int n = 120;
            for (int i = 0; i < n; i++)
            {
                var input = GroundInput(groundSpeedMs: 32.0, surface: surface);
                CockpitCameraImpulseSample s = m.Step(in input);
                AssertWithinHardBounds(in s);
                Assert.True(s.Active);
                sumSq += s.EyeOffsetUpM * s.EyeOffsetUpM + s.EyeOffsetRightM * s.EyeOffsetRightM;
            }

            return System.Math.Sqrt(sumSq / n);
        }

        double concreteRms = MeasureSurfaceRms(GroundSurfaceKind.PavedConcrete);
        double tarmacRms = MeasureSurfaceRms(GroundSurfaceKind.PavedTarmac);
        double pspRms = MeasureSurfaceRms(GroundSurfaceKind.UnpavedPsp);
        double grassRms = MeasureSurfaceRms(GroundSurfaceKind.UnpavedGrass);

        Assert.True(concreteRms > 0.0003);
        Assert.True(tarmacRms > concreteRms * 1.1);
        Assert.True(pspRms > concreteRms * 2.2, $"Expected PSP ({pspRms:F6}) >> Concrete ({concreteRms:F6})");
        Assert.True(grassRms > concreteRms * 2.5, $"Expected Grass ({grassRms:F6}) >> Concrete ({concreteRms:F6})");

        // Liftoff must fade rolling rumble cleanly back to exact zero.
        var liftoffModel = new CockpitCameraImpulseModel();
        for (int i = 0; i < 40; i++)
        {
            var roll = GroundInput(groundSpeedMs: 42.0, surface: GroundSurfaceKind.UnpavedPsp);
            Assert.True(liftoffModel.Step(in roll).Active);
        }

        CockpitCameraImpulseSample airborneSample = default;
        for (int i = 0; i < 90; i++)
        {
            var climb = CruiseInput(buffet: 0.0);
            airborneSample = liftoffModel.Step(in climb);
        }

        AssertStrictlyZero(in airborneSample);
    }

    [Fact]
    public void HardPhysicalBounds_HoldUnderSimultaneousExtremeChannels()
    {
        var m = new CockpitCameraImpulseModel();

        // Prime airborne high sink rate + maximum buffet + heavy 30 mm burst.
        int rounds = 0;
        for (int i = 0; i < 30; i++)
        {
            rounds += 4;
            var air = new CockpitCameraImpulseInput(
                DeltaSeconds: Dt60,
                InCockpit: true,
                LockedView: false,
                OnGround: false,
                GroundSpeedMs: 180.0,
                VerticalSpeedMs: -12.0,
                BuffetIntensity: 1.0,
                CumulativeRoundsFired: rounds,
                WeaponCaliberMm: 30.0,
                GroundSurface: GroundSurfaceKind.UnpavedGrass);
            AssertWithinHardBounds(m.Step(in air));
        }

        // Slam onto rough grass while still firing 30 mm cannons at full speed.
        for (int i = 0; i < 90; i++)
        {
            rounds += 4;
            var slam = new CockpitCameraImpulseInput(
                DeltaSeconds: Dt60,
                InCockpit: true,
                LockedView: false,
                OnGround: true,
                GroundSpeedMs: 85.0,
                VerticalSpeedMs: i == 0 ? -12.0 : 0.0,
                BuffetIntensity: 1.0,
                CumulativeRoundsFired: rounds,
                WeaponCaliberMm: 30.0,
                GroundSurface: GroundSurfaceKind.UnpavedGrass);
            CockpitCameraImpulseSample s = m.Step(in slam);
            AssertWithinHardBounds(in s);
            Assert.True(s.Active);
        }
    }

    [Fact]
    public void NonFiniteInputs_ReturnExactZeroWithoutPoisoningState()
    {
        var m = new CockpitCameraImpulseModel();

        // Drive valid buffet first.
        for (int i = 0; i < 10; i++)
        {
            var ok = CruiseInput(buffet: 0.8);
            Assert.True(m.Step(in ok).Active);
        }

        CockpitCameraImpulseInput[] badInputs =
        [
            CruiseInput(dt: double.NaN, buffet: 0.8),
            CruiseInput(dt: double.PositiveInfinity, buffet: 0.8),
            CruiseInput(buffet: double.NaN),
            CruiseInput(caliberMm: double.NegativeInfinity, rounds: 1),
            GroundInput(groundSpeedMs: double.NaN),
            GroundInput(verticalSpeedMs: double.PositiveInfinity),
        ];

        for (int i = 0; i < badInputs.Length; i++)
        {
            CockpitCameraImpulseSample bad = m.Step(in badInputs[i]);
            AssertStrictlyZero(in bad);
        }

        // Subsequent valid input must still evaluate cleanly and finitely.
        var recovered = CruiseInput(buffet: 0.8);
        CockpitCameraImpulseSample after = m.Step(in recovered);
        Assert.True(after.Active);
        AssertWithinHardBounds(in after);
    }

    [Fact]
    public void Reset_RestoresExactFreshState()
    {
        var reused = new CockpitCameraImpulseModel();
        var fresh = new CockpitCameraImpulseModel();

        // Pollute reused model with all 4 channels.
        for (int i = 0; i < 40; i++)
        {
            var dirty = new CockpitCameraImpulseInput(
                DeltaSeconds: Dt60,
                InCockpit: true,
                LockedView: false,
                OnGround: i >= 20,
                GroundSpeedMs: 40.0,
                VerticalSpeedMs: -4.0,
                BuffetIntensity: 0.9,
                CumulativeRoundsFired: i * 2,
                WeaponCaliberMm: 20.0,
                GroundSurface: GroundSurfaceKind.UnpavedPsp);
            reused.Step(in dirty);
        }

        reused.Reset();
        AssertStrictlyZero(reused.Current);

        // Now feed identical sequence to reused and fresh; outputs must match bit-for-bit.
        for (int i = 0; i < 60; i++)
        {
            var input = CruiseInput(buffet: 0.75, rounds: i / 3, caliberMm: 20.0);
            Assert.Equal(fresh.Step(in input), reused.Step(in input));
        }
    }

    [Fact]
    public void DemoModeParserAndCaliberInference_MapAllExpectedValues()
    {
        Assert.Equal(CockpitCameraImpulseDemoMode.None, CockpitCameraImpulseModel.ParseDemoMode(null));
        Assert.Equal(CockpitCameraImpulseDemoMode.None, CockpitCameraImpulseModel.ParseDemoMode(""));
        Assert.Equal(CockpitCameraImpulseDemoMode.None, CockpitCameraImpulseModel.ParseDemoMode("unknown"));
        Assert.Equal(CockpitCameraImpulseDemoMode.Cruise, CockpitCameraImpulseModel.ParseDemoMode("cruise"));
        Assert.Equal(CockpitCameraImpulseDemoMode.Buffet, CockpitCameraImpulseModel.ParseDemoMode("BUFFET"));
        Assert.Equal(CockpitCameraImpulseDemoMode.Recoil, CockpitCameraImpulseModel.ParseDemoMode("Recoil"));
        Assert.Equal(CockpitCameraImpulseDemoMode.Touchdown, CockpitCameraImpulseModel.ParseDemoMode("touchdown"));

        Assert.Equal(7.7, CockpitCameraImpulseModel.InferCaliberMm(0.011, 2.0));
        Assert.Equal(12.7, CockpitCameraImpulseModel.InferCaliberMm(0.046, 5.0));
        Assert.Equal(20.0, CockpitCameraImpulseModel.InferCaliberMm(0.130, 12.0));
        Assert.Equal(30.0, CockpitCameraImpulseModel.InferCaliberMm(0.330, 25.0));
    }

    [Fact]
    public void AllocationProbe_StepAllocatesZeroBytes()
    {
        var model = new CockpitCameraImpulseModel();

        // Warm up JIT across all channels before probing.
        int rounds = 0;
        for (int i = 0; i < 30; i++)
        {
            rounds++;
            var warm = new CockpitCameraImpulseInput(
                DeltaSeconds: Dt60,
                InCockpit: true,
                LockedView: false,
                OnGround: i >= 15,
                GroundSpeedMs: 36.0,
                VerticalSpeedMs: i < 15 ? -3.0 : 0.0,
                BuffetIntensity: 0.7,
                CumulativeRoundsFired: rounds,
                WeaponCaliberMm: 20.0,
                GroundSurface: GroundSurfaceKind.UnpavedPsp);
            model.Step(in warm);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 120; i++)
            {
                var input = new CockpitCameraImpulseInput(
                    DeltaSeconds: Dt60,
                    InCockpit: true,
                    LockedView: false,
                    OnGround: (i & 32) != 0,
                    GroundSpeedMs: 35.0,
                    VerticalSpeedMs: (i & 32) == 0 ? -2.5 : 0.0,
                    BuffetIntensity: 0.8,
                    CumulativeRoundsFired: rounds + (i >> 2),
                    WeaponCaliberMm: 20.0,
                    GroundSurface: GroundSurfaceKind.UnpavedPsp);
                model.Step(in input);
            }
        });

        Assert.Equal(0L, allocated);
    }
}
