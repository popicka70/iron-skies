using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>Wraps a terrain source and subtracts river-channel depth from it.</summary>
public sealed class CarvedTerrain : ITerrainSource, IWaterSurfaceProvider, IMappedWater, IGroundSurfaceBounds, IGeodeticHeightBounds
{
    public delegate bool DynamicWaterQuery(
        double eastMeters, double northMeters, out double waterSurfaceMeters);

    public DynamicWaterQuery? DynamicWaterSampler { get; set; }
    public Func<double, double, double>? DynamicWaterUpperBound { get; set; }

    private readonly ITerrainSource _base;
    private readonly RiverCarver _carver;
    internal ITerrainSource UncarvedBase => _base;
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

    public bool TryGetMappedWater(double eastMeters, double northMeters, out double surfaceMeters)
    {
        if (Waterways?.Covers(eastMeters, northMeters) == true)
        {
            // The old hand-drawn river ribbons are not drawn where mapped waterways exist.
            surfaceMeters = Waterways.SurfaceAt(eastMeters, northMeters);
            return double.IsFinite(surfaceMeters);
        }

        surfaceMeters = 0.0;
        if (!_carver.IsInLegacyRiverChannel(eastMeters, northMeters))
        {
            return false;
        }

        surfaceMeters = Math.Max(0.0, HeightAt(eastMeters, northMeters) + 1.2);
        return true;
    }

    public bool MayHoldMappedWater(double minEast, double minNorth, double maxEast, double maxNorth)
    {
        if (Waterways?.MayTouch(minEast, minNorth, maxEast, maxNorth) == true)
        {
            return true;
        }

        double width = maxEast - minEast, height = maxNorth - minNorth;
        return _carver.IsNearRiver(0.5 * (minEast + maxEast), 0.5 * (minNorth + maxNorth),
            0.5 * Math.Sqrt(width * width + height * height) + 1.0);
    }

    /// <summary>
    /// True when ground and water queries within <paramref name="reach"/> of the point need no disk read.
    /// Otherwise workers start to load what is missing and the caller tries again later.
    /// </summary>
    internal bool PrepareNear(double eastMeters, double northMeters, double reach)
    {
        bool ground = _base is not GeodeticTerrain geodetic || geodetic.PrepareNear(eastMeters, northMeters, reach);
        bool water = Waterways?.Prepare(eastMeters, northMeters, reach) ?? true;
        return ground && water;
    }

    public double HeightAt(double eastMeters, double northMeters) =>
        HeightAt(eastMeters, northMeters, 0, out _);

    public double UpperBoundHeightAt(double eastMeters, double northMeters) =>
        _base is IGroundSurfaceBounds bounds
            ? bounds.UpperBoundHeightAt(eastMeters, northMeters)
            : double.PositiveInfinity;

    public double ComputeNeighborhoodMslUpperBound(double latitudeRad, double longitudeRad) =>
        _base is IGeodeticHeightBounds bounds
            ? bounds.ComputeNeighborhoodMslUpperBound(latitudeRad, longitudeRad)
            : double.PositiveInfinity;

    public double ComputeLocalMslUpperBound(
        double latitudeRad, double longitudeRad, out double safeRadiusMeters)
    {
        if (_base is IGeodeticHeightBounds bounds)
        {
            return bounds.ComputeLocalMslUpperBound(latitudeRad, longitudeRad, out safeRadiusMeters);
        }

        safeRadiusMeters = 0.0;
        return double.PositiveInfinity;
    }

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

    /// <summary>Ground of the near terrain mesh, with the banks cut back beside water.</summary>
    internal IGroundSurface MeshGround => _meshGround ??= new BankedGround(this);
    private IGroundSurface? _meshGround;

    private sealed class BankedGround(CarvedTerrain map) : IGroundSurface
    {
        public double HeightAt(double east, double north) =>
            map.HeightAt(east, north, WaterwayData.MaxBankShoulder, out _);
    }

    internal static IGroundSurface GroundSurface(ITerrainSource terrain, WaterMask? mask)
    {
        if (terrain is CarvedTerrain carved && carved.Waterways is { } waterways)
            return new DetailedGround(carved, waterways, mask);
        return mask is null ? terrain : new WaterGround(terrain, mask);
    }

    private sealed class DetailedGround(CarvedTerrain map, WaterwayData waterways, WaterMask? mask)
        : IGroundSurface, IWaterSurfaceProvider, IGroundSurfaceBounds, IGeodeticHeightBounds
    {
        public double ComputeNeighborhoodMslUpperBound(double latitudeRad, double longitudeRad) =>
            map.ComputeNeighborhoodMslUpperBound(latitudeRad, longitudeRad);
        public double ComputeLocalMslUpperBound(
            double latitudeRad, double longitudeRad, out double safeRadiusMeters) =>
            map.ComputeLocalMslUpperBound(latitudeRad, longitudeRad, out safeRadiusMeters);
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

        public double UpperBoundHeightAt(double eastMeters, double northMeters)
        {
            double dynUpper = double.NegativeInfinity;
            if (map.DynamicWaterSampler is not null)
            {
                if (map.DynamicWaterUpperBound is not { } dynBound)
                {
                    return double.PositiveInfinity;
                }

                dynUpper = dynBound(eastMeters, northMeters);
                if (double.IsPositiveInfinity(dynUpper))
                {
                    return double.PositiveInfinity;
                }
            }

            double baseUpper = map.UpperBoundHeightAt(eastMeters, northMeters);
            if (!double.IsFinite(baseUpper))
            {
                return double.PositiveInfinity;
            }

            // Carving only lowers terrain; river surface stays within surrounding bank height + conservative margin.
            double upper = Math.Max(0.0, baseUpper + 30.0);
            return dynUpper > upper ? dynUpper : upper;
        }

        public double HeightAt(double east, double north)
        {
            double raw = map.UncarvedHeightAt(east, north);
            double ground;
            if (waterways.Covers(east, north))
            {
                double surface = waterways.SurfaceAt(east, north, 0.0, out double distance);
                if (double.IsFinite(surface))
                {
                    ground = distance == 0.0 ? Math.Min(raw, surface - 1.5) : raw;
                    ground = Math.Max(ground, surface);
                }
                else
                {
                    ground = raw;
                }

                if (map.DynamicWaterSampler is { } dyn && dyn(east, north, out double dynWater)
                    && double.IsFinite(dynWater))
                {
                    ground = Math.Max(ground, dynWater);
                }

                bool sea = waterways.IsInland(east, north)
                    ? mask?.ClassAt(east, north) == WaterClass.Water
                    : mask?.IsWater(east, north, raw) == true;
                return sea ? Math.Max(0.0, ground) : ground;
            }

            ground = raw + map._carver.Carve(east, north);
            if (map.DynamicWaterSampler is { } dyn2 && dyn2(east, north, out double dynWater2)
                && double.IsFinite(dynWater2))
            {
                ground = Math.Max(ground, dynWater2);
            }

            return mask?.IsWater(east, north, ground) == true ? Math.Max(0.0, ground) : ground;
        }
    }
}
