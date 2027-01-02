using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>Result of intersecting a weapon segment with a vessel's 3D oriented geometry.</summary>
public readonly record struct MaritimeSegmentHit(
    VesselHitZone Zone,
    VesselVitalModule Module,
    int DeckMountIndex,
    double T,
    Vec3 WorldHitPos,
    Vec3 WorldNormal,
    double LocalAlongM,
    double LocalAcrossM,
    double LocalUpM,
    double SideSign,
    double ImpactObliquityDeg,
    bool IsWaterline);

/// <summary>Result of evaluating a blast or underwater shock against a vessel's oriented hull box.</summary>
public readonly record struct MaritimeBlastHit(
    VesselHitZone Zone,
    VesselVitalModule Module,
    int DeckMountIndex,
    double ClosestDistanceM,
    Vec3 WorldClosestPos,
    double LocalAlongM,
    double LocalAcrossM,
    double LocalUpM,
    double SideSign,
    bool IsBelowWaterline,
    int CompartmentIndex);

/// <summary>
/// Engine-free, zero-allocation oriented 3D hitbox geometry for WW2 maritime vessels (ADR-0075).
/// Local coordinates: <c>+alongM</c> = bow, <c>+acrossM</c> = starboard, <c>+upM</c> = up from waterline.
/// Strictly uses <see cref="double"/> and <see cref="DeterministicMath"/>.
/// </summary>
public static class MaritimeHitGeometry
{
    public const int MaxDeckAaaMounts = 8;

    /// <summary>Transforms an ENU world position into vessel-local <c>(along, across, up)</c> metres.</summary>
    public static void WorldToLocal(
        in Vec3 worldPos,
        double vesselEastM,
        double vesselNorthM,
        double vesselElevM,
        double headingRad,
        out double alongM,
        out double acrossM,
        out double upM)
    {
        double sinH = DeterministicMath.Sin(headingRad);
        double cosH = DeterministicMath.Cos(headingRad);
        double dx = worldPos.X - vesselEastM;
        double dy = worldPos.Y - vesselNorthM;
        alongM = dx * sinH + dy * cosH;
        acrossM = dx * cosH - dy * sinH;
        upM = worldPos.Z - vesselElevM;
    }

    /// <summary>Transforms a vessel-local position back into ENU world metres.</summary>
    public static Vec3 LocalToWorld(
        double alongM,
        double acrossM,
        double upM,
        double vesselEastM,
        double vesselNorthM,
        double vesselElevM,
        double headingRad)
    {
        double sinH = DeterministicMath.Sin(headingRad);
        double cosH = DeterministicMath.Cos(headingRad);
        return new Vec3(
            vesselEastM + alongM * sinH + acrossM * cosH,
            vesselNorthM + alongM * cosH - acrossM * sinH,
            vesselElevM + upM);
    }

    /// <summary>Transforms a vessel-local direction vector into ENU world axes.</summary>
    public static Vec3 LocalToWorldDir(double along, double across, double up, double headingRad)
    {
        double sinH = DeterministicMath.Sin(headingRad);
        double cosH = DeterministicMath.Cos(headingRad);
        return new Vec3(
            along * sinH + across * cosH,
            along * cosH - across * sinH,
            up);
    }

    /// <summary>
    /// Computes vessel-local deck AAA mount position matching <see cref="AaaMobileMountManager"/>.
    /// </summary>
    public static void GetDeckMountLocalPos(
        MaritimeVesselSpec spec,
        int mountIndex,
        out double alongM,
        out double acrossM,
        out double upM)
    {
        int count = spec.DeckAaaMountIds.Length;
        if (count > MaxDeckAaaMounts)
        {
            count = MaxDeckAaaMounts;
        }

        double alongFrac = count <= 1 ? 0.15 : (0.35 - 0.70 * ((double)mountIndex / (count - 1)));
        alongM = alongFrac * spec.LengthM;
        acrossM = 0.0;
        upM = spec.FreeboardM + 2.0;
    }

