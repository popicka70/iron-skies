using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Unified per-aircraft roster of Pilot, Bombardier, Gunner, and Observer stations
/// (Spec 0095 / ADR-0046). Built once at aircraft load time; all runtime queries
/// (<see cref="IsStationAvailable"/>, <see cref="FindStationIndex"/>,
/// <see cref="BuildCrewAliveMask"/>, <see cref="NextAvailableStation"/>) allocate zero bytes.
/// </summary>
public sealed class CrewManifest
{
    private const int MaxTrackedCrewMembers = 64;

    private readonly CrewStationDefinition[] _stations;
    private readonly string[] _crewMemberIds;

    private CrewManifest(
        string aircraftId,
        CrewStationDefinition[] stations,
        string[] crewMemberIds,
        int bombardierStationIndex,
        int gunnerStationCount,
        int observerStationCount)
    {
        AircraftId = aircraftId;
        _stations = stations;
        _crewMemberIds = crewMemberIds;
        BombardierStationIndex = bombardierStationIndex;
        GunnerStationCount = gunnerStationCount;
        ObserverStationCount = observerStationCount;
        AllCrewAliveMask = crewMemberIds.Length >= 64
            ? ulong.MaxValue
            : (1UL << crewMemberIds.Length) - 1UL;
    }

    public string AircraftId { get; }
    public int StationCount => _stations.Length;
    public CrewStationDefinition this[int index] => _stations[index];
    public ReadOnlySpan<CrewStationDefinition> Stations => _stations;

    public int CrewMemberCount => _crewMemberIds.Length;
    public ulong AllCrewAliveMask { get; }

    public bool HasNonPilotStations => _stations.Length > 1;
    public bool HasNonPilotBombardier => BombardierStationIndex >= 0;
    public int PilotStationIndex => 0;
    public int BombardierStationIndex { get; }
    public int GunnerStationCount { get; }
    public int ObserverStationCount { get; }

