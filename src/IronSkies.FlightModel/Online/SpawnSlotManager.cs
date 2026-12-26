using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Online;

/// <summary>Assigned server-owned spawn pose returned when a sortie slot is reserved.</summary>
public readonly record struct SpawnSlotAssignment(
    int SlotId,
    int AirfieldIndex,
    string AirfieldId,
    SpawnKind Kind,
    int LocalIndex,
    double Lat,
    double Lon,
    double AltitudeM,
    double HeadingDeg,
    double AirspeedMs,
    double LocalAlongMeters,
    double LocalLateralMeters);

/// <summary>
/// Server-owned spawn-slot allocator and clearance manager for parking apron pads,
/// runway threshold slots, and staggered high-altitude air-spawn ingress gates
/// (ADR-0063 / Spec 0127). <see cref="Tick"/> and <see cref="UpdatePeerPosition"/>
/// perform zero heap allocations.
/// </summary>
public sealed class SpawnSlotManager
{
    public const int DefaultApronPadsPerAirfield = 6;
    public const int DefaultRunwaySlotsPerAirfield = 2;
    public const int DefaultAirGateSlotsPerAirfield = 6;
    public const double DefaultGroundTimeoutSeconds = 45.0;
    public const double DefaultAirGateTimeoutSeconds = 15.0;
    public const double DefaultClearanceDistanceMeters = 120.0;

    private const double Wgs84SemiMajorMeters = 6378137.0;
    private const double Wgs84EccentricitySq = 0.0066943799901413165;

    private static readonly double[] WestBayApronAlongs = { 78.0, 114.0, 150.0, 492.0, 530.0, 568.0 };

    private static readonly (double AlongM, double LateralM, double AltOffsetM)[] AirGateStaggerOffsets =
    {
        (   0.0,    0.0,    0.0),
        (-120.0,  180.0,   50.0),
        (-120.0, -180.0,  -50.0),
        (-240.0,  360.0,  100.0),
        (-240.0, -360.0, -100.0),
        (-360.0,    0.0,  150.0),
    };

    private struct AirfieldSlotSlice
    {
        public int StartIndex;
        public int Count;
        public int AirGateCursor;
        public double CenterLat;
        public double CenterLon;
        public double HeadingDeg;
    }

    private struct SpawnSlotRecord
    {
        public int SlotId;
        public int AirfieldIndex;
        public SpawnKind Kind;
        public int LocalIndex;
        public double Lat;
        public double Lon;
        public double AltitudeM;
        public double HeadingDeg;
        public double AirspeedMs;
        public double LocalAlongMeters;
        public double LocalLateralMeters;
        public long ReservedByPeerId;
        public double ReservedElapsedSeconds;
        public double TimeoutSeconds;
        public bool Enabled;
    }

    private readonly OperationDefinition _operation;
    private readonly AirfieldSlotSlice[] _slices;
    private readonly SpawnSlotRecord[] _slots;

