using System;
using System.Globalization;
using System.Text;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game.World;

/// <summary>
/// Connects <see cref="AtmosphereFrame"/> to the renderer (spec 0075): a worker calculates light, sky and
/// haze, the main thread uploads four small textures that all world shaders read as global uniforms
/// (<c>atmosphere.gdshaderinc</c>). The main thread never waits for a result in flight. Frame dumps are
/// the exception: they take it over a fixed number of updates after its start, so that they repeat exactly.
/// </summary>
internal static class PhysicalAtmosphere
{
    private const int UpdatesBetweenStarts = 30;
    private const int UpdatesUntilUse = 20;

    /// <summary>Share of gas light that follows the direction to the sun; the rest is higher orders.</summary>
    public const float GasPhaseShare = 0.6f;

    private static readonly StringName ParamSun = new("atmo_sun");
    private static readonly StringName ParamRange = new("atmo_range");
    private static readonly StringName ParamCeiling = new("atmo_ceiling");

    private static readonly Table SkyGas = new("atmo_sky_gas", AtmosphereFrame.SkyWidth, AtmosphereFrame.SkyHeight);
    private static readonly Table SkyHaze = new("atmo_sky_haze", AtmosphereFrame.SkyWidth, AtmosphereFrame.SkyHeight);
    private static readonly Table AirGas = new("atmo_air_gas", AtmosphereFrame.AirWidth, AtmosphereFrame.AirHeight);
    private static readonly Table AirHaze = new("atmo_air_haze", AtmosphereFrame.AirWidth, AtmosphereFrame.AirHeight);
    private static readonly Job Worker = new();

    private static AtmosphereFrame s_shown = new();
    private static AtmosphereFrame s_next = new();
    private static bool s_ready;
    private static bool s_running;
    private static bool s_repeatable;
    private static int s_sinceStart;
    private static float s_outerM = 100_000.0f;
    private static Vector4 s_range;
    private static double s_stops;

    /// <summary>False with <c>--legacy-light</c>: hand-picked colours as before spec 0075.</summary>
    public static bool Enabled { get; private set; } = true;

    /// <summary>The frame on screen. Valid after the first <see cref="Update"/>.</summary>
    public static AtmosphereFrame Shown => s_shown;

    /// <summary>Increases with every new frame on screen.</summary>
    public static int Revision { get; private set; }

    /// <summary>1 when the haze at the ground is ice crystals, which mirror a low sun into a pillar (spec 0086).</summary>
    public static float IceHaze { get; set; }

    /// <summary>True while the sun, not the moon, is the light that casts shadows.</summary>
    public static bool SunIsMainLight => s_shown.Sun.Luminance >= s_shown.Moon.Luminance
        && s_shown.Sun.Luminance > 0.002;

    /// <summary>Radiance of the underside of the clouds, and in W the share of the sky they cover.</summary>
    public static Vector4 Ceiling { get; private set; }

    /// <summary>
    /// How bright a flake of snow looks: half of its light comes from above and half from the ground, so it is
    /// dark against the sky and bright against the land. <paramref name="whiteGround"/> is the share of
    /// snow on the ground.
    /// </summary>
    public static Color Flake(float whiteGround)
    {
        LinearRgb level = s_shown.Ground * (1.0 / AtmosphereModel.GroundAlbedo);
        double ground = AtmosphereModel.GroundAlbedo + (SnowAlbedo - AtmosphereModel.GroundAlbedo) * whiteGround;
        return SkyAtmosphereApplier.ToColor(ToSrgb(level * (0.45 * (1.0 + ground))));
    }

    /// <summary>Fresh snow on open country with some trees and houses (estimate).</summary>
    public const double SnowAlbedo = 0.6;

    public static double CorrectionStops => s_stops;

    /// <summary>Energy of the main light above all clouds.</summary>
    public static float MainLightEnergy => (float)(SunIsMainLight ? s_shown.Sun : s_shown.Moon).Max;

