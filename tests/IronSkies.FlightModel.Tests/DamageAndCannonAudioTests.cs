using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game;
using IronSkies.Game.Audio;

namespace IronSkies.FlightModel.Tests;

public sealed class DamageAndCannonAudioTests
{
    private const int BlockSamples = 735;
    private const double BlockDt = BlockSamples / (double)SpitfireSoundscapeSynth.Rate;

    [Fact]
    public void AllNineDamageImpactVoices_AreFiniteDistinctAndFreeOfBellDingTonality()
    {
        var (def, sd) = LoadAircraft("spitfire-mk9");
        var profile = SpitfireAudioMath.BuildFleetProfile(def, sd);

        var kinds = Enum.GetValues<SpitfireAudioMath.DamageImpactKind>();
        Assert.Equal(9, kinds.Length);

        var metrics = new (double SumSq, double Peak, double Sub200Ratio, double Hi1500Ratio, double BellToneRatio)[kinds.Length];
        for (int k = 0; k < kinds.Length; k++)
        {
            float[] mono = RenderSingleImpact(def, sd, in profile, kinds[k], blocks: 32);
            metrics[k] = MeasureImpactMetrics(mono);
            Assert.True(metrics[k].SumSq > 0.25, $"{kinds[k]} produced near-silent output ({metrics[k].SumSq:F4})");
            Assert.True(metrics[k].Peak < 0.96, $"{kinds[k]} clipped ({metrics[k].Peak:F4})");
            // Legacy bell "ding" concentrated >85% of energy in 4 narrow sine lines (385/880/1710/3140 Hz).
            // Physical broadband/damped impacts must stay well below narrowband bell tonality.
            Assert.True(metrics[k].BellToneRatio < 0.28,
                $"{kinds[k]} sounds too tonal/bell-like (legacy bell-line concentration={metrics[k].BellToneRatio:P1})");
        }

        var light = metrics[(int)SpitfireAudioMath.DamageImpactKind.LightBulletHit];
        var heavy = metrics[(int)SpitfireAudioMath.DamageImpactKind.HeavyBulletHit];
        var cannon = metrics[(int)SpitfireAudioMath.DamageImpactKind.CannonShellHit];
        var blast = metrics[(int)SpitfireAudioMath.DamageImpactKind.ExplosionBlast];
        var crunch = metrics[(int)SpitfireAudioMath.DamageImpactKind.GroundCrunch];
        var water = metrics[(int)SpitfireAudioMath.DamageImpactKind.WaterSmash];
        var ullage = metrics[(int)SpitfireAudioMath.DamageImpactKind.FuelUllageBlast];

        // Clear physical differentiation across damage provenance:
        Assert.True(heavy.SumSq > light.SumSq * 1.4, $"Heavy bullet ({heavy.SumSq:F2}) should exceed light ({light.SumSq:F2})");
        Assert.True(cannon.SumSq > heavy.SumSq * 2.5, $"Cannon shell ({cannon.SumSq:F2}) should far exceed heavy bullet ({heavy.SumSq:F2})");
        Assert.True(blast.Sub200Ratio > 0.70, $"ExplosionBlast should be concussive low-end (>70% <200 Hz, got {blast.Sub200Ratio:P1})");
        Assert.True(blast.Hi1500Ratio < 0.08, $"ExplosionBlast must not emit high-pitched ding (>1.5 kHz={blast.Hi1500Ratio:P1})");
        Assert.True(ullage.Sub200Ratio > 0.65, $"FuelUllageBlast should be deep interior whoomp ({ullage.Sub200Ratio:P1} <200 Hz)");
        Assert.True(crunch.SumSq > light.SumSq * 3.0, $"GroundCrunch ({crunch.SumSq:F2}) should sustain heavy scraping energy");
        Assert.True(water.SumSq > light.SumSq * 2.5, $"WaterSmash ({water.SumSq:F2}) should sustain blunt splash energy");

        // Fabric/wood airframe (Fokker Dr.I) produces a darker LightBulletHit than metal-skinned Spitfire.
        var (dr1Def, dr1Sd) = LoadAircraft("fokker-dr1");
        var dr1Prof = SpitfireAudioMath.BuildFleetProfile(dr1Def, dr1Sd);
        Assert.Equal(SpitfireAudioMath.AirframeMaterialKind.FabricWood, dr1Prof.AirframeMaterial);
        Assert.Equal(SpitfireAudioMath.AirframeMaterialKind.MetalSkin, profile.AirframeMaterial);
        var dr1Light = MeasureImpactMetrics(RenderSingleImpact(dr1Def, dr1Sd, in dr1Prof, SpitfireAudioMath.DamageImpactKind.LightBulletHit, blocks: 16));
        Assert.True(dr1Light.Hi1500Ratio < light.Hi1500Ratio,
            $"Fabric/wood bullet hit ({dr1Light.Hi1500Ratio:P1} >1.5k) should be darker than aluminum ({light.Hi1500Ratio:P1})");
    }