    public SpawnSlotManager(
        OperationDefinition operation,
        AirfieldCatalog? airfieldCatalog = null,
        int apronPadsPerAirfield = DefaultApronPadsPerAirfield,
        int runwaySlotsPerAirfield = DefaultRunwaySlotsPerAirfield,
        double groundTimeoutSeconds = DefaultGroundTimeoutSeconds,
        double airGateTimeoutSeconds = DefaultAirGateTimeoutSeconds,
        double clearanceDistanceMeters = DefaultClearanceDistanceMeters)
    {
        _operation = operation ?? throw new ArgumentNullException(nameof(operation));
        ApronPadsPerAirfield = apronPadsPerAirfield < 1 ? DefaultApronPadsPerAirfield : apronPadsPerAirfield;
        RunwaySlotsPerAirfield = runwaySlotsPerAirfield < 1 ? DefaultRunwaySlotsPerAirfield : runwaySlotsPerAirfield;
        GroundTimeoutSeconds = groundTimeoutSeconds > 0.0 ? groundTimeoutSeconds : DefaultGroundTimeoutSeconds;
        AirGateTimeoutSeconds = airGateTimeoutSeconds > 0.0 ? airGateTimeoutSeconds : DefaultAirGateTimeoutSeconds;
        ClearanceDistanceMeters = clearanceDistanceMeters > 0.0 ? clearanceDistanceMeters : DefaultClearanceDistanceMeters;

        _slices = new AirfieldSlotSlice[operation.Airfields.Length];
        var builtSlots = new List<SpawnSlotRecord>(operation.Airfields.Length * 14);
        int nextSlotId = 1;

        for (int a = 0; a < operation.Airfields.Length; a++)
        {
            OperationAirfieldDef afDef = operation.Airfields[a];
            ResolveAirfieldGeometry(afDef, operation, airfieldCatalog, out double centerLat, out double centerLon,
                out double headingDeg, out double lengthM, out double widthM);

            int sliceStart = builtSlots.Count;

            if ((afDef.SpawnModes & SpawnModeFlags.Apron) != 0)
            {
                // Graded dispersal aprons lie on the west/left side of the strip (-22..-54 m);
                // -36 m on a 44 m strip stays clear of both the runway (-22 m) and buildings (-44..-94 m).
                double lateral = -(widthM * 0.5 + 14.0);
                bool useDualWestBays = lengthM >= 650.0 && ApronPadsPerAirfield <= WestBayApronAlongs.Length;
                double firstAlong = DeterministicMath.Min(78.0, lengthM * 0.12);
                double usableSpan = DeterministicMath.Max(35.0 * DeterministicMath.Max(1, ApronPadsPerAirfield - 1), lengthM - firstAlong - 80.0);
                double spacing = ApronPadsPerAirfield > 1 ? usableSpan / (ApronPadsPerAirfield - 1) : 0.0;

                for (int p = 0; p < ApronPadsPerAirfield; p++)
                {
                    double along = useDualWestBays ? WestBayApronAlongs[p] : firstAlong + p * spacing;
                    double alongCentered = along - lengthM * 0.5;
                    OffsetGeodetic(centerLat, centerLon, headingDeg, alongCentered, lateral, out double lat, out double lon);
                    builtSlots.Add(new SpawnSlotRecord
                    {
                        SlotId = nextSlotId++,
                        AirfieldIndex = a,
                        Kind = SpawnKind.ApronPad,
                        LocalIndex = p,
                        Lat = lat,
                        Lon = lon,
                        AltitudeM = 0.0,
                        HeadingDeg = headingDeg,
                        AirspeedMs = 0.0,
                        LocalAlongMeters = along,
                        LocalLateralMeters = lateral,
                        TimeoutSeconds = GroundTimeoutSeconds,
                        Enabled = true,
                    });
                }
            }

            if ((afDef.SpawnModes & SpawnModeFlags.Runway) != 0)
            {
                double leadAlong = DeterministicMath.Min(AirfieldPlacementSpec.SpawnAlongMeters, lengthM * 0.25);
                for (int r = 0; r < RunwaySlotsPerAirfield; r++)
                {
                    double along = DeterministicMath.Max(20.0, leadAlong - r * 65.0);
                    double alongCentered = along - lengthM * 0.5;
                    OffsetGeodetic(centerLat, centerLon, headingDeg, alongCentered, 0.0, out double lat, out double lon);
                    builtSlots.Add(new SpawnSlotRecord
                    {
                        SlotId = nextSlotId++,
                        AirfieldIndex = a,
                        Kind = SpawnKind.RunwayThreshold,
                        LocalIndex = r,
                        Lat = lat,
                        Lon = lon,
                        AltitudeM = 0.0,
                        HeadingDeg = headingDeg,
                        AirspeedMs = 0.0,
                        LocalAlongMeters = along,
                        LocalLateralMeters = 0.0,
                        TimeoutSeconds = GroundTimeoutSeconds,
                        Enabled = true,
                    });
                }
            }

            if ((afDef.SpawnModes & SpawnModeFlags.AirGate) != 0 && afDef.AirSpawnGate is { } gate)
            {
                for (int g = 0; g < AirGateStaggerOffsets.Length; g++)
                {
                    var (alongM, lateralM, altOffsetM) = AirGateStaggerOffsets[g];
                    OffsetGeodetic(gate.Lat, gate.Lon, gate.HeadingDeg, alongM, lateralM, out double lat, out double lon);
                    double alt = DeterministicMath.Clamp(gate.AltitudeM + altOffsetM, 200.0, 20_000.0);
                    builtSlots.Add(new SpawnSlotRecord
                    {
                        SlotId = nextSlotId++,
                        AirfieldIndex = a,
                        Kind = SpawnKind.AirSpawnGate,
                        LocalIndex = g,
                        Lat = lat,
                        Lon = lon,
                        AltitudeM = alt,
                        HeadingDeg = gate.HeadingDeg,
                        AirspeedMs = gate.SpeedMs,
                        LocalAlongMeters = alongM,
                        LocalLateralMeters = lateralM,
                        TimeoutSeconds = AirGateTimeoutSeconds,
                        Enabled = true,
                    });
                }
            }

            _slices[a] = new AirfieldSlotSlice
            {
                StartIndex = sliceStart,
                Count = builtSlots.Count - sliceStart,
                AirGateCursor = 0,
                CenterLat = centerLat,
                CenterLon = centerLon,
                HeadingDeg = headingDeg,
            };
        }

        _slots = builtSlots.ToArray();
    }

