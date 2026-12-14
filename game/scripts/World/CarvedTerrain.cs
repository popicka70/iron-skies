using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>Wraps a terrain source and subtracts river-channel depth from it.</summary>
public sealed class CarvedTerrain : ITerrainSource, IWaterSurfaceProvider
{
    public delegate bool DynamicWaterQuery(
        double eastMeters, double northMeters, out double waterSurfaceMeters);

    public DynamicWaterQuery? DynamicWaterSampler { get; set; }

    private readonly ITerrainSource _base;
    private readonly RiverCarver _carver;
    internal WaterwayData? Waterways => _carver.Waterways;

    public CarvedTerrain(ITerrainSource baseTerrain, RiverCarver carver)
    {
        _base = baseTerrain;
        _carver = carver;
    }

    public TerrainMeta Meta => _base.Meta;
    public int Width => _base.Width;
    public int Height => _base.Height;
    public double Spacing => _base.Spacing;
    public double HalfExtent => _base.HalfExtent;
    public System.Collections.Generic.IReadOnlyList<TerrainLayer> Layers => _base.Layers;

    internal double UncarvedHeightAt(double east, double north) => _base.HeightAt(east, north);

    internal bool IsNearRiver(double east, double north, double marginMeters) =>
        _carver.IsNearRiver(east, north, marginMeters);

    public bool TryGetWaterSurface(double eastMeters, double northMeters, out double waterSurfaceMeters)
    {
        bool found = false;
        double best = double.NegativeInfinity;

        if (Waterways?.Covers(eastMeters, northMeters) == true)
        {
            double surface = Waterways.SurfaceAt(eastMeters, northMeters);
            if (double.IsFinite(surface))
            {
                best = surface;
                found = true;
            }
        }

        if (!found && _carver.IsInLegacyRiverChannel(eastMeters, northMeters))
        {
            double riverSurface = Math.Max(0.0, HeightAt(eastMeters, northMeters) + 1.2);
            if (double.IsFinite(riverSurface))
            {
                best = riverSurface;
                found = true;
            }
        }

        if (DynamicWaterSampler is { } dyn && dyn(eastMeters, northMeters, out double dynW)
            && double.IsFinite(dynW))
        {
            if (!found || dynW > best)
            {
                best = dynW;
            }
            found = true;
        }

        waterSurfaceMeters = found ? best : 0.0;
        return found;
    }

    public double HeightAt(double eastMeters, double northMeters) =>
        HeightAt(eastMeters, northMeters, 0, out _);

    internal double HeightAt(double eastMeters, double northMeters, double bankShoulder, out double raw)
    {
        raw = _base.HeightAt(eastMeters, northMeters);
        if (Waterways?.Covers(eastMeters, northMeters) == true)
        {
            if (bankShoulder < 0)
                return raw;
            double surface = Waterways.SurfaceAt(eastMeters, northMeters, bankShoulder, out double distance);
            if (!double.IsFinite(surface))
                return raw;
            if (distance == 0)
                return Math.Min(raw, surface - 1.5);
            // A small render-only shoulder keeps the coarse mesh from poking
            // through the precise shoreline. Never enlarge the water footprint.
            double fade = Math.Clamp((1 - distance / bankShoulder) * 3, 0, 1);
            return raw - Math.Clamp(raw - surface + 1.5, 0, 6) * fade;
        }
        return raw + _carver.Carve(eastMeters, northMeters);
    }

    internal static IGroundSurface GroundSurface(ITerrainSource terrain, WaterMask? mask)
    {
        if (terrain is CarvedTerrain carved && carved.Waterways is { } waterways)
            return new DetailedGround(carved, waterways, mask);
        return mask is null ? terrain : new WaterGround(terrain, mask);
    }

    private sealed class DetailedGround(CarvedTerrain map, WaterwayData waterways, WaterMask? mask)
        : IGroundSurface, IWaterSurfaceProvider
    {
        public bool TryGetWaterSurface(double eastMeters, double northMeters, out double waterSurfaceMeters)
        {
            if (map.TryGetWaterSurface(eastMeters, northMeters, out double mapped))
            {
                waterSurfaceMeters = mapped;
                return true;
            }

            double ground = map.UncarvedHeightAt(eastMeters, northMeters);
            if (mask?.IsWater(eastMeters, northMeters, ground) == true)
            {
                waterSurfaceMeters = Math.Max(0.0, ground);
                return true;
            }

            waterSurfaceMeters = 0.0;
            return false;
        }

        public double HeightAt(double east, double north)
        {
            double ground = map.HeightAt(east, north);
            if (map.DynamicWaterSampler is { } dyn && dyn(east, north, out double dynWater)
                && double.IsFinite(dynWater))
            {
                ground = Math.Max(ground, dynWater);
            }
            if (!waterways.Covers(east, north))
                return mask?.IsWater(east, north, ground) == true ? Math.Max(0, ground) : ground;
            double river = waterways.SurfaceAt(east, north);
            if (double.IsFinite(river))
                ground = Math.Max(ground, river);
            bool sea = waterways.IsInland(east, north)
                ? mask?.ClassAt(east, north) == WaterClass.Water
                : mask?.IsWater(east, north, map.UncarvedHeightAt(east, north)) == true;
            return sea ? Math.Max(0, ground) : ground;
        }
    }
}