    /// <summary>
    /// Returns the tapered hull half-beam at vessel-local <paramref name="alongM"/>.
    /// Keeps full parallel midbody and smooth bow/stern entry/run curves.
    /// </summary>
    public static double TaperedHalfBeam(MaritimeVesselSpec spec, double alongM)
    {
        double halfLen = DeterministicMath.Max(0.5, 0.5 * spec.LengthM);
        double halfBeam = 0.5 * spec.BeamM;
        double u = DeterministicMath.Abs(alongM) / halfLen;
        if (u <= 0.55)
        {
            return halfBeam;
        }

        double edge = DeterministicMath.Clamp((1.0 - u) / 0.45, 0.0, 1.0);
        double minTip = alongM >= 0.0 ? 0.14 : 0.28; // Finer bow entry, fuller cruiser stern
        return halfBeam * DeterministicMath.Lerp(minTip, 1.0, DeterministicMath.Sqrt(edge));
    }

    /// <summary>
    /// Intersects world-space segment <paramref name="p0"/> -> <paramref name="p1"/> against
    /// deck AAA mounts, superstructure/bridge, and the tapered hull envelope.
    /// Returns the earliest hit in <c>t in [0, 1]</c>.
    /// </summary>
    public static bool TryIntersectSegment(
        MaritimeVesselSim vessel,
        in Vec3 p0,
        in Vec3 p1,
        out MaritimeSegmentHit hit)
    {
        hit = default;
        if (vessel.State == SubmarineState.Sunk)
        {
            return false;
        }

        MaritimeVesselSpec spec = vessel.Spec;
        double vE = vessel.EastM;
        double vN = vessel.NorthM;
        double vZ = vessel.ElevationM;
        double hdg = vessel.HeadingRad;

        WorldToLocal(p0, vE, vN, vZ, hdg, out double a0, out double c0, out double u0);
        WorldToLocal(p1, vE, vN, vZ, hdg, out double a1, out double c1, out double u1);
        double da = a1 - a0;
        double dc = c1 - c0;
        double du = u1 - u0;

        double segLenSq = da * da + dc * dc + du * du;
        if (segLenSq <= 1e-12)
        {
            return false;
        }

        // Broad-phase reject against inflated vessel bounding box.
        double halfL = 0.5 * spec.LengthM + 3.0;
        double halfB = 0.5 * spec.BeamM + 3.0;
        double superH = GetSuperstructureHeight(spec);
        double minU = -spec.DraftM - 1.5;
        double maxU = spec.FreeboardM + superH + 3.5;
        if (!IntersectAabb(a0, c0, u0, da, dc, du, -halfL, halfL, -halfB, halfB, minU, maxU, out _, out _, out _, out _))
        {
            return false;
        }

        double bestT = 2.0;
        VesselHitZone bestZone = VesselHitZone.Midships;
        VesselVitalModule bestMod = VesselVitalModule.None;
        int bestMount = -1;
        double bestNa = 0.0, bestNc = 0.0, bestNu = 1.0;

        // 1. Deck AAA mount hitboxes (radius ~2.0 m square turret/shield box).
        int mountCount = spec.DeckAaaMountIds.Length;
        if (mountCount > MaxDeckAaaMounts)
        {
            mountCount = MaxDeckAaaMounts;
        }

        for (int m = 0; m < mountCount; m++)
        {
            GetDeckMountLocalPos(spec, m, out double ma, out double mc, out double mu);
            if (IntersectAabb(
                a0, c0, u0, da, dc, du,
                ma - 2.1, ma + 2.1, mc - 2.1, mc + 2.1, mu - 1.8, mu + 1.8,
                out double mt, out double mna, out double mnc, out double mnu)
                && mt < bestT)
            {
                bestT = mt;
                bestZone = VesselHitZone.DeckArmament;
                bestMod = VesselVitalModule.None;
                bestMount = m;
                bestNa = mna;
                bestNc = mnc;
                bestNu = mnu;
            }
        }

        // 2. Superstructure / bridge box.
        GetSuperstructureBounds(spec, out double sMinA, out double sMaxA, out double sHalfB, out double sMinU, out double sMaxU);
        if (IntersectAabb(
            a0, c0, u0, da, dc, du,
            sMinA, sMaxA, -sHalfB, sHalfB, sMinU, sMaxU,
            out double st, out double sna, out double snc, out double snu)
            && st < bestT)
        {
            bestT = st;
            bestZone = VesselHitZone.Superstructure;
            double hitA = a0 + da * st;
            double hitU = u0 + du * st;
            bestMod = hitU >= sMinU + 0.45 * (sMaxU - sMinU) || hitA >= 0.5 * (sMinA + sMaxA)
                ? VesselVitalModule.Bridge
                : VesselVitalModule.None;
            bestMount = -1;
            bestNa = sna;
            bestNc = snc;
            bestNu = snu;
        }

        // 3. Hull envelope (box intersection refined with hull beam taper).
        double hullHalfL = 0.5 * spec.LengthM;
        double hullHalfB = 0.5 * spec.BeamM;
        if (IntersectAabb(
            a0, c0, u0, da, dc, du,
            -hullHalfL, hullHalfL, -hullHalfB, hullHalfB, -spec.DraftM, spec.FreeboardM,
            out double htEnter, out double hna, out double hnc, out double hnu))
        {
            double ht = htEnter;
            double ha = a0 + da * ht;
            double hc = c0 + dc * ht;
            double hu = u0 + du * ht;
            double tapered = TaperedHalfBeam(spec, ha);
            if (DeterministicMath.Abs(hc) > tapered + 0.05)
            {
                // Advance briefly inside box to see if segment crosses tapered bow/stern skin.
                bool foundTaper = false;
                double tEnd = FindAabbExitT(a0, c0, u0, da, dc, du, -hullHalfL, hullHalfL, -hullHalfB, hullHalfB, -spec.DraftM, spec.FreeboardM);
                double span = DeterministicMath.Max(0.0, tEnd - htEnter);
                for (int s = 1; s <= 6 && span > 1e-6; s++)
                {
                    double ts = htEnter + span * (s / 6.0);
                    double ta = a0 + da * ts;
                    double tc = c0 + dc * ts;
                    if (DeterministicMath.Abs(tc) <= TaperedHalfBeam(spec, ta))
                    {
                        ht = ts;
                        ha = ta;
                        hc = tc;
                        hu = u0 + du * ts;
                        hnc = tc >= 0.0 ? 1.0 : -1.0;
                        hna = 0.0;
                        hnu = 0.0;
                        foundTaper = true;
                        break;
                    }
                }

                if (!foundTaper)
                {
                    ht = 2.0;
                }
            }

            if (ht <= 1.0 && ht < bestT)
            {
                bestT = ht;
                bestZone = ClassifyHullZone(spec, ha);
                bestMod = ClassifyHullModule(spec, ha, hc, hu);
                bestMount = -1;
                bestNa = hna;
                bestNc = hnc;
                bestNu = hnu;
            }
        }

        if (bestT > 1.0)
        {
            return false;
        }

        double finalA = a0 + da * bestT;
        double finalC = c0 + dc * bestT;
        double finalU = u0 + du * bestT;
        double invLen = 1.0 / DeterministicMath.Sqrt(segLenSq);
        double dirA = da * invLen;
        double dirC = dc * invLen;
        double dirU = du * invLen;
        double dot = DeterministicMath.Clamp(DeterministicMath.Abs(dirA * bestNa + dirC * bestNc + dirU * bestNu), 0.0, 1.0);
        double obliquityDeg = DeterministicMath.Acos(dot) * (180.0 / DeterministicMath.Pi);

        Vec3 worldHit = LocalToWorld(finalA, finalC, finalU, vE, vN, vZ, hdg);
        Vec3 worldNorm = LocalToWorldDir(bestNa, bestNc, bestNu, hdg);
        double sideSign = finalC > 0.25 ? 1.0 : (finalC < -0.25 ? -1.0 : 0.0);
        bool isWaterline = bestZone != VesselHitZone.Superstructure
            && bestZone != VesselHitZone.DeckArmament
            && finalU <= 1.25;

        hit = new MaritimeSegmentHit(
            bestZone,
            bestMod,
            bestMount,
            bestT,
            worldHit,
            worldNorm,
            finalA,
            finalC,
            finalU,
            sideSign,
            obliquityDeg,
            isWaterline);
        return true;
    }

