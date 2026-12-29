using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>Linear RGB triple (scene light, not sRGB).</summary>
public readonly record struct LinearRgb(double R, double G, double B)
{
    public double Luminance => 0.2126 * R + 0.7152 * G + 0.0722 * B;

    public double Max => DeterministicMath.Max(R, DeterministicMath.Max(G, B));

    public static LinearRgb operator +(LinearRgb a, LinearRgb b) => new(a.R + b.R, a.G + b.G, a.B + b.B);

    public static LinearRgb operator *(LinearRgb a, LinearRgb b) => new(a.R * b.R, a.G * b.G, a.B * b.B);

    public static LinearRgb operator *(LinearRgb a, double s) => new(a.R * s, a.G * s, a.B * s);

    public static LinearRgb Lerp(LinearRgb a, LinearRgb b, double t) => a * (1.0 - t) + b * t;
}

/// <summary>
/// What the air holds besides its gases. Visibility is the Koschmieder distance (5 % contrast) at the
/// surface. Cloud values describe the layer above the haze: below its base the sun is weakened to
/// <see cref="CloudSunTransmission"/> and the rest returns as diffuse light.
/// </summary>
public readonly record struct AtmosphereMedium(
    double SurfaceVisibilityKm,
    double HazeTopM,
    double CloudBaseM = 0.0,
    double CloudSunTransmission = 1.0);

/// <summary>
/// Sunlight through the Earth's air: Rayleigh scattering, haze (Mie) and ozone in a spherical
/// atmosphere, with higher scattering orders after Hillaire (2020). All results are per unit of light
/// arriving at the top of the atmosphere, in the convention of the renderer: a white surface that faces
/// a light of energy 1 has radiance 1. An instance owns its tables and allocates only when created. It
/// is not thread-safe; one worker uses it at a time.
/// </summary>
public sealed class AtmosphereModel
{
    public const double EarthRadiusM = 6_371_000.0;
    public const double TopM = 80_000.0;
    public const double GroundAlbedo = 0.14;

    /// <summary>
    /// Haze thins by e in this height above its top, a soft inversion; see also <see cref="WeatherVisibility.ShareAboveHaze"/>.
    /// </summary>
    public const double HazeScaleHeightM = 1_000.0;

    /// <summary>-ln(0.05): at the reported visibility a dark object keeps 5 % contrast.</summary>
    public const double ContrastConstant = 2.995732273553991;

    public const double MieAnisotropy = 0.62;

    /// <summary>Share of the light on top of a cloud layer that leaves its underside.</summary>
    public const double CloudDiffuseTransmission = 0.42;

    private const double RayleighScaleM = 8_000.0;
    private const double AerosolAlbedo = 0.89;
    private const double InverseFourPi = 0.079577471545947673;

    /// <summary>
    /// Clear-sky share of gas scattering (<c>atmo_air_gas.rgb</c>) originating from direct sunlight
    /// rather than isotropic multiple scattering or cloud-ceiling diffuse fill.
    /// </summary>
    public const double ClearGasDirectShare = 0.60;

    /// <summary>
    /// Effective direct-sun share of <c>atmo_air_gas.rgb</c> for a given cloud-layer direct-sun
    /// transmission (<c>0</c> = solid overcast, <c>1</c> = clear sky). Used both for Rayleigh phase
    /// anisotropy and shadow-aware foreground haze attenuation (Spec 0154) so solid overcast mist is
    /// never double-dimmed.
    /// </summary>
    public static double DirectGasShare(double cloudSunTransmission)
    {
        double t = DeterministicMath.Clamp(cloudSunTransmission, 0.0, 1.0);
        return ClearGasDirectShare * t / (0.35 + 0.65 * t);
    }

    private const int TransMu = 64;
    private const int TransHeight = 32;
    private const int MultiMu = 24;
    private const int MultiHeight = 12;

    // Per metre at sea level, for 680, 550 and 440 nm (Bruneton 2017).
    private static readonly LinearRgb Rayleigh = new(5.802e-6, 13.558e-6, 33.1e-6);
    private static readonly LinearRgb Ozone = new(0.650e-6, 1.881e-6, 0.085e-6);

