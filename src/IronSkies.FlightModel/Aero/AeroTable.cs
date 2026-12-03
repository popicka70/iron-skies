using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aero;

/// <summary>
/// Aerodynamic coefficient table. Rows are strictly increasing in alpha; values are
/// interpolated linearly and clamped outside the table. The table is data, so
/// wind-tunnel or CFD results can replace the current engineering estimates without
/// code changes.
///
/// Two dimensionalities are supported:
/// <list type="bullet">
/// <item><b>1-D (alpha only)</b> — the original format. <see cref="ClAt(double)"/>,
/// <see cref="CdAt(double)"/> and <see cref="CmAt(double)"/> interpolate in alpha and
/// the table is bit-for-bit identical to the pre-spec behaviour.</item>
/// <item><b>2-D (alpha × Mach)</b> — an optional Mach axis. The coefficients are a
/// rectangular grid and <see cref="ClAt(double, double)"/> interpolates bilinearly in
/// (alpha, Mach). A 1-D table ignores the Mach argument, so the same call sites work
/// for both. See <see cref="FromCsv"/> for the file format.</item>
/// </list>
/// </summary>
public sealed class AeroTable
{
    private readonly double[] _alphaRad;
    private readonly double[] _cl;
    private readonly double[] _cd;
    private readonly double[] _cm;

    // 2-D (alpha × Mach) data. All null for a 1-D table.
    private readonly double[]? _mach;
    private readonly double[,]? _cl2;
    private readonly double[,]? _cd2;
    private readonly double[,]? _cm2;

    /// <summary>1-D (alpha-indexed) table. The pre-spec path, unchanged.</summary>
    public AeroTable(double[] alphaRad, double[] cl, double[] cd, double[] cm)
    {
        if (alphaRad.Length < 2 || alphaRad.Length != cl.Length
            || alphaRad.Length != cd.Length || alphaRad.Length != cm.Length)
        {
            throw new ArgumentException("Aero table arrays must be the same length (>= 2).");
        }

        ValidateAlphaAxis(alphaRad);

        _alphaRad = alphaRad;
        _cl = cl;
        _cd = cd;
        _cm = cm;
    }

    /// <summary>
    /// 2-D (alpha × Mach) table. <paramref name="cl"/>/<paramref name="cd"/>/
    /// <paramref name="cm"/> are <c>[alphaIndex, machIndex]</c> rectangular grids.
    /// </summary>
    public AeroTable(
        double[] alphaRad, double[] mach, double[,] cl, double[,] cd, double[,] cm)
    {
        if (mach.Length < 2)
        {
            throw new ArgumentException("Aero table needs at least two Mach values.");
        }

        ValidateAlphaAxis(alphaRad);
        ValidateMachAxis(mach);

        // Sane range: an angle of attack beyond ±90° is not a meaningful attached-flow
        // table (the flat-plate model covers the post-stall region). 1-D tables are not
        // range-checked, so the pre-spec path is unchanged.
        for (int i = 0; i < alphaRad.Length; i++)
        {
            if (!double.IsFinite(alphaRad[i]) || DeterministicMath.Abs(alphaRad[i]) >= DeterministicMath.HalfPi)
            {
                throw new ArgumentException(
                    "Aero table alpha values must be finite and within ±90°.");
            }
        }

        int na = alphaRad.Length;
        int nm = mach.Length;
        if (cl.GetLength(0) != na || cl.GetLength(1) != nm
            || cd.GetLength(0) != na || cd.GetLength(1) != nm
            || cm.GetLength(0) != na || cm.GetLength(1) != nm)
        {
            throw new ArgumentException(
                "Aero table 2-D grids must be [alphaCount, machCount] and rectangular.");
        }

        _alphaRad = alphaRad;
        _mach = mach;
        _cl2 = cl;
        _cd2 = cd;
        _cm2 = cm;
        _cl = Array.Empty<double>();
        _cd = Array.Empty<double>();
        _cm = Array.Empty<double>();
    }

    private static void ValidateAlphaAxis(double[] alphaRad)
    {
        for (int i = 1; i < alphaRad.Length; i++)
        {
            if (alphaRad[i] <= alphaRad[i - 1])
            {
                throw new ArgumentException("Aero table alpha values must be strictly increasing.");
            }
        }
    }

