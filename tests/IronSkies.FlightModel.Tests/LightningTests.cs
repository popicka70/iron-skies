using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>Lightning and thunder of the storm cells (spec 0086).</summary>
public class LightningTests(ITestOutputHelper output)
{
    private static readonly Vec3 Here = new(700_000.0, 5_450_000.0, 1_500.0);

    private static CloudFieldModel Field(string situation = "severe-storms", int month = 6) => new(
        WeatherGeneratorTests.Generator.Generate(
            new WeatherCode(situation, 5UL, true),
            new WeatherRequest(49.27, -0.36, WeatherRequest.MiddleOf(month), 17.0)),
        CloudFieldModelTests.Catalog, 77UL, CloudFieldModelTests.ToGeodetic);

    [Fact]
    public void FlashesComeOnlyFromStormsAndAreTheSameForEveryone()
    {
        Assert.Equal(0, Count(Field("clear-dry", 7), out _));
        Assert.Equal(0, Count(Field("steady-rain", 10), out _));
        int all = Count(Field(), out int ground);
        output.WriteLine($"{all / 30.0:F1} flashes per minute within 60 km, {100.0 * ground / all:F0} % to the ground");
        Assert.InRange(all, 30, 6_000);
        Assert.InRange((double)ground / all, 0.1, 0.4);

        // Another computer that stands somewhere else sees the same ones.
        CloudFieldModel mine = Field(), other = Field();
        var a = new LightningStrike[48];
        var b = new LightningStrike[48];
        int compared = 0;
        for (long slot = 0; slot < 200; slot++)
        {
            int na = mine.LightningIn(slot, Here, 30_000.0, a), nb = other.LightningIn(slot, Here + new Vec3(9_000.0, 0.0, 0.0), 60_000.0, b);
            for (int i = 0; i < na; i++)
            {
                Assert.Contains(a[i], b[..nb]);
                compared++;
            }
        }

        Assert.True(compared > 10);

        static int Count(CloudFieldModel field, out int ground)
        {
            var found = new LightningStrike[48];
            int sum = ground = 0;
            for (long slot = 0; slot < 450; slot++)
            {
                int n = field.LightningIn(slot, Here, 60_000.0, found);
                sum += n;
                foreach (LightningStrike s in found.AsSpan(0, n))
                {
                    Assert.InRange(s.TimeSec, slot * 4.0, (slot + 1) * 4.0);
                    Assert.True(s.HeightM > s.CloudBaseM);
                    ground += s.ToGround ? 1 : 0;
                }
            }

            return sum;
        }
    }

    [Fact]
    public void ThunderArrivesWithTheSpeedOfSound()
    {
        CloudFieldModel field = Field();
        var watch = new LightningWatch();
        var seen = new List<LightningStrike>();
        int heard = 0;
        const double Dt = 1.0 / 60.0;
        for (int i = 0; i < 60 * 900; i++)
        {
            double t = i * Dt;
            watch.Update(field, Here, t);
            foreach (LightningStrike s in watch.Started)
            {
                Assert.InRange(t - s.TimeSec, 0.0, Dt + 1e-9);
                seen.Add(s);
            }

            if (watch.ThunderDistanceM > 0.0)
            {
                double distance = watch.ThunderDistanceM;
                LightningStrike s = seen.MinBy(x => System.Math.Abs(x.DistanceM(Here) - distance));
                Assert.InRange(t - s.TimeSec - distance / 340.0, 0.0, 0.1);
                Assert.True(distance <= LightningWatch.AudibleM);
                heard++;
            }
        }

        output.WriteLine($"{seen.Count} flashes, {heard} thunders in 15 min");
        Assert.True(heard > 3);
    }

    [Fact]
    public void CalmFlashesAreSoftAndSlow()
    {
        var strike = new LightningStrike(0x9F3C_77A1_05B2UL, 10.0, 0.0, 0.0, 4_000.0, 1_200.0, 1.0, 5, true);
        double brightest = 0.0, brightestCalm = 0.0;
        int peaks = 0;
        double last = 0.0;
        bool rising = false;
        for (double t = 10.0; t < 11.0; t += 0.005)
        {
            double light = strike.LightAt(t, false), calm = strike.LightAt(t, true);
            brightest = System.Math.Max(brightest, light);
            brightestCalm = System.Math.Max(brightestCalm, calm);
            peaks += rising && calm < last ? 1 : 0;
            rising = calm > last;
            last = calm;
        }

        Assert.InRange(brightest, 0.95, 1.0);
        Assert.InRange(brightestCalm, 0.05, 0.13);
        Assert.Equal(1, peaks);
        Assert.Equal(0.0, strike.LightAt(9.99, false));
        Assert.Equal(0.0, strike.LightAt(10.9, false));
    }

    [Fact]
    public void AnUpdateIsCheapAndDoesNotAllocate()
    {
        CloudFieldModel field = Field();
        var watch = new LightningWatch();
        for (int i = 0; i < 2_000; i++)
        {
            watch.Update(field, Here, i / 60.0);
        }

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 2_000; i < 6_000; i++)
        {
            watch.Update(field, Here, i / 60.0);
        }

        Assert.Equal(0, GC.GetAllocatedBytesForCurrentThread() - before);
    }
}