    /// <summary>
    /// Returns true only when <paramref name="spec"/> defines a dedicated non-pilot bombardier
    /// compartment. Single-seat pilot-operated sights (<c>posture == "pilot"</c> or
    /// <c>"single-seat-lean"</c> on <c>ar234-b2</c>) strictly return <see langword="false"/>.
    /// </summary>
    public static bool HasDedicatedBombardierStation(BombingSpec? spec)
    {
        if (spec?.Station is null)
        {
            return false;
        }

        string posture = spec.Station.Posture;
        if (string.Equals(posture, "pilot", StringComparison.OrdinalIgnoreCase)
            || string.Equals(posture, "single-seat-lean", StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }

        return spec.Station.IsGlazedNose
            || spec.Sight is BombsightKind.NordenM9
                or BombsightKind.RafMk14
                or BombsightKind.RafSabs
                or BombsightKind.Lotfe7
                or BombsightKind.Lotfe7K
                or BombsightKind.GoerzGv219;
    }

    /// <summary>Loads optional <c>crew.json</c> from <paramref name="directory"/> and builds the manifest.</summary>
    public static CrewManifest LoadFromDirectory(
        string directory,
        string aircraftId,
        BombingSpec? bombingSpec,
        GunMountDefinition[]? gunnerConfig)
    {
        CrewConfig? config = CrewConfigLoader.LoadFromDirectory(directory);
        return Build(aircraftId, bombingSpec, gunnerConfig, config);
    }

    /// <summary>
    /// Builds a unified <see cref="CrewManifest"/> from bombing metadata, defensive gun mounts,
    /// and optional <c>crew.json</c> text (for observer seats and dual-role metadata overrides).
    /// </summary>
    public static CrewManifest Build(
        string aircraftId,
        BombingSpec? bombingSpec,
        GunMountDefinition[]? gunnerConfig,
        string? optionalCrewJson = null)
    {
        CrewConfig? config = string.IsNullOrWhiteSpace(optionalCrewJson)
            ? null
            : CrewConfigLoader.Parse(optionalCrewJson);
        return Build(aircraftId, bombingSpec, gunnerConfig, config);
    }

    /// <summary>
    /// Builds a unified <see cref="CrewManifest"/> from bombing metadata, defensive gun mounts,
    /// and optional parsed <see cref="CrewConfig"/>.
    /// </summary>
    public static CrewManifest Build(
        string aircraftId,
        BombingSpec? bombingSpec,
        GunMountDefinition[]? gunnerConfig,
        CrewConfig? optionalCrewConfig)
    {
        string id = string.IsNullOrWhiteSpace(aircraftId) ? "unknown" : aircraftId.Trim();
        GunMountDefinition[] mounts = gunnerConfig ?? Array.Empty<GunMountDefinition>();
        CrewStationConfigEntry[] configEntries = optionalCrewConfig?.Stations ?? Array.Empty<CrewStationConfigEntry>();

        var overridesById = new Dictionary<string, CrewStationConfigEntry>(StringComparer.Ordinal);
        for (int i = 0; i < configEntries.Length; i++)
        {
            overridesById[configEntries[i].Id] = configEntries[i];
        }

        var stations = new List<CrewStationDefinition>(1 + mounts.Length + configEntries.Length);
        var crewIndexById = new Dictionary<string, int>(StringComparer.Ordinal);
        var crewIds = new List<string>(8);

        int InternCrew(string crewMemberId)
        {
            if (crewIndexById.TryGetValue(crewMemberId, out int existing))
            {
                return existing;
            }

            if (crewIds.Count >= MaxTrackedCrewMembers)
            {
                throw new InvalidOperationException($"{id}: crew manifest exceeds {MaxTrackedCrewMembers} unique crew members.");
            }

            int idx = crewIds.Count;
            crewIndexById[crewMemberId] = idx;
            crewIds.Add(crewMemberId);
            return idx;
        }

        // 1. Pilot station (always index 0, never leaves pilot seat).
        overridesById.TryGetValue("pilot", out CrewStationConfigEntry? pilotOvr);
        string pilotCrewId = pilotOvr?.CrewMemberId ?? "pilot";
        stations.Add(new CrewStationDefinition
        {
            Id = "pilot",
            Kind = CrewStationKind.Pilot,
            DisplayNameKey = pilotOvr?.DisplayNameKey ?? "crew.station.pilot",
            RequiresLeavingPilotSeat = false,
            CrewMemberId = pilotCrewId,
            CrewMemberIndex = InternCrew(pilotCrewId),
            LinkedMountIndex = -1,
            PlanformNormPos = pilotOvr?.PlanformNormPos ?? new PlanformNormPos(0.50, 0.25),
            IsOpenSlipstream = pilotOvr?.IsOpenSlipstream ?? false,
            EyeBody = pilotOvr?.EyeBody,
            UsesSharedCockpit = true,
        });

        // 2. Dedicated Bombardier station (omitted for fighters and single-seat-lean ar234-b2).
        int bombardierIndex = -1;
        if (HasDedicatedBombardierStation(bombingSpec))
        {
            overridesById.TryGetValue("bombardier", out CrewStationConfigEntry? bombOvr);
            string bombCrewId = bombOvr?.CrewMemberId ?? "bombardier";
            bombardierIndex = stations.Count;
            stations.Add(new CrewStationDefinition
            {
                Id = "bombardier",
                Kind = CrewStationKind.Bombardier,
                DisplayNameKey = bombOvr?.DisplayNameKey ?? "crew.station.bombardier",
                RequiresLeavingPilotSeat = true,
                CrewMemberId = bombCrewId,
                CrewMemberIndex = InternCrew(bombCrewId),
                LinkedMountIndex = -1,
                PlanformNormPos = bombOvr?.PlanformNormPos ?? new PlanformNormPos(0.50, 0.08),
                IsOpenSlipstream = bombOvr?.IsOpenSlipstream ?? false,
                EyeBody = bombOvr?.EyeBody ?? bombingSpec!.Station!.EyeBody,
                UsesSharedCockpit = bombOvr?.UsesSharedCockpit ?? false,
            });
        }

        // 3. Defensive Gunner stations in gunners.json order.
        ComputeMountPivotBounds(mounts, out double minX, out double maxX, out double maxAbsY);
        for (int i = 0; i < mounts.Length; i++)
        {
            GunMountDefinition mount = mounts[i];
            overridesById.TryGetValue(mount.Name, out CrewStationConfigEntry? mountOvr);
            string crewId = mountOvr?.CrewMemberId
                ?? (string.IsNullOrWhiteSpace(mount.CrewMemberId) ? $"gunner_{mount.Name}" : mount.CrewMemberId!);
            PlanformNormPos pos = mountOvr?.PlanformNormPos
                ?? mount.PlanformNormPos
                ?? DeriveMountPlanformPos(mount.PivotBody, minX, maxX, maxAbsY);

            stations.Add(new CrewStationDefinition
            {
                Id = mount.Name,
                Kind = CrewStationKind.Gunner,
                DisplayNameKey = mountOvr?.DisplayNameKey ?? $"crew.station.{mount.Name}",
                RequiresLeavingPilotSeat = true,
                CrewMemberId = crewId,
                CrewMemberIndex = InternCrew(crewId),
                LinkedMountIndex = i,
                PlanformNormPos = pos,
                IsOpenSlipstream = mountOvr?.IsOpenSlipstream ?? mount.IsOpenSlipstream,
                EyeBody = mountOvr?.EyeBody,
                UsesSharedCockpit = mountOvr?.UsesSharedCockpit ?? false,
            });
        }

        // 4. Observer / Navigator / Co-Pilot / Radar Operator stations from optional crew.json.
        int observerCount = 0;
        var existingIds = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < stations.Count; i++)
        {
            existingIds.Add(stations[i].Id);
        }

        for (int i = 0; i < configEntries.Length; i++)
        {
            CrewStationConfigEntry entry = configEntries[i];
            if (existingIds.Contains(entry.Id))
            {
                continue;
            }

            if (entry.Kind is not null && entry.Kind != CrewStationKind.Observer)
            {
                continue;
            }

            string crewId = entry.CrewMemberId ?? entry.Id;
            stations.Add(new CrewStationDefinition
            {
                Id = entry.Id,
                Kind = CrewStationKind.Observer,
                DisplayNameKey = entry.DisplayNameKey ?? $"crew.station.{entry.Id}",
                RequiresLeavingPilotSeat = entry.RequiresLeavingPilotSeat ?? true,
                CrewMemberId = crewId,
                CrewMemberIndex = InternCrew(crewId),
                LinkedMountIndex = -1,
                PlanformNormPos = entry.PlanformNormPos ?? new PlanformNormPos(0.50, 0.30),
                IsOpenSlipstream = entry.IsOpenSlipstream ?? false,
                EyeBody = entry.EyeBody,
                UsesSharedCockpit = entry.UsesSharedCockpit,
            });
            existingIds.Add(entry.Id);
            observerCount++;
        }

        return new CrewManifest(
            id,
            stations.ToArray(),
            crewIds.ToArray(),
            bombardierIndex,
            mounts.Length,
            observerCount);
    }

