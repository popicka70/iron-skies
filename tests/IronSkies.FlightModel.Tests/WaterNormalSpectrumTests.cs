using System;
using System.Diagnostics;
using IronSkies.Game.World;
using SysMath = System.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class WaterNormalSpectrumTests
{
    [Fact]
    public void FineAndBroadSpectra_AreDeterministicNormalizedAndDirectional()
    {
        VerifySpec(WaterNormalSpectrumModel.FineChop, expectedMinAnisotropy: 1.15);
        VerifySpec(WaterNormalSpectrumModel.BroadSwell, expectedMinAnisotropy: 1.35);
    }

    private static void VerifySpec(
        WaterNormalSpectrumModel.SpectrumSpec spec,
        double expectedMinAnisotropy)
    {
        byte[] first = WaterNormalSpectrumModel.BuildNormalRgba(in spec);
        byte[] second = WaterNormalSpectrumModel.BuildNormalRgba(in spec);
        Assert.Equal(spec.Size * spec.Size * 4, first.Length);
        Assert.Equal(first, second);

        int n = spec.Size;
        double sumX = 0.0;
        double sumY = 0.0;
        double sumZ = 0.0;
        double sumSlopeX2 = 0.0;
        double sumSlopeY2 = 0.0;
        double sumSlopeMag = 0.0;

        for (int i = 0; i < n * n; i++)
        {
            int o = i * 4;
            double nx = first[o] / 255.0 * 2.0 - 1.0;
            double ny = first[o + 1] / 255.0 * 2.0 - 1.0;
            double nz = first[o + 2] / 255.0 * 2.0 - 1.0;
            Assert.Equal(255, first[o + 3]);

            double len = SysMath.Sqrt(nx * nx + ny * ny + nz * nz);
            Assert.InRange(len, 0.96, 1.04);
            Assert.True(nz > 0.15, $"Unexpected downward/degenerate normal z={nz} at pixel {i}");

            sumX += nx;
            sumY += ny;
            sumZ += nz;

            double sx = -nx / nz;
            double sy = -ny / nz;
            sumSlopeX2 += sx * sx;
            sumSlopeY2 += sy * sy;
            sumSlopeMag += SysMath.Sqrt(sx * sx + sy * sy);
        }

        double count = n * n;
        // Zero-mean wave surface: mean horizontal normal components stay near zero.
        Assert.InRange(SysMath.Abs(sumX / count), 0.0, 0.015);
        Assert.InRange(SysMath.Abs(sumY / count), 0.0, 0.015);
        Assert.True(sumZ / count > 0.85);

        // Mean slope magnitude matches the requested calibration target closely.
        double meanSlope = sumSlopeMag / count;
        Assert.InRange(meanSlope, spec.TargetMeanSlope * 0.90, spec.TargetMeanSlope * 1.10);

        // Wind propagates along Y -> waves have steeper slope along Y than X (elongated crests).
        double rmsX = SysMath.Sqrt(sumSlopeX2 / count);
        double rmsY = SysMath.Sqrt(sumSlopeY2 / count);
        double anisotropy = rmsY / SysMath.Max(rmsX, 1e-6);
        Assert.True(
            anisotropy >= expectedMinAnisotropy,
            $"Expected directional wave crest anisotropy >= {expectedMinAnisotropy}, got {anisotropy:F3}");

        // Seamless tileability: seam gradient across x=0/n-1 and y=0/n-1 matches interior step magnitude.
        double interiorDiff = 0.0;
        double seamDiff = 0.0;
        for (int y = 0; y < n; y++)
        {
            int mid0 = (y * n + (n / 2)) * 4;
            int mid1 = (y * n + (n / 2) + 1) * 4;
            int edge0 = (y * n + (n - 1)) * 4;
            int edge1 = (y * n) * 4;
            interiorDiff += SysMath.Abs(first[mid0] - first[mid1]) + SysMath.Abs(first[mid0 + 1] - first[mid1 + 1]);
            seamDiff += SysMath.Abs(first[edge0] - first[edge1]) + SysMath.Abs(first[edge0 + 1] - first[edge1 + 1]);
        }
        Assert.True(
            seamDiff <= interiorDiff * 1.35 + 1.0,
            $"Tile seam discontinuity detected: seamDiff={seamDiff}, interiorDiff={interiorDiff}");
    }
}

[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public sealed class WaterNormalSpectrumTimingTests
{
    [Fact]
    public void GenerationRuntime_FitsStartupBudget()
    {
        // Warm JIT on a small spectrum first, then time full 512x512 generation.
        var warmup = WaterNormalSpectrumModel.FineChop with { Size = 64, MaxWaveNumber = 24, RolloffWaveNumber = 16 };
        _ = WaterNormalSpectrumModel.BuildNormalRgba(in warmup);

        var sw = Stopwatch.StartNew();
        _ = WaterNormalSpectrumModel.BuildNormalRgba(in WaterNormalSpectrumModel.FineChop);
        _ = WaterNormalSpectrumModel.BuildNormalRgba(in WaterNormalSpectrumModel.BroadSwell);
        sw.Stop();

        Assert.True(sw.ElapsedMilliseconds < 1500, $"Expected fast startup synthesis, took {sw.ElapsedMilliseconds} ms");
    }
}
