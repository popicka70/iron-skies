// Spec 0082 — cost, quality and message size of the shared cloud field (CloudFieldModel).
// Usage: dotnet run -c Release --project tools/cloud_field_bench -- [--images <dir>]
using System.Diagnostics;
using System.Globalization;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
string? images = args.Length > 1 && args[0] == "--images" ? args[1] : null;
const double East0 = 700_000.0, North0 = 5_450_000.0; // near Caen in the game grid
Console.WriteLine($"# cloud_field_bench: .NET {Environment.Version}, {Environment.ProcessorCount} logical CPUs");

string weatherDir = Path.Combine(FindRepo(), "game", "assets", "weather");
CloudTypeCatalog catalog = CloudTypeCatalog.LoadFromFile(Path.Combine(weatherDir, "catalog", "cloud-types.json"));
WeatherPreset worst = WorstCase();
WeatherPreset shipped = WeatherPresetLoader.LoadFromSources(
    [WeatherPresetSource.FromFile(Path.Combine(weatherDir, "presets", "monthly", "12-alpine-christmas-blizzard.json"), allowOverride: true)])
    .Library.Resolve("12-alpine-christmas-blizzard");
double sink = 0.0;
var column = new CloudColumnLayer[CloudFieldModel.MaxColumnLayers];

foreach ((string name, WeatherPreset preset) in new[] { ("worst case: 64 regions, six layers, pressure systems", worst), ("shipped alpine map, 14 regions", shipped) })
{
    Console.WriteLine($"\n## {name}\n\n| Question | Mean | Best |\n| --- | ---: | ---: |");
    CloudFieldModel f = Create(preset);
    Time("Today's SampleAt", 20_000, i => sink += preset.SampleAt(46.0 + (i % 100) * 0.05, 2.0 + (i % 77) * 0.08, 1_500.0, i).LowCloud.Coverage);
    Time("SampleColumn", 200_000, i => sink += f.SampleColumn(East0 + (i % 600) * 131.0, North0 + (i % 590) * 137.0, 600.0, column));
    Time("ExtinctionAt", 200_000, i => sink += f.ExtinctionAt(new Vec3(East0 + (i % 600) * 131.0, North0 + (i % 590) * 137.0, 300.0 + i % 11_000), 600.0));
    foreach ((string line, Vec3 d) in new[]
    {
        ("5 km level", new Vec3(4_000, 3_000, 100)), ("11 km slant", new Vec3(7_000, 4_000, 7_500)), ("15 km level", new Vec3(12_000, 9_000, 0)),
    })
    {
        foreach (double limit in new[] { 3.0, double.PositiveInfinity })
        {
            Time($"OpticalDepth, {line}, {(limit < 10 ? "stop at 3" : "full line")}", 20_000, i =>
            {
                var a = new Vec3(East0 + (i % 60) * 1_100.0, North0 + (i % 53) * 1_300.0, d.Z > 5_000 ? 50.0 : 500.0 + i % 9_000);
                sink += f.OpticalDepth(a, a + d, 600.0, limit);
            });
        }
    }

    var spikes = new List<double>();
    for (int i = 1; i < 400; i++)
    {
        var p = new Vec3(East0 + i * 40_000.0 % 1_500_000.0, North0 - 400_000.0 + i * 2_100.0, 2_000.0);
        spikes.Add(Once(() => sink += f.ExtinctionAt(p, i * 130.0)) * 1_000.0);
    }

    spikes.Sort();
    Console.WriteLine($"| First question at a new place | median {spikes[spikes.Count / 2]:F0} us | p99 {spikes[(int)(spikes.Count * 0.99)]:F0} us, max {spikes[^1]:F0} us |");
    foreach ((string map, double texel) in new[] { ("128 km at 250 m", 250.0), ("512 km at 1 km", 1_000.0) })
    {
        CloudFieldModel fresh = Create(preset);
        Console.WriteLine($"| Fill {map}, one thread | first {Once(() => Fill(fresh, texel, 600.0)):F0} ms | 10 s later {Once(() => Fill(fresh, texel, 610.0)):F0} ms |");
    }
}

Console.WriteLine($"(sink {sink:F3})");
if (images is not null) WriteImages(images);
return;

CloudFieldModel Create(WeatherPreset preset) => new(preset, catalog, 77UL, (double e, double n, out double lat, out double lon) =>
{
    GlobeGeodesy.Geodetic geo = GlobeGeodesy.Unproject(e, n);
    (lat, lon) = (geo.Latitude / GlobeGeodesy.Degrees, geo.Longitude / GlobeGeodesy.Degrees);
});

