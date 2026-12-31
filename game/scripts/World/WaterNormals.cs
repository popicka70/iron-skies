using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Two seamless 512x512 directional spectral normal maps for the water shaders.
///
/// Generated deterministically at first use via <see cref="WaterNormalSpectrumModel"/>
/// (2D IFFT of band-limited Phillips-like wave spectra): no import step, no compression
/// artefacts, no third-party texture licence, and zero axis-aligned lattice repetition.
/// Layer A carries fine wind-chop and capillary ripples; layer B carries broader rolling
/// swells with stronger directional coherence.
/// </summary>
internal static class WaterNormals
{
    private static (Texture2D Fine, Texture2D Broad)? _maps;

    internal static (Texture2D Fine, Texture2D Broad) Get()
    {
        if (_maps is { } cached)
            return cached;
        var fine = CreateTexture(WaterNormalSpectrumModel.FineChop);
        var broad = CreateTexture(WaterNormalSpectrumModel.BroadSwell);
        _maps = (fine, broad);
        return _maps.Value;
    }

    private static Texture2D CreateTexture(in WaterNormalSpectrumModel.SpectrumSpec spec)
    {
        byte[] rgba = WaterNormalSpectrumModel.BuildNormalRgba(in spec);
        var image = Image.CreateFromData(spec.Size, spec.Size, false, Image.Format.Rgba8, rgba);
        image.GenerateMipmaps();
        return ImageTexture.CreateFromImage(image);
    }
}
