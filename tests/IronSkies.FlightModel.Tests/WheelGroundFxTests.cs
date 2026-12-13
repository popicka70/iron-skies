using System;
using IronSkies.Game;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class WheelGroundFxTests
{
    private static WheelGroundFxModel.WheelGroundFxInput MakeInput(
        bool onGround = true,
        float groundSpeedMs = 0.0f,
        float sinkRateMs = 0.0f,
        float aglMeters = 1.5f,
        float gearPosition = 1.0f,
        float throttle = 0.0f,
        float rpmNorm = 0.0f,
        float rain = 0.0f,
        float snow = 0.0f,
        GroundSurfaceKind surface = GroundSurfaceKind.PavedConcrete,
        float airframeScale = 1.0f,
        bool isJet = false,
        bool galleryMode = false,
        float dt = 1.0f / 60.0f) =>
        new(
            OnGround: onGround,
            GroundSpeedMs: groundSpeedMs,
            SinkRateMs: sinkRateMs,
            AltitudeAglMeters: aglMeters,
            GearPosition: gearPosition,
            Throttle: throttle,
            PropellerRpmNorm: rpmNorm,
            RainIntensity: rain,
            SnowIntensity: snow,
            Surface: surface,
            AirframeScale: airframeScale,
            IsJet: isJet,
            GalleryMode: galleryMode,
            DeltaSeconds: dt);

    [Fact]
    public void DryTouchdownAboveThreshold_TriggersCrispTireSmokeBurstWithValidLifetime()
    {
        var state = new WheelGroundFxModel.WheelGroundFxState();

        // Approach airborne -> arms touchdown detector with strictly zero emission.
        for (int i = 0; i < 20; i++)
        {
            WheelGroundFxModel.WheelGroundFxStep air = WheelGroundFxModel.Step(
                ref state,
                MakeInput(onGround: false, groundSpeedMs: 44.0f, sinkRateMs: 2.2f, aglMeters: 8.0f));
            Assert.False(air.AnyEmission);
        }

        // First touchdown frame at 42 m/s on dry concrete.
        WheelGroundFxModel.WheelGroundFxStep touch = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 42.0f, sinkRateMs: 1.9f, aglMeters: 1.5f, surface: GroundSurfaceKind.PavedConcrete));

        Assert.True(touch.Touchdown.Triggered);
        Assert.True(touch.Touchdown.SpinupActive);
        Assert.InRange(touch.Touchdown.ImmediatePuffsPerMainWheel, 6, 10);
        Assert.InRange(touch.Touchdown.LifetimeSeconds, 1.50f, 2.20f);
        Assert.True(touch.Touchdown.StartScaleMeters > 0.35f);
        Assert.True(touch.Touchdown.EndScaleMeters > touch.Touchdown.StartScaleMeters);
        Assert.InRange(touch.Touchdown.Opacity, 0.50f, 0.90f);
        Assert.False(touch.Roll.Active); // Dry concrete has no roll dust or wet spray.

        // Immediate next frame continues brief spin-up trail without re-triggering burst.
        WheelGroundFxModel.WheelGroundFxStep spinup = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 41.0f, sinkRateMs: 0.0f, aglMeters: 1.5f, surface: GroundSurfaceKind.PavedConcrete));
        Assert.False(spinup.Touchdown.Triggered);
        Assert.True(spinup.Touchdown.SpinupActive);
        Assert.True(spinup.Touchdown.SpinupRatePerMainWheel > 0.0f);
    }

    [Fact]
    public void TouchdownBelowMinSpeedOrStartingOnGround_NeverTriggersSmokeBurst()
    {
        // Starting on ground at speed should never fire a false touchdown burst.
        var groundedState = new WheelGroundFxModel.WheelGroundFxState();
        WheelGroundFxModel.WheelGroundFxStep initial = WheelGroundFxModel.Step(
            ref groundedState,
            MakeInput(onGround: true, groundSpeedMs: 35.0f, surface: GroundSurfaceKind.PavedConcrete));
        Assert.False(initial.Touchdown.Triggered);
        Assert.False(initial.AnyEmission);

        // Slow touchdown (< 18 m/s) stays silent.
        var slowState = new WheelGroundFxModel.WheelGroundFxState();
        WheelGroundFxModel.Step(ref slowState, MakeInput(onGround: false, groundSpeedMs: 16.0f, aglMeters: 5.0f));
        WheelGroundFxModel.WheelGroundFxStep slowTouch = WheelGroundFxModel.Step(
            ref slowState, MakeInput(onGround: true, groundSpeedMs: 16.5f, sinkRateMs: 1.5f, aglMeters: 1.5f));
        Assert.False(slowTouch.Touchdown.Triggered);

        // Brief 0.25 s suspension hop during takeoff roll must NOT fire spurious white tire smoke.
        var hopState = new WheelGroundFxModel.WheelGroundFxState();
        WheelGroundFxModel.Step(ref hopState, MakeInput(onGround: true, groundSpeedMs: 36.0f, surface: GroundSurfaceKind.UnpavedPsp));
        for (int i = 0; i < 15; i++)
        {
            WheelGroundFxModel.Step(ref hopState, MakeInput(onGround: false, groundSpeedMs: 38.0f, aglMeters: 1.8f, dt: 1.0f / 60.0f));
        }
        WheelGroundFxModel.WheelGroundFxStep hopResume = WheelGroundFxModel.Step(
            ref hopState, MakeInput(onGround: true, groundSpeedMs: 39.0f, sinkRateMs: 0.2f, aglMeters: 1.5f, surface: GroundSurfaceKind.UnpavedPsp));
        Assert.False(hopResume.Touchdown.Triggered);
    }

    [Theory]
    [InlineData(0.25f, 0.0f)]
    [InlineData(0.0f, 0.25f)]
    [InlineData(0.70f, 0.40f)]
    public void WetRainOrSnowstorm_SuppressesDryTouchdownTireSmoke(float rain, float snow)
    {
        var state = new WheelGroundFxModel.WheelGroundFxState();
        WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: false, groundSpeedMs: 45.0f, aglMeters: 6.0f, rain: rain, snow: snow));

        WheelGroundFxModel.WheelGroundFxStep touch = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 45.0f, sinkRateMs: 2.0f, aglMeters: 1.5f, rain: rain, snow: snow));

        Assert.False(touch.Touchdown.Triggered);
        Assert.False(touch.Touchdown.SpinupActive);
    }

    [Fact]
    public void WetRunwayRollInRain_StreamsMonotonicTwinSprayAndTailWake()
    {
        var state = new WheelGroundFxModel.WheelGroundFxState();

        // Below 10 m/s in rain -> no spray plume yet.
        WheelGroundFxModel.WheelGroundFxStep slow = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 8.5f, rain: 0.65f, surface: GroundSurfaceKind.PavedConcrete));
        Assert.False(slow.Roll.Active);

        // Active roll at 22 m/s vs 52 m/s in rain -> monotonic spray increase.
        WheelGroundFxModel.WheelGroundFxStep mid = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 22.0f, rain: 0.65f, surface: GroundSurfaceKind.PavedConcrete));
        WheelGroundFxModel.WheelGroundFxStep fast = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 52.0f, rain: 0.65f, surface: GroundSurfaceKind.PavedConcrete));

        Assert.True(mid.Roll.Active);
        Assert.True(fast.Roll.Active);
        Assert.Equal(WheelPuffKind.WetSpray, mid.Roll.Kind);
        Assert.Equal(WheelPuffKind.WetSpray, fast.Roll.Kind);
        Assert.True(mid.Roll.MainWheelRatePerSec > 0.0f);
        Assert.True(mid.Roll.TailWheelRatePerSec > 0.0f);
        Assert.True(mid.Roll.TailWheelRatePerSec < mid.Roll.MainWheelRatePerSec);
        Assert.True(fast.Roll.MainWheelRatePerSec > mid.Roll.MainWheelRatePerSec);
        Assert.True(fast.Roll.UpSpeedMetersPerSec > mid.Roll.UpSpeedMetersPerSec);
        Assert.True(fast.Roll.KindWeightWetSpray > mid.Roll.KindWeightWetSpray);
        Assert.Equal(0.0f, fast.Roll.KindWeightEarthDust);

        // Dry weather at same speed on concrete -> strictly zero.
        WheelGroundFxModel.WheelGroundFxStep dry = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 52.0f, rain: 0.02f, surface: GroundSurfaceKind.PavedConcrete));
        Assert.False(dry.Roll.Active);
    }

    [Fact]
    public void DryUnpavedPspGrassAndDesert_EmitWarmDustWhilePavedAndParkedStayZero()
    {
        var state = new WheelGroundFxModel.WheelGroundFxState();

        // Parked idle on dry Normandy PSP -> strictly zero.
        WheelGroundFxModel.WheelGroundFxStep parked = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 0.0f, throttle: 0.0f, rpmNorm: 0.0f, surface: GroundSurfaceKind.UnpavedPsp));
        Assert.False(parked.AnyEmission);

        // Slow taxi with low throttle (< 6 m/s && throttle < 0.35) -> strictly zero.
        WheelGroundFxModel.WheelGroundFxStep idleCreep = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 4.5f, throttle: 0.25f, rpmNorm: 0.20f, surface: GroundSurfaceKind.UnpavedPsp));
        Assert.False(idleCreep.AnyEmission);

        // High-throttle run-up / takeoff roll on dry Normandy PSP -> warm earth dust.
        WheelGroundFxModel.WheelGroundFxStep pspRoll = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 28.0f, throttle: 0.95f, rpmNorm: 0.92f, surface: GroundSurfaceKind.UnpavedPsp));
        Assert.True(pspRoll.Roll.Active);
        Assert.Equal(WheelPuffKind.EarthDust, pspRoll.Roll.Kind);
        Assert.True(pspRoll.Roll.MainWheelRatePerSec > 0.0f);
        Assert.True(pspRoll.Roll.PropwashRatePerSec > 0.0f);
        Assert.InRange(pspRoll.Roll.WarmthTint, 0.35f, 0.65f);

        // Desert ALG sand strip -> warmer & richer dust than grass strip.
        WheelGroundFxModel.WheelGroundFxStep grassRoll = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 28.0f, throttle: 0.95f, rpmNorm: 0.92f, surface: GroundSurfaceKind.UnpavedGrass));
        WheelGroundFxModel.WheelGroundFxStep desertRoll = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 28.0f, throttle: 0.95f, rpmNorm: 0.92f, surface: GroundSurfaceKind.DesertSand));
        Assert.True(desertRoll.Roll.WarmthTint > pspRoll.Roll.WarmthTint);
        Assert.True(pspRoll.Roll.WarmthTint > grassRoll.Roll.WarmthTint);
        Assert.True(desertRoll.Roll.Intensity >= grassRoll.Roll.Intensity);

        // Same takeoff roll on dry paved concrete or tarmac -> strictly zero dust.
        WheelGroundFxModel.WheelGroundFxStep concreteRoll = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 28.0f, throttle: 0.95f, rpmNorm: 0.92f, surface: GroundSurfaceKind.PavedConcrete));
        WheelGroundFxModel.WheelGroundFxStep tarmacRoll = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 28.0f, throttle: 0.95f, rpmNorm: 0.92f, surface: GroundSurfaceKind.PavedTarmac));
        Assert.False(concreteRoll.Roll.Active);
        Assert.False(tarmacRoll.Roll.Active);

        // Wet rain on unpaved PSP switches cleanly to WetSpray (zero dry dust).
        WheelGroundFxModel.WheelGroundFxStep wetPsp = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 28.0f, throttle: 0.95f, rain: 0.55f, surface: GroundSurfaceKind.UnpavedPsp));
        Assert.True(wetPsp.Roll.Active);
        Assert.Equal(WheelPuffKind.WetSpray, wetPsp.Roll.Kind);
        Assert.Equal(0.0f, wetPsp.Roll.KindWeightEarthDust);
    }

    [Fact]
    public void AirborneGearUpHighAglAndGalleryMode_ReturnStrictlyZero()
    {
        var state = new WheelGroundFxModel.WheelGroundFxState();

        WheelGroundFxModel.WheelGroundFxStep gallery = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 45.0f, throttle: 1.0f, rain: 0.8f,
                surface: GroundSurfaceKind.DesertSand, galleryMode: true));
        Assert.False(gallery.AnyEmission);

        WheelGroundFxModel.WheelGroundFxStep airborne = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: false, groundSpeedMs: 95.0f, aglMeters: 250.0f, throttle: 1.0f,
                rain: 0.8f, surface: GroundSurfaceKind.UnpavedPsp));
        Assert.False(airborne.AnyEmission);

        WheelGroundFxModel.WheelGroundFxStep gearUp = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 50.0f, aglMeters: 1.5f, gearPosition: 0.2f,
                throttle: 1.0f, surface: GroundSurfaceKind.UnpavedPsp));
        Assert.False(gearUp.AnyEmission);

        WheelGroundFxModel.WheelGroundFxStep highAgl = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 50.0f, aglMeters: 12.0f, gearPosition: 1.0f,
                throttle: 1.0f, surface: GroundSurfaceKind.UnpavedPsp));
        Assert.False(highAgl.AnyEmission);

        // Heavy bomber resting on tall landing gear (e.g. B-17G CG at 3.75 m AGL) IS allowed.
        WheelGroundFxModel.WheelGroundFxStep bomberOnGround = WheelGroundFxModel.Step(
            ref state,
            MakeInput(onGround: true, groundSpeedMs: 32.0f, aglMeters: 3.8f, gearPosition: 1.0f,
                throttle: 0.90f, surface: GroundSurfaceKind.UnpavedPsp,
                airframeScale: WheelGroundFxModel.ComputeAirframeScale(31.6f)));
        Assert.True(bomberOnGround.Roll.Active);
    }

    [Fact]
    public void SurfaceClassificationAndAirframeScale_CoverAllProfilesAndFleetClasses()
    {
        Assert.Equal(GroundSurfaceKind.PavedConcrete,
            WheelGroundFxModel.ClassifySurface("raf-bomber-class-a", AirfieldSurfaceType.Concrete, true));
        Assert.Equal(GroundSurfaceKind.PavedTarmac,
            WheelGroundFxModel.ClassifySurface("luftwaffe-fliegerhorst", AirfieldSurfaceType.Tarmac, true));
        Assert.Equal(GroundSurfaceKind.UnpavedPsp,
            WheelGroundFxModel.ClassifySurface("normandy-alg", AirfieldSurfaceType.SommerfeldTrack, true));
        Assert.Equal(GroundSurfaceKind.UnpavedGrass,
            WheelGroundFxModel.ClassifySurface("luftwaffe-feldflugplatz", AirfieldSurfaceType.Grass, true));
        Assert.Equal(GroundSurfaceKind.DesertSand,
            WheelGroundFxModel.ClassifySurface("desert-alg", AirfieldSurfaceType.SommerfeldTrack, true));
        Assert.Equal(GroundSurfaceKind.DesertSand,
            WheelGroundFxModel.ClassifySurface("custom", AirfieldSurfaceType.DesertSand, true));
        Assert.Equal(GroundSurfaceKind.UnpavedPsp,
            WheelGroundFxModel.ClassifySurface("regia-aeronautica-med", AirfieldSurfaceType.CrushedLimestone, true));
        Assert.Equal(GroundSurfaceKind.UnpavedGrass,
            WheelGroundFxModel.ClassifySurface("vvs-forward-steppe", AirfieldSurfaceType.CompactedEarth, true));
        Assert.Equal(GroundSurfaceKind.UnpavedGrass,
            WheelGroundFxModel.ClassifySurface("winter-snow-strip", AirfieldSurfaceType.WinterSnow, true));
        Assert.Equal(GroundSurfaceKind.UnpavedGrass,
            WheelGroundFxModel.ClassifySurface(null, AirfieldSurfaceType.Concrete, onAirfield: false));

        float spitfire = WheelGroundFxModel.ComputeAirframeScale(11.2f);
        float mosquito = WheelGroundFxModel.ComputeAirframeScale(16.5f);
        float b17 = WheelGroundFxModel.ComputeAirframeScale(31.6f);
        Assert.InRange(spitfire, 0.95f, 1.05f);
        Assert.True(mosquito > spitfire);
        Assert.True(b17 > mosquito);
        Assert.InRange(b17, 1.50f, 1.85f);
    }

    [Fact]
    public void Sanitization_HandlesNaNInfinityAndNegativeInputsWithoutNaNOutputs()
    {
        var state = new WheelGroundFxModel.WheelGroundFxState();
        var bad = new WheelGroundFxModel.WheelGroundFxInput(
            OnGround: true,
            GroundSpeedMs: float.NaN,
            SinkRateMs: float.PositiveInfinity,
            AltitudeAglMeters: float.NegativeInfinity,
            GearPosition: float.NaN,
            Throttle: -5.0f,
            PropellerRpmNorm: float.PositiveInfinity,
            RainIntensity: float.NaN,
            SnowIntensity: float.NegativeInfinity,
            Surface: GroundSurfaceKind.UnpavedPsp,
            AirframeScale: float.NaN,
            IsJet: false,
            GalleryMode: false,
            DeltaSeconds: float.NaN);

        WheelGroundFxModel.WheelGroundFxStep step = WheelGroundFxModel.Step(ref state, in bad);
        Assert.False(step.AnyEmission);
        Assert.True(float.IsFinite(step.Touchdown.LifetimeSeconds));
        Assert.True(float.IsFinite(step.Roll.MainWheelRatePerSec));
        Assert.True(float.IsFinite(WheelGroundFxModel.ComputeAirframeScale(float.NaN)));
        Assert.True(float.IsFinite(WheelGroundFxModel.ComputeAirframeScale(-10.0f)));
    }

    [Fact]
    public void Determinism_IdenticalSequencesProduceBitIdenticalSteps()
    {
        var stateA = new WheelGroundFxModel.WheelGroundFxState();
        var stateB = new WheelGroundFxModel.WheelGroundFxState();

        for (int i = 0; i < 60; i++)
        {
            bool onGround = i >= 15;
            var input = MakeInput(
                onGround: onGround,
                groundSpeedMs: onGround ? 44.0f - (i - 15) * 0.4f : 46.0f,
                sinkRateMs: onGround ? 0.0f : 2.1f,
                aglMeters: onGround ? 1.5f : 5.0f,
                throttle: onGround ? 0.45f : 0.30f,
                rpmNorm: 0.50f,
                surface: GroundSurfaceKind.UnpavedPsp);

            WheelGroundFxModel.WheelGroundFxStep a = WheelGroundFxModel.Step(ref stateA, in input);
            WheelGroundFxModel.WheelGroundFxStep b = WheelGroundFxModel.Step(ref stateB, in input);
            Assert.Equal(a, b);
        }
    }

    [Fact]
    public void AllocationProbe_ThousandUpdatesAllocateZeroBytes()
    {
        var state = new WheelGroundFxModel.WheelGroundFxState();
        var warmInput = MakeInput(
            onGround: true, groundSpeedMs: 36.0f, throttle: 0.9f, rpmNorm: 0.9f,
            rain: 0.4f, surface: GroundSurfaceKind.UnpavedPsp);

        // Warm JIT before measuring.
        for (int i = 0; i < 32; i++)
        {
            _ = WheelGroundFxModel.Step(ref state, in warmInput);
        }

        int activeSteps = 0;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            var localState = new WheelGroundFxModel.WheelGroundFxState();
            int count = 0;
            for (int i = 0; i < 1_000; i++)
            {
                bool onGround = (i % 250) >= 40;
                bool rainy = (i % 500) >= 250;
                var inp = new WheelGroundFxModel.WheelGroundFxInput(
                    OnGround: onGround,
                    GroundSpeedMs: onGround ? 38.0f : 45.0f,
                    SinkRateMs: onGround ? 1.8f : 2.0f,
                    AltitudeAglMeters: onGround ? 1.5f : 12.0f,
                    GearPosition: 1.0f,
                    Throttle: 0.85f,
                    PropellerRpmNorm: 0.85f,
                    RainIntensity: rainy ? 0.65f : 0.0f,
                    SnowIntensity: 0.0f,
                    Surface: GroundSurfaceKind.UnpavedPsp,
                    AirframeScale: 1.0f,
                    IsJet: false,
                    GalleryMode: false,
                    DeltaSeconds: 1.0f / 60.0f);
                WheelGroundFxModel.WheelGroundFxStep res = WheelGroundFxModel.Step(ref localState, in inp);
                if (res.AnyEmission)
                {
                    count++;
                }
            }
            activeSteps = count;
        });

        Assert.Equal(0L, allocated);
        Assert.True(activeSteps > 500);
    }
}
