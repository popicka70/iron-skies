using IronSkies.FlightModel.Aero;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 step 6 (goal 1): the optional Mach dimension of <see cref="AeroTable"/>.
/// A 1-D (alpha-only) table is bit-for-bit unchanged and ignores the Mach argument; a 2-D
/// (alpha × Mach) table interpolates bilinearly, exactly at the grid nodes and correctly
/// between them; the loader validates the rectangular grid and the monotonic axes.
/// </summary>
public sealed class MachTableTests
{
    // A 2-D table with a 2×2 grid so the bilinear result is easy to verify by hand.
    // alphaRad = [0, 0.1], mach = [0.4, 0.6], cl[alpha, mach] = [[1, 2], [3, 4]].
    private static AeroTable Square2D() => new(
        new[] { 0.0, 0.1 },
        new[] { 0.4, 0.6 },
        new[,] { { 1.0, 2.0 }, { 3.0, 4.0 } },
        new[,] { { 0.10, 0.20 }, { 0.30, 0.40 } },
        new[,] { { 0.01, 0.02 }, { 0.03, 0.04 } });

    [Fact]
    public void MachlessTable_1DLookupIsIndependentOfMach()
    {
        // A 1-D table ignores the Mach argument: ClAt/CdAt/CmAt(alpha, mach) must equal the
        // 1-D ClAt/CdAt/CmAt(alpha) bit-for-bit for any Mach.
        var table = new AeroTable(
            new[] { -0.1, 0.0, 0.1, 0.2 },
            new[] { -0.5, 0.0, 0.5, 1.0 },
            new[] { 0.05, 0.02, 0.03, 0.10 },
            new[] { 0.10, 0.00, -0.10, -0.20 });

        Assert.False(table.HasMach);
        foreach (double alpha in new[] { -0.2, -0.05, 0.0, 0.07, 0.15, 0.5 })
        {
            Assert.Equal(table.ClAt(alpha), table.ClAt(alpha, 0.3), 15);
            Assert.Equal(table.ClAt(alpha), table.ClAt(alpha, 0.85), 15);
            Assert.Equal(table.CdAt(alpha), table.CdAt(alpha, 0.3), 15);
            Assert.Equal(table.CmAt(alpha), table.CmAt(alpha, 0.85), 15);
        }
    }

