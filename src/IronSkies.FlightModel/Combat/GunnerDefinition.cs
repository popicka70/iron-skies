using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// How a gunner crew station reacts to a hit (spec 0011 S2 goal 3). A wounded gunner
/// keeps firing with a degraded skill (one level worse); a killed gunner stops firing.
/// </summary>
public enum GunnerState
{
    Ok = 0,
    Wounded = 1,
    Killed = 2,
}

/// <summary>
/// Skill of the AI gunner (spec 0011 S2 goal 2). It scales the aim noise (seeded
/// <see cref="Math.DeterministicRandom"/>), the reaction delay before a newly acquired
/// target is fired at, and the burst discipline (burst length / pause).
/// </summary>
public enum GunnerSkill
{
    Novice = 0,
    Average = 1,
    Veteran = 2,
}

/// <summary>
/// One exclusion cone in the body frame (spec 0011 S2 goal 1): the gunner may not fire
/// when the aim direction lies within <see cref="HalfAngleDeg"/> of
/// <see cref="DirectionBody"/>. It models the own airframe (fin, tailplane, wing, engine
/// nacelles, propeller discs) that blocks a mount's line of fire. Body axes: +X forward,
/// +Y right, +Z down.
/// </summary>
public readonly record struct OcclusionCone(Vec3 DirectionBody, double HalfAngleDeg);

/// <summary>
/// One defensive gun mount on a bomber (spec 0011 S2 goal 1). The mount is data, kept in a
/// separate <c>gunners.json</c> per aircraft so it never collides with the
/// <c>aircraft.json</c> edits of another lane (the S5 <c>loadouts.json</c> precedent). The
/// gun data is the same <see cref="WeaponDefinition"/> the fixed guns use (muzzle velocity,
/// rate, projectile mass, damage, dispersion), so the projectiles and the recoil model are
/// shared; the mount adds the pivot, the number of guns, the ammunition, the
/// azimuth/elevation arc and the traverse/elevation rates.
///
/// <para>Body axes are +X forward, +Y right, +Z down, origin at the CoG. Azimuth is the
/// angle in the horizontal plane from +X, positive to the right (so a tail mount sits near
/// ±180°); elevation is the angle above the horizontal, positive up. The arc is a
/// min/max pair per axis; a min &gt; max wraps through ±180° (e.g. a tail arc 150…210).
/// The <see cref="Occlusion"/> cones block the own airframe inside the arc.</para>
/// </summary>
public sealed class GunMountDefinition
{
    /// <summary>Mount name (e.g. <c>tail</c>, <c>ball</c>, <c>top</c>, <c>chin</c>, <c>waist_l</c>).</summary>
    public required string Name { get; init; }

    /// <summary>Mount pivot in the body frame (m), origin at the CoG.</summary>
    public Vec3 PivotBody { get; init; }

    /// <summary>
    /// The gun data (reused <see cref="WeaponDefinition"/>: muzzle velocity, rounds per
    /// minute, projectile mass, damage, dispersion). <see cref="WeaponDefinition.Ammo"/> is
    /// the ammunition <b>per gun</b>; the mount's total is <see cref="GunCount"/> × that.
    /// </summary>
    public required WeaponDefinition Gun { get; init; }

    /// <summary>Number of guns in this mount (1 for a hand-held, 2 for a twin turret).</summary>
    public int GunCount { get; init; } = 1;

    /// <summary>Barrel length from pivot to muzzle tip along the aim direction (m).</summary>
    public double BarrelLengthM { get; init; }

    /// <summary>
    /// Optional explicit per-barrel lateral offsets (m, perpendicular to aim direction in the
    /// turret's horizontal right axis). When omitted, barrels space symmetrically around 0.
    /// </summary>
    public double[]? BarrelLateralOffsetsM { get; init; }

    /// <summary>Optional Godot node name for retractable turrets (e.g. <c>BallTurretLift</c>).</summary>
    public string? RetractNode { get; init; }

    /// <summary>Optional ADR-0045 muzzle-flash mount archetype override (e.g. <c>F</c>).</summary>
    public string? MuzzleArchetype { get; init; }

    /// <summary>Azimuth limits (deg, body frame, from +X, +right). Min &gt; max wraps through ±180°.</summary>
    public double AzimuthMinDeg { get; init; } = -180.0;
    public double AzimuthMaxDeg { get; init; } = 180.0;

    /// <summary>Elevation limits (deg, body frame, +up).</summary>
    public double ElevationMinDeg { get; init; } = -89.0;
    public double ElevationMaxDeg { get; init; } = 89.0;

