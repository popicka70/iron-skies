using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>Everything the light of one moment depends on. Directions point to the body, Y is up.</summary>
public readonly record struct AtmosphereInputs(
    double EyeHeightM,
    double SunX, double SunY, double SunZ,
    double MoonX, double MoonY, double MoonZ,
    double MoonIllumination,
    AtmosphereMedium Medium);

/// <summary>
/// Light, sky and haze of one moment, ready for the renderer. All values include the base exposure of
/// <see cref="ExposureModel"/>. Tables are filled in place; building allocates nothing.
/// </summary>
public sealed class AtmosphereFrame
{
    public const int SkyWidth = 64;
    public const int SkyHeight = 48;
    public const int AirWidth = 48;
    public const int AirHeight = 32;
    public const double AirMaxM = 160_000.0;

    /// <summary>
    /// Light at the top of the atmosphere in scene units. The colour makes a level white surface under
    /// the 42 degree sun neutral, as a camera set to daylight would.
    /// </summary>
    public static readonly LinearRgb SunAtTop = new(1.79, 1.92, 2.04);

    /// <summary>Full moon relative to the sun, slightly warm.</summary>
    public static readonly LinearRgb MoonAtTop = new LinearRgb(1.85, 1.92, 1.96) * 2.3e-6;

    /// <summary>Airglow and starlight, as sky radiance in scene units before exposure.</summary>
    public static readonly LinearRgb NightGlow = new LinearRgb(0.75, 0.95, 1.30) * 8.0e-9;

    /// <summary>
    /// <see cref="RelativeLight"/> before scaling, for the 42 degree sun in clear air: the reference.
    /// </summary>
    public const double ReferenceLight = 1.684;

    /// <summary>Weight of a surface that faces the light, next to level ground, when judging brightness.</summary>
    private const double FacingWeight = 0.35;

    /// <summary>Weight of the brightest part of the horizon. It limits the glow of late twilight.</summary>
    private const double GlowWeight = 0.06;

    private const double HorizonSine = 0.035;

    private readonly AtmosphereModel _model = new();
    private double _towardsX = 1.0;
    private double _towardsZ;

    public double[] SkyGas { get; } = new double[SkyWidth * SkyHeight * 4];
    public double[] SkyHaze { get; } = new double[SkyWidth * SkyHeight * 4];
    public double[] AirGas { get; } = new double[AirWidth * AirHeight * 4];
    public double[] AirHaze { get; } = new double[AirWidth * AirHeight * 4];

    public AtmosphereInputs Inputs { get; private set; }

    /// <summary>Direct light of sun and moon at the eye, without clouds.</summary>
    public LinearRgb Sun { get; private set; }
    public LinearRgb Moon { get; private set; }

    /// <summary>Radiance of a level white surface under the whole sky, without direct light.</summary>
    public LinearRgb SkyLight { get; private set; }
    public LinearRgb Zenith { get; private set; }
    public LinearRgb Horizon { get; private set; }
    public LinearRgb SolarHorizon { get; private set; }
    public LinearRgb AntiSolarHorizon { get; private set; }

    /// <summary>Colour that distant objects fade to, looking across the light.</summary>
    public LinearRgb HazeColor { get; private set; }

    /// <summary>Radiance of level ground seen from nearby.</summary>
    public LinearRgb Ground { get; private set; }

    /// <summary>Radiance of the underside of the cloud layer.</summary>
    public LinearRgb CloudCeiling { get; private set; }

    /// <summary>Direct light at 3,000 m, for clouds.</summary>
    public LinearRgb SunAtClouds { get; private set; }

    /// <summary>Mean extinction per metre on a level path of 40 km.</summary>
    public double LevelExtinction { get; private set; }

    /// <summary>Factor between physical light and these values.</summary>
    public double Exposure { get; private set; }

    /// <summary>Light that reaches the scene relative to a clear midday.</summary>
    public double RelativeLight { get; private set; }