    [Fact]
    public void AaaShrapnelPing_IsBroadbandDryPunctureWithoutBellChimes_AndAllocatesZeroBytes()
    {
        var aaa = new AaaAudioSynth();
        aaa.SetListenerContext(cockpitView: true, canopyOpenFraction: 0.0);
        aaa.TriggerShrapnelPing(fragmentCount: 4, normalizedDamage: 0.45, panHint: 0.25);

        int n = AaaAudioSynth.Rate / 2;
        float[] mono = new float[n];
        for (int i = 0; i < n; i++)
        {
            aaa.Next(out float l, out float r);
            Assert.True(float.IsFinite(l) && float.IsFinite(r));
            mono[i] = 0.5f * (l + r);
        }

        var m = MeasureImpactMetrics(mono);
        Assert.True(m.SumSq > 0.5, $"Shrapnel strike should remain clearly audible (sumSq={m.SumSq:F3})");
        Assert.True(m.BellToneRatio < 0.20, $"AAA shrapnel must not ring like metallic bells (tonal={m.BellToneRatio:P1})");

        // Zero-allocation hot path check across all AAA voice types.
        aaa.Clear();
        for (int w = 0; w < 6; w++)
        {
            aaa.TriggerAirburst(new Vec3(120, 0, 10), Vec3.UnitX, 88.0);
            aaa.TriggerShrapnelPing(3, 0.35, -0.2);
            aaa.TriggerGroundHeavyMuzzle(new Vec3(400, 0, -200), Vec3.UnitX, 88.0);
            aaa.TriggerLightGunFire(new Vec3(220, 0, -100), Vec3.UnitX, 37.0);
            for (int i = 0; i < BlockSamples; i++) aaa.Next(out _, out _);
        }

        float sink = 0f;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0f;
            for (int b = 0; b < 40; b++)
            {
                if ((b & 7) == 0)
                {
                    aaa.TriggerAirburst(new Vec3(80, 0, 10), Vec3.UnitX, 105.0);
                    aaa.TriggerShrapnelPing(3, 0.4, 0.15);
                    aaa.TriggerLightGunFire(new Vec3(180, 0, -90), Vec3.UnitX, 20.0);
                }
                for (int i = 0; i < BlockSamples; i++)
                {
                    aaa.Next(out float l, out float r);
                    sink += l + r;
                }
            }
        });
        Assert.True(float.IsFinite(sink));
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void WeaponsCaliberLadder_ScalesMonotonicallyLowerHeavierAndLouder_From7_7mmTo37mm()
    {
        var (def, sd) = LoadAircraft("bf110-g4");
        var profile = SpitfireAudioMath.BuildFleetProfile(def, sd);

        double[] calibers = { 7.7, 12.7, 15.0, 20.0, 23.0, 30.0, 37.0 };
        var results = new (double SumSq, double Low120Sq, double MidRatio, double HiRatio)[calibers.Length];

        for (int c = 0; c < calibers.Length; c++)
        {
            float[] shot = RenderSingleShot(def, sd, in profile, calibers[c], cockpit: false);
            results[c] = MeasureWeaponMetrics(shot);
        }

        // Strict monotonic increase in per-shot total acoustic energy and sub-120 Hz blast energy,
        // and strict monotonic decrease in high-frequency share as bore grows 7.7 -> 37 mm.
        for (int c = 1; c < calibers.Length; c++)
        {
            Assert.True(results[c].SumSq > results[c - 1].SumSq * 1.12,
                $"Expected {calibers[c]}mm energy ({results[c].SumSq:F2}) > {calibers[c - 1]}mm ({results[c - 1].SumSq:F2})");
            Assert.True(results[c].Low120Sq > results[c - 1].Low120Sq * 1.18,
                $"Expected {calibers[c]}mm <120Hz blast ({results[c].Low120Sq:F2}) > {calibers[c - 1]}mm ({results[c - 1].Low120Sq:F2})");
            Assert.True(results[c].HiRatio < results[c - 1].HiRatio,
                $"Expected {calibers[c]}mm >1.2kHz ratio ({results[c].HiRatio:P1}) < {calibers[c - 1]}mm ({results[c - 1].HiRatio:P1})");
        }

        // Cannons (20-37 mm) must remain dramatically heavier than rifle MGs (7.7 mm) AND fill the midband bark.
        Assert.True(results[3].SumSq > results[0].SumSq * 5.0, "20 mm autocannon energy must dwarf 7.7 mm MG");
        Assert.True(results[6].Low120Sq > results[0].Low120Sq * 50.0, "37 mm cannon sub-bass must dwarf 7.7 mm MG");
        Assert.True(results[3].MidRatio > 0.10, $"20 mm cannon must carry midband muzzle bark (got {results[3].MidRatio:P1})");

        // Same monotonic progression on defensive bomber turrets (CrewStationAudio).
        double[] turretCals = { 7.7, 12.7, 20.0, 30.0 };
        var turretMetrics = new (double SumSq, double Low120Sq, double MidRatio, double HiRatio)[turretCals.Length];
        for (int c = 0; c < turretCals.Length; c++)
        {
            float[] shot = RenderTurretShot((float)turretCals[c]);
            turretMetrics[c] = MeasureWeaponMetrics(shot);
            if (c > 0)
            {
                Assert.True(turretMetrics[c].SumSq > turretMetrics[c - 1].SumSq * 1.25,
                    $"Turret {turretCals[c]}mm energy ({turretMetrics[c].SumSq:F2}) must exceed {turretCals[c - 1]}mm ({turretMetrics[c - 1].SumSq:F2})");
                Assert.True(turretMetrics[c].Low120Sq > turretMetrics[c - 1].Low120Sq * 1.50,
                    $"Turret {turretCals[c]}mm low-end ({turretMetrics[c].Low120Sq:F2}) must exceed {turretCals[c - 1]}mm ({turretMetrics[c - 1].Low120Sq:F2})");
            }
        }
    }

    [Fact]
    public void InferWeaponCaliberMm_ResolvesAllSevenFleetCaliberTiers()
    {
        Assert.InRange(SpitfireAudioMath.InferWeaponCaliberMm(".303 Browning Mk II", 0.011), 7.5, 8.0);
        Assert.InRange(SpitfireAudioMath.InferWeaponCaliberMm("7.92 mm MG 17", 0.0115), 7.5, 8.1);
        Assert.InRange(SpitfireAudioMath.InferWeaponCaliberMm(".50 AN/M2 Browning", 0.046), 12.5, 13.1);
        Assert.InRange(SpitfireAudioMath.InferWeaponCaliberMm("13 mm MG 131", 0.036), 12.5, 13.2);
        Assert.InRange(SpitfireAudioMath.InferWeaponCaliberMm("15 mm MG 151/15", 0.072), 14.5, 15.5);
        Assert.InRange(SpitfireAudioMath.InferWeaponCaliberMm("20 mm Hispano Mk II", 0.130), 19.5, 20.5);
        Assert.InRange(SpitfireAudioMath.InferWeaponCaliberMm("23 mm VYa-23", 0.200), 22.5, 23.5);
        Assert.InRange(SpitfireAudioMath.InferWeaponCaliberMm("30 mm MK 108", 0.330), 29.5, 30.5);
        Assert.InRange(SpitfireAudioMath.InferWeaponCaliberMm("M4 37 mm Cannon", 0.608), 36.5, 37.5);
        Assert.InRange(SpitfireAudioMath.InferWeaponCaliberMm("BK 3.7 Cannon", 0.685), 36.5, 37.5);

        Assert.Equal(SpitfireAudioMath.DamageImpactKind.LightBulletHit, SpitfireAudioMath.ClassifyBallisticImpact(7.7, false));
        Assert.Equal(SpitfireAudioMath.DamageImpactKind.HeavyBulletHit, SpitfireAudioMath.ClassifyBallisticImpact(12.7, false));
        Assert.Equal(SpitfireAudioMath.DamageImpactKind.CannonShellHit, SpitfireAudioMath.ClassifyBallisticImpact(20.0, false));
        Assert.Equal(SpitfireAudioMath.DamageImpactKind.CannonShellHit, SpitfireAudioMath.ClassifyBallisticImpact(12.7, true));
    }

    [Fact]
    public void TypedDamageAndCaliberWeaponsLoop_AllocatesZeroBytes()
    {
        var (def, sd) = LoadAircraft("spitfire-mk9");
        var profile = SpitfireAudioMath.BuildFleetProfile(def, sd);
        var synth = new SpitfireSoundscapeSynth(
            sd,
            def.EngineUnits.Select(e => e.PropellerDiameterM).ToArray(),
            def.EngineUnits.Select(e => System.Math.Clamp(e.PositionBody.Y / 13.0, -0.55, 0.55)).ToArray(),
            def.EngineUnits.Select(e => e.MaxRpm).ToArray(),
            in profile,
            roarEnabled: true);
        var crew = new CrewStationAudio();
        crew.SetAcoustics(true, false, -3.0f, 0.0f, 95.0f);
        var frame = MakeSilentFrame(cockpit: true) with { Rpm = 2600.0, Load = 0.72, Burning = true, SpeedMs = 135.0 };

        for (int n = 0; n < 15; n++)
        {
            synth.SetState(frame, BlockDt);
            synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Cannon30mm, 0.2, 1.0, 37.0);
            synth.TriggerDamageImpact((SpitfireAudioMath.DamageImpactKind)(n % 9), -0.3, 1.0);
            crew.PlayCue(GunnerAudioCue.BreechShot, 20.0f, 0.1f);
            for (int i = 0; i < BlockSamples; i++)
            {
                synth.Next(out float l, out float r);
                crew.ProcessSample(ref l, ref r);
            }
        }

        float sink = 0f;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0f;
            for (int n = 0; n < 45; n++)
            {
                synth.SetState(frame, BlockDt);
                if ((n % 5) == 0)
                {
                    double cal = (n % 15) == 0 ? 37.0 : ((n % 10) == 0 ? 20.0 : 7.7);
                    synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Cannon30mm, -0.25, 1.0, cal);
                    crew.PlayCue(GunnerAudioCue.BreechShot, (float)cal, 0.0f);
                }
                if ((n % 5) == 2)
                {
                    synth.TriggerDamageImpact((SpitfireAudioMath.DamageImpactKind)((n / 5) % 9), 0.35, 1.0);
                }
                for (int i = 0; i < BlockSamples; i++)
                {
                    synth.Next(out float l, out float r);
                    crew.ProcessSample(ref l, ref r);
                    sink += l + r;
                }
            }
        });

        Assert.True(float.IsFinite(sink));
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void DamageProvenanceHooks_RecordBlastShockGroundWaterAndHitCaliberWithoutFireFalseTriggers()
    {
        AircraftDefinition def = AircraftLoader.LoadFromDirectory("aircraft/spitfire-mk9");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(def);
        var state = new AirframeDamageState(def.EngineCount);
        state.ConfigureAircraftTopology(def, layout);

        // 1. Blast shrapnel raises BlastShockHit with lateral body offset & strength.
        var rng = new DeterministicRandom(0x186_B1A5u);
        bool blasted = BallisticHitResolver.ApplyBlastShrapnel(
            layout, state, blastPosBody: new Vec3(0.5, 4.2, -1.5),
            explosiveMassKg: 68.0, distanceM: 12.0, radiusM: 45.0, ref rng);
        Assert.True(blasted);
        AirframeDamageEventFlags blastFlags = state.ConsumeAudioEvents();
        Assert.True((blastFlags & AirframeDamageEventFlags.BlastShockHit) != 0);
        Assert.Equal(4.2, state.LastBlastBodyY, precision: 6);
        Assert.InRange(state.LastBlastStrength, 0.35, 1.5);

        // 2. Continuous airborne fire burn ticks do NOT raise impact events (no periodic ding on burn!).
        var burnSim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, altitudeMeters: 1500.0, speedMs: 110.0), FlatGround.Instance);
        burnSim.AirframeDamage.IgniteEngine(0, 0.55, FireClass.EngineOilFuel);
        burnSim.AirframeDamage.ConsumeAudioEvents(); // Clear FireIgnited
        for (int s = 0; s < 30; s++)
        {
            burnSim.Step(Controls.Neutral with { Throttle = 0.65 }, 1.0 / 60.0);
        }
        AirframeDamageEventFlags burnEvents = burnSim.AirframeDamage.ConsumeAudioEvents();
        Assert.Equal(AirframeDamageEventFlags.None,
            burnEvents & (AirframeDamageEventFlags.BlastShockHit
                | AirframeDamageEventFlags.GroundImpactHit
                | AirframeDamageEventFlags.WaterImpactHit));

        // 3. DamageTarget stores caliber and explosive flags per hit in fixed ring buffer (0 B alloc).
        var target = new DamageTarget { AirframeDamage = state, HitboxLayout = layout };
        target.RecordHitPointBody(new Vec3(0.2, -1.4, 0.1), caliberMm: 7.7, isExplosive: false);
        target.RecordHitPointBody(new Vec3(-0.3, 1.8, 0.0), caliberMm: 30.0, isExplosive: true);
        Assert.Equal(2, target.HitPointCount);
        Assert.Equal(7.7, target.HitPointCaliberMm(0), precision: 4);
        Assert.False(target.HitPointExplosive(0));
        Assert.Equal(30.0, target.HitPointCaliberMm(1), precision: 4);
        Assert.True(target.HitPointExplosive(1));

        // 4. Fatal terrain impact raises GroundImpactHit cleanly.
        var diveState = AircraftState.CreateAirborne(def, altitudeMeters: 3.0, speedMs: 85.0);
        diveState.VelocityEnu = new Vec3(0.0, 40.0, -35.0);
        var sim = new AircraftSimulator(def, diveState, FlatGround.Instance);
        for (int i = 0; i < 15 && !sim.Crashed; i++)
        {
            sim.Step(Controls.Neutral, 1.0 / 60.0);
        }
        Assert.True(sim.Crashed);
        Assert.True((sim.AirframeDamage.ConsumeAudioEvents() & AirframeDamageEventFlags.GroundImpactHit) != 0);
    }

    private static (AircraftDefinition Def, EngineSoundData?[] SoundData) LoadAircraft(string id)
    {
        string dir = Path.Combine(AppContext.BaseDirectory, "aircraft", id);
        var def = AircraftLoader.LoadFromDirectory(dir);
        string json = File.ReadAllText(Path.Combine(dir, "aircraft.json"));
        var data = EngineSoundData.Parse(json, def.EngineCount);
        return (def, data);
    }

    private static SpitfireAudioFrameState MakeSilentFrame(bool cockpit) =>
        new(
            Rpm: 0.0, Load: 0.0, ManifoldInHg: 12.0, SpeedMs: 0.0, AltitudeM: 500.0,
            DensityKgM3: 1.167, Mach: 0.0, CriticalMach: 0.70, LoadFactorG: 1.0,
            DynamicPressurePa: 0.0, BuffetIntensity: 0.0, EngineDamage: 0.0, FireIntensity: 0.0,
            CoolantC: 80.0, Burning: false, Feathered: false, EngineSeized: false, OnGround: false,
            CockpitView: cockpit, CanopyOpenFraction: cockpit ? 0.0 : 1.0,
            GearPosition: 0.0, FlapPosition: 0.0, ShiftAltitudeM: 3000.0,
            AircraftPos: Vec3.Zero, AircraftVel: Vec3.Zero, ListenerPos: Vec3.Zero,
            ListenerVel: Vec3.Zero, ListenerRight: Vec3.UnitX);

    private static float[] RenderSingleImpact(
        AircraftDefinition def,
        EngineSoundData?[] sd,
        in SpitfireAudioMath.FleetSoundscapeProfile profile,
        SpitfireAudioMath.DamageImpactKind kind,
        int blocks)
    {
        var synth = new SpitfireSoundscapeSynth(
            sd,
            def.EngineUnits.Select(e => e.PropellerDiameterM).ToArray(),
            def.EngineUnits.Select(e => System.Math.Clamp(e.PositionBody.Y / 13.0, -0.55, 0.55)).ToArray(),
            def.EngineUnits.Select(e => e.MaxRpm).ToArray(),
            in profile,
            roarEnabled: true);
        var frame = MakeSilentFrame(cockpit: true);
        for (int b = 0; b < 8; b++)
        {
            synth.SetState(frame, BlockDt);
            for (int i = 0; i < BlockSamples; i++) synth.Next(out _, out _);
        }
        synth.TriggerDamageImpact(kind, 0.0, 1.0);
        var mono = new float[blocks * BlockSamples];
        int idx = 0;
        for (int b = 0; b < blocks; b++)
        {
            synth.SetState(frame, BlockDt);
            for (int i = 0; i < BlockSamples; i++)
            {
                synth.Next(out float l, out float r);
                mono[idx++] = 0.5f * (l + r);
            }
        }
        return mono;
    }

    private static float[] RenderSingleShot(
        AircraftDefinition def,
        EngineSoundData?[] sd,
        in SpitfireAudioMath.FleetSoundscapeProfile profile,
        double caliberMm,
        bool cockpit)
    {
        var synth = new SpitfireSoundscapeSynth(
            sd,
            def.EngineUnits.Select(e => e.PropellerDiameterM).ToArray(),
            def.EngineUnits.Select(e => System.Math.Clamp(e.PositionBody.Y / 13.0, -0.55, 0.55)).ToArray(),
            def.EngineUnits.Select(e => e.MaxRpm).ToArray(),
            in profile,
            roarEnabled: true);
        var frame = MakeSilentFrame(cockpit);
        for (int b = 0; b < 8; b++)
        {
            synth.SetState(frame, BlockDt);
            for (int i = 0; i < BlockSamples; i++) synth.Next(out _, out _);
        }
        var calEnum = caliberMm >= 28.0 ? SpitfireAudioMath.GunCalibre.Cannon30mm
            : caliberMm >= 15.0 ? SpitfireAudioMath.GunCalibre.Hispano20mm
            : caliberMm >= 10.5 ? SpitfireAudioMath.GunCalibre.Browning50
            : SpitfireAudioMath.GunCalibre.Browning303;
        synth.TriggerGunShot(calEnum, 0.0, 1.0, caliberMm);

        const int blocks = 24;
        var mono = new float[blocks * BlockSamples];
        int idx = 0;
        for (int b = 0; b < blocks; b++)
        {
            synth.SetState(frame, BlockDt);
            for (int i = 0; i < BlockSamples; i++)
            {
                synth.Next(out float l, out float r);
                mono[idx++] = 0.5f * (l + r);
            }
        }
        return mono;
    }

    private static float[] RenderTurretShot(float caliberMm)
    {
        var crew = new CrewStationAudio();
        crew.SetAcoustics(true, false, -3.0f, 0.0f, 0.0f);
        crew.PlayCue(GunnerAudioCue.BreechShot, caliberMm, 0.0f);
        int n = 22 * BlockSamples;
        var mono = new float[n];
        for (int i = 0; i < n; i++)
        {
            float l = 0f, r = 0f;
            crew.ProcessSample(ref l, ref r);
            mono[i] = 0.5f * (l + r);
        }
        return mono;
    }

    private static (double SumSq, double Peak, double Sub200Ratio, double Hi1500Ratio, double BellToneRatio) MeasureImpactMetrics(float[] mono)
    {
        double a200 = SpitfireAudioMath.OnePoleAlpha(200.0);
        double aHp1500 = 1.0 / (1.0 + System.Math.Tau * 1500.0 / SpitfireSoundscapeSynth.Rate);
        double lp1 = 0, lp2 = 0, prevX = 0, hp1 = 0, prevHp1 = 0, hp2 = 0;
        double sumSq = 0, subSq = 0, hiSq = 0, peak = 0;

        for (int i = 0; i < mono.Length; i++)
        {
            double x = mono[i];
            double ax = System.Math.Abs(x);
            if (ax > peak) peak = ax;
            sumSq += x * x;

            lp1 += a200 * (x - lp1);
            lp2 += a200 * (lp1 - lp2);
            subSq += lp2 * lp2;

            hp1 = aHp1500 * (hp1 + x - prevX);
            prevX = x;
            hp2 = aHp1500 * (hp2 + hp1 - prevHp1);
            prevHp1 = hp1;
            hiSq += hp2 * hp2;
        }

        // Check peak single-frequency concentration across legacy bell bands (350..3600 Hz)
        // using coarse Goertzel probes: pure ringing bells concentrate massive coherent energy
        // in narrow bins whereas dry broadband punctures spread energy across the whole spectrum.
        double maxTonePower = 0.0;
        double[] probeHz = { 385, 440, 620, 880, 1150, 1450, 1710, 2200, 2750, 3140 };
        for (int p = 0; p < probeHz.Length; p++)
        {
            double re = 0, im = 0;
            double w = System.Math.Tau * probeHz[p] / SpitfireSoundscapeSynth.Rate;
            for (int i = 0; i < mono.Length; i++)
            {
                re += mono[i] * System.Math.Cos(w * i);
                im += mono[i] * System.Math.Sin(w * i);
            }
            double toneEnergy = 2.0 * (re * re + im * im) / mono.Length;
            if (toneEnergy > maxTonePower) maxTonePower = toneEnergy;
        }

        double denom = System.Math.Max(1e-12, sumSq);
        return (sumSq, peak, subSq / denom, hiSq / denom, maxTonePower / denom);
    }

    private static (double SumSq, double Low120Sq, double MidRatio, double HiRatio) MeasureWeaponMetrics(float[] mono)
    {
        double a120 = SpitfireAudioMath.OnePoleAlpha(120.0);
        double a1200 = SpitfireAudioMath.OnePoleAlpha(1200.0);
        double aHp250 = 1.0 / (1.0 + System.Math.Tau * 250.0 / SpitfireSoundscapeSynth.Rate);
        double aHp1200 = 1.0 / (1.0 + System.Math.Tau * 1200.0 / SpitfireSoundscapeSynth.Rate);
        double l1 = 0, l2 = 0, mLp = 0, mPrev = 0, mHp = 0, hPrev = 0, h1 = 0, hPrev1 = 0, h2 = 0;
        double sumSq = 0, lowSq = 0, midSq = 0, hiSq = 0;

        for (int i = 0; i < mono.Length; i++)
        {
            double x = mono[i];
            sumSq += x * x;

            l1 += a120 * (x - l1);
            l2 += a120 * (l1 - l2);
            lowSq += l2 * l2;

            mLp += a1200 * (x - mLp);
            mHp = aHp250 * (mHp + mLp - mPrev);
            mPrev = mLp;
            midSq += mHp * mHp;

            h1 = aHp1200 * (h1 + x - hPrev);
            hPrev = x;
            h2 = aHp1200 * (h2 + h1 - hPrev1);
            hPrev1 = h1;
            hiSq += h2 * h2;
        }

        double denom = System.Math.Max(1e-12, sumSq);
        return (sumSq, lowSq, midSq / denom, hiSq / denom);
    }
}