    /// <summary>
    /// Evaluates closest distance from <paramref name="worldBlastPos"/> to a vessel's oriented hull box.
    /// Avoids the old flat center-distance error for long ships (135–251 m).
    /// </summary>
    public static bool TryEvaluateBlastOnVessel(
        MaritimeVesselSim vessel,
        in Vec3 worldBlastPos,
        double maxDistanceM,
        out MaritimeBlastHit blast)
    {
        blast = default;
        if (vessel.State == SubmarineState.Sunk || maxDistanceM <= 0.0)
        {
            return false;
        }

        MaritimeVesselSpec spec = vessel.Spec;
        double vE = vessel.EastM;
        double vN = vessel.NorthM;
        double vZ = vessel.ElevationM;
        double hdg = vessel.HeadingRad;

        WorldToLocal(worldBlastPos, vE, vN, vZ, hdg, out double a, out double c, out double u);

        double halfL = 0.5 * spec.LengthM;
        double halfB = 0.5 * spec.BeamM;
        double ca = DeterministicMath.Clamp(a, -halfL, halfL);
        double cb = TaperedHalfBeam(spec, ca);
        double cc = DeterministicMath.Clamp(c, -cb, cb);
        double cu = DeterministicMath.Clamp(u, -spec.DraftM, spec.FreeboardM);

        double da = a - ca;
        double dc = c - cc;
        double du = u - cu;
        double distSq = da * da + dc * dc + du * du;
        if (distSq > maxDistanceM * maxDistanceM)
        {
            return false;
        }

        double dist = DeterministicMath.Sqrt(distSq);
        VesselHitZone zone = ClassifyHullZone(spec, ca);
        VesselVitalModule module = ClassifyHullModule(spec, ca, cc, cu);
        int mountIndex = -1;

        if (u > spec.FreeboardM + 0.8 && DeterministicMath.Abs(c) <= halfB * 0.85)
        {
            GetSuperstructureBounds(spec, out double sMinA, out double sMaxA, out _, out _, out _);
            if (ca >= sMinA - 4.0 && ca <= sMaxA + 4.0)
            {
                zone = VesselHitZone.Superstructure;
                module = VesselVitalModule.Bridge;
            }
        }

        int mountCount = spec.DeckAaaMountIds.Length;
        if (mountCount > MaxDeckAaaMounts)
        {
            mountCount = MaxDeckAaaMounts;
        }

        double bestMountDist = DeterministicMath.Max(4.5, maxDistanceM * 0.45);
        for (int m = 0; m < mountCount; m++)
        {
            GetDeckMountLocalPos(spec, m, out double ma, out double mc, out double mu);
            double md = DeterministicMath.Sqrt((a - ma) * (a - ma) + (c - mc) * (c - mc) + (u - mu) * (u - mu));
            if (md <= bestMountDist)
            {
                bestMountDist = md;
                mountIndex = m;
            }
        }

        double station01 = DeterministicMath.Clamp(0.5 - 0.5 * (ca / DeterministicMath.Max(1.0, halfL)), 0.0, 1.0);
        int comp = (int)DeterministicMath.Clamp(
            DeterministicMath.Floor(station01 * spec.CompartmentCount), 0.0, spec.CompartmentCount - 1);
        double sideSign = c > 0.25 ? 1.0 : (c < -0.25 ? -1.0 : 0.0);
        bool belowWater = worldBlastPos.Z <= vessel.WaterSurfaceM + 0.5;
        Vec3 worldClosest = LocalToWorld(ca, cc, cu, vE, vN, vZ, hdg);

        blast = new MaritimeBlastHit(
            zone,
            module,
            mountIndex,
            dist,
            worldClosest,
            ca,
            cc,
            cu,
            sideSign,
            belowWater,
            comp);
        return true;
    }

