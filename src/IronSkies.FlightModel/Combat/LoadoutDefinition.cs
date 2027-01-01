using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// How a release control releases the next store(s) from a loadout (spec 0011 S5 goal 4).
/// </summary>
public enum ReleaseMode
{
    /// <summary>One store per release press.</summary>
    Single = 0,

    /// <summary>Two stores per release press (a left/right pair).</summary>
    Pairs = 1,

    /// <summary>Every remaining store of the next station (or all stations) at once.</summary>
    Salvo = 2,

    /// <summary>Sequential intervalometer/stick release at <see cref="LoadoutDefinition.ReleaseIntervalSeconds"/> per store.</summary>
    Train = 3,
}

/// <summary>
/// One weapon station on an aircraft: which store, how many, and where in the body frame
/// (+X forward, +Y right, +Z down, origin at the CoG). <see cref="Internal"/> marks a
/// bomb-bay station: it adds mass but <b>no drag</b> (we do not model bay doors, so an
/// internal store is simply shielded from the airstream until released — stated, not
/// hidden). An external station adds both mass and drag while carried.
/// </summary>
public sealed class StoreStation
{
    public required string StoreId { get; init; }

    /// <summary>Number of stores at this station (>= 1).</summary>
    public int Count { get; init; } = 1;

    /// <summary>Station position in the body frame (m).</summary>
    public Vec3 PositionBody { get; init; }

    /// <summary>Bomb-bay station: no drag while carried (doors modelled via bombing.json).</summary>
    public bool Internal { get; init; }

    /// <summary>Optional rack/rail archetype (e.g. <c>pvc-1006</c>, <c>rp3-rail</c>, <c>etc-500</c>).</summary>
    public string? RackStyle { get; init; }

    /// <summary>Optional bay grouping (e.g. <c>fuselage</c>, <c>vertical-cell</c>, <c>wing-cell</c>).</summary>
    public string? BayGroup { get; init; }

    /// <summary>Optional stowage orientation (<c>horizontal</c> or <c>vertical-nose-up</c>).</summary>
    public string? Orientation { get; init; }

    public void Validate(string loadoutName, int index)
    {
        if (string.IsNullOrWhiteSpace(StoreId))
        {
            throw new InvalidOperationException($"{loadoutName}: station {index} has no store id.");
        }

        if (Count < 1)
        {
            throw new InvalidOperationException($"{loadoutName}: station {index} count must be >= 1.");
        }

        if (!PositionBody.IsFinite)
        {
            throw new InvalidOperationException($"{loadoutName}: station {index} position is not finite.");
        }
    }
}

/// <summary>
/// Optional underwing gun-pod / Rüstsatz addition carried by a loadout (ADR-0019).
/// </summary>
public sealed class WeaponAddition
{
    public double PodMassKg { get; init; }
    public double PodDragAreaM2 { get; init; }
    public required WeaponDefinition Weapon { get; init; }

    public void Validate(string loadoutName, int index)
    {
        if (!double.IsFinite(PodMassKg) || PodMassKg < 0.0 || !double.IsFinite(PodDragAreaM2) || PodDragAreaM2 < 0.0)
        {
            throw new InvalidOperationException($"{loadoutName}: weaponAddition {index} has invalid mass/drag.");
        }

        Weapon.Validate(loadoutName, index);
    }
}

/// <summary>
/// A named loadout for one aircraft: a list of stations plus the release mode. Kept in a
/// separate <c>loadouts.json</c> per aircraft so it never collides with the
/// <c>aircraft.json</c> edits of another lane (spec 0011 S5 goal 2). Absent file = no
/// stores, byte-identical behaviour.
/// </summary>
public sealed class LoadoutDefinition
{
    public required string Name { get; init; }
    public StoreStation[] Stations { get; init; } = Array.Empty<StoreStation>();
    public ReleaseMode ReleaseMode { get; init; } = ReleaseMode.Single;

    /// <summary>
    /// Time interval between consecutive releases in <see cref="ReleaseMode.Train"/> (seconds).
    /// Zero uses <c>StoreSystem.DefaultTrainIntervalSeconds</c> (0.50 s = 2 bombs/s).
    /// </summary>
    public double ReleaseIntervalSeconds { get; init; } = 0.0;

    public WeaponAddition[] WeaponAdditions { get; init; } = Array.Empty<WeaponAddition>();

    /// <summary>
    /// When true, the loadout replaces the aircraft's default fixed forward weapons
    /// (<c>aircraft.json</c> <c>weapons[]</c>) with <see cref="WeaponAdditions"/> (Spec 0188,
    /// e.g. RFC Nieuport 17 overwing Lewis-only fit with fuselage Vickers removed).
    /// </summary>
    public bool ReplaceFixedWeapons { get; init; }

    /// <summary>
    /// Mass (kg) removed when <see cref="ReplaceFixedWeapons"/> strips the default fixed gun(s),
    /// subtracted from <c>StoreSystem.AttachedMassKg</c>.
    /// </summary>
    public double ReplacedFixedMassKg { get; init; }

    /// <summary>Citation for the loadout (the aircraft's published fit).</summary>
    public string Source { get; init; } = "";

    public void Validate()
    {
        if (string.IsNullOrWhiteSpace(Name))
        {
            throw new InvalidOperationException("A loadout needs a name.");
        }

        if (!double.IsFinite(ReleaseIntervalSeconds) || ReleaseIntervalSeconds < 0.0 || ReleaseIntervalSeconds > 10.0)
        {
            throw new InvalidOperationException($"{Name}: releaseIntervalSeconds must be in [0, 10].");
        }

        for (int i = 0; i < Stations.Length; i++)
        {
            Stations[i].Validate(Name, i);
        }

        if (!double.IsFinite(ReplacedFixedMassKg) || ReplacedFixedMassKg < 0.0)
        {
            throw new InvalidOperationException($"{Name}: replacedFixedMassKg must be finite and >= 0.");
        }

        for (int i = 0; i < WeaponAdditions.Length; i++)
        {
            WeaponAdditions[i].Validate(Name, i);
        }
    }
}