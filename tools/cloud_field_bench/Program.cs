// Spec 0082 step 4 — is the shared cloud field cheap enough, and does it behave?
// Measures the current weather code, the prototype field, its quality and the network message size.
// Usage: dotnet run -c Release --project tools/cloud_field_bench -- [--images <dir>]
using System.Buffers.Binary;
using System.Diagnostics;
using System.Globalization;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.Game.World;

CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
string? images = args.Length > 1 && args[0] == "--images" ? args[1] : null;
const double East0 = 700_000.0, North0 = 5_450_000.0; // near Caen in the game grid
Console.WriteLine($"# cloud_field_bench: .NET {Environment.Version}, {Environment.ProcessorCount} logical CPUs");

var rng = new DeterministicRandom(4242UL);
double R(double lo, double hi) => lo + (hi - lo) * rng.NextDouble();
(WeatherRegion[] regions, LayerV3[][] layers) = WorstCase();
var worst = new WeatherPreset("worst-case", 8, 250, 0.143, 500, 0.2, 200, 0.02, regions: regions);
string presets = Path.Combine(FindRepo(), "game", "assets", "weather", "presets", "monthly");
WeatherPreset shipped = WeatherPresetLoader.LoadFromSources(
    [WeatherPresetSource.FromFile(Path.Combine(presets, "12-alpine-christmas-blizzard.json"), allowOverride: true)])
    .Library.Resolve("12-alpine-christmas-blizzard");

// --- today's code
Console.WriteLine("\n## Current weather code");
double sink = 0.0;
foreach ((string name, WeatherPreset p) in new[] { ("shipped, 14 regions", shipped), ("worst case, 64 regions", worst) })
{
    Time($"SampleAt, {name}", 20_000, i => sink += p.SampleAt(46.0 + (i % 100) * 0.05, 2.0 + (i % 77) * 0.08, 1_500.0, i).LowCloud.Coverage);
    var field = new VolumetricCloudWeatherField(m => throw new InvalidOperationException(m));
    Time($"drawn cloud map 256x256 (step 1 refresh), {name}", 10, i => field.EnsureUpdated(p, new TerrainOrigin { Easting = East0, Northing = North0 }, i * 200_000.0, 0.0, 0.0));
}

// --- prototype
Console.WriteLine("\n## Prototype, 64 regions with 6 layers, storm cells on");
var f = new CloudFieldPrototype(regions, layers, 77UL);
var env = new EnvLayer[CloudFieldPrototype.Layers];
Time("weather node (region blend)", 20_000, i => f.BuildNode(East0 + i * 40.0, North0 + i * 25.0, env, out _));
var column = new ColumnLayer[CloudFieldPrototype.Layers + 1];
Time("SampleColumn, warm", 400_000, i => sink += f.SampleColumn(East0 + (i % 600) * 131.0, North0 + (i % 590) * 137.0, 600.0, column));
Time("ExtinctionAt, warm", 400_000, i => sink += f.ExtinctionAt(East0 + (i % 600) * 131.0, North0 + (i % 590) * 137.0, 300.0 + i % 11_000, 600.0));
foreach ((string name, Vec3 d) in new[]
{
    ("fighter, 5 km level", new Vec3(4_000, 3_000, 100)), ("flak, 11 km slant", new Vec3(7_000, 4_000, 7_500)),
    ("bomber, 15 km level", new Vec3(12_000, 9_000, 0)),
})
{
    foreach (double step in new[] { 250.0, 125.0 })
    {
        foreach (double limit in new[] { 3.0, 1e9 })
        {
            Time($"OpticalDepth, {name}, step {step:F0} m, {(limit < 10 ? "stop at 3" : "full line")}", 20_000, i =>
            {
                var a = new Vec3(East0 + (i % 60) * 1_100.0, North0 + (i % 53) * 1_300.0, d.Z > 5_000 ? 50.0 : 500.0 + i % 9_000);
                sink += f.OpticalDepth(a, a + d, 600.0, limit, step);
            });
        }
    }
}