    /// <summary>
    /// Physics-scaled armor penetration estimate (mm RHA) for bombs, rockets, and depth charges.
    /// </summary>
    public static double EstimateBombArmorPenetrationMm(
        double explosiveKg,
        double massKg,
        double impactSpeedMs,
        WarheadClass warhead)
    {
        if (warhead == WarheadClass.Torpedo)
        {
            return 250.0;
        }

        double m = DeterministicMath.Max(1.0, massKg > 0.0 ? massKg : explosiveKg * 2.2);
        double v = DeterministicMath.Clamp(impactSpeedMs > 1.0 ? impactSpeedMs : 180.0, 20.0, 650.0);
        double basePen = DeterministicMath.Pow(m, 0.33) * (v / 220.0);

        return warhead switch
        {
            WarheadClass.ArmorPiercing or WarheadClass.SemiArmorPiercing =>
                DeterministicMath.Clamp(basePen * 26.0, 35.0, 260.0),
            WarheadClass.RocketHe =>
                DeterministicMath.Clamp(basePen * 16.0, 22.0, 95.0),
            _ => DeterministicMath.Clamp(basePen * 11.5 + explosiveKg * 0.08, 12.0, 85.0),
        };
    }

    /// <summary>Classifies bow/midships/stern from vessel-local <paramref name="alongM"/>.</summary>
    public static VesselHitZone ClassifyHullZone(MaritimeVesselSpec spec, double alongM)
    {
        double halfL = DeterministicMath.Max(1.0, 0.5 * spec.LengthM);
        double norm = alongM / halfL;
        if (norm > 0.32)
        {
            return VesselHitZone.Bow;
        }

        if (norm < -0.32)
        {
            return VesselHitZone.Stern;
        }

        return VesselHitZone.Midships;
    }

