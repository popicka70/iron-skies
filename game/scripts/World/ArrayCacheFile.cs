using System;
using System.Buffers;
using System.IO;
using System.IO.Compression;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

namespace IronSkies.Game.World;

/// <summary>
/// One file of a local cache: a list of arrays that this computer can compute again at any time. It is valid
/// only for the fingerprint of the data it was made from, and a checksum finds damaged files. Everything that
/// is wrong with a file means "not cached", never an error. Any thread.
/// </summary>
internal static class ArrayCacheFile
{
    private const uint Magic = 0x43415349; // "ISAC"
    private const int KeyBytes = 8 + SHA256.HashSizeInBytes; // magic, format, fingerprint
    private const int HeaderBytes = KeyBytes + sizeof(int) + SHA256.HashSizeInBytes; // key, unpacked size, checksum
    private const int MaxPayloadBytes = 256 << 20;

    /// <summary>Collects arrays in the order in which the reader asks for them.</summary>
    internal sealed class Writer
    {
        private readonly MemoryStream _payload = new();

        public void Add<T>(T[] values) where T : unmanaged
        {
            Span<byte> length = stackalloc byte[sizeof(int)];
            MemoryMarshal.Write(length, values.Length);
            _payload.Write(length);
            _payload.Write(MemoryMarshal.AsBytes(values.AsSpan()));
        }

        /// <summary>Replaces the file in one step, so that a reader never sees half of it.</summary>
        public bool Save(string path, int format, ReadOnlySpan<byte> fingerprint)
        {
            if (_payload.Length > MaxPayloadBytes)
            {
                return false;
            }

            using var packed = new MemoryStream();
            using (var deflate = new DeflateStream(packed, CompressionLevel.Fastest, leaveOpen: true))
            {
                deflate.Write(_payload.GetBuffer(), 0, (int)_payload.Length);
            }

            ReadOnlySpan<byte> body = packed.GetBuffer().AsSpan(0, (int)packed.Length);
            Span<byte> header = stackalloc byte[HeaderBytes];
            WriteKey(header, format, fingerprint);
            MemoryMarshal.Write(header[KeyBytes..], (int)_payload.Length);
            SHA256.HashData(body, header[(KeyBytes + sizeof(int))..]);
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(path)!);
                string partial = path + ".tmp"; // exclusive: a second game that writes the same file gives up
                using (var file = new FileStream(partial, FileMode.Create, FileAccess.Write, FileShare.None))
                {
                    file.Write(header);
                    file.Write(body);
                }

                File.Move(partial, path, overwrite: true);
                return true;
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                return false; // full or read-only disk: play without the cache
            }
        }
    }

    /// <summary>Copies the arrays out of a loaded file.</summary>
    internal ref struct Reader(ReadOnlySpan<byte> payload)
    {
        private ReadOnlySpan<byte> _rest = payload;

        public readonly bool AtEnd => _rest.IsEmpty;

        /// <exception cref="InvalidDataException">The file does not hold what the caller expects.</exception>
        public T[] Next<T>() where T : unmanaged
        {
            if (_rest.Length < sizeof(int))
            {
                throw new InvalidDataException();
            }

            int count = MemoryMarshal.Read<int>(_rest);
            _rest = _rest[sizeof(int)..];
            long bytes = (long)count * Unsafe.SizeOf<T>();
            if (count < 0 || bytes > _rest.Length)
            {
                throw new InvalidDataException();
            }

            T[] values = count == 0 ? Array.Empty<T>() : GC.AllocateUninitializedArray<T>(count);
            _rest[..(int)bytes].CopyTo(MemoryMarshal.AsBytes(values.AsSpan()));
            _rest = _rest[(int)bytes..];
            return values;
        }
    }

    internal delegate TResult Decode<TResult>(ref Reader reader);

    /// <summary>True when the file was made from this data. Reads the first bytes only.</summary>
    public static bool IsCurrent(string path, int format, ReadOnlySpan<byte> fingerprint)
    {
        try
        {
            if (!File.Exists(path))
            {
                return false;
            }

            Span<byte> expected = stackalloc byte[KeyBytes];
            Span<byte> actual = stackalloc byte[KeyBytes];
            WriteKey(expected, format, fingerprint);
            using FileStream file = Open(path);
            return file.ReadAtLeast(actual, KeyBytes, throwOnEndOfStream: false) == KeyBytes
                && actual.SequenceEqual(expected);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            return false;
        }
    }

    /// <summary>Null when the file is missing, damaged, or made from other data.</summary>
    public static TResult? Load<TResult>(
        string path, int format, ReadOnlySpan<byte> fingerprint, Decode<TResult> decode)
        where TResult : class
    {
        byte[]? packed = null;
        byte[]? payload = null;
        try
        {
            if (!File.Exists(path))
            {
                return null;
            }

            using FileStream file = Open(path);
            if (file.Length is < HeaderBytes or > MaxPayloadBytes)
            {
                return null;
            }

            int length = (int)file.Length;
            packed = ArrayPool<byte>.Shared.Rent(length);
            file.ReadExactly(packed, 0, length);
            ReadOnlySpan<byte> all = packed.AsSpan(0, length);
            Span<byte> expected = stackalloc byte[HeaderBytes];
            WriteKey(expected, format, fingerprint);
            int size = MemoryMarshal.Read<int>(all[KeyBytes..]);
            MemoryMarshal.Write(expected[KeyBytes..], size);
            SHA256.HashData(all[HeaderBytes..], expected[(KeyBytes + sizeof(int))..]);
            if (!all[..HeaderBytes].SequenceEqual(expected) || size is < 0 or > MaxPayloadBytes)
            {
                return null;
            }

            payload = ArrayPool<byte>.Shared.Rent(size);
            using var body = new MemoryStream(packed, HeaderBytes, length - HeaderBytes, writable: false);
            using var inflate = new DeflateStream(body, CompressionMode.Decompress);
            inflate.ReadExactly(payload, 0, size);
            var reader = new Reader(payload.AsSpan(0, size));
            TResult result = decode(ref reader);
            return reader.AtEnd ? result : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidDataException)
        {
            return null;
        }
        finally
        {
            Return(packed);
            Return(payload);
        }

        static void Return(byte[]? rented)
        {
            if (rented is not null)
            {
                ArrayPool<byte>.Shared.Return(rented);
            }
        }
    }

    private static FileStream Open(string path) =>
        new(path, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete, bufferSize: 1);

    private static void WriteKey(Span<byte> header, int format, ReadOnlySpan<byte> fingerprint)
    {
        if (fingerprint.Length != SHA256.HashSizeInBytes)
        {
            throw new ArgumentException("SHA-256 expected", nameof(fingerprint));
        }

        MemoryMarshal.Write(header, Magic);
        MemoryMarshal.Write(header[4..], format);
        fingerprint.CopyTo(header[8..]);
    }
}