var map = new ColumnLayer[512 * 512 * (CloudFieldPrototype.Layers + 1)];
foreach ((string name, double texel) in new[] { ("128 km at 250 m", 250.0), ("512 km at 1 km", 1_000.0) })
{
    double cold = Once(() => { f = new CloudFieldPrototype(regions, layers, 77UL); f.FillMap(East0 - 256 * texel, North0 - 256 * texel, texel, 512, 600.0, map); });
    long nodes = f.NodesBuilt;
    double next = Once(() => f.FillMap(East0 - 256 * texel, North0 - 256 * texel, texel, 512, 610.0, map));
    Console.WriteLine($"| fill {name} | first {cold:F0} ms ({nodes} nodes) | 10 s later {next:F0} ms |");
}

double spike = 0.0;
f = new CloudFieldPrototype(regions, layers, 77UL);
f.ExtinctionAt(0, North0, 2_000, 0);
var spikes = new List<double>();
for (int i = 1; i < 400; i++)
{
    double e = East0 + i * 40_000.0 % 1_500_000.0, n = North0 - 400_000.0 + i * 2_100.0;
    spikes.Add(Once(() => sink += f.ExtinctionAt(e, n, 2_000.0, i * 130.0)) * 1_000.0);
}
spikes.Sort();
spike = spikes[^1];
Console.WriteLine($"| first question at a new place | median {spikes[spikes.Count / 2]:F0} us | p99 {spikes[(int)(spikes.Count * 0.99)]:F0} us, max {spike:F0} us |");

long before = GC.GetAllocatedBytesForCurrentThread();
for (int i = 0; i < 20_000; i++) sink += f.SampleColumn(East0 + i * 97.0, North0, i, column);
Console.WriteLine($"| allocated in 20,000 columns with cache misses | {GC.GetAllocatedBytesForCurrentThread() - before} bytes | |");

// --- quality
Console.WriteLine("\n## Pattern quality (one layer over 200 km, 250 m grid)\n");
Console.WriteLine("| organisation | cell km | worst cover error at 0.1/0.3/0.5/0.7/0.9 over 8 seeds | mean error | largest change in 1 s | largest change in 1 m | cover error at 2 h with sheared wind |");
Console.WriteLine("| --- | ---: | ---: | ---: | ---: | ---: | ---: |");
foreach ((CloudOrganisation kind, double cell) in new[]
{
    (CloudOrganisation.Sheet, 8.0), (CloudOrganisation.RandomCells, 2.0), (CloudOrganisation.RandomCells, 6.0),
    (CloudOrganisation.Rows, 4.0), (CloudOrganisation.ClosedCells, 15.0), (CloudOrganisation.Waves, 9.0),
})
{
    var worstErr = new double[5];
    double meanErr = 0.0, jump = 0.0, seam = 0.0, shearErr = 0.0;
    double[] covers = [0.1, 0.3, 0.5, 0.7, 0.9];
    for (ulong seed = 0; seed < 8; seed++)
    {
        for (int c = 0; c < 5; c++)
        {
            double err = Cover(kind, cell, covers[c], seed, 900.0 + seed * 311.0, shear: 0.0) - covers[c];
            worstErr[c] = DeterministicMath.Max(worstErr[c], DeterministicMath.Abs(err));
            meanErr += err / 40.0;
        }

        shearErr = DeterministicMath.Max(shearErr, DeterministicMath.Abs(Cover(kind, cell, 0.5, seed, 7_200.0, shear: 1.0e-4) - 0.5));
    }

    for (int i = 0; i < 400_000; i++)
    {
        double e = R(-1e5, 1e5), n = R(-1e5, 1e5), t = R(0, 20_000);
        double v0 = CloudPattern.Value(kind, e, n, 12, 5, cell * 1_000, 0.8, 0.6, 5, t);
        double v1 = CloudPattern.Value(kind, e, n, 12, 5, cell * 1_000, 0.8, 0.6, 5, t + 1.0);
        double v2 = CloudPattern.Value(kind, e + 1.0, n, 12, 5, cell * 1_000, 0.8, 0.6, 5, t);
        jump = DeterministicMath.Max(jump, DeterministicMath.Abs(v1 - v0));
        seam = DeterministicMath.Max(seam, DeterministicMath.Abs(v2 - v0));
    }

    Console.WriteLine($"| {kind} | {cell:F0} | {string.Join(" / ", worstErr.Select(v => v.ToString("F3")))} | {meanErr:+0.000;-0.000} | {jump:F3} | {seam:F4} | {shearErr:F3} |");
}

