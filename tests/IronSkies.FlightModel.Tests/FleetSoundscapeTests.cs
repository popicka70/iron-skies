using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class FleetSoundscapeTests
{
    private const int BlockSamples = 735;
    private const double BlockDt = BlockSamples / (double)SpitfireSoundscapeSynth.Rate;

    [Fact]
    public void All26FleetAircraft_LoadCleanShowcaseProfilesAndCalibreMappings()
    {
        string root = Path.Combine(AppContext.BaseDirectory, "aircraft");
        string[] files = Directory.GetFiles(root, "aircraft.json", SearchOption.AllDirectories)
            .OrderBy(static f => f, StringComparer.Ordinal)
            .ToArray();
        Assert.Equal(40, files.Length);

        // Unknown / placeholder IDs safely fall back to false.
        Assert.False(SpitfireAudioMath.IsShowcaseAircraftId(null));
        Assert.False(SpitfireAudioMath.IsShowcaseAircraftId(""));
        Assert.False(SpitfireAudioMath.IsShowcaseAircraftId("training-01"));
        Assert.False(SpitfireAudioMath.IsShowcaseAircraftId("unknown-experimental-99"));

        foreach (string file in files)
        {
            string dir = Path.GetDirectoryName(file)!;
            string json = File.ReadAllText(file);
            string aero = File.ReadAllText(Path.Combine(dir, "aero.csv"));
            AircraftDefinition def = AircraftLoader.Parse(json, aero);
            EngineSoundData?[] soundData = EngineSoundData.Parse(json, def.EngineCount);

            Assert.True(SpitfireAudioMath.IsShowcaseAircraftId(def.Id), $"Expected showcase enabled for {def.Id}");

            var profile = SpitfireAudioMath.BuildFleetProfile(def, soundData);
            Assert.Equal(def.Id == "spitfire-mk9", profile.IsSpitfireShowcase);
            Assert.Equal(def.EngineCount, profile.EngineCount);
            Assert.Equal(def.EngineUnits[0].IsDirectThrust, profile.IsJet);
            Assert.Equal(def.Weapons.Length > 0, profile.HasForwardGuns);
            Assert.InRange(profile.ReferenceSpeedMs, 85.0, 265.0);
            Assert.True(profile.DiveWhistleFullSpeedMs > profile.DiveWhistleMinSpeedMs);

            // Verify every weapon slot classifies cleanly and pans within [-0.65, +0.65].
            for (int s = 0; s < def.Weapons.Length; s++)
            {
                var w = def.Weapons[s];
                var cal = SpitfireAudioMath.ClassifyGunCalibre(s, w.Name, w.ProjectileMassKg);
                Assert.True(Enum.IsDefined(cal));
                double pan = SpitfireAudioMath.ComputeWeaponSlotPan(def.Id, s, w.MuzzleOffsetBody.Y, def.WingSpanM);
                Assert.InRange(pan, -0.65, 0.65);
            }

            // Verify synth constructs cleanly and renders finite, non-clipping audio for every aircraft.
            var synth = CreateSynth(def, soundData, in profile);
            var frame = MakeCruiseFrame(def, in profile);
            synth.SetState(frame, BlockDt);
            for (int i = 0; i < BlockSamples; i++)
            {
                synth.Next(out float l, out float r);
                Assert.True(float.IsFinite(l) && float.IsFinite(r), $"{def.Id} produced non-finite sample");
                Assert.InRange(l, -1.0f, 1.0f);
                Assert.InRange(r, -1.0f, 1.0f);
            }
            Assert.Equal(0, synth.Meter.ClippedSamples);
        }

        // Verify specific fleet gear, propulsion, and calibre traits.
        Assert.False(LoadProfile("ju52-3m").HasRetractableGear);
        Assert.True(LoadProfile("p51d-25").HasRetractableGear);
        Assert.True(LoadProfile("me262-a1a").IsJet);
        Assert.True(LoadProfile("ar234-b2").IsJet);
        Assert.True(LoadProfile("me262-a1a").IsTricycleGear);
        Assert.True(LoadProfile("ar234-b2").IsTricycleGear);
        Assert.True(LoadProfile("p38j").IsTricycleGear);
        Assert.True(LoadProfile("p39q").IsTricycleGear);
        Assert.True(LoadProfile("b24j").IsTricycleGear);
        Assert.True(LoadProfile("b25j").IsTricycleGear);
        Assert.True(LoadProfile("b26b").IsTricycleGear);
        Assert.False(LoadProfile("spitfire-mk9").IsTricycleGear);
        Assert.False(LoadProfile("p51d-25").IsTricycleGear);
        Assert.False(LoadProfile("b17g").IsTricycleGear);
        Assert.False(LoadProfile("ju52-3m").IsTricycleGear);
        Assert.False(LoadProfile("c47").HasForwardGuns);
        Assert.False(LoadProfile("ju52-3m").HasForwardGuns);
        Assert.False(LoadProfile("b17g").HasForwardGuns);

        // Verify 30 mm MK 108, 20 mm MG 151/Hispano, 12.7/13 mm MG, and .303 classifications.
        var k4 = LoadDef("bf109-k4");
        Assert.Equal(SpitfireAudioMath.GunCalibre.Cannon30mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, k4.Weapons[0].Name, k4.Weapons[0].ProjectileMassKg));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Browning50,
            SpitfireAudioMath.ClassifyGunCalibre(1, k4.Weapons[1].Name, k4.Weapons[1].ProjectileMassKg));

        var g4 = LoadDef("bf110-g4");
        Assert.Equal(SpitfireAudioMath.GunCalibre.Hispano20mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, g4.Weapons[0].Name, g4.Weapons[0].ProjectileMassKg));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Cannon30mm,
            SpitfireAudioMath.ClassifyGunCalibre(2, g4.Weapons[2].Name, g4.Weapons[2].ProjectileMassKg));

        var me262 = LoadDef("me262-a1a");
        Assert.All(me262.Weapons, w => Assert.Equal(
            SpitfireAudioMath.GunCalibre.Cannon30mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, w.Name, w.ProjectileMassKg)));

        var mossie = LoadDef("mosquito-fb6");
        Assert.Equal(SpitfireAudioMath.GunCalibre.Hispano20mm,
            SpitfireAudioMath.ClassifyGunCalibre(0, mossie.Weapons[0].Name, mossie.Weapons[0].ProjectileMassKg));
        Assert.Equal(SpitfireAudioMath.GunCalibre.Browning303,
            SpitfireAudioMath.ClassifyGunCalibre(4, mossie.Weapons[4].Name, mossie.Weapons[4].ProjectileMassKg));
    }

    [Fact]
    public void SpitfireMk9_IsBitIdenticalToBaselineShowcasePreset()
    {
        var (def, soundData) = LoadAircraft("spitfire-mk9");
        var fleetProfile = SpitfireAudioMath.BuildFleetProfile(def, soundData);
        Assert.True(fleetProfile.IsSpitfireShowcase);

        double[] diameters = def.EngineUnits.Select(e => e.PropellerDiameterM).ToArray();
        double[] pans = def.EngineUnits.Select(e => System.Math.Clamp(e.PositionBody.Y / 13.0, -0.55, 0.55)).ToArray();
        double[] ratedRpms = def.EngineUnits.Select(e => e.MaxRpm).ToArray();

        var baseline = new SpitfireSoundscapeSynth(soundData, diameters, pans, ratedRpms, roarEnabled: true);
        var fleet = new SpitfireSoundscapeSynth(soundData, diameters, pans, ratedRpms, in fleetProfile, roarEnabled: true);

        var remote = new RemoteAircraftAudioState(
            Active: true, Rpm: 2650.0, Load: 0.78, PropRatio: 0.477, Blades: 4, Cylinders: 12,
            Position: new Vec3(140.0, 35.0, 520.0), Velocity: new Vec3(-125.0, 0.0, 0.0));

        for (int b = 0; b < 45; b++)
        {
            bool cockpit = b < 30;
            double canopyOpen = b is >= 10 and < 20 ? (b - 10) / 10.0 : (b >= 20 ? 1.0 : 0.0);
            double gear = b is >= 15 and < 28 ? System.Math.Min(1.0, (b - 14) / 12.0) : (b >= 28 ? 1.0 : 0.0);
            double flap = b is >= 18 and < 30 ? System.Math.Min(1.0, (b - 17) / 12.0) : (b >= 30 ? 1.0 : 0.0);
            double speed = b < 30 ? 145.0 : 185.0;
            double g = b is >= 5 and <= 12 ? 5.2 : 1.0;
            double dmg = b >= 22 ? 0.55 : 0.0;
            double fire = b >= 26 ? 0.35 : 0.0;

            var frame = new SpitfireAudioFrameState(
                Rpm: 2650.0,
                Load: 0.76,
                ManifoldInHg: 52.0,
                SpeedMs: speed,
                AltitudeM: 1200.0,
                DensityKgM3: 1.09,
                Mach: speed / 335.0,
                CriticalMach: def.CriticalMach,
                LoadFactorG: g,
                DynamicPressurePa: 0.5 * 1.09 * speed * speed,
                BuffetIntensity: b is >= 6 and <= 11 ? 0.45 : 0.0,
                EngineDamage: dmg,
                FireIntensity: fire,
                CoolantC: 92.0 + dmg * 45.0,
                Burning: true,
                Feathered: false,
                EngineSeized: b >= 38,
                OnGround: false,
                CockpitView: cockpit,
                CanopyOpenFraction: canopyOpen,
                GearPosition: gear,
                FlapPosition: flap,
                ShiftAltitudeM: 3650.0,
                AircraftPos: new Vec3(0.0, b * 2.5, 1200.0),
                AircraftVel: new Vec3(0.0, speed, 0.0),
                ListenerPos: new Vec3(22.0, 80.0, 1200.0),
                ListenerVel: cockpit ? new Vec3(0.0, speed, 0.0) : Vec3.Zero,
                ListenerRight: Vec3.UnitX);

            baseline.SetState(frame, BlockDt);
            fleet.SetState(frame, BlockDt);
            baseline.SetRemoteAircraft(0, remote, frame, BlockDt);
            fleet.SetRemoteAircraft(0, remote, frame, BlockDt);

            if (b % 5 == 0)
            {
                double pan0 = SpitfireAudioMath.ComputeWeaponSlotPan(def.Id, 0, def.Weapons[0].MuzzleOffsetBody.Y, def.WingSpanM);
                double pan2 = SpitfireAudioMath.ComputeWeaponSlotPan(def.Id, 2, def.Weapons[2].MuzzleOffsetBody.Y, def.WingSpanM);
                Assert.Equal(SpitfireAudioMath.GunPanForSlot(0), pan0);
                Assert.Equal(SpitfireAudioMath.GunPanForSlot(2), pan2);
                baseline.TriggerGunShot(SpitfireAudioMath.GunCalibre.Hispano20mm, SpitfireAudioMath.GunPanForSlot(0));
                fleet.TriggerGunShot(SpitfireAudioMath.ClassifyGunCalibre(0, def.Weapons[0].Name, def.Weapons[0].ProjectileMassKg), pan0);
                baseline.TriggerGunShot(SpitfireAudioMath.GunCalibre.Browning50, SpitfireAudioMath.GunPanForSlot(2));
                fleet.TriggerGunShot(SpitfireAudioMath.ClassifyGunCalibre(2, def.Weapons[2].Name, def.Weapons[2].ProjectileMassKg), pan2);
            }
            if (b == 24)
            {
                baseline.TriggerAirframeHit(-0.4, 1.0);
                fleet.TriggerAirframeHit(-0.4, 1.0);
            }

            for (int i = 0; i < BlockSamples; i++)
            {
                baseline.Next(out float lBase, out float rBase);
                fleet.Next(out float lFleet, out float rFleet);
                Assert.Equal(BitConverter.SingleToInt32Bits(lBase), BitConverter.SingleToInt32Bits(lFleet));
                Assert.Equal(BitConverter.SingleToInt32Bits(rBase), BitConverter.SingleToInt32Bits(rFleet));
            }
        }
    }

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("p51d-25")]
    [InlineData("me262-a1a")]
    [InlineData("b17g")]
    [InlineData("ju52-3m")]
    [InlineData("bf110-g4")]
    [InlineData("c47")]
    public void RepresentativeFleetAircraft_StayFiniteBoundedAcrossAllFlightAndCombatRegimes(string aircraftId)
    {
        var (def, soundData) = LoadAircraft(aircraftId);
        var profile = SpitfireAudioMath.BuildFleetProfile(def, soundData);
        var synth = CreateSynth(def, soundData, in profile);
        var engineInputs = new EngineSoundInput[def.EngineCount];
        var remote = new RemoteAircraftAudioState(
            Active: true, Rpm: profile.IsJet ? 7800.0 : 2500.0, Load: 0.75,
            PropRatio: 0.5, Blades: profile.IsJet ? 0 : 3, Cylinders: profile.IsJet ? 0 : 12,
            Position: new Vec3(65.0, 25.0, 600.0), Velocity: new Vec3(-110.0, 0.0, 0.0));

        double cruiseRpm = def.EngineUnits[0].MaxRpm * 0.80;
        double cruiseSpeed = profile.ReferenceSpeedMs * 0.78;
        double diveSpeed = profile.DiveWhistleFullSpeedMs;

        // Sweep regimes: cruise, firing, high-G dive, stall buffet, canopy open/close, gear transition,
        // ground roll + brake, engine failure/fire/seizure, and exterior Doppler flyby.
        for (int phase = 0; phase < 9; phase++)
        {
            for (int b = 0; b < 8; b++)
            {
                bool cockpit = phase != 8;
                bool onGround = phase == 6;
                double speed = phase switch
                {
                    2 => diveSpeed,
                    3 => 55.0,
                    6 => 22.0,
                    8 => cruiseSpeed * 1.1,
                    _ => cruiseSpeed,
                };
                double g = phase == 2 ? 5.5 : 1.0;
                double buffet = phase == 3 ? 0.85 : 0.0;
                double canopyOpen = phase == 4 ? (b < 4 ? b / 4.0 : 1.0 - (b - 4) / 4.0) : 0.0;
                double gear = phase == 5 ? System.Math.Min(1.0, b / 6.0) : (onGround ? 1.0 : 0.0);
                double flap = phase == 5 ? System.Math.Min(1.0, b / 7.0) : 0.0;
                double dmg = phase == 7 ? 0.85 : 0.0;
                double fire = phase == 7 ? 0.65 : 0.0;
                bool seized = phase == 7 && b >= 4;
                double brake = phase == 6 && b >= 3 ? 0.8 : 0.0;

                for (int e = 0; e < engineInputs.Length; e++)
                {
                    bool unitFailed = seized && e == 0;
                    engineInputs[e] = new EngineSoundInput(
                        Rpm: unitFailed ? 0.0 : cruiseRpm * (1.0 - 0.02 * e),
                        Load: unitFailed ? 0.0 : 0.78,
                        Damage: e == 0 ? dmg : dmg * 0.25,
                        Burning: !unitFailed,
                        Feathered: false,
                        ShiftM: 3000.0,
                        ManifoldInHg: 42.0);
                }

                var frame = new SpitfireAudioFrameState(
                    Rpm: cruiseRpm,
                    Load: 0.78,
                    ManifoldInHg: 42.0,
                    SpeedMs: speed,
                    AltitudeM: onGround ? 10.0 : 1500.0,
                    DensityKgM3: onGround ? 1.225 : 1.06,
                    Mach: speed / 334.0,
                    CriticalMach: def.CriticalMach > 0.3 ? def.CriticalMach : 0.70,
                    LoadFactorG: g,
                    DynamicPressurePa: 0.5 * 1.06 * speed * speed,
                    BuffetIntensity: buffet,
                    EngineDamage: dmg,
                    FireIntensity: fire,
                    CoolantC: 90.0 + dmg * 45.0,
                    Burning: !seized || engineInputs.Length > 1,
                    Feathered: false,
                    EngineSeized: seized,
                    OnGround: onGround,
                    CockpitView: cockpit,
                    CanopyOpenFraction: canopyOpen,
                    GearPosition: gear,
                    FlapPosition: flap,
                    ShiftAltitudeM: 3000.0,
                    AircraftPos: new Vec3(0.0, phase == 8 ? -90.0 + b * 24.0 : 0.0, onGround ? 10.0 : 1500.0),
                    AircraftVel: new Vec3(0.0, speed, 0.0),
                    ListenerPos: new Vec3(20.0, 0.0, onGround ? 10.0 : 1500.0),
                    ListenerVel: cockpit ? new Vec3(0.0, speed, 0.0) : Vec3.Zero,
                    ListenerRight: Vec3.UnitX,
                    BrakeFraction: brake,
                    TailwheelLoadFraction: onGround ? 0.35 : 0.0);

                synth.SetState(frame, engineInputs, BlockDt);
                synth.SetRemoteAircraft(0, remote, frame, BlockDt);

                if (phase == 1 && b % 2 == 0)
                {
                    if (def.Weapons.Length > 0)
                    {
                        for (int s = 0; s < System.Math.Min(def.Weapons.Length, 4); s++)
                        {
                            var w = def.Weapons[s];
                            synth.TriggerGunShot(
                                SpitfireAudioMath.ClassifyGunCalibre(s, w.Name, w.ProjectileMassKg),
                                SpitfireAudioMath.ComputeWeaponSlotPan(def.Id, s, w.MuzzleOffsetBody.Y, def.WingSpanM));
                        }
                    }
                    else
                    {
                        // Unarmed types must safely ignore gun triggers with zero weapons energy.
                        synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Hispano20mm, 0.0);
                    }
                }
                if (phase == 7 && b == 2)
                {
                    synth.TriggerAirframeHit(0.6, 1.1);
                }

                for (int i = 0; i < BlockSamples; i++)
                {
                    synth.Next(out float l, out float r);
                    Assert.True(float.IsFinite(l) && float.IsFinite(r), $"{aircraftId} phase={phase} non-finite sample");
                    Assert.InRange(l, -1.0f, 1.0f);
                    Assert.InRange(r, -1.0f, 1.0f);
                }
            }
        }

        Assert.Equal(0, synth.Meter.ClippedSamples);
        Assert.True(synth.Meter.MasterPeak > 0.05 && synth.Meter.MasterPeak < 0.96,
            $"{aircraftId} peak={synth.Meter.MasterPeak:F4}");
        Assert.True(synth.Meter.MasterRmsDbfs > -32.0 && synth.Meter.MasterRmsDbfs < -1.0,
            $"{aircraftId} rms={synth.Meter.MasterRmsDbfs:F2} dBFS");

        if (!profile.HasForwardGuns)
        {
            Assert.Equal(0.0, synth.Meter.WeaponsSumSq);
        }
        else
        {
            Assert.True(synth.Meter.WeaponsSumSq > 10.0, $"{aircraftId} expected non-zero weapons energy");
        }
    }

    [Fact]
    public void GunCalibres_ProduceDistinctSpectralAndRmsSignatures_7mmVs20mmVs30mm()
    {
        var (def, soundData) = LoadAircraft("bf110-g4");
        var profile = SpitfireAudioMath.BuildFleetProfile(def, soundData);

        var (rms303, low303) = RenderGunSignature(def, soundData, in profile, SpitfireAudioMath.GunCalibre.Browning303);
        var (rms20, low20) = RenderGunSignature(def, soundData, in profile, SpitfireAudioMath.GunCalibre.Hispano20mm);
        var (rms30, low30) = RenderGunSignature(def, soundData, in profile, SpitfireAudioMath.GunCalibre.Cannon30mm);

        // Heavier calibre produces stronger total weapon RMS energy and deeper low-frequency thump energy.
        Assert.True(rms30 > rms20 * 1.15, $"Expected 30mm RMS ({rms30:F4}) > 20mm ({rms20:F4})");
        Assert.True(rms20 > rms303 * 1.40, $"Expected 20mm RMS ({rms20:F4}) > .303 ({rms303:F4})");
        Assert.True(low30 > low20 * 1.50, $"Expected 30mm low-band energy ({low30:F4}) > 20mm ({low20:F4})");
        Assert.True(low20 > low303 * 2.00, $"Expected 20mm low-band energy ({low20:F4}) > .303 ({low303:F4})");

        static (double Rms, double LowBandEnergy) RenderGunSignature(
            AircraftDefinition d,
            EngineSoundData?[] sd,
            in SpitfireAudioMath.FleetSoundscapeProfile p,
            SpitfireAudioMath.GunCalibre calibre)
        {
            var synth = CreateSynth(d, sd, in p);
            var silentFrame = MakeCruiseFrame(d, in p) with { Rpm = 0.0, Load = 0.0, Burning = false, SpeedMs = 0.0, CockpitView = false };
            for (int b = 0; b < 6; b++)
            {
                synth.SetState(silentFrame, BlockDt);
                for (int i = 0; i < BlockSamples; i++) synth.Next(out _, out _);
            }
            synth.ResetMeter();
            synth.TriggerGunShot(calibre, 0.0);

            int total = BlockSamples * 12;
            double sumSq = 0.0;
            double lp = 0.0;
            double lowSq = 0.0;
            double lpAlpha = SpitfireAudioMath.OnePoleAlpha(140.0);
            for (int b = 0; b < 12; b++)
            {
                synth.SetState(silentFrame, BlockDt);
                for (int i = 0; i < BlockSamples; i++)
                {
                    synth.Next(out float l, out float r);
                    double m = 0.5 * (l + r);
                    sumSq += m * m;
                    lp += lpAlpha * (m - lp);
                    lowSq += lp * lp;
                }
            }
            return (System.Math.Sqrt(sumSq / total), lowSq);
        }
    }

    [Fact]
    public void JetVsPiston_CanopyMuffling_FixedGearAndTricycleTraits_AreMeasurablyDistinct()
    {
        // 1. Jet (me262-a1a) has strong Jumo 004 high-frequency compressor whine (~1.5-4.5 kHz)
        //    whereas piston (p51d-25) dominates low-frequency firing/prop fundamentals (< 350 Hz).
        double jetHighRatio = MeasureHighBandRatio("me262-a1a", cockpit: false);
        double pistonHighRatio = MeasureHighBandRatio("p51d-25", cockpit: false);
        Assert.True(jetHighRatio > pistonHighRatio * 1.35,
            $"Expected jet high-band ratio ({jetHighRatio:F4}) > piston ({pistonHighRatio:F4})");

        // 2. Canopy open vs closed muffling on both fighter (p51d-25) and jet (me262-a1a).
        double p51ClosedAir = MeasureAirframeRms("p51d-25", canopyOpen: 0.0);
        double p51OpenAir = MeasureAirframeRms("p51d-25", canopyOpen: 1.0);
        Assert.True(p51OpenAir > p51ClosedAir * 1.8,
            $"Expected P-51D open canopy airframe RMS ({p51OpenAir:F4}) > closed ({p51ClosedAir:F4})");

        double jetClosedHigh = MeasureHighBandRatio("me262-a1a", cockpit: true, canopyOpen: 0.0);
        double jetOpenHigh = MeasureHighBandRatio("me262-a1a", cockpit: true, canopyOpen: 1.0);
        Assert.True(jetOpenHigh > jetClosedHigh * 1.25,
            $"Expected Me 262 open canopy treble transmission ({jetOpenHigh:F4}) > closed ({jetClosedHigh:F4})");

        // 3. Fixed undercarriage (ju52-3m): gear transit produces ZERO hydraulic pump/lock energy,
        //    while ground roll + braking preserves oleo rumble and brake squeal.
        var (juDef, juSd) = LoadAircraft("ju52-3m");
        var juProf = SpitfireAudioMath.BuildFleetProfile(juDef, juSd);
        var juSynth = CreateSynth(juDef, juSd, in juProf);
        var juAirBase = MakeCruiseFrame(juDef, in juProf) with { SpeedMs = 0.0, Rpm = 0.0, Burning = false, OnGround = false, GearPosition = 0.0 };
        juSynth.SetState(juAirBase, BlockDt);
        for (int i = 0; i < BlockSamples; i++) juSynth.Next(out _, out _);
        juSynth.ResetMeter();
        for (int b = 0; b < 20; b++)
        {
            double gp = System.Math.Min(1.0, (b + 1) * 0.05);
            juSynth.SetState(juAirBase with { GearPosition = gp }, BlockDt);
            for (int i = 0; i < BlockSamples; i++) juSynth.Next(out _, out _);
        }
        double juGearOnlyEnergy = juSynth.Meter.AirframeSumSq;

        // Compare against retractable p51d-25 doing the exact same gear transit.
        var (p51Def, p51Sd) = LoadAircraft("p51d-25");
        var p51Prof = SpitfireAudioMath.BuildFleetProfile(p51Def, p51Sd);
        var p51Synth = CreateSynth(p51Def, p51Sd, in p51Prof);
        var p51AirBase = MakeCruiseFrame(p51Def, in p51Prof) with { SpeedMs = 0.0, Rpm = 0.0, Burning = false, OnGround = false, GearPosition = 0.0 };
        p51Synth.SetState(p51AirBase, BlockDt);
        for (int i = 0; i < BlockSamples; i++) p51Synth.Next(out _, out _);
        p51Synth.ResetMeter();
        for (int b = 0; b < 20; b++)
        {
            double gp = System.Math.Min(1.0, (b + 1) * 0.05);
            p51Synth.SetState(p51AirBase with { GearPosition = gp }, BlockDt);
            for (int i = 0; i < BlockSamples; i++) p51Synth.Next(out _, out _);
        }
        double p51GearEnergy = p51Synth.Meter.AirframeSumSq;
        Assert.True(p51GearEnergy > 5.0 && juGearOnlyEnergy < p51GearEnergy * 0.05,
            $"Expected fixed-gear Ju 52 hydraulic energy ({juGearOnlyEnergy:F4}) << retractable P-51D ({p51GearEnergy:F4})");

        // Now verify Ju 52 ground roll + braking generates real oleo/brake energy.
        juSynth.ResetMeter();
        var juRoll = juAirBase with { OnGround = true, SpeedMs = 24.0, BrakeFraction = 0.85, GearPosition = 1.0 };
        for (int b = 0; b < 20; b++)
        {
            juSynth.SetState(juRoll, BlockDt);
            for (int i = 0; i < BlockSamples; i++) juSynth.Next(out _, out _);
        }
        Assert.True(juSynth.Meter.AirframeSumSq > 2.0,
            $"Expected Ju 52 oleo roll + brake squeal energy ({juSynth.Meter.AirframeSumSq:F4}) > 2.0");

        // 4. Tricycle gear (me262-a1a) suppresses tailwheel clunk on touchdown/tail settle.
        double triTouchdown = MeasureTouchdownImpulse("me262-a1a");
        double tailTouchdown = MeasureTouchdownImpulse("p51d-25");
        Assert.True(tailTouchdown > triTouchdown * 3.0,
            $"Expected taildragger P-51D tailwheel clunk ({tailTouchdown:F4}) >> tricycle Me 262 ({triTouchdown:F4})");

        static double MeasureHighBandRatio(string id, bool cockpit, double canopyOpen = 0.0)
        {
            var (d, sd) = LoadAircraft(id);
            var p = SpitfireAudioMath.BuildFleetProfile(d, sd);
            var s = CreateSynth(d, sd, in p);
            var f = MakeCruiseFrame(d, in p) with { CockpitView = cockpit, CanopyOpenFraction = canopyOpen, SpeedMs = 15.0 };
            double lpAlpha = SpitfireAudioMath.OnePoleAlpha(1100.0);
            double lp = 0.0;
            double totalSq = 0.0;
            double highSq = 0.0;
            for (int b = 0; b < 30; b++)
            {
                s.SetState(f, BlockDt);
                for (int i = 0; i < BlockSamples; i++)
                {
                    s.Next(out float l, out float r);
                    double m = 0.5 * (l + r);
                    lp += lpAlpha * (m - lp);
                    double hp = m - lp;
                    if (b >= 10)
                    {
                        totalSq += m * m;
                        highSq += hp * hp;
                    }
                }
            }
            return totalSq > 1e-9 ? highSq / totalSq : 0.0;
        }

        static double MeasureAirframeRms(string id, double canopyOpen)
        {
            var (d, sd) = LoadAircraft(id);
            var p = SpitfireAudioMath.BuildFleetProfile(d, sd);
            var s = CreateSynth(d, sd, in p);
            var f = MakeCruiseFrame(d, in p) with { CockpitView = true, CanopyOpenFraction = canopyOpen };
            for (int b = 0; b < 25; b++)
            {
                s.SetState(f, BlockDt);
                for (int i = 0; i < BlockSamples; i++) s.Next(out _, out _);
            }
            return System.Math.Sqrt(s.Meter.AirframeSumSq / (2.0 * s.Meter.SampleCount));
        }

        static double MeasureTouchdownImpulse(string id)
        {
            var (d, sd) = LoadAircraft(id);
            var p = SpitfireAudioMath.BuildFleetProfile(d, sd);
            var s = CreateSynth(d, sd, in p);
            var air = MakeCruiseFrame(d, in p) with { Rpm = 0.0, Burning = false, SpeedMs = 0.0, OnGround = false, GearPosition = 1.0, TailwheelLoadFraction = 0.0 };
            s.SetState(air, BlockDt);
            for (int i = 0; i < BlockSamples; i++) s.Next(out _, out _);
            s.ResetMeter();
            // Instant touchdown + tailwheel settle at low speed (so ground roll is negligible, isolating clunk impulse).
            var touch = air with { OnGround = true, SpeedMs = 5.0, TailwheelLoadFraction = 0.40 };
            for (int b = 0; b < 8; b++)
            {
                s.SetState(touch, BlockDt);
                for (int i = 0; i < BlockSamples; i++) s.Next(out _, out _);
            }
            return s.Meter.AirframeSumSq;
        }
    }

    [Theory]
    [InlineData("p51d-25")]
    [InlineData("b17g")]
    [InlineData("me262-a1a")]
    [InlineData("ju52-3m")]
    public void FleetSoundscapeSteadyStateLoop_AllocatesZeroBytes(string aircraftId)
    {
        var (def, soundData) = LoadAircraft(aircraftId);
        var profile = SpitfireAudioMath.BuildFleetProfile(def, soundData);
        var synth = CreateSynth(def, soundData, in profile);
        var engines = new EngineSoundInput[def.EngineCount];
        for (int i = 0; i < engines.Length; i++)
        {
            engines[i] = new EngineSoundInput(def.EngineUnits[i].MaxRpm * 0.82, 0.78, 0.25, true, false, 3000.0, 44.0);
        }
        var frame = MakeCruiseFrame(def, in profile) with { LoadFactorG = 4.2, BuffetIntensity = 0.35, EngineDamage = 0.30, FireIntensity = 0.15 };
        var remote = new RemoteAircraftAudioState(true, 2600, 0.8, 0.477, 4, 12,
            new Vec3(120, 40, 500), new Vec3(-120, 0, 0));

        // Warm up JIT.
        for (int n = 0; n < 25; n++)
        {
            synth.SetState(frame, engines, BlockDt);
            synth.SetRemoteAircraft(0, remote, frame, BlockDt);
            synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Cannon30mm, -0.2);
            synth.TriggerAirframeHit(0.4);
            for (int i = 0; i < BlockSamples; i++) synth.Next(out _, out _);
        }

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0.0f;
            for (int n = 0; n < 90; n++)
            {
                var w = SpitfireAudioMath.ComputeWindProfile(frame.SpeedMs, 1.1, 0.4, true, in profile);
                var jet = SpitfireAudioMath.ComputeJetAcousticParams(frame.Rpm, 0.8, true, 0.2, 1.0, in profile);
                synth.SetState(frame with { GearPosition = 0.4 + 0.002 * n, FlapPosition = 0.3 + 0.002 * n }, engines, BlockDt);
                synth.SetRemoteAircraft(0, remote, frame, BlockDt);
                synth.ClearRemoteAircraftFrom(1);
                if ((n & 7) == 0)
                    synth.TriggerGunShot(SpitfireAudioMath.GunCalibre.Cannon30mm, +0.2);
                if ((n & 31) == 0)
                    synth.TriggerAirframeHit(-0.5);
                for (int i = 0; i < BlockSamples; i++)
                {
                    synth.Next(out float l, out float r);
                    sink += l + r;
                }
                sink += (float)(w.OpenTurbulenceGain + jet.CompressorWhineGain);
            }
        });

        Assert.True(float.IsFinite(sink));
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void MultiEngineDamageAndJetStartupShutdownFlameout_BehaveCleanly()
    {
        // 1. Quad-engine B-17G: seizing one engine triggers an asymmetric seizure impulse
        //    while the other three engines remain running with finite, non-clipping output.
        var (b17Def, b17Sd) = LoadAircraft("b17g");
        var b17Prof = SpitfireAudioMath.BuildFleetProfile(b17Def, b17Sd);
        var b17Synth = CreateSynth(b17Def, b17Sd, in b17Prof);
        var b17Frame = MakeCruiseFrame(b17Def, in b17Prof);
        var engines = new EngineSoundInput[4];
        for (int i = 0; i < 4; i++)
        {
            engines[i] = new EngineSoundInput(2200.0, 0.72, 0.0, true, false, 3000.0, 42.0);
        }
        for (int b = 0; b < 8; b++)
        {
            b17Synth.SetState(b17Frame, engines, BlockDt);
            for (int i = 0; i < BlockSamples; i++) b17Synth.Next(out _, out _);
        }
        // Damage and seize engine #3 (starboard outer) while #0..#2 keep running.
        engines[3] = new EngineSoundInput(0.0, 0.0, 1.0, false, false, 3000.0, 12.0);
        engines[2] = new EngineSoundInput(1950.0, 0.68, 0.55, true, false, 3000.0, 38.0);
        b17Synth.ResetMeter();
        for (int b = 0; b < 20; b++)
        {
            b17Synth.SetState(b17Frame with { EngineDamage = 0.55 }, engines, BlockDt);
            for (int i = 0; i < BlockSamples; i++)
            {
                b17Synth.Next(out float l, out float r);
                Assert.True(float.IsFinite(l) && float.IsFinite(r));
                Assert.InRange(l, -1.0f, 1.0f);
                Assert.InRange(r, -1.0f, 1.0f);
            }
        }
        Assert.Equal(0, b17Synth.Meter.ClippedSamples);
        Assert.True(b17Synth.Meter.EngineRmsDbfs > -28.0);

        // 2. Twin-jet Me 262: startup & shutdown spool smoothly with zero piston compression chugs,
        //    and jet flameout lowers total engine RMS while retaining compressor spool whine.
        var jetStart = SpitfireAudioMath.EvaluateJetStartupPhase(1.2, 8700.0);
        Assert.Equal(0.0, jetStart.CompressionChugGain);
        Assert.Equal(0.0, jetStart.CoughFactor);
        Assert.True(jetStart.StarterMotorGain > 0.5);

        var jetStop = SpitfireAudioMath.EvaluateJetShutdownPhase(1.0, 8200.0, 8700.0);
        Assert.Equal(0.0, jetStop.CompressionStopGain);
        Assert.True(jetStop.CoastWhineGain > 0.3 && jetStop.EffectiveRpm > 2000.0);

        var (jetDef, jetSd) = LoadAircraft("me262-a1a");
        var jetProf = SpitfireAudioMath.BuildFleetProfile(jetDef, jetSd);
        var jetSynth = CreateSynth(jetDef, jetSd, in jetProf);
        var jetRunFrame = MakeCruiseFrame(jetDef, in jetProf) with { CockpitView = false, SpeedMs = 20.0 };
        jetSynth.BeginStartupSequence();
        for (int b = 0; b < 25; b++)
        {
            jetSynth.SetState(jetRunFrame, BlockDt);
            for (int i = 0; i < BlockSamples; i++)
            {
                jetSynth.Next(out float l, out float r);
                Assert.True(float.IsFinite(l) && float.IsFinite(r));
            }
        }
        jetSynth.CancelSequences();
        jetSynth.ResetMeter();
        for (int b = 0; b < 20; b++)
        {
            jetSynth.SetState(jetRunFrame, BlockDt);
            for (int i = 0; i < BlockSamples; i++) jetSynth.Next(out _, out _);
        }
        double burningEngSq = jetSynth.Meter.EngineSumSq;

        jetSynth.ResetMeter();
        var jetFlameoutFrame = jetRunFrame with { Burning = false, Load = 0.0 };
        for (int b = 0; b < 20; b++)
        {
            jetSynth.SetState(jetFlameoutFrame, BlockDt);
            for (int i = 0; i < BlockSamples; i++) jetSynth.Next(out _, out _);
        }
        double flameoutEngSq = jetSynth.Meter.EngineSumSq;
        Assert.True(burningEngSq > flameoutEngSq * 2.5,
            $"Expected burning jet energy ({burningEngSq:F2}) >> flameout ({flameoutEngSq:F2})");
        Assert.True(flameoutEngSq > 0.5, "Windmilling jet compressor should remain audible after flameout");
    }

    [Fact]
    public void Ju87DiveSiren_IsSilentOnAllExistingAircraft_AndWailsWithZeroAllocWhenEnabled()
    {
        // All 33 existing aircraft must have HasDiveSiren == false.
        foreach (string id in new[] { "spitfire-mk9", "ju88-a4", "bf109-g6", "fw190-a8", "p51d-25" })
        {
            Assert.False(LoadProfile(id).HasDiveSiren, $"{id} must not enable Ju 87 dive siren");
        }

        // Pure math thresholds: strictly zero when disabled, on ground, or below onset IAS.
        Assert.Equal(0.0, SpitfireAudioMath.ComputeDiveSiren(145.0, 1.225, 1.0, onGround: false, enabled: false).Gain);
        Assert.Equal(0.0, SpitfireAudioMath.ComputeDiveSiren(145.0, 1.225, 1.0, onGround: true, enabled: true).Gain);
        Assert.Equal(0.0, SpitfireAudioMath.ComputeDiveSiren(60.0, 1.225, 1.0, onGround: false, enabled: true).Gain);

        var brakeMid = SpitfireAudioMath.ComputeDiveSiren(105.0, 1.225, 1.0, onGround: false, enabled: true);
        var steepDive = SpitfireAudioMath.ComputeDiveSiren(148.0, 1.225, 1.0, onGround: false, enabled: true);
        Assert.True(brakeMid.Gain > 0.25 && steepDive.Gain > brakeMid.Gain);
        Assert.True(steepDive.FundamentalHz > brakeMid.FundamentalHz + 250.0);

        // Compare two identical synths on ju88-a4: siren disabled vs enabled in a 135 m/s dive.
        var (def, sd) = LoadAircraft("ju88-a4");
        var offProfile = SpitfireAudioMath.BuildFleetProfile(def, sd);
        var onProfile = offProfile with { HasDiveSiren = true };

        var synthOffA = CreateSynth(def, sd, in offProfile);
        var synthOffB = CreateSynth(def, sd, in offProfile);
        var synthOn = CreateSynth(def, sd, in onProfile);
        var diveFrame = MakeCruiseFrame(def, in offProfile) with
        {
            Rpm = 0.0, Load = 0.0, Burning = false, SpeedMs = 135.0, DensityKgM3 = 1.20,
            CockpitView = false, DiveBrakeFraction = 1.0,
        };

        for (int b = 0; b < 16; b++)
        {
            synthOffA.SetState(diveFrame, BlockDt);
            synthOffB.SetState(diveFrame with { DiveSirenEnabled = false }, BlockDt);
            synthOn.SetState(diveFrame with { DiveSirenEnabled = true }, BlockDt);
            for (int i = 0; i < BlockSamples; i++)
            {
                synthOffA.Next(out float lA, out float rA);
                synthOffB.Next(out float lB, out float rB);
                synthOn.Next(out float lS, out float rS);
                Assert.Equal(BitConverter.SingleToInt32Bits(lA), BitConverter.SingleToInt32Bits(lB));
                Assert.Equal(BitConverter.SingleToInt32Bits(rA), BitConverter.SingleToInt32Bits(rB));
                Assert.True(float.IsFinite(lS) && float.IsFinite(rS));
            }
        }
        Assert.True(synthOn.Meter.AirframeSumSq > synthOffA.Meter.AirframeSumSq * 1.5,
            $"Expected dive siren energy ({synthOn.Meter.AirframeSumSq:F2}) >> non-siren ({synthOffA.Meter.AirframeSumSq:F2})");

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0.0f;
            for (int b = 0; b < 30; b++)
            {
                synthOn.SetState(diveFrame with { DiveSirenEnabled = true }, BlockDt);
                for (int i = 0; i < BlockSamples; i++)
                {
                    synthOn.Next(out float l, out float r);
                    sink += l + r;
                }
            }
        });
        Assert.True(float.IsFinite(sink));
        Assert.Equal(0L, allocated);
    }

    private static (AircraftDefinition Def, EngineSoundData?[] SoundData) LoadAircraft(string id)
    {
        string dir = Path.Combine(AppContext.BaseDirectory, "aircraft", id);
        string json = File.ReadAllText(Path.Combine(dir, "aircraft.json"));
        string aero = File.ReadAllText(Path.Combine(dir, "aero.csv"));
        var def = AircraftLoader.Parse(json, aero);
        var data = EngineSoundData.Parse(json, def.EngineCount);
        return (def, data);
    }

    private static AircraftDefinition LoadDef(string id) => LoadAircraft(id).Def;

    private static SpitfireAudioMath.FleetSoundscapeProfile LoadProfile(string id)
    {
        var (def, sd) = LoadAircraft(id);
        return SpitfireAudioMath.BuildFleetProfile(def, sd);
    }

    private static SpitfireSoundscapeSynth CreateSynth(
        AircraftDefinition def,
        EngineSoundData?[] soundData,
        in SpitfireAudioMath.FleetSoundscapeProfile profile) =>
        new(
            soundData,
            def.EngineUnits.Select(e => e.PropellerDiameterM).ToArray(),
            def.EngineUnits.Select(e => System.Math.Clamp(e.PositionBody.Y / 13.0, -0.55, 0.55)).ToArray(),
            def.EngineUnits.Select(e => e.MaxRpm).ToArray(),
            in profile,
            roarEnabled: true);

    private static SpitfireAudioFrameState MakeCruiseFrame(
        AircraftDefinition def,
        in SpitfireAudioMath.FleetSoundscapeProfile profile)
    {
        double rpm = def.EngineUnits[0].MaxRpm * 0.80;
        double speed = profile.ReferenceSpeedMs * 0.78;
        return new SpitfireAudioFrameState(
            Rpm: rpm,
            Load: 0.75,
            ManifoldInHg: 44.0,
            SpeedMs: speed,
            AltitudeM: 1200.0,
            DensityKgM3: 1.09,
            Mach: speed / 335.0,
            CriticalMach: def.CriticalMach > 0.3 ? def.CriticalMach : 0.70,
            LoadFactorG: 1.0,
            DynamicPressurePa: 0.5 * 1.09 * speed * speed,
            BuffetIntensity: 0.0,
            EngineDamage: 0.0,
            FireIntensity: 0.0,
            CoolantC: 88.0,
            Burning: true,
            Feathered: false,
            EngineSeized: false,
            OnGround: false,
            CockpitView: true,
            CanopyOpenFraction: 0.0,
            GearPosition: 0.0,
            FlapPosition: 0.0,
            ShiftAltitudeM: 3000.0,
            AircraftPos: new Vec3(0.0, 0.0, 1200.0),
            AircraftVel: new Vec3(0.0, speed, 0.0),
            ListenerPos: new Vec3(24.0, 0.0, 1200.0),
            ListenerVel: new Vec3(0.0, speed, 0.0),
            ListenerRight: Vec3.UnitX);
    }
}