    /// <summary>
    /// Light of a world that has no weather yet: clear air, eye near the ground. Waits for the result.
    /// </summary>
    public static SkyAtmosphereState Begin(in SkyAtmosphereState state, Vector3 sunDir, Vector3 moonDir) =>
        Update(in state, InputsFor(100.0, sunDir, moonDir, state.MoonIllumination,
            new AtmosphereMedium(RegionalWeatherMap.DefaultClearVisibilityKm, DefaultHazeTopM)), 1.0, 0.0, force: true);

    public const double DefaultHazeTopM = 1_000.0;

    public static AtmosphereInputs InputsFor(
        double eyeHeightM, Vector3 sun, Vector3 moon, double moonIllumination, in AtmosphereMedium medium)
    {
        Vector3 s = sun.Normalized(), m = moon.Normalized();
        // New air costs far more to calculate than a new eye height, so the air changes in steps of 1.5 %
        // in visibility and 50 m in height, too small to see.
        double step = Math.Round(Math.Log(Math.Max(medium.SurfaceVisibilityKm, 0.05)) / 0.015) * 0.015;
        AtmosphereMedium stepped = medium with
        {
            SurfaceVisibilityKm = Math.Exp(step),
            HazeTopM = Math.Round(medium.HazeTopM / 50.0) * 50.0,
        };
        return new AtmosphereInputs(eyeHeightM, s.X, s.Y, s.Z, m.X, m.Y, m.Z, moonIllumination, stepped);
    }

    /// <summary>Call once when a world is built, before its materials are drawn.</summary>
    public static void Start(bool legacy)
    {
        WaitForWorker();
        Enabled = !legacy;
        s_repeatable = Array.IndexOf(OS.GetCmdlineUserArgs(), "--frame-dump") >= 0;
        s_ready = false;
        s_running = false;
        s_stops = 0.0;
        s_range = default;
        foreach (Table table in (ReadOnlySpan<Table>)[SkyGas, SkyHaze, AirGas, AirHaze])
        {
            table.Clear();
            table.Upload();
        }

        SetRange();
        CloudSunlight.Reset();
    }

    /// <summary>Distance at which the far terrain ends; its last part melts into the sky.</summary>
    public static void SetOuterRange(double outerM)
    {
        s_outerM = (float)outerM;
        SetRange();
    }

    /// <summary>Haze tables for compute shaders. Call on the render thread.</summary>
    public static Rid AirGasRd() => RenderingServer.TextureGetRdTexture(AirGas.TextureRid);

    public static Rid AirHazeRd() => RenderingServer.TextureGetRdTexture(AirHaze.TextureRid);

    private static void SetRange()
    {
        var next = new Vector4(
            (float)AtmosphereFrame.AirMaxM, s_outerM * 0.80f, s_outerM * 0.97f,
            !s_ready ? 0.0f : Enabled ? 1.0f : 0.5f);
        if (!Enabled)
        {
            next.Y = next.Z = 1.0e9f;
        }

        if (next != s_range)
        {
            s_range = next;
            RenderingServer.GlobalShaderParameterSet(ParamRange, next);
        }
    }

    /// <summary>
    /// Shows a finished frame, starts the next one when due and replaces the hand-picked light of
    /// <paramref name="state"/> by the calculated one. The first call and <paramref name="force"/> wait
    /// for the result.
    /// </summary>
    public static SkyAtmosphereState Update(
        in SkyAtmosphereState state, in AtmosphereInputs inputs, double sunShare, double cloudCover, bool force)
    {
        if (!Enabled)
        {
            return state;
        }

        s_sinceStart++;
        if (s_running && (force || (s_sinceStart >= UpdatesUntilUse && (s_repeatable || Worker.IsDone))))
        {
            WaitForWorker();
            Show();
        }

        if (force || !s_ready)
        {
            if (!s_ready || inputs != s_shown.Inputs)
            {
                StartWorker(in inputs);
                WaitForWorker();
                Show();
            }
        }
        else if (!s_running && s_sinceStart >= UpdatesBetweenStarts && Differs(in inputs, s_shown.Inputs))
        {
            StartWorker(in inputs);
        }

        SetCeiling((float)cloudCover);
        return Apply(in state, sunShare);
    }

