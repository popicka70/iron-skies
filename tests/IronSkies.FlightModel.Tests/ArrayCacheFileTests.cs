using System.IO;
using System.Security.Cryptography;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0112: a damaged or outdated cache file means "not cached", never wrong data or an error.</summary>
public sealed class ArrayCacheFileTests : IDisposable
{
    private const int Format = 3;
    private static readonly byte[] Key = SHA256.HashData("model v1"u8);
    private static readonly Vec3[] Points = [new(1.5, -2.0, 0.1), new(double.NaN, -0.0, 3e300)];
    private static readonly int[] Indices = [0, 1, 0, 1];

    private readonly string _folder = Path.Combine(Path.GetTempPath(), $"iron-skies-cache-{Guid.NewGuid():N}");

    private string File1 => Path.Combine(_folder, "sub", "a.mesh");

    [Fact]
    public void ArraysComeBackBitForBit()
    {
        Assert.True(Save());

        (Vec3[] points, int[] none, int[] indices) = Load()!;
        Assert.Equal(Points.Select(p => BitConverter.DoubleToInt64Bits(p.X)), points.Select(p => BitConverter.DoubleToInt64Bits(p.X)));
        Assert.Equal(Points.Select(p => BitConverter.DoubleToInt64Bits(p.Y)), points.Select(p => BitConverter.DoubleToInt64Bits(p.Y)));
        Assert.Empty(none);
        Assert.Equal(Indices, indices);
        Assert.True(ArrayCacheFile.IsCurrent(File1, Format, Key));
        Assert.Single(Directory.GetFiles(Path.GetDirectoryName(File1)!));
    }

    [Fact]
    public void AnotherModelOrFormatIsNotCached()
    {
        Assert.Null(Load());
        Assert.False(ArrayCacheFile.IsCurrent(File1, Format, Key));

        Save();
        byte[] other = SHA256.HashData("model v2"u8);
        Assert.Null(Load(key: other));
        Assert.Null(Load(format: Format + 1));
        Assert.False(ArrayCacheFile.IsCurrent(File1, Format, other));
        Assert.False(ArrayCacheFile.IsCurrent(File1, Format + 1, Key));
    }

    [Fact]
    public void EveryDamagedByteAndEveryShorterFileIsFound()
    {
        Save();
        byte[] good = File.ReadAllBytes(File1);
        for (int i = 0; i < good.Length; i++)
        {
            byte[] bad = (byte[])good.Clone();
            bad[i] ^= 0x10;
            File.WriteAllBytes(File1, bad);
            Assert.Null(Load());

            File.WriteAllBytes(File1, good[..i]);
            Assert.Null(Load());
        }

        Assert.True(Save()); // and is simply written again
        Assert.NotNull(Load());
    }

    [Fact]
    public void AReaderThatExpectsOtherArraysGetsNothing()
    {
        Save();
        Assert.Null(ArrayCacheFile.Load(File1, Format, Key, (ref ArrayCacheFile.Reader r) => r.Next<Vec3>()));
        Assert.Null(ArrayCacheFile.Load(File1, Format, Key, (ref ArrayCacheFile.Reader r) =>
        {
            for (int i = 0; i < 4; i++)
            {
                r.Next<int>();
            }

            return "read past the end";
        }));
    }

    [Fact]
    public void AFolderThatCannotBeWrittenIsNoError()
    {
        Directory.CreateDirectory(_folder);
        File.WriteAllText(Path.Combine(_folder, "sub"), "a file where the folder should be");
        Assert.False(Save());
        Assert.Null(Load());
    }

    private bool Save()
    {
        var writer = new ArrayCacheFile.Writer();
        writer.Add(Points);
        writer.Add(Array.Empty<int>());
        writer.Add(Indices);
        return writer.Save(File1, Format, Key);
    }

    private Tuple<Vec3[], int[], int[]>? Load(byte[]? key = null, int format = Format) =>
        ArrayCacheFile.Load(File1, format, key ?? Key, (ref ArrayCacheFile.Reader r) =>
            Tuple.Create(r.Next<Vec3>(), r.Next<int>(), r.Next<int>()));

    public void Dispose()
    {
        if (Directory.Exists(_folder))
        {
            Directory.Delete(_folder, recursive: true);
        }
    }
}
