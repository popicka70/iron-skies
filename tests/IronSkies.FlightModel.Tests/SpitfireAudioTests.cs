using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class SpitfireAudioTests
{
    [Fact]
    public void WeaponRatesOfFireAndCalibreClassification_MatchHistoricalAndSimData()
    {
        // Historical & aircraft.json cyclic intervals:
        // 20 mm Hispano Mk II: 600 rpm -> 0.100 s; .50 M2: 800 rpm -> 0.075 s; .303 Browning: 1,150 rpm -> ~0.05217 s.
        Assert.Equal(0.100, SpitfireAudioMath.ShotIntervalSeconds(SpitfireAudioMath.Hispano20mmRpm), precision: 6);
        Assert.Equal(0.075, SpitfireAudioMath.ShotIntervalSeconds(SpitfireAudioMath.Browning50Rpm), precision: 6);
        Assert.Equal(60.0 / 1150.0, SpitfireAudioMath.ShotIntervalSeconds(SpitfireAudioMath.Browning303Rpm), precision: 6);
        Assert.True(double.IsPositiveInfinity(SpitfireAudioMath.ShotIntervalSeconds(0.0)));

        AircraftDefinition def = AircraftLoader.LoadFromDirectory("aircraft/spitfire-mk9");
        Assert.Equal(4, def.Weapons.Length);
        Assert.Equal(SpitfireAudioMath.GunCalibre.Hispano20mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, def.Weapons[0].Name));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Hispano20mm,
            SpitfireAudioMath.ClassifyGunCalibre(1, def.Weapons[1].Name));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Browning50,
            SpitfireAudioMath.ClassifyGunCalibre(2, def.Weapons[2].Name));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Browning50,
            SpitfireAudioMath.ClassifyGunCalibre(3, def.Weapons[3].Name));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Browning303,
            SpitfireAudioMath.ClassifyGunCalibre(2, ".303 Browning Mk II"));

        // Eastern Front & 37 mm gun-calibre classification (Spec 0115).
        Assert.Equal(SpitfireAudioMath.GunCalibre.Browning303,
            SpitfireAudioMath.ClassifyGunCalibre(0, "7.62 mm ShKAS"));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Browning50,
            SpitfireAudioMath.ClassifyGunCalibre(0, "12.7 mm Berezin UBS"));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Browning50,
            SpitfireAudioMath.ClassifyGunCalibre(0, "UBT Dorsal"));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Hispano20mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, "20 mm ShVAK"));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Hispano20mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, "23 mm VYa-23"));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Hispano20mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, "VYa Wing Cannon"));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Cannon30mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, "37 mm NS-37"));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Cannon30mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, "BK 3.7 Cannon"));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Cannon30mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, "M4 37 mm Cannon"));

        // Wing station stereo panning is mirror symmetric (port negative, starboard positive).
        Assert.Equal(-SpitfireAudioMath.GunPanForSlot(1), SpitfireAudioMath.GunPanForSlot(0), precision: 6);
        Assert.Equal(-SpitfireAudioMath.GunPanForSlot(3), SpitfireAudioMath.GunPanForSlot(2), precision: 6);
        Assert.True(SpitfireAudioMath.GunPanForSlot(2) < SpitfireAudioMath.GunPanForSlot(0));
    }

    [Fact]
    public void ClassicalDopplerAndExteriorPropagation_FollowExactPhysics()
    {
        double c = SpitfireAudioMath.SpeedOfSoundMs(0.0);
        Assert.InRange(c, 339.5, 341.0);
        Assert.True(SpitfireAudioMath.SpeedOfSoundMs(9000.0) < c - 30.0);

        // Source approaching stationary listener head-on at 100 m/s: f_obs / f_src = c / (c - 100).
        double approach = SpitfireAudioMath.ComputeDopplerRatio(
            sourcePos: new Vec3(0, -200, 100),
            sourceVel: new Vec3(0, 100, 0),
            listenerPos: new Vec3(0, 0, 100),
            listenerVel: Vec3.Zero,
            speedOfSoundMs: c);
        Assert.Equal(c / (c - 100.0), approach, precision: 6);

        // Receding at 100 m/s: f_obs / f_src = c / (c + 100).
        double recede = SpitfireAudioMath.ComputeDopplerRatio(
            sourcePos: new Vec3(0, +200, 100),
            sourceVel: new Vec3(0, 100, 0),
            listenerPos: new Vec3(0, 0, 100),
            listenerVel: Vec3.Zero,
            speedOfSoundMs: c);
        Assert.Equal(c / (c + 100.0), recede, precision: 6);

        // At closest point of approach (perpendicular offset): exact 1.0.
        double cpa = SpitfireAudioMath.ComputeDopplerRatio(
            sourcePos: new Vec3(0, 0, 100),
            sourceVel: new Vec3(0, 140, 0),
            listenerPos: new Vec3(30, 0, 100),
            listenerVel: Vec3.Zero,
            speedOfSoundMs: c);
        Assert.Equal(1.0, cpa, precision: 6);

        // Co-moving chase camera (same velocity): exact 1.0.
        double chase = SpitfireAudioMath.ComputeDopplerRatio(
            sourcePos: new Vec3(0, 0, 500),
            sourceVel: new Vec3(0, 130, 0),
            listenerPos: new Vec3(0, -10, 502),
            listenerVel: new Vec3(0, 130, 0),
            speedOfSoundMs: c);
        Assert.Equal(1.0, chase, precision: 6);

        // Distance attenuation: unity inside reference distance, inverse decay beyond, zero at max.
        Assert.Equal(1.0, SpitfireAudioMath.ComputeDistanceAttenuation(5.0), precision: 6);
        Assert.Equal(1.0, SpitfireAudioMath.ComputeDistanceAttenuation(12.0), precision: 6);
        Assert.Equal(0.5, SpitfireAudioMath.ComputeDistanceAttenuation(24.0), precision: 6);
        Assert.Equal(0.0, SpitfireAudioMath.ComputeDistanceAttenuation(1900.0), precision: 6);

        // Air absorption LPF decreases monotonically with distance.
        double nearCut = SpitfireAudioMath.ComputeAirAbsorptionCutoffHz(10.0);
        double midCut = SpitfireAudioMath.ComputeAirAbsorptionCutoffHz(300.0);
        double farCut = SpitfireAudioMath.ComputeAirAbsorptionCutoffHz(1200.0);
        Assert.True(nearCut > midCut && midCut > farCut);

        // Constant-power stereo panning preserves L^2 + R^2 == 1.
        var panRight = SpitfireAudioMath.ComputeStereoPan(
            new Vec3(50, 0, 0), Vec3.Zero, Vec3.UnitX, out double p);
        Assert.Equal(1.0, p, precision: 6);
        Assert.Equal(1.0, panRight.Left * panRight.Left + panRight.Right * panRight.Right, precision: 6);
        Assert.True(panRight.Right > 0.99 && panRight.Left < 0.01);
    }

    [Fact]
    public void AirflowBuffetGStressDiveWhistleAndDamageGains_RespectThresholds()
    {
        // Open canopy dramatically increases turbulent wind & widens cockpit filter cutoff.
        var closedWind = SpitfireAudioMath.ComputeWindProfile(110.0, 1.225, canopyOpenFraction: 0.0, cockpit: true);
        var openWind = SpitfireAudioMath.ComputeWindProfile(110.0, 1.225, canopyOpenFraction: 1.0, cockpit: true);
        Assert.Equal(0.0, closedWind.OpenTurbulenceGain, precision: 6);
        Assert.True(openWind.OpenTurbulenceGain > 0.25);
        Assert.True(openWind.HighHissCutoffHz > closedWind.HighHissCutoffHz + 1000.0);

        var closedCab = SpitfireAudioMath.ComputeCockpitFilterParams(cockpit: true, canopyOpenFraction: 0.0);
        var openCab = SpitfireAudioMath.ComputeCockpitFilterParams(cockpit: true, canopyOpenFraction: 1.0);
        Assert.True(openCab.LowPassCutoffHz > closedCab.LowPassCutoffHz * 3.0);
        Assert.True(openCab.DryLeakage > closedCab.DryLeakage * 3.0);

        // Stall buffet & g-stress off on ground or below thresholds.
        Assert.Equal(0.0, SpitfireAudioMath.ComputeStallBuffetGain(0.8, 60.0, onGround: true));
        Assert.True(SpitfireAudioMath.ComputeStallBuffetGain(0.8, 80.0, onGround: false) > 0.7);
        Assert.Equal(0.0, SpitfireAudioMath.ComputeGStressGain(2.5, 10_000.0, onGround: false));
        Assert.True(SpitfireAudioMath.ComputeGStressGain(6.0, 12_000.0, onGround: false) > 0.4);

        // Dive whistle strictly off below 140 m/s, rises in frequency & gain in high-speed dive.
        var cruiseWhistle = SpitfireAudioMath.ComputeDiveWhistle(125.0, 0.38, 0.70, onGround: false);
        var diveWhistle = SpitfireAudioMath.ComputeDiveWhistle(210.0, 0.64, 0.70, onGround: false);
        Assert.Equal(0.0, cruiseWhistle.Gain);
        Assert.True(diveWhistle.Gain > 0.4 && diveWhistle.FrequencyHz > 1500.0);

        // Glycol hiss & rough-running damage thresholds.
        Assert.Equal(0.0, SpitfireAudioMath.ComputeGlycolHissGain(0.10, 90.0));
        Assert.True(SpitfireAudioMath.ComputeGlycolHissGain(0.55, 105.0) > 0.6);
        Assert.True(SpitfireAudioMath.ComputeGlycolHissGain(0.0, 138.0) > 0.4);
        Assert.Equal(0.0, SpitfireAudioMath.ComputeRoughRunningSeverity(0.15, burning: true));
        Assert.Equal(0.0, SpitfireAudioMath.ComputeRoughRunningSeverity(0.75, burning: false));
        Assert.True(SpitfireAudioMath.ComputeRoughRunningSeverity(0.75, burning: true) > 0.7);
    }

    [Fact]
    public void Merlin66ElectricStartAndShutdownEnvelopes_FollowAp1565jSequence()
    {
        // Solenoid + booster coil at start, Rotax electric cranking around 1 s, coughing catch ~2.4 s, 700 RPM idle by 6 s.
        var t0 = SpitfireAudioMath.EvaluateStartupPhase(0.01);
        Assert.Equal(1.0, t0.SolenoidClickTrigger);
        Assert.False(t0.Burning);

        var crank = SpitfireAudioMath.EvaluateStartupPhase(1.1);
        Assert.True(crank.BoosterBuzzGain > 0.8);
        Assert.True(crank.StarterMotorGain > 0.8);
        Assert.True(crank.CompressionChugGain > 0.8);
        Assert.InRange(crank.EffectiveRpm, 40.0, 120.0);

        var catchPhase = SpitfireAudioMath.EvaluateStartupPhase(2.6);
        Assert.True(catchPhase.Burning);
        Assert.True(catchPhase.CoughFactor > 0.5);
        Assert.True(catchPhase.EffectiveRpm > 500.0);

        var settled = SpitfireAudioMath.EvaluateStartupPhase(6.0);
        Assert.True(settled.Burning);
        Assert.Equal(0.0, settled.StarterMotorGain);
        Assert.InRange(settled.EffectiveRpm, 695.0, 705.0);

        // Shutdown decays smoothly from idle RPM to 0 without combustion.
        var sdMid = SpitfireAudioMath.EvaluateShutdownPhase(1.2, 700.0);
        var sdEnd = SpitfireAudioMath.EvaluateShutdownPhase(3.6, 700.0);
        Assert.False(sdMid.Burning);
        Assert.True(sdMid.EffectiveRpm > 100.0 && sdMid.CoastWhineGain > 0.2);
        Assert.Equal(0.0, sdEnd.EffectiveRpm, precision: 6);
    }

    [Fact]
    public void SoftLimiterAndFullSoundscapeMix_NeverClip()
    {
        // Soft limiter is identity inside knee and strictly < ceiling even at extreme overdrive.
        Assert.Equal(0.5, SpitfireAudioMath.SoftLimit(0.5), precision: 9);
        Assert.Equal(-0.7, SpitfireAudioMath.SoftLimit(-0.7), precision: 9);
        Assert.InRange(SpitfireAudioMath.SoftLimit(50.0), 0.90, SpitfireAudioMath.MasterLimiterCeiling);
        Assert.InRange(SpitfireAudioMath.SoftLimit(-50.0), -SpitfireAudioMath.MasterLimiterCeiling, -0.90);

        // Full simultaneous stress test of SpitfireSoundscapeSynth produces finite, non-clipping output.
        var synth = CreateSpitfireSoundscape();
        var frame = MakeFrame(cockpit: false, rpm: 3000, load: 1.0, speedMs: 215.0, g: 6.0, buffet: 0.9, dmg: 0.7, fire: 0.6);
        const int block = 735;
        const double dt = block / (double)SpitfireSoundscapeSynth.Rate;
        for (int b = 0; b < 60; b++)
        {
            synth.SetState(frame, dt);
            if (b % 3 == 0)
            {
                synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Hispano20mm, -0.35);
                synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Hispano20mm, +0.35);
                synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Browning50, -0.50);
                synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Browning50, +0.50);
            }
            if (b % 10 == 0)
            {
                synth.TriggerAirframeHit(0.5, 1.2);
            }
            for (int i = 0; i < block; i++)
            {
                synth.Next(out float l, out float r);
                Assert.True(float.IsFinite(l) && float.IsFinite(r));
                Assert.InRange(l, -0.99f, 0.99f);
                Assert.InRange(r, -0.99f, 0.99f);
            }
        }
        Assert.Equal(0, synth.Meter.ClippedSamples);
        Assert.True(synth.Meter.MasterPeak < 0.96);
        Assert.True(synth.Meter.MasterRmsDbfs > -22.0 && synth.Meter.MasterRmsDbfs < -2.0);
    }

    [Fact]
    public void SoundscapeFeatures_ProduceMeasurableAcousticDifferences()
    {
        const int block = 735;
        const double dt = block / (double)SpitfireSoundscapeSynth.Rate;

        // 1. Firing bursts raise Weapons stem energy dramatically vs silent cruise.
        var gunSynth = CreateSpitfireSoundscape();
        var cruiseFrame = MakeFrame(cockpit: true, rpm: 2400, load: 0.65, speedMs: 120.0);
        for (int b = 0; b < 20; b++)
        {
            gunSynth.SetState(cruiseFrame, dt);
            for (int i = 0; i < block; i++) gunSynth.Next(out _, out _);
        }
        double silentWep = gunSynth.Meter.WeaponsSumSq;
        Assert.Equal(0.0, silentWep);

        gunSynth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Hispano20mm, -0.35);
        gunSynth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Browning50, +0.50);
        for (int b = 0; b < 12; b++)
        {
            gunSynth.SetState(cruiseFrame, dt);
            for (int i = 0; i < block; i++) gunSynth.Next(out _, out _);
        }
        Assert.True(gunSynth.Meter.WeaponsSumSq > 50.0);

        // 2. Open canopy significantly raises Airframe stem energy vs closed canopy at same airspeed.
        double closedAir = MeasureAirframeEnergy(canopyOpen: 0.0);
        double openAir = MeasureAirframeEnergy(canopyOpen: 1.0);
        Assert.True(openAir > closedAir * 4.0, $"Expected open canopy airframe energy ({openAir:F1}) >> closed ({closedAir:F1})");

        // 3. Gear & flap transit + lock generate Airframe stem energy over stationary baseline.
        var mechSynth = CreateSpitfireSoundscape();
        var baseFrame = MakeFrame(cockpit: true, rpm: 1500, load: 0.25, speedMs: 65.0, gear: 0.85, flap: 0.85);
        mechSynth.SetState(baseFrame, dt);
        for (int i = 0; i < block; i++) mechSynth.Next(out _, out _);
        mechSynth.ResetMeter();
        for (int b = 0; b < 30; b++)
        {
            double p = System.Math.Min(1.0, 0.85 + (b + 1) * 0.008);
            mechSynth.SetState(baseFrame with { GearPosition = p, FlapPosition = p }, dt);
            for (int i = 0; i < block; i++) mechSynth.Next(out _, out _);
        }
        Assert.True(mechSynth.Meter.AirframeRmsDbfs > -28.0);

        double MeasureAirframeEnergy(double canopyOpen)
        {
            var s = CreateSpitfireSoundscape();
            var f = MakeFrame(cockpit: true, rpm: 2000, load: 0.5, speedMs: 115.0, canopyOpen: canopyOpen);
            for (int b = 0; b < 25; b++)
            {
                s.SetState(f, dt);
                for (int i = 0; i < block; i++) s.Next(out _, out _);
            }
            return s.Meter.AirframeSumSq;
        }
    }

    [Fact]
    public void SoundscapeMathAndSynthesisLoop_DoesNotAllocate()
    {
        var synth = CreateSpitfireSoundscape();
        var frame = MakeFrame(cockpit: true, rpm: 2700, load: 0.82, speedMs: 165.0, g: 4.5, buffet: 0.4, dmg: 0.4, fire: 0.15);
        var remote = new RemoteAircraftAudioState(true, 2600, 0.8, 0.477, 4, 12,
            new Vec3(120, 40, 500), new Vec3(-120, 0, 0));
        const int block = 735;
        const double dt = block / (double)SpitfireSoundscapeSynth.Rate;

        // Warm up JIT.
        for (int n = 0; n < 30; n++)
        {
            synth.SetState(frame, dt);
            synth.SetRemoteAircraft(0, remote, frame, dt);
            synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Hispano20mm, -0.35);
            synth.TriggerAirframeHit(0.3);
            for (int i = 0; i < block; i++)
            {
                synth.Next(out _, out _);
            }
        }

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0.0f;
            for (int n = 0; n < 120; n++)
            {
                double dop = SpitfireAudioMath.ComputeDopplerRatio(
                    frame.AircraftPos, frame.AircraftVel, frame.ListenerPos, frame.ListenerVel, 340.3);
                double att = SpitfireAudioMath.ComputeDistanceAttenuation(50.0 + n);
                var w = SpitfireAudioMath.ComputeWindProfile(165.0, 1.1, 0.5, true);
                synth.SetState(frame with { GearPosition = 0.4 + 0.002 * n, FlapPosition = 0.3 + 0.002 * n }, dt);
                synth.SetRemoteAircraft(0, remote, frame, dt);
                synth.ClearRemoteAircraftFrom(1);
                if ((n & 7) == 0)
                    synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Browning50, +0.50);
                if ((n & 31) == 0)
                    synth.TriggerAirframeHit(-0.6);
                for (int i = 0; i < block; i++)
                {
                    synth.Next(out float l, out float r);
                    sink += l + r;
                }
                sink += (float)(dop + att + w.OpenTurbulenceGain);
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
        bool cockpit = true,
        double rpm = 2500.0,
        double load = 0.70,
        double speedMs = 120.0,
        double g = 1.0,
        double buffet = 0.0,
        double dmg = 0.0,
        double fire = 0.0,
        double canopyOpen = 0.0,
        double gear = 0.0,
        double flap = 0.0) =>
        new(
            Rpm: rpm,
            Load: load,
            ManifoldInHg: 12.0 + 55.0 * load,
            SpeedMs: speedMs,
            AltitudeM: 500.0,
            DensityKgM3: 1.167,
            Mach: speedMs / 338.0,
            CriticalMach: 0.70,
            LoadFactorG: g,
            DynamicPressurePa: 0.5 * 1.167 * speedMs * speedMs,
            BuffetIntensity: buffet,
            EngineDamage: dmg,
            FireIntensity: fire,
            CoolantC: 88.0 + dmg * 35.0,
            Burning: true,
            Feathered: false,
            EngineSeized: false,
            OnGround: false,
            CockpitView: cockpit,
            CanopyOpenFraction: canopyOpen,
            GearPosition: gear,
            FlapPosition: flap,
            ShiftAltitudeM: 3650.0,
            AircraftPos: new Vec3(0.0, 0.0, 500.0),
            AircraftVel: new Vec3(0.0, speedMs, 0.0),
            ListenerPos: new Vec3(24.0, 0.0, 500.0),
            ListenerVel: cockpit ? new Vec3(0.0, speedMs, 0.0) : Vec3.Zero,
            ListenerRight: Vec3.UnitX);
}
