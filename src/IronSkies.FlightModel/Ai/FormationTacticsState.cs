using IronSkies.FlightModel.Control;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Deterministic tactical states for AI flight formations (ADR-0031 / Spec 0067).
/// </summary>
public enum FormationTactic : byte
{
    Assembling = 0,
    Ingress = 1,
    Cruise = 2,
    TacTurn = 3,
    EvadingFlak = 4,
    BombRun = 5,
    EscortWeave = 6,
    EngagedSplit = 7,
    Reforming = 8,
    BreakToLand = 9,
    Egress = 10,
}

/// <summary>
/// Time- and range-bounded detach lease allowing a fighter element to engage independently
/// while its parent formation continues along its route.
/// </summary>
public struct ElementDetachLease
{
    public int ElementId;
    public bool Active;
    public double StartTimeSeconds;
    public double LeaseDurationSeconds;
    public double MaxRangeMeters;
    public double ThreatBearingRad;
}

/// <summary>
/// Per-member tactical runtime state stored in a preallocated flat array (zero heap alloc).
/// </summary>
public struct FormationMemberTacticState
{
    public bool Detached;
    public bool IsStraggler;
    public bool BombBayOpen;
    public bool BombCuePending;
    public bool BombReleaseReady;
    public bool BombReleased;
    public double BombReleaseLagSeconds;
    public double BombCueElapsedSeconds;
    public double BreakDelaySeconds;
    public int SideSign;
    public double EgressHeadingRad;
}

/// <summary>
/// Typed radio event emitted on tactical formation transitions, referencing existing
/// 29-locale <see cref="RadioMessageId"/> keys with zero hardcoded text.
/// </summary>
public readonly record struct FormationRadioEvent(
    double SimTimeSeconds,
    int MemberIndex,
    RadioMessageId MessageId);