    private static void ValidateMachAxis(double[] mach)
    {
        for (int i = 0; i < mach.Length; i++)
        {
            if (!double.IsFinite(mach[i]) || mach[i] < 0.0)
            {
                throw new ArgumentException("Aero table Mach values must be finite and non-negative.");
            }
        }

        for (int i = 1; i < mach.Length; i++)
        {
            if (mach[i] <= mach[i - 1])
            {
                throw new ArgumentException("Aero table Mach values must be strictly increasing.");
            }
        }
    }

    public double MinAlphaRad => _alphaRad[0];
    public double MaxAlphaRad => _alphaRad[^1];
    public int Count => _alphaRad.Length;

    /// <summary>True when the table carries a Mach axis (2-D); false for the 1-D format.</summary>
    public bool HasMach => _mach is not null;

    /// <summary>Lowest Mach in the table (0 for a 1-D table).</summary>
    public double MinMach => _mach is null ? 0.0 : _mach[0];

    /// <summary>Highest Mach in the table (0 for a 1-D table).</summary>
    public double MaxMach => _mach is null ? 0.0 : _mach[^1];

    public double ClAt(double alphaRad) =>
        _mach is null
            ? TableInterp.Linear(_alphaRad, _cl, alphaRad)
            : ClAt(alphaRad, _mach[0]);

    public double CdAt(double alphaRad) =>
        _mach is null
            ? TableInterp.Linear(_alphaRad, _cd, alphaRad)
            : CdAt(alphaRad, _mach[0]);

    public double CmAt(double alphaRad) =>
        _mach is null
            ? TableInterp.Linear(_alphaRad, _cm, alphaRad)
            : CmAt(alphaRad, _mach[0]);

    /// <summary>Bilinear C_L in (alpha, Mach). A 1-D table ignores <paramref name="mach"/>.</summary>
    public double ClAt(double alphaRad, double mach) =>
        _mach is null ? TableInterp.Linear(_alphaRad, _cl, alphaRad) : Bilinear(_cl2!, alphaRad, mach);

    /// <summary>Bilinear C_D in (alpha, Mach). A 1-D table ignores <paramref name="mach"/>.</summary>
    public double CdAt(double alphaRad, double mach) =>
        _mach is null ? TableInterp.Linear(_alphaRad, _cd, alphaRad) : Bilinear(_cd2!, alphaRad, mach);

    /// <summary>Bilinear C_m in (alpha, Mach). A 1-D table ignores <paramref name="mach"/>.</summary>
    public double CmAt(double alphaRad, double mach) =>
        _mach is null ? TableInterp.Linear(_alphaRad, _cm, alphaRad) : Bilinear(_cm2!, alphaRad, mach);

    /// <summary>
    /// Bilinear interpolation of a <c>[alphaIndex, machIndex]</c> grid. Exact at the grid
    /// nodes (both alpha and Mach), clamped outside the axes. Allocation-free.
    /// </summary>
    private double Bilinear(double[,] grid, double alphaRad, double mach)
    {
        // Interpolate along alpha at the two bounding Mach rows, then along Mach. Doing the
        // alpha interpolation first (with the exact-at-nodes row helper) keeps the result
        // exact at every grid node, including the last Mach row.
        int j = LowerIndex(_mach!, mach);
        double v0 = InterpRow(grid, j, _alphaRad, alphaRad);
        if (mach <= _mach![0])
        {
            return v0;
        }

        if (mach >= _mach[^1])
        {
            return InterpRow(grid, _mach.Length - 1, _alphaRad, alphaRad);
        }

        double v1 = InterpRow(grid, j + 1, _alphaRad, alphaRad);
        double span = _mach[j + 1] - _mach[j];
        double t = span > 0.0 ? (mach - _mach[j]) / span : 0.0;
        return v0 + (v1 - v0) * t;
    }

