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
                Assert.True(data[i]!.IsJet || data[i]!.DiameterM > 0 || plane.EngineUnits[i].PropellerDiameterM > 0, file);
            }
        }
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

    private static float[] Render(EngineSoundData?[] data, EngineSoundInput input, double altitude = 0, bool cockpit = false)
    {
        var synth = new EngineSynth(data, [3.6], [0], [8700]);
        synth.SetEnvironment(0, cockpit, 1);
        synth.SetEngine(0, input, 0, altitude, 1);
        var result = new float[EngineSynth.Rate];
        for (int i = 0; i < result.Length; i++)
            synth.Next(out result[i], out _);
        return result;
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