    /// <summary>Traverse (azimuth) slew rate, deg/s. Powered turrets are fast, hand-held slow.</summary>
    public double TraverseRateDegPerSec { get; init; } = 60.0;

    /// <summary>Elevation slew rate, deg/s.</summary>
    public double ElevationRateDegPerSec { get; init; } = 60.0;

    /// <summary>True for a powered turret (fast slew); false for a hand-held flexible mount.</summary>
    public bool Powered { get; init; }

    /// <summary>
    /// True if the mount has a computing (gyroscopic) sight — the US K-series — that
    /// solves the lead for the gunner (spec 0011 S2 goal 2, lead-estimation error). Only
    /// some turrets had one (the B-17G chin and top turrets); the ring-and-bead and the
    /// reflector (N-6A) sights do not compute lead, so the gunner estimates it by eye and
    /// the lead error is several times larger. Default <c>false</c> (ring/reflector sight).
    /// </summary>
    public bool ComputingSight { get; init; }

    /// <summary>Gunner crew station in the body frame (m); a hit near it can wound/kill the gunner.</summary>
    public Vec3 CrewStationBody { get; init; }

    /// <summary>Own-airframe exclusion cones (blocked aim directions), body frame.</summary>
    public OcclusionCone[] Occlusion { get; init; } = Array.Empty<OcclusionCone>();

    /// <summary>Optional crewman identifier linking dual-role stations (Spec 0095).</summary>
    public string? CrewMemberId { get; init; }

    /// <summary>Belt vs. drum/pan ammunition feed type (Spec 0095; defaults to <see cref="GunFeedKind.Belt"/>).</summary>
    public GunFeedKind FeedKind { get; init; } = GunFeedKind.Belt;

    /// <summary>Rounds per trigger-pull cycle inside one magazine/drum when <see cref="FeedKind"/> is <see cref="GunFeedKind.Drum"/>.</summary>
    public int MagazineCapacity { get; init; }

    /// <summary>Number of spare full magazines/drums beyond the initially loaded one (Spec 0095).</summary>
    public int ReserveMagazines { get; init; }

    /// <summary>Duration (s) to swap an empty or partial drum/pan magazine (Spec 0095).</summary>
    public double ReloadDurationSec { get; init; } = 4.0;

    /// <summary>Installed physical or collimated optical gun sight family (Spec 0095).</summary>
    public GunSightKind SightKind { get; init; } = GunSightKind.RingAndBead;

    /// <summary>Optional shared powered-turret enclosure kit identifier (e.g. <c>SperryA1A</c>, <c>SperryBall</c>).</summary>
    public string? TurretKit { get; init; }

    /// <summary>True for open waist windows, dorsal hatches, and unenclosed positions exposed directly to slipstream.</summary>
    public bool IsOpenSlipstream { get; init; }

    /// <summary>Optional initial body-frame azimuth (deg) overriding the default arc midpoint.</summary>
    public double? StartAzimuthDeg { get; init; }

    /// <summary>Optional initial body-frame elevation (deg) overriding the default level clamp.</summary>
    public double? StartElevationDeg { get; init; }

    /// <summary>
    /// Optional 36-element elevation profile lift cam table (degrees, one sample every 10° from 0° to 350°
    /// body azimuth) preventing dorsal barrels from clipping vertical tail fins (Spec 0095).
    /// </summary>
    public double[]? ProfileCamMinElDeg { get; init; }

    /// <summary>Optional normalized top-down planform coordinate for the Crew Station Schematic UI.</summary>
    public PlanformNormPos? PlanformNormPos { get; init; }

    /// <summary>Optional angular acceleration/deceleration limit (deg/s²) for turret slew inertia (Spec 0095).</summary>
    public double? SlewAccelDegPerSec2 { get; init; }

    /// <summary>Citation for the mount position, arc and gun (a manual, or an explicit estimate).</summary>
    public string Source { get; init; } = "";

