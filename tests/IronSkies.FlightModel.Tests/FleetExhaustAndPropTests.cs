using System;
using System.IO;
using System.Text.Json;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public class FleetExhaustAndPropTests
{
    private const float TwoPi = MathF.PI * 2.0f;

    [Fact]
    public void All26AircraftHaveFiniteProfilesMatchingEngineAndBladeCounts()
    {
        Assert.Equal(60, FleetExhaustAndPropModel.All26Aircraft.Length);

        int propBlurEnabledCount = 0;
        int exhaustEnabledCount = 0;

        Span<FleetExhaustAndPropModel.ExhaustEmitter> emitters =
            stackalloc FleetExhaustAndPropModel.ExhaustEmitter[FleetExhaustAndPropModel.MaxEmittersPerAircraft];

        foreach (string id in FleetExhaustAndPropModel.All26Aircraft)
        {
            var prop = FleetExhaustAndPropModel.ResolvePropBlurProfile(id);
            var exhaust = FleetExhaustAndPropModel.ResolveExhaustProfile(id);

            bool isJet = FleetExhaustAndPropModel.IsDirectThrustAircraft(id);
            Assert.Equal(!isJet, prop.Enabled);
            Assert.Equal(!isJet, FleetExhaustAndPropModel.UsesShowcasePropBlur(id));
            Assert.True(exhaust.Enabled);
            Assert.True(FleetExhaustAndPropModel.UsesShowcaseExhaust(id));
            Assert.Equal(isJet, exhaust.IsJet);

            if (prop.Enabled)
            {
                propBlurEnabledCount++;
                Assert.InRange(prop.ExpectedEngineCount, 1, 4);
                Assert.InRange(prop.BladeCount, 2, 5);
                Assert.True(float.IsFinite(prop.NominalRadiusM) && prop.NominalRadiusM >= 1.0f && prop.NominalRadiusM < 2.5f);
                Assert.True(float.IsFinite(prop.InnerRadiusFrac) && prop.InnerRadiusFrac >= 0.08f && prop.InnerRadiusFrac <= 0.25f);
                Assert.True(float.IsFinite(prop.BladeZOffsetM));
                Assert.True(float.IsFinite(prop.PropReductionRatio) && prop.PropReductionRatio > 0.2f);
                Assert.True(float.IsFinite(prop.MaxEngineRpm) && prop.MaxEngineRpm >= 1000.0f);
                Assert.InRange(prop.TipBandStrength, 0.0f, 1.0f);
                Assert.Equal(prop.NominalRadiusM, FleetExhaustAndPropModel.ResolveDiscRadius(id, 0.0f));
            }
            else
            {
                Assert.Equal(0, prop.BladeCount);
                Assert.Equal(0.0f, prop.NominalRadiusM);
                Assert.Equal(0.0f, FleetExhaustAndPropModel.ResolveDiscRadius(id, 1.5f));
            }

            if (exhaust.Enabled)
            {
                exhaustEnabledCount++;
            }

            Assert.Equal(prop.ExpectedEngineCount, exhaust.ExpectedEngineCount);

            // Cross-check engine count & blade count against real aircraft.json asset data.
            string jsonPath = Path.Combine(AppContext.BaseDirectory, "aircraft", id, "aircraft.json");
            Assert.True(File.Exists(jsonPath), $"Missing aircraft.json for {id}");
            using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(jsonPath));
            JsonElement root = doc.RootElement;
            int jsonEngines = root.TryGetProperty("engines", out JsonElement enginesEl)
                && enginesEl.ValueKind == JsonValueKind.Array && enginesEl.GetArrayLength() > 0
                ? enginesEl.GetArrayLength()
                : 1;
            Assert.Equal(jsonEngines, prop.ExpectedEngineCount);
            Assert.Equal(jsonEngines, exhaust.ExpectedEngineCount);

            if (!isJet && root.TryGetProperty("engineSound", out JsonElement esEl))
            {
                JsonElement esObj = esEl.ValueKind == JsonValueKind.Array ? esEl[0] : esEl;
                if (esObj.TryGetProperty("blades", out JsonElement bladesEl))
                {
                    Assert.Equal(bladesEl.GetInt32(), prop.BladeCount);
                }
            }

            int emitterCount = FleetExhaustAndPropModel.GenerateExhaustEmitters(id, ReadOnlySpan<FleetExhaustAndPropModel.Vec3F>.Empty, emitters);
            Assert.True(emitterCount >= exhaust.ExpectedEngineCount, $"{id} must produce at least 1 emitter per engine");
            Assert.True(emitterCount <= FleetExhaustAndPropModel.MaxEmittersPerAircraft);

            for (int i = 0; i < emitterCount; i++)
            {
                var e = emitters[i];
                Assert.True(float.IsFinite(e.Position.X) && float.IsFinite(e.Position.Y) && float.IsFinite(e.Position.Z));
                Assert.True(float.IsFinite(e.Direction.X) && float.IsFinite(e.Direction.Y) && float.IsFinite(e.Direction.Z));
                float dirLen = MathF.Sqrt(e.Direction.X * e.Direction.X + e.Direction.Y * e.Direction.Y + e.Direction.Z * e.Direction.Z);
                Assert.InRange(dirLen, 0.99f, 1.01f);
                Assert.True(e.Direction.Z > 0.8f, $"{id} exhaust must stream aft (+Z)");
                Assert.True(e.PlumeLengthM > 0.3f && e.PlumeLengthM < 3.5f);
                Assert.True(e.StartHalfWidthM > 0.01f && e.EndHalfWidthM > e.StartHalfWidthM);
                Assert.InRange(e.EngineIndex, 0, exhaust.ExpectedEngineCount - 1);
            }
        }

        Assert.Equal(56, propBlurEnabledCount);
        Assert.Equal(60, exhaustEnabledCount);
    }

    [Fact]
    public void SpitfireMk9PropBlurAndExhaustAreBitIdenticalToOriginalShowcase()
    {
        var prop = FleetExhaustAndPropModel.ResolvePropBlurProfile("spitfire-mk9");
        Assert.True(prop.Enabled);
        Assert.Equal(1, prop.ExpectedEngineCount);
        Assert.Equal(4, prop.BladeCount);
        Assert.Equal(1.642f, prop.NominalRadiusM);
        Assert.Equal(0.122f, prop.InnerRadiusFrac);
        Assert.Equal(0.0f, prop.BladeZOffsetM);
        Assert.Equal(0.477f, prop.PropReductionRatio);
        Assert.Equal(FleetExhaustAndPropModel.SpitfireBladeColor, prop.BladeColor);
        Assert.Equal(FleetExhaustAndPropModel.SpitfireTipColor, prop.TipColor);
        Assert.Equal(1.0f, prop.TipBandStrength);
        Assert.Equal(1.642f, FleetExhaustAndPropModel.ResolveDiscRadius("spitfire-mk9", 1.75f));
        Assert.Equal(0.0f, FleetExhaustAndPropModel.GetInitialPhaseRad("spitfire-mk9", 0));

        // Verify StepPropBlur exact legacy arithmetic over 60 frames.
        float legacyPhase = 0.0f;
        float modelPhase = 0.0f;
        for (int step = 0; step < 60; step++)
        {
            double rpm = 250.0 + step * 48.0;
            double dt = 1.0 / 60.0;
            bool expectedSpinning = rpm > 320.0;
            bool expectedBlades = rpm <= 550.0;
            float expectedRpmNorm = expectedSpinning ? System.Math.Clamp((float)((rpm - 320.0) / 2380.0), 0.0f, 1.0f) : 0.0f;
            if (expectedSpinning)
            {
                legacyPhase = (legacyPhase + (float)(rpm / 60.0) * 0.477f * 0.65f * (float)dt) % TwoPi;
            }

            var actual = FleetExhaustAndPropModel.StepPropBlur("spitfire-mk9", in prop, 0, rpm, dt, modelPhase);
            Assert.Equal(expectedSpinning, actual.DiscVisible);
            Assert.Equal(expectedBlades, actual.BladesVisible);
            Assert.Equal(expectedRpmNorm, actual.RpmNorm);
            Assert.Equal(legacyPhase, actual.SpinPhaseRad);
            modelPhase = actual.SpinPhaseRad;
        }

        // Verify exact 12 Merlin 66 ejector stub positions & dimensions.
        Span<FleetExhaustAndPropModel.ExhaustEmitter> emitters = stackalloc FleetExhaustAndPropModel.ExhaustEmitter[16];
        int count = FleetExhaustAndPropModel.GenerateExhaustEmitters("spitfire-mk9", ReadOnlySpan<FleetExhaustAndPropModel.Vec3F>.Empty, emitters);
        Assert.Equal(12, count);
        for (int sideIdx = 0; sideIdx < 2; sideIdx++)
        {
            float side = sideIdx == 0 ? -1.0f : 1.0f;
            for (int i = 0; i < 6; i++)
            {
                var (absX, y, z) = FleetExhaustAndPropModel.SpitfireExhaustStubs[i];
                var e = emitters[sideIdx * 6 + i];
                Assert.Equal(side * (absX + 0.015f), e.Position.X);
                Assert.Equal(y, e.Position.Y);
                Assert.Equal(z + 0.025f, e.Position.Z);
                Assert.Equal(0.52f, e.PlumeLengthM);
                Assert.Equal(0.030f, e.StartHalfWidthM);
                Assert.Equal(0.085f, e.EndHalfWidthM);
                Assert.Equal(side, e.SideSign);
                Assert.Equal(0, e.EngineIndex);
            }
        }

        // Verify exact StepExhaust legacy arithmetic (power, dusk factor, 3.5 s start smoke).
        var exProf = FleetExhaustAndPropModel.ResolveExhaustProfile("spitfire-mk9");
        Assert.Equal(FleetExhaustAndPropModel.SpitfireFlameCore, exProf.FlameCoreColor);
        Assert.Equal(FleetExhaustAndPropModel.SpitfireFlameTip, exProf.FlameTipColor);
        Assert.Equal(1.0f, exProf.FlameIntensity);
        Assert.Equal(1.0f, exProf.ShimmerIntensity);
        Assert.Equal(3.5f, exProf.StartupSmokeDurationSec);

        FleetExhaustAndPropModel.ExhaustRuntimeState state = default;
        state.Reset();
        var off = FleetExhaustAndPropModel.StepExhaust("spitfire-mk9", in exProf, ref state, 0, 0, 0, 0, 1, 1.0, 0.5f, 0.016);
        Assert.False(off.AnyPlumeVisible);
        Assert.False(off.AnySmokeVisible);

        // Catch on ground -> triggers 3.5 s start smoke.
        var caught = FleetExhaustAndPropModel.StepExhaust("spitfire-mk9", in exProf, ref state, 1200, 1200, 1200, 1200, 1, 1.0, 0.15f, 0.05);
        Assert.True(caught.AnyPlumeVisible);
        Assert.Equal(System.Math.Clamp((float)((1200.0 - 450.0) / 2550.0), 0.0f, 1.0f), caught.PrimaryPowerNorm);
        Assert.Equal(System.Math.Clamp((0.25f - 0.15f) / 0.20f, 0.0f, 1.0f), caught.DuskFactor);
        Assert.True(caught.AnySmokeVisible);
        Assert.Equal(0.05f / 3.5f, caught.PrimarySmokeAge, precision: 6);
    }

    [Fact]
    public void TurbojetsHaveZeroPropBlurAndCleanAxialTailpipePlumes()
    {
        Span<FleetExhaustAndPropModel.ExhaustEmitter> emitters = stackalloc FleetExhaustAndPropModel.ExhaustEmitter[16];
        foreach (string jetId in new[] { "me262-a1a", "ar234-b2" })
        {
            var prop = FleetExhaustAndPropModel.ResolvePropBlurProfile(jetId);
            Assert.False(prop.Enabled);
            Assert.Equal(0, prop.BladeCount);
            Assert.Equal(0.0f, prop.NominalRadiusM);

            var propUpdate = FleetExhaustAndPropModel.StepPropBlur(jetId, in prop, 0, 8500.0, 0.016, 0.0f);
            Assert.False(propUpdate.DiscVisible);
            Assert.True(propUpdate.BladesVisible);

            var exProf = FleetExhaustAndPropModel.ResolveExhaustProfile(jetId);
            Assert.True(exProf.Enabled);
            Assert.True(exProf.IsJet);
            Assert.Equal(FleetExhaustAndPropModel.ExhaustTopology.AxialTurbojet, exProf.Topology);

            int count = FleetExhaustAndPropModel.GenerateExhaustEmitters(jetId, ReadOnlySpan<FleetExhaustAndPropModel.Vec3F>.Empty, emitters);
            Assert.Equal(2, count); // Exactly 1 axial tailpipe nozzle per Jumo 004 nacelle — zero side stacks!
            Assert.Equal(0, emitters[0].EngineIndex);
            Assert.Equal(1, emitters[1].EngineIndex);
            Assert.True(emitters[0].Position.X < -1.5f);
            Assert.True(emitters[1].Position.X > 1.5f);
            Assert.Equal(emitters[0].Position.X, -emitters[1].Position.X, precision: 3);
            Assert.Equal(0.0f, emitters[0].SideSign);
            Assert.Equal(0.0f, emitters[1].SideSign);
            Assert.Equal(0.0f, emitters[0].Direction.X);
            Assert.Equal(1.0f, emitters[0].Direction.Z);
            Assert.True(emitters[0].Position.Z > 1.5f, $"{jetId} jet plume must start at rear tailpipe (Z={emitters[0].Position.Z})");
            Assert.True(emitters[0].PlumeLengthM > 2.0f);
        }
    }

    [Fact]
    public void ExhaustTopologyAndMultiEngineAlignmentMatchRealAirframes()
    {
        Span<FleetExhaustAndPropModel.ExhaustEmitter> emitters =
            stackalloc FleetExhaustAndPropModel.ExhaustEmitter[FleetExhaustAndPropModel.MaxEmittersPerAircraft];

        // P-51D: 12 Packard Merlin ejector stubs (6 port, 6 starboard hugging cowl banks).
        int p51Count = FleetExhaustAndPropModel.GenerateExhaustEmitters("p51d-25", ReadOnlySpan<FleetExhaustAndPropModel.Vec3F>.Empty, emitters);
        Assert.Equal(12, p51Count);
        Assert.Equal(FleetExhaustAndPropModel.ExhaustTopology.InlineEjectorBanks,
            FleetExhaustAndPropModel.ResolveExhaustProfile("p51d-25").Topology);

        // P-47D: 6 R-2800 lower-side radial stubs (3 port, 3 starboard).
        int p47Count = FleetExhaustAndPropModel.GenerateExhaustEmitters("p47d-25", ReadOnlySpan<FleetExhaustAndPropModel.Vec3F>.Empty, emitters);
        Assert.Equal(6, p47Count);
        Assert.Equal(FleetExhaustAndPropModel.ExhaustTopology.RadialSideStubs,
            FleetExhaustAndPropModel.ResolveExhaustProfile("p47d-25").Topology);

        // B-17G: 4 Wright Cyclone ventral turbosupercharger outlets (one per engine, symmetric left/right).
        int b17Count = FleetExhaustAndPropModel.GenerateExhaustEmitters("b17g", ReadOnlySpan<FleetExhaustAndPropModel.Vec3F>.Empty, emitters);
        Assert.Equal(4, b17Count);
        Assert.Equal(FleetExhaustAndPropModel.ExhaustTopology.RadialTurboWastegate,
            FleetExhaustAndPropModel.ResolveExhaustProfile("b17g").Topology);
        Assert.Equal(emitters[0].Position.X, -emitters[1].Position.X, precision: 3);
        Assert.Equal(emitters[2].Position.X, -emitters[3].Position.X, precision: 3);

        // Ju 52/3m: 3 radial engines x 2 collector pipes = 6 emitters (engine indices 0, 1, 2).
        int ju52Count = FleetExhaustAndPropModel.GenerateExhaustEmitters("ju52-3m", ReadOnlySpan<FleetExhaustAndPropModel.Vec3F>.Empty, emitters);
        Assert.Equal(6, ju52Count);
        Assert.Equal(0, emitters[0].EngineIndex);
        Assert.Equal(1, emitters[2].EngineIndex);
        Assert.Equal(2, emitters[4].EngineIndex);

        // Lancaster: 4 Merlin engines x 8 flame-damped ports = 32 emitters across engines 0..3.
        int lancCount = FleetExhaustAndPropModel.GenerateExhaustEmitters("lancaster-b1", ReadOnlySpan<FleetExhaustAndPropModel.Vec3F>.Empty, emitters);
        Assert.Equal(32, lancCount);
        Assert.Equal(3, emitters[lancCount - 1].EngineIndex);
    }

    [Fact]
    public void MultiEnginePropStaggerTipColorsAndCounterRotationAreCalibrated()
    {
        // Multi-engine props stagger initial spin phases so engines don't pulse in lockstep.
        float p0 = FleetExhaustAndPropModel.GetInitialPhaseRad("b17g", 0);
        float p1 = FleetExhaustAndPropModel.GetInitialPhaseRad("b17g", 1);
        float p2 = FleetExhaustAndPropModel.GetInitialPhaseRad("b17g", 2);
        float p3 = FleetExhaustAndPropModel.GetInitialPhaseRad("b17g", 3);
        Assert.Equal(0.0f, p0);
        Assert.NotEqual(p0, p1);
        Assert.NotEqual(p1, p2);
        Assert.NotEqual(p2, p3);

        // P-38J counter-rotates its port engine and aligns disc to +0.15 m blade plane.
        var p38 = FleetExhaustAndPropModel.ResolvePropBlurProfile("p38j");
        Assert.True(p38.CounterRotatingPortEngine);
        Assert.Equal(0.150f, p38.BladeZOffsetM);
        var leftSpin = FleetExhaustAndPropModel.StepPropBlur("p38j", in p38, 0, 2400.0, 0.02, 1.0f);
        var rightSpin = FleetExhaustAndPropModel.StepPropBlur("p38j", in p38, 1, 2400.0, 0.02, 1.0f);
        Assert.True(leftSpin.SpinPhaseRad < 1.0f, "Port P-38 prop must counter-rotate");
        Assert.True(rightSpin.SpinPhaseRad > 1.0f, "Starboard P-38 prop must rotate clockwise");

        // Allied yellow tips vs Luftwaffe RLM 70 dark-green/black props.
        var p47 = FleetExhaustAndPropModel.ResolvePropBlurProfile("p47d-25");
        var bf109 = FleetExhaustAndPropModel.ResolvePropBlurProfile("bf109-g6");
        Assert.Equal(1.0f, p47.TipBandStrength);
        Assert.True(p47.TipColor.R > 0.4f && p47.TipColor.G > 0.3f);
        Assert.True(bf109.TipBandStrength < 0.25f);
        Assert.True(bf109.BladeColor.G > bf109.BladeColor.R);
    }

    [Fact]
    public void ExhaustModulatesWithThrottleDuskAndPerEngineStartCough()
    {
        var b17Ex = FleetExhaustAndPropModel.ResolveExhaustProfile("b17g");
        FleetExhaustAndPropModel.ExhaustRuntimeState state = default;
        state.Reset();

        // Engine 0 starts on ground while engines 1-3 remain off.
        var start0 = FleetExhaustAndPropModel.StepExhaust(
            "b17g", in b17Ex, ref state,
            rpm0: 900, rpm1: 0, rpm2: 0, rpm3: 0,
            engineCount: 4, gearPosition: 1.0, sunElevationSin: 0.6f, deltaSec: 0.1);
        Assert.True(start0.AnyPlumeVisible);
        Assert.True(start0.Power0 > 0.0f);
        Assert.Equal(0.0f, start0.Power1);
        Assert.Equal(0.0f, start0.Power2);
        Assert.Equal(0.0f, start0.Power3);
        Assert.Equal(0.0f, start0.DuskFactor);
        Assert.True(start0.AnySmokeVisible);
        Assert.True(start0.SmokeAge0 < 1.0f);
        Assert.Equal(1.0f, start0.SmokeAge1);

        // Advance past startup smoke duration (3.8 s) and ramp to high throttle at dusk.
        for (int i = 0; i < 40; i++)
        {
            _ = FleetExhaustAndPropModel.StepExhaust(
                "b17g", in b17Ex, ref state,
                rpm0: 2450, rpm1: 2450, rpm2: 2450, rpm3: 2450,
                engineCount: 4, gearPosition: 0.0, sunElevationSin: 0.02f, deltaSec: 0.1);
        }
        var duskCruise = FleetExhaustAndPropModel.StepExhaust(
            "b17g", in b17Ex, ref state,
            rpm0: 2450, rpm1: 2450, rpm2: 0, rpm3: 2450,
            engineCount: 4, gearPosition: 0.0, sunElevationSin: 0.02f, deltaSec: 0.016);
        Assert.False(duskCruise.AnySmokeVisible);
        Assert.Equal(1.0f, duskCruise.DuskFactor);
        Assert.True(duskCruise.Power0 > 0.95f);
        Assert.Equal(0.0f, duskCruise.Power2); // Feathered/dead engine #3 has 0 exhaust power!
        Assert.True(duskCruise.Power3 > 0.95f);
    }

    [Fact]
    public void SteadyStatePropBlurAndExhaustUpdateAllocatesZeroBytes()
    {
        var b17Prop = FleetExhaustAndPropModel.ResolvePropBlurProfile("b17g");
        var b17Ex = FleetExhaustAndPropModel.ResolveExhaustProfile("b17g");
        var me262Ex = FleetExhaustAndPropModel.ResolveExhaustProfile("me262-a1a");
        var spitProp = FleetExhaustAndPropModel.ResolvePropBlurProfile("spitfire-mk9");
        var spitEx = FleetExhaustAndPropModel.ResolveExhaustProfile("spitfire-mk9");

        FleetExhaustAndPropModel.ExhaustRuntimeState b17State = default;
        FleetExhaustAndPropModel.ExhaustRuntimeState jetState = default;
        FleetExhaustAndPropModel.ExhaustRuntimeState spitState = default;
        b17State.Reset();
        jetState.Reset();
        spitState.Reset();

        Span<FleetExhaustAndPropModel.ExhaustEmitter> emitters =
            stackalloc FleetExhaustAndPropModel.ExhaustEmitter[FleetExhaustAndPropModel.MaxEmittersPerAircraft];
        Span<FleetExhaustAndPropModel.Vec3F> hubs = stackalloc FleetExhaustAndPropModel.Vec3F[4];
        hubs[0] = new(-3.22f, -0.52f, -3.277f);
        hubs[1] = new(3.22f, -0.52f, -3.277f);
        hubs[2] = new(-6.72f, -0.44f, -2.777f);
        hubs[3] = new(6.72f, -0.44f, -2.777f);

        float phase = 0.0f;

        // JIT warmup
        _ = FleetExhaustAndPropModel.StepPropBlur("b17g", in b17Prop, 0, 2200.0, 0.016, phase);
        _ = FleetExhaustAndPropModel.StepPropBlur("spitfire-mk9", in spitProp, 0, 2650.0, 0.016, phase);
        _ = FleetExhaustAndPropModel.StepExhaust("b17g", in b17Ex, ref b17State, 2200, 2200, 2200, 2200, 4, 0.0, 0.1f, 0.016);
        _ = FleetExhaustAndPropModel.StepExhaust("me262-a1a", in me262Ex, ref jetState, 8400, 8400, 0, 0, 2, 0.0, 0.05f, 0.016);
        _ = FleetExhaustAndPropModel.StepExhaust("spitfire-mk9", in spitEx, ref spitState, 2650, 2650, 2650, 2650, 1, 0.0, 0.1f, 0.016);
        _ = FleetExhaustAndPropModel.GenerateExhaustEmitters("b17g", hubs, emitters);

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 300; i++)
        {
            for (int e = 0; e < 4; e++)
            {
                var u = FleetExhaustAndPropModel.StepPropBlur("b17g", in b17Prop, e, 2200.0, 0.016, phase);
                phase = u.SpinPhaseRad;
            }
            _ = FleetExhaustAndPropModel.StepPropBlur("spitfire-mk9", in spitProp, 0, 2650.0, 0.016, phase);
            _ = FleetExhaustAndPropModel.StepExhaust("b17g", in b17Ex, ref b17State, 2200, 2200, 2200, 2200, 4, 0.0, 0.1f, 0.016);
            _ = FleetExhaustAndPropModel.StepExhaust("me262-a1a", in me262Ex, ref jetState, 8400, 8400, 0, 0, 2, 0.0, 0.05f, 0.016);
            _ = FleetExhaustAndPropModel.StepExhaust("spitfire-mk9", in spitEx, ref spitState, 2650, 2650, 2650, 2650, 1, 0.0, 0.1f, 0.016);
            _ = FleetExhaustAndPropModel.GenerateExhaustEmitters("b17g", hubs, emitters);
        }
        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0L, after - before);
    }

    [Fact]
    public void DistantLodPropDiscVisibilitySpansLod0ThroughLod2AndClassifiesBladesAcrossFleet()
    {
        // PropDisc_* must never fade out at the 160 m LOD0 cutoff: it must span all the way to LOD2 end.
        Assert.Equal(0.0f, FleetExhaustAndPropModel.PropDiscVisibilityBeginM);
        Assert.Equal(FleetExhaustAndPropModel.Lod2VisibilityEndM, FleetExhaustAndPropModel.PropDiscVisibilityEndM);
        Assert.True(FleetExhaustAndPropModel.PropDiscVisibilityEndM > FleetExhaustAndPropModel.Lod1VisibilityEndM);
        Assert.True(FleetExhaustAndPropModel.Lod1VisibilityBeginM < FleetExhaustAndPropModel.Lod0VisibilityEndM);
        Assert.True(FleetExhaustAndPropModel.Lod2VisibilityBeginM < FleetExhaustAndPropModel.Lod1VisibilityEndM);

        foreach (string propName in FleetExhaustAndPropModel.PropellerContractNames)
        {
            Assert.Equal(
                FleetExhaustAndPropModel.Lod2VisibilityEndM,
                FleetExhaustAndPropModel.ResolveLod0MeshVisibilityEndM($"PropDisc_{propName}"));
            Assert.Equal(
                FleetExhaustAndPropModel.Lod0VisibilityEndM,
                FleetExhaustAndPropModel.ResolveLod0MeshVisibilityEndM(propName));
        }

        Assert.Equal(
            FleetExhaustAndPropModel.Lod0VisibilityEndM,
            FleetExhaustAndPropModel.ResolveLod0MeshVisibilityEndM("FuselageFront"));
        Assert.Equal(
            FleetExhaustAndPropModel.Lod0VisibilityEndM,
            FleetExhaustAndPropModel.ResolveLod0MeshVisibilityEndM("PropellerBlades"));

        // Blade-vs-hub separation across all 47 aircraft: 42 prop aircraft hide blade children separately,
        // spitfire-mk9 hides Propeller (blades-only parent), and 4 jets/rockets keep compressor/generator intact.
        int separateCount = 0;
        foreach (string id in FleetExhaustAndPropModel.All26Aircraft)
        {
            bool isDirect = FleetExhaustAndPropModel.IsDirectThrustAircraft(id);
            bool separate = FleetExhaustAndPropModel.ShouldHidePropellerBladesSeparateFromHub(id, isDirect);
            if (isDirect || id == "spitfire-mk9")
            {
                Assert.False(separate, $"{id} must not hide child blades separately");
            }
            else
            {
                Assert.True(separate, $"{id} must hide child blades separately while keeping hub/spinner visible");
                separateCount++;
            }
        }
        Assert.Equal(55, separateCount);

        // Verify representative blade vs spinner/hub names across fleet variants.
        Assert.True(FleetExhaustAndPropModel.IsPropellerBladeNodeName("PropellerBlades"));
        Assert.True(FleetExhaustAndPropModel.IsPropellerBladeNodeName("PropellerBladesCuffsL1"));
        Assert.True(FleetExhaustAndPropModel.IsPropellerBladeNodeName("PropellerBladesTipsR"));
        Assert.True(FleetExhaustAndPropModel.IsPropellerBladeNodeName("PropBlade0"));
        Assert.True(FleetExhaustAndPropModel.IsPropellerBladeNodeName("PropBladesCuffL0"));
        Assert.True(FleetExhaustAndPropModel.IsPropellerBladeNodeName("PropellerTipsL"));
        Assert.False(FleetExhaustAndPropModel.IsPropellerBladeNodeName("PropellerSpinnerL"));
        Assert.False(FleetExhaustAndPropModel.IsPropellerBladeNodeName("PropellerHubDomeL"));
        Assert.False(FleetExhaustAndPropModel.IsPropellerBladeNodeName("PropellerRoot"));
        Assert.False(FleetExhaustAndPropModel.IsPropellerBladeNodeName("CoolingFan"));
        Assert.False(FleetExhaustAndPropModel.IsPropellerBladeNodeName("PropCollar0"));
        Assert.False(FleetExhaustAndPropModel.IsPropellerBladeNodeName("SpinnerSpiralL"));
        Assert.False(FleetExhaustAndPropModel.IsPropellerBladeNodeName("CompressorL"));
    }
}
