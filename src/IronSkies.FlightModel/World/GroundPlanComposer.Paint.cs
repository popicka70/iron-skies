using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>Colours of the ground plan and their compression.</summary>
public sealed partial class GroundPlanComposer
{
    // Colours in sRGB as seen from the air on a clear summer day (spec 0077 / spec 0148).
    private static readonly uint Asphalt = Rgb(84, 86, 90), Cobble = Rgb(118, 117, 114),
        Kerb = Rgb(150, 146, 138), Slabs = Rgb(136, 132, 124),
        Ballast = Rgb(96, 89, 82), Shade = Rgb(66, 62, 58), Lawn = Rgb(98, 112, 62), DryLawn = Rgb(128, 126, 82),
        Rough = Rgb(108, 114, 72), Leaf = Rgb(62, 78, 42), Shrub = Rgb(74, 92, 50), Soil = Rgb(116, 96, 74),
        Path = Rgb(146, 138, 126), Yard = Rgb(122, 115, 106), Brick = Rgb(122, 92, 78), Wood = Rgb(98, 86, 72),
        ShedRoof = Rgb(84, 80, 76), Cinders = Rgb(90, 86, 81), Concrete = Rgb(134, 129, 120), Earth = Rgb(132, 116, 92),
        Gravel = Rgb(150, 138, 116), Stone = Rgb(142, 140, 132);

    private static readonly byte[] s_noise = MakeNoise();
    private static readonly ushort[] s_linear = MakeLinear();
    private static readonly byte[] s_srgb = MakeSrgb();

    private static uint Rgb(int r, int g, int b) => (uint)(r | g << 8 | b << 16);

    private static uint Mix(uint a, uint b, int w)
    {
        int v = 256 - w;
        uint rb = (((a & 0xFF00FF) * (uint)v + (b & 0xFF00FF) * (uint)w) >> 8) & 0xFF00FF;
        uint g = (((a & 0xFF00) * (uint)v + (b & 0xFF00) * (uint)w) >> 8) & 0xFF00;
        return rb | g;
    }

    private static uint Scale(uint c, int w)
    {
        uint r = System.Math.Min(255u, ((c & 255) * (uint)w) >> 8);
        uint g = System.Math.Min(255u, ((c >> 8 & 255) * (uint)w) >> 8);
        uint b = System.Math.Min(255u, ((c >> 16 & 255) * (uint)w) >> 8);
        return r | g << 8 | b << 16;
    }

    /// <summary>One of 256 lots of a plot for one question.</summary>
    private static int Lot(uint seed, int question) => (int)(Hash(seed, (uint)question * 7919u) >> 9 & 255);