// line and column must agree: a vertical line through the column equals the sum of its layers
double worstLine = 0.0, meanTau = 0.0;
f = new CloudFieldPrototype(regions, layers, 77UL);
for (int i = 0; i < 300; i++)
{
    double e = East0 + i * 371.0, n = North0 + i * 293.0, sum = 0.0;
    int count = f.SampleColumn(e, n, 600.0, column);
    for (int l = 0; l < count; l++) sum += (column[l].TopM - column[l].BaseM) * column[l].ExtinctionPerM;
    worstLine = DeterministicMath.Max(worstLine, DeterministicMath.Abs(sum - f.OpticalDepth(new Vec3(e, n, 0), new Vec3(e, n, 15_000), 600.0, 1e9, 10.0)));
    meanTau += sum / 300.0;
}
Console.WriteLine($"\nVertical line against column: worst difference {worstLine:F2} at mean optical depth {meanTau:F1}.");

// whole field: optical depth change over 1 m and 1 s, where cloud is on both sides
double fieldSeam = 0.0, fieldJump = 0.0;
for (int i = 0; i < 200_000; i++)
{
    double e = East0 + R(-6e4, 6e4), n = North0 + R(-6e4, 6e4), t = R(0, 7_000);
    double c0 = Tau(e, n, t);
    fieldSeam = DeterministicMath.Max(fieldSeam, DeterministicMath.Abs(Tau(e + 1.0, n, t) - c0));
    if (i < 20_000) fieldJump = DeterministicMath.Max(fieldJump, DeterministicMath.Abs(Tau(e, n, t + 1.0) - c0));
}

Console.WriteLine($"Whole field: largest change of vertical optical depth over 1 m {fieldSeam:F2}, over 1 s {fieldJump:F2}.");

// line of sight step: how often does a coarse step give another answer than a 25 m step?
foreach (double step in new[] { 500.0, 250.0, 125.0 })
{
    int wrong = 0;
    const int n = 4_000;
    for (int i = 0; i < n; i++)
    {
        var a = new Vec3(East0 + R(-6e4, 6e4), North0 + R(-6e4, 6e4), R(100, 8_000));
        Vec3 b = a + new Vec3(R(-6_000, 6_000), R(-6_000, 6_000), R(-1_500, 1_500));
        bool fine = f.OpticalDepth(a, b, 600.0, 3.0, 25.0) >= 3.0;
        if (fine != f.OpticalDepth(a, b, 600.0, 3.0, step) >= 3.0) wrong++;
    }

    Console.WriteLine($"Line-of-sight step {step:F0} m: {100.0 * wrong / n:F1} % of answers differ from a 25 m step.");
}

// --- message size
Console.WriteLine("\n## Network message");
int today = NetProtocol.EncodeWeatherMap(shipped, 1).Length;
int today64 = NetProtocol.EncodeWeatherMap(worst, 1).Length;
int layerCount = layers.Sum(l => l.Length);
const int profileLevels = 8;
Console.WriteLine($"| today, shipped map with 14 regions | {today} bytes |");
Console.WriteLine($"| today's format, 64 regions, 6 layers each | {today64} bytes |");
int doubles = today64 + layerCount * (1 + 5 * 8) + 64 * profileLevels * 5 * 8;
Console.WriteLine($"| version 3 fields and {profileLevels}-level profiles as doubles | {doubles} bytes |");
byte[] packedLayers = PackLayers();
int withoutLayers = today64 - layerCount * 25;
Console.WriteLine($"| packed layers ({packedLayers.Length / layerCount} bytes each) and profiles (10 bytes per level), other fields unchanged | {withoutLayers + packedLayers.Length + 64 * profileLevels * 10} bytes |");
Console.WriteLine($"(sink {sink:F3})");

if (images is not null) WriteImages(images);
return;

