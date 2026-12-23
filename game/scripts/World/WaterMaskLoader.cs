using System;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Loads the shared sea/water correction mask (spec 0010) and turns it into a
/// GPU mask for the terrain shader and sea plane.
///
/// The texture stores two classes in RGB so nearest filtering cannot blend a
/// land cell into a water cell: R = land, G = 1944 water override, B = unused.
/// Unknown cells are black and keep the shader's landcover/height behaviour.
/// </summary>
public static class WaterMaskLoader
{
    public static WaterMask? Load(string? path)
    {
        if (string.IsNullOrEmpty(path))
        {
            return null;
        }

        string text = FileAccess.GetFileAsString(path);
        if (string.IsNullOrEmpty(text))
        {
            GD.PushWarning($"Water mask missing or unreadable: {path}");
            return null;
        }

        try
        {
            return WaterMask.FromJson(text);
        }
        catch (Exception error)
        {
            GD.PushError($"Water mask decode failed ({path}): {error.Message}");
            return null;
        }
    }

    /// <summary>
    /// RGB terrain mask texture without mipmaps so coastal cells never smear across
    /// 250–1,000 m at oblique grazing angles.
    /// </summary>
    public static ImageTexture? CreateTexture(WaterMask mask)
    {
        int w = mask.Width;
        int h = mask.Height;
        var data = new byte[w * h * 3];
        Parallel.For(0, h, row =>
        {
            ReadOnlySpan<byte> cells = mask.CellsSpan;
            int rowBase = row * w;
            int outIdx = rowBase * 3;
            for (int col = 0; col < w; col++)
            {
                byte cell = cells[rowBase + col];
                if (cell == (byte)WaterClass.Land)
                {
                    data[outIdx] = 255;
                }
                else if (cell == (byte)WaterClass.Water)
                {
                    data[outIdx + 1] = 255;
                }

                outIdx += 3;
            }
        });

        Image image = Image.CreateFromData(
            w, h, false, Image.Format.Rgb8, data);
        return ImageTexture.CreateFromImage(image);
    }

    /// <summary>
    /// Resolves an uncarved, non-paging DEM sampler for polder-basin classification
    /// (ADR-0044): skips <see cref="CarvedTerrain"/> / <see cref="WaterwayData"/>
    /// (avoiding 64-tile LRU thrash across the 645 km mask) and 30 m detail insets.
    /// </summary>
    private static Func<double, double, double>? ResolveUncarvedDemSampler(ITerrainSource? terrain)
    {
        while (terrain is not null)
        {
            if (terrain is CarvedTerrain carved)
            {
                terrain = carved.UncarvedBase;
                continue;
            }

            if (terrain is MountainPatchManager patchManager)
            {
                terrain = patchManager.BaseSource;
                continue;
            }

            break;
        }

        if (terrain is null)
        {
            return null;
        }

        if (terrain is GeodeticTerrain geo)
        {
            // Mid density (~250-370 m, 300x300 per 1 deg tile, cache capacity 64 >= ~36 mask tiles)
            // matches flat Europe's 250 m DEM accuracy while skipping Fine pages and 30 m insets.
            return (east, north) => geo.HeightAt(east, north, GeodeticTerrain.Mid, includeInset30: false);
        }

        ITerrainSource source = terrain;
        return source.HeightAt;
    }

    /// <summary>
    /// Mip-free smoothed sea-plane discard texture (ADR-0026 / Spec 0048 / ADR-0044):
    /// R carries 1-cell-eroded, 3x3-smoothed interior low-lying polder basins (&lt; 2 m MSL)
    /// so the sea plane never discards coastal harbours in blocky 125–500 m squares;
    /// G carries exact 1944 water overrides (e.g. Flevoland / Markerwaard).
    /// </summary>
    public static ImageTexture? CreateSeaDiscardTexture(WaterMask mask, ITerrainSource? terrain = null)
    {
        int w = mask.Width;
        int h = mask.Height;
        var interiorLowLand = new byte[w * h];
        double cellSize = mask.CellSize;
        Func<double, double, double>? heightAt = ResolveUncarvedDemSampler(terrain);
        const byte land = (byte)WaterClass.Land;

        Parallel.For(1, h - 1, row =>
        {
            ReadOnlySpan<byte> cells = mask.CellsSpan;
            double north = mask.North - (row + 0.5) * cellSize;
            int rowBase = row * w;
            for (int col = 1; col < w - 1; col++)
            {
                int idx = rowBase + col;
                if (cells[idx] != land
                    || cells[idx - 1] != land
                    || cells[idx + 1] != land
                    || cells[idx - w] != land
                    || cells[idx + w] != land
                    || cells[idx - w - 1] != land
                    || cells[idx - w + 1] != land
                    || cells[idx + w - 1] != land
                    || cells[idx + w + 1] != land)
                {
                    continue;
                }

                if (heightAt is not null)
                {
                    double east = mask.West + (col + 0.5) * cellSize;
                    if (heightAt(east, north) >= 2.0)
                    {
                        continue;
                    }
                }

                interiorLowLand[idx] = 255;
            }
        });

        var data = new byte[w * h * 3];
        Parallel.For(0, h, row =>
        {
            ReadOnlySpan<byte> cells = mask.CellsSpan;
            int r0 = Math.Max(0, row - 1);
            int r1 = Math.Min(h - 1, row + 1);
            int rowBase = row * w;
            for (int col = 0; col < w; col++)
            {
                int c0 = Math.Max(0, col - 1);
                int c1 = Math.Min(w - 1, col + 1);
                int idx = rowBase + col;
                int sum = 0;
                int count = 0;
                for (int rr = r0; rr <= r1; rr++)
                {
                    int rb = rr * w;
                    for (int cc = c0; cc <= c1; cc++)
                    {
                        sum += interiorLowLand[rb + cc];
                        count++;
                    }
                }

                data[idx * 3] = (byte)((sum + count / 2) / count);
                if (cells[idx] == (byte)WaterClass.Water)
                {
                    data[idx * 3 + 1] = 255;
                }
            }
        });

        Image image = Image.CreateFromData(w, h, false, Image.Format.Rgb8, data);
        return ImageTexture.CreateFromImage(image);
    }

    /// <summary>Render-space rect for the mask texture (x, z, width, height).</summary>
    public static Vector4 Rect(WaterMask mask, RenderOrigin? origin)
    {
        float ox = (float)(origin?.East ?? 0.0);
        float oz = (float)(origin?.North ?? 0.0);
        return new Vector4(
            (float)mask.West - ox,
            (float)(-mask.North) + oz,
            (float)(mask.East - mask.West),
            (float)(mask.North - mask.South));
    }
}
