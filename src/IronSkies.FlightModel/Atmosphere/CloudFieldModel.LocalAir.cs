using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// What clouds do to the air at one place (spec 0087): wind to add to the average wind, rough air on the
/// scale of the simulator (0 … 1), and the liquid water that can freeze to an airframe.
/// </summary>
public readonly record struct LocalAir(Vec3 WindEnu, double Turbulence, double LiquidWaterGm3, double DropDiameterUm);

/// <summary>
/// Vertical air, rough air and water of the clouds. Speeds and turbulence per cloud type come from the
/// catalogue; how they spread in and around a cloud is described in
/// <c>docs/research/weather-flight-effects.md</c>.
/// </summary>
public sealed partial class CloudFieldModel
{
    private const double BaseShare = 0.6;         // of the strongest updraught, at the base of a heap
    private const double StrongestAt = 0.6;       // of the cloud height
    private const double ShellShare = -0.35;      // sinking air at the rim, as a share of the updraught
    private const double MaxShellMs = 3.0;
    private const double ShellWidth = 0.5;        // in units of the pattern
    private const double ThermalRoughness = 0.5;  // below a heap, as a share of the roughness inside
    private const double DowndraughtShare = 1.0;  // of the updraught in a storm
    private const double BubbleM = 700.0, BubbleMean = 0.45, BubbleSpread = 3.6;
    private const double OutflowMs = 12.0;        // strongest wind behind a gust front, a cell at full strength
    private const double OutflowDepthM = 1_000.0;
    private const double WaveBelowM = 1_500.0, WaveAboveM = 1_000.0;
    private const double AllLiquidAboveK = 268.15, NoLiquidBelowK = 243.15;

    /// <summary>The air at a point. <paramref name="groundM"/> is the height of the ground there.</summary>
    public LocalAir LocalAirAt(Vec3 gridPoint, double groundM, double temperatureK, double timeSec)
    {
        double z = gridPoint.Z;
        if (!double.IsFinite(z) || !TryLocate(gridPoint.X, gridPoint.Y, timeSec, out Tile tile, out Place at))
        {
            return default;
        }

        double vertical = 0.0, rough = 0.0, water = 0.0, drop = 0.0;
        for (int slot = 0; slot < Slots; slot++)
        {
            double highest = tile.HighestM[slot];
            if (highest <= 0.0 || z > highest + WaveAboveM)
            {
                continue;
            }

            // Below the base only heaps and waves matter; ask for the pattern only if there can be some.
            bool below = z < tile.LowestM[slot];
            CloudFamily family = StrongestFamily(tile, slot);
            bool heap = family == CloudFamily.Heaps, wave = family == CloudFamily.Waves;
            if (below && !heap && !(wave && z > tile.LowestM[slot] - WaveBelowM))
            {
                continue;
            }

            if (wave)
            {
                vertical += WaveLift(tile, slot, z, timeSec, in at);
            }

            if (!TryShape(tile, slot, in at, heap ? z : z - 1.0, heap ? double.MaxValue : z + 1.0,
                    heap ? -ShellWidth : 0.0, out LayerShape s))
            {
                continue;
            }

            CloudTypeSpec first = _catalog[s.Type], second = _catalog[s.SecondType];
            double topM = s.BaseM + (s.FullTopM - s.TopBumpM - s.BaseM) * Dome(s.Inside / s.Reach, s.Rim) + s.TopBumpM;
            topM = DeterministicMath.Max(topM, s.BaseM + 20.0);
            double height = (z - s.BaseM) / (topM - s.BaseM);
            double rougher = DeterministicMath.Lerp(first.Turbulence, second.Turbulence, s.SecondShare);
            double core = DeterministicMath.Clamp(2.0 * s.Inside, 0.0, 1.0);
            if (heap)
            {
                double up = Updraught(first, second, s.SecondShare, s.FullTopM - s.BaseM);
                if (core > 0.0)
                {
                    vertical += up * HeapProfile(height, z - groundM, s.BaseM - groundM) * core * Lumps(in at, slot);
                }
                else
                {
                    // Beside the cloud, over its full height.
                    double beside = (z - s.BaseM) / (s.FullTopM - s.BaseM);
                    double shell = 4.0 * -s.Inside * (ShellWidth + s.Inside) / (ShellWidth * ShellWidth)
                        * SmoothStep(0.0, 0.2, beside) * (1.0 - SmoothStep(0.7, 1.1, beside));
                    vertical += DeterministicMath.Max(ShellShare * up, -MaxShellMs) * shell;
                    rough = DeterministicMath.Max(rough, 0.5 * rougher * shell);
                }

                if (height < 0.0)
                {
                    rough = DeterministicMath.Max(rough, ThermalRoughness * rougher * core);
                }
            }

            if (height is >= 0.0 and <= 1.0 && s.Inside > 0.0)
            {
                rough = DeterministicMath.Max(rough, rougher * DeterministicMath.Lerp(0.5, 1.0, core));
                double density = DeterministicMath.Min(1.0, s.Inside * EdgeGain) * DeterministicMath.Lerp(
                    first.RelativeDensityAt(height), second.RelativeDensityAt(height), s.SecondShare);
                AddWater(first, density * (1.0 - s.SecondShare), temperatureK, ref water, ref drop);
                AddWater(second, density * s.SecondShare, temperatureK, ref water, ref drop);
            }
        }

        var wind = new Vec3(0.0, 0.0, vertical);
        for (int i = 0; i < tile.StormCount; i++)
        {
            AddStorm(in tile.Storms[i], in at, z, groundM, temperatureK, ref wind, ref rough, ref water, ref drop);
        }

        return new LocalAir(wind, rough, water, water > 0.0 ? drop / water : 0.0);
    }