void Fill(CloudFieldModel f, double texel, double time)
{
    for (int by = 0; by < 512; by += 32)
        for (int bx = 0; bx < 512; bx += 32)
            for (int y = by; y < by + 32; y++)
                for (int x = bx; x < bx + 32; x++)
                    sink += f.SampleColumn(East0 + (x - 256) * texel, North0 + (y - 256) * texel, time, column);
}

WeatherPreset WorstCase()
{
    var rng = new DeterministicRandom(4242UL);
    double R(double lo, double hi) => lo + (hi - lo) * rng.NextDouble();
    var rs = new WeatherRegion[64];
    for (int i = 0; i < 64; i++)
    {
        // 8 x 8 regions over western Europe, so several overlap everywhere.
        var layers = new CloudLayerSpec[6];
        for (int l = 0; l < 6; l++)
        {
            double b = 400 + l * 1_800 + R(0, 300);
            layers[l] = new CloudLayerSpec(b, b + R(300, 1_500), R(0.1, 0.9), detail: new CloudLayerDetail(
                (CloudType)(1 + (i + l) % CloudTypes.Count), R(0.5, 1.5), R(0, 200), R(0, 600), R(1.5, 12), R(0, 180)));
        }

        rs[i] = new WeatherRegion($"synthetic-region-{i:D2}", 40.0 + (i / 8) * 2.2, -8.0 + (i % 8) * 3.2, 90.0, 320.0,
            R(2, 18), R(200, 320), cloudLayers: layers, precipitationIntensity: 0.3, thunderstormActivity: i % 3 == 0 ? 0.8 : 0.2);
    }

    return new WeatherPreset("worst-case", 8, 250, 0.143, 500, 0.2, 200, 0.02, regions: rs);
}

void WriteImages(string dir)
{
    Directory.CreateDirectory(dir);
    for (int t = 1; t <= CloudTypes.Count; t++)
    {
        var type = (CloudType)t;
        CloudTypeSpec spec = catalog[type];
        var layer = new CloudLayerSpec(spec.BaseM.Typical, spec.BaseM.Typical + spec.ThicknessM.Typical, 0.4, detail: new CloudLayerDetail(type));
        CloudFieldModel one = Create(new WeatherPreset("one", 8, 250, 0.143, 500, 0.2, 200, 0.02, cloudLayers: [layer]));
        Pgm(Path.Combine(dir, $"{t:D2}-{CloudTypes.IdOf(type)}.pgm"), one, 128_000.0);
    }

    Pgm(Path.Combine(dir, "worst.pgm"), Create(worst), 128_000.0);
    Pgm(Path.Combine(dir, "shipped.pgm"), Create(shipped), 512_000.0);
}

void Pgm(string path, CloudFieldModel f, double sizeM)
{
    using var s = File.Create(path);
    s.Write("P5 512 512 255\n"u8);
    for (int y = 511; y >= 0; y--)
        for (int x = 0; x < 512; x++)
        {
            int n = f.SampleColumn(East0 + (x - 256) * sizeM / 512, North0 + (y - 256) * sizeM / 512, 1_000.0, column);
            double tau = 0.0;
            for (int l = 0; l < n; l++) tau += column[l].OpticalDepth;
            s.WriteByte((byte)(255.0 * tau / (tau + 8.0)));
        }
}

static double Once(Action action)
{
    long t = Stopwatch.GetTimestamp();
    action();
    return Stopwatch.GetElapsedTime(t).TotalMilliseconds;
}

static void Time(string name, int count, Action<int> action)
{
    for (int i = 0; i < count; i++) action(i);
    Thread.Sleep(150); // let tiered compilation finish
    double best = double.MaxValue, sum = 0.0;
    for (int r = 0; r < 5; r++)
    {
        double ms = Once(() => { for (int i = 0; i < count; i++) action(i); });
        best = DeterministicMath.Min(best, ms);
        sum += ms / 5;
    }

    Console.WriteLine($"| {name} | {sum * 1e6 / count:F0} ns mean | {best * 1e6 / count:F0} ns best |");
}

static string FindRepo()
{
    string? dir = AppContext.BaseDirectory;
    while (dir is not null && !Directory.Exists(Path.Combine(dir, "game", "assets"))) dir = Path.GetDirectoryName(dir);
    return dir ?? throw new DirectoryNotFoundException("repository root");
}