    private readonly double[] _trans = new double[TransMu * TransHeight * 3];
    private readonly double[] _multi = new double[MultiMu * MultiHeight * 3];
    private AtmosphereMedium _medium;
    private LinearRgb _haze;
    private bool _ready;

    public AtmosphereMedium Medium => _medium;

    /// <summary>Haze extinction at the surface, per metre.</summary>
    public LinearRgb HazeExtinction => _haze;

    /// <summary>Recalculates the tables when the air changed. Cloud values need no new tables.</summary>
    public void SetMedium(in AtmosphereMedium medium)
    {
        bool sameAir = _ready
            && _medium.SurfaceVisibilityKm == medium.SurfaceVisibilityKm
            && _medium.HazeTopM == medium.HazeTopM;
        _medium = medium;
        if (sameAir)
        {
            return;
        }

        double visibilityKm = DeterministicMath.Clamp(medium.SurfaceVisibilityKm, 0.05, 280.0);
        double green = DeterministicMath.Max(
            ContrastConstant / (visibilityKm * 1_000.0) - Rayleigh.G, 1.0e-6);
        // Fine maritime/continental haze scatters blue moderately more than red (Angstrom ~0.6);
        // fog droplets are too large for strong wavelength dependence. Green stays exact for visibility.
        double fine = WeatherVisualParams.SmoothStep(4.0, 25.0, visibilityKm);
        _haze = new LinearRgb(green * (1.0 - 0.12 * fine), green, green * (1.0 + 0.14 * fine));
        BuildTransmittance();
        BuildMultipleScattering();
        _ready = true;
    }

    /// <summary>Densities at a height, relative to sea level.</summary>
    private void Densities(double heightM, out double rayleigh, out double haze, out double ozone)
    {
        double h = DeterministicMath.Max(heightM, 0.0);
        rayleigh = DeterministicMath.Exp(-h / RayleighScaleM);
        haze = WeatherVisibility.ShareAboveHaze(_medium.SurfaceVisibilityKm, h - _medium.HazeTopM, HazeScaleHeightM);
        ozone = DeterministicMath.Max(0.0, 1.0 - DeterministicMath.Abs(h - 25_000.0) / 15_000.0);
    }

