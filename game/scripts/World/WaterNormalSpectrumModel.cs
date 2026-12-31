using System;

namespace IronSkies.Game.World;

/// <summary>
/// Pure, engine-free, deterministic 2D IFFT directional ocean/lake wave normal-map generator.
/// Synthesizes seamless tileable normal maps from a band-limited directional Phillips-like wave
/// spectrum with independent random phases and exact Fourier-space slopes, eliminating the
/// axis-aligned lattice and 4x4 modulation artifacts of periodic value noise.
/// </summary>
public static class WaterNormalSpectrumModel
{
    public readonly record struct SpectrumSpec(
        int Size,
        ulong Seed,
        float MinWaveNumber,
        float MaxWaveNumber,
        float RolloffWaveNumber,
        float AmplitudeExponent,
        float CrossSeaEnergy,
        float DirectionalExponent,
        float TargetMeanSlope);

    /// <summary>Mid-to-high frequency wind chop and capillary wave spectrum.</summary>
    public static readonly SpectrumSpec FineChop = new(
        Size: 512,
        Seed: 19440606UL,
        MinWaveNumber: 5.0f,
        MaxWaveNumber: 156.0f,
        RolloffWaveNumber: 108.0f,
        AmplitudeExponent: -1.62f,
        CrossSeaEnergy: 0.28f,
        DirectionalExponent: 2.0f,
        TargetMeanSlope: 0.42f);

    /// <summary>Lower-frequency rolling gravity waves and wind swell spectrum.</summary>
    public static readonly SpectrumSpec BroadSwell = new(
        Size: 512,
        Seed: 19450508UL,
        MinWaveNumber: 2.0f,
        MaxWaveNumber: 46.0f,
        RolloffWaveNumber: 32.0f,
        AmplitudeExponent: -1.82f,
        CrossSeaEnergy: 0.16f,
        DirectionalExponent: 3.5f,
        TargetMeanSlope: 0.36f);

    /// <summary>
    /// Builds a seamless RGBA8 tangent-space normal map (<c>Size * Size * 4</c> bytes)
    /// where R encodes across-wind slope (X), G encodes along-wind slope (Y), and B encodes Z.
    /// </summary>
    public static byte[] BuildNormalRgba(in SpectrumSpec spec)
    {
        int n = spec.Size;
        if (n < 16 || (n & (n - 1)) != 0)
            throw new ArgumentOutOfRangeException(nameof(spec), "Spectrum size must be a power of two >= 16.");

        int count = n * n;
        var gxRe = new double[count];
        var gxIm = new double[count];
        var gyRe = new double[count];
        var gyIm = new double[count];

        ulong rng = spec.Seed != 0 ? spec.Seed : 0x9E3779B97F4A7C15UL;
        int half = n / 2;
        float minK = MathF.Max(1.0f, spec.MinWaveNumber);
        float maxK = MathF.Min(half - 1.0f, spec.MaxWaveNumber);
        float rollK = MathF.Max(minK + 1.0f, spec.RolloffWaveNumber);
        float cross = Math.Clamp(spec.CrossSeaEnergy, 0.0f, 1.0f);

        // Populate Hermitian-symmetric Fourier modes for exact real slopes dH/dx and dH/dy.
        for (int v = 0; v <= half; v++)
        {
            int ky = v <= half ? v : v - n;
            int negV = (n - v) & (n - 1);
            bool selfConjRow = v == 0 || v == half;
            int uMax = selfConjRow ? half : n - 1;

            for (int u = 0; u <= uMax; u++)
            {
                if (selfConjRow && (u == 0 || u == half))
                    continue; // DC and pure Nyquist corners stay zero.

                int kx = u <= half ? u : u - n;
                double k2 = (double)kx * kx + (double)ky * ky;
                double k = Math.Sqrt(k2);
                if (k < minK - 0.5 || k > maxK)
                    continue;

                // Smooth band-limit tapers prevent Gibbs ringing and Nyquist grid aliasing.
                double lowTaper = SmoothStep(minK - 0.5, minK + 2.0, k);
                double highTaper = 1.0 - SmoothStep(maxK * 0.84, maxK, k);
                double rolloff = Math.Exp(-(k / rollK) * (k / rollK));

                // Directional spreading around +Y (wind propagation axis -> crests elongated along X).
                double cosTheta = Math.Abs(ky) / k;
                double dirWeight = cross + (1.0 - cross) * Math.Pow(cosTheta, spec.DirectionalExponent);
                double amp = Math.Sqrt(dirWeight * lowTaper * highTaper * rolloff)
                    * Math.Pow(k, spec.AmplitudeExponent);

                NextGaussianPair(ref rng, out double gRe, out double gIm);
                double hRe = gRe * amp;
                double hIm = gIm * amp;

                // Gx = i * kx * H = (-kx * hIm, +kx * hRe), Gy = i * ky * H = (-ky * hIm, +ky * hRe).
                int idx = v * n + u;
                gxRe[idx] = -kx * hIm;
                gxIm[idx] = kx * hRe;
                gyRe[idx] = -ky * hIm;
                gyIm[idx] = ky * hRe;

                int negU = (n - u) & (n - 1);
                int conjIdx = negV * n + negU;
                if (conjIdx != idx)
                {
                    // Conjugate of (i * k * H(k)) equals i * (-k) * conj(H(k)).
                    gxRe[conjIdx] = gxRe[idx];
                    gxIm[conjIdx] = -gxIm[idx];
                    gyRe[conjIdx] = gyRe[idx];
                    gyIm[conjIdx] = -gyIm[idx];
                }
            }
        }

        InverseFft2D(gxRe, gxIm, n);
        InverseFft2D(gyRe, gyIm, n);

        double sumMag = 0.0;
        for (int i = 0; i < count; i++)
        {
            double dx = gxRe[i];
            double dy = gyRe[i];
            sumMag += Math.Sqrt(dx * dx + dy * dy);
        }

        double meanMag = sumMag / count;
        double scale = spec.TargetMeanSlope / Math.Max(meanMag, 1e-12);

        var rgba = new byte[count * 4];
        for (int i = 0; i < count; i++)
        {
            double nx = -gxRe[i] * scale;
            double ny = -gyRe[i] * scale;
            double invLen = 1.0 / Math.Sqrt(nx * nx + ny * ny + 1.0);
            nx *= invLen;
            ny *= invLen;
            double nz = invLen;

            int o = i * 4;
            rgba[o] = EncodeUnitComponent(nx);
            rgba[o + 1] = EncodeUnitComponent(ny);
            rgba[o + 2] = EncodeUnitComponent(nz);
            rgba[o + 3] = 255;
        }

        return rgba;
    }