    public void Build(in AtmosphereInputs inputs)
    {
        Inputs = inputs;
        _model.SetMedium(inputs.Medium);
        double eye = DeterministicMath.Clamp(inputs.EyeHeightM, 0.0, 30_000.0);
        bool moonlit = inputs.SunY < -0.03 && inputs.MoonY > -0.12 && inputs.MoonIllumination > 0.005;
        // Brightness falls much faster than the lit area when the moon is not full.
        double phase = inputs.MoonIllumination * inputs.MoonIllumination;
        LinearRgb moonTop = moonlit ? MoonAtTop * phase : default;

        _model.BuildSky(eye, inputs.SunX, inputs.SunY, inputs.SunZ, SunAtTop, SkyWidth, SkyHeight,
            SkyGas, SkyHaze, add: false);
        _model.BuildAerial(eye, inputs.SunY, SunAtTop, AirMaxM, AirWidth, AirHeight, AirGas, AirHaze, add: false);
        if (moonlit)
        {
            _model.BuildSky(eye, inputs.MoonX, inputs.MoonY, inputs.MoonZ, moonTop, SkyWidth, SkyHeight,
                SkyGas, SkyHaze, add: true);
            _model.BuildAerial(
                eye, inputs.MoonY, moonTop, AirMaxM, AirWidth, AirHeight, AirGas, AirHaze, add: true);
        }

        AddNightGlow();
        LinearRgb skyLight = IntegrateSky();
        LinearRgb sunDirect = _model.Transmittance(eye, inputs.SunY) * SunAtTop;
        LinearRgb moonDirect = _model.Transmittance(eye, inputs.MoonY) * moonTop;
        LinearRgb sunBelow = _model.SunBelowClouds(0.0, inputs.SunY, out LinearRgb diffuse) * SunAtTop;
        diffuse *= SunAtTop;
        LinearRgb moonBelow = _model.SunBelowClouds(0.0, inputs.MoonY, out LinearRgb moonDiffuse) * moonTop;
        diffuse += moonDiffuse * moonTop;
        LinearRgb level = sunBelow * DeterministicMath.Max(inputs.SunY, 0.0)
            + moonBelow * DeterministicMath.Max(inputs.MoonY, 0.0) + diffuse
            + skyLight * (0.3 + 0.7 * inputs.Medium.CloudSunTransmission);

        double length = DeterministicMath.Sqrt(inputs.SunX * inputs.SunX + inputs.SunZ * inputs.SunZ);
        _towardsX = length > 1.0e-6 ? inputs.SunX / length : 1.0;
        _towardsZ = length > 1.0e-6 ? inputs.SunZ / length : 0.0;
        RelativeLight = (level.Luminance
            + (sunBelow + moonBelow).Luminance * FacingWeight
            + SideOfSun().Luminance * GlowWeight) / ReferenceLight;
        double exposure = ExposureModel.BaseExposure(RelativeLight);
        Exposure = exposure;
        double night = ExposureModel.NightVision(RelativeLight);
        Scale(SkyGas, exposure, night);
        Scale(SkyHaze, exposure, night);
        Scale(AirGas, exposure, night);
        Scale(AirHaze, exposure, night);

        Sun = Seen(sunDirect * exposure, night);
        Moon = Seen(moonDirect * exposure, night);
        SkyLight = Seen(skyLight * exposure, night);
        Ground = Seen(level * (exposure * AtmosphereModel.GroundAlbedo), night);
        LinearRgb above = _model.Transmittance(0.0, inputs.SunY) * SunAtTop * DeterministicMath.Max(inputs.SunY, 0.0)
            + _model.Transmittance(0.0, inputs.MoonY) * moonTop * DeterministicMath.Max(inputs.MoonY, 0.0);
        CloudCeiling = Seen((above + skyLight) * (AtmosphereModel.CloudDiffuseTransmission * exposure), night);
        SunAtClouds = Seen(_model.Transmittance(3_000.0, inputs.SunY) * SunAtTop * exposure, night);
        ReadColours();
    }

    private void AddNightGlow()
    {
        for (int i = 0; i < SkyGas.Length; i += 4)
        {
            SkyGas[i] += NightGlow.R;
            SkyGas[i + 1] += NightGlow.G;
            SkyGas[i + 2] += NightGlow.B;
        }

        for (int i = 0; i < AirGas.Length; i += 4)
        {
            double share = 1.0 - AirGas[i + 3];
            AirGas[i] += NightGlow.R * share;
            AirGas[i + 1] += NightGlow.G * share;
            AirGas[i + 2] += NightGlow.B * share;
        }
    }

    private static void Scale(double[] table, double factor, double night)
    {
        for (int i = 0; i < table.Length; i += 4)
        {
            LinearRgb c = Seen(new LinearRgb(table[i], table[i + 1], table[i + 2]) * factor, night);
            table[i] = c.R;
            table[i + 1] = c.G;
            table[i + 2] = c.B;
        }
    }

    /// <summary>The eye loses colour in the dark; grey-blue remains.</summary>
    private static LinearRgb Seen(LinearRgb c, double night) =>
        night <= 0.0 ? c : LinearRgb.Lerp(c, new LinearRgb(0.80, 1.0, 1.59) * c.Luminance, night);

