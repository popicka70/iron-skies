using System;
using System.Buffers.Binary;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

internal sealed class GlobeDatum
{
    internal const string PayloadHash = "8f9e8d8ffefaf67e6d7f9a18bb9ffb0e4f509c0c150a7cc09881021cc4e7f674";
    internal const string SolomonsPayloadHash = "3b189c5ae6969fb9f34e55509a93e9a9813a651b064195be287a0f2d73ca62da";
    internal const string GlobalPayloadHash = "9c340b340f7bd8c4c4eda682ff2b35a85dd7fc663932d5815b04c72f5fda0ea4";
    private const int EuropeWidth = 2403, EuropeHeight = 1131;
    private const double EuropeWestDeg = -50.0, EuropeNorthDeg = 72.0;
    private const int SolomonsWidth = 387, SolomonsHeight = 315;
    private const double SolomonsWestDeg = 150.0, SolomonsNorthDeg = -2.0;
    internal const int GlobalWidth = 8640, GlobalHeight = 4321;
    private const double GlobalWestDeg = -180.0, GlobalNorthDeg = 90.0;

    private readonly int _width;
    private readonly int _height;
    private readonly double _westDeg;
    private readonly double _northDeg;
    private readonly bool _periodicGlobal;
    private readonly short[] _cm;

    internal string DatumHash { get; }

    internal short NodeCmAt(int row, int col) => _cm[row * _width + col];

    internal GlobeDatum(byte[] compressed)
        : this(compressed, EuropeWidth, EuropeHeight, EuropeWestDeg, EuropeNorthDeg, PayloadHash, "Europe")
    {
    }

    internal static GlobeDatum LoadSolomons(byte[] compressed) =>
        new(compressed, SolomonsWidth, SolomonsHeight, SolomonsWestDeg, SolomonsNorthDeg, SolomonsPayloadHash, "Solomon Islands");