    [Fact]
    public void MachlessTable_FromRealCsvMatchesGoldenHash()
    {
        // The shipped 1-D tables (e.g. the Spitfire) must parse and sample identically to
        // the pre-spec build. The hash is over the C_L/C_D/C_m samples across the alpha range.
        string csv = File.ReadAllText(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9", "aero.csv"));
        AeroTable table = AeroTable.FromCsv(csv);
        Assert.False(table.HasMach);

        const ulong Golden = 15103359464324386598;
        ulong actual = TableHash(table);
        Assert.Equal(Golden, actual);
    }

    [Fact]
    public void BilinearLookup_IsExactAtEveryGridNode()
    {
        AeroTable t = Square2D();
        // 2×2 grid: exact at all four (alpha, mach) nodes for C_L, C_D and C_m.
        Assert.Equal(1.0, t.ClAt(0.0, 0.4), 15);
        Assert.Equal(2.0, t.ClAt(0.0, 0.6), 15);
        Assert.Equal(3.0, t.ClAt(0.1, 0.4), 15);
        Assert.Equal(4.0, t.ClAt(0.1, 0.6), 15);

        Assert.Equal(0.10, t.CdAt(0.0, 0.4), 15);
        Assert.Equal(0.40, t.CdAt(0.1, 0.6), 15);
        Assert.Equal(0.01, t.CmAt(0.0, 0.4), 15);
        Assert.Equal(0.04, t.CmAt(0.1, 0.6), 15);
    }

    [Fact]
    public void BilinearLookup_IsCorrectBetweenNodes()
    {
        AeroTable t = Square2D();
        // Centre of the 2×2 cell: the mean of the four corner values.
        Assert.Equal(2.5, t.ClAt(0.05, 0.5), 14);
        // Half-way in alpha only (mach on the lower node): mean of the two lower corners.
        Assert.Equal(2.0, t.ClAt(0.05, 0.4), 14);
        // Half-way in mach only (alpha on the lower node): mean of the two left corners.
        Assert.Equal(1.5, t.ClAt(0.0, 0.5), 14);
    }

    [Fact]
    public void BilinearLookup_ClampsOutsideTheGrid()
    {
        AeroTable t = Square2D();
        // Below the minimum alpha and mach: the (0,0) node value.
        Assert.Equal(1.0, t.ClAt(-1.0, 0.1), 15);
        // Above the maximum alpha and mach: the (last,last) node value.
        Assert.Equal(4.0, t.ClAt(1.0, 0.9), 15);
        // Mixed: high alpha, low mach.
        Assert.Equal(3.0, t.ClAt(1.0, 0.1), 15);
    }

    [Fact]
    public void BilinearLookup_AlongMachOnly_IsLinear()
    {
        // A 2×3 grid (one alpha row) so the Mach interpolation is checked on its own.
        var t = new AeroTable(
            new[] { 0.0, 0.1 },
            new[] { 0.4, 0.5, 0.6 },
            new[,] { { 1.0, 2.0, 3.0 }, { 1.0, 2.0, 3.0 } },
            new[,] { { 0.1, 0.2, 0.3 }, { 0.1, 0.2, 0.3 } },
            new[,] { { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 } });

        Assert.Equal(1.5, t.ClAt(0.0, 0.45), 14);
        Assert.Equal(2.5, t.ClAt(0.1, 0.55), 14);
        // Exact at the middle Mach node.
        Assert.Equal(2.0, t.ClAt(0.05, 0.5), 15);
    }

    [Fact]
    public void FromCsv_Parses2DHeaderAndSamplesCorrectly()
    {
        const string csv = """
            alpha_deg,mach,cl,cd,cm
            0,0.4,1.0,0.10,0.01
            0,0.6,2.0,0.20,0.02
            10,0.4,3.0,0.30,0.03
            10,0.6,4.0,0.40,0.04
            """;
        AeroTable t = AeroTable.FromCsv(csv);
        Assert.True(t.HasMach);
        Assert.Equal(0.4, t.MinMach, 15);
        Assert.Equal(0.6, t.MaxMach, 15);
        Assert.Equal(2, t.Count);
        // Midpoint of the 0–10 deg alpha range and the 0.4–0.6 Mach range: mean of 4 corners.
        Assert.Equal(2.5, t.ClAt(5.0 * DeterministicMath_DegToRad, 0.5), 14);
        Assert.Equal(4.0, t.ClAt(10.0 * DeterministicMath_DegToRad, 0.6), 14);
    }

    [Fact]
    public void FromCsv_RejectsNonRectangularGrid()
    {
        // The second alpha block has a different Mach set (3 vs 2) -> not rectangular.
        const string csv = """
            alpha_deg,mach,cl,cd,cm
            0,0.4,1,0.1,0
            0,0.6,2,0.2,0
            10,0.4,3,0.3,0
            10,0.5,3,0.3,0
            10,0.6,4,0.4,0
            """;
        Assert.Throws<FormatException>(() => AeroTable.FromCsv(csv));
    }

    [Fact]
    public void FromCsv_RejectsNonMonotonicMach()
    {
        const string csv = """
            alpha_deg,mach,cl,cd,cm
            0,0.6,1,0.1,0
            0,0.4,2,0.2,0
            10,0.6,3,0.3,0
            10,0.4,4,0.4,0
            """;
        Assert.Throws<ArgumentException>(() => AeroTable.FromCsv(csv));
    }

    [Fact]
    public void FromCsv_RejectsNonMonotonicAlpha()
    {
        const string csv = """
            alpha_deg,mach,cl,cd,cm
            10,0.4,1,0.1,0
            10,0.6,2,0.2,0
            0,0.4,3,0.3,0
            0,0.6,4,0.4,0
            """;
        Assert.Throws<FormatException>(() => AeroTable.FromCsv(csv));
    }

    [Fact]
    public void FromCsv_RejectsSingleMachValue()
    {
        const string csv = """
            alpha_deg,mach,cl,cd,cm
            0,0.4,1,0.1,0
            10,0.4,2,0.2,0
            """;
        Assert.Throws<FormatException>(() => AeroTable.FromCsv(csv));
    }

    [Fact]
    public void FromCsv_RejectsShortRow()
    {
        const string csv = """
            alpha_deg,mach,cl,cd,cm
            0,0.4,1,0.1
            """;
        Assert.Throws<FormatException>(() => AeroTable.FromCsv(csv));
    }

    [Fact]
    public void Constructor_RejectsWrongGridShape()
    {
        // A 2x3 C_L grid where the Mach axis has only 2 entries -> wrong shape.
        Assert.Throws<ArgumentException>(() => new AeroTable(
            new[] { 0.0, 0.1 },
            new[] { 0.4, 0.6 },
            new[,] { { 1.0, 2.0, 9.0 }, { 3.0, 4.0, 9.0 } },
            new[,] { { 0.1, 0.2 }, { 0.3, 0.4 } },
            new[,] { { 0.0, 0.0 }, { 0.0, 0.0 } }));
    }

    [Fact]
    public void FromCsv_RejectsNegativeMach()
    {
        const string csv = """
            alpha_deg,mach,cl,cd,cm
            0,0.4,1,0.1,0
            0,-0.2,2,0.2,0
            10,0.4,3,0.3,0
            10,-0.2,4,0.4,0
            """;
        Assert.Throws<ArgumentException>(() => AeroTable.FromCsv(csv));
    }

    [Fact]
    public void Constructor_RejectsAlphaOutOfRange()
    {
        // An alpha beyond ±90° is not a meaningful attached-flow table.
        Assert.Throws<ArgumentException>(() => new AeroTable(
            new[] { 0.0, 2.0 }, // 2 rad > 90 deg
            new[] { 0.4, 0.6 },
            new[,] { { 1.0, 2.0 }, { 3.0, 4.0 } },
            new[,] { { 0.1, 0.2 }, { 0.3, 0.4 } },
            new[,] { { 0.0, 0.0 }, { 0.0, 0.0 } }));
    }

    private const double DeterministicMath_DegToRad = System.Math.PI / 180.0;

    private static ulong TableHash(AeroTable t)
    {
        ulong h = 1469598103934665603UL;
        for (double a = t.MinAlphaRad; a <= t.MaxAlphaRad + 1e-9; a += 0.05)
        {
            h = Mix(h, t.ClAt(a));
            h = Mix(h, t.CdAt(a));
            h = Mix(h, t.CmAt(a));
        }

        return h;
    }

    private static ulong Mix(ulong h, double v)
    {
        long bits = BitConverter.DoubleToInt64Bits(v);
        ulong u = (ulong)bits;
        for (int i = 0; i < 8; i++)
        {
            h ^= (u >> (i * 8)) & 0xFF;
            h *= 1099511628211UL;
        }

        return h;
    }
}