    private CloudFamily StrongestFamily(Tile tile, int slot)
    {
        double most = 0.0;
        int pattern = -1;
        for (int i = slot * 8; i < slot * 8 + 8; i++)
        {
            ref readonly SlotLayer c = ref tile.Corners[i];
            if (c.Cover > most)
            {
                (most, pattern) = (c.Cover, c.Pattern);
            }
        }

        return pattern < 0 ? CloudFamily.Sheet : _patterns[pattern].Spec.Family;
    }

    // Tall clouds of a type have stronger draughts than flat ones.
    private static double Updraught(CloudTypeSpec first, CloudTypeSpec second, double secondShare, double thicknessM)
    {
        static double Of(CloudTypeSpec spec, double thicknessM) => DeterministicMath.Clamp(
            spec.UpdraughtMs.Typical * DeterministicMath.Clamp(thicknessM / spec.ThicknessM.Typical, 0.5, 1.5),
            spec.UpdraughtMs.Min, spec.UpdraughtMs.Max);

        double up = Of(first, thicknessM);
        return secondShare > 0.0 ? DeterministicMath.Lerp(up, Of(second, thicknessM), secondShare) : up;
    }

    // Several bubbles rise in one cloud, with sinking air between them.
    private double Lumps(in Place at, int slot)
    {
        double noise = CloudPattern.Noise(at.EastM / BubbleM, at.NorthM / BubbleM, _seed + 701UL + (ulong)slot);
        return DeterministicMath.Clamp(BubbleMean + BubbleSpread * noise, -1.0, 1.3);
    }

    // Share of the strongest updraught. Below the base the thermal that feeds the cloud, growing with
    // the cube root of the height above ground as in Allen 2006 (after Lenschow).
    private static double HeapProfile(double height, double aglM, double baseAglM)
    {
        if (height < 0.0)
        {
            return aglM > 0.0 && baseAglM > 0.0
                ? BaseShare * DeterministicMath.Pow(DeterministicMath.Min(aglM / baseAglM, 1.0), 1.0 / 3.0) : 0.0;
        }

        return height < StrongestAt
            ? DeterministicMath.Lerp(BaseShare, 1.0, height / StrongestAt)
            : 1.0 - SmoothStep(StrongestAt, 1.05, height);
    }

    // Air rises on the windward side of a wave cloud and sinks on the other side.
    private double WaveLift(Tile tile, int slot, double z, double timeSec, in Place at)
    {
        double windE = 0.0, windN = 0.0, cover = 0.0;
        int pattern = -1;
        for (int i = slot * 8; i < slot * 8 + 8; i++)
        {
            ref readonly SlotLayer c = ref tile.Corners[i];
            windE += c.Cover * c.WindE;
            windN += c.Cover * c.WindN;
            (cover, pattern) = c.Cover > cover ? (c.Cover, c.Pattern) : (cover, pattern);
        }

        double speed = DeterministicMath.Sqrt(windE * windE + windN * windN);
        if (pattern < 0 || speed < 1e-6)
        {
            return 0.0;
        }

        ref readonly Pattern p = ref _patterns[pattern];
        double step = 0.12 * p.CellM / speed;
        double ahead = InsideAt(slot, at.EastM + windE * step, at.NorthM + windN * step, timeSec, out double baseM, out double topM);
        double behind = InsideAt(slot, at.EastM - windE * step, at.NorthM - windN * step, timeSec, out double base2M, out double top2M);
        (baseM, topM) = topM > 0.0 ? (baseM, topM) : (base2M, top2M);
        double fade = SmoothStep(baseM - WaveBelowM, baseM, z) * (1.0 - SmoothStep(topM, topM + WaveAboveM, z));
        return p.Spec.UpdraughtMs.Typical * fade * DeterministicMath.Clamp(ahead - behind, -1.0, 1.0);
    }

    private double InsideAt(int slot, double eastM, double northM, double timeSec, out double baseM, out double topM)
    {
        (baseM, topM) = (0.0, 0.0);
        if (!TryLocate(eastM, northM, timeSec, out Tile tile, out Place at)
            || !TryShape(tile, slot, in at, double.MinValue, double.MaxValue, -1.0, out LayerShape s))
        {
            return -1.0;
        }

        (baseM, topM) = (s.BaseM, s.FullTopM);
        return DeterministicMath.Min(s.Inside, 1.0);
    }

