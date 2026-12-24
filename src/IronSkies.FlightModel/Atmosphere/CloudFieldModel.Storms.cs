using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

public enum StormStage : byte { Growing, Mature, Dissolving }

/// <summary>One shower or thunderstorm at the asked time. Positions are game grid metres.</summary>
public readonly record struct StormCell(
    ulong Id, StormStage Stage, double AgeSec, double Strength,
    double EastM, double NorthM, double RadiusM, double BaseM, double TopM,
    double AnvilEastM, double AnvilNorthM, double AnvilRadiusM, double AnvilBaseM,
    double RainEastM, double RainNorthM, double RainRadiusM, double RainRateMmH,
    double WindEastMs, double WindNorthMs);

/// <summary>
/// Storm cells follow from the seed, the thunderstorm activity and a 32 km square, so nothing is sent
/// for them. A cell lives 80 minutes: it grows for 20, rains and carries an anvil while mature, and
/// dissolves in the last 20.
/// </summary>
public sealed partial class CloudFieldModel
{
    /// <summary>Slot number of a storm tower in <see cref="CloudColumnLayer.Slot"/>.</summary>
    public const int StormSlot = Slots;

    /// <summary>Slot number of an anvil.</summary>
    public const int AnvilSlot = Slots + 1;

    public const double StormLifeSec = 4_800.0;

    private const int MaxStormsPerTile = 24;
    private const double StormSquareM = 32_000.0;
    private const int StormLanes = 2;              // two overlapping generations
    private const double StormChance = 0.6;        // per square and lane at full activity
    private const double StormLayerActivity = 0.5;
    private const double MinStormRadiusM = 3_000.0;
    private const double MaxStormRadiusM = 8_000.0;
    private const double WidestTower = 1.35;       // in radii; it stays below the reach of the anvil
    public const double TowerRim = 0.15;          // height at the rim, as a share of the full height
    public const double TowerReach = 1.6;         // full height here, in units of TowerUnitM
    public const double TowerUnitM = 1_400.0;     // way inwards for one unit; all three also in the density shader
    private const double AnvilRadius = 1.5;        // in tower radii
    private const double AnvilShift = 0.5;
    private const double AnvilDepth = 0.2;         // part of the storm height
    private const double AnvilExtinctionPerM = 0.004; // estimate: thick ice cloud, optical depth about 5
    private const double RainRadius = 0.7;
    private const double RainShift = 0.25;         // rain falls behind the tower

    // A cell found from squares up to two away must not reach further than that.
    private const double MaxStormReachM = (AnvilRadius + AnvilShift) * MaxStormRadiusM;
    private const double MaxStormWindMs = (2.0 * StormSquareM - MaxStormReachM) / (0.5 * StormLifeSec);

    private struct StormSource
    {
        public double Activity, BaseM, TopM;
        public Vec3 SteeringWind;
    }

    private struct StormNode
    {
        private const double Epsilon = 1e-3; // keeps heights defined where the activity is zero
        public double Activity, BaseM, TopM, WindE, WindN;

        public void Add(in StormSource s, double share)
        {
            double w = share * (s.Activity + Epsilon);
            Activity += share * s.Activity;
            BaseM += w * s.BaseM;
            TopM += w * s.TopM;
        }

        public void Finish()
        {
            double inv = 1.0 / (Activity + Epsilon);
            BaseM *= inv;
            TopM *= inv;
        }

        public void SetWind(Vec3 wind)
        {
            double speed = wind.Length;
            double scale = speed > MaxStormWindMs ? MaxStormWindMs / speed : 1.0;
            (WindE, WindN) = (wind.X * scale, wind.Y * scale);
        }
    }

    // What stays constant over the life of a cell. The position belongs to the middle of its life.
    private struct StormSeed
    {
        public ulong Id;
        public double MidEastM, MidNorthM, MidTimeSec, WindE, WindN, RadiusM, BaseM, TopM, RainRateMmH;
    }