    /// <summary>Maps a vessel-local hull impact point to the internal vital module behind the skin.</summary>
    public static VesselVitalModule ClassifyHullModule(MaritimeVesselSpec spec, double alongM, double acrossM, double upM)
    {
        double halfL = DeterministicMath.Max(1.0, 0.5 * spec.LengthM);
        double norm = alongM / halfL;
        double halfB = DeterministicMath.Max(0.5, TaperedHalfBeam(spec, alongM));
        double acrossFrac = DeterministicMath.Abs(acrossM) / halfB;

        if (norm < -0.60)
        {
            return VesselVitalModule.SteeringGear;
        }

        if (spec.CargoHazardClass == VesselCargoHazardClass.FuelTanker && norm >= -0.58 && norm <= 0.58)
        {
            return VesselVitalModule.FuelBunker;
        }

        if (spec.CargoHazardClass is VesselCargoHazardClass.Magazine or VesselCargoHazardClass.Munitions)
        {
            bool forwardMag = norm >= 0.30 && norm <= 0.64;
            bool aftMag = norm <= -0.30 && norm >= -0.58;
            bool cargoHold = spec.VesselClass == VesselClass.Merchant && norm >= -0.30 && norm <= 0.34;
            if ((forwardMag || aftMag || cargoHold) && acrossFrac <= 0.85 && upM <= spec.FreeboardM * 0.85)
            {
                return VesselVitalModule.Magazine;
            }
        }

        if (norm >= -0.28 && norm <= 0.24)
        {
            if (acrossFrac > 0.45 && spec.HazardFuelMassKg > 0.0)
            {
                return VesselVitalModule.FuelBunker;
            }

            return VesselVitalModule.Machinery;
        }

        return VesselVitalModule.None;
    }

    private static double GetSuperstructureHeight(MaritimeVesselSpec spec) => spec.VesselClass switch
    {
        VesselClass.Combatant => DeterministicMath.Max(6.5, spec.BeamM * 0.62),
        VesselClass.Merchant => DeterministicMath.Max(6.0, spec.BeamM * 0.52),
        VesselClass.PatrolEscort => DeterministicMath.Max(5.0, spec.BeamM * 0.50),
        VesselClass.Submarine => DeterministicMath.Max(3.6, spec.FreeboardM * 1.55),
        _ => DeterministicMath.Max(3.2, spec.BeamM * 0.38),
    };