    public int ApronPadsPerAirfield { get; }
    public int RunwaySlotsPerAirfield { get; }
    public double GroundTimeoutSeconds { get; }
    public double AirGateTimeoutSeconds { get; }
    public double ClearanceDistanceMeters { get; }
    public int TotalSlotCount => _slots.Length;

    public (double Lat, double Lon, double HeadingDeg) GetAirfieldCenter(int airfieldIndex)
    {
        if (airfieldIndex < 0 || airfieldIndex >= _slices.Length)
        {
            return (0.0, 0.0, 0.0);
        }

        ref readonly AirfieldSlotSlice slice = ref _slices[airfieldIndex];
        return (slice.CenterLat, slice.CenterLon, slice.HeadingDeg);
    }

    public bool TryReserveSlot(
        int airfieldIndex,
        SpawnKind kind,
        long peerId,
        out SpawnSlotAssignment assignment)
    {
        assignment = default;
        if (peerId == 0 || airfieldIndex < 0 || airfieldIndex >= _slices.Length)
        {
            return false;
        }

        ReleasePeerSlots(peerId);

        ref AirfieldSlotSlice slice = ref _slices[airfieldIndex];
        int start = slice.StartIndex;
        int end = start + slice.Count;

        if (kind == SpawnKind.AirSpawnGate)
        {
            int airGateCount = 0;
            int firstAirGate = -1;
            for (int i = start; i < end; i++)
            {
                if (_slots[i].Kind == SpawnKind.AirSpawnGate)
                {
                    if (firstAirGate < 0)
                    {
                        firstAirGate = i;
                    }

                    airGateCount++;
                }
            }

            if (airGateCount == 0 || firstAirGate < 0)
            {
                return false;
            }

            for (int step = 0; step < airGateCount; step++)
            {
                int idx = firstAirGate + ((slice.AirGateCursor + step) % airGateCount);
                ref SpawnSlotRecord slot = ref _slots[idx];
                if (slot.Enabled && slot.ReservedByPeerId == 0)
                {
                    slot.ReservedByPeerId = peerId;
                    slot.ReservedElapsedSeconds = 0.0;
                    slice.AirGateCursor = (slice.AirGateCursor + step + 1) % airGateCount;
                    assignment = ToAssignment(in slot);
                    return true;
                }
            }

            return false;
        }

        for (int i = start; i < end; i++)
        {
            ref SpawnSlotRecord slot = ref _slots[i];
            if (slot.Kind == kind && slot.Enabled && slot.ReservedByPeerId == 0)
            {
                slot.ReservedByPeerId = peerId;
                slot.ReservedElapsedSeconds = 0.0;
                assignment = ToAssignment(in slot);
                return true;
            }
        }

        return false;
    }

