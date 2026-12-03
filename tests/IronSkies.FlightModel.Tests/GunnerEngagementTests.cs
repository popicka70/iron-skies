using System.Text;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0011 S2 goal 5: the headless engagement. A B-17G flies level at 7,000 m and
/// 70 m/s (kinematic, so the gunner scenario is isolated from the FDM); a fighter makes a
/// curve-of-pursuit attack at the type's attack speed (150 m/s) from 6 o'clock high and
/// from 12 o'clock level. The per-mount numbers (target-acquired time, rounds fired, rounds
/// in the closest 1,000 m, hits, hits per 1,000 rounds, fighter damage) are printed and
/// checked; the skill levels are compared (veteran ~2x average, novice ~1/2); determinism
/// (two runs bit-for-bit), zero allocation per tick, the arc gate (a fighter in a blocked
/// sector is never fired at) and the friendly-fire gate (a wingman in the line of fire
/// blocks the burst) are checked. Every number is measured on this branch.
///
/// <para>Accuracy (rework): the gunner's projectile direction carries three independent
/// error sources (aim steadiness, lead-estimation error, gun dispersion; see
/// <see cref="GunnerSystem"/>), so the hit rate is the operational WWII few-per-1,000, not
/// the near-100 % of a perfect lead. The level fighter breaks away at <see cref="BreakRange"/>
/// instead of flying through the bomber (a real fighter extends after its pass), so the
/// closest 1,000 m is a firing envelope, not a 0 m fly-through.</para>
/// </summary>
public sealed class GunnerEngagementTests
{
    private const double Dt = 1.0 / 240.0;
    private const double AttackSpeed = 150.0;   // fighter attack speed (m/s), ~540 km/h
    private const double WindowRange = 1000.0;   // "closest 1,000 m of the attack"
    private const double HitRadius = 5.0;        // rounds within 5 m count as hits
    private const double BreakRange = 300.0;     // level fighter breaks away at this range (no fly-through)

    private sealed class RoundTrack
    {
        public double MinDist = double.MaxValue;
        public bool InWindow;
        public bool Hit;
        public int Mount;
    }

    private sealed class MountStat
    {
        public double AcquiredTime = -1.0;
        public int RoundsFired;
        public int RoundsInWindow;
        public int Hits;
    }

    private sealed class Engagement
    {
        public MountStat[] Mounts = Array.Empty<MountStat>();
        public double FighterDamage;
        public double FighterHealthMin;
        public int TotalRounds;
        public double Elapsed;
        public double GlobalMinDist = double.MaxValue;
    }