    /// <summary>
    /// Returns true if station <paramref name="stationIdx"/> exists and the crewman assigned to
    /// its <see cref="CrewStationDefinition.CrewMemberId"/> is alive in <paramref name="crewAliveMask"/>.
    /// Zero allocations.
    /// </summary>
    public bool IsStationAvailable(int stationIdx, ulong crewAliveMask)
    {
        if ((uint)stationIdx >= (uint)_stations.Length)
        {
            return false;
        }

        int memberIdx = _stations[stationIdx].CrewMemberIndex;
        if ((uint)memberIdx >= MaxTrackedCrewMembers)
        {
            return false;
        }

        return (crewAliveMask & (1UL << memberIdx)) != 0UL;
    }

    /// <summary>Finds station index by canonical <paramref name="stationId"/>, or <c>-1</c>. Zero allocations.</summary>
    public int FindStationIndex(string stationId)
    {
        for (int i = 0; i < _stations.Length; i++)
        {
            if (string.Equals(_stations[i].Id, stationId, StringComparison.Ordinal))
            {
                return i;
            }
        }

        return -1;
    }

    /// <summary>Finds the gunner station linked to <paramref name="mountIndex"/>, or <c>-1</c>. Zero allocations.</summary>
    public int FindStationByMountIndex(int mountIndex)
    {
        if (mountIndex < 0)
        {
            return -1;
        }

        for (int i = 0; i < _stations.Length; i++)
        {
            if (_stations[i].LinkedMountIndex == mountIndex)
            {
                return i;
            }
        }

        return -1;
    }

    /// <summary>Finds the dense crew member bit index for <paramref name="crewMemberId"/>, or <c>-1</c>.</summary>
    public int FindCrewMemberIndex(string crewMemberId)
    {
        for (int i = 0; i < _crewMemberIds.Length; i++)
        {
            if (string.Equals(_crewMemberIds[i], crewMemberId, StringComparison.Ordinal))
            {
                return i;
            }
        }

        return -1;
    }

    public string CrewMemberIdAt(int crewMemberIndex) => _crewMemberIds[crewMemberIndex];

