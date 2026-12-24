using System.Numerics;

// Follows single light paths (Monte Carlo) through a round cloud and a flat layer and compares the result
// with the formula of volumetric_clouds_light.glslinc, copied below. Light of the sun is 1 on a facing
// white surface; "sky" is the share of the diffuse light that comes from above. The error is the root mean
// square over the view directions of one row.
//
//   dotnet run -c Release --project tools/cloud_light_reference [paths per direction, default 4000]

const double G = 0.85;    // forward scattering of droplets
const double Turn = 0.15; // 1 - G
int paths = args.Length > 0 ? int.Parse(args[0]) : 4_000;

Console.WriteLine("shape  depth  sun deg   sun light: exact  shader  error    sky: exact  shader");
foreach (bool sheet in (bool[])[false, true])
{
    foreach (double depth in (double[])(sheet ? [3, 10, 30, 80] : [6, 20, 60, 160]))
    {
        foreach (double sunDeg in (double[])[60, 25, 8])
        {
            Vector3 sun = Direction(0, sunDeg);
            List<(Vector3 Start, Vector3 View)> rays = Rays(sheet);
            var rows = new (double Sun, double Sky, double ShaderSun, double ShaderSky)[rays.Count];
            Parallel.For(0, rays.Count, i =>
            {
                (Vector3 start, Vector3 view) = rays[i];
                (rows[i].Sun, rows[i].Sky) = Exact(sheet, depth, start, view, sun, new Random(1_000 + i));
                (rows[i].ShaderSun, rows[i].ShaderSky) = Shader(sheet, depth, start, view, sun);
            });
            double error = Math.Sqrt(rows.Average(r => (r.ShaderSun - r.Sun) * (r.ShaderSun - r.Sun)));
            Console.WriteLine(
                $"{(sheet ? "layer" : "round")}  {depth,5}  {sunDeg,7}  {rows.Average(r => r.Sun),17:F3} "
                + $"{rows.Average(r => r.ShaderSun),7:F3} {error,6:F3}  {rows.Average(r => r.Sky),10:F3} "
                + $"{rows.Average(r => r.ShaderSky),7:F3}");
        }
    }
}

// A ball of radius 1 is seen in 7 directions through 21 points each, a layer from 0 to 1 in 10 directions.
static List<(Vector3, Vector3)> Rays(bool sheet)
{
    var rays = new List<(Vector3, Vector3)>();
    if (sheet)
    {
        foreach ((double az, double el) in ((double, double)[])
            [(0, 80), (0, 30), (90, 30), (180, 30), (0, 8), (180, 8), (0, -80), (0, -30), (90, -30), (180, -30)])
        {
            rays.Add((new Vector3(0, 0, el > 0 ? 0 : 1), Direction(az, el)));
        }

        return rays;
    }

    foreach ((double az, double el) in ((double, double)[])
        [(0, 0), (60, 0), (120, 0), (180, 0), (90, 40), (0, -50), (180, 30)])
    {
        Vector3 view = Direction(az, el);
        (Vector3 right, Vector3 up) = Across(view);
        foreach (float x in (float[])[-0.85f, -0.5f, 0, 0.5f, 0.85f])
        {
            foreach (float y in (float[])[-0.85f, -0.5f, 0, 0.5f, 0.85f])
            {
                float r2 = x * x + y * y;
                if (r2 < 0.9f)
                {
                    rays.Add((right * x + up * y - view * MathF.Sqrt(1 - r2), view));
                }
            }
        }
    }

    return rays;
}