    private void Paint()
    {
        int n = _size;
        double scale = _metres;
        // Patches of about 60 m and grain of one pixel, both from one tile that repeats after 256 pixels.
        int coarse = n == 2048 ? 2 : n == 1024 ? 1 : 0;
        for (int y = 0; y < n; y++)
        {
            int row = y * n;
            int ny = _seedY + y;
            for (int x = 0; x < n; x++)
            {
                int at = row + x;
                int nx = _seedX + x;
                int patch = s_noise[(ny >> coarse & 255) << 8 | (nx >> coarse & 255)];
                int grain = (int)(Hash((uint)nx, (uint)ny) >> 11 & 31) - 16;
                ushort id = _nearest[at];
                byte road = _road[at];
                uint colour = Rough;
                int cover = 0;
                if (id != None)
                {
                    ref readonly Plot p = ref _plots[id];
                    double d = _distance[at] * scale;
                    if (d <= 0.0)
                    {
                        (colour, cover) = (Shade, 255);
                    }
                    else
                    {
                        double dx = x + 0.5 - p.X, dy = y + 0.5 - p.Y;
                        double a = dx * p.Cos + dy * p.Sin, b = dy * p.Cos - dx * p.Sin;
                        (double u, double v, double hu, double hv) = p.FrontOnLength
                            ? (b, a, p.HalfW, p.HalfL) : (a, b, p.HalfL, p.HalfW);
                        if (p.Front < 0)
                        {
                            (u, v) = (-u, -v);
                        }

                        (u, v, hu, hv) = (u * scale, v * scale, hu * scale, hv * scale);
                        bool line = (x + 1 < n && _nearest[at + 1] is var e && e != id && e != None)
                            || (y + 1 < n && _nearest[at + n] is var s && s != id && s != None);
                        (colour, cover) = p.Use switch
                        {
                            Use.Terrace or Use.House => Garden(p, u, v, hu, hv, d, patch, line, road),
                            Use.Flats => Court(p, u, v, hv, d, patch, line),
                            Use.Works => WorksYard(p, d, patch, u),
                            Use.Farm => FarmYard(p, u, v, hu, hv, d, patch),
                            _ => ChurchYard(p, u, v, d, patch),
                        };
                    }

                    // Pavements belong to towns; in the country the grass goes up to the road.
                    if (road >= RoadPavement && p.Use != Use.Farm && d < 30.0)
                    {
                        colour = road switch
                        {
                            RoadAsphalt => Asphalt,
                            RoadPaved => Cobble,
                            RoadGravel => Gravel,
                            RoadDirt => Earth,
                            RoadKerb => Kerb,
                            _ => Slabs,
                        };
                        cover = 255;
                    }
                }

                if (road == RoadBallast)
                {
                    (colour, cover) = (Ballast, 255);
                }

                _colour[at] = Scale(colour, 236 + (patch * 40 >> 8) + grain * 3 / 4);
                _cover[at] = (byte)cover;
            }
        }
    }

    private static (uint, int) Garden(in Plot p, double u, double v, double hu, double hv, double d, int patch, bool line, byte road)
    {
        bool terrace = p.Use == Use.Terrace;
        uint seed = p.Seed;
        double depth = terrace ? 17.0 + Lot(seed, 1) * 0.06 : 24.0 + Lot(seed, 1) * 0.07;
        if (d > depth)
        {
            return Common(d, patch);
        }

        uint colour;
        double au = System.Math.Abs(u);
        if (v > hv - 0.3)
        {
            // Front garden, closed by a low wall or a hedge towards the pavement.
            int kind = Lot(seed, 2);
            colour = kind < 96 ? Yard : kind < 200 ? Lawn : Shrub;
            if (System.Math.Abs(u - (Lot(seed, 3) - 128) * hu * 0.005) < 0.7)
            {
                colour = Path;
            }
            else if (road == RoadFront)
            {
                colour = Lot(seed, 4) < 120 ? Leaf : Brick;
            }

            return (line ? Mix(colour, Leaf, 150) : colour, 255);
        }

        if (v > -hv)
        {
            return (line ? Wood : Path, 255); // passage beside the house
        }

        double b = -v - hv;
        int type = Lot(seed, 5);
        double side = Lot(seed, 6) < 128 ? 1.0 : -1.0;
        uint grass = Mix(Lawn, DryLawn, Lot(seed, 7));
        if (b < 2.0 + Lot(seed, 8) * 0.012)
        {
            colour = Lot(seed, 9) < 150 ? Yard : Brick;
        }
        else if (System.Math.Abs(u - side * (hu - 1.1)) < 0.55)
        {
            colour = Path;
        }
        else if (type < 84)
        {
            colour = grass;
        }
        else if (type < 190)
        {
            // Dig for Victory: beds across the garden, grass near the house.
            int bed = (int)(b * 0.42);
            int lot = Lot(seed, 32 + bed);
            colour = b < 6.0 ? grass : lot < 90 ? Soil : lot < 180 ? Shrub : Mix(Soil, Lawn, 150);
        }
        else if (type < 232)
        {
            colour = au > hu - 2.2 ? Shrub : grass; // flower beds along the fence
        }
        else
        {
            colour = Mix(Rough, Leaf, patch);
        }

        // Shed or shelter, and one or two fruit trees.
        double shedAt = 5.0 + Lot(seed, 10) * 0.05;
        if (Lot(seed, 11) < 150 && System.Math.Abs(b - shedAt) < 1.3 && System.Math.Abs(u + side * (hu - 1.5)) < 1.2)
        {
            colour = ShedRoof;
        }

        for (int t = 0; t < 2; t++)
        {
            if (Lot(seed, 12 + t) < 110)
            {
                double tu = u - (Lot(seed, 14 + t) - 128) * hu * 0.0062, tb = b - (6.0 + Lot(seed, 16 + t) * 0.055);
                double r = 1.2 + Lot(seed, 18 + t) * 0.006;
                double q = tu * tu + tb * tb;
                if (q < r * r)
                {
                    colour = Mix(Leaf, Shrub, q < r * r * 0.3 ? 190 : 20);
                }
            }
        }

        if (line)
        {
            int kind = Lot(seed, 20);
            colour = Mix(colour, kind < 110 ? Wood : kind < 210 ? Leaf : Brick, 200);
        }

        return (colour, 255);
    }