    /// <summary>Changes below what one step of the picture can show do not start a calculation.</summary>
    private static bool Differs(in AtmosphereInputs a, in AtmosphereInputs b) =>
        Math.Abs(a.EyeHeightM - b.EyeHeightM) > 4.0 + 0.002 * b.EyeHeightM
        || Math.Abs(a.SunX - b.SunX) + Math.Abs(a.SunY - b.SunY) + Math.Abs(a.SunZ - b.SunZ) > 1.0e-5
        || Math.Abs(a.MoonIllumination - b.MoonIllumination) > 1.0e-3
        || Math.Abs(a.Medium.SurfaceVisibilityKm - b.Medium.SurfaceVisibilityKm)
            > 0.004 * b.Medium.SurfaceVisibilityKm
        || Math.Abs(a.Medium.HazeTopM - b.Medium.HazeTopM) > 5.0
        || Math.Abs(a.Medium.CloudBaseM - b.Medium.CloudBaseM) > 20.0
        || Math.Abs(a.Medium.CloudSunTransmission - b.Medium.CloudSunTransmission) > 0.002;

    private static void StartWorker(in AtmosphereInputs inputs)
    {
        s_running = true;
        s_sinceStart = 0;
        Worker.Start(s_next, in inputs);
    }

    private static void WaitForWorker()
    {
        if (s_running)
        {
            Worker.Wait();
        }
    }

    private static void Show()
    {
        s_running = false;
        (s_shown, s_next) = (s_next, s_shown);
        SkyGas.Upload();
        SkyHaze.Upload();
        AirGas.Upload();
        AirHaze.Upload();
        AtmosphereInputs i = s_shown.Inputs;
        float gasDirectShare = (float)AtmosphereModel.DirectGasShare(i.Medium.CloudSunTransmission);
        RenderingServer.GlobalShaderParameterSet(
            ParamSun, new Vector4((float)i.SunX, (float)i.SunY, (float)i.SunZ, gasDirectShare));
        s_ready = true;
        Revision++;
        SetRange();
    }

    private static void SetCeiling(float cover)
    {
        LinearRgb c = s_shown.CloudCeiling;
        var next = new Vector4((float)c.R, (float)c.G, (float)c.B, cover);
        if (next != Ceiling)
        {
            Ceiling = next;
            RenderingServer.GlobalShaderParameterSet(ParamCeiling, next);
        }
    }

    private static SkyAtmosphereState Apply(in SkyAtmosphereState state, double sunShare)
    {
        AtmosphereFrame f = s_shown;
        bool sunlit = SunIsMainLight;
        LinearRgb light = sunlit ? f.Sun : f.Moon;
        float energy = (float)(light.Max * sunShare);
        Rgb hue = ToSrgb(light.Max > 1.0e-9 ? light * (1.0 / light.Max) : new LinearRgb(1.0, 1.0, 1.0));
        LinearRgb cloud = f.SunAtClouds + f.SkyLight;
        float flash = state.LightningFlash;
        if (flash > 1.0e-4f)
        {
            energy += flash * SkyAtmosphereModel.FlashEnergy;
            hue = Rgb.Lerp(hue, new Rgb(0.82f, 0.90f, 1.00f), flash * 0.65f);
        }

        return state with
        {
            Physical = true,
            DirectionalLightColor = hue,
            DirectionalLightEnergy = energy,
            SunDiscColor = hue,
            SkyTopColor = ToSrgb(f.Zenith),
            SkyHorizonColor = ToSrgb(f.Horizon),
            SkySolarHorizonColor = ToSrgb(f.SolarHorizon),
            SkyAntiSolarHorizonColor = ToSrgb(f.AntiSolarHorizon),
            GroundBottomColor = ToSrgb(f.Ground),
            GroundHorizonColor = ToSrgb(f.Horizon),
            FogLightColor = ToSrgb(f.HazeColor),
            CloudTint = ToSrgb(cloud.Max > 1.0e-9 ? cloud * (1.0 / cloud.Max) : cloud),
            AmbientSkyContribution = 1.0f,
        };
    }