    /// <summary>
    /// Storm cells whose tower or anvil comes within a distance, unsorted. Returns their number, at
    /// most the size of <paramref name="result"/>.
    /// </summary>
    public int StormCellsNear(Vec3 gridPoint, double radiusM, double timeSec, Span<StormCell> result)
    {
        if (!_hasStorms || !gridPoint.IsFinite || !(radiusM >= 0.0) || !(DeterministicMath.Abs(timeSec) < 1e9))
        {
            return 0;
        }

        int count = 0;
        double reach = DeterministicMath.Min(radiusM, 500_000.0);
        double search = reach + MaxStormReachM + MaxStormWindMs * 0.5 * StormLifeSec;
        long west = (long)DeterministicMath.Floor((gridPoint.X - search) / StormSquareM);
        long east = (long)DeterministicMath.Floor((gridPoint.X + search) / StormSquareM);
        long south = (long)DeterministicMath.Floor((gridPoint.Y - search) / StormSquareM);
        long north = (long)DeterministicMath.Floor((gridPoint.Y + search) / StormSquareM);
        for (long sy = south; sy <= north; sy++)
        {
            for (long sx = west; sx <= east; sx++)
            {
                for (int lane = 0; lane < StormLanes && count < result.Length; lane++)
                {
                    if (!TryBirth(sx, sy, lane, timeSec, out StormSeed seed))
                    {
                        continue;
                    }

                    StormCell cell = At(in seed, timeSec);
                    double de = cell.EastM - gridPoint.X, dn = cell.NorthM - gridPoint.Y;
                    double limit = reach + (AnvilRadius + AnvilShift) * cell.RadiusM;
                    if (cell.Strength > 0.0 && de * de + dn * dn <= limit * limit)
                    {
                        result[count++] = cell;
                    }
                }
            }
        }

        return count;
    }

    private StormSource CreateStormSource(
        ReadOnlySpan<CloudLayerSpec> layers, ReadOnlySpan<CloudType> types, double activity, Vec3 steering)
    {
        CloudTypeSpec typical = _catalog[CloudType.Cumulonimbus];
        double bas = double.MaxValue, top = 0.0;
        for (int i = 0; i < layers.Length; i++)
        {
            if (CloudTypes.IsStorm(types[i]))
            {
                bas = DeterministicMath.Min(bas, layers[i].BaseMslM);
                top = DeterministicMath.Max(top, layers[i].TopMslM);
            }
        }

        if (top > 0.0)
        {
            // Old files mark a storm layer without giving any thunderstorm activity.
            activity = DeterministicMath.Max(activity, StormLayerActivity);
        }
        else
        {
            bas = typical.BaseM.Typical;
            top = bas + typical.ThicknessM.Typical;
        }

        // The layer of an old file is the average cloud mass. A single cell reaches at least the
        // smallest height at which a cumulonimbus exists.
        top = DeterministicMath.Max(top, bas + typical.ThicknessM.Min);
        return new StormSource { Activity = activity, BaseM = bas, TopM = top, SteeringWind = steering };
    }

