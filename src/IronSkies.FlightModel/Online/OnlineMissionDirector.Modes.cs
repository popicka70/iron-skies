using System.Collections.Generic;

namespace IronSkies.FlightModel.Online;

public sealed partial class OnlineMissionDirector
{
    private OnlinePlayMode? _playModeOverride;
    private string? _coopCoalitionOverride;

    /// <summary>Active session play mode (Competitive PvP or Co-op Players vs AI, Spec 0143).</summary>
    public OnlinePlayMode PlayMode => _planeset.PlayMode;

    /// <summary>Mission archetype of the currently active operation.</summary>
    public OnlineMissionProfile MissionProfile => _operation.MissionProfile;

    /// <summary>Player-facing pacing tier of the currently active operation (Spec 0147).</summary>
    public OnlineMissionPace MissionPace => _operation.EffectiveMissionPace;

    /// <summary>Human player coalition ID when <see cref="PlayMode"/> is <see cref="OnlinePlayMode.Coop"/>; empty in PvP.</summary>
    public string CoopPlayerCoalition => _planeset.CoopPlayerCoalitionId;

    /// <summary>Human player coalition index when <see cref="PlayMode"/> is <see cref="OnlinePlayMode.Coop"/>; -1 in PvP.</summary>
    public int CoopPlayerCoalitionIndex => _planeset.CoopPlayerCoalitionIndex;

    /// <summary>Active explicit play-mode override persisted across rotations, if any.</summary>
    public OnlinePlayMode? PlayModeOverride => _playModeOverride;

    /// <summary>
    /// Live switches between Competitive (PvP) and Co-op (Players vs AI) mode.
    /// Any peer currently flying or assigned to a coalition that becomes AI-only is cleanly returned
    /// to the Ready Room and cleared from that coalition so they can select the Co-op side immediately.
    /// </summary>
    public bool SetPlayMode(OnlinePlayMode mode, string? coopCoalitionId = null, bool persistOverride = true)
    {
        string requestedCoop = string.Empty;
        if (mode == OnlinePlayMode.Coop)
        {
            if (!string.IsNullOrWhiteSpace(coopCoalitionId))
            {
                int explicitIdx = _operation.FindCoalitionIndex(coopCoalitionId);
                if (explicitIdx < 0) return false;
                requestedCoop = _operation.Coalitions[explicitIdx].Id;
            }
            else
            {
                requestedCoop = _operation.ResolveEffectiveCoopCoalition();
            }
        }

        int newCoopIdx = mode == OnlinePlayMode.Coop ? _operation.FindCoalitionIndex(requestedCoop) : -1;
        if (mode == OnlinePlayMode.Coop && _connectedPeers.Count > 0)
        {
            var affected = new List<long>();
            foreach (long peerId in _connectedPeers.Keys)
            {
                int col = _planeset.GetPeerCoalitionIndex(peerId);
                if (col >= 0 && col != newCoopIdx) affected.Add(peerId);
            }

            for (int i = 0; i < affected.Count; i++)
            {
                long peerId = affected[i];
                if (_scoreboard.IsPeerInFlight(peerId))
                {
                    FinishSortie(peerId, SortieOutcomeKind.Aborted, landingAirfieldId: null, out _);
                }

                _scoreboard.SetPeerCoalition(peerId, -1, string.Empty);
            }
        }

        if (!_planeset.SetPlayMode(mode, requestedCoop)) return false;

        if (persistOverride)
        {
            _playModeOverride = mode;
            _coopCoalitionOverride = mode == OnlinePlayMode.Coop && !string.IsNullOrWhiteSpace(coopCoalitionId)
                ? requestedCoop
                : null;
        }

        BriefingDirty = RosterDirty = ObjectivesDirty = true;
        return true;
    }

    /// <summary>Clears any persistent server play-mode override so subsequent rotations use each operation's default.</summary>
    public void ClearPlayModeOverride()
    {
        _playModeOverride = null;
        _coopCoalitionOverride = null;
    }

    /// <summary>
    /// Credits a human peer's air-to-air kill against a server-simulated AI aircraft and drains
    /// enemy coalition tickets when <see cref="OperationAiTuning.AirKillTicketDrain"/> is positive.
    /// </summary>
    public int RecordAiAirKill(long killerPeerId, int victimCoalitionIndex, long syntheticVictimId = -1)
    {
        int kCol = _planeset.GetPeerCoalitionIndex(killerPeerId);
        bool sameSide = kCol >= 0 && victimCoalitionIndex >= 0 && kCol == victimCoalitionIndex;
        int delta = _scoreboard.RecordAirKill(killerPeerId, sameSide ? killerPeerId : syntheticVictimId, sameSide);
        if (!sameSide && victimCoalitionIndex >= 0) ApplyAirKillTicketDrain(victimCoalitionIndex);
        RosterDirty = true;
        return delta;
    }

    private void ApplyAirKillTicketDrain(int victimCoalitionIndex)
    {
        int drain = _operation.EffectiveAiTuning.AirKillTicketDrain;
        if (drain > 0) DrainCoalitionTickets(victimCoalitionIndex, drain);
    }

    private void ResolvePlayModeForOperation(OperationDefinition op, out OnlinePlayMode mode, out string coopCoalition)
    {
        mode = _playModeOverride ?? op.DefaultPlayMode;
        if (mode != OnlinePlayMode.Coop)
        {
            coopCoalition = string.Empty;
            return;
        }

        coopCoalition = op.ResolveEffectiveCoopCoalition(_coopCoalitionOverride);
    }
}