    /// <summary>Fog for materials without the shared include: effects, vehicles and aircraft.</summary>
    public static void ApplyFog(Godot.Environment environment)
    {
        if (!Enabled || !s_ready)
        {
            return;
        }

        environment.FogMode = Godot.Environment.FogModeEnum.Exponential;
        environment.FogDensity = (float)s_shown.LevelExtinction;
        environment.FogAerialPerspective = 0.0f;
        environment.FogSkyAffect = 0.0f;
        environment.FogSunScatter = 0.0f;
        environment.FogLightEnergy = 1.0f;
        environment.FogLightColor = SkyAtmosphereApplier.ToColor(ToSrgb(s_shown.HazeColor));
    }

    // Center/ground-weighted metering matrix for the 3x3 view grid (y = -1 ground, 0 horizon, +1 sky).
    private static readonly double[] ViewMeterWeights =
    [
        1.10, 1.30, 1.10, // lower (ground / foreground)
        1.20, 1.50, 1.20, // center (horizon / target)
        0.60, 0.70, 0.60, // upper (sky / sun glare)
    ];

    /// <summary>
    /// Exposure of the picture relative to the base exposure, for a view direction. Brightness comes from
    /// the calculated sky and ground in nine center/ground-weighted log-average directions, so bright sky
    /// corners do not over-darken foreground terrain and nothing is read back from the GPU.
    /// </summary>
    public static float ViewExposure(Basis view, float fovDeg, double deltaSeconds, bool force)
    {
        if (!Enabled || !s_ready)
        {
            return 1.0f;
        }

        Span<double> samples = stackalloc double[9];
        int index = 0;
        float half = Mathf.Tan(Mathf.DegToRad(fovDeg) * 0.5f);
        for (int y = -1; y <= 1; y++)
        {
            for (int x = -1; x <= 1; x++)
            {
                Vector3 d = (view * new Vector3(x * half, y * half * 0.6f, -1.0f)).Normalized();
                samples[index++] = s_shown.SkyRadiance(d.X, d.Y, d.Z).Luminance;
            }
        }

        double metered = ExposureModel.MeterViewLuminance(samples, ViewMeterWeights, cap: 3.0);
        // Geometric-mean metering sits lower than arithmetic mean (Jensen's inequality), so a 0.225
        // photographic mid-grey target holds clear daylight neutral and prevents crushing dark
        // cockpit panels while keeping bright sky breaks from over-darkening foreground terrain.
        double wanted = 0.225 * s_shown.RelativeLight * s_shown.Exposure;
        double target = ExposureModel.TargetStops(metered, wanted);
        s_stops = force ? target : ExposureModel.Adapt(s_stops, target, deltaSeconds);
        return (float)ExposureModel.Factor(s_stops);
    }

    /// <summary>One line for the debug text on F11.</summary>
    public static void AppendDebugText(StringBuilder text)
    {
        if (!Enabled || !s_ready)
        {
            return;
        }

        text.Append("Light     ").Append(SunIsMainLight ? "sun " : "moon ")
            .Append((SunIsMainLight ? s_shown.Sun : s_shown.Moon).Luminance.ToString("F2", CultureInfo.InvariantCulture))
            .Append("   sky ").Append(s_shown.SkyLight.Luminance.ToString("F2", CultureInfo.InvariantCulture))
            .Append("   of midday ").Append(s_shown.RelativeLight.ToString("E1", CultureInfo.InvariantCulture))
            .Append("   exposure x").Append(s_shown.Exposure.ToString("G3", CultureInfo.InvariantCulture))
            .Append("   view ").Append(s_stops.ToString("+0.00;-0.00", CultureInfo.InvariantCulture))
            .Append(" stops\n");
    }