    private static double HorizonMu(double heightM)
    {
        double ratio = EarthRadiusM / (EarthRadiusM + DeterministicMath.Max(heightM, 0.0));
        return -DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - ratio * ratio));
    }

    private void BuildTransmittance()
    {
        for (int y = 0; y < TransHeight; y++)
        {
            double v = (double)y / (TransHeight - 1);
            double h = v * v * TopM;
            double r0 = EarthRadiusM + h;
            double horizon = HorizonMu(h);
            for (int x = 0; x < TransMu; x++)
            {
                double u = (double)x / (TransMu - 1);
                double mu = horizon + (1.0 - horizon) * u * u;
                double length = DistanceToTop(r0, mu);
                double sumRayleigh = 0.0, sumHaze = 0.0, sumOzone = 0.0;
                const int steps = 48;
                double previous = 0.0;
                for (int i = 1; i <= steps; i++)
                {
                    double s = (double)i / steps;
                    double t = length * s * s;
                    double middle = 0.5 * (t + previous);
                    double r = DeterministicMath.Sqrt(r0 * r0 + 2.0 * r0 * middle * mu + middle * middle);
                    Densities(r - EarthRadiusM, out double dr, out double dh, out double doz);
                    double dt = t - previous;
                    sumRayleigh += dr * dt;
                    sumHaze += dh * dt;
                    sumOzone += doz * dt;
                    previous = t;
                }

                int o = (y * TransMu + x) * 3;
                _trans[o] = DeterministicMath.Exp(
                    -(Rayleigh.R * sumRayleigh + _haze.R * sumHaze + Ozone.R * sumOzone));
                _trans[o + 1] = DeterministicMath.Exp(
                    -(Rayleigh.G * sumRayleigh + _haze.G * sumHaze + Ozone.G * sumOzone));
                _trans[o + 2] = DeterministicMath.Exp(
                    -(Rayleigh.B * sumRayleigh + _haze.B * sumHaze + Ozone.B * sumOzone));
            }
        }
    }

    private static double DistanceToTop(double r0, double mu)
    {
        const double top = EarthRadiusM + TopM;
        return -r0 * mu + DeterministicMath.Sqrt(
            DeterministicMath.Max(0.0, r0 * r0 * (mu * mu - 1.0) + top * top));
    }

    /// <summary>
    /// Share of direct light that reaches a height from a body at sine of elevation
    /// <paramref name="mu"/>, without clouds. Falls to zero while the disc sets behind the Earth.
    /// </summary>
    public LinearRgb Transmittance(double heightM, double mu)
    {
        double h = DeterministicMath.Clamp(heightM, 0.0, TopM);
        double horizon = HorizonMu(h);
        // Refraction lifts the disc by half a degree; its own width is another half.
        double visible = WeatherVisualParams.SmoothStep(-0.0138, 0.0, mu - horizon);
        if (visible <= 0.0)
        {
            return default;
        }

        double u = DeterministicMath.Sqrt(
            DeterministicMath.Clamp((mu - horizon) / (1.0 - horizon), 0.0, 1.0)) * (TransMu - 1);
        double v = DeterministicMath.Sqrt(h / TopM) * (TransHeight - 1);
        return Sample(_trans, TransMu, TransHeight, u, v) * visible;
    }

    private static LinearRgb Sample(double[] table, int width, int height, double u, double v)
    {
        int x = (int)u, y = (int)v;
        x = x > width - 2 ? width - 2 : x;
        y = y > height - 2 ? height - 2 : y;
        double fx = u - x, fy = v - y;
        double w00 = (1.0 - fx) * (1.0 - fy), w10 = fx * (1.0 - fy), w01 = (1.0 - fx) * fy, w11 = fx * fy;
        int a = (y * width + x) * 3, b = a + width * 3;
        return new LinearRgb(
            table[a] * w00 + table[a + 3] * w10 + table[b] * w01 + table[b + 3] * w11,
            table[a + 1] * w00 + table[a + 4] * w10 + table[b + 1] * w01 + table[b + 4] * w11,
            table[a + 2] * w00 + table[a + 5] * w10 + table[b + 2] * w01 + table[b + 5] * w11);
    }

    private static double MultiMuAt(int x) => -0.35 + 1.35 * x / (MultiMu - 1);

    private LinearRgb MultipleScattering(double heightM, double muSun)
    {
        double u = DeterministicMath.Clamp((muSun + 0.35) / 1.35, 0.0, 1.0) * (MultiMu - 1);
        double v = DeterministicMath.Sqrt(DeterministicMath.Clamp(heightM / TopM, 0.0, 1.0)) * (MultiHeight - 1);
        return Sample(_multi, MultiMu, MultiHeight, u, v);
    }

    private void BuildMultipleScattering()
    {
        const int zeniths = 12;
        const int azimuths = 4;
        const int steps = 18;
        for (int y = 0; y < MultiHeight; y++)
        {
            double v = (double)y / (MultiHeight - 1);
            double r0 = EarthRadiusM + DeterministicMath.Max(v * v * TopM, 1.0);
            for (int x = 0; x < MultiMu; x++)
            {
                double muSun = MultiMuAt(x);
                double sinSun = DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - muSun * muSun));
                LinearRgb second = default, transfer = default;
                for (int i = 0; i < zeniths; i++)
                {
                    double mu = -1.0 + 2.0 * (i + 0.5) / zeniths;
                    double sin = DeterministicMath.Sqrt(1.0 - mu * mu);
                    for (int j = 0; j < azimuths; j++)
                    {
                        double az = System.Math.PI * (j + 0.5) / azimuths;
                        double cosGamma = mu * muSun + sin * sinSun * DeterministicMath.Cos(az);
                        MarchSecondOrder(r0, mu, muSun, cosGamma, steps, ref second, ref transfer);
                    }
                }

                const double weight = 1.0 / (zeniths * azimuths);
                int o = (y * MultiMu + x) * 3;
                _multi[o] = second.R * weight / (1.0 - transfer.R * weight);
                _multi[o + 1] = second.G * weight / (1.0 - transfer.G * weight);
                _multi[o + 2] = second.B * weight / (1.0 - transfer.B * weight);
            }
        }
    }

    private void MarchSecondOrder(
        double r0, double mu, double muSun, double cosGamma, int steps,
        ref LinearRgb second, ref LinearRgb transfer)
    {
        double length = RayLength(r0, mu, out bool ground);
        double tr = 1.0, tg = 1.0, tb = 1.0;
        double previous = 0.0;
        for (int i = 1; i <= steps; i++)
        {
            double s = (double)i / steps;
            double t = length * s * s;
            double middle = 0.5 * (t + previous), dt = t - previous;
            previous = t;
            double r = DeterministicMath.Sqrt(r0 * r0 + 2.0 * r0 * middle * mu + middle * middle);
            double h = r - EarthRadiusM;
            Densities(h, out double dr, out double dh, out double doz);
            LinearRgb scatter = Rayleigh * dr + _haze * (dh * AerosolAlbedo);
            LinearRgb extinct = Rayleigh * dr + _haze * dh + Ozone * doz;
            LinearRgb sun = Transmittance(h, (r0 * muSun + middle * cosGamma) / r);
            double wr = Segment(ref tr, extinct.R, dt), wg = Segment(ref tg, extinct.G, dt);
            double wb = Segment(ref tb, extinct.B, dt);
            // Radiance per unit light energy: irradiance is pi times the energy, phase is 1 / (4 pi).
            second += new LinearRgb(scatter.R * sun.R * wr, scatter.G * sun.G * wg, scatter.B * sun.B * wb) * 0.25;
            transfer += new LinearRgb(scatter.R * wr, scatter.G * wg, scatter.B * wb);
        }

        if (ground)
        {
            double muGround = (r0 * muSun + length * cosGamma) / EarthRadiusM;
            if (muGround > 0.0)
            {
                second += Transmittance(0.0, muGround) * new LinearRgb(tr, tg, tb) * (muGround * GroundAlbedo);
            }
        }
    }

    /// <summary>Advances a transmittance over a step and returns the integral of it along the step.</summary>
    private static double Segment(ref double transmittance, double extinction, double length)
    {
        double e = DeterministicMath.Exp(-extinction * length);
        double integral = extinction > 1.0e-12 ? transmittance * (1.0 - e) / extinction : transmittance * length;
        transmittance *= e;
        return integral;
    }

    private static double RayLength(double r0, double mu, out bool ground)
    {
        double discriminant = r0 * r0 * (mu * mu - 1.0) + EarthRadiusM * EarthRadiusM;
        ground = mu < 0.0 && discriminant >= 0.0;
        return ground ? -r0 * mu - DeterministicMath.Sqrt(discriminant) : DistanceToTop(r0, mu);
    }

    public static double RayleighPhase(double cosGamma) => 0.75 * (1.0 + cosGamma * cosGamma);

    /// <summary>Haze phase function relative to equal scattering in all directions.</summary>
    public static double MiePhase(double cosGamma)
    {
        const double g = MieAnisotropy, g2 = g * g;
        double b = 1.0 + g2 - 2.0 * g * cosGamma;
        return 1.5 * (1.0 - g2) / (2.0 + g2) * (1.0 + cosGamma * cosGamma) / (b * DeterministicMath.Sqrt(b));
    }

    /// <summary>
    /// Light that the air adds along a ray, in two parts: gases and higher orders (with their phase), and
    /// first-order haze light without its phase function, which is too sharp for a table.
    /// </summary>
    /// <param name="heightM">Height of the eye above sea level.</param>
    /// <param name="mu">Sine of the ray's elevation.</param>
    /// <param name="muSun">Sine of the light's elevation.</param>
    /// <param name="cosGamma">Cosine of the angle between ray and light.</param>
    /// <param name="maxM">End of the ray, or a negative value for the whole ray and the ground it hits.</param>
    /// <param name="steps">Number of steps.</param>
    /// <param name="smooth">Gases and higher orders.</param>
    /// <param name="haze">Haze light, to be multiplied by <see cref="MiePhase"/>.</param>
    /// <param name="transmittance">Share of light that passes the whole ray.</param>
    public void Integrate(
        double heightM, double mu, double muSun, double cosGamma, double maxM, int steps,
        out LinearRgb smooth, out LinearRgb haze, out LinearRgb transmittance)
    {
        double r0 = EarthRadiusM + DeterministicMath.Max(heightM, 1.0);
        double length = RayLength(r0, mu, out bool ground);
        if (maxM >= 0.0 && maxM < length)
        {
            length = maxM;
            ground = false;
        }

        var state = new RayState(r0, mu, muSun, cosGamma);
        for (int i = 1; i <= steps; i++)
        {
            double s = (double)i / steps;
            Step(ref state, length * s * s);
        }

        if (ground && maxM < 0.0)
        {
            double muGround = (r0 * muSun + length * cosGamma) / EarthRadiusM;
            state.Smooth += GroundLight(muGround) * state.Transmittance * GroundAlbedo;
        }

        smooth = state.Smooth;
        haze = state.Haze;
        transmittance = state.Transmittance;
    }

    /// <summary>Light on level ground from sun, clouds and (roughly) sky, as radiance of a white surface.</summary>
    private LinearRgb GroundLight(double muSun)
    {
        LinearRgb sun = SunBelowClouds(0.0, muSun, out LinearRgb diffuse);
        return sun * DeterministicMath.Max(muSun, 0.0) + diffuse + MultipleScattering(0.0, muSun) * 1.2;
    }

    /// <summary>Direct light at a height after the cloud layer, and the diffuse light that replaces it.</summary>
    public LinearRgb SunBelowClouds(double heightM, double muSun, out LinearRgb diffuse)
    {
        LinearRgb sun = Transmittance(heightM, muSun);
        diffuse = default;
        if (heightM >= _medium.CloudBaseM || _medium.CloudSunTransmission >= 1.0)
        {
            return sun;
        }

        double hidden = 1.0 - _medium.CloudSunTransmission;
        // Haze scatters this light mostly onwards, so it loses little and no colour on the way down.
        double depth = _haze.G * DeterministicMath.Max(
            DeterministicMath.Min(_medium.CloudBaseM, _medium.HazeTopM) - heightM, 0.0);
        diffuse = Transmittance(_medium.CloudBaseM, muSun)
            * (hidden * CloudDiffuseTransmission * DeterministicMath.Max(muSun, 0.0) / (1.0 + 0.35 * depth));
        return sun * _medium.CloudSunTransmission;
    }

    private void Step(ref RayState ray, double endM)
    {
        double middle = 0.5 * (endM + ray.Distance), dt = endM - ray.Distance;
        ray.Distance = endM;
        double r = DeterministicMath.Sqrt(ray.R0 * ray.R0 + 2.0 * ray.R0 * middle * ray.Mu + middle * middle);
        double h = r - EarthRadiusM;
        Densities(h, out double dr, out double dh, out double doz);
        double muLocal = (ray.R0 * ray.MuSun + middle * ray.CosGamma) / r;
        LinearRgb gas = Rayleigh * dr;
        LinearRgb fine = _haze * (dh * AerosolAlbedo);
        LinearRgb extinct = gas + _haze * dh + Ozone * doz;
        LinearRgb sun = SunBelowClouds(h, muLocal, out LinearRgb diffuse);
        double open = h < _medium.CloudBaseM ? 0.35 + 0.65 * _medium.CloudSunTransmission : 1.0;
        LinearRgb multi = MultipleScattering(h, muLocal) * open + diffuse * 0.5;
        LinearRgb t = ray.Transmittance;
        double tr = t.R, tg = t.G, tb = t.B;
        var weight = new LinearRgb(
            Segment(ref tr, extinct.R, dt), Segment(ref tg, extinct.G, dt), Segment(ref tb, extinct.B, dt));
        ray.Transmittance = new LinearRgb(tr, tg, tb);
        ray.Smooth += (gas * sun * (0.25 * RayleighPhase(ray.CosGamma)) + (gas + fine) * multi) * weight;
        ray.Haze += fine * sun * weight * 0.25;
    }

    private struct RayState(double r0, double mu, double muSun, double cosGamma)
    {
        public readonly double R0 = r0, Mu = mu, MuSun = muSun, CosGamma = cosGamma;
        public double Distance = 0.0;
        public LinearRgb Smooth = default, Haze = default;
        public LinearRgb Transmittance = new(1.0, 1.0, 1.0);
    }

    /// <summary>
    /// Fills a table of the air between the eye and a point: rows are the ray's elevation
    /// (<see cref="RowSine"/>), columns the distance (<see cref="ColumnDistance"/>). The direction to the
    /// side of the light is used; the phase of the gases is averaged and applied by the reader.
    /// <paramref name="gas"/> gets RGB and the green transmittance, <paramref name="haze"/> RGB and the
    /// blue transmittance relative to green.
    /// </summary>
    public void BuildAerial(
        double heightM, double muSun, LinearRgb light, double maxM, int width, int height,
        double[] gas, double[] haze, bool add)
    {
        for (int y = 0; y < height; y++)
        {
            double mu = RowSine((double)y / (height - 1));
            var ray = new RayState(
                EarthRadiusM + DeterministicMath.Max(heightM, 1.0), mu, muSun, mu * muSun);
            for (int x = 0; x < width; x++)
            {
                double end = ColumnDistance((double)x / (width - 1), maxM);
                double start = ray.Distance;
                const int parts = 3;
                for (int i = 1; x > 0 && i <= parts; i++)
                {
                    Step(ref ray, start + (end - start) * i / parts);
                }

                LinearRgb through = ray.Transmittance;
                Store(gas, haze, (y * width + x) * 4, ray.Smooth * light, ray.Haze * light, through.G, add);
                haze[(y * width + x) * 4 + 3] = through.B / DeterministicMath.Max(through.G, 1.0e-9);
            }
        }
    }

    /// <summary>
    /// Fills a table of the whole sky and the ground below the horizon: rows as in
    /// <see cref="BuildAerial"/>, columns the compass angle from +X towards +Z, once around.
    /// </summary>
    public void BuildSky(
        double heightM, double lightX, double lightY, double lightZ, LinearRgb light, int width, int height,
        double[] gas, double[] haze, bool add)
    {
        for (int y = 0; y < height; y++)
        {
            double mu = RowSine((double)y / (height - 1));
            double level = DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - mu * mu));
            for (int x = 0; x < width; x++)
            {
                double az = 2.0 * System.Math.PI * (x + 0.5) / width;
                double cosGamma = mu * lightY
                    + level * (DeterministicMath.Cos(az) * lightX + DeterministicMath.Sin(az) * lightZ);
                Integrate(heightM, mu, lightY, cosGamma, -1.0, 28,
                    out LinearRgb smooth, out LinearRgb fine, out LinearRgb through);
                Store(gas, haze, (y * width + x) * 4, smooth * light, fine * light, through.G, add);
            }
        }
    }

    private static void Store(
        double[] gas, double[] haze, int o, LinearRgb smooth, LinearRgb fine, double through, bool add)
    {
        double keep = add ? 1.0 : 0.0;
        gas[o] = gas[o] * keep + smooth.R;
        gas[o + 1] = gas[o + 1] * keep + smooth.G;
        gas[o + 2] = gas[o + 2] * keep + smooth.B;
        gas[o + 3] = through;
        // A second light (the moon) has no peak of its own in the shader, so its haze light goes to the
        // smooth part.
        if (add)
        {
            gas[o] += fine.R;
            gas[o + 1] += fine.G;
            gas[o + 2] += fine.B;
            return;
        }

        haze[o] = fine.R;
        haze[o + 1] = fine.G;
        haze[o + 2] = fine.B;
        haze[o + 3] = 1.0;
    }

    /// <summary>Sine of elevation for a table row in 0 to 1: dense near the horizon, which is at 0.5.</summary>
    public static double RowSine(double v)
    {
        double s = 2.0 * v - 1.0;
        return s * DeterministicMath.Abs(s);
    }

    public static double ColumnDistance(double u, double maxM) => maxM * u * u;
}