    public void Validate(string aircraftId, int index)
    {
        if (string.IsNullOrWhiteSpace(Name))
        {
            throw new InvalidOperationException($"{aircraftId}: mount {index} has no name.");
        }

        Gun.Validate(aircraftId, index);

        if (GunCount < 1)
        {
            throw new InvalidOperationException($"{aircraftId}: mount '{Name}' gunCount must be >= 1.");
        }

        if (!double.IsFinite(BarrelLengthM) || BarrelLengthM < 0.0 || BarrelLengthM > 5.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: mount '{Name}' barrelLengthM must be in [0, 5].");
        }

        if (BarrelLateralOffsetsM is { } offsets)
        {
            if (offsets.Length != GunCount)
            {
                throw new InvalidOperationException(
                    $"{aircraftId}: mount '{Name}' barrelLateralOffsetsM length ({offsets.Length}) must match gunCount ({GunCount}).");
            }

            for (int i = 0; i < offsets.Length; i++)
            {
                if (!double.IsFinite(offsets[i]) || DeterministicMath.Abs(offsets[i]) > 5.0)
                {
                    throw new InvalidOperationException(
                        $"{aircraftId}: mount '{Name}' barrelLateralOffsetsM[{i}] must be finite and within ±5 m.");
                }
            }
        }

        if (AzimuthMinDeg < -360.0 || AzimuthMaxDeg > 360.0
            || AzimuthMinDeg == AzimuthMaxDeg)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: mount '{Name}' azimuth limits must span a non-zero arc in [-360, 360].");
        }

        if (ElevationMinDeg < -90.0 || ElevationMaxDeg > 90.0
            || ElevationMinDeg >= ElevationMaxDeg)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: mount '{Name}' elevation limits must be in [-90, 90] and non-empty.");
        }

        if (TraverseRateDegPerSec <= 0.0 || ElevationRateDegPerSec <= 0.0)
        {
            throw new InvalidOperationException($"{aircraftId}: mount '{Name}' slew rates must be > 0.");
        }

        if (!PivotBody.IsFinite || !CrewStationBody.IsFinite)
        {
            throw new InvalidOperationException($"{aircraftId}: mount '{Name}' pivot/crew must be finite.");
        }

        for (int i = 0; i < Occlusion.Length; i++)
        {
            if (!Occlusion[i].DirectionBody.IsFinite
                || Occlusion[i].DirectionBody.LengthSquared < 1e-6
                || Occlusion[i].HalfAngleDeg <= 0.0 || Occlusion[i].HalfAngleDeg > 180.0)
            {
                throw new InvalidOperationException(
                    $"{aircraftId}: mount '{Name}' occlusion {i} needs a non-zero direction and 0<halfAngle<=180.");
            }
        }

        if (MagazineCapacity < 0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: mount '{Name}' magazineCapacity must be >= 0.");
        }

        if (ReserveMagazines < 0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: mount '{Name}' reserveMagazines must be >= 0.");
        }

        if (!double.IsFinite(ReloadDurationSec) || ReloadDurationSec < 0.0 || ReloadDurationSec > 60.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: mount '{Name}' reloadDurationSec must be finite in [0, 60].");
        }

        if (StartAzimuthDeg.HasValue && (!double.IsFinite(StartAzimuthDeg.Value)
            || StartAzimuthDeg.Value < -360.0 || StartAzimuthDeg.Value > 360.0))
        {
            throw new InvalidOperationException(
                $"{aircraftId}: mount '{Name}' startAzimuthDeg must be finite in [-360, 360].");
        }

        if (StartElevationDeg.HasValue && (!double.IsFinite(StartElevationDeg.Value)
            || StartElevationDeg.Value < ElevationMinDeg || StartElevationDeg.Value > ElevationMaxDeg))
        {
            throw new InvalidOperationException(
                $"{aircraftId}: mount '{Name}' startElevationDeg must lie within [elevationMin, elevationMax].");
        }

        if (ProfileCamMinElDeg is { } cam)
        {
            if (cam.Length != 36)
            {
                throw new InvalidOperationException(
                    $"{aircraftId}: mount '{Name}' profileCamMinElDeg must have exactly 36 entries (every 10 deg).");
            }

            for (int i = 0; i < cam.Length; i++)
            {
                if (!double.IsFinite(cam[i]) || cam[i] < -90.0 || cam[i] > 90.0)
                {
                    throw new InvalidOperationException(
                        $"{aircraftId}: mount '{Name}' profileCamMinElDeg[{i}] must be finite in [-90, 90].");
                }
            }
        }

        if (PlanformNormPos.HasValue && !PlanformNormPos.Value.IsInUnitSquare)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: mount '{Name}' planformNormPos must be finite in [0, 1].");
        }

        if (SlewAccelDegPerSec2.HasValue
            && (!double.IsFinite(SlewAccelDegPerSec2.Value) || SlewAccelDegPerSec2.Value <= 0.0))
        {
            throw new InvalidOperationException(
                $"{aircraftId}: mount '{Name}' slewAccelDegPerSec2 must be finite and > 0.");
        }
    }
}