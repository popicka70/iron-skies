using System;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class ForestLodModelTests
{
    private static readonly GraphicsQualityPreset[] Presets =
    {
        GraphicsQualityPreset.Low,
        GraphicsQualityPreset.Medium,
        GraphicsQualityPreset.High,
        GraphicsQualityPreset.Ultra,
    };

    private static readonly double[] TestAgls = { 0.0, 200.0, 500.0, 1000.0, 1400.0, 1600.0, 1900.0 };

    [Fact]
    public void CpuPlacementRingsCoverShaderCrossFadeAcrossAllPresetsAndRelief()
    {
        double[] terrainOffsets = { -350.0, 0.0, 550.0 };

        foreach (GraphicsQualityPreset preset in Presets)
        {
            GraphicsQualityProfile profile = GraphicsQualityModel.ProfileFor(preset);
            ForestLodRanges ranges = ForestLodModel.ComputeRanges(profile.VegetationDetailScale);

            Assert.True(ranges.NearFadeStart < ranges.NearFadeEnd);
            Assert.True(ranges.NearFadeEnd < ranges.MidHandoverStart);
            Assert.True(ranges.MidHandoverStart < ranges.MidHandoverEnd);
            Assert.True(ranges.MidHandoverEnd < ranges.MidRadius);

            // Ultra invests extra GPU budget in MidRadius rather than invisible Near trees past 2 km.
            Assert.True(ranges.NearRadius <= 2500.0);

            foreach (double agl in TestAgls)
            {
                double effNear = ForestLodModel.ComputeEffectiveNearRadius(in ranges, agl);
                double effMidMin = ForestLodModel.ComputeEffectiveMidMinRadius(in ranges, agl);

                // NearLod0 horizontal radius covers NearFadeEnd across full NearRefocus drift.
                Assert.True(ranges.NearLod0Radius - ForestLodModel.BaseNearRefocusMeters >= ranges.NearFadeEnd,
                    $"Preset {preset}: NearLod0Radius {ranges.NearLod0Radius} too small for NearFadeEnd {ranges.NearFadeEnd}");

                foreach (double valleyDrop in terrainOffsets)
                {
                    double dy = System.Math.Max(0.0, agl + valleyDrop);
                    // Only test ground points whose vertical separation is below the MidHandoverEnd 3D shell.
                    if (dy >= ranges.MidHandoverEnd)
                    {
                        continue;
                    }

                    // For any point on the ground inside the 3D MidHandoverEnd shell, NearImpostor must cover it
                    // across the full NearRefocus drift (for relief within [-350, +550]).
                    if (valleyDrop >= -ForestLodModel.DefaultReliefAllowanceMeters)
                    {
                        double maxHorizForNear = System.Math.Sqrt(
                            ranges.MidHandoverEnd * ranges.MidHandoverEnd - dy * dy);
                        Assert.True(effNear - ForestLodModel.BaseNearRefocusMeters >= maxHorizForNear,
                            $"Preset {preset} AGL={agl} drop={valleyDrop}: effNear={effNear} leaves gap before {maxHorizForNear}");
                    }

                    // MidImpostor must already be active at or before 3D distance MidHandoverStart
                    // across full MidRefocus drift, even over deep valleys (+550 m drop).
                    // When effMidMin == 0, Mid has no inner exclusion hole at all.
                    if (dy < ranges.MidHandoverStart)
                    {
                        if (effMidMin > 0.0)
                        {
                            double minHorizForMid = System.Math.Sqrt(
                                ranges.MidHandoverStart * ranges.MidHandoverStart - dy * dy);
                            Assert.True(effMidMin + ForestLodModel.BaseMidRefocusMeters <= minHorizForMid,
                                $"Preset {preset} AGL={agl} drop={valleyDrop}: effMidMin={effMidMin} leaves hole past {minHorizForMid}");
                        }
                    }
                    else
                    {
                        Assert.Equal(0.0, effMidMin);
                    }
                }
            }
        }
    }

    [Fact]
    public void SolidForestDeduplicatedNearStemCountFitsInsideMaxNearPerTile()
    {
        ForestLodRanges highRanges = ForestLodModel.ComputeRanges(
            GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.High).VegetationDetailScale);
        double r = highRanges.NearRadius;
        double spacing = ForestNearThinning.SpacingMeters;
        int bound = (int)System.Math.Ceiling(r / spacing);
        double rSq = r * r;

        int kept = 0;
        for (int gy = -bound; gy <= bound; gy++)
        {
            for (int gx = -bound; gx <= bound; gx++)
            {
                double x = gx * spacing;
                double y = gy * spacing;
                double dSq = x * x + y * y;
                if (dSq > rSq)
                {
                    continue;
                }

                double dist = System.Math.Sqrt(dSq);
                uint hash = (uint)(gx * 73856093 ^ gy * 19349663);
                if (!ForestNearThinning.ShouldSkip(dist, hash))
                {
                    kept++;
                }
            }
        }

        Assert.InRange(kept, 30_000, 39_999);
    }
}