    /// <summary>Open ground inside a town: rough grass with worn places. It ends where the buildings do.</summary>
    private static (uint, int) Common(double d, int patch)
    {
        uint colour = patch > 176 ? Mix(Rough, Earth, (patch - 176) * 3) : Mix(Rough, Lawn, 176 - patch);
        return (colour, (int)(255.0 * System.Math.Clamp((Reach - 1.0 - d) / 12.0, 0.0, 1.0)));
    }

    private static (uint, int) Court(in Plot p, double u, double v, double hv, double d, int patch, bool line)
    {
        double depth = 15.0 + Lot(p.Seed, 1) * 0.04;
        if (d > depth)
        {
            return Common(d, patch);
        }

        const int cover = 255;
        uint colour;
        if (v > hv)
        {
            colour = Slabs;
        }
        else
        {
            int kind = Lot(p.Seed, 2);
            colour = kind < 150 ? Yard : kind < 210 ? Cinders : Mix(Rough, Lawn, 128);
            if (kind < 150 && d > 6.0 && patch > 150)
            {
                colour = Rough;
            }

            colour = Mix(colour, Concrete, patch >> 2);
        }

        return (line ? Mix(colour, Brick, 170) : colour, cover);
    }

    private static (uint, int) WorksYard(in Plot p, double d, int patch, double u)
    {
        double depth = 20.0 + Lot(p.Seed, 1) * 0.05;
        if (d > depth)
        {
            return Common(d, patch);
        }

        const int cover = 255;
        uint colour = Lot(p.Seed, 2) < 130 ? Cinders : Concrete;
        colour = Mix(colour, Lot(p.Seed, 3) < 128 ? Yard : Earth, patch);
        // Worn way along the building, and waste ground further out.
        if (d is > 4.0 and < 8.0)
        {
            colour = Mix(colour, Gravel, 110);
        }
        else if (d > 12.0 && patch > 170)
        {
            colour = Rough;
        }

        return (colour, cover);
    }

    private static (uint, int) FarmYard(in Plot p, double u, double v, double hu, double hv, double d, int patch)
    {
        // An uneven edge, so that the yard runs out into the grass.
        double edge = d + (patch - 128) * 0.055;
        uint seed = p.Seed;
        if (Lot(seed, 1) < 90 && v < -hv && System.Math.Abs(u) < hu + 5.0 && d < 22.0)
        {
            double b = -v - hv;
            uint bed = Lot(seed, 32 + (int)(b * 0.4)) < 120 ? Soil : Shrub;
            return (b < 4.0 ? Yard : Lot(seed, 2) < 128 ? bed : Rough, d < 17.0 ? 255 : (int)(255.0 * (22.0 - d) / 5.0));
        }

        uint ground = Mix(Lot(seed, 3) < 128 ? Earth : Gravel, Yard, patch >> 1);
        uint colour = edge < 6.0 ? ground : Mix(ground, Rough, System.Math.Min(256, (int)((edge - 6.0) * 40.0)));
        int cover = edge < 14.0 ? 255 : (int)(255.0 * System.Math.Max(0.0, 1.0 - (edge - 14.0) / 10.0));
        return (colour, cover);
    }