    // Drops stay liquid well below freezing; fewer and fewer with falling temperature.
    private static void AddWater(CloudTypeSpec spec, double density, double temperatureK, ref double water, ref double drop)
    {
        if (spec.Phase == CloudPhase.Ice || density <= 0.0)
        {
            return;
        }

        double liquid = spec.WaterContentGm3 * density
            * DeterministicMath.Clamp((temperatureK - NoLiquidBelowK) / (AllLiquidAboveK - NoLiquidBelowK), 0.0, 1.0);
        water += liquid;
        drop += liquid * 2.0 * spec.EffectiveRadiusUm;
    }

    // One updraught on the side towards which the cell moves, one downdraught in the rain, and the cold
    // air that spreads from it over the ground.
    private void AddStorm(
        in StormSeed seed, in Place at, double z, double groundM, double temperatureK,
        ref Vec3 wind, ref double rough, ref double water, ref double drop)
    {
        double sinceMid = at.TimeSec - seed.MidTimeSec;
        double reach = 3.0 * seed.RadiusM;
        if (DistanceSquared(in at, seed.MidEastM + seed.WindE * sinceMid, seed.MidNorthM + seed.WindN * sinceMid) >= reach * reach)
        {
            return;
        }

        StormCell s = At(in seed, at.TimeSec);
        double agl = z - groundM;
        if (s.Strength <= 0.0 || agl <= 0.0 || s.TopM < s.BaseM + 20.0)
        {
            return;
        }

        double age = s.AgeSec / StormLifeSec;
        double rising = SmoothStep(0.0, 0.1, age) * (1.0 - SmoothStep(0.55, 0.8, age));
        double sinking = SmoothStep(0.25, 0.4, age) * (1.0 - SmoothStep(0.8, 1.0, age));
        CloudTypeSpec spec = _catalog[CloudType.Cumulonimbus];
        double strongest = spec.UpdraughtMs.Typical
            * DeterministicMath.Clamp((s.TopM - s.BaseM) / spec.ThicknessM.Typical, 0.3, 1.5);
        double height = (z - s.BaseM) / (s.TopM - s.BaseM);

        // The rain lies behind the cell, so the updraught is opposite to it.
        double upE = s.EastM - 0.8 * (s.RainEastM - s.EastM), upN = s.NorthM - 0.8 * (s.RainNorthM - s.NorthM);
        double up = Column(DistanceSquared(in at, upE, upN), 0.5 * s.RadiusM);
        double rainSquared = DistanceSquared(in at, s.RainEastM, s.RainNorthM);
        double down = Column(rainSquared, s.RainRadiusM);
        double upHeight = height < 0.0
            ? 0.5 * DeterministicMath.Max(0.0, agl / DeterministicMath.Max(s.BaseM - groundM, 1.0))
            : height < 0.5 ? 0.5 + height : 1.0 - SmoothStep(0.5, 1.05, height);
        double downHeight = height < 0.0
            ? DeterministicMath.Min(1.0, agl / DeterministicMath.Max(s.BaseM - groundM, 1.0))
            : 1.0 - SmoothStep(0.3, 0.8, height);
        double vertical = strongest * (rising * up * upHeight - DowndraughtShare * sinking * down * downHeight);

        double outE = 0.0, outN = 0.0, front = 0.0;
        if (agl < OutflowDepthM && sinking > 0.0)
        {
            double distance = DeterministicMath.Sqrt(rainSquared);
            double r = distance / s.RainRadiusM;
            front = sinking * SmoothStep(0.0, 1.0, r) * (1.0 - SmoothStep(1.2, 2.5, r)) * (1.0 - agl / OutflowDepthM);
            double push = distance > 1.0 ? OutflowMs * front / distance : 0.0;
            (outE, outN) = ((at.EastM - s.RainEastM) * push, (at.NorthM - s.RainNorthM) * push);
        }

        wind += new Vec3(outE, outN, vertical);
        double inside = 1.0 - DistanceSquared(in at, s.EastM, s.NorthM) / (s.RadiusM * s.RadiusM);
        double body = DeterministicMath.Clamp(3.0 * inside, 0.0, 1.0) * s.Strength;
        double roughHere = height is >= 0.0 and <= 1.05 ? spec.Turbulence * body : 0.0;
        double draughts = DeterministicMath.Max(rising * up, sinking * down);
        roughHere = DeterministicMath.Max(roughHere, 0.6 * DeterministicMath.Max(draughts * (height < 0.0 ? 1.0 : 0.0), front));
        rough = DeterministicMath.Max(rough, roughHere);
        if (height is >= 0.0 and <= 1.0)
        {
            AddWater(spec, body * spec.RelativeDensityAt(height), temperatureK, ref water, ref drop);
        }
    }

    // 1 in the middle of a draught, smoothly to 0 at its rim.
    private static double Column(double distanceSquared, double radiusM)
    {
        double left = 1.0 - distanceSquared / (radiusM * radiusM);
        return left > 0.0 ? left * left : 0.0;
    }
}
