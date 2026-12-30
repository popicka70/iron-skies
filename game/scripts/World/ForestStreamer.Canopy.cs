using System;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

// Builds one forest canopy page on a worker thread.
public sealed partial class ForestStreamer
{
    // Keeps the closure out of StepCanopy, which would allocate one for every tile it looks at per frame.
    private Task<Image?> StartCanopyWorker(ForestTile tile, ForestCanopyScratch scratch, Image uploadImg) =>
        Task.Run(() => BuildCanopyPage(tile, scratch, uploadImg));

    private Image? BuildCanopyPage(
        ForestTile tile,
        ForestCanopyScratch scratch,
        Image uploadImg)
    {
        byte[] data = ForestTileCodec.RasterizeCanopy(tile, scratch);
        ApplyAlpineCanopyMask(tile, data);
        uploadImg.SetData(CanopyPixels, CanopyPixels, false, Image.Format.Rg8, data);
        Error error = uploadImg.GenerateMipmaps();
        if (error != Error.Ok)
        {
            GD.PushWarning($"Forests: cannot mipmap canopy tile {tile.X},{tile.Y}: {error}");
            return null;
        }
        return uploadImg;
    }
}
