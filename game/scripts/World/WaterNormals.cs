using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Two small tiling normal maps for the water shaders (spec 0014 shading pass).
///
/// They are generated deterministically at first use instead of being shipped as
/// image files: no import step, no sRGB/compression surprises and no third-party
/// texture licence. Layer A is fine capillary ripple, layer B broader swell; each
/// is tileable value noise with its slope normalised to a target, so the shader
/// can mix the two without one drowning the other.
/// </summary>
internal static class WaterNormals
{
    private const int Size = 256;
    private static (Texture2D Fine, Texture2D Broad)? _maps;

    internal static (Texture2D Fine, Texture2D Broad) Get()
    {
        if (_maps is { } cached)
            return cached;
        var fine = Texture(Build(seed: 1944, basePeriod: 8, octaves: 5, targetSlope: 0.42f));
        var broad = Texture(Build(seed: 1945, basePeriod: 4, octaves: 4, targetSlope: 0.34f));
        _maps = (fine, broad);
        return _maps.Value;
    }

    private static Image Build(int seed, int basePeriod, int octaves, float targetSlope)
    {
        var height = new float[Size * Size];
        for (int octave = 0; octave < octaves; octave++)
        {
            int period = basePeriod << octave;
            float weight = 1.0f / (1 << octave);
            for (int y = 0; y < Size; y++)
            {
                float fy = (float)y / Size * period;
                for (int x = 0; x < Size; x++)
                {
                    float fx = (float)x / Size * period;
                    height[y * Size + x] +=
                        weight * TileableNoise(fx, fy, period, seed + octave * 17);
                }
            }
        }

        var derivX = new float[Size * Size];
        var derivY = new float[Size * Size];
        double sum = 0.0;
        for (int y = 0; y < Size; y++)
        {
            for (int x = 0; x < Size; x++)
            {
                float dx = height[y * Size + (x + 1) % Size]
                    - height[y * Size + (x - 1 + Size) % Size];
                float dy = height[((y + 1) % Size) * Size + x]
                    - height[((y - 1 + Size) % Size) * Size + x];
                int index = y * Size + x;
                derivX[index] = dx;
                derivY[index] = dy;
                sum += System.Math.Sqrt(dx * dx + dy * dy);
            }
        }
        double mean = sum / (Size * Size);
        float scale = (float)(targetSlope / System.Math.Max(mean, 1e-6));

        var image = Image.CreateEmpty(Size, Size, false, Image.Format.Rgba8);
        for (int y = 0; y < Size; y++)
        {
            for (int x = 0; x < Size; x++)
            {
                int index = y * Size + x;
                float modulation = 0.7f + 0.6f * TileableNoise(
                    (float)x / Size * 4.0f, (float)y / Size * 4.0f, 4, seed + 77);
                float nx = -derivX[index] * scale * modulation;
                float ny = -derivY[index] * scale * modulation;
                var normal = new Vector3(nx, ny, 1.0f).Normalized();
                image.SetPixel(x, y, new Color(
                    normal.X * 0.5f + 0.5f,
                    normal.Y * 0.5f + 0.5f,
                    normal.Z * 0.5f + 0.5f));
            }
        }

        image.GenerateMipmaps();
        return image;
    }

    private static Texture2D Texture(Image image) => ImageTexture.CreateFromImage(image);

    /// <summary>Value noise on a periodic integer lattice, so the result tiles.</summary>
    private static float TileableNoise(float x, float y, int period, int seed)
    {
        int x0 = Mathf.FloorToInt(x);
        int y0 = Mathf.FloorToInt(y);
        float fx = x - x0;
        float fy = y - y0;
        float ux = fx * fx * (3.0f - 2.0f * fx);
        float uy = fy * fy * (3.0f - 2.0f * fy);
        int ax = Wrap(x0, period);
        int bx = Wrap(x0 + 1, period);
        int ay = Wrap(y0, period);
        int by = Wrap(y0 + 1, period);
        float a = Hash(ax, ay, seed);
        float b = Hash(bx, ay, seed);
        float c = Hash(ax, by, seed);
        float d = Hash(bx, by, seed);
        return Mathf.Lerp(Mathf.Lerp(a, b, ux), Mathf.Lerp(c, d, ux), uy);
    }

    private static int Wrap(int value, int period)
    {
        int wrapped = value % period;
        return wrapped < 0 ? wrapped + period : wrapped;
    }

    private static float Hash(int x, int y, int seed)
    {
        unchecked
        {
            uint h = (uint)(x * 374761393 + y * 668265263 + seed * 981);
            h = (h ^ (h >> 13)) * 1274126177u;
            h ^= h >> 16;
            return (h & 0xFFFFFF) / 16777215.0f;
        }
    }
}
