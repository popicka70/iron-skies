using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

/// <summary>
/// Lightweight cumulus field built from soft billboard quads and a procedural noise
/// texture. Uses <c>cloud_billboard.gdshader</c> for Henyey-Greenstein forward scattering,
/// silver-lining rims, and azimuthal sky-coloured ambient so backlit clouds glow at dawn/dusk
/// while midday clouds match the baseline appearance.
///
/// <para>In <c>--globe</c> mode, clouds are streamed across world-locked extended-grid tiles
/// in two tiers (near cumulus and broad horizon-deck clouds), anchored onto the WGS84 +
/// EGM2008 constant-MSL sky shell and projected into <see cref="GlobeRender"/>'s current
/// camera-cell tangent frame so continental offsets, curved-horizon dip at 100–200 km,
/// and 4 km origin rebases remain drift-free and free of square cutoffs.</para>
/// </summary>
public sealed partial class Cloudscape : Node3D
{
    private const int TextureSize = 128;

    private const double NearTileSizeMeters = 16_000.0;
    private const double FarTileSizeMeters = 32_000.0;
    private const double NearLoadRadiusMeters = 52_000.0;
    private const double NearFadeOutBeginMeters = 34_000.0;
    private const double NearFadeOutEndMeters = 48_000.0;
    private const double FarFadeInBeginMeters = 26_000.0;
    private const double FarFadeInEndMeters = 44_000.0;
    private const double MaxCloudRadiusMeters = 195_000.0;
    private const double MaxFadeEndMeters = 185_000.0;

    private readonly record struct TileKey(long Tx, long Ty, int Tier);

    private readonly record struct GlobePuff(MeshInstance3D Node, Vec3 EcefPos);

    private readonly record struct CloudProfile(
        int NearCloudsPerTile,
        int FarCloudsPerTile,
        float MinAltitudeMsl,
        float MaxAltitudeMsl,
        float NearMinSize,
        float NearMaxSize,
        float FarMinSize,
        float FarMaxSize,
        float TintScale,
        float Alpha);

    private readonly Dictionary<TileKey, List<GlobePuff>> _activeTiles = new();
    private readonly List<TileKey> _retiredKeys = new();
    private readonly Stack<MeshInstance3D> _puffPool = new();

    private QuadMesh? _quad;
    private ShaderMaterial? _nearMaterial;
    private ShaderMaterial? _farMaterial;
    private Color _baseTint;
    private CloudProfile _profile;
    private bool _globeMode;
    private double _lastOuterMeters = double.NaN;
    private double _lastCenterEast = double.NaN;
    private double _lastCenterNorth = double.NaN;

    public void Build(
        int clouds = 180,
        Color? tint = null,
        SkyAtmosphereState? atmosphere = null,
        Vector3? sunDirection = null)
    {
        Build(clouds, tint, atmosphere, sunDirection, globe: null, weather: null);
    }

