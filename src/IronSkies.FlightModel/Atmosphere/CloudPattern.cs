using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Seeded horizontal cloud pattern as a standard normal value: cloud exists where the value is above
/// the quantile of the wanted cover. Two generations with different seeds fade into each other, so a
/// pattern never moves with the wind for longer than one life span and cannot be torn apart by wind
/// that differs between places.
/// </summary>
internal static class CloudPattern
{
    public const double LifeSec = 2_400.0;
    private const int TableSize = 512;
    private static readonly double[][] GaussOfRaw = new double[5][];
    private static readonly double[] RawMin = new double[5];
    private static readonly double[] RawScale = new double[5];
    private static readonly double[] QuantileTable = new double[1025];

    static CloudPattern()
    {
        for (int i = 0; i <= 1024; i++)
        {
            QuantileTable[i] = InverseNormal(DeterministicMath.Clamp(i / 1024.0, 0.0005, 0.9995));
        }

        for (int kind = 0; kind < 5; kind++)
        {
            const int n = 200;
            double[] raw = new double[n * n];
            for (int i = 0; i < raw.Length; i++)
            {
                raw[i] = Raw((CloudOrganisation)kind, (i % n) * 0.73 + 0.11, (i / n) * 0.73 + 0.37, 99UL + (ulong)kind);
            }

            Array.Sort(raw);
            RawMin[kind] = raw[0];
            RawScale[kind] = (TableSize - 1) / (raw[^1] - raw[0]);
            double[] table = new double[TableSize];
            for (int t = 0; t < TableSize; t++)
            {
                double value = raw[0] + t / RawScale[kind];
                int lo = 0;
                int hi = raw.Length;
                while (lo < hi)
                {
                    int mid = (lo + hi) / 2;
                    if (raw[mid] <= value) lo = mid + 1; else hi = mid;
                }

                table[t] = InverseNormal(DeterministicMath.Clamp((double)lo / raw.Length, 0.0005, 0.9995));
            }

            GaussOfRaw[kind] = table;
        }
    }

    /// <summary>Value above which a normal variable lies with probability <paramref name="cover"/>.</summary>
    public static double Threshold(double cover)
    {
        double t = (1.0 - DeterministicMath.Clamp(cover, 0.0, 1.0)) * 1024.0;
        int i = (int)t;
        return i >= 1024 ? QuantileTable[1024] : QuantileTable[i] + (QuantileTable[i + 1] - QuantileTable[i]) * (t - i);
    }

    /// <summary>
    /// Pattern value (about N(0,1)) at a place, moved by the wind there. <paramref name="cosA"/> and
    /// <paramref name="sinA"/> belong to the compass direction in which rows and wave crests run.
    /// </summary>
    public static double Value(
        CloudOrganisation kind, double eastM, double northM, double windE, double windN,
        double cellM, double cosA, double sinA, ulong seed, double time)
    {
        double t = time / LifeSec;
        long genA = (long)DeterministicMath.Floor(t);
        double a = t - genA;
        double tb = t + 0.5;
        long genB = (long)DeterministicMath.Floor(tb);
        double b = tb - genB;
        double wa = 1.0 - DeterministicMath.Abs(2.0 * a - 1.0);
        double wb = 1.0 - wa;
        double inv = 1.0 / cellM;
        double sum = 0.0;
        if (wa > 1e-6)
        {
            sum += wa * Generation(kind, eastM, northM, windE, windN, (a - 0.5) * LifeSec, inv, cosA, sinA, seed + (ulong)genA * 2UL);
        }

        if (wb > 1e-6)
        {
            sum += wb * Generation(kind, eastM, northM, windE, windN, (b - 0.5) * LifeSec, inv, cosA, sinA, seed + (ulong)genB * 2UL + 1UL);
        }

        return sum / DeterministicMath.Sqrt(wa * wa + wb * wb);
    }

    private static double Generation(
        CloudOrganisation kind, double e, double n, double windE, double windN, double age,
        double inv, double cosA, double sinA, ulong seed)
    {
        double x = (e - windE * age) * inv;
        double y = (n - windN * age) * inv;
        double u = x * sinA + y * cosA;
        double v = x * cosA - y * sinA;
        double t = (Raw(kind, u, v, seed) - RawMin[(int)kind]) * RawScale[(int)kind];
        t = DeterministicMath.Clamp(t, 0.0, TableSize - 1.001);
        int i = (int)t;
        double[] table = GaussOfRaw[(int)kind];
        return table[i] + (table[i + 1] - table[i]) * (t - i);
    }

