using System;
using System.Buffers.Binary;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Engine-free global coarse base DEM (NOAA ETOPO1 Ice, 1/6° = 10′ ≈ 18.5 km spacing,
/// ocean-clamped to -100 m) used as fallback terrain outside installed 1°×1° geodetic packs
/// (ADR-0076, Spec 0190). Never used as a precision runway/wheel-contact reference.
/// </summary>
public sealed class GlobalBaseDem
{
    public const int GridWidth = 2160;
    public const int GridHeight = 1081;
    public const int SamplesPerDegree = 6;
    public const int MinOceanClampedMeters = -100;
    public const double OceanFloorDefaultMeters = -10.0;
    public const string PayloadHash = "132540e3952810579e9c8a84af82c356f723965720dafda99e5fd14c8f54aa22";

    private readonly short[] _metres;
    private readonly int _width;
    private readonly int _height;
    private readonly double _samplesPerLonDeg;
    private readonly double _samplesPerLatDeg;

    public string DemHash { get; }
    public int Width => _width;
    public int Height => _height;

    public GlobalBaseDem(byte[] compressed)
        : this(compressed, GridWidth, GridHeight, PayloadHash)
    {
    }

    public GlobalBaseDem(byte[] compressed, int width, int height, string expectedPayloadHash)
    {
        ArgumentNullException.ThrowIfNull(compressed);
        ArgumentException.ThrowIfNullOrEmpty(expectedPayloadHash);
        if (width < 2 || height < 2)
        {
            throw new ArgumentOutOfRangeException(nameof(width), "Base DEM dimensions must be >= 2.");
        }

        _width = width;
        _height = height;
        _samplesPerLonDeg = width / 360.0;
        _samplesPerLatDeg = (height - 1) / 180.0;
        DemHash = expectedPayloadHash;
        _metres = new short[width * height];

        using var stream = new GZipStream(new MemoryStream(compressed, writable: false), CompressionMode.Decompress);
        byte[] payload = new byte[_metres.Length * sizeof(short)];
        stream.ReadExactly(payload);
        if (stream.ReadByte() != -1 ||
            !string.Equals(Convert.ToHexString(SHA256.HashData(payload)), expectedPayloadHash, StringComparison.OrdinalIgnoreCase))
        {
            throw new InvalidDataException("Unexpected ETOPO1 global coarse base DEM SHA-256.");
        }

        for (int i = 0; i < _metres.Length; i++)
        {
            short value = BinaryPrimitives.ReadInt16LittleEndian(payload.AsSpan(i * 2, 2));
            _metres[i] = i % width == 0 ? value : checked((short)(_metres[i - 1] + value));
        }
    }

    private GlobalBaseDem(short[] metres, int width, int height, string demHash)
    {
        _metres = metres;
        _width = width;
        _height = height;
        _samplesPerLonDeg = width / 360.0;
        _samplesPerLatDeg = (height - 1) / 180.0;
        DemHash = demHash;
    }

    /// <summary>
    /// Constructs an in-memory instance from row-major metres MSL (north-to-south, periodic west-to-east).
    /// </summary>
    public static GlobalBaseDem FromHeights(short[] metres, int width, int height)
    {
        ArgumentNullException.ThrowIfNull(metres);
        if (width < 2 || height < 2)
        {
            throw new ArgumentOutOfRangeException(nameof(width), "Base DEM dimensions must be >= 2.");
        }
        if (metres.Length != width * height)
        {
            throw new ArgumentException("Height buffer length must equal width * height.", nameof(metres));
        }

        short[] copy = new short[metres.Length];
        Array.Copy(metres, copy, metres.Length);
        return new GlobalBaseDem(copy, width, height, "synthetic");
    }

    /// <summary>
    /// Bilinear elevation sample in metres MSL. Wraps longitude modulo 360° across the ±180°
    /// antimeridian and clamps latitude to [-90°, +90°]. Steady-state zero allocation.
    /// </summary>
    public double SampleMsl(double latitudeDeg, double longitudeDeg)
    {
        if (!double.IsFinite(latitudeDeg) || !double.IsFinite(longitudeDeg))
        {
            return OceanFloorDefaultMeters;
        }

        double wrappedLon = (((longitudeDeg + 180.0) % 360.0) + 360.0) % 360.0 - 180.0;
        if (wrappedLon >= 180.0)
        {
            wrappedLon -= 360.0;
        }

        double lat = DeterministicMath.Clamp(latitudeDeg, -90.0, 90.0);
        double gx = (wrappedLon + 180.0) * _samplesPerLonDeg;
        double gy = (90.0 - lat) * _samplesPerLatDeg;

        double floorX = DeterministicMath.Floor(gx);
        int i0 = (int)floorX % _width;
        if (i0 < 0)
        {
            i0 += _width;
        }
        int i1 = i0 + 1;
        if (i1 >= _width)
        {
            i1 = 0;
        }

        double floorY = DeterministicMath.Floor(gy);
        int j0 = (int)floorY;
        if (j0 < 0)
        {
            j0 = 0;
        }
        else if (j0 >= _height - 1)
        {
            j0 = _height - 2;
        }
        int j1 = j0 + 1;

        double fx = DeterministicMath.Clamp(gx - floorX, 0.0, 1.0);
        double fy = DeterministicMath.Clamp(gy - j0, 0.0, 1.0);

        int row0 = j0 * _width;
        int row1 = j1 * _width;
        double top = DeterministicMath.Lerp(_metres[row0 + i0], _metres[row0 + i1], fx);
        double bottom = DeterministicMath.Lerp(_metres[row1 + i0], _metres[row1 + i1], fx);
        return DeterministicMath.Lerp(top, bottom, fy);
    }
}