    public int CountFreeSlots(int airfieldIndex, SpawnKind kind)
    {
        if (airfieldIndex < 0 || airfieldIndex >= _slices.Length)
        {
            return 0;
        }

        ref readonly AirfieldSlotSlice slice = ref _slices[airfieldIndex];
        int free = 0;
        for (int i = slice.StartIndex; i < slice.StartIndex + slice.Count; i++)
        {
            ref readonly SpawnSlotRecord slot = ref _slots[i];
            if (slot.Kind == kind && slot.Enabled && slot.ReservedByPeerId == 0)
            {
                free++;
            }
        }

        return free;
    }

    public bool IsSlotReserved(int slotId)
    {
        int idx = slotId - 1;
        return idx >= 0 && idx < _slots.Length && _slots[idx].ReservedByPeerId != 0;
    }

    public bool ReleaseSlot(int slotId)
    {
        int idx = slotId - 1;
        if (idx < 0 || idx >= _slots.Length || _slots[idx].ReservedByPeerId == 0)
        {
            return false;
        }

        _slots[idx].ReservedByPeerId = 0;
        _slots[idx].ReservedElapsedSeconds = 0.0;
        return true;
    }

    public int ReleasePeerSlots(long peerId)
    {
        if (peerId == 0)
        {
            return 0;
        }

        int released = 0;
        for (int i = 0; i < _slots.Length; i++)
        {
            if (_slots[i].ReservedByPeerId == peerId)
            {
                _slots[i].ReservedByPeerId = 0;
                _slots[i].ReservedElapsedSeconds = 0.0;
                released++;
            }
        }

        return released;
    }

    /// <summary>
    /// Checks if <paramref name="peerId"/> has moved beyond <see cref="ClearanceDistanceMeters"/>
    /// from its reserved slot, releasing the slot immediately for the next pilot. Zero allocations.
    /// </summary>
    public int UpdatePeerPosition(long peerId, double currentLat, double currentLon)
    {
        if (peerId == 0 || !double.IsFinite(currentLat) || !double.IsFinite(currentLon))
        {
            return 0;
        }

        int released = 0;
        for (int i = 0; i < _slots.Length; i++)
        {
            ref SpawnSlotRecord slot = ref _slots[i];
            if (slot.ReservedByPeerId != peerId)
            {
                continue;
            }

            double distM = HorizontalDistanceMeters(slot.Lat, slot.Lon, currentLat, currentLon);
            if (distM >= ClearanceDistanceMeters)
            {
                slot.ReservedByPeerId = 0;
                slot.ReservedElapsedSeconds = 0.0;
                released++;
            }
        }

        return released;
    }

    /// <summary>Advances reservation timers and expires stale holds. Performs zero allocations.</summary>
    public void Tick(double dt)
    {
        if (dt <= 0.0 || !double.IsFinite(dt))
        {
            return;
        }

        for (int i = 0; i < _slots.Length; i++)
        {
            ref SpawnSlotRecord slot = ref _slots[i];
            if (slot.ReservedByPeerId == 0)
            {
                continue;
            }

            slot.ReservedElapsedSeconds += dt;
            if (slot.ReservedElapsedSeconds >= slot.TimeoutSeconds)
            {
                slot.ReservedByPeerId = 0;
                slot.ReservedElapsedSeconds = 0.0;
            }
        }
    }

    /// <summary>Deterministic WGS84 local-tangent horizontal distance in metres (zero allocations).</summary>
    public static double HorizontalDistanceMeters(double lat1Deg, double lon1Deg, double lat2Deg, double lon2Deg)
    {
        double meanLatRad = 0.5 * (lat1Deg + lat2Deg) * DeterministicMath.DegToRad;
        ComputeWgs84Radii(meanLatRad, out double rm, out double rn, out double cosLat);
        double dNorth = (lat2Deg - lat1Deg) * DeterministicMath.DegToRad * rm;
        double dEast = (lon2Deg - lon1Deg) * DeterministicMath.DegToRad * rn * DeterministicMath.Max(1e-6, cosLat);
        return DeterministicMath.Sqrt(dEast * dEast + dNorth * dNorth);
    }