    // u runs along the alignment, v across; one unit is one cell.
    private static double Raw(CloudOrganisation kind, double u, double v, ulong seed)
    {
        double clusters = Noise(u * 0.23, v * 0.23, seed + 7UL);
        switch (kind)
        {
            case CloudOrganisation.Sheet:
                return clusters + 0.6 * Noise(u * 0.5, v * 0.5, seed) + 0.35 * Noise(u * 1.1, v * 1.1, seed + 3UL);
            case CloudOrganisation.Random:
                return 0.8 * clusters + Cells(u, v, seed, closed: false) + 0.18 * Noise(u * 2.1, v * 2.1, seed + 3UL);
            case CloudOrganisation.Rows:
                return 0.35 * clusters + 0.5 * DeterministicMath.Cos(DeterministicMath.TwoPi * (v + 1.1 * Noise(u * 0.2, v * 0.35, seed)))
                    + 0.9 * Noise(u * 0.55, v * 1.3, seed + 3UL);
            case CloudOrganisation.ClosedCells:
                return 0.3 * clusters + Cells(u, v, seed, closed: true) + 0.12 * Noise(u * 2.1, v * 2.1, seed + 3UL);
            default:
                // Crests across the wind, broken into lenses two to four times as long as they are wide.
                return 0.6 * clusters + 0.5 * DeterministicMath.Cos(DeterministicMath.TwoPi * (v + 0.6 * Noise(u * 0.22, v * 0.3, seed)))
                    + Noise(u * 0.42, v * 0.8, seed + 3UL);
        }
    }

    private static double Cells(double x, double y, ulong seed, bool closed)
    {
        double fx = DeterministicMath.Floor(x);
        double fy = DeterministicMath.Floor(y);
        long ix = (long)fx;
        long iy = (long)fy;
        double best = 9.0;
        double second = 9.0;
        for (int dy = -1; dy <= 1; dy++)
        {
            for (int dx = -1; dx <= 1; dx++)
            {
                ulong h = Hash(ix + dx, iy + dy, seed);
                double px = fx + dx + ((h & 0xFFFF) + 0.5) / 65536.0 - x;
                double py = fy + dy + (((h >> 16) & 0xFFFF) + 0.5) / 65536.0 - y;
                // At most one cell wide: a larger one would reach past the 3 x 3 search and leave a seam.
                double size = closed ? 1.0 : 0.45 + 0.55 * ((h >> 32) & 0xFFFF) / 65536.0;
                double d = (px * px + py * py) / (size * size);
                if (d < best) { second = best; best = d; }
                else if (d < second) second = d;
            }
        }

        return closed ? DeterministicMath.Sqrt(second) - DeterministicMath.Sqrt(best) : DeterministicMath.Max(0.0, 1.0 - DeterministicMath.Sqrt(best));
    }

    /// <summary>Gradient noise, about -0.7 to 0.7.</summary>
    public static double Noise(double x, double y, ulong seed)
    {
        double fx = DeterministicMath.Floor(x);
        double fy = DeterministicMath.Floor(y);
        long ix = (long)fx;
        long iy = (long)fy;
        double dx = x - fx;
        double dy = y - fy;
        double sx = dx * dx * dx * (dx * (dx * 6.0 - 15.0) + 10.0);
        double sy = dy * dy * dy * (dy * (dy * 6.0 - 15.0) + 10.0);
        double a = Grad(Hash(ix, iy, seed), dx, dy);
        double b = Grad(Hash(ix + 1, iy, seed), dx - 1.0, dy);
        double c = Grad(Hash(ix, iy + 1, seed), dx, dy - 1.0);
        double d = Grad(Hash(ix + 1, iy + 1, seed), dx - 1.0, dy - 1.0);
        double top = a + (b - a) * sx;
        return top + (c + (d - c) * sx - top) * sy;
    }

    private static double Grad(ulong h, double x, double y)
    {
        double gx = ((h & 0xFFFF) - 32767.5) / 32767.5;
        double gy = (((h >> 16) & 0xFFFF) - 32767.5) / 32767.5;
        return gx * x + gy * y;
    }

    public static ulong Hash(long x, long y, ulong seed)
    {
        ulong z = unchecked((ulong)x * 0x9E3779B97F4A7C15UL ^ (ulong)y * 0xC2B2AE3D27D4EB4FUL ^ seed * 0x165667B19E3779F9UL);
        z = unchecked((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL);
        z = unchecked((z ^ (z >> 27)) * 0x94D049BB133111EBUL);
        return z ^ (z >> 31);
    }

    // Acklam's rational approximation of the inverse normal distribution, central part and tails.
    private static double InverseNormal(double p)
    {
        if (p < 0.02425 || p > 0.97575)
        {
            double tail = p < 0.5 ? p : 1.0 - p;
            double q = DeterministicMath.Sqrt(-2.0 * DeterministicMath.Log(tail));
            double z = (((((-7.784894002430293e-03 * q - 3.223964580411365e-01) * q - 2.400758277161838) * q
                - 2.549732539343734) * q + 4.374664141464968) * q + 2.938163982698783)
                / ((((7.784695709041462e-03 * q + 3.224671290700398e-01) * q + 2.445134137142996) * q
                + 3.754408661907416) * q + 1.0);
            return p < 0.5 ? z : -z;
        }

        double s = p - 0.5;
        double r = s * s;
        return (((((-3.969683028665376e+01 * r + 2.209460984245205e+02) * r - 2.759285104469687e+02) * r
            + 1.383577518672690e+02) * r - 3.066479806614716e+01) * r + 2.506628277459239) * s
            / (((((-5.447609879822406e+01 * r + 1.615858368580409e+02) * r - 1.556989798598866e+02) * r
            + 6.680131188771972e+01) * r - 1.328068155288572e+01) * r + 1.0);
    }
}
