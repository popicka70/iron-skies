using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class TiledDetailTerrain
{
    private readonly List<int> _retainedPreload = new(MaxPreloadTiles * 2);

    private bool ShouldKeepPreload(HeightTileEntry entry) =>
        DetailPreloadPolicy.ShouldKeepPreloadTile(
            entry.X,
            entry.Y,
            _focusTileX,
            _focusTileY,
            _focusEast,
            _focusNorth,
            _catalog.HalfExtent,
            _strideMeters);

    private void UnloadOutsideDesiredCore()
    {
        _unload.Clear();
        _retainedPreload.Clear();

        foreach ((int key, Tile tile) in _tiles)
        {
            if (_desiredSet.Contains(key))
            {
                continue;
            }

            if (_preload.Contains(key))
            {
                tile.LastUsed = _clock;
                _retainedPreload.Add(key);
                continue;
            }

            if (ShouldKeepPreload(tile.Entry))
            {
                _retainedPreload.Add(key);
                continue;
            }

            _unload.Add(key);
        }

        while (_retainedPreload.Count > MaxPreloadTiles)
        {
            int victimIndex = -1;
            long oldest = long.MaxValue;
            bool victimIsPreload = true;
            for (int i = 0; i < _retainedPreload.Count; i++)
            {
                int key = _retainedPreload[i];
                bool isActivePreload = _preload.Contains(key);
                long lastUsed = _tiles[key].LastUsed;
                // Evict inactive hysteresis tiles before currently preloaded direction tiles.
                if (victimIndex < 0
                    || (victimIsPreload && !isActivePreload)
                    || (victimIsPreload == isActivePreload && lastUsed < oldest))
                {
                    victimIndex = i;
                    oldest = lastUsed;
                    victimIsPreload = isActivePreload;
                }
            }

            if (victimIndex < 0)
            {
                break;
            }

            _unload.Add(_retainedPreload[victimIndex]);
            _retainedPreload.RemoveAt(victimIndex);
        }

        if (_unload.Count > 0)
        {
            _fullLock.EnterWriteLock();
            try
            {
                foreach (int key in _unload)
                {
                    if (_tiles.Remove(key, out Tile? tile))
                    {
                        _changes.Add(new DetailTileChange(
                            tile.Entry.X, tile.Entry.Y, false));
                        ReturnSamples(tile.Samples);
                    }
                }
            }
            finally
            {
                _fullLock.ExitWriteLock();
            }
        }
    }

    public double UpperBoundHeightAt(double eastMeters, double northMeters)
    {
        double baseUpper = _base is IGroundSurfaceBounds bounds
            ? bounds.UpperBoundHeightAt(eastMeters, northMeters)
            : double.PositiveInfinity;
        if (!double.IsFinite(baseUpper) || HasFinerBaseCover(eastMeters, northMeters))
        {
            return baseUpper;
        }

        int tileX = TileIndexEast(eastMeters);
        int tileY = TileIndexNorth(northMeters);
        if (_catalogByKey.TryGetValue(Key(tileX, tileY), out HeightTileEntry? entry))
        {
            double tileMax = entry.MaxHeight;
            return tileMax > baseUpper ? tileMax : baseUpper;
        }

        return baseUpper;
    }
}