    internal void Build(
        int clouds,
        Color? tint,
        SkyAtmosphereState? atmosphere,
        Vector3? sunDirection,
        GlobeRender? globe,
        WeatherPreset? weather)
    {
        Texture2D texture = BuildTexture();
        SkyAtmosphereState state = atmosphere ?? SkyAtmosphereModel.Current;
        _profile = ProfileFor(weather);
        _baseTint = tint ?? SkyAtmosphereApplier.ToColor(state.CloudTint, _profile.Alpha);
        Color modulate = globe is not null
            ? new Color(
                _baseTint.R * _profile.TintScale,
                _baseTint.G * _profile.TintScale,
                _baseTint.B * _profile.TintScale,
                _profile.Alpha)
            : _baseTint;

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

        float halfTex = TextureSize * 0.5f;
        var quad = new QuadMesh
        {
            Size = new Vector2(TextureSize, TextureSize),
            CustomAabb = new Aabb(
                new Vector3(-halfTex, -halfTex, -halfTex),
                new Vector3(TextureSize, TextureSize, TextureSize)),
        };

        if (globe is not null)
        {
            _globeMode = true;
            _quad = quad;
            _nearMaterial = BuildMaterial(texture, modulate, state, sunDir);
            _farMaterial = BuildMaterial(texture, modulate, state, sunDir);
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
            return;
        }

        ShaderMaterial material = BuildMaterial(texture, modulate, state, sunDir);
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

    internal void UpdateGlobe(
        GlobeRender globe,
        double centerEast,
        double centerNorth,
        double outerMeters)
    {
        if (!_globeMode || _quad is null || _nearMaterial is null || _farMaterial is null)
        {
            return;
        }

        double clampedOuter = DeterministicMath.Clamp(outerMeters, 30_000.0, 380_000.0);
        _lastOuterMeters = clampedOuter;
        _lastCenterEast = centerEast;
        _lastCenterNorth = centerNorth;

        double fadeOutEnd = Math.Min(clampedOuter * 0.96, MaxFadeEndMeters);
        double fadeOutBegin = fadeOutEnd * 0.68;
        double nearFadeEnd = Math.Min(NearFadeOutEndMeters, fadeOutEnd);
        double nearFadeBegin = Math.Min(NearFadeOutBeginMeters, nearFadeEnd * 0.70);

        _nearMaterial.SetShaderParameter("globe_fade_in_begin", 0.0f);
        _nearMaterial.SetShaderParameter("globe_fade_in_end", 0.0f);
        _nearMaterial.SetShaderParameter("globe_fade_out_begin", (float)nearFadeBegin);
        _nearMaterial.SetShaderParameter("globe_fade_out_end", (float)nearFadeEnd);

        bool includeFar = clampedOuter > 34_000.0;
        _farMaterial.SetShaderParameter("globe_fade_in_begin", (float)FarFadeInBeginMeters);
        _farMaterial.SetShaderParameter("globe_fade_in_end", (float)FarFadeInEndMeters);
        _farMaterial.SetShaderParameter("globe_fade_out_begin", (float)fadeOutBegin);
        _farMaterial.SetShaderParameter("globe_fade_out_end", (float)fadeOutEnd);

        Frame centerSurface = globe.SurfaceAt(centerEast, centerNorth);
        Vec3 centerEcef = centerSurface.Origin;

        double nearRadius = Math.Min(NearLoadRadiusMeters, fadeOutEnd + 8_000.0);
        double farRadius = includeFar
            ? Math.Min(clampedOuter * 1.06, MaxCloudRadiusMeters)
            : 0.0;

        RetireOutOfRangeTiles(globe, centerEcef, nearRadius, farRadius);
        EnsureTierTiles(globe, centerEast, centerNorth, centerEcef, NearTileSizeMeters, 0, nearRadius);
        if (includeFar)
        {
            EnsureTierTiles(globe, centerEast, centerNorth, centerEcef, FarTileSizeMeters, 1, farRadius);
        }

        foreach (List<GlobePuff> puffs in _activeTiles.Values)
        {
            for (int i = 0; i < puffs.Count; i++)
            {
                GlobePuff puff = puffs[i];
                puff.Node.Position = globe.EcefPosition(puff.EcefPos);
            }
        }
    }

    internal void SetOuterRange(
        GlobeRender globe,
        double centerEast,
        double centerNorth,
        double outerMeters)
    {
        if (!_globeMode)
        {
            return;
        }

        if (double.IsNaN(_lastOuterMeters)
            || Math.Abs(outerMeters - _lastOuterMeters) > 1_000.0)
        {
            double e = double.IsNaN(_lastCenterEast) ? centerEast : _lastCenterEast;
            double n = double.IsNaN(_lastCenterNorth) ? centerNorth : _lastCenterNorth;
            UpdateGlobe(globe, e, n, outerMeters);
        }
    }

    internal void SetWeather(WeatherPreset? weather, GlobeRender? globe = null, double outerMeters = 100_000.0)
    {
        if (!_globeMode || _nearMaterial is null || _farMaterial is null)
        {
            return;
        }

        _profile = ProfileFor(weather);
        var tint = new Color(
            _baseTint.R * _profile.TintScale,
            _baseTint.G * _profile.TintScale,
            _baseTint.B * _profile.TintScale,
            1.0f);
        _nearMaterial.SetShaderParameter("cloud_tint", tint);
        _nearMaterial.SetShaderParameter("cloud_alpha", _profile.Alpha);
        _farMaterial.SetShaderParameter("cloud_tint", tint);
        _farMaterial.SetShaderParameter("cloud_alpha", _profile.Alpha);

        foreach (List<GlobePuff> puffs in _activeTiles.Values)
        {
            for (int i = 0; i < puffs.Count; i++)
            {
                MeshInstance3D node = puffs[i].Node;
                node.Visible = false;
                _puffPool.Push(node);
            }
        }
        _activeTiles.Clear();

        if (globe is not null && !double.IsNaN(_lastCenterEast) && !double.IsNaN(_lastCenterNorth))
        {
            UpdateGlobe(globe, _lastCenterEast, _lastCenterNorth, outerMeters);
        }
    }

    private void RetireOutOfRangeTiles(
        GlobeRender globe, Vec3 centerEcef, double nearRadius, double farRadius)
    {
        _retiredKeys.Clear();
        double nearCutoff = nearRadius + NearTileSizeMeters * 0.85;
        double farCutoff = farRadius + FarTileSizeMeters * 0.85;

        foreach (TileKey key in _activeTiles.Keys)
        {
            if (key.Tier == 1 && farRadius <= 0.0)
            {
                _retiredKeys.Add(key);
                continue;
            }

            double tileSize = key.Tier == 0 ? NearTileSizeMeters : FarTileSizeMeters;
            double cutoff = key.Tier == 0 ? nearCutoff : farCutoff;
            double tileEast = (key.Tx + 0.5) * tileSize;
            double tileNorth = (key.Ty + 0.5) * tileSize;
            if (!TrySurfaceOrigin(globe, tileEast, tileNorth, out Vec3 tileEcef)
                || (tileEcef - centerEcef).Length > cutoff)
            {
                _retiredKeys.Add(key);
            }
        }

        for (int i = 0; i < _retiredKeys.Count; i++)
        {
            TileKey key = _retiredKeys[i];
            if (_activeTiles.Remove(key, out List<GlobePuff>? puffs))
            {
                for (int j = 0; j < puffs.Count; j++)
                {
                    MeshInstance3D node = puffs[j].Node;
                    node.Visible = false;
                    _puffPool.Push(node);
                }
            }
        }
    }

    private void EnsureTierTiles(
        GlobeRender globe,
        double centerEast,
        double centerNorth,
        Vec3 centerEcef,
        double tileSize,
        int tier,
        double loadRadius)
    {
        double halfDiag = tileSize * 0.85;
        double cutoff = loadRadius + halfDiag;
        // Pad grid span by 1.25 to compensate for UTM scale distortion (k <= 1.22 in Europe).
        int span = (int)Math.Ceiling(cutoff * 1.25 / tileSize);
        long centerTx = (long)Math.Floor(centerEast / tileSize);
        long centerTy = (long)Math.Floor(centerNorth / tileSize);

        for (long ty = centerTy - span; ty <= centerTy + span; ty++)
        {
            for (long tx = centerTx - span; tx <= centerTx + span; tx++)
            {
                var key = new TileKey(tx, ty, tier);
                if (_activeTiles.ContainsKey(key))
                {
                    continue;
                }

                double tileCenterE = (tx + 0.5) * tileSize;
                double tileCenterN = (ty + 0.5) * tileSize;
                if (!TrySurfaceOrigin(globe, tileCenterE, tileCenterN, out Vec3 tileOrigin))
                {
                    continue;
                }

                if ((tileOrigin - centerEcef).Length > cutoff)
                {
                    continue;
                }

                List<GlobePuff> puffs = BuildGlobeTile(globe, key, tileSize);
                _activeTiles.Add(key, puffs);
            }
        }
    }

    private List<GlobePuff> BuildGlobeTile(GlobeRender globe, TileKey key, double tileSize)
    {
        int count = key.Tier == 0 ? _profile.NearCloudsPerTile : _profile.FarCloudsPerTile;
        float minSize = key.Tier == 0 ? _profile.NearMinSize : _profile.FarMinSize;
        float maxSize = key.Tier == 0 ? _profile.NearMaxSize : _profile.FarMaxSize;
        ShaderMaterial material = key.Tier == 0 ? _nearMaterial! : _farMaterial!;

        ulong seed = HashTile(key.Tx, key.Ty, key.Tier);
        var puffs = new List<GlobePuff>(count * 3);

        for (int i = 0; i < count; i++)
        {
            double u = NextUnit(ref seed);
            double v = NextUnit(ref seed);
            double altT = NextUnit(ref seed);
            double sizeT = NextUnit(ref seed);

            double east = (key.Tx + u) * tileSize;
            double north = (key.Ty + v) * tileSize;
            double altMsl = _profile.MinAltitudeMsl
                + (_profile.MaxAltitudeMsl - _profile.MinAltitudeMsl) * altT;
            float size = minSize + (maxSize - minSize) * (float)sizeT;

            Frame surface = globe.SurfaceAt(east, north);
            Vec3 centerEcef = surface.ToEcef(new Vec3(0.0, 0.0, altMsl));

            int puffCount = key.Tier == 0
                ? 2 + (int)(NextUnit(ref seed) * 3.0) // 2..4
                : 1 + (int)(NextUnit(ref seed) * 2.0); // 1..2
            if (puffCount > 4) puffCount = 4;

            for (int p = 0; p < puffCount; p++)
            {
                double ox = (NextUnit(ref seed) * 0.90 - 0.45) * size;
                double oy = (NextUnit(ref seed) * 0.26 - 0.10) * size;
                double oz = (NextUnit(ref seed) * 0.90 - 0.45) * size;
                float puffScale = size * (0.65f + 0.35f * (float)NextUnit(ref seed));

                Vec3 puffEcef = centerEcef
                    + surface.East * ox
                    + surface.North * (-oz)
                    + surface.Up * oy;

                MeshInstance3D puffMesh = RentPuffNode(material, puffScale);
                puffs.Add(new GlobePuff(puffMesh, puffEcef));
            }
        }

        return puffs;
    }

    private MeshInstance3D RentPuffNode(ShaderMaterial material, float puffScale)
    {
        MeshInstance3D node;
        if (_puffPool.Count > 0)
        {
            node = _puffPool.Pop();
            node.MaterialOverride = material;
            node.Visible = true;
        }
        else
        {
            node = new MeshInstance3D
            {
                Mesh = _quad,
                MaterialOverride = material,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            };
            AddChild(node);
        }

        node.Scale = new Vector3(puffScale / TextureSize, puffScale * 0.62f / TextureSize, 1.0f);
        return node;
    }

    private static bool TrySurfaceOrigin(GlobeRender globe, double east, double north, out Vec3 origin)
    {
        try
        {
            origin = globe.SurfaceAt(east, north).Origin;
            return true;
        }
        catch (ArgumentOutOfRangeException)
        {
            origin = default;
            return false;
        }
    }

    private static CloudProfile ProfileFor(WeatherPreset? weather)
    {
        string name = weather?.Name ?? "calm";
        return name.ToLowerInvariant() switch
        {
            "stormy" => new CloudProfile(
                NearCloudsPerTile: 38,
                FarCloudsPerTile: 22,
                MinAltitudeMsl: 1_100.0f,
                MaxAltitudeMsl: 2_450.0f,
                NearMinSize: 1_250.0f,
                NearMaxSize: 2_900.0f,
                FarMinSize: 3_200.0f,
                FarMaxSize: 6_400.0f,
                TintScale: 0.72f,
                Alpha: 0.96f),
            "gusty" => new CloudProfile(
                NearCloudsPerTile: 28,
                FarCloudsPerTile: 18,
                MinAltitudeMsl: 1_300.0f,
                MaxAltitudeMsl: 2_850.0f,
                NearMinSize: 900.0f,
                NearMaxSize: 2_250.0f,
                FarMinSize: 2_800.0f,
                FarMaxSize: 5_600.0f,
                TintScale: 0.92f,
                Alpha: 0.93f),
            "breezy" => new CloudProfile(
                NearCloudsPerTile: 22,
                FarCloudsPerTile: 15,
                MinAltitudeMsl: 1_450.0f,
                MaxAltitudeMsl: 3_050.0f,
                NearMinSize: 800.0f,
                NearMaxSize: 2_050.0f,
                FarMinSize: 2_600.0f,
                FarMaxSize: 5_200.0f,
                TintScale: 1.00f,
                Alpha: 0.92f),
            _ => new CloudProfile(
                NearCloudsPerTile: 18,
                FarCloudsPerTile: 12,
                MinAltitudeMsl: 1_500.0f,
                MaxAltitudeMsl: 3_100.0f,
                NearMinSize: 750.0f,
                NearMaxSize: 1_900.0f,
                FarMinSize: 2_400.0f,
                FarMaxSize: 4_800.0f,
                TintScale: 1.00f,
                Alpha: 0.90f),
        };
    }

    private static ulong HashTile(long tx, long ty, int tier)
    {
        ulong h = 0x9E3779B97F4A7C15UL ^ (ulong)tier * 0xBF58476D1CE4E5B9UL;
        h = SplitMix64(h ^ unchecked((ulong)tx));
        h = SplitMix64(h ^ unchecked((ulong)ty * 0x94D049BB133111EBUL));
        return h == 0 ? 19440606UL : h;
    }

    private static ulong SplitMix64(ulong x)
    {
        x += 0x9E3779B97F4A7C15UL;
        x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9UL;
        x = (x ^ (x >> 27)) * 0x94D049BB133111EBUL;
        return x ^ (x >> 31);
    }

    private static double NextUnit(ref ulong state)
    {
        state = SplitMix64(state);
        return (state >> 11) * (1.0 / (1UL << 53));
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