    private bool TryBirth(long squareX, long squareY, int lane, double timeSec, out StormSeed cell)
    {
        // Each square has its own clock, or all storms would be born together. Whole time steps keep a
        // birth out of the middle of a step.
        double phase = CloudPattern.Hash(squareX, squareY, _seed + 999UL) % (ulong)(StormLifeSec / NodeSec) * NodeSec;
        long generation = (long)DeterministicMath.Floor((timeSec + phase) / StormLifeSec + 0.5 * lane);
        ulong h = CloudPattern.Hash(squareX, squareY, _seed + 1_000UL + (ulong)(generation * StormLanes + lane));
        cell = default;
        double chance = Part(h, 32);
        if (chance >= StormChance)
        {
            return false;
        }

        double east = (squareX + Part(h, 0)) * StormSquareM;
        double north = (squareY + Part(h, 16)) * StormSquareM;
        double midTime = (generation + 0.5 - 0.5 * lane) * StormLifeSec - phase;

        // NodeSec divides half a life and the phase, so the node lies exactly at mid-life.
        int node = GetNode(
            (long)DeterministicMath.Floor(east / NodeM + 0.5), (long)DeterministicMath.Floor(north / NodeM + 0.5),
            (long)DeterministicMath.Floor(midTime / NodeSec + 0.5));
        ref readonly StormNode weather = ref _stormNodes[node];
        if (chance >= weather.Activity * StormChance)
        {
            return false;
        }

        ulong h2 = CloudPattern.Hash(squareX, squareY, h);
        double size = Part(h, 48);
        CloudValueRange rain = _catalog[CloudType.Cumulonimbus].RainRateMmH;
        cell = new StormSeed
        {
            Id = h,
            MidEastM = east,
            MidNorthM = north,
            MidTimeSec = midTime,
            WindE = weather.WindE,
            WindN = weather.WindN,
            RadiusM = MinStormRadiusM + (MaxStormRadiusM - MinStormRadiusM) * size,
            BaseM = weather.BaseM,
            TopM = weather.BaseM + (weather.TopM - weather.BaseM) * (0.8 + 0.2 * size + 0.15 * Part(h2, 0)),
            RainRateMmH = rain.Min + (rain.Typical - rain.Min) * 2.0 * Part(h2, 16) * weather.Activity,
        };
        return true;
    }

    private static double Part(ulong hash, int shift) => ((hash >> shift) & 0xFFFF) / 65536.0;

    private void CollectStorms(Tile tile)
    {
        tile.StormCount = 0;
        tile.StormLowestM = double.MaxValue;
        tile.StormHighestM = 0.0;
        if (!_hasStorms)
        {
            return;
        }

        double east = (tile.X + 0.5) * NodeM, north = (tile.Y + 0.5) * NodeM, time = (tile.T + 0.5) * NodeSec;
        long squareX = (long)DeterministicMath.Floor(east / StormSquareM);
        long squareY = (long)DeterministicMath.Floor(north / StormSquareM);
        for (int dy = -2; dy <= 2; dy++)
        {
            for (int dx = -2; dx <= 2; dx++)
            {
                for (int lane = 0; lane < StormLanes; lane++)
                {
                    if (!TryBirth(squareX + dx, squareY + dy, lane, time, out StormSeed s))
                    {
                        continue;
                    }

                    double age = time - s.MidTimeSec;
                    double margin = (AnvilRadius + AnvilShift) * s.RadiusM + 0.5 * NodeM + 0.5 * NodeSec * MaxStormWindMs;
                    if (DeterministicMath.Abs(s.MidEastM + s.WindE * age - east) < margin
                        && DeterministicMath.Abs(s.MidNorthM + s.WindN * age - north) < margin
                        && tile.StormCount < MaxStormsPerTile)
                    {
                        tile.Storms[tile.StormCount++] = s;
                        tile.StormLowestM = DeterministicMath.Min(tile.StormLowestM, s.BaseM);
                        tile.StormHighestM = DeterministicMath.Max(tile.StormHighestM, s.TopM);
                    }
                }
            }
        }
    }