    /// <summary>Returns the single-bit mask for <paramref name="crewMemberId"/>, or <c>0</c> if unknown.</summary>
    public ulong MaskForCrewMember(string crewMemberId)
    {
        int idx = FindCrewMemberIndex(crewMemberId);
        return idx >= 0 ? (1UL << idx) : 0UL;
    }

    /// <summary>Clears the alive bit for <paramref name="crewMemberId"/>, locking out all stations they man.</summary>
    public ulong ClearCrewMember(ulong crewAliveMask, string crewMemberId) =>
        crewAliveMask & ~MaskForCrewMember(crewMemberId);

    /// <summary>
    /// Computes the live crew bitmask from <paramref name="gunners"/> and pilot status without allocating.
    /// Killing a crewman at any station clears their shared <see cref="CrewStationDefinition.CrewMemberId"/> bit.
    /// </summary>
    public ulong BuildCrewAliveMask(
        GunnerSystem? gunners,
        bool pilotAlive = true,
        ulong extraDeadCrewMask = 0UL)
    {
        ulong mask = AllCrewAliveMask & ~extraDeadCrewMask;
        if (!pilotAlive)
        {
            mask &= ~(1UL << _stations[0].CrewMemberIndex);
        }

        if (gunners is not null)
        {
            for (int i = 0; i < _stations.Length; i++)
            {
                CrewStationDefinition station = _stations[i];
                int mountIdx = station.LinkedMountIndex;
                if ((mountIdx >= 0 && mountIdx < gunners.MountCount
                        && gunners.MountCrewState(mountIdx) == GunnerState.Killed)
                    || !gunners.IsCrewMemberAlive(station.CrewMemberId))
                {
                    mask &= ~(1UL << station.CrewMemberIndex);
                }
            }
        }

        return mask;
    }

    /// <summary>
    /// Cycles to the next available station matching optional <paramref name="filterKind"/>,
    /// returning <c>-1</c> if none is alive. Zero allocations.
    /// </summary>
    public int NextAvailableStation(
        int currentStationIdx,
        ulong crewAliveMask,
        CrewStationKind? filterKind = null,
        int step = 1)
    {
        int count = _stations.Length;
        if (count == 0)
        {
            return -1;
        }

        int dir = step < 0 ? -1 : 1;
        int start = currentStationIdx < 0 || currentStationIdx >= count
            ? (dir > 0 ? count - 1 : 0)
            : currentStationIdx;

        for (int n = 1; n <= count; n++)
        {
            int idx = (start + dir * n) % count;
            if (idx < 0)
            {
                idx += count;
            }

            if (filterKind.HasValue && _stations[idx].Kind != filterKind.Value)
            {
                continue;
            }

            if (IsStationAvailable(idx, crewAliveMask))
            {
                return idx;
            }
        }

        return -1;
    }

    private static void ComputeMountPivotBounds(
        GunMountDefinition[] mounts, out double minX, out double maxX, out double maxAbsY)
    {
        minX = -6.0;
        maxX = 6.0;
        maxAbsY = 1.5;
        if (mounts.Length == 0)
        {
            return;
        }

        minX = mounts[0].PivotBody.X;
        maxX = mounts[0].PivotBody.X;
        maxAbsY = DeterministicMath.Abs(mounts[0].PivotBody.Y);
        for (int i = 1; i < mounts.Length; i++)
        {
            Vec3 p = mounts[i].PivotBody;
            if (p.X < minX) minX = p.X;
            if (p.X > maxX) maxX = p.X;
            double absY = DeterministicMath.Abs(p.Y);
            if (absY > maxAbsY) maxAbsY = absY;
        }

        if (maxX - minX < 2.0)
        {
            minX -= 2.0;
            maxX += 2.0;
        }

        if (maxAbsY < 1.2)
        {
            maxAbsY = 1.2;
        }
    }

    private static PlanformNormPos DeriveMountPlanformPos(
        Vec3 pivotBody, double minX, double maxX, double maxAbsY)
    {
        // Body +X is forward (nose -> y=0.08), -X is aft (tail -> y=0.92).
        double y = 0.08 + 0.84 * ((maxX - pivotBody.X) / (maxX - minX));
        // Body +Y is starboard (right -> x>0.5), -Y is port (left -> x<0.5).
        double x = 0.50 + 0.34 * (pivotBody.Y / maxAbsY);
        return new PlanformNormPos(
            DeterministicMath.Clamp(x, 0.10, 0.90),
            DeterministicMath.Clamp(y, 0.06, 0.94));
    }
}