    private SpawnSlotAssignment ToAssignment(in SpawnSlotRecord slot) => new(
        slot.SlotId,
        slot.AirfieldIndex,
        _operation.Airfields[slot.AirfieldIndex].AirfieldId,
        slot.Kind,
        slot.LocalIndex,
        slot.Lat,
        slot.Lon,
        slot.AltitudeM,
        slot.HeadingDeg,
        slot.AirspeedMs,
        slot.LocalAlongMeters,
        slot.LocalLateralMeters);

    private static void ResolveAirfieldGeometry(
        OperationAirfieldDef afDef,
        OperationDefinition operation,
        AirfieldCatalog? catalog,
        out double lat,
        out double lon,
        out double headingDeg,
        out double lengthM,
        out double widthM)
    {
        AirfieldSpec? spec = catalog?.FindById(afDef.AirfieldId);
        if (spec is not null)
        {
            if (spec.Runways is { Length: > 0 } rwys)
            {
                lat = rwys[0].Latitude;
                lon = rwys[0].Longitude;
                headingDeg = OperationDefinition.NormalizeDegrees(rwys[0].HeadingDeg);
                lengthM = rwys[0].LengthMeters;
                widthM = rwys[0].WidthMeters;
            }
            else
            {
                lat = spec.Latitude;
                lon = spec.Longitude;
                headingDeg = OperationDefinition.NormalizeDegrees(spec.HeadingDeg);
                lengthM = spec.LengthMeters;
                widthM = spec.WidthMeters;
            }

            return;
        }

        // Deterministic fallback for headless unit tests without full airfields.json loaded.
        for (int s = 0; s < operation.Sectors.Length; s++)
        {
            string[] ids = operation.Sectors[s].AirfieldIds;
            for (int k = 0; k < ids.Length; k++)
            {
                if (string.Equals(ids[k], afDef.AirfieldId, StringComparison.OrdinalIgnoreCase))
                {
                    lat = operation.Sectors[s].Lat;
                    lon = operation.Sectors[s].Lon;
                    headingDeg = 0.0;
                    lengthM = AirfieldCatalog.DefaultLengthMeters;
                    widthM = AirfieldCatalog.DefaultWidthMeters;
                    return;
                }
            }
        }

        lat = operation.AoBounds.CenterLat;
        lon = operation.AoBounds.CenterLon;
        headingDeg = 0.0;
        lengthM = AirfieldCatalog.DefaultLengthMeters;
        widthM = AirfieldCatalog.DefaultWidthMeters;
    }

    private static void OffsetGeodetic(
        double originLatDeg,
        double originLonDeg,
        double headingDeg,
        double alongMeters,
        double lateralRightMeters,
        out double latDeg,
        out double lonDeg)
    {
        double hdgRad = headingDeg * DeterministicMath.DegToRad;
        double fwdE = DeterministicMath.Sin(hdgRad);
        double fwdN = DeterministicMath.Cos(hdgRad);
        double rightE = fwdN;
        double rightN = -fwdE;

        double eastM = alongMeters * fwdE + lateralRightMeters * rightE;
        double northM = alongMeters * fwdN + lateralRightMeters * rightN;

        double latRad = originLatDeg * DeterministicMath.DegToRad;
        ComputeWgs84Radii(latRad, out double rm, out double rn, out double cosLat);

        latDeg = DeterministicMath.Clamp(originLatDeg + (northM / rm) / DeterministicMath.DegToRad, -89.999, 89.999);
        lonDeg = originLonDeg + (eastM / (rn * DeterministicMath.Max(1e-6, cosLat))) / DeterministicMath.DegToRad;
        if (lonDeg > 180.0) lonDeg -= 360.0;
        if (lonDeg < -180.0) lonDeg += 360.0;
    }

    private static void ComputeWgs84Radii(double latRad, out double rm, out double rn, out double cosLat)
    {
        double sinLat = DeterministicMath.Sin(latRad);
        cosLat = DeterministicMath.Cos(latRad);
        double denom = DeterministicMath.Sqrt(1.0 - Wgs84EccentricitySq * sinLat * sinLat);
        rn = Wgs84SemiMajorMeters / denom;
        rm = Wgs84SemiMajorMeters * (1.0 - Wgs84EccentricitySq) / (denom * denom * denom);
    }
}
