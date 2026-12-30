using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game.World;

/// <summary>
/// A continental base heightmap with finer regional/fine patches on top. Layers may be
/// centred anywhere in the base coordinate system; each layer's UTM origin is converted
/// to a local offset. Height boundaries are feathered to avoid cliffs.
/// </summary>
public sealed class CompositeTerrain : ITerrainSource, IGroundSurfaceBounds
{
    private readonly ITerrainSource _base;
    private readonly TerrainLayer[] _layers;
    private readonly TerrainLayer[] _details;

    public CompositeTerrain(Heightmap baseMap, params Heightmap[] details)
        : this((ITerrainSource)baseMap, details)
    {
    }

    /// <summary>
    /// Composes finer detail heightmaps over any base source (a heightmap, a
    /// composite, or the streamed 90 m tile source). Details are applied
    /// coarse-to-fine, so the last one wins.
    /// </summary>
    public CompositeTerrain(ITerrainSource baseTerrain, params Heightmap[] details)
    {
        _base = baseTerrain;
        var detailLayers = new List<TerrainLayer>(details.Length);
        foreach (Heightmap detail in details)
        {
            if (detail is null || ReferenceEquals(detail, baseTerrain))
            {
                continue;
            }

            detailLayers.Add(new TerrainLayer(
                detail,
                detail.Meta.Origin.Easting - baseTerrain.Meta.Origin.Easting,
                detail.Meta.Origin.Northing - baseTerrain.Meta.Origin.Northing));
        }

        // Coarse to fine. Extent is the primary key; for layers with the same extent
        // (the 500 m and 250 m continental details) the coarser spacing is applied
        // first so the finer one wins the blend deterministically.
        detailLayers.Sort(CompareCoarseFirst);
        _details = detailLayers.ToArray();

        var all = new List<TerrainLayer>(
            baseTerrain.Layers.Count + _details.Length);
        all.AddRange(baseTerrain.Layers);
        all.AddRange(_details);
        _layers = all.ToArray();
    }

    public IReadOnlyList<TerrainLayer> Layers => _layers;
    public TerrainMeta Meta => _base.Meta;
    public int Width => _base.Width;
    public int Height => _base.Height;
    public double Spacing => _base.Spacing;
    public double HalfExtent => _base.HalfExtent;

    public double HeightAt(double eastMeters, double northMeters) =>
        HeightAtWithLayers(_base, _details, eastMeters, northMeters);

    public double UpperBoundHeightAt(double eastMeters, double northMeters) =>
        UpperBoundWithLayers(_base, _details, eastMeters, northMeters);

    internal static double UpperBoundWithLayers(
        ITerrainSource baseSource, IReadOnlyList<TerrainLayer> layers,
        double eastMeters, double northMeters)
    {
        int fullIndex = -1;
        for (int i = layers.Count - 1; i >= 0; i--)
        {
            if (LayerBlend(layers[i], eastMeters, northMeters) >= 1.0)
            {
                fullIndex = i;
                break;
            }
        }

        double upper;
        if (fullIndex >= 0)
        {
            TerrainLayer full = layers[fullIndex];
            upper = full.Map.HeightAt(eastMeters - full.OffsetEast, northMeters - full.OffsetNorth);
        }
        else if (baseSource is IGroundSurfaceBounds baseBounds)
        {
            upper = baseBounds.UpperBoundHeightAt(eastMeters, northMeters);
        }
        else
        {
            return double.PositiveInfinity;
        }

        for (int i = fullIndex + 1; i < layers.Count; i++)
        {
            TerrainLayer layer = layers[i];
            if (LayerBlend(layer, eastMeters, northMeters) > 0.0)
            {
                double lh = layer.Map.HeightAt(eastMeters - layer.OffsetEast, northMeters - layer.OffsetNorth);
                if (lh > upper) upper = lh;
            }
        }

        return upper;
    }

    internal static double HeightAtWithLayers(
        ITerrainSource baseSource, IReadOnlyList<TerrainLayer> layers,
        double eastMeters, double northMeters)
    {
        int fullIndex = -1;
        for (int i = layers.Count - 1; i >= 0; i--)
        {
            if (LayerBlend(layers[i], eastMeters, northMeters) >= 1.0)
            {
                fullIndex = i;
                break;
            }
        }

        double result;
        if (fullIndex >= 0)
        {
            TerrainLayer full = layers[fullIndex];
            result = full.Map.HeightAt(eastMeters - full.OffsetEast, northMeters - full.OffsetNorth);
        }
        else
        {
            result = baseSource.HeightAt(eastMeters, northMeters);
        }

        for (int i = fullIndex + 1; i < layers.Count; i++)
        {
            result = BlendLayer(result, layers[i], eastMeters, northMeters);
        }

        return result;
    }

    private static int CompareCoarseFirst(TerrainLayer a, TerrainLayer b)
    {
        int extent = b.Map.HalfExtent.CompareTo(a.Map.HalfExtent);
        if (extent != 0)
        {
            return extent;
        }

        int spacing = b.Map.Spacing.CompareTo(a.Map.Spacing);
        if (spacing != 0)
        {
            return spacing;
        }

        return string.CompareOrdinal(a.Map.Meta.Id, b.Map.Meta.Id);
    }

    private static double LayerBlend(TerrainLayer layer, double eastMeters, double northMeters)
    {
        double localEast = eastMeters - layer.OffsetEast;
        double localNorth = northMeters - layer.OffsetNorth;
        double edgeEast = layer.Map.HalfExtent - Math.Abs(localEast);
        double edgeNorth = layer.Map.HalfExtent - Math.Abs(localNorth);
        if (edgeEast <= 0.0 || edgeNorth <= 0.0)
        {
            return 0.0;
        }

        double feather = Math.Min(2_000.0, layer.Map.HalfExtent * 0.1);
        return Math.Clamp(Math.Min(edgeEast, edgeNorth) / feather, 0.0, 1.0);
    }

    /// <summary>
    /// Feathered blend of one finer layer over the current height. Shared with the
    /// dynamic patch manager so resident patches match the static composite exactly.
    /// </summary>
    internal static double BlendLayer(
        double result, TerrainLayer layer, double eastMeters, double northMeters)
    {
        double blend = LayerBlend(layer, eastMeters, northMeters);
        if (blend <= 0.0)
        {
            return result;
        }

        double localEast = eastMeters - layer.OffsetEast;
        double localNorth = northMeters - layer.OffsetNorth;
        double layerHeight = layer.Map.HeightAt(localEast, localNorth);
        return blend >= 1.0 ? layerHeight : result * (1.0 - blend) + layerHeight * blend;
    }
}