    private static StormCell At(in StormSeed s, double timeSec)
    {
        double sinceMid = timeSec - s.MidTimeSec;
        double age = sinceMid / StormLifeSec + 0.5;
        double strength = DeterministicMath.Clamp(4.0 * DeterministicMath.Min(age, 1.0 - age), 0.0, 1.0);

        // The tower rises with the first quarter and sinks only a little at the end. The anvil appears
        // when the tower is up and outlives the rain.
        double grown = SmoothStep(0.0, 0.25, age) * (1.0 - 0.3 * SmoothStep(0.75, 1.0, age));
        double anvil = SmoothStep(0.2, 0.45, age) * (1.0 - SmoothStep(0.9, 1.0, age));
        double rain = SmoothStep(0.2, 0.35, age) * (1.0 - SmoothStep(0.7, 0.9, age));
        double east = s.MidEastM + s.WindE * sinceMid, north = s.MidNorthM + s.WindN * sinceMid;
        double speed = DeterministicMath.Sqrt(s.WindE * s.WindE + s.WindN * s.WindN);
        double dirE = speed > 0.1 ? s.WindE / speed : 0.0, dirN = speed > 0.1 ? s.WindN / speed : 0.0;
        double top = s.BaseM + (s.TopM - s.BaseM) * grown;
        return new StormCell(
            s.Id, age < 0.25 ? StormStage.Growing : age < 0.75 ? StormStage.Mature : StormStage.Dissolving,
            age * StormLifeSec, strength,
            east, north, s.RadiusM, s.BaseM, top,
            east + dirE * AnvilShift * s.RadiusM * anvil, north + dirN * AnvilShift * s.RadiusM * anvil,
            AnvilRadius * s.RadiusM * anvil, top - AnvilDepth * (top - s.BaseM),
            east - dirE * RainShift * s.RadiusM, north - dirN * RainShift * s.RadiusM,
            RainRadius * s.RadiusM, s.RainRateMmH * rain,
            s.WindE, s.WindN);
    }

    // Way from the rim of a tower inwards in 2 * TowerUnitM, negative outside. A tower is not round: several
    // turrets stand side by side and only the middle ones reach the top, until the anvil spreads over all of
    // them. It has to be a true distance: where it rises faster, the picture leaves no room for the slope and
    // the heads of the cloud, and draws a plain wall.
    private static double InsideTower(in StormCell s, in Place at, out double height)
    {
        height = 1.0;
        double x = (at.EastM - s.EastM) / s.RadiusM, y = (at.NorthM - s.NorthM) / s.RadiusM;
        double limit = WidestTower + TowerUnitM / s.RadiusM;
        if (x * x + y * y > limit * limit)
        {
            return -1.0;
        }

        // A value divided by its slope is about the distance to where it is zero.
        const double Step = 0.05;
        double left = LeftToRim(x, y, s.Id);
        double slopeX = (LeftToRim(x + Step, y, s.Id) - left) / Step, slopeY = (LeftToRim(x, y + Step, s.Id) - left) / Step;
        double slope = DeterministicMath.Sqrt(slopeX * slopeX + slopeY * slopeY);
        double inside = left * s.RadiusM / (DeterministicMath.Max(1.0, slope) * 2.0 * TowerUnitM);
        double anvil = DeterministicMath.Min(1.0, 4.0 * s.AnvilRadiusM / (AnvilRadius * s.RadiusM));
        double turret = 0.70 + 0.30 * Unit(CloudPattern.Noise(2.2 * x, 2.2 * y, s.Id + 13UL));
        height = DeterministicMath.Lerp(turret, 1.0, DeterministicMath.Max(anvil, SmoothStep(0.35, 0.80, inside)));
        return inside;
    }

    // How much wider the tower is in this direction than the place is away from its middle, in radii.
    private static double LeftToRim(double x, double y, ulong id)
    {
        double width = 1.0 + 0.65 * CloudPattern.Noise(1.3 * x, 1.3 * y, id + 11UL)
            + 0.12 * CloudPattern.Noise(2.9 * x, 2.9 * y, id + 12UL);
        return DeterministicMath.Clamp(width, 0.6, WidestTower) - DeterministicMath.Sqrt(x * x + y * y);
    }

