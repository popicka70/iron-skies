using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class BridgeElevationTests
{
    private sealed class RiverTerrain(
        double bankHeight,
        double bedHeight,
        double waterSurface,
        double waterHalfSpan)
        : IGroundSurface, IWaterSurfaceProvider
    {
        public double HeightAt(double eastMeters, double northMeters) =>
            System.Math.Abs(eastMeters) <= waterHalfSpan ? bedHeight : bankHeight;

        public bool TryGetWaterSurface(double eastMeters, double northMeters, out double waterSurfaceMeters)
        {
            if (System.Math.Abs(eastMeters) <= waterHalfSpan)
            {
                waterSurfaceMeters = waterSurface;
                return true;
            }

            waterSurfaceMeters = 0.0;
            return false;
        }
    }

    private sealed class DryTerrain(double elevation) : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => elevation;
    }

    [Fact]
    public void ComputeDeckProfile_OverCarvedRiverbed_LiftsDeckAndSoffitAboveWater()
    {
        // Simulates CarvedTerrain: banks 12 m, carved bed 8.5 m, water at 10.0 m.
        var terrain = new RiverTerrain(bankHeight: 12.0, bedHeight: 8.5, waterSurface: 10.0, waterHalfSpan: 45.0);
        var samples = new List<DrapedSample>
        {
            new(-60.0, 0.0, 0.0, 0.0),
            new(-30.0, 0.0, 30.0, 0.0),
            new(0.0, 0.0, 60.0, 0.0),
            new(30.0, 0.0, 90.0, 0.0),
            new(60.0, 0.0, 120.0, 0.0),
        };
        double thickness = BridgeGeometry.RendererThicknessMeters(StructureCell.Bridge.Truss);
        Span<double> beds = stackalloc double[samples.Count];

        BridgeGeometry.ComputeDeckProfile(samples, liftMeters: 0.7, thicknessMeters: thickness, terrain, terrain, beds);

        double minClearance = BridgeGeometry.MinWaterClearanceMeters(120.0);
        for (int i = 0; i < samples.Count; i++)
        {
            if (terrain.TryGetWaterSurface(samples[i].East, samples[i].North, out double wz))
            {
                double soffit = samples[i].Y - thickness;
                Assert.True(soffit >= wz + minClearance - 1e-6,
                    $"Sample {i} soffit {soffit:F2}m < water+clearance {(wz + minClearance):F2}m");
                Assert.Equal(8.5, beds[i], 6);
            }
        }
    }

    [Fact]
    public void ComputeDeckProfile_ShortBridgeAnchoredInCarvedRiver_LiftsEndpointsAboveWater()
    {
        // Short 24 m crossing whose endpoints both sit on carved river cells (11.7 m bed vs 13.2 m water).
        var terrain = new RiverTerrain(bankHeight: 14.0, bedHeight: 11.7, waterSurface: 13.2, waterHalfSpan: 20.0);
        var samples = new List<DrapedSample>
        {
            new(-12.0, 0.0, 0.0, 0.0),
            new(0.0, 0.0, 12.0, 0.0),
            new(12.0, 0.0, 24.0, 0.0),
        };
        double thickness = BridgeGeometry.RendererThicknessMeters(StructureCell.Bridge.StoneArch);
        Span<double> beds = stackalloc double[samples.Count];

        BridgeGeometry.ComputeDeckProfile(samples, liftMeters: 0.65, thicknessMeters: thickness, terrain, terrain, beds);

        double minRequiredDeck = 13.2 + thickness + BridgeGeometry.MinWaterClearanceMeters(24.0);
        foreach (DrapedSample s in samples)
        {
            Assert.True(s.Y >= minRequiredDeck - 1e-6,
                $"Short bridge deck {s.Y:F2}m fell below {minRequiredDeck:F2}m");
        }
    }

    [Fact]
    public void ComputeDeckProfile_OverDryLand_PreservesPre0040ProfileIdentically()
    {
        var dry = new DryTerrain(elevation: 52.0);
        var samples = new List<DrapedSample>
        {
            new(-40.0, 0.0, 0.0, 0.0),
            new(0.0, 0.0, 40.0, 0.0),
            new(40.0, 0.0, 80.0, 0.0),
        };
        Span<double> beds = stackalloc double[samples.Count];

        BridgeGeometry.ComputeDeckProfile(samples, liftMeters: 0.7, thicknessMeters: 1.0, dry, water: null, beds);

        Assert.Equal(52.7, samples[0].Y, 6);
        Assert.Equal(53.0, samples[1].Y, 6);
        Assert.Equal(52.7, samples[2].Y, 6);
    }

    [Fact]
    public void ComputeStraightDeckParameters_ArchBridgeInCarvedBed_ClearsWater()
    {
        // Models Nijmegen Waalbrug / Pont Albert-Louppe: low bank/bed endpoints + deep river water.
        var terrain = new RiverTerrain(bankHeight: 11.5, bedHeight: 8.3, waterSurface: 13.2, waterHalfSpan: 120.0);

        BridgeGeometry.ComputeStraightDeckParameters(
            westEast: -100.0, westNorth: 0.0,
            eastEast: 100.0, eastNorth: 0.0,
            liftMeters: 0.55, thicknessMeters: 1.25,
            (e, n) => terrain.HeightAt(e, n),
            (e, n) => terrain.TryGetWaterSurface(e, n, out double w) ? w : null,
            out double deckWest, out double deckEast, out double raise);

        double minClear = BridgeGeometry.MinWaterClearanceMeters(200.0);
        for (int i = 0; i <= 8; i++)
        {
            double t = i / 8.0;
            double deck = deckWest + (deckEast - deckWest) * t + raise * System.Math.Sin(System.Math.PI * t);
            double soffit = deck - 1.25;
            Assert.True(soffit >= 13.2 + minClear - 1e-6,
                $"t={t:F2} soffit {soffit:F2}m < {(13.2 + minClear):F2}m");
        }
    }

    [Fact]
    public void ComputeCellBridgeId_DeterministicAndNonCollidingOnDifferentCellsOrPoints()
    {
        var lineA = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Primary,
            Flags = StructureCell.LineBridge,
            Width = 8.0f,
            Bridge = StructureCell.Bridge.Truss,
            Points = [100f, 200f, 320f, 200f],
        };
        var lineB = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Primary,
            Flags = StructureCell.LineBridge,
            Width = 8.0f,
            Bridge = StructureCell.Bridge.Truss,
            Points = [100f, 210f, 320f, 210f],
        };

        ulong idA1 = BridgeGeometry.ComputeCellBridgeId(10, -5, lineA);
        ulong idA2 = BridgeGeometry.ComputeCellBridgeId(10, -5, lineA);
        ulong idDifferentCell = BridgeGeometry.ComputeCellBridgeId(11, -5, lineA);
        ulong idB = BridgeGeometry.ComputeCellBridgeId(10, -5, lineB);

        Assert.Equal(idA1, idA2);
        Assert.True(BridgeGeometry.IsCellBridgeId(idA1));
        Assert.NotEqual(idA1, idDifferentCell);
        Assert.NotEqual(idA1, idB);
    }

    [Fact]
    public void ComputeBridgeSectionCount_ScalesCappedAt8()
    {
        Assert.Equal(1, BridgeGeometry.ComputeBridgeSectionCount(18.0, StructureCell.Bridge.Girder));
        Assert.Equal(3, BridgeGeometry.ComputeBridgeSectionCount(150.0, StructureCell.Bridge.Truss));
        Assert.Equal(8, BridgeGeometry.ComputeBridgeSectionCount(500.0, StructureCell.Bridge.StoneArch));
    }
}
