namespace IronSkies.FlightModel.World;

/// <summary>Node classifications inside an <c>ISRN</c> v1 continental railway graph (ADR-0032).</summary>
public enum RailNodeKind : byte
{
    Endpoint = 0,
    Switch = 1,
    Station = 2,
    MarshallingYard = 3,
    TunnelPortal = 4,
    Depot = 5,
    BorderStitch = 6,
    BridgeAbutment = 7,
}

/// <summary>Track hierarchy inside an <c>ISRN</c> v1 railway graph.</summary>
public enum RailTrackClass : byte
{
    MainlineDouble = 0,
    MainlineSingle = 1,
    Branch = 2,
    YardSiding = 3,
    NarrowGauge = 4,
}

/// <summary>Bit flags on a <see cref="RailEdge"/>.</summary>
[Flags]
public enum RailEdgeFlags : byte
{
    None = 0,
    Tunnel = 1 << 0,
    Electrified1944 = 1 << 1,
    Bridge = 1 << 2,
    DoubleTrack = 1 << 3,
    Disused = 1 << 4,
}

/// <summary>Operational role of a <see cref="RailYardRecord"/>.</summary>
public enum RailYardKind : byte
{
    Station = 0,
    MarshallingYard = 1,
    Depot = 2,
    PortTerminal = 3,
}

/// <summary>Graph node stored in <c>ISRN</c> v1 (36 B serialized).</summary>
public readonly record struct RailNode(
    ulong NodeId,
    double EastM,
    double NorthM,
    RailNodeKind Kind,
    byte TrackCount,
    ushort GaugeMm,
    int ActiveFromYmd = 0,
    int ActiveToYmd = 0)
{
    public bool IsActiveOn(MissionDate? date) => RailDateFilter.IsActiveOn(ActiveFromYmd, ActiveToYmd, date);
}

/// <summary>Graph edge stored in <c>ISRN</c> v1 (60 B serialized).</summary>
public readonly record struct RailEdge(
    ulong EdgeId,
    uint StartNodeIndex,
    uint EndNodeIndex,
    uint FirstVertexIndex,
    ushort VertexCount,
    RailTrackClass TrackClass,
    RailEdgeFlags Flags,
    ushort GaugeMm,
    ushort MaxGradeBasisPoints,
    double LengthM,
    double MinCurveRadiusM,
    ulong BridgeStructureId = 0,
    int ActiveFromYmd = 0,
    int ActiveToYmd = 0)
{
    public bool IsTunnel => (Flags & RailEdgeFlags.Tunnel) != 0;
    public bool IsBridge => (Flags & RailEdgeFlags.Bridge) != 0;
    public bool IsDoubleTrack => (Flags & RailEdgeFlags.DoubleTrack) != 0;
    public bool IsElectrified1944 => (Flags & RailEdgeFlags.Electrified1944) != 0;
    public bool IsDisused => (Flags & RailEdgeFlags.Disused) != 0;
    public double MaxGradePct => MaxGradeBasisPoints * 0.01;
    public bool IsActiveOn(MissionDate? date) => RailDateFilter.IsActiveOn(ActiveFromYmd, ActiveToYmd, date);
}

/// <summary>CSR undirected adjacency reference (<c>8 B</c> serialized).</summary>
public readonly record struct RailCsrEdgeRef(uint EdgeIndex, uint NeighborNodeIndex);

/// <summary>Spatial anchor for stations, marshalling yards, depots, and port terminals.</summary>
public sealed record RailYardRecord(
    ulong YardId,
    uint AnchorNodeIndex,
    double EastM,
    double NorthM,
    ushort SidingCount,
    ushort CapacityCars,
    RailYardKind Kind,
    string Name);

/// <summary>Decoded <c>ISRN</c> v1 container passed to <see cref="RailNetworkGraph"/>.</summary>
public sealed class RailNetworkData
{
    public required RailNode[] Nodes { get; init; }
    public required RailEdge[] Edges { get; init; }
    public required double[] VertexEastM { get; init; }
    public required double[] VertexNorthM { get; init; }
    public required RailYardRecord[] Yards { get; init; }
    public required uint[] CsrOffsets { get; init; }
    public required RailCsrEdgeRef[] CsrEdgeRefs { get; init; }
    public ulong SourcePinFingerprint { get; init; }
}

/// <summary>Sampled position and orientation tangent along a <see cref="RailEdge"/>.</summary>
public readonly record struct RailEdgeSample(
    double EastM,
    double NorthM,
    double TangentEast,
    double TangentNorth,
    double DistanceM,
    RailEdgeFlags Flags);

/// <summary>Authoritative sparse record of a bomb/rocket rail cut (ADR-0032).</summary>
public readonly record struct RailCutEntry(
    ulong EdgeId,
    ushort SegmentIndex,
    double DistanceM,
    double RadiusM,
    uint CutTick,
    uint Revision);

/// <summary>Shared YYYYMMDD window checks matching <see cref="MissionDate"/>.</summary>
public static class RailDateFilter
{
    public static bool IsActiveOn(int activeFromYmd, int activeToYmd, MissionDate? date)
    {
        if (date is null)
        {
            return true;
        }

        MissionDate d = date.Value;
        int ymd = d.Year * 10000 + d.Month * 100 + d.Day;
        if (activeFromYmd > 0 && ymd < activeFromYmd)
        {
            return false;
        }

        if (activeToYmd > 0 && ymd > activeToYmd)
        {
            return false;
        }

        return true;
    }
}