    /// <summary>
    /// Linear interpolation of one grid row (fixed Mach index, the second axis) over the
    /// alpha axis (the first axis). Exact at the alpha nodes, clamped outside.
    /// </summary>
    private static double InterpRow(double[,] grid, int machIndex, double[] alphaAxis, double alpha)
    {
        if (alpha <= alphaAxis[0])
        {
            return grid[0, machIndex];
        }

        if (alpha >= alphaAxis[^1])
        {
            return grid[alphaAxis.Length - 1, machIndex];
        }

        int lo = 0;
        int hi = alphaAxis.Length - 1;
        while (hi - lo > 1)
        {
            int mid = (lo + hi) >> 1;
            if (alphaAxis[mid] <= alpha)
            {
                lo = mid;
            }
            else
            {
                hi = mid;
            }
        }

        double span = alphaAxis[hi] - alphaAxis[lo];
        double t = span > 0.0 ? (alpha - alphaAxis[lo]) / span : 0.0;
        return grid[lo, machIndex] + (grid[hi, machIndex] - grid[lo, machIndex]) * t;
    }

    /// <summary>Largest index <c>i</c> with <c>xs[i] &lt;= x</c>, clamped to <c>[0, len-2]</c>.</summary>
    private static int LowerIndex(double[] xs, double x)
    {
        int lo = 0;
        int hi = xs.Length - 1;
        while (hi - lo > 1)
        {
            int mid = (lo + hi) >> 1;
            if (xs[mid] <= x)
            {
                lo = mid;
            }
            else
            {
                hi = mid;
            }
        }

        return lo;
    }

    /// <summary>
    /// Parses CSV. The original 1-D header is <c>alpha_deg,cl,cd,cm</c>. An optional 2-D
    /// header is <c>alpha_deg,mach,cl,cd,cm</c>: the rows must form a rectangular grid
    /// (the same strictly-increasing Mach set for every alpha, and strictly-increasing
    /// alpha). A header line (containing <c>alpha</c>) selects the format; without one the
    /// column count of the first data row does. Lines starting with <c>#</c> are comments.
    /// </summary>
    public static AeroTable FromCsv(string csv)
    {
        var lines = new List<string>();
        foreach (string rawLine in csv.Split('\n'))
        {
            string line = rawLine.Trim();
            if (line.Length == 0 || line.StartsWith('#'))
            {
                continue;
            }

            lines.Add(line);
        }

        if (lines.Count == 0)
        {
            throw new FormatException("Aero CSV must contain a header and at least two data rows.");
        }

        bool machDimension;
        int start;
        if (lines[0].Contains("alpha", StringComparison.OrdinalIgnoreCase))
        {
            machDimension = lines[0].Contains("mach", StringComparison.OrdinalIgnoreCase);
            start = 1;
        }
        else
        {
            // No header: infer the dimension from the first data row's column count.
            machDimension = lines[0].Split(',').Length >= 5;
            start = 0;
        }

        return machDimension ? Parse2D(lines, start) : Parse1D(lines, start);
    }

    private static AeroTable Parse1D(List<string> lines, int start)
    {
        var alpha = new List<double>();
        var cl = new List<double>();
        var cd = new List<double>();
        var cm = new List<double>();

        for (int r = start; r < lines.Count; r++)
        {
            string[] parts = lines[r].Split(',');
            if (parts.Length < 4)
            {
                throw new FormatException($"Malformed aero row: '{lines[r]}'");
            }

            alpha.Add(Parse(parts[0]) * DeterministicMath.DegToRad);
            cl.Add(Parse(parts[1]));
            cd.Add(Parse(parts[2]));
            cm.Add(Parse(parts[3]));
        }

        if (alpha.Count < 2)
        {
            throw new FormatException("Aero CSV must contain at least two data rows.");
        }

        return new AeroTable(alpha.ToArray(), cl.ToArray(), cd.ToArray(), cm.ToArray());
    }

