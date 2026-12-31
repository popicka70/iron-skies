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
    private const int EuropeWidth = 2403, EuropeHeight = 1131;
    private const double EuropeWestDeg = -50.0, EuropeNorthDeg = 72.0;
    private const int SolomonsWidth = 387, SolomonsHeight = 315;
    private const double SolomonsWestDeg = 150.0, SolomonsNorthDeg = -2.0;

    private readonly int _width;
    private readonly int _height;
    private readonly double _westDeg;
    private readonly double _northDeg;
    private readonly short[] _cm;

    internal string DatumHash { get; }

    internal GlobeDatum(byte[] compressed)
        : this(compressed, EuropeWidth, EuropeHeight, EuropeWestDeg, EuropeNorthDeg, PayloadHash, "Europe")
    {
    }

    internal static GlobeDatum LoadSolomons(byte[] compressed) =>
        new(compressed, SolomonsWidth, SolomonsHeight, SolomonsWestDeg, SolomonsNorthDeg, SolomonsPayloadHash, "Solomon Islands");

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