    // The densest tower and the densest anvil above a place.
    private void SampleStorms(Tile tile, in Place at, out CloudColumnLayer tower, out CloudColumnLayer anvil)
    {
        tower = anvil = default;
        for (int i = 0; i < tile.StormCount; i++)
        {
            ref readonly StormSeed seed = ref tile.Storms[i];
            double sinceMid = at.TimeSec - seed.MidTimeSec;
            double reach = (AnvilRadius + AnvilShift) * seed.RadiusM;
            if (DistanceSquared(in at, seed.MidEastM + seed.WindE * sinceMid, seed.MidNorthM + seed.WindN * sinceMid) >= reach * reach)
            {
                continue;
            }

            StormCell s = At(in seed, at.TimeSec);
            double inside = InsideTower(in s, in at, out double height);
            if (inside > 0.0 && s.Strength > 0.0 && s.TopM > s.BaseM + 20.0)
            {
                CloudColumnLayer layer = CreateLayer(
                    StormSlot, CloudType.Cumulonimbus, CloudType.Cumulonimbus, 0.0, s.BaseM,
                    s.BaseM + (s.TopM - s.BaseM) * height * (TowerRim + (1.0 - TowerRim) * DeterministicMath.Min(1.0, 2.0 * inside / TowerReach)),
                    _catalog[CloudType.Cumulonimbus].ExtinctionPerM * s.Strength * DeterministicMath.Min(1.0, 3.0 * inside));
                tower = layer.OpticalDepth > tower.OpticalDepth ? layer : tower;
            }

            if (s.AnvilRadiusM < 1.0)
            {
                continue;
            }

            double under = 1.0 - DistanceSquared(in at, s.AnvilEastM, s.AnvilNorthM) / (s.AnvilRadiusM * s.AnvilRadiusM);
            if (under > 0.0)
            {
                CloudColumnLayer layer = CreateLayer(
                    AnvilSlot, CloudType.CumulonimbusIncus, CloudType.CumulonimbusIncus, 0.0, s.AnvilBaseM, s.TopM,
                    AnvilExtinctionPerM * DeterministicMath.Min(1.0, 2.0 * under));
                anvil = layer.OpticalDepth > anvil.OpticalDepth ? layer : anvil;
            }
        }
    }

    // The storm cells around a place as shapes, also a little outside of them.
    private int AddStormShapes(Tile tile, in Place at, Span<CloudShape> result, int count)
    {
        CloudShape tower = new(StormSlot, CloudType.Cumulonimbus, -1.0, 0.0, 0.0);
        CloudShape anvil = new(AnvilSlot, CloudType.CumulonimbusIncus, -1.0, 0.0, 0.0);
        for (int i = 0; i < tile.StormCount; i++)
        {
            StormCell s = At(in tile.Storms[i], at.TimeSec);
            double inside = 2.0 * InsideTower(in s, in at, out double height);
            inside = inside > 0.0 ? s.Strength * DeterministicMath.Min(inside, HeapReach) : inside;
            if (inside > tower.Inside && s.TopM > s.BaseM + 20.0)
            {
                tower = tower with { Inside = inside, BaseM = s.BaseM, TopM = s.BaseM + (s.TopM - s.BaseM) * height };
            }

            if (s.AnvilRadiusM > 1.0)
            {
                double under = 2.0 * (1.0 - DistanceSquared(in at, s.AnvilEastM, s.AnvilNorthM)
                    / (s.AnvilRadiusM * s.AnvilRadiusM));
                if (under > anvil.Inside)
                {
                    anvil = anvil with { Inside = under, BaseM = s.AnvilBaseM, TopM = s.TopM };
                }
            }
        }

        if (tower.Inside > -1.0)
        {
            result[count++] = tower;
        }

        if (anvil.Inside > -1.0)
        {
            result[count++] = anvil;
        }

        return count;
    }

    private static double DistanceSquared(in Place at, double eastM, double northM)
    {
        double de = at.EastM - eastM, dn = at.NorthM - northM;
        return de * de + dn * dn;
    }

    private static double SmoothStep(double from, double to, double value)
    {
        double t = DeterministicMath.Clamp((value - from) / (to - from), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}
