using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class DamageAudioAndCockpitTests
{
    [Fact]
    public void Bf109OilPressure_UsesLiveSimOilPressurePsiAndDropsToZeroOnExhaustion()
    {
        // Nominal DB 605 oil pressure: 80 psi -> 80 * 0.070307 = 5.62456 kg/cm2.
        var nominal = FighterCockpitMotionModel.ComputeBf109Pressures(
            engineRpm: 2500.0, idleRpm: 600.0, maxRpm: 2800.0,
            oilC: 85.0, manifoldPressureInHg: 42.0, fuelKg: 260.0,
            oilPressurePsi: 80.0);
        Assert.Equal((float)(80.0 * FighterCockpitMotionModel.PsiToKgCm2), nominal.OilPressureKgCm2, precision: 4);

        // Oil exhaustion (0 psi) must drop the cockpit needle straight to 0 kg/cm2 even at high RPM.
        var exhausted = FighterCockpitMotionModel.ComputeBf109Pressures(
            engineRpm: 2600.0, idleRpm: 600.0, maxRpm: 2800.0,
            oilC: 115.0, manifoldPressureInHg: 40.0, fuelKg: 260.0,
            oilPressurePsi: 0.0);
        Assert.Equal(0.0f, exhausted.OilPressureKgCm2, precision: 5);

        // End-to-end check against a live Bf 109 G-6 simulator with punctured & drained oil system.
        AircraftDefinition def = AircraftLoader.LoadFromDirectory("aircraft/bf109-g6");
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1500.0, 120.0));
        var cruise = Controls.Neutral with { Throttle = 0.75, Mixture = 0.85, Radiator = 0.5 };
        for (int i = 0; i < 60; i++) sim.Step(cruise, 1.0 / 60.0);

        var liveHealthy = FighterCockpitMotionModel.ComputeBf109Pressures(
            sim.EngineRpm, def.IdleRpm, def.MaxRpm, sim.OilC, sim.ManifoldPressureInHg, sim.State.FuelKg,
            sim.EngineOilPressurePsiAt(0));
        Assert.InRange(liveHealthy.OilPressureKgCm2, 1.5f, 10.0f);

        // Drain engine 0 oil completely and step until pressure collapses (0.35/s drains 100% in ~3 s).
        sim.AirframeDamage.DamageEngineOilSite(0, pressurizedCooler: true, leakRatePerSec: 0.35);
        for (int i = 0; i < 360; i++) sim.Step(cruise, 1.0 / 60.0);
        var liveDrained = FighterCockpitMotionModel.ComputeBf109Pressures(
            sim.EngineRpm, def.IdleRpm, def.MaxRpm, sim.OilC, sim.ManifoldPressureInHg, sim.State.FuelKg,
            sim.EngineOilPressurePsiAt(0));
        Assert.True(liveDrained.OilPressureKgCm2 <= 0.15f,
            $"Expected Bf 109 oil pressure near 0 kg/cm2 after oil exhaustion, got {liveDrained.OilPressureKgCm2}");
    }

    [Fact]
    public void EnginePlumes_GateGlycolSteamStrictlyOnLiquidCooling_ZeroOnFw190AndAr234()
    {
        AircraftDefinition fw190 = AircraftLoader.LoadFromDirectory("aircraft/fw190-a8");
        AircraftDefinition ar234 = AircraftLoader.LoadFromDirectory("aircraft/ar234-b2");
        AircraftDefinition spit = AircraftLoader.LoadFromDirectory("aircraft/spitfire-mk9");

        Assert.Equal(CoolingType.AirRadial, fw190.EngineUnits[0].CoolingType);
        Assert.Equal(CoolingType.AxialJet, ar234.EngineUnits[0].CoolingType);
        Assert.Equal(CoolingType.Liquid, spit.EngineUnits[0].CoolingType);

        // Even under severe engine damage, hot CHT, and nonzero legacy glycol input,
        // air-cooled radials (fw190-a8), axial jets (ar234-b2), and rockets emit ZERO white glycol steam.
        var fwPlume = AirframeDamageVisualModel.ComputeEnginePlumes(
            fw190.EngineUnits[0].CoolingType,
            engineIntegrity: 0.25, coolantLevel: 0.30, coolantLeakRate: 0.08,
            oilLevel: 0.50, oilLeakRate: 0.025, coolantC: 245.0,
            seized: false, engineFireIntensity: 0.0, peakZoneFireIntensity: 0.0,
            extinguisherDischarging: false, legacyGlycolIntensity: 0.90f);
        Assert.Equal(0.0f, fwPlume.GlycolSteamIntensity);
        Assert.True(fwPlume.OilMistIntensity > 0.40f, "Active oil leak must emit pressurized dark oil mist");
        Assert.True(fwPlume.OilSmokeIntensity > 0.50f, "Damaged radial with oil leak must emit dark oil smoke");

        var arPlume = AirframeDamageVisualModel.ComputeEnginePlumes(
            ar234.EngineUnits[0].CoolingType,
            engineIntegrity: 0.30, coolantLevel: 0.20, coolantLeakRate: 0.10,
            oilLevel: 0.70, oilLeakRate: 0.02, coolantC: 650.0,
            seized: false, engineFireIntensity: 0.40, peakZoneFireIntensity: 0.0,
            extinguisherDischarging: true, legacyGlycolIntensity: 0.95f);
        Assert.Equal(0.0f, arPlume.GlycolSteamIntensity);
        Assert.Equal(0.40f, arPlume.FireIntensity, precision: 4);
        Assert.Equal(1.0f, arPlume.ExtinguisherPuffIntensity);

        var rocketPlume = AirframeDamageVisualModel.ComputeEnginePlumes(
            CoolingType.Rocket,
            engineIntegrity: 0.20, coolantLevel: 0.20, coolantLeakRate: 0.10,
            oilLevel: 1.0, oilLeakRate: 0.0, coolantC: 200.0,
            seized: false, engineFireIntensity: 0.0, peakZoneFireIntensity: 0.0,
            extinguisherDischarging: false, legacyGlycolIntensity: 0.80f);
        Assert.Equal(0.0f, rocketPlume.GlycolSteamIntensity);

        // Liquid-cooled Spitfire Mk IX with coolant leak emits pressurized white glycol steam.
        var spitPlume = AirframeDamageVisualModel.ComputeEnginePlumes(
            spit.EngineUnits[0].CoolingType,
            engineIntegrity: 0.65, coolantLevel: 0.55, coolantLeakRate: 0.03,
            oilLevel: 1.0, oilLeakRate: 0.0, coolantC: 138.0,
            seized: false, engineFireIntensity: 0.0, peakZoneFireIntensity: 0.0,
            extinguisherDischarging: false);
        Assert.True(spitPlume.GlycolSteamIntensity > 0.70f,
            $"Liquid-cooled Spitfire must emit white glycol steam, got {spitPlume.GlycolSteamIntensity}");
        Assert.Equal(0.0f, spitPlume.OilMistIntensity);
        Assert.Equal(0.0f, spitPlume.ExtinguisherPuffIntensity);
    }

    [Fact]
    public void RemoteContinuousFireExtinguisherAndJammedDeflections_WorkWithoutBinaryFallback()
    {
        // Continuous fire intensity preserves fractional intensities (no hardcoded 0.65 fallback/clamp).
        Assert.Equal(0.22f, AirframeDamageVisualModel.ComputeContinuousZoneFireIntensity(1, 0.22), precision: 5);
        Assert.Equal(0.0f, AirframeDamageVisualModel.ComputeContinuousZoneFireIntensity(1, 0.0), precision: 5);
        Assert.Equal(0.31f, AirframeDamageVisualModel.ComputeContinuousEngineFireIntensity(2, 0.31), precision: 5);
        Assert.Equal(0.0f, AirframeDamageVisualModel.ComputeContinuousEngineFireIntensity(2, 0.0), precision: 5);

        // Extinguisher discharge puff mask maps per engine cleanly.
        Assert.Equal(0.0f, AirframeDamageVisualModel.ComputeExtinguisherPuffIntensity(0b0010, 0));
        Assert.Equal(1.0f, AirframeDamageVisualModel.ComputeExtinguisherPuffIntensity(0b0010, 1));
        Assert.Equal(0.0f, AirframeDamageVisualModel.ComputeExtinguisherPuffIntensity(0b0010, 2));

        // Remote jammed deflections map onto all 7 movable surfaces accurately.
        uint jammedMask = AirframePartHierarchy.Mask(AirframePartId.AileronL)
            | AirframePartHierarchy.Mask(AirframePartId.ElevatorR)
            | AirframePartHierarchy.Mask(AirframePartId.Rudder);
        uint detachedMask = AirframePartHierarchy.Mask(AirframePartId.FlapR);
        ReadOnlySpan<double> jammedDefls = stackalloc double[] { -0.60, 0.0, 0.0, 0.0, 0.0, 0.45, -0.35 };
        ReadOnlySpan<float> maxDeg = stackalloc float[] { 20.0f, 20.0f, 45.0f, 45.0f, 25.0f, 25.0f, 30.0f };
        Span<AirframeDamageVisualModel.SurfaceVisualState> states =
            stackalloc AirframeDamageVisualModel.SurfaceVisualState[AirframeDamageState.MovableSurfaceCount];

        AirframeDamageVisualModel.FillRemoteSurfaceStates(
            states, detachedMask, jammedMask, freeMask: 0u, jammedDefls, maxDeg, speedMs: 110.0, timeSec: 1.5);

        Assert.True(states[0].Visible);
        Assert.Equal(-12.0f, states[0].DeflectionDeg, precision: 3); // AileronL jammed at -0.60 * 20
        Assert.False(states[3].Visible); // FlapR detached
        Assert.True(states[5].Visible);
        Assert.Equal(11.25f, states[5].DeflectionDeg, precision: 3); // ElevatorR jammed at +0.45 * 25
        Assert.True(states[6].Visible);
        Assert.Equal(-10.5f, states[6].DeflectionDeg, precision: 3); // Rudder jammed at -0.35 * 30
    }

    [Fact]
    public void RemoteWireExtToVisualAndPlumes_FlowsJammedDeflectionsContinuousFireExtinguisherAndCoolingType()
    {
        AircraftDefinition b17 = AircraftLoader.LoadFromDirectory("aircraft/b17g");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(b17);
        var serverState = AircraftState.CreateAirborne(b17, 2500.0, 95.0);
        var serverSim = new AircraftSimulator(b17, serverState);
        AirframeDamageState src = serverSim.AirframeDamage;

        src.JamPart(AirframePartId.AileronL, -0.60);
        src.JamPart(AirframePartId.ElevatorR, 0.40);
        src.DamageEngineOilSite(0, pressurizedCooler: true, leakRatePerSec: 0.035);
        src.IgniteEngine(0, 0.27, FireClass.EngineOilFuel);
        Assert.True(src.TriggerEngineExtinguisher(0));

        NetProtocol.NetAirframeDamage core = NetProtocol.NetAirframeDamage.PopulateFrom(4, src);
        NetAirframeDamageExt ext = NetAirframeDamageExt.PopulateFrom(4, src, serverSim, DamageExtNetProtocol.AllSectionsMask);
        Span<byte> wire = stackalloc byte[DamageExtNetProtocol.AirframeDamageExtMaxSize];
        int len = DamageExtNetProtocol.EncodeAirframeDamageExt(in ext, wire);
        Assert.True(DamageExtNetProtocol.TryDecodeAirframeDamageExt(wire[..len], out NetAirframeDamageExt decoded));

        // Remote client constructs topology-configured AirframeDamageState (matching CreateRemoteAirframeDamage).
        var remote = new AirframeDamageState(b17.EngineCount);
        remote.ConfigureAircraftTopology(b17, layout);
        ushort revBefore = remote.Revision;
        core.ApplyTo(remote);
        ushort revAfterCore = remote.Revision;
        ushort extRevBefore = remote.ExtRevision;
        decoded.ApplyTo(remote);

        Assert.True(revAfterCore > revBefore);
        Assert.Equal(revAfterCore, remote.Revision); // ApplyExtWireState leaves core Revision untouched
        Assert.Equal((ushort)(extRevBefore + 1), remote.ExtRevision); // Visual shader tracks ExtRevision
        Assert.Equal(CoolingType.AirRadial, remote.EngineCoolingTypeAt(0));
        Assert.Equal(0.0, remote.EngineCoolantLeakRateAt(0));
        Assert.True((remote.EngineExtinguisherActiveMask & 0x01) != 0);

        // Remote plumes: 0 glycol steam on air-cooled radial, continuous ~0.27 fire (no 0.65 fallback),
        // pressurized dark oil mist, and white CO2/Graviner extinguisher puffs.
        var plume0 = AirframeDamageVisualModel.ComputeEnginePlumes(
            remote.EngineCoolingTypeAt(0),
            remote.EngineIntegrityAt(0),
            remote.EngineCoolantLevel(0), remote.EngineCoolantLeakRateAt(0),
            remote.EngineOilLevel(0), remote.EngineOilLeakRateAt(0),
            75.0, seized: false, remote.EngineFireIntensity(0), peakZoneFireIntensity: 0.0,
            extinguisherDischarging: (remote.EngineExtinguisherActiveMask & 1) != 0);
        Assert.Equal(0.0f, plume0.GlycolSteamIntensity);
        Assert.InRange(plume0.FireIntensity, 0.20f, 0.34f);
        Assert.True(plume0.OilMistIntensity > 0.35f);
        Assert.Equal(1.0f, plume0.ExtinguisherPuffIntensity);

        // Remote movable surfaces: replicated jammed deflections flow into FillRemoteSurfaceStates.
        Span<double> jammed = stackalloc double[AirframeDamageState.MovableSurfaceCount];
        for (int i = 0; i < AirframeDamageState.MovableSurfaceCount; i++)
        {
            jammed[i] = remote.JammedDeflection(AirframePartHierarchy.MovableSurfacePart(i));
        }
        ReadOnlySpan<float> maxDeg = stackalloc float[] { 20f, 20f, 45f, 45f, 25f, 25f, 30f };
        Span<AirframeDamageVisualModel.SurfaceVisualState> surf =
            stackalloc AirframeDamageVisualModel.SurfaceVisualState[AirframeDamageState.MovableSurfaceCount];
        AirframeDamageVisualModel.FillRemoteSurfaceStates(
            surf, remote.DetachedMask, remote.JammedMask, remote.FreeFloatingMask,
            jammed, maxDeg, speedMs: 95.0, timeSec: 1.0);
        Assert.InRange(surf[0].DeflectionDeg, -13.4f, -10.6f); // AileronL ~ -0.60 * 20 deg
        Assert.InRange(surf[5].DeflectionDeg, 8.3f, 11.7f);    // ElevatorR ~ +0.40 * 25 deg
    }

    [Fact]
    public void ConsumeAudioEvents_DoesNotClearHasEventForHudCockpitAndNetSync()
    {
        var af = new AirframeDamageState(2);
        af.RaiseEvent(AirframeDamageEventFlags.SparYieldCrack | AirframeDamageEventFlags.FlutterOnset);
        af.HitControlRun(ControlRunAxis.Elevator, ControlLinkageState.Severed);
        af.RaiseEvent(AirframeDamageEventFlags.FirewallBreached | AirframeDamageEventFlags.AmmoCookOff);

        // Snapshot captures pending audio events without losing them across reconciliation replay.
        var snap = new AirframeDamageSnapshot();
        af.CaptureSnapshot(snap);

        AirframeDamageEventFlags audio = af.ConsumeAudioEvents();
        Assert.True((audio & AirframeDamageEventFlags.SparYieldCrack) != 0);
        Assert.True((audio & AirframeDamageEventFlags.FlutterOnset) != 0);
        Assert.True((audio & AirframeDamageEventFlags.CableSnapped) != 0);
        Assert.True((audio & AirframeDamageEventFlags.FirewallBreached) != 0);
        Assert.True((audio & AirframeDamageEventFlags.AmmoCookOff) != 0);

        // Second audio consume returns None, while latched HasEvent(...) remains intact for HUD/Cockpit/NetSync.
        Assert.Equal(AirframeDamageEventFlags.None, af.ConsumeAudioEvents());
        Assert.True(af.HasEvent(AirframeDamageEventFlags.SparYieldCrack));
        Assert.True(af.HasEvent(AirframeDamageEventFlags.FlutterOnset));
        Assert.True(af.HasEvent(AirframeDamageEventFlags.CableSnapped));
        Assert.True(af.HasEvent(AirframeDamageEventFlags.FirewallBreached));
        Assert.True(af.HasEvent(AirframeDamageEventFlags.AmmoCookOff));

        NetAirframeDamageExt ext = NetAirframeDamageExt.PopulateFrom(1, af, null, DamageExtNetProtocol.SectionFireAndAgent);
        Assert.True(ext.FirewallBreached);
        Assert.True(ext.AmmoCookOffActive);

        // Restoring pre-consume snapshot restores pending audio cue for deterministic replay rollback.
        af.RestoreSnapshot(snap);
        Assert.True((af.ConsumeAudioEvents() & AirframeDamageEventFlags.SparYieldCrack) != 0);
    }

    [Fact]
    public void CockpitSmokeIntensity_ZeroInChaseViewOrClear_PositiveOnSmokeOrHighCabinTemp()
    {
        // Chase view strictly produces zero smoke haze & zero heat sting even under severe cabin fire.
        Assert.Equal(0.0f, AirframeDamageVisualModel.ComputeCockpitSmokeIntensity(
            EquipmentFailureFlags.CockpitSmoke, cockpitTempC: 145.0, inCockpitView: false));
        Assert.Equal(0.0f, AirframeDamageVisualModel.ComputeCockpitHeatSting(
            cockpitTempC: 145.0, inCockpitView: false));

        // Clear ambient cockpit produces zero smoke haze.
        Assert.Equal(0.0f, AirframeDamageVisualModel.ComputeCockpitSmokeIntensity(
            EquipmentFailureFlags.None, cockpitTempC: 18.0, inCockpitView: true));
        Assert.Equal(0.0f, AirframeDamageVisualModel.ComputeCockpitHeatSting(
            cockpitTempC: 18.0, inCockpitView: true));

        // CockpitSmoke flag or elevated cockpit temperature produces visible interior haze in cockpit view.
        float smokeFlag = AirframeDamageVisualModel.ComputeCockpitSmokeIntensity(
            EquipmentFailureFlags.CockpitSmoke, cockpitTempC: 65.0, inCockpitView: true);
        float smokeHot = AirframeDamageVisualModel.ComputeCockpitSmokeIntensity(
            EquipmentFailureFlags.CockpitSmoke, cockpitTempC: 120.0, inCockpitView: true);
        float stingHot = AirframeDamageVisualModel.ComputeCockpitHeatSting(
            cockpitTempC: 120.0, inCockpitView: true);
        Assert.InRange(smokeFlag, 0.40f, 0.70f);
        Assert.True(smokeHot > smokeFlag && smokeHot <= 1.0f);
        Assert.True(stingHot > 0.50f && stingHot <= 1.0f);
    }

    [Fact]
    public void ProceduralAudio_SeizureFireUnlatchMisfireSnapCableFlutterAndExtinguisher_ProduceMeasurableCues()
    {
        const int block = 735;
        const double dt = block / (double)SpitfireSoundscapeSynth.Rate;
        var quietCruise = MakeFrame(rpm: 0.0, load: 0.0, speedMs: 0.0, burning: false);

        static (double engRms, double airRms) MeasureBlocks(
            SpitfireSoundscapeSynth synth, SpitfireAudioFrameState state, int blocks)
        {
            synth.ResetMeter();
            for (int b = 0; b < blocks; b++)
            {
                synth.SetState(state, dt);
                for (int i = 0; i < block; i++)
                {
                    synth.Next(out float l, out float r);
                    Assert.True(float.IsFinite(l) && float.IsFinite(r));
                }
            }
            Assert.Equal(0, synth.Meter.ClippedSamples);
            return (synth.Meter.EngineRmsDbfs, synth.Meter.AirframeRmsDbfs);
        }

        // 1. Thermal self-seizure transition (EngineSeized false -> true) produces strong seizure burst.
        var seizureSynth = CreateSpitfireSoundscape();
        var preSeize = MakeFrame(rpm: 2400.0, load: 0.6, speedMs: 0.0, burning: true, seized: false);
        MeasureBlocks(seizureSynth, preSeize, 10);
        var (_, airBeforeSeize) = MeasureBlocks(seizureSynth, preSeize, 6);
        var seizedFrame = preSeize with { Burning = false, EngineSeized = true, Rpm = 0.0, Load = 0.0 };
        var (engSeize, airSeize) = MeasureBlocks(seizureSynth, seizedFrame, 12);
        Assert.True(engSeize > -35.0, $"Expected seizure engine screech above -35 dBFS, got {engSeize:F1}");
        Assert.True(airSeize > airBeforeSeize + 6.0,
            $"Expected seizure mechanical crunch impulse above baseline ({airBeforeSeize:F1} -> {airSeize:F1} dBFS)");

        // 2. Unlatched fire audio rises during fire and returns to quiet baseline upon extinguishment.
        var fireSynth = CreateSpitfireSoundscape();
        MeasureBlocks(fireSynth, quietCruise, 8);
        var (_, airQuiet) = MeasureBlocks(fireSynth, quietCruise, 8);
        var (_, airBurning) = MeasureBlocks(fireSynth, quietCruise with { FireIntensity = 0.85 }, 16);
        Assert.True(airBurning > airQuiet + 15.0, $"Expected active fire roar/crackle ({airQuiet:F1} -> {airBurning:F1} dBFS)");
        // Extinguish fire (FireIntensity -> 0.0): let smoothing decay and verify it stops cleanly.
        MeasureBlocks(fireSynth, quietCruise with { FireIntensity = 0.0 }, 45);
        var (_, airExtinguished) = MeasureBlocks(fireSynth, quietCruise with { FireIntensity = 0.0 }, 10);
        Assert.True(airExtinguished < airBurning - 15.0,
            $"Extinguished fire must unlatch cleanly ({airBurning:F1} -> {airExtinguished:F1} dBFS)");

        // 3. Thermal wear and low oil pressure drive misfire/bearing-knock energy even at EngineDamage == 0.
        var cleanSynth = CreateSpitfireSoundscape();
        var wearSynth = CreateSpitfireSoundscape();
        var lowOilSynth = CreateSpitfireSoundscape();
        var cleanCruise = MakeFrame(rpm: 2400.0, load: 0.65, speedMs: 90.0, burning: true);
        var wearFrame = cleanCruise with { ThermalWear = 0.85 };
        var lowOilFrame = cleanCruise with { MinOilPressurePsi = 3.5 };
        double diffWearSum = 0.0, diffOilSum = 0.0;
        for (int b = 0; b < 30; b++)
        {
            cleanSynth.SetState(cleanCruise, dt);
            wearSynth.SetState(wearFrame, dt);
            lowOilSynth.SetState(lowOilFrame, dt);
            for (int i = 0; i < block; i++)
            {
                cleanSynth.Next(out float cl, out _);
                wearSynth.Next(out float wl, out _);
                lowOilSynth.Next(out float ol, out _);
                diffWearSum += System.Math.Abs(wl - cl);
                diffOilSum += System.Math.Abs(ol - cl);
            }
        }
        Assert.True(diffWearSum / (30.0 * block) > 0.002,
            $"High thermal wear must induce measurable misfire/knock modulation (mean abs diff={diffWearSum / (30.0 * block):F5})");
        Assert.True(diffOilSum / (30.0 * block) > 0.002,
            $"Critical low oil pressure must induce measurable bearing knock (mean abs diff={diffOilSum / (30.0 * block):F5})");

        // 4. Structural spar snap, detachment, control-cable snap, aeroelastic flutter buzz, and extinguisher hiss.
        var cueSynth = CreateSpitfireSoundscape();
        MeasureBlocks(cueSynth, quietCruise, 8);
        var (_, baseAir) = MeasureBlocks(cueSynth, quietCruise, 6);

        var (_, sparAir) = MeasureBlocks(cueSynth, quietCruise with { SparCrackTriggered = true }, 10);
        Assert.True(sparAir > baseAir + 12.0, $"Spar crack cue too quiet ({baseAir:F1} -> {sparAir:F1} dBFS)");
        MeasureBlocks(cueSynth, quietCruise, 30);

        var (_, detachAir) = MeasureBlocks(cueSynth, quietCruise with { DetachmentTriggered = true }, 10);
        Assert.True(detachAir > baseAir + 15.0, $"Detachment crack cue too quiet ({baseAir:F1} -> {detachAir:F1} dBFS)");
        MeasureBlocks(cueSynth, quietCruise, 35);

        var (_, cableAir) = MeasureBlocks(cueSynth, quietCruise with { CableSnapTriggered = true }, 10);
        Assert.True(cableAir > baseAir + 10.0, $"Cable snap cue too quiet ({baseAir:F1} -> {cableAir:F1} dBFS)");
        MeasureBlocks(cueSynth, quietCruise, 30);

        var (_, flutterAir) = MeasureBlocks(cueSynth, quietCruise with { FlutterIntensity = 0.85 }, 14);
        Assert.True(flutterAir > baseAir + 12.0, $"Flutter buzz cue too quiet ({baseAir:F1} -> {flutterAir:F1} dBFS)");
        MeasureBlocks(cueSynth, quietCruise, 35);

        var (_, extAir) = MeasureBlocks(cueSynth, quietCruise with { ExtinguisherDischarging = true }, 14);
        Assert.True(extAir > baseAir + 12.0, $"Extinguisher hiss cue too quiet ({baseAir:F1} -> {extAir:F1} dBFS)");
    }

    [Fact]
    public void DamageVisualCockpitAndAudioHotPaths_AllocateZeroBytes()
    {
        var synth = CreateSpitfireSoundscape();
        const int block = 256;
        const double dt = block / (double)SpitfireSoundscapeSynth.Rate;
        var activeFrame = MakeFrame(rpm: 2500.0, load: 0.70, speedMs: 140.0, burning: true) with
        {
            FireIntensity = 0.65,
            ThermalWear = 0.75,
            MinOilPressurePsi = 8.0,
            DeadCylinders = 2,
            FlutterIntensity = 0.70,
            ExtinguisherDischarging = true,
        };

        // Warm up JIT across all hot paths.
        Span<double> jammed = stackalloc double[] { -0.4, 0.2, 0.0, 0.0, 0.3, -0.3, 0.1 };
        Span<float> maxDeg = stackalloc float[] { 20f, 20f, 45f, 45f, 25f, 25f, 30f };
        Span<AirframeDamageVisualModel.SurfaceVisualState> surfOut =
            stackalloc AirframeDamageVisualModel.SurfaceVisualState[AirframeDamageState.MovableSurfaceCount];

        synth.SetState(activeFrame, dt);
        for (int i = 0; i < block; i++) synth.Next(out _, out _);
        _ = FighterCockpitMotionModel.ComputeBf109Pressures(2400, 600, 2800, 90, 40, 200, 55.0);
        _ = AirframeDamageVisualModel.ComputeEnginePlumes(
            CoolingType.AirRadial, 0.5, 0.4, 0.02, 0.6, 0.02, 200, false, 0.4, 0.2, true);
        _ = AirframeDamageVisualModel.ComputeCockpitSmokeIntensity(EquipmentFailureFlags.CockpitSmoke, 95.0, true);
        AirframeDamageVisualModel.FillRemoteSurfaceStates(surfOut, 0u, 1u, 0u, jammed, maxDeg, 120.0, 1.0);

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            Span<double> jBuf = stackalloc double[] { -0.4, 0.2, 0.0, 0.0, 0.3, -0.3, 0.1 };
            Span<float> dBuf = stackalloc float[] { 20f, 20f, 45f, 45f, 25f, 25f, 30f };
            Span<AirframeDamageVisualModel.SurfaceVisualState> sBuf =
                stackalloc AirframeDamageVisualModel.SurfaceVisualState[AirframeDamageState.MovableSurfaceCount];

            for (int iter = 0; iter < 12; iter++)
            {
                var p = FighterCockpitMotionModel.ComputeBf109Pressures(2400, 600, 2800, 90, 40, 200, 40.0);
                var pl = AirframeDamageVisualModel.ComputeEnginePlumes(
                    CoolingType.Liquid, 0.5, 0.4, 0.02, 0.6, 0.02, 138, false, 0.4, 0.2, true);
                float smk = AirframeDamageVisualModel.ComputeCockpitSmokeIntensity(EquipmentFailureFlags.CockpitSmoke, 95.0, true);
                AirframeDamageVisualModel.FillRemoteSurfaceStates(sBuf, 0u, 1u << 8, 0u, jBuf, dBuf, 120.0, iter * 0.05);

                synth.SetState(activeFrame with { SparCrackTriggered = iter == 3, CableSnapTriggered = iter == 6 }, dt);
                for (int i = 0; i < block; i++)
                {
                    synth.Next(out float l, out float r);
                    sink += l + r;
                }
                sink += p.OilPressureKgCm2 + pl.GlycolSteamIntensity + pl.OilMistIntensity + smk + sBuf[0].DeflectionDeg;
            }
        });

        Assert.True(float.IsFinite(sink));
        Assert.Equal(0, allocated);
    }

    private static SpitfireSoundscapeSynth CreateSpitfireSoundscape()
    {
        string dir = Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9");
        string json = File.ReadAllText(Path.Combine(dir, "aircraft.json"));
        var aircraft = AircraftLoader.Parse(json, File.ReadAllText(Path.Combine(dir, "aero.csv")));
        var data = EngineSoundData.Parse(json, aircraft.EngineCount);
        return new SpitfireSoundscapeSynth(
            data,
            aircraft.EngineUnits.Select(e => e.PropellerDiameterM).ToArray(),
            aircraft.EngineUnits.Select(e => System.Math.Clamp(e.PositionBody.Y / 13.0, -0.55, 0.55)).ToArray(),
            aircraft.EngineUnits.Select(e => e.MaxRpm).ToArray(),
            roarEnabled: true);
    }

    private static SpitfireAudioFrameState MakeFrame(
        double rpm = 2500.0,
        double load = 0.70,
        double speedMs = 120.0,
        bool burning = true,
        bool seized = false,
        double fire = 0.0) =>
        new(
            Rpm: rpm,
            Load: load,
            ManifoldInHg: 12.0 + 55.0 * load,
            SpeedMs: speedMs,
            AltitudeM: 500.0,
            DensityKgM3: 1.167,
            Mach: speedMs / 338.0,
            CriticalMach: 0.70,
            LoadFactorG: 1.0,
            DynamicPressurePa: 0.5 * 1.167 * speedMs * speedMs,
            BuffetIntensity: 0.0,
            EngineDamage: 0.0,
            FireIntensity: fire,
            CoolantC: 88.0,
            Burning: burning,
            Feathered: false,
            EngineSeized: seized,
            OnGround: false,
            CockpitView: true,
            CanopyOpenFraction: 0.0,
            GearPosition: 0.0,
            FlapPosition: 0.0,
            ShiftAltitudeM: 3650.0,
            AircraftPos: new Vec3(0.0, 0.0, 500.0),
            AircraftVel: new Vec3(0.0, speedMs, 0.0),
            ListenerPos: new Vec3(0.0, 0.0, 500.0),
            ListenerVel: new Vec3(0.0, speedMs, 0.0),
            ListenerRight: Vec3.UnitX);
}