    /// <summary>Fills the shared haze with the depth fog used before spec 0075 (<c>--legacy-light</c>).</summary>
    public static void SetLegacyFog(in FogBandParams fog, Color fogColor, Color horizon)
    {
        if (Enabled)
        {
            return;
        }

        WaitForWorker();
        Color mixed = fogColor.SrgbToLinear().Lerp(horizon.SrgbToLinear(), (float)fog.AerialPerspective);
        for (int x = 0; x < AtmosphereFrame.AirWidth; x++)
        {
            double d = AtmosphereModel.ColumnDistance(x / (AtmosphereFrame.AirWidth - 1.0), AtmosphereFrame.AirMaxM);
            double t = Math.Clamp((d - fog.BeginMeters) / Math.Max(fog.EndMeters - fog.BeginMeters, 1.0), 0.0, 1.0);
            double a = Math.Clamp(Math.Pow(t, fog.Curve) * fog.Density, 0.0, 1.0);
            for (int y = 0; y < AtmosphereFrame.AirHeight; y++)
            {
                AirGas.Set(x, y, mixed.R * a, mixed.G * a, mixed.B * a, 1.0 - a);
                AirHaze.Set(x, y, 0.0, 0.0, 0.0, 1.0);
            }
        }

        AirGas.Upload();
        AirHaze.Upload();
        RenderingServer.GlobalShaderParameterSet(ParamSun, new Vector4(0.0f, 1.0f, 0.0f, 0.0f));
        s_ready = true;
        SetRange();
    }

    public static Rgb ToSrgb(LinearRgb c)
    {
        Color s = new Color((float)c.R, (float)c.G, (float)c.B).LinearToSrgb();
        return new Rgb(s.R, s.G, s.B);
    }

    /// <summary>One table: half floats for upload, and the texture behind a global uniform.</summary>
    private sealed class Table(string name, int width, int height)
    {
        private readonly byte[] _bytes = new byte[width * height * 8];
        private Image? _image;
        private ImageTexture? _texture;

        public Rid TextureRid => _texture!.GetRid();

        /// <summary>Clear air: no light added, none lost.</summary>
        public void Clear()
        {
            for (int i = 0; i < width * height; i++)
            {
                Set(i % width, i / width, 0.0, 0.0, 0.0, 1.0);
            }
        }

        public void Set(int x, int y, double r, double g, double b, double a)
        {
            Span<Half> cells = System.Runtime.InteropServices.MemoryMarshal.Cast<byte, Half>(_bytes.AsSpan());
            int o = (y * width + x) * 4;
            cells[o] = (Half)r;
            cells[o + 1] = (Half)g;
            cells[o + 2] = (Half)b;
            cells[o + 3] = (Half)a;
        }

        public void Fill(double[] values)
        {
            Span<Half> cells = System.Runtime.InteropServices.MemoryMarshal.Cast<byte, Half>(_bytes.AsSpan());
            for (int i = 0; i < cells.Length; i++)
            {
                cells[i] = (Half)Math.Min(values[i], 60_000.0);
            }
        }

        public void Upload()
        {
            if (_texture is null)
            {
                _image = Image.CreateFromData(width, height, false, Image.Format.Rgbah, _bytes);
                _texture = ImageTexture.CreateFromImage(_image);
                RenderingServer.GlobalShaderParameterSet(name, _texture);
                return;
            }

            _image!.SetData(width, height, false, Image.Format.Rgbah, _bytes);
            _texture.Update(_image);
        }
    }

    private sealed class Job : IThreadPoolWorkItem
    {
        private readonly ManualResetEventSlim _done = new(true);
        private AtmosphereFrame _frame = null!;
        private AtmosphereInputs _inputs;
        private Exception? _error;

        public void Start(AtmosphereFrame frame, in AtmosphereInputs inputs)
        {
            _frame = frame;
            _inputs = inputs;
            _error = null;
            _done.Reset();
            ThreadPool.UnsafeQueueUserWorkItem(this, preferLocal: false);
        }

        public void Execute()
        {
            try
            {
                _frame.Build(in _inputs);
                SkyGas.Fill(_frame.SkyGas);
                SkyHaze.Fill(_frame.SkyHaze);
                AirGas.Fill(_frame.AirGas);
                AirHaze.Fill(_frame.AirHaze);
            }
            catch (Exception e)
            {
                _error = e;
            }
            finally
            {
                _done.Set();
            }
        }

        public bool IsDone => _done.IsSet;

        public void Wait()
        {
            _done.Wait();
            if (_error is { } error)
            {
                _error = null;
                GD.PushError($"[atmosphere] {error}");
            }
        }
    }
}
