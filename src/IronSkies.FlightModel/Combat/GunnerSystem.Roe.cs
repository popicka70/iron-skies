namespace IronSkies.FlightModel.Combat;

public sealed partial class GunnerSystem
{
    public const double RangeBandCloseM = 350.0;
    public const double RangeBandNormalM = 650.0;
    public const double RangeBandLongM = 1000.0;

    private const int MaxExtraKilledCrewIds = 16;

    private GunnerRoe _roe = GunnerRoe.FireAtWill;
    private GunnerRangeBand _rangeBand = GunnerRangeBand.Long;
    private readonly string?[] _extraKilledCrewIds = new string?[MaxExtraKilledCrewIds];
    private int _extraKilledCrewCount;

    /// <summary>Current AI rules of engagement for unmanned defensive mounts.</summary>
    public GunnerRoe Roe => _roe;

    /// <summary>Current AI opening-fire range band for unmanned defensive mounts.</summary>
    public GunnerRangeBand RangeBand => _rangeBand;

    /// <summary>Current AI opening-fire range threshold in metres.</summary>
    public double EffectiveRangeMeters => GetRangeBandMeters(_rangeBand);

    /// <summary>Maps a <see cref="GunnerRangeBand"/> to its engagement range in metres (350 / 650 / 1000 m).</summary>
    public static double GetRangeBandMeters(GunnerRangeBand band) => band switch
    {
        GunnerRangeBand.Close => RangeBandCloseM,
        GunnerRangeBand.Normal => RangeBandNormalM,
        GunnerRangeBand.Long => RangeBandLongM,
        _ => RangeBandNormalM,
    };

    public void SetRoe(GunnerRoe roe) => _roe = roe;

    public void SetRangeBand(GunnerRangeBand band) => _rangeBand = band;

    /// <summary>Cycles AI rules of engagement (<see cref="GunnerRoe.FireAtWill"/> ↔ <see cref="GunnerRoe.HoldFire"/>).</summary>
    public GunnerRoe CycleRoe()
    {
        _roe = _roe == GunnerRoe.FireAtWill ? GunnerRoe.HoldFire : GunnerRoe.FireAtWill;
        return _roe;
    }

    /// <summary>Cycles AI range band (<c>Close → Normal → Long → Close</c>).</summary>
    public GunnerRangeBand CycleRangeBand()
    {
        _rangeBand = _rangeBand switch
        {
            GunnerRangeBand.Close => GunnerRangeBand.Normal,
            GunnerRangeBand.Normal => GunnerRangeBand.Long,
            _ => GunnerRangeBand.Close,
        };
        return _rangeBand;
    }

    /// <summary>
    /// Returns true if <paramref name="crewMemberId"/> has not been killed (checking both linked
    /// gun mounts and non-gunner crew casualties). Zero allocations.
    /// </summary>
    public bool IsCrewMemberAlive(string crewMemberId)
    {
        if (string.IsNullOrWhiteSpace(crewMemberId))
        {
            return true;
        }

        for (int i = 0; i < _mounts.Length; i++)
        {
            if (string.Equals(EffectiveCrewMemberId(_mounts[i]), crewMemberId, StringComparison.Ordinal))
            {
                if (_mounts[i].Crew == GunnerState.Killed)
                {
                    return false;
                }
            }
        }

        for (int i = 0; i < _extraKilledCrewCount; i++)
        {
            if (string.Equals(_extraKilledCrewIds[i], crewMemberId, StringComparison.Ordinal))
            {
                return false;
            }
        }

        return true;
    }

    /// <summary>
    /// Marks <paramref name="crewMemberId"/> killed across every mount manned by that crewman
    /// (dual-role linkage, e.g. Bombardier + Chin + Cheek) and records non-gunner casualties.
    /// Returns true if at least one linked mount was affected. Zero allocations.
    /// </summary>
    public bool KillCrewMember(string crewMemberId)
    {
        if (string.IsNullOrWhiteSpace(crewMemberId))
        {
            return false;
        }

        bool matchedMount = false;
        for (int i = 0; i < _mounts.Length; i++)
        {
            MountState m = _mounts[i];
            if (string.Equals(EffectiveCrewMemberId(m), crewMemberId, StringComparison.Ordinal))
            {
                m.CrewHealth = 0.0;
                m.Crew = GunnerState.Killed;
                m.ManualTrigger = false;
                m.IsReloading = false;
                matchedMount = true;
            }
        }

        if (!matchedMount)
        {
            bool alreadyTracked = false;
            for (int i = 0; i < _extraKilledCrewCount; i++)
            {
                if (string.Equals(_extraKilledCrewIds[i], crewMemberId, StringComparison.Ordinal))
                {
                    alreadyTracked = true;
                    break;
                }
            }

            if (!alreadyTracked && _extraKilledCrewCount < MaxExtraKilledCrewIds)
            {
                _extraKilledCrewIds[_extraKilledCrewCount++] = crewMemberId;
            }
        }

        return matchedMount;
    }

    private bool CanAiEngageByRoe(double targetRangeM) =>
        _roe == GunnerRoe.FireAtWill && targetRangeM <= GetRangeBandMeters(_rangeBand);

    private void PropagateCrewState(MountState source)
    {
        string? sharedId = source.Def.CrewMemberId;
        if (string.IsNullOrWhiteSpace(sharedId))
        {
            return;
        }

        for (int i = 0; i < _mounts.Length; i++)
        {
            MountState other = _mounts[i];
            if (ReferenceEquals(other, source))
            {
                continue;
            }

            if (string.Equals(other.Def.CrewMemberId, sharedId, StringComparison.Ordinal))
            {
                other.CrewHealth = source.CrewHealth;
                other.Crew = source.Crew;
                if (source.Crew == GunnerState.Killed)
                {
                    other.ManualTrigger = false;
                    other.IsReloading = false;
                }
            }
        }
    }

    private static string EffectiveCrewMemberId(MountState m) =>
        string.IsNullOrWhiteSpace(m.Def.CrewMemberId) ? m.Def.Name : m.Def.CrewMemberId!;
}