    private static (uint, int) ChurchYard(in Plot p, double u, double v, double d, int patch)
    {
        int cover = d > 22.0 ? (int)(255.0 * System.Math.Max(0.0, 1.0 - (d - 22.0) / 4.0)) : 255;
        uint colour = Mix(Lawn, Rough, patch);
        if (System.Math.Abs(u) < 1.0 || d < 1.6)
        {
            colour = Gravel;
        }
        else if (d is > 5.0 and < 20.0 && ((int)(System.Math.Abs(v) * 0.4) & 1) == 0
            && (Hash((uint)(int)(u * 0.7 + 512.0), p.Seed + (uint)(int)(v * 0.4 + 512.0)) & 7) < 3)
        {
            colour = Mix(colour, Stone, 150); // graves
        }
        else if (d is > 21.0 and < 22.2)
        {
            colour = Stone;
        }

        return (colour, cover);
    }

    // --- tables --------------------------------------------------------------------------------------

    /// <summary>Smooth noise on a tile of 256² that repeats without a seam.</summary>
    private static byte[] MakeNoise()
    {
        const int n = 256;
        var sum = new double[n * n];
        double weight = 1.0;
        for (int cells = 8; cells <= 64; cells *= 2, weight *= 0.62)
        {
            int span = n / cells;
            for (int y = 0; y < n; y++)
            {
                for (int x = 0; x < n; x++)
                {
                    int cx = x / span, cy = y / span;
                    double fx = (x % span) / (double)span, fy = (y % span) / (double)span;
                    fx = fx * fx * (3.0 - 2.0 * fx);
                    fy = fy * fy * (3.0 - 2.0 * fy);
                    double At(int i, int j) => (Hash((uint)((cx + i) % cells + cells * 1000), (uint)((cy + j) % cells)) & 1023) / 1023.0;
                    double low = At(0, 0) + (At(1, 0) - At(0, 0)) * fx, high = At(0, 1) + (At(1, 1) - At(0, 1)) * fx;
                    sum[y * n + x] += (low + (high - low) * fy) * weight;
                }
            }
        }

        double min = double.MaxValue, max = double.MinValue;
        foreach (double s in sum)
        {
            (min, max) = (System.Math.Min(min, s), System.Math.Max(max, s));
        }

        var bytes = new byte[n * n];
        for (int i = 0; i < bytes.Length; i++)
        {
            bytes[i] = (byte)((sum[i] - min) / (max - min) * 255.0);
        }

        return bytes;
    }

    private static ushort[] MakeLinear()
    {
        var table = new ushort[256];
        for (int i = 0; i < 256; i++)
        {
            double s = i / 255.0;
            table[i] = (ushort)(4095.0 * (s <= 0.04045 ? s / 12.92 : DeterministicMath.Pow((s + 0.055) / 1.055, 2.4)) + 0.5);
        }

        return table;
    }

    private static byte[] MakeSrgb()
    {
        var table = new byte[4096];
        for (int i = 0; i < 4096; i++)
        {
            double v = i / 4095.0;
            double s = v <= 0.0031308 ? v * 12.92 : 1.055 * DeterministicMath.Pow(v, 1.0 / 2.4) - 0.055;
            table[i] = (byte)(System.Math.Clamp(s, 0.0, 1.0) * 255.0 + 0.5);
        }

        return table;
    }

    // --- compression ---------------------------------------------------------------------------------

    /// <summary>BC1 with all mips. <paramref name="pixels"/> is overwritten by the smaller pictures.</summary>
    private static void CompressBc1(uint[] pixels, int size, byte[] target)
    {
        int offset = 0;
        for (int dim = size; ; dim >>= 1)
        {
            int blocks = System.Math.Max(1, dim / 4);
            for (int by = 0; by < blocks; by++)
            {
                for (int bx = 0; bx < blocks; bx++)
                {
                    CompressBlock(pixels, dim, bx * 4, by * 4, target.AsSpan(offset, 8));
                    offset += 8;
                }
            }

            if (dim <= 1)
            {
                return;
            }

            Halve(pixels, dim);
        }
    }

