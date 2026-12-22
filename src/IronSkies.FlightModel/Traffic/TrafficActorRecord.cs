using System;
using System.Runtime.InteropServices;

namespace IronSkies.FlightModel.Traffic;

/// <summary>Simulation domain for continental traffic actors (ADR-0036 / Spec 0068).</summary>
public enum TrafficDomain : byte
{
    Air = 0,
    Road = 1,
    Rail = 2,
    Sea = 3,
}

/// <summary>Historical faction ownership driving traffic dispatch and IFF.</summary>
public enum TrafficFaction : byte
{
    Neutral = 0,
    Allies = 1,
    Axis = 2,
    Soviet = 3,
}

/// <summary>Three-tier simulation fidelity tier.</summary>
public enum TrafficTier : byte
{
    Tier0 = 0,
    Tier1 = 1,
    Tier2 = 2,
}

/// <summary>Persisted traffic density preset controlling preallocated Tier-0 pool caps.</summary>
public enum TrafficDensityPreset : byte
{
    Off = 0,
    Low = 1,
    Medium = 2,
    High = 3,
}

/// <summary>Cargo/payload hazard class carried by convoys, trains, or tankers.</summary>
public enum TrafficCargoKind : byte
{
    None = 0,
    Fuel = 1,
    Ammunition = 2,
    Troops = 3,
    Supply = 4,
    FlakMount = 5,
}

/// <summary>Packed state flags stored in byte 63 of <see cref="TrafficActorRecord"/>.</summary>
[Flags]
public enum TrafficActorFlags : byte
{
    None = 0,
    Dead = 1 << 0,
    CargoMask = 0x07 << 1,
    InCombat = 1 << 4,
    Promoted = 1 << 5,
    Evading = 1 << 6,
    ExternalMacro = 1 << 7,
}

/// <summary>
/// Fixed 64-byte value struct representing one persistent continental traffic actor across
/// Tier 2 (macro), Tier 1 (proxy), and Tier 0 (full-fidelity bubble). Exact layout enables
/// cache-friendly zero-allocation scans over thousands of scheduled actors.
/// </summary>
[StructLayout(LayoutKind.Explicit, Size = 64)]
public struct TrafficActorRecord
{
    [FieldOffset(0)] public ulong ActorId;
    [FieldOffset(8)] public uint RouteId;
    [FieldOffset(12)] public uint ArchetypeId;
    [FieldOffset(16)] public double ProgressMeters;
    [FieldOffset(24)] public double EastMeters;
    [FieldOffset(32)] public double NorthMeters;
    [FieldOffset(40)] public int AltitudeMeters;
    [FieldOffset(44)] public int SpeedCmS;
    [FieldOffset(48)] public uint DepartureTick;
    [FieldOffset(52)] public uint LastCombatTick;
    [FieldOffset(56)] public ushort AliveMask;
    [FieldOffset(58)] public ushort DamageSummary;
    [FieldOffset(60)] public TrafficDomain Domain;
    [FieldOffset(61)] public TrafficFaction Faction;
    [FieldOffset(62)] public TrafficTier Tier;
    [FieldOffset(63)] public TrafficActorFlags Flags;

    public readonly bool IsDead => (Flags & TrafficActorFlags.Dead) != 0;
    public readonly bool IsInCombat => (Flags & TrafficActorFlags.InCombat) != 0;
    public readonly bool IsPromoted => (Flags & TrafficActorFlags.Promoted) != 0;
    public readonly bool IsExternalMacro => (Flags & TrafficActorFlags.ExternalMacro) != 0;
    public readonly bool IsParked => SpeedCmS == 0;
    public readonly double SpeedMs => SpeedCmS * 0.01;

    public readonly TrafficCargoKind CargoKind =>
        (TrafficCargoKind)(((byte)Flags >> 1) & 0x07);

    public void SetCargoKind(TrafficCargoKind cargo)
    {
        byte cleared = (byte)(Flags & ~TrafficActorFlags.CargoMask);
        Flags = (TrafficActorFlags)(cleared | (((byte)cargo & 0x07) << 1));
    }

    public void SetFlag(TrafficActorFlags flag, bool value)
    {
        Flags = value ? Flags | flag : Flags & ~flag;
    }
}

/// <summary>Live player position snapshot supplied to <see cref="WorldTrafficDirector.Tick"/>.</summary>
public readonly record struct TrafficPlayerFocus(double EastMeters, double NorthMeters, double AltitudeMeters);

/// <summary>Hard construction-time Tier-0 pool capacities for one density preset.</summary>
public readonly record struct TrafficPoolBudget(int AirCap, int RoadCap, int TrainCap, int SeaCap)
{
    public static TrafficPoolBudget ForPreset(TrafficDensityPreset preset) => preset switch
    {
        TrafficDensityPreset.Off => new TrafficPoolBudget(0, 0, 0, 0),
        TrafficDensityPreset.Low => new TrafficPoolBudget(24, 96, 4, 16),
        TrafficDensityPreset.High => new TrafficPoolBudget(72, 320, 12, 48),
        _ => new TrafficPoolBudget(48, 192, 8, 32),
    };
}
