// Draws the ground plan of one structure cell (spec 0077).
//   dotnet run -c Release --project tools/ground_plan_preview -- <cell.bin> <out.ppm> [size] [x y width]
using System.Diagnostics;
using IronSkies.FlightModel.World;

if (args.Length < 2)
{
    Console.Error.WriteLine("Usage: <cell.bin> <out.ppm> [size 512|1024|2048] [x y width in pixels]");
    return 1;
}

StructureCell.Data data = StructureCell.Decode(File.ReadAllBytes(args[0]));
int size = args.Length > 2 ? int.Parse(args[2]) : 2048;
var composer = new GroundPlanComposer(size);
var colour = new byte[composer.ColourByteLength];
var cover = new byte[GroundPlanComposer.CoverByteLength];
bool any = false;
for (int i = 0; i < 4; i++)
{
    long start = Stopwatch.GetTimestamp();
    any = composer.Compose(data, 2000.0, colour, cover);
    Console.WriteLine($"{Stopwatch.GetElapsedTime(start).TotalMilliseconds:F0} ms");
}

Console.WriteLine($"cell {data.X},{data.Y}: {data.Records.Length} rectangles, {data.Meshes.Length} outlines, "
    + $"{data.Lines.Length} lines, plan {(any ? "drawn" : "empty")}");
int x0 = args.Length > 5 ? int.Parse(args[3]) : 0, y0 = args.Length > 5 ? int.Parse(args[4]) : 0;
int width = args.Length > 5 ? int.Parse(args[5]) : size;
var picture = new byte[width * width * 3];
for (int y = 0; y < width; y++)
{
    for (int x = 0; x < width; x++)
    {
        // Out of the compressed picture, so that its faults are visible too. North is up.
        int px = x0 + x, py = y0 + width - 1 - y;
        int at = (py / 4 * (size / 4) + px / 4) * 8;
        int high = colour[at] | colour[at + 1] << 8, low = colour[at + 2] | colour[at + 3] << 8;
        int index = colour[at + 4 + (py & 3)] >> ((px & 3) * 2) & 3;
        int w = index switch { 0 => 3, 1 => 0, 2 => 2, _ => 1 };
        int c = cover[(py * 512 / size) * 512 + px * 512 / size];
        int o = (y * width + x) * 3;
        for (int k = 0; k < 3; k++)
        {
            int Channel(int v) => k switch { 0 => (v >> 11) * 255 / 31, 1 => (v >> 5 & 63) * 255 / 63, _ => (v & 31) * 255 / 31 };
            int value = (Channel(high) * w + Channel(low) * (3 - w)) / 3;
            picture[o + k] = (byte)((value * c + (k == 1 ? 110 : 90) * (255 - c)) / 255);
        }
    }
}

using FileStream file = File.Create(args[1]);
file.Write(System.Text.Encoding.ASCII.GetBytes($"P6 {width} {width} 255\n"));
file.Write(picture);
return 0;