    /// <summary>
    /// Loads the periodic 8640×4321 global EGM2008 2.5′ grid encoded losslessly as a 2-byte
    /// little-endian seed followed by signed 8-bit 2D-cross centimetre residuals (0 escapes,
    /// bit-identical to <c>egm2008-europe.gz</c> and <c>egm2008-solomons.gz</c> inside their bounds).
    /// </summary>
    internal static GlobeDatum LoadGlobal(byte[] compressed)
    {
        short[] cm = new short[GlobalWidth * GlobalHeight];
        using var stream = new GZipStream(new MemoryStream(compressed, writable: false), CompressionMode.Decompress);
        byte[] payload = new byte[2 + cm.Length];
        stream.ReadExactly(payload);
        if (stream.ReadByte() != -1 ||
            !string.Equals(Convert.ToHexString(SHA256.HashData(payload)), GlobalPayloadHash, StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("Unexpected EGM2008 global grid SHA-256.");
        if (payload[2] != 0)
            throw new InvalidDataException("Unexpected non-zero sentinel at EGM2008 global origin.");

        short seed = BinaryPrimitives.ReadInt16LittleEndian(payload.AsSpan(0, 2));
        ReadOnlySpan<sbyte> residuals = System.Runtime.InteropServices.MemoryMarshal.Cast<byte, sbyte>(payload.AsSpan(2));
        cm[0] = seed;
        for (int c = 1; c < GlobalWidth; c++)
            cm[c] = checked((short)(cm[c - 1] + residuals[c]));
        for (int r = 1; r < GlobalHeight; r++)
        {
            int row = r * GlobalWidth;
            int prev = row - GlobalWidth;
            cm[row] = checked((short)(cm[prev] + residuals[row]));
            for (int c = 1; c < GlobalWidth; c++)
            {
                int idx = row + c;
                cm[idx] = checked((short)(cm[idx - 1] + cm[prev + c] - cm[prev + c - 1] + residuals[idx]));
            }
        }
        return new GlobeDatum(cm, GlobalWidth, GlobalHeight, GlobalWestDeg, GlobalNorthDeg, GlobalPayloadHash, periodicGlobal: true);
    }

    private GlobeDatum(
        short[] cm,
        int width,
        int height,
        double westDeg,
        double northDeg,
        string datumHash,
        bool periodicGlobal)
    {
        _cm = cm;
        _width = width;
        _height = height;
        _westDeg = westDeg;
        _northDeg = northDeg;
        DatumHash = datumHash;
        _periodicGlobal = periodicGlobal;
    }

    internal GlobeDatum(
        byte[] compressed,
        int width,
        int height,
        double westDeg,
        double northDeg,
        string expectedHash,
        string regionName = "regional")
    {
        _width = width;
        _height = height;
        _westDeg = westDeg;
        _northDeg = northDeg;
        _periodicGlobal = false;
        DatumHash = expectedHash;
        _cm = new short[width * height];

        using var stream = new GZipStream(new MemoryStream(compressed, writable: false), CompressionMode.Decompress);
        byte[] payload = new byte[_cm.Length * sizeof(short)];
        stream.ReadExactly(payload);
        if (stream.ReadByte() != -1 ||
            !string.Equals(Convert.ToHexString(SHA256.HashData(payload)), expectedHash, StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException($"Unexpected EGM2008 {regionName} crop SHA-256.");

        for (int i = 0; i < _cm.Length; i++)
        {
            short value = BinaryPrimitives.ReadInt16LittleEndian(payload.AsSpan(i * 2, 2));
            _cm[i] = i % width == 0 ? value : checked((short)(_cm[i - 1] + value));
        }
    }

    internal double Undulation(double latitude, double longitude, bool renderEdge = false)
    {
        if (!TryUndulation(latitude, longitude, out double undulation, renderEdge))
            throw new ArgumentOutOfRangeException(nameof(latitude), "Outside the loaded EGM2008 datum crop.");
        return undulation;
    }

    internal bool TryUndulation(double latitude, double longitude, out double undulation, bool renderEdge = false)
    {
        if (!double.IsFinite(latitude) || !double.IsFinite(longitude))
        {
            undulation = 0.0;
            return false;
        }

        if (_periodicGlobal)
        {
            double lonDeg = longitude / Degrees;
            double wrappedLon = (((lonDeg + 180.0) % 360.0) + 360.0) % 360.0 - 180.0;
            if (wrappedLon >= 180.0)
                wrappedLon -= 360.0;
            double latDeg = DeterministicMath.Clamp(latitude / Degrees, -90.0, 90.0);
            double gx = (wrappedLon + 180.0) * 24.0;
            double gy = (90.0 - latDeg) * 24.0;
            double floorX = DeterministicMath.Floor(gx);
            int i0 = (int)floorX % _width;
            if (i0 < 0) i0 += _width;
            int i1 = i0 + 1;
            if (i1 >= _width) i1 = 0;
            double floorY = DeterministicMath.Floor(gy);
            int j0 = (int)floorY;
            if (j0 < 0) j0 = 0;
            else if (j0 >= _height - 1) j0 = _height - 2;
            double fx = DeterministicMath.Clamp(gx - floorX, 0.0, 1.0);
            double fy = DeterministicMath.Clamp(gy - j0, 0.0, 1.0);
            int row0 = j0 * _width;
            int row1 = row0 + _width;
            undulation = 0.01 * DeterministicMath.Lerp(
                DeterministicMath.Lerp(_cm[row0 + i0], _cm[row0 + i1], fx),
                DeterministicMath.Lerp(_cm[row1 + i0], _cm[row1 + i1], fx), fy);
            return true;
        }

        double x = (longitude / Degrees - _westDeg) * 24 + 1;
        double y = (_northDeg - latitude / Degrees) * 24 + 1;
        // The old rectangular UTM render footprint can extend beyond the theatre crop.
        // Extend the boundary value for scenery only; phase 3 replaces that footprint.
        const double roundoff = 1e-9;
        if (!renderEdge && !(x >= -roundoff && x <= _width - 1 + roundoff &&
                             y >= -roundoff && y <= _height - 1 + roundoff))
        {
            undulation = 0.0;
            return false;
        }
        x = DeterministicMath.Clamp(x, 0, _width - 1);
        y = DeterministicMath.Clamp(y, 0, _height - 1);
        int i = System.Math.Min((int)x, _width - 2), j = System.Math.Min((int)y, _height - 2);
        int k = j * _width + i;
        undulation = 0.01 * DeterministicMath.Lerp(
            DeterministicMath.Lerp(_cm[k], _cm[k + 1], x - i),
            DeterministicMath.Lerp(_cm[k + _width], _cm[k + _width + 1], x - i), y - j);
        return true;
    }

    internal Geodetic ToEllipsoidal(Geodetic p) =>
        p with { Height = p.Height + Undulation(p.Latitude, p.Longitude) };

    internal double OrthometricHeight(Geodetic p) => p.Height - Undulation(p.Latitude, p.Longitude);

    internal bool TryOrthometricHeight(Geodetic p, out double height)
    {
        if (!double.IsFinite(p.Height) || !TryUndulation(p.Latitude, p.Longitude, out double undulation))
        {
            height = 0.0;
            return false;
        }

        height = p.Height - undulation;
        return true;
    }

    internal static double NormalGravity(double latitude, double ellipsoidalHeight)
    {
        const double equatorialGravity = 9.7803253359;
        const double somigliana = 0.00193185265241;
        const double rotation = 0.00344978650684;
        double s = DeterministicMath.Sin(latitude), s2 = s * s;
        double surface = equatorialGravity * (1 + somigliana * s2) / DeterministicMath.Sqrt(1 - E2 * s2);
        return surface * (1 - 2 * ellipsoidalHeight / A * (1 + F + rotation - 2 * F * s2));
    }

    internal static Vec3 Coriolis(Vec3 earthVelocity) =>
        Vec3.Cross(new Vec3(0, 0, -2 * 7.292115e-5), earthVelocity);

    internal static double GeopotentialAltitude(double latitude, double heightMsl, double undulation)
    {
        // Integrate the first-order normal-gravity profile from MSL and divide by standard g.
        return heightMsl * NormalGravity(latitude, undulation + heightMsl * 0.5) / Isa.Gravity;
    }
}
