using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Lightweight cumulus field built from soft billboard quads and a procedural noise
/// texture. Uses <c>cloud_billboard.gdshader</c> for Henyey-Greenstein forward scattering,
/// silver-lining rims, and azimuthal sky-coloured ambient so backlit clouds glow at dawn/dusk
/// while midday clouds match the baseline appearance.
/// </summary>
public sealed partial class Cloudscape : Node3D
{
    private const int TextureSize = 128;

    public void Build(
        int clouds = 180,
        Color? tint = null,
        SkyAtmosphereState? atmosphere = null,
        Vector3? sunDirection = null)
    {
        Texture2D texture = BuildTexture();
        SkyAtmosphereState state = atmosphere ?? SkyAtmosphereModel.Current;
        Color modulate = tint ?? SkyAtmosphereApplier.ToColor(state.CloudTint, 0.90f);
        Vector3 sunDir;
        if (sunDirection is { } explicitSun)
        {
            sunDir = explicitSun.Normalized();
        }
        else
        {
            (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
            sunDir = new Vector3(sx, sy, sz).Normalized();
        }

        ShaderMaterial material = BuildMaterial(texture, modulate, state, sunDir);
        float halfTex = TextureSize * 0.5f;
        var quad = new QuadMesh
        {
            Size = new Vector2(TextureSize, TextureSize),
            CustomAabb = new Aabb(
                new Vector3(-halfTex, -halfTex, -halfTex),
                new Vector3(TextureSize, TextureSize, TextureSize)),
        };
        var random = new RandomNumberGenerator { Seed = 19440606 };

        for (int i = 0; i < clouds; i++)
        {
            var center = new Vector3(
                random.RandfRange(-14_000.0f, 14_000.0f),
                random.RandfRange(1_400.0f, 3_000.0f),
                random.RandfRange(-14_000.0f, 14_000.0f));
            float size = random.RandfRange(600.0f, 1_700.0f);
            AddCloud(quad, material, center, size, random);
        }
    }

    private static ShaderMaterial BuildMaterial(
        Texture2D texture, Color modulate, SkyAtmosphereState state, Vector3 sunDir)
    {
        var material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/cloud_billboard.gdshader"),
        };
        material.SetShaderParameter("cloud_tex", texture);
        material.SetShaderParameter("cloud_tint", new Color(modulate.R, modulate.G, modulate.B, 1.0f));
        material.SetShaderParameter("cloud_alpha", modulate.A);
        material.SetShaderParameter("sun_direction", sunDir);
        material.SetShaderParameter("sun_color", SkyAtmosphereApplier.ToColor(state.DirectionalLightColor));
        material.SetShaderParameter("sun_disc_color", SkyAtmosphereApplier.ToColor(state.SunDiscColor));
        material.SetShaderParameter("sun_energy", state.DirectionalLightEnergy);
        material.SetShaderParameter("sky_top", SkyAtmosphereApplier.ToColor(state.SkyTopColor));
        material.SetShaderParameter("sky_horizon", SkyAtmosphereApplier.ToColor(state.SkyHorizonColor));
        material.SetShaderParameter("sky_solar_horizon", SkyAtmosphereApplier.ToColor(state.SkySolarHorizonColor));
        material.SetShaderParameter("sky_antisolar_horizon", SkyAtmosphereApplier.ToColor(state.SkyAntiSolarHorizonColor));
        material.SetShaderParameter("low_sun_weight", state.LowSunFactor * (1.0f - state.NightFactor));
        return material;
    }

    private void AddCloud(
        QuadMesh quad, ShaderMaterial material, Vector3 center, float size, RandomNumberGenerator random)
    {
        int puffs = random.RandiRange(2, 4);
        for (int i = 0; i < puffs; i++)
        {
            var puffMesh = new MeshInstance3D
            {
                Mesh = quad,
                MaterialOverride = material,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                Position = center + new Vector3(
                    random.RandfRange(-0.45f, 0.45f) * size,
                    random.RandfRange(-0.10f, 0.16f) * size,
                    random.RandfRange(-0.45f, 0.45f) * size),
            };

            float puff = size * random.RandfRange(0.65f, 1.0f);
            puffMesh.Scale = new Vector3(puff / TextureSize, puff * 0.62f / TextureSize, 1.0f);
            AddChild(puffMesh);
        }
    }

    private static Texture2D BuildTexture()
    {
        var noise = new FastNoiseLite
        {
            NoiseType = FastNoiseLite.NoiseTypeEnum.SimplexSmooth,
            Seed = 1944,
            Frequency = 0.018f,
            FractalType = FastNoiseLite.FractalTypeEnum.Fbm,
            FractalOctaves = 4,
        };

        Image image = Image.CreateEmpty(TextureSize, TextureSize, false, Image.Format.Rgba8);
        for (int y = 0; y < TextureSize; y++)
        {
            for (int x = 0; x < TextureSize; x++)
            {
                float n = noise.GetNoise2D(x, y) * 0.5f + 0.5f;
                float alpha = Mathf.SmoothStep(0.48f, 0.78f, n);

                float dx = (x + 0.5f) / TextureSize * 2.0f - 1.0f;
                float dy = (y + 0.5f) / TextureSize * 2.0f - 1.0f;
                float radial = Mathf.Clamp(1.0f - Mathf.Sqrt(dx * dx + dy * dy), 0.0f, 1.0f);
                alpha *= radial * radial;

                image.SetPixel(x, y, new Color(1.0f, 1.0f, 1.0f, alpha));
            }
        }

        image.GenerateMipmaps();
        return ImageTexture.CreateFromImage(image);
    }
}