(WeatherRegion[], LayerV3[][]) WorstCase()
{
    var rs = new WeatherRegion[64];
    var ls = new LayerV3[64][];
    for (int i = 0; i < 64; i++)
    {
        // 8 x 8 regions over western Europe, so several overlap everywhere.
        double thunder = i % 3 == 0 ? 0.8 : 0.2;
        var old = new CloudLayerSpec[6];
        ls[i] = new LayerV3[6];
        for (int l = 0; l < 6; l++)
        {
            double b = 400 + l * 1_800 + R(0, 300);
            double t = b + R(300, 1_500);
            double cover = R(0.1, 0.9);
            old[l] = new CloudLayerSpec(b, t, cover);
            ls[i][l] = new LayerV3((byte)((i + l) % 18), b, t, cover, R(0.5, 1.5), R(0, 200), R(0, 600), R(1.5, 12), R(0, 180));
        }

        rs[i] = new WeatherRegion($"synthetic-region-{i:D2}", 40.0 + (i / 8) * 2.2, -8.0 + (i % 8) * 3.2, 90.0, 320.0,
            R(2, 18), R(200, 320), cloudLayers: old, precipitationIntensity: 0.3, thunderstormActivity: thunder);
    }

    return (rs, ls);
}

double Tau(double e, double n, double t)
{
    int count = f.SampleColumn(e, n, t, column);
    double tau = 0.0;
    for (int l = 0; l < count; l++) tau += (column[l].TopM - column[l].BaseM) * column[l].ExtinctionPerM;
    return tau;
}

static double Cover(CloudOrganisation kind, double cellKm, double cover, ulong seed, double time, double shear)
{
    double threshold = CloudPattern.Threshold(cover);
    int hit = 0;
    for (int y = 0; y < 400; y++)
    {
        for (int x = 0; x < 400; x++)
        {
            double e = x * 500.0, n = y * 500.0;
            if (CloudPattern.Value(kind, e, n, 10 + shear * n, 4 - shear * e, cellKm * 1_000, 0.8, 0.6, 1_000 + seed * 17, time) > threshold) hit++;
        }
    }

    return hit / 160_000.0;
}

byte[] PackLayers()
{
    // type, base, top (m), cover, density (1/65535 steps), variations (m), cell (10 m), alignment (0.01 deg)
    var data = new byte[layerCount * 17];
    int o = 0;
    foreach (LayerV3 l in layers.SelectMany(x => x))
    {
        data[o++] = l.Type;
        foreach (double v in new[] { l.BaseM, l.TopM, l.Cover * 65_535, l.Density * 16_384, l.BaseVarM, l.TopVarM, l.CellKm * 100, l.AlignDeg * 100 })
        {
            BinaryPrimitives.WriteUInt16LittleEndian(data.AsSpan(o), checked((ushort)(v + 0.5)));
            o += 2;
        }
    }

    return data;
}

void WriteImages(string dir)
{
    Directory.CreateDirectory(dir);
    foreach ((string name, CloudOrganisation kind, double cell, double shear, double time) in new[]
    {
        ("sheet", CloudOrganisation.Sheet, 8.0, 0.0, 1_000.0), ("cells", CloudOrganisation.RandomCells, 3.0, 0.0, 1_000.0),
        ("rows", CloudOrganisation.Rows, 4.0, 0.0, 1_000.0), ("closed", CloudOrganisation.ClosedCells, 15.0, 0.0, 1_000.0),
        ("waves", CloudOrganisation.Waves, 9.0, 0.0, 1_000.0), ("cells-2h-shear", CloudOrganisation.RandomCells, 3.0, 1.0e-4, 7_200.0),
    })
    {
        double th = CloudPattern.Threshold(0.4);
        Pgm(Path.Combine(dir, name + ".pgm"), (x, y) => 0.45 * (CloudPattern.Value(kind, x * 250.0, y * 250.0,
            10 + shear * y * 250.0, 4 - shear * x * 250.0, cell * 1_000, 0.8, 0.6, 9, time) - th) + 0.15);
    }

    f = new CloudFieldPrototype(regions, layers, 77UL);
    Pgm(Path.Combine(dir, "column.pgm"), (x, y) =>
    {
        double tau = Tau(East0 + x * 250.0, North0 + y * 250.0, 600.0);
        return tau / (tau + 25.0);
    });
}

static void Pgm(string path, Func<int, int, double> value)
{
    using var s = File.Create(path);
    s.Write("P5 512 512 255\n"u8);
    for (int y = 511; y >= 0; y--)
        for (int x = 0; x < 512; x++) s.WriteByte((byte)(DeterministicMath.Clamp(value(x, y), 0.0, 1.0) * 255));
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
