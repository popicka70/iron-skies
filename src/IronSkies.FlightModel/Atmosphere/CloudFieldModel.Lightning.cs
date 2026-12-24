using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>One flash of a storm cell. Place in game grid metres; the same on every computer.</summary>
/// <param name="HeightM">Height above the sea of the middle of the channel inside the cloud.</param>
/// <param name="Strokes">Number of return strokes, 1 to 5.</param>
public readonly record struct LightningStrike(
    ulong Id, double TimeSec, double EastM, double NorthM, double HeightM, double CloudBaseM, double Power,
    int Strokes, bool ToGround)
{
    public const double SpeedOfSoundMs = 340.0;
    public const double DurationSec = 0.7;

    private const double StrokeGapSec = 0.065;
    private const double StrokeFadeSec = 0.028;

    /// <summary>
    /// Light at a time after the start, 0 to about 1. With <paramref name="calm"/> one soft pulse for
    /// people who are sensitive to flashes.
    /// </summary>
    public double LightAt(double timeSec, bool calm)
    {
        double since = timeSec - TimeSec;
        if (since < 0.0 || since > DurationSec)
        {
            return 0.0;
        }

        if (calm)
        {
            double pulse = since < 0.25 ? since / 0.25 : (DurationSec - since) / (DurationSec - 0.25);
            return 0.12 * Power * pulse * pulse * (3.0 - 2.0 * pulse);
        }

        double light = 0.0;
        for (int i = 0; i < Strokes; i++)
        {
            double age = since - i * StrokeGapSec * (1.0 + 0.35 * ((Id >> (8 * i)) & 3UL));
            double strength = i == 0 ? 1.0 : 0.45 + 0.15 * ((Id >> (8 * i + 2)) & 3UL);
            light += age >= 0.0 ? strength * DeterministicMath.Exp(-age / StrokeFadeSec) : 0.0;
        }

        // The channel glows on between the strokes.
        return Power * DeterministicMath.Min(1.0, light + 0.10 * (1.0 - since / DurationSec));
    }

    /// <summary>Distance to the nearest part of the channel; the sound of it arrives first.</summary>
    public double DistanceM(Vec3 gridPoint)
    {
        double low = ToGround ? 0.0 : HeightM - 500.0;
        double up = gridPoint.Z - DeterministicMath.Clamp(gridPoint.Z, low, HeightM + 500.0);
        double east = gridPoint.X - EastM, north = gridPoint.Y - NorthM;
        return DeterministicMath.Sqrt(east * east + north * north + up * up);
    }
}

/// <summary>
/// Lightning (spec 0086) follows from the storm cells and the time, so all players see the same flash
/// and nothing is sent for it. A flash every 60 / (rate) seconds on average; the rate grows with the rain.
/// </summary>
public sealed partial class CloudFieldModel
{
    /// <summary>A cell can flash once in this time.</summary>
    public const double LightningSlotSec = 4.0;

    private const double FlashesPerMinutePerMmH = 0.25; // estimate: 15 mm/h gives 4 per minute
    private const double GroundShare = 0.25;            // most flashes stay in the cloud
    private const int MaxLightningCells = 48;

    /// <summary>
    /// Flashes that start in one time slot (time / <see cref="LightningSlotSec"/>) around a place, unsorted.
    /// </summary>
    public int LightningIn(long slot, Vec3 gridPoint, double radiusM, Span<LightningStrike> result)
    {
        Span<StormCell> cells = stackalloc StormCell[MaxLightningCells];
        double middle = (slot + 0.5) * LightningSlotSec;
        int found = StormCellsNear(gridPoint, radiusM, middle, cells);
        int count = 0;
        for (int i = 0; i < found && count < result.Length; i++)
        {
            ref readonly StormCell c = ref cells[i];
            ulong h = CloudPattern.Hash(slot, 0x4C49L, c.Id);
            double chance = FlashesPerMinutePerMmH * c.RainRateMmH * c.Strength * LightningSlotSec / 60.0;
            if (Share(h) >= chance || c.TopM - c.BaseM < 3_000.0)
            {
                continue;
            }

            ulong place = CloudPattern.Hash(slot, 1L, c.Id), kind = CloudPattern.Hash(slot, 2L, c.Id);
            bool ground = Share(kind) < GroundShare;
            double angle = 2.0 * DeterministicMath.Pi * Share(place);
            double off = 0.55 * c.RadiusM * DeterministicMath.Sqrt(Share(place * 0x9E3779B97F4A7C15UL));
            double height = Share(kind * 0x9E3779B97F4A7C15UL) * (ground ? 0.25 : 0.5) + 0.15;
            result[count++] = new LightningStrike(
                kind, (slot + 0.9 * Share(h * 0x9E3779B97F4A7C15UL)) * LightningSlotSec,
                (ground ? c.RainEastM : c.EastM) + off * DeterministicMath.Sin(angle),
                (ground ? c.RainNorthM : c.NorthM) + off * DeterministicMath.Cos(angle),
                c.BaseM + height * (c.TopM - c.BaseM), c.BaseM,
                0.45 + 0.55 * Share(place * 0xBF58476D1CE4E5B9UL), 1 + (int)(kind % 5UL), ground);
        }

        return count;

        static double Share(ulong hash) => (hash >> 11) * (1.0 / (1UL << 53));
    }
}