(double Sun, double Sky) Exact(bool sheet, double depth, Vector3 start, Vector3 view, Vector3 sun, Random random)
{
    double perUnit = sheet ? depth : 0.5 * depth;
    double sunLight = 0.0;
    int up = 0, down = 0;
    for (int n = 0; n < paths; n++)
    {
        Vector3 p = start, d = view;
        for (int hits = 0; ; hits++)
        {
            double free = -Math.Log(1.0 - random.NextDouble()) / perUnit;
            if (free >= WayOut(sheet, p, d) || hits > 50_000)
            {
                _ = hits == 0 ? 0 : d.Z > 0 ? up++ : down++;
                break;
            }

            p += d * (float)free;
            sunLight += Math.PI * Phase(Vector3.Dot(d, sun), G) * Math.Exp(-perUnit * WayOut(sheet, p, sun));

            // A new direction with the likelihood of the phase function.
            double q = (1 - G * G) / (1 - G + 2 * G * random.NextDouble());
            double cos = (1 + G * G - q * q) / (2 * G), sin = Math.Sqrt(Math.Max(0, 1 - cos * cos));
            double turn = 2 * Math.PI * random.NextDouble();
            (Vector3 a, Vector3 b) = Across(d);
            d = Vector3.Normalize(
                d * (float)cos + a * (float)(sin * Math.Cos(turn)) + b * (float)(sin * Math.Sin(turn)));
        }
    }

    return (sunLight / paths, up / (double)Math.Max(up + down, 1));
}

// The formula of the shader, with its own way through the cloud in 200 looks.
(double Sun, double Sky) Shader(bool sheet, double depth, Vector3 start, Vector3 view, Vector3 sun)
{
    const int Looks = 200;
    double perUnit = sheet ? depth : 0.5 * depth;
    double way = WayOut(sheet, start + view * 1e-4f, view), step = way / Looks, left = 1.0;
    double cos = Vector3.Dot(view, sun), sunLight = 0.0, sky = 0.0, weights = 0.0;
    for (int i = 0; i < Looks; i++)
    {
        Vector3 p = start + view * (float)((i + 0.5) * step);
        double part = left * (1 - Math.Exp(-perUnit * step));
        left -= part;
        double to = perUnit * WayOut(sheet, p, sun), away = perUnit * WayOut(sheet, p, -sun);
        double above = perUnit * WayOut(sheet, p, Vector3.UnitZ), below = perUnit * WayOut(sheet, p, -Vector3.UnitZ);

        double orders = Math.PI * (Math.Min(Phase(cos, 0.85), 4.0) * Math.Exp(-to)
            + 0.486 * Phase(cos, 0.741) * Math.Exp(-0.300 * to) + 0.750 * Phase(cos, 0.406) * Math.Exp(-0.082 * to));
        double turned = Turn * (to + away);
        double diffuse = 0.749 * Share(to, away, 1.57) * turned / (turned + 3.14);
        sunLight += part * (sheet
            ? orders * (0.27 + 1.38 * sun.Z) + diffuse * sun.Z * (0.71 + 0.99 * sun.Z)
            : orders + 0.69 * diffuse);
        sky += part * Share(above, below, sheet ? 1.43 : 4.2);
        weights += part;
    }

    return (sunLight, sky / weights);
}

static double Share(double to, double away, double q) => (Turn * away + q) / (Turn * (to + away) + 2 * q);

static double Phase(double cos, double g)
{
    double d = 1 + g * g - 2 * g * cos;
    return (1 - g * g) / (4 * Math.PI * d * Math.Sqrt(d));
}

static double WayOut(bool sheet, Vector3 p, Vector3 d)
{
    if (sheet)
    {
        return d.Z > 1e-6 ? Math.Max(1 - p.Z, 0) / d.Z : d.Z < -1e-6 ? Math.Max(p.Z, 0) / -d.Z : 1e6;
    }

    double b = Vector3.Dot(p, d);
    return -b + Math.Sqrt(Math.Max(b * b - p.LengthSquared() + 1, 0));
}

static (Vector3, Vector3) Across(Vector3 d)
{
    Vector3 a = Vector3.Normalize(Vector3.Cross(d, MathF.Abs(d.Z) < 0.9f ? Vector3.UnitZ : Vector3.UnitX));
    return (a, Vector3.Cross(a, d));
}

static Vector3 Direction(double azimuthDeg, double elevationDeg)
{
    double a = azimuthDeg * Math.PI / 180, e = elevationDeg * Math.PI / 180;
    return new Vector3((float)(Math.Cos(e) * Math.Cos(a)), (float)(Math.Cos(e) * Math.Sin(a)), (float)Math.Sin(e));
}