    private static AeroTable Parse2D(List<string> lines, int start)
    {
        var rows = new List<(double Alpha, double Mach, double Cl, double Cd, double Cm)>();
        for (int r = start; r < lines.Count; r++)
        {
            string[] parts = lines[r].Split(',');
            if (parts.Length < 5)
            {
                throw new FormatException($"Malformed 2-D aero row: '{lines[r]}'");
            }

            rows.Add((Parse(parts[0]) * DeterministicMath.DegToRad,
                Parse(parts[1]), Parse(parts[2]), Parse(parts[3]), Parse(parts[4])));
        }

        if (rows.Count < 2)
        {
            throw new FormatException("Aero CSV must contain at least two data rows.");
        }

        var alphaAxis = new List<double>();
        var machAxis = new List<double>();
        var clRows = new List<double[]>();
        var cdRows = new List<double[]>();
        var cmRows = new List<double[]>();

        int i = 0;
        while (i < rows.Count)
        {
            double alpha = rows[i].Alpha;
            if (alphaAxis.Count > 0 && alpha <= alphaAxis[^1])
            {
                throw new FormatException(
                    "2-D aero table alpha blocks must be in strictly increasing order.");
            }

            alphaAxis.Add(alpha);

            var blockMach = new List<double>();
            var blockCl = new List<double>();
            var blockCd = new List<double>();
            var blockCm = new List<double>();
            while (i < rows.Count && rows[i].Alpha == alpha)
            {
                blockMach.Add(rows[i].Mach);
                blockCl.Add(rows[i].Cl);
                blockCd.Add(rows[i].Cd);
                blockCm.Add(rows[i].Cm);
                i++;
            }

            if (machAxis.Count == 0)
            {
                machAxis.AddRange(blockMach);
            }
            else
            {
                if (blockMach.Count != machAxis.Count)
                {
                    throw new FormatException(
                        "2-D aero table must be rectangular: every alpha needs the same Mach set.");
                }

                for (int k = 0; k < machAxis.Count; k++)
                {
                    if (blockMach[k] != machAxis[k])
                    {
                        throw new FormatException(
                            "2-D aero table must be rectangular: the Mach set must match for every alpha.");
                    }
                }
            }

            clRows.Add(blockCl.ToArray());
            cdRows.Add(blockCd.ToArray());
            cmRows.Add(blockCm.ToArray());
        }

        if (machAxis.Count < 2)
        {
            throw new FormatException("2-D aero table needs at least two Mach values per alpha.");
        }

        int na = alphaAxis.Count;
        int nm = machAxis.Count;
        var cl = new double[na, nm];
        var cd = new double[na, nm];
        var cm = new double[na, nm];
        for (int a = 0; a < na; a++)
        {
            for (int m = 0; m < nm; m++)
            {
                cl[a, m] = clRows[a][m];
                cd[a, m] = cdRows[a][m];
                cm[a, m] = cmRows[a][m];
            }
        }

        return new AeroTable(alphaAxis.ToArray(), machAxis.ToArray(), cl, cd, cm);
    }

    private static double Parse(string token) =>
        double.Parse(token, System.Globalization.CultureInfo.InvariantCulture);
}

/// <summary>Engine power as a function of altitude (supercharger included).</summary>
public sealed class EnginePowerTable
{
    private const double WattsPerHorsepower = 745.6998715822702;

    private readonly double[] _altitudeM;
    private readonly double[] _powerW;

    public EnginePowerTable(double[] altitudeM, double[] horsepower)
    {
        if (altitudeM.Length < 2 || altitudeM.Length != horsepower.Length)
        {
            throw new ArgumentException("Engine table needs matching arrays with >= 2 rows.");
        }

        for (int i = 1; i < altitudeM.Length; i++)
        {
            if (altitudeM[i] <= altitudeM[i - 1])
            {
                throw new ArgumentException("Engine table altitudes must be strictly increasing.");
            }
        }

        _altitudeM = altitudeM;
        _powerW = new double[horsepower.Length];
        for (int i = 0; i < horsepower.Length; i++)
        {
            _powerW[i] = horsepower[i] * WattsPerHorsepower;
        }
    }

    public double PowerWattsAt(double altitudeMeters) =>
        TableInterp.Linear(_altitudeM, _powerW, altitudeMeters);

    public double MaxPowerWatts
    {
        get
        {
            double max = 0.0;
            foreach (double power in _powerW)
            {
                if (power > max)
                {
                    max = power;
                }
            }

            return max;
        }
    }
}