    private static GunMountDefinition[] B17Mounts() =>
        GunnerLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "b17g"));

    private static DamageTarget Fighter(Vec3 position, Vec3 velocity) => new()
    {
        Position = position,
        Velocity = velocity,
        Radius = 5.0,
        MaxHealth = 10000.0,
        Health = 10000.0,
        Static = false,
    };

    /// <summary>
    /// Runs one engagement. <paramref name="sixOclockHigh"/> starts the fighter 2,000 m
    /// behind and 500 m above (6 o'clock high); otherwise 2,000 m ahead and level
    /// (12 o'clock). The fighter flies a pure-pursuit curve at <see cref="AttackSpeed"/>; in
    /// the level attack it breaks away at <see cref="BreakRange"/> (attack-and-extend) so it
    /// does not fly through the bomber.
    /// </summary>
    private static Engagement Run(
        GunnerSkill skill, bool sixOclockHigh, int seconds = 60,
        GunnerFriend? friend = null, Vec3? friendOffset = null, bool recordProjectiles = true)
    {
        GunMountDefinition[] mounts = B17Mounts();
        var gunner = new GunnerSystem(mounts, 0x5EED1234UL) { Skill = skill };

        // B-17 level at 7,000 m, 70 m/s along +X (east); the gunner only needs pose/velocity.
        // Body frame is +X forward, +Y right, +Z down; the world is +Z up, so the level
        // orientation is a 180 deg rotation about X (body +Z down maps to world -Z). Using it
        // (not identity) keeps the gunner's elevation sign correct (positive = up), which the
        // asymmetric tail arc needs.
        Vec3 b17 = new Vec3(0.0, 0.0, 7000.0);
        Vec3 b17Vel = new Vec3(70.0, 0.0, 0.0);
        Quat level = Quat.FromAxisAngle(Vec3.UnitX, DeterministicMath.Pi);

        Vec3 start = sixOclockHigh
            ? b17 + new Vec3(-2000.0, 0.0, 500.0)
            : b17 + new Vec3(2000.0, 0.0, 0.0);
        Vec3 toB = (b17 - start).NormalizedOrZero();
        DamageTarget fighter = Fighter(start, toB * AttackSpeed);
        gunner.AddTarget(fighter);
        if (friend is not null)
        {
            gunner.AddFriend(friend);
        }

        var rounds = new Dictionary<int, RoundTrack>();
        MountStat[] stats = new MountStat[mounts.Length];
        for (int i = 0; i < stats.Length; i++)
        {
            stats[i] = new MountStat();
        }

        bool broke = false;
        Vec3 breakDir = Vec3.Zero;
        double healthMin = fighter.Health;
        double globalMin = double.MaxValue;
        int ticks = seconds * 240;
        for (int tick = 0; tick < ticks; tick++)
        {
            // Register every round in flight and mark whether it was fired while the
            // fighter was in the closest 1,000 m (its first sample is at the muzzle).
            if (recordProjectiles)
            {
                double range = (fighter.Position - b17).Length;
                int active = gunner.ActiveProjectileCount;
                for (int p = 0; p < active; p++)
                {
                    int id = gunner.ProjectileIdAt(p);
                    if (!rounds.TryGetValue(id, out RoundTrack? rt))
                    {
                        rt = new RoundTrack { Mount = gunner.ProjectileMountAt(p), InWindow = range <= WindowRange };
                        rounds[id] = rt;
                    }

                    double d = (gunner.ProjectilePositionAt(p) - fighter.Position).Length;
                    if (d < globalMin)
                    {
                        globalMin = d;
                    }
                }
            }

            for (int m = 0; m < mounts.Length; m++)
            {
                if (stats[m].AcquiredTime < 0.0 && gunner.MountTargetIndex(m) >= 0)
                {
                    stats[m].AcquiredTime = tick * Dt;
                }
            }

            // Curve-of-pursuit: turn the fighter's heading toward the B-17 at a bounded (gentle)
            // rate. A real fighter does not fly through the bomber: once the level fighter has
            // closed to BreakRange it breaks away and extends (attack-and-extend), so the level
            // attack has no 0 m fly-through (which would make the close-range hit fraction ~1).
            double rangeNow = (fighter.Position - b17).Length;
            if (!sixOclockHigh && !broke && rangeNow <= BreakRange)
            {
                broke = true;
                breakDir = (fighter.Position - b17).NormalizedOrZero();
            }

            if (broke)
            {
                fighter.Velocity = breakDir * AttackSpeed;
            }
            else
            {
                Vec3 toTarget = b17 - fighter.Position;
                double desired = DeterministicMath.Atan2(toTarget.X, toTarget.Y);
                double current = DeterministicMath.Atan2(fighter.Velocity.X, fighter.Velocity.Y);
                double diff = NormalizeDeg(RadiansToDeg(desired - current));
                double turn = DeterministicMath.Clamp(diff, -1.0, 1.0) * DeterministicMath.DegToRad * Dt;
                current += turn;
                fighter.Velocity = new Vec3(DeterministicMath.Sin(current), DeterministicMath.Cos(current), 0.0) * AttackSpeed;
            }

            fighter.Position += fighter.Velocity * Dt;

            if (friend is not null && friendOffset is { } off)
            {
                friend.Position = b17 + off;
            }

            gunner.Step(level, b17, b17Vel, FlatGround.Instance, Dt);

            // A hit event means a round reached the fighter (first contact at the 5 m
            // radius), i.e. a round within 5 m. Attribute it to the round's mount.
            for (int h = 0; h < gunner.HitCount; h++)
            {
                int id = gunner.HitRoundId(h);
                if (rounds.TryGetValue(id, out RoundTrack? rt))
                {
                    rt.Hit = true;
                }
            }

            if (fighter.Health < healthMin)
            {
                healthMin = fighter.Health;
            }

            b17 += b17Vel * Dt;
        }

        int total = 0;
        foreach (RoundTrack rt in rounds.Values)
        {
            if (rt.Mount >= 0 && rt.Mount < stats.Length)
            {
                stats[rt.Mount].RoundsFired++;
            }

            if (rt.InWindow && rt.Mount >= 0 && rt.Mount < stats.Length)
            {
                stats[rt.Mount].RoundsInWindow++;
                if (rt.Hit)
                {
                    stats[rt.Mount].Hits++;
                }
            }

            total++;
        }

        return new Engagement
        {
            Mounts = stats,
            FighterDamage = fighter.MaxHealth - fighter.Health,
            FighterHealthMin = healthMin,
            TotalRounds = total,
            Elapsed = ticks * Dt,
            GlobalMinDist = globalMin,
        };
    }

    private static string Table(Engagement e, string title)
    {
        var sb = new StringBuilder();
        sb.AppendLine(title);
        sb.AppendLine("mount      acquired  rounds  inWindow  hits  per1000");
        for (int i = 0; i < e.Mounts.Length; i++)
        {
            MountStat s = e.Mounts[i];
            double per1000 = s.RoundsInWindow > 0 ? 1000.0 * s.Hits / s.RoundsInWindow : 0.0;
            sb.AppendLine($"{B17Mounts()[i].Name,-10} {s.AcquiredTime,8:F2}  {s.RoundsFired,6}  {s.RoundsInWindow,8}  {s.Hits,4}  {per1000,7:F1}");
        }

        sb.AppendLine($"rounds={e.TotalRounds} fighterDamage={e.FighterDamage:F1} fighterHealthMin={e.FighterHealthMin:F1} globalMinDist={e.GlobalMinDist:F3}");
        return sb.ToString();
    }

    private static int TotalHits(Engagement e)
    {
        int h = 0;
        for (int i = 0; i < e.Mounts.Length; i++)
        {
            h += e.Mounts[i].Hits;
        }

        return h;
    }

    private static int TotalInWindow(Engagement e)
    {
        int w = 0;
        for (int i = 0; i < e.Mounts.Length; i++)
        {
            w += e.Mounts[i].RoundsInWindow;
        }

        return w;
    }

    private static double Per1000(Engagement e)
    {
        int w = TotalInWindow(e);
        return w > 0 ? 1000.0 * TotalHits(e) / w : 0.0;
    }

    // --- goal 5: per-mount numbers, both attack geometries -------------------

    [Fact]
    public void B17_Engagement_6OclockHigh_ReportsPerMountNumbers()
    {
        Engagement e = Run(GunnerSkill.Average, sixOclockHigh: true);
        Console.WriteLine(Table(e, "B-17G vs 6 o'clock high (Average)"));
        AssertEngagement(e);
    }

    [Fact]
    public void B17_Engagement_12OclockLevel_ReportsPerMountNumbers()
    {
        Engagement e = Run(GunnerSkill.Average, sixOclockHigh: false);
        Console.WriteLine(Table(e, "B-17G vs 12 o'clock level (Average)"));
        AssertEngagement(e);
    }

    private static void AssertEngagement(Engagement e)
    {
        int acquired = 0;
        int inWindow = 0;
        int hits = 0;
        for (int i = 0; i < e.Mounts.Length; i++)
        {
            if (e.Mounts[i].AcquiredTime >= 0.0)
            {
                acquired++;
            }

            inWindow += e.Mounts[i].RoundsInWindow;
            hits += e.Mounts[i].Hits;
        }

        Assert.True(acquired > 0, "at least one mount must acquire the fighter");
        Assert.True(inWindow > 0, "some rounds must be fired in the closest 1,000 m");
        Assert.True(hits > 0, "some rounds must land within 5 m of the fighter");
        Assert.True(e.FighterDamage > 0.0, "the fighter must take damage");
        // The fighter must usually survive one pass with some damage (not be swatted in one go).
        Assert.True(e.FighterHealthMin > 0.0, "the fighter must survive the pass");
    }

    // --- goal 5: the tail turret fires at the 6 o'clock-high attack ----------

    [Fact]
    public void B17_TailMount_FiresAtThe6OclockHighAttack()
    {
        // The tail is the one mount that can reach a 6-o'clock-high fighter; it must fire in
        // the closest 1,000 m (round-1 fired 0 there because the tail elevation was too low).
        Engagement e = Run(GunnerSkill.Average, sixOclockHigh: true);
        int tail = -1;
        for (int i = 0; i < e.Mounts.Length; i++)
        {
            if (B17Mounts()[i].Name == "tail")
            {
                tail = i;
            }
        }

        Assert.True(tail >= 0, "the B-17G must have a tail mount");
        Console.WriteLine(Table(e, "B-17G vs 6 o'clock high (Average) — tail check"));
        Assert.True(e.Mounts[tail].RoundsInWindow > 0,
            $"the tail mount must fire in the closest 1,000 m of the 6 o'clock-high attack "
            + $"(fired {e.Mounts[tail].RoundsInWindow} in window)");
    }

    // --- goal 5: skill levels compared ---------------------------------------

    [Fact]
    public void B17_Engagement_SkillLevels_AreOrdered()
    {
        Engagement novice = Run(GunnerSkill.Novice, sixOclockHigh: false);
        Engagement average = Run(GunnerSkill.Average, sixOclockHigh: false);
        Engagement veteran = Run(GunnerSkill.Veteran, sixOclockHigh: false);
        Console.WriteLine(Table(novice, "Novice"));
        Console.WriteLine(Table(average, "Average"));
        Console.WriteLine(Table(veteran, "Veteran"));

        // A better gunner lands more hits (the seeded noise is the only difference, so the
        // ordering is by construction; allow equality). The per-1,000 rate is the accuracy
        // measure: veteran ~2x average, novice ~1/2 average (operational WWII range).
        double n = Per1000(novice), a = Per1000(average), v = Per1000(veteran);
        Console.WriteLine($"per1000: novice={n:F1} average={a:F1} veteran={v:F1}");
        Assert.True(v >= a, $"veteran per1000 {v:F1} must be >= average {a:F1}");
        Assert.True(a >= n, $"average per1000 {a:F1} must be >= novice {n:F1}");
        // veteran about twice the average, novice about half (loose bounds for the seeded draw).
        Assert.True(v >= 1.5 * a, $"veteran {v:F1} should be >= 1.5x average {a:F1}");
        Assert.True(n <= 0.75 * a, $"novice {n:F1} should be <= 0.75x average {a:F1}");
    }

    // --- goal 5: accuracy is in the operational range ------------------------

    [Fact]
    public void B17_Engagement_AccuracyIsInOperationalRange()
    {
        // Average-skill gunner: a few hits per 1,000 rounds (the 1943 Eglin AAF tests measured
        // ~0.5 % for aimed fire; a few per 1,000 is a few per cent or less). Both attacks.
        double level = Per1000(Run(GunnerSkill.Average, sixOclockHigh: false));
        double high = Per1000(Run(GunnerSkill.Average, sixOclockHigh: true));
        Console.WriteLine($"average per1000: level={level:F1} high={high:F1}");
        Assert.True(level >= 3.0 && level <= 25.0, $"level {level:F1} must be 3..25 per 1000");
        Assert.True(high >= 3.0 && high <= 25.0, $"high {high:F1} must be 3..25 per 1000");
    }

    // --- goal 5: determinism -------------------------------------------------

    [Fact]
    public void B17_Engagement_IsDeterministic()
    {
        Engagement a = Run(GunnerSkill.Veteran, sixOclockHigh: true);
        Engagement b = Run(GunnerSkill.Veteran, sixOclockHigh: true);
        Assert.Equal(a.FighterDamage, b.FighterDamage, 1e-9);
        Assert.Equal(a.FighterHealthMin, b.FighterHealthMin, 1e-9);
        Assert.Equal(a.TotalRounds, b.TotalRounds);
        for (int i = 0; i < a.Mounts.Length; i++)
        {
            Assert.Equal(a.Mounts[i].AcquiredTime, b.Mounts[i].AcquiredTime, 1e-12);
            Assert.Equal(a.Mounts[i].RoundsFired, b.Mounts[i].RoundsFired);
            Assert.Equal(a.Mounts[i].RoundsInWindow, b.Mounts[i].RoundsInWindow);
            Assert.Equal(a.Mounts[i].Hits, b.Mounts[i].Hits);
        }
    }

    // --- goal 5: zero allocation per tick ------------------------------------

    [Fact]
    public void B17_Engagement_StepDoesNotAllocate()
    {
        GunMountDefinition[] mounts = B17Mounts();
        var gunner = new GunnerSystem(mounts, 0x5EED1234UL) { Skill = GunnerSkill.Veteran };
        Vec3 b17 = new Vec3(0.0, 0.0, 7000.0);
        Vec3 b17Vel = new Vec3(70.0, 0.0, 0.0);
        Quat level = Quat.FromAxisAngle(Vec3.UnitX, DeterministicMath.Pi);
        DamageTarget fighter = Fighter(new Vec3(1500.0, 0.0, 7000.0), new Vec3(-150.0, 0.0, 0.0));
        gunner.AddTarget(fighter);

        for (int i = 0; i < 5_000; i++)
        {
            gunner.Step(level, b17, b17Vel, FlatGround.Instance, Dt);
        }

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 10_000; i++)
        {
            gunner.Step(level, b17, b17Vel, FlatGround.Instance, Dt);
        }

        long allocated = GC.GetAllocatedBytesForCurrentThread() - before;
        Assert.True(allocated == 0, $"gunner Step allocated {allocated} bytes over 10 000 ticks");
    }

    // --- goal 5: arc gate (a fighter in a blocked sector is never fired at) ---

    [Fact]
    public void B17_TopTurret_NeverFiresThroughTheWing()
    {
        // Use only the B-17 top turret (it cannot fire down through the wing/fuselage).
        GunMountDefinition top = B17Mounts().First(m => m.Name == "top");
        var gunner = new GunnerSystem(new[] { top }, 7);
        // Fighter directly below the B-17 (inside the top turret's down occlusion cone).
        gunner.AddTarget(Fighter(new Vec3(0.0, 0.0, 6900.0), new Vec3(0.0, 50.0, 0.0)));

        for (int i = 0; i < 240 * 5; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.Equal(400, gunner.MountAmmo(0));  // the top turret never fires down
        Assert.Equal(0, gunner.ActiveProjectileCount);
    }

    // --- goal 5: friendly fire (a wingman in the line of fire blocks the burst) ---

    [Fact]
    public void B17_FriendlyInLine_BlocksTheForwardMounts()
    {
        // Baseline: no friend.
        Engagement baseline = Run(GunnerSkill.Veteran, sixOclockHigh: false, seconds: 20);

        // A wingman 300 m straight ahead of the B-17 (moving with it), in the line of fire
        // of the forward mounts (nose/chin/cheek/top) at the level fighter.
        var friend = new GunnerFriend { Position = new Vec3(300.0, 0.0, 7000.0), ClearanceRadius = 15.0 };
        Engagement withFriend = Run(GunnerSkill.Veteran, sixOclockHigh: false, seconds: 20,
            friend: friend, friendOffset: new Vec3(300.0, 0.0, 0.0));

        int ForwardHits(Engagement e)
        {
            int h = 0;
            for (int i = 0; i < e.Mounts.Length; i++)
            {
                string name = B17Mounts()[i].Name;
                if (name is "nose" or "chin" or "cheek_l" or "cheek_r" or "top")
                {
                    h += e.Mounts[i].Hits;
                }
            }

            return h;
        }

        Console.WriteLine(Table(baseline, "baseline (no friend)"));
        Console.WriteLine(Table(withFriend, "with wingman in the line of fire"));
        Assert.True(ForwardHits(withFriend) < ForwardHits(baseline),
            $"a wingman in the line of fire must reduce the forward mounts' hits "
            + $"(with friend {ForwardHits(withFriend)} vs baseline {ForwardHits(baseline)})");
    }

    private static double RadiansToDeg(double rad) => rad * (180.0 / DeterministicMath.Pi);

    private static double NormalizeDeg(double deg)
    {
        while (deg > 180.0)
        {
            deg -= 360.0;
        }

        while (deg < -180.0)
        {
            deg += 360.0;
        }

        return deg;
    }
}