    private static void GetSuperstructureBounds(
        MaritimeVesselSpec spec,
        out double minA,
        out double maxA,
        out double halfB,
        out double minU,
        out double maxU)
    {
        double l = spec.LengthM;
        double h = GetSuperstructureHeight(spec);
        minU = spec.FreeboardM;
        maxU = spec.FreeboardM + h;

        switch (spec.VesselClass)
        {
            case VesselClass.Combatant:
                minA = -0.10 * l;
                maxA = 0.22 * l;
                halfB = spec.BeamM * 0.28;
                break;
            case VesselClass.Merchant:
                minA = -0.14 * l;
                maxA = 0.09 * l;
                halfB = spec.BeamM * 0.34;
                break;
            case VesselClass.Submarine:
                minA = -0.06 * l;
                maxA = 0.11 * l;
                halfB = spec.BeamM * 0.24;
                break;
            default:
                minA = -0.12 * l;
                maxA = 0.12 * l;
                halfB = spec.BeamM * 0.32;
                break;
        }
    }

    private static bool IntersectAabb(
        double ox, double oy, double oz,
        double dx, double dy, double dz,
        double minX, double maxX,
        double minY, double maxY,
        double minZ, double maxZ,
        out double tEnter,
        out double nx, out double ny, out double nz)
    {
        tEnter = 0.0;
        double tExit = 1.0;
        nx = 0.0;
        ny = 0.0;
        nz = 1.0;

        if (!ClipSlab(ox, dx, minX, maxX, ref tEnter, ref tExit, 1.0, 0.0, 0.0, ref nx, ref ny, ref nz))
        {
            return false;
        }

        if (!ClipSlab(oy, dy, minY, maxY, ref tEnter, ref tExit, 0.0, 1.0, 0.0, ref nx, ref ny, ref nz))
        {
            return false;
        }

        if (!ClipSlab(oz, dz, minZ, maxZ, ref tEnter, ref tExit, 0.0, 0.0, 1.0, ref nx, ref ny, ref nz))
        {
            return false;
        }

        return tEnter >= 0.0 && tEnter <= 1.0 && tExit >= tEnter;
    }

    private static double FindAabbExitT(
        double ox, double oy, double oz,
        double dx, double dy, double dz,
        double minX, double maxX,
        double minY, double maxY,
        double minZ, double maxZ)
    {
        double tMin = 0.0;
        double tMax = 1.0;
        double nx = 0.0, ny = 0.0, nz = 0.0;
        if (!ClipSlab(ox, dx, minX, maxX, ref tMin, ref tMax, 1.0, 0.0, 0.0, ref nx, ref ny, ref nz)
            || !ClipSlab(oy, dy, minY, maxY, ref tMin, ref tMax, 0.0, 1.0, 0.0, ref nx, ref ny, ref nz)
            || !ClipSlab(oz, dz, minZ, maxZ, ref tMin, ref tMax, 0.0, 0.0, 1.0, ref nx, ref ny, ref nz))
        {
            return 0.0;
        }

        return tMax;
    }

    private static bool ClipSlab(
        double o, double d, double minV, double maxV,
        ref double tEnter, ref double tExit,
        double axisX, double axisY, double axisZ,
        ref double nx, ref double ny, ref double nz)
    {
        if (DeterministicMath.Abs(d) <= 1e-12)
        {
            return o >= minV && o <= maxV;
        }

        double invD = 1.0 / d;
        double t1 = (minV - o) * invD;
        double t2 = (maxV - o) * invD;
        double sign = -1.0;
        if (t1 > t2)
        {
            (t1, t2) = (t2, t1);
            sign = 1.0;
        }

        if (t1 > tEnter)
        {
            tEnter = t1;
            nx = axisX * sign;
            ny = axisY * sign;
            nz = axisZ * sign;
        }

        if (t2 < tExit)
        {
            tExit = t2;
        }

        return tEnter <= tExit;
    }
}