    private static byte EncodeUnitComponent(double v)
    {
        int q = (int)Math.Round((Math.Clamp(v, -1.0, 1.0) * 0.5 + 0.5) * 255.0);
        return (byte)Math.Clamp(q, 0, 255);
    }

    private static void InverseFft2D(double[] re, double[] im, int n)
    {
        var lineRe = new double[n];
        var lineIm = new double[n];
        int[] bitRev = BuildBitReversal(n);
        BuildTwiddles(n, out double[] cosTable, out double[] sinTable);

        // Rows
        for (int y = 0; y < n; y++)
        {
            int row = y * n;
            Array.Copy(re, row, lineRe, 0, n);
            Array.Copy(im, row, lineIm, 0, n);
            InverseFft1D(lineRe, lineIm, n, bitRev, cosTable, sinTable);
            Array.Copy(lineRe, 0, re, row, n);
            Array.Copy(lineIm, 0, im, row, n);
        }

        // Columns
        for (int x = 0; x < n; x++)
        {
            for (int y = 0; y < n; y++)
            {
                int idx = y * n + x;
                lineRe[y] = re[idx];
                lineIm[y] = im[idx];
            }

            InverseFft1D(lineRe, lineIm, n, bitRev, cosTable, sinTable);

            for (int y = 0; y < n; y++)
            {
                int idx = y * n + x;
                re[idx] = lineRe[y];
                im[idx] = lineIm[y];
            }
        }
    }

    private static void InverseFft1D(
        double[] re,
        double[] im,
        int n,
        int[] bitRev,
        double[] cosTable,
        double[] sinTable)
    {
        for (int i = 0; i < n; i++)
        {
            int j = bitRev[i];
            if (j > i)
            {
                (re[i], re[j]) = (re[j], re[i]);
                (im[i], im[j]) = (im[j], im[i]);
            }
        }

        for (int len = 2; len <= n; len <<= 1)
        {
            int half = len >> 1;
            int step = n / len;
            for (int i = 0; i < n; i += len)
            {
                int tw = 0;
                for (int j = 0; j < half; j++)
                {
                    double wr = cosTable[tw];
                    double wi = sinTable[tw];
                    tw += step;

                    int even = i + j;
                    int odd = even + half;
                    double tr = re[odd] * wr - im[odd] * wi;
                    double ti = re[odd] * wi + im[odd] * wr;

                    re[odd] = re[even] - tr;
                    im[odd] = im[even] - ti;
                    re[even] += tr;
                    im[even] += ti;
                }
            }
        }

        double invN = 1.0 / n;
        for (int i = 0; i < n; i++)
        {
            re[i] *= invN;
            im[i] *= invN;
        }
    }

    private static int[] BuildBitReversal(int n)
    {
        int bits = 0;
        for (int m = n; m > 1; m >>= 1)
            bits++;

        var rev = new int[n];
        for (int i = 0; i < n; i++)
        {
            int x = i;
            int r = 0;
            for (int b = 0; b < bits; b++)
            {
                r = (r << 1) | (x & 1);
                x >>= 1;
            }
            rev[i] = r;
        }
        return rev;
    }

    private static void BuildTwiddles(int n, out double[] cosTable, out double[] sinTable)
    {
        int half = n / 2;
        cosTable = new double[half];
        sinTable = new double[half];
        double factor = 2.0 * Math.PI / n;
        for (int k = 0; k < half; k++)
        {
            double angle = factor * k;
            cosTable[k] = Math.Cos(angle);
            sinTable[k] = Math.Sin(angle); // +sin for inverse FFT e^{+i 2 pi k / N}
        }
    }

    private static void NextGaussianPair(ref ulong state, out double g0, out double g1)
    {
        double u1 = Math.Max(NextUnitDouble(ref state), 1e-12);
        double u2 = NextUnitDouble(ref state);
        double mag = Math.Sqrt(-2.0 * Math.Log(u1));
        double theta = 2.0 * Math.PI * u2;
        g0 = mag * Math.Cos(theta);
        g1 = mag * Math.Sin(theta);
    }

    private static double NextUnitDouble(ref ulong state)
    {
        state += 0x9E3779B97F4A7C15UL;
        ulong z = state;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
        z ^= z >> 31;
        return (z >> 11) * (1.0 / (1UL << 53));
    }

    private static double SmoothStep(double edge0, double edge1, double x)
    {
        if (edge1 <= edge0)
            return x >= edge1 ? 1.0 : 0.0;
        double t = Math.Clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}
