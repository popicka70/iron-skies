using System.Security.Cryptography;
using IronSkies.FlightModel.Aircraft;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class EngineSoundTests
{
    [Fact]
    public void MechanicalFrequencyMath()
    {
        Assert.Equal(300, EngineSynth.FiringHz(3000, 12));
        Assert.Equal(360, EngineSynth.FiringHz(2400, 18));
        Assert.Equal(95.4, EngineSynth.PropHz(3000, 0.477, 4), 7);
        Assert.Equal(4632, EngineSynth.RotorHz(3000 * 5.79, 16), 7);
        Assert.Equal(4640, EngineSynth.RotorHz(8700, 32));
        Assert.InRange(EngineSynth.TipMach(3700, 0.274, 4.27, 190, 319), 0.92, 0.94);
    }

    [Fact]
    public void ProfilesCoverTheFlyableRosterAndMatchEngineTypes()
    {
        string root = Path.Combine(AppContext.BaseDirectory, "aircraft");
        var files = Directory.GetFiles(root, "aircraft.json", SearchOption.AllDirectories);
        Assert.NotEmpty(files);
        foreach (string file in files)
        {
            string json = File.ReadAllText(file);
            var plane = AircraftLoader.Parse(json, File.ReadAllText(Path.Combine(Path.GetDirectoryName(file)!, "aero.csv")));
            var data = EngineSoundData.Parse(json, plane.EngineCount);
            for (int i = 0; i < data.Length; i++)
            {
                Assert.NotNull(data[i]);
                Assert.Equal(plane.EngineUnits[i].IsJet, data[i]!.IsJet);
                Assert.Equal(plane.EngineUnits[i].IsRocket, data[i]!.IsRocket);
                Assert.True(data[i]!.IsDirectThrust || data[i]!.DiameterM > 0 || plane.EngineUnits[i].PropellerDiameterM > 0, file);
                if (!data[i]!.IsDirectThrust)
                {
                    Assert.True(data[i]!.OutletCount > 0 && data[i]!.OutletDiameterM > 0, file);
                    Assert.False(string.IsNullOrWhiteSpace(data[i]!.OutletNote), file);
                }
            }
        }
    }

    [Theory]
    [InlineData("spitfire-mk9", 2850, 50, 203.370980, 1129.838777)]
    [InlineData("bf109-g6", 2760, 35, 155.321467, 796.520341)]
    public void FlowSetsOutletVelocityAndStrouhalPeak(string id, double rpm, double map,
        double expectedVelocity, double expectedPeak)
    {
        var data = ReadProfile(id)[0]!;
        double velocity = EngineSynth.OutletVelocity(data, rpm, map, 101325);
        Assert.Equal(expectedVelocity, velocity, 5);
        Assert.Equal(expectedPeak, EngineSynth.ExhaustPeakHz(velocity, data.OutletDiameterM), 5);
    }

    [Fact]
    public void ExhaustRoarRisesWithLoadAndCabinMufflesIt()
    {
        var data = ReadProfile("spitfire-mk9");
        var low = new EngineSoundInput(2850, 0.2, ManifoldInHg: 23);
        var high = new EngineSoundInput(2850, 0.7, ManifoldInHg: 50);
        double highEnergy = RoarEnergy(high);
        Assert.True(highEnergy > 50 * RoarEnergy(low));
        Assert.True(highEnergy > 10 * RoarEnergy(high, cockpit: true));
        Assert.Equal(0, RoarEnergy(high with { Burning = false }));

        double RoarEnergy(EngineSoundInput input, bool cockpit = false)
        {
            var with = Render(data, input, cockpit: cockpit, roarEnabled: true, realisticV2: true);
            var without = Render(data, input, cockpit: cockpit, roarEnabled: false, realisticV2: true);
            return with.Zip(without, (a, b) => (double)(a - b) * (a - b)).Sum();
        }
    }

    [Fact]
    public void TurboMufflesRoarAtEqualFlow()
    {
        double stub = EngineSynth.ExhaustGain("stubs", 180, 0.8);
        double turbo = EngineSynth.ExhaustGain("turbo", 180, 0.8);
        Assert.InRange(turbo, 0.001, 0.3 * stub);
    }

    [Fact]
    public void RoarOffMatchesMerged0020FixedSeed()
    {
        var synth = new EngineSynth(ReadProfile("spitfire-mk9"), [3.27], [0], [3000], roarEnabled: false);
        const int block = EngineSynth.Rate / 60;
        const double dt = block / (double)EngineSynth.Rate;
        using var pcm = new MemoryStream();
        using var writer = new BinaryWriter(pcm);
        for (int n = 0; n < 4 * 60; n++)
        {
            synth.SetEnvironment(85, false, dt);
            synth.SetEngine(0, new(2850, 0.69, ManifoldInHg: 50), 85, 250, dt);
            for (int i = 0; i < block; i++)
            {
                synth.Next(out float left, out float right);
                writer.Write((short)System.Math.Round(left * short.MaxValue));
                writer.Write((short)System.Math.Round(right * short.MaxValue));
            }
        }
        // PCM payload from the unmodified merged 0020 renderer, before adding outlets.
        Assert.Equal("4BA3BA774A08D639AB9CF0EDB979B0767CF45AFD76AE70B558DB280AE2AEEC11",
            Convert.ToHexString(SHA256.HashData(pcm.ToArray())));
    }

    [Fact]
    public void AbsentProfileUsesLegacyAndArrayLoadsSeparateEngines()
    {
        Assert.All(EngineSoundData.Parse("""{"engines":[{},{}]}""", 2), item => Assert.Null(item));
        var data = EngineSoundData.Parse("""
            {"engineSound":[
                {"layout":"jet","compressorStages":8,"turbineStages":1,"compressorBlades":32,"turbineBlades":61},
                {"layout":"jet","compressorStages":7,"turbineStages":1,"compressorBlades":26,"turbineBlades":50}]}
            """, 2);
        Assert.Equal(32, data[0]?.CompressorBlades);
        Assert.Equal(26, data[1]?.CompressorBlades);
        Assert.Throws<InvalidDataException>(() => EngineSoundData.Parse("""{"engineSound":[null]}""", 2));
        Assert.Throws<InvalidDataException>(() => EngineSoundData.Parse(
            """{"engineSound":{"layout":"v12","cylinders":12,"displacementL":27,"exhaust":"stubs","propRatio":0.5,"blades":3,"firingOrder":[1,2]}}""", 1));
    }

    [Fact]
    public void WaveformTracksPropellerFiringAndFluidOrSteppedBoost()
    {
        var data = EngineSoundData.Parse("""
            {"engineSound":{"layout":"radial18","cylinders":18,"displacementL":46,"exhaust":"stubs","propRatio":0.5,"blades":4,
              "boostDrive":"gear","boostStages":1,"boostRatios":[6,8],"boostVanes":10,"shiftM":3000}}
            """, 1);
        var low = Render(data, new(2400, 0.8), 2900);
        var high = Render(data, new(2400, 0.8), 3100);
        Assert.True(Tone(low, 80) > 10 * Tone(low, 90));
        Assert.True(Tone(low, 360) > 10 * Tone(low, 370));
        Assert.True(Tone(low, 2400) > 10 * Tone(low, 3200));
        Assert.True(Tone(high, 3200) > 10 * Tone(high, 2400));

        var fluid = EngineSoundData.Parse("""
            {"engineSound":{"layout":"v12","cylinders":12,"displacementL":35.7,"exhaust":"stubs","propRatio":0.593,"blades":3,
              "boostDrive":"fluid","boostStages":1,"boostRatios":[6,10],"boostVanes":10}}
            """, 1);
        var midpoint = Render(fluid, new(2400, 0.8), 3000);
        Assert.True(Tone(midpoint, 3200) > 10 * Tone(midpoint, 2400));
        Assert.True(Tone(midpoint, 3200) > 10 * Tone(midpoint, 4000));
    }

    [Fact]
    public void JetFlameoutRetainsCompressorButLosesJetRoarAndTurbineTone()
    {
        var data = EngineSoundData.Parse("""
            {"engineSound":{"layout":"jet","compressorStages":8,"turbineStages":1,"compressorBlades":32,"turbineBlades":61}}
            """, 1);
        var running = Render(data, new(8700, 1));
        var flameout = Render(data, new(8700, 1, Burning: false));
        var cockpit = Render(data, new(8700, 1), cockpit: true);
        Assert.True(Tone(running, 8845) > 10 * Tone(flameout, 8845));
        Assert.True(Tone(flameout, 4640) > 10 * Tone(flameout, 4600));
        Assert.True(Tone(running, 4640) > 2 * Tone(cockpit, 4640));
        Assert.True(running.Sum(x => x * x) > 5 * flameout.Sum(x => x * x));
    }

    [Fact]
    public void SabreFiresTwoPulsesAtEachSixtyDegreeEvent()
    {
        string json = File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "aircraft", "tempest-v", "aircraft.json"));
        var data = EngineSoundData.Parse(json, 1);
        var sound = Render(data, new(3000, 0.8));
        Assert.True(Tone(sound, 300) > 10 * Tone(sound, 310));
    }

    [Fact]
    public void RealisticV2SuppressesHighFrequencyStaticHissOnPistonAndJet()
    {
        var merlin = Render(ReadProfile("spitfire-mk9"), new(2850, 0.72, ManifoldInHg: 50));
        double merlinHi = HighBandEnergyRatio(merlin, cutoffHz: 4000.0);
        Assert.True(merlinHi < 0.08, $"Expected Merlin v2 >4 kHz hiss ratio < 8%, got {merlinHi:P2}");

        var jet = Render(ReadProfile("me262-a1a"), new(8700, 0.90));
        double jetHi = HighBandEnergyRatio(jet, cutoffHz: 4000.0);
        Assert.True(jetHi < 0.16, $"Expected Me 262 v2 >4 kHz hiss ratio < 16%, got {jetHi:P2}");
        Assert.True(jet.Sum(x => (double)x * x) > 50.0, "Jet v2 should sustain strong propulsion energy");
    }

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("fokker-dr1")]
    [InlineData("lancaster-b1")]
    [InlineData("me262-a1a")]
    public void RealisticV2EngineLoop_AllocatesZeroBytes(string aircraftId)
    {
        string dir = Path.Combine(AppContext.BaseDirectory, "aircraft", aircraftId);
        string json = File.ReadAllText(Path.Combine(dir, "aircraft.json"));
        var def = AircraftLoader.Parse(json, File.ReadAllText(Path.Combine(dir, "aero.csv")));
        var data = EngineSoundData.Parse(json, def.EngineCount);
        double[] diams = def.EngineUnits.Select(e => e.PropellerDiameterM).ToArray();
        double[] pans = def.EngineUnits.Select(e => System.Math.Clamp(e.PositionBody.Y / 13.0, -0.55, 0.55)).ToArray();
        double[] rated = def.EngineUnits.Select(e => e.MaxRpm).ToArray();
        var synth = new EngineSynth(data, diams, pans, rated, roarEnabled: true);
        var input = new EngineSoundInput(rated[0] * 0.82, 0.78, ManifoldInHg: 44);
        const int block = 735;
        const double dt = block / (double)EngineSynth.Rate;

        for (int n = 0; n < 20; n++)
        {
            synth.SetEnvironment(110, cockpit: false, dt);
            for (int e = 0; e < def.EngineCount; e++) synth.SetEngine(e, input, 110, 800, dt);
            for (int i = 0; i < block; i++) synth.Next(out _, out _);
        }

        float sink = 0f;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0f;
            for (int n = 0; n < 60; n++)
            {
                synth.SetEnvironment(110, cockpit: (n & 1) == 0, dt);
                for (int e = 0; e < def.EngineCount; e++) synth.SetEngine(e, input, 110, 800, dt);
                for (int i = 0; i < block; i++)
                {
                    synth.Next(out float l, out float r);
                    sink += l + r;
                }
            }
        });
        Assert.True(float.IsFinite(sink));
        Assert.Equal(0L, alloc);
    }

    private static EngineSoundData?[] ReadProfile(string id) => EngineSoundData.Parse(
        File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "aircraft", id, "aircraft.json")), 1);

    private static float[] Render(EngineSoundData?[] data, EngineSoundInput input, double altitude = 0,
        bool cockpit = false, bool roarEnabled = true, bool? realisticV2 = null)
    {
        var synth = realisticV2.HasValue
            ? new EngineSynth(data, [3.6], [0], [8700], roarEnabled, realisticV2.Value)
            : new EngineSynth(data, [3.6], [0], [8700], roarEnabled);
        synth.SetEnvironment(0, cockpit, 1);
        synth.SetEngine(0, input, 0, altitude, 1);
        var result = new float[EngineSynth.Rate];
        for (int i = 0; i < result.Length; i++)
            synth.Next(out result[i], out _);
        return result;
    }

    private static double HighBandEnergyRatio(float[] signal, double cutoffHz)
    {
        double a = 1.0 / (1.0 + System.Math.Tau * cutoffHz / EngineSynth.Rate);
        double prevX = 0.0, hp1 = 0.0, prevHp1 = 0.0, hp2 = 0.0;
        double totalSq = 0.0, hiSq = 0.0;
        for (int i = 0; i < signal.Length; i++)
        {
            double x = signal[i];
            hp1 = a * (hp1 + x - prevX);
            prevX = x;
            hp2 = a * (hp2 + hp1 - prevHp1);
            prevHp1 = hp1;
            totalSq += x * x;
            hiSq += hp2 * hp2;
        }
        return totalSq > 1e-12 ? hiSq / totalSq : 0.0;
    }

    private static double Tone(float[] signal, double hz)
    {
        double real = 0, imag = 0;
        for (int i = 0; i < signal.Length; i++)
        {
            double phase = System.Math.Tau * i * hz / EngineSynth.Rate;
            real += signal[i] * System.Math.Cos(phase);
            imag += signal[i] * System.Math.Sin(phase);
        }
        return double.Hypot(real, imag);
    }
}