    private static void Halve(uint[] pixels, int dim)
    {
        int half = dim >> 1;
        for (int y = 0; y < half; y++)
        {
            int r0 = y * 2 * dim, r1 = r0 + dim, to = y * half;
            for (int x = 0; x < half; x++)
            {
                uint a = pixels[r0 + x * 2], b = pixels[r0 + x * 2 + 1], c = pixels[r1 + x * 2], d = pixels[r1 + x * 2 + 1];
                uint colour = 0;
                for (int shift = 0; shift < 24; shift += 8)
                {
                    int sum = s_linear[a >> shift & 255] + s_linear[b >> shift & 255]
                        + s_linear[c >> shift & 255] + s_linear[d >> shift & 255];
                    colour |= (uint)s_srgb[sum >> 2] << shift;
                }

                pixels[to + x] = colour;
            }
        }
    }

    /// <summary>End colours from the corners of the box around the colours, moved in by a sixteenth.</summary>
    private static void CompressBlock(uint[] pixels, int dim, int x0, int y0, Span<byte> target)
    {
        Span<uint> texels = stackalloc uint[16];
        int loR = 255, loG = 255, loB = 255, hiR = 0, hiG = 0, hiB = 0;
        for (int y = 0; y < 4; y++)
        {
            int row = System.Math.Min(y0 + y, dim - 1) * dim;
            for (int x = 0; x < 4; x++)
            {
                uint c = pixels[row + System.Math.Min(x0 + x, dim - 1)];
                texels[y * 4 + x] = c;
                int r = (int)(c & 255), g = (int)(c >> 8 & 255), b = (int)(c >> 16 & 255);
                (loR, hiR) = (System.Math.Min(loR, r), System.Math.Max(hiR, r));
                (loG, hiG) = (System.Math.Min(loG, g), System.Math.Max(hiG, g));
                (loB, hiB) = (System.Math.Min(loB, b), System.Math.Max(hiB, b));
            }
        }

        int inR = (hiR - loR) >> 4, inG = (hiG - loG) >> 4, inB = (hiB - loB) >> 4;
        (loR, loG, loB, hiR, hiG, hiB) = (loR + inR, loG + inG, loB + inB, hiR - inR, hiG - inG, hiB - inB);
        int high = To565(hiR, hiG, hiB), low = To565(loR, loG, loB);
        uint indices = 0;
        if (high != low)
        {
            // Red and green always rise together well enough here: all ground colours are earth tones.
            if (high < low)
            {
                (high, low) = (low, high);
                (loR, loG, loB, hiR, hiG, hiB) = (hiR, hiG, hiB, loR, loG, loB);
            }

            int dR = hiR - loR, dG = hiG - loG, dB = hiB - loB;
            int length = System.Math.Max(1, dR * dR + dG * dG + dB * dB);
            for (int i = 0; i < 16; i++)
            {
                uint c = texels[i];
                int t = ((int)(c & 255) - loR) * dR + ((int)(c >> 8 & 255) - loG) * dG + ((int)(c >> 16 & 255) - loB) * dB;
                int step = System.Math.Clamp((t * 6 / length + 1) >> 1, 0, 3); // 0 low .. 3 high
                uint index = step switch { 3 => 0u, 2 => 2u, 1 => 3u, _ => 1u };
                indices |= index << (i * 2);
            }
        }

        target[0] = (byte)high;
        target[1] = (byte)(high >> 8);
        target[2] = (byte)low;
        target[3] = (byte)(low >> 8);
        target[4] = (byte)indices;
        target[5] = (byte)(indices >> 8);
        target[6] = (byte)(indices >> 16);
        target[7] = (byte)(indices >> 24);
    }

    private static int To565(int r, int g, int b) => (r * 31 + 127) / 255 << 11 | (g * 63 + 127) / 255 << 5 | (b * 31 + 127) / 255;
}
