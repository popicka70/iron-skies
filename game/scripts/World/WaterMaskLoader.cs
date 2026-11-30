using System;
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

    /// <summary>RGB mask texture; row 0 is the north edge, like the JSON grid.</summary>
    public static ImageTexture? CreateTexture(WaterMask mask)
    {
        var data = new byte[mask.Width * mask.Height * 3];
        int index = 0;
        foreach (byte cell in mask.Cells)
        {
            switch ((WaterClass)cell)
            {
                case WaterClass.Land:
                    data[index] = 255;
                    break;
                case WaterClass.Water:
                    data[index + 1] = 255;
                    break;
            }

            index += 3;
        }

        Image image = Image.CreateFromData(
            mask.Width, mask.Height, false, Image.Format.Rgb8, data);
        image.GenerateMipmaps();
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