    private LinearRgb IntegrateSky()
    {
        LinearRgb sum = default;
        for (int y = SkyHeight / 2; y < SkyHeight; y++)
        {
            double low = AtmosphereModel.RowSine((y - 0.5) / (SkyHeight - 1));
            double high = AtmosphereModel.RowSine(DeterministicMath.Min(1.0, (y + 0.5) / (SkyHeight - 1)));
            double weight = (high * high - low * low) / SkyWidth;
            for (int x = 0; x < SkyWidth; x++)
            {
                sum += Texel(x, y) * weight;
            }
        }

        return sum;
    }

    private LinearRgb Texel(int x, int y)
    {
        double mu = AtmosphereModel.RowSine((double)y / (SkyHeight - 1));
        double level = DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - mu * mu));
        double az = 2.0 * System.Math.PI * (x + 0.5) / SkyWidth;
        return Radiance(x, y, level * DeterministicMath.Cos(az), mu, level * DeterministicMath.Sin(az));
    }

    private LinearRgb Radiance(int x, int y, double dirX, double dirY, double dirZ)
    {
        double phase = AtmosphereModel.MiePhase(
            dirX * Inputs.SunX + dirY * Inputs.SunY + dirZ * Inputs.SunZ);
        int o = (y * SkyWidth + x) * 4;
        return new LinearRgb(
            SkyGas[o] + SkyHaze[o] * phase,
            SkyGas[o + 1] + SkyHaze[o + 1] * phase,
            SkyGas[o + 2] + SkyHaze[o + 2] * phase);
    }

    /// <summary>Radiance of the sky, or of ground and haze below the horizon, in a direction.</summary>
    public LinearRgb SkyRadiance(double dirX, double dirY, double dirZ)
    {
        double turn = DeterministicMath.Atan2(dirZ, dirX) / (2.0 * System.Math.PI);
        int x = (int)DeterministicMath.Floor((turn < 0.0 ? turn + 1.0 : turn) * SkyWidth) % SkyWidth;
        double row = 0.5 + 0.5 * DeterministicMath.Sign(dirY) * DeterministicMath.Sqrt(DeterministicMath.Abs(dirY));
        int y = (int)DeterministicMath.Clamp(row * (SkyHeight - 1) + 0.5, 0.0, SkyHeight - 1);
        return Radiance(x, y, dirX, dirY, dirZ);
    }

    private void ReadColours()
    {
        Zenith = Texel(0, SkyHeight - 1);
        LinearRgb mean = default;
        for (int i = 0; i < 16; i++)
        {
            double az = 2.0 * System.Math.PI * i / 16.0;
            mean += Capped(SkyRadiance(DeterministicMath.Cos(az), HorizonSine, DeterministicMath.Sin(az)));
        }

        Horizon = mean * (1.0 / 16.0);
        SolarHorizon = SideOfSun();
        AntiSolarHorizon = SkyRadiance(-_towardsX, HorizonSine, -_towardsZ);

        // Table row and column of a level path of 40 km.
        int row = AirHeight / 2;
        double column = DeterministicMath.Sqrt(40_000.0 / AirMaxM) * (AirWidth - 1);
        int o = (row * AirWidth + (int)(column + 0.5)) * 4;
        double distance = AtmosphereModel.ColumnDistance((int)(column + 0.5) / (double)(AirWidth - 1), AirMaxM);
        double through = DeterministicMath.Clamp(AirGas[o + 3], 1.0e-9, 1.0 - 1.0e-9);
        LevelExtinction = -DeterministicMath.Log(through) / distance;
        double phase = AtmosphereModel.MiePhase(0.0);
        HazeColor = new LinearRgb(
            AirGas[o] + AirHaze[o] * phase,
            AirGas[o + 1] + AirHaze[o + 1] * phase,
            AirGas[o + 2] + AirHaze[o + 2] * phase) * (1.0 / (1.0 - through));
    }

    /// <summary>Horizon 25 degrees beside the sun; the glow around the disc is in the tables.</summary>
    private LinearRgb SideOfSun() => SkyRadiance(
        _towardsX * 0.906 - _towardsZ * 0.423, HorizonSine, _towardsZ * 0.906 + _towardsX * 0.423);

    private static LinearRgb Capped(LinearRgb c) => c * DeterministicMath.Min(1.0, 2.0 / DeterministicMath.Max(c.Max, 1.0e-9));
}
