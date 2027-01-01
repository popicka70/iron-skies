using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AirframeDamageState
{
    public const int ControlRunCount = 4;     // 0=Elevator, 1=Rudder, 2=AileronL, 3=AileronR
    public const int TrimAxisCount = 3;       // 0=Elevator, 1=Aileron, 2=Rudder
    public const int MovableSurfaceCount = 7; // AileronL/R, FlapL/R, ElevatorL/R, Rudder
    public const double MaxWingFatigue = 0.65;

    private readonly ControlLinkageState[] _controlRunState = new ControlLinkageState[ControlRunCount];
    private readonly double[] _controlRunTravelCap = { 1.0, 1.0, 1.0, 1.0 };
    private readonly double[] _controlRunJammedDeflection = new double[ControlRunCount];
    private readonly int[] _initialRunRedundancy = { 1, 1, 1, 1 };
    private readonly int[] _runRedundancy = { 1, 1, 1, 1 };
    private readonly double[] _trimTabIntegrity = { 1.0, 1.0, 1.0 };
    private readonly double[] _massBalanceIntegrity = { 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0 };
    private readonly double[] _surfaceRestrictedCap = { 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0 };
    private readonly double[] _lastSurfaceDeflection = new double[MovableSurfaceCount];

    private readonly double[] _wingFatigue = new double[2];
    private readonly double[] _sparThermalStrengthFactor = { 1.0, 1.0 };
    private readonly double[] _partFlutterFatigue = new double[MovableSurfaceCount];
    private readonly double[] _wingFlutterFatigue = new double[2];
    private readonly double[] _tailFlutterFatigue = new double[2];

    private byte _engineControlsStuckMask;
    private AirframeDamageEventFlags _events;
    private AirframeDamageEventFlags _pendingAudioEvents;
    private double _lastBlastBodyY;
    private double _lastBlastStrength;
    private StructuralArchetype _structuralArchetype = StructuralArchetype.SingleSparMetal;
    private bool _davisWingOverride;
    private ControlLinkageKind _linkageKind = ControlLinkageKind.Cable;

    /// <summary>Configured structural archetype (Spec 0157).</summary>
    public StructuralArchetype StructuralArchetype => _structuralArchetype;

    /// <summary>True for the B-24J high-aspect-ratio Davis wing residual-bending override.</summary>
    public bool DavisWingOverride => _davisWingOverride;

    /// <summary>Configured primary control linkage construction (cable, pushrod, or mixed).</summary>
    public ControlLinkageKind LinkageKind => _linkageKind;

    /// <summary>Bitmask (bits 0..3) of engines whose throttle/mixture/radiator linkages are stuck.</summary>
    public byte EngineControlsStuckMask => _engineControlsStuckMask;

    /// <summary>Accumulated zero-alloc deterministic simulation event flags (Spec 0157).</summary>
    public AirframeDamageEventFlags Events => _events;

    /// <summary>Returns true if <paramref name="flag"/> has been raised since the last <see cref="ClearEvents"/>.</summary>
    public bool HasEvent(AirframeDamageEventFlags flag) =>
        flag != AirframeDamageEventFlags.None && (_events & flag) == flag;

    /// <summary>Raises deterministic event bitflag(s) without heap allocation.</summary>
    public void RaiseEvent(AirframeDamageEventFlags flags)
    {
        if (flags != AirframeDamageEventFlags.None)
        {
            _events |= flags;
            _pendingAudioEvents |= flags;
        }
    }

    /// <summary>Latest blast origin lateral body offset (m, +Y right) for directional audio (Spec 0186).</summary>
    public double LastBlastBodyY => _lastBlastBodyY;

    /// <summary>Latest normalized blast impact strength [0.25..1.5] for audio (Spec 0186).</summary>
    public double LastBlastStrength => _lastBlastStrength;

    /// <summary>Records blast shock audio metadata and raises <see cref="AirframeDamageEventFlags.BlastShockHit"/> (0 B alloc).</summary>
    public void RecordBlastAudioImpact(double blastBodyY, double strength)
    {
        _lastBlastBodyY = double.IsFinite(blastBodyY) ? blastBodyY : 0.0;
        _lastBlastStrength = double.IsFinite(strength) ? DeterministicMath.Clamp(strength, 0.25, 1.5) : 0.85;
        RaiseEvent(AirframeDamageEventFlags.BlastShockHit);
    }

    /// <summary>Returns and clears audio-only event cues without disturbing latched <see cref="Events"/> (Spec 0160).</summary>
    public AirframeDamageEventFlags ConsumeAudioEvents()
    {
        AirframeDamageEventFlags current = _pendingAudioEvents;
        _pendingAudioEvents = AirframeDamageEventFlags.None;
        return current;
    }

    /// <summary>Returns all currently raised event flags and clears them (zero allocations).</summary>
    public AirframeDamageEventFlags ConsumeEvents()
    {
        AirframeDamageEventFlags current = _events;
        _events = AirframeDamageEventFlags.None;
        _pendingAudioEvents = AirframeDamageEventFlags.None;
        return current;
    }

    /// <summary>Clears all latched simulation event flags.</summary>
    public void ClearEvents()
    {
        _events = AirframeDamageEventFlags.None;
        _pendingAudioEvents = AirframeDamageEventFlags.None;
    }

    private void ResetControlsAndStructure()
    {
        for (int i = 0; i < ControlRunCount; i++)
        {
            _controlRunState[i] = ControlLinkageState.Intact;
            _controlRunTravelCap[i] = 1.0;
            _controlRunJammedDeflection[i] = 0.0;
            _runRedundancy[i] = _initialRunRedundancy[i];
        }
        for (int i = 0; i < TrimAxisCount; i++)
        {
            _trimTabIntegrity[i] = 1.0;
        }
        for (int i = 0; i < MovableSurfaceCount; i++)
        {
            _massBalanceIntegrity[i] = 1.0;
            _surfaceRestrictedCap[i] = 1.0;
            _lastSurfaceDeflection[i] = 0.0;
            _partFlutterFatigue[i] = 0.0;
        }
        for (int s = 0; s < 2; s++)
        {
            _wingFatigue[s] = 0.0;
            _sparThermalStrengthFactor[s] = 1.0;
            _wingFlutterFatigue[s] = 0.0;
            _tailFlutterFatigue[s] = 0.0;
        }
        _engineControlsStuckMask = 0;
        _events = AirframeDamageEventFlags.None;
        _pendingAudioEvents = AirframeDamageEventFlags.None;
        _lastBlastBodyY = 0.0;
        _lastBlastStrength = 0.0;
    }

    /// <summary>Configures structural archetype, Davis override, linkage kind, and initial cable redundancy.</summary>
    public void ConfigureControlAndStructureProfile(
        StructuralArchetype archetype,
        bool davisWingOverride,
        ControlLinkageKind linkageKind,
        int elevRedundancy,
        int rudRedundancy,
        int ailRedundancy)
    {
        _structuralArchetype = archetype;
        _davisWingOverride = davisWingOverride;
        _linkageKind = linkageKind;

        _initialRunRedundancy[(int)ControlRunAxis.Elevator] = System.Math.Clamp(elevRedundancy, 1, 4);
        _initialRunRedundancy[(int)ControlRunAxis.Rudder] = System.Math.Clamp(rudRedundancy, 1, 4);
        int clampedAil = System.Math.Clamp(ailRedundancy, 1, 4);
        _initialRunRedundancy[(int)ControlRunAxis.AileronL] = clampedAil;
        _initialRunRedundancy[(int)ControlRunAxis.AileronR] = clampedAil;

        for (int i = 0; i < ControlRunCount; i++)
        {
            _runRedundancy[i] = _initialRunRedundancy[i];
        }
    }

    private bool ControlsAndStructureAreIntact =>
        PilotIsIntact
        && _engineControlsStuckMask == 0
        && _wingFatigue[0] == 0.0 && _wingFatigue[1] == 0.0
        && _sparThermalStrengthFactor[0] == 1.0 && _sparThermalStrengthFactor[1] == 1.0
        && _wingFlutterFatigue[0] == 0.0 && _wingFlutterFatigue[1] == 0.0
        && _tailFlutterFatigue[0] == 0.0 && _tailFlutterFatigue[1] == 0.0
        && _controlRunState[0] == ControlLinkageState.Intact
        && _controlRunState[1] == ControlLinkageState.Intact
        && _controlRunState[2] == ControlLinkageState.Intact
        && _controlRunState[3] == ControlLinkageState.Intact
        && _trimTabIntegrity[0] == 1.0 && _trimTabIntegrity[1] == 1.0 && _trimTabIntegrity[2] == 1.0
        && AllMassBalancesAndCapsIntact();

    private bool AllMassBalancesAndCapsIntact()
    {
        for (int i = 0; i < MovableSurfaceCount; i++)
        {
            if (_massBalanceIntegrity[i] < 1.0 || _surfaceRestrictedCap[i] < 1.0 || _partFlutterFatigue[i] > 0.0)
            {
                return false;
            }
        }
        return true;
    }

    /// <summary>True when any per-axis linkage run, trim tab, or movable surface travel cap is degraded.</summary>
    public bool HasControlLinkageOrTrimDamage()
    {
        for (int i = 0; i < ControlRunCount; i++)
        {
            if (_controlRunState[i] != ControlLinkageState.Intact)
            {
                return true;
            }
        }
        for (int i = 0; i < TrimAxisCount; i++)
        {
            if (_trimTabIntegrity[i] < 1.0)
            {
                return true;
            }
        }
        for (int i = 0; i < MovableSurfaceCount; i++)
        {
            if (_surfaceRestrictedCap[i] < 1.0)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Current mechanical state of control run <paramref name="axis"/>.</summary>
    public ControlLinkageState GetControlRunState(ControlRunAxis axis) => _controlRunState[(int)axis];

    /// <summary>Maximum normalized travel (0..1) allowed by control run <paramref name="axis"/>.</summary>
    public double GetControlRunTravelCap(ControlRunAxis axis) => _controlRunTravelCap[(int)axis];

    /// <summary>Latched normalized deflection when control run <paramref name="axis"/> is <see cref="ControlLinkageState.Jammed"/>.</summary>
    public double GetControlRunJammedDeflection(ControlRunAxis axis) => _controlRunJammedDeflection[(int)axis];

    /// <summary>Remaining redundant linkage paths for <paramref name="axis"/> (e.g. 2 -&gt; 1 -&gt; 0 on B-17G elevator/rudder).</summary>
    public int GetControlRunRedundancy(ControlRunAxis axis) => _runRedundancy[(int)axis];

    /// <summary>Remaining cable redundancy by Spec 0157 axis group: 0=elevator, 1=rudder, 2=aileron (max of L/R).</summary>
    public int GetCableRedundancy(int axisGroup) => axisGroup switch
    {
        0 => _runRedundancy[(int)ControlRunAxis.Elevator],
        1 => _runRedundancy[(int)ControlRunAxis.Rudder],
        2 => System.Math.Max(_runRedundancy[(int)ControlRunAxis.AileronL], _runRedundancy[(int)ControlRunAxis.AileronR]),
        _ => 0,
    };

    /// <summary>Configured initial cable redundancy by Spec 0157 axis group: 0=elevator, 1=rudder, 2=aileron.</summary>
    public int InitialCableRedundancy(int axisGroup) => axisGroup switch
    {
        0 => _initialRunRedundancy[(int)ControlRunAxis.Elevator],
        1 => _initialRunRedundancy[(int)ControlRunAxis.Rudder],
        2 => _initialRunRedundancy[(int)ControlRunAxis.AileronL],
        _ => 1,
    };

    /// <summary>True when any per-axis run has been specifically targeted (distinguishes per-axis damage from legacy flag).</summary>
    public bool HasAnyExplicitControlRunDamage()
    {
        for (int i = 0; i < ControlRunCount; i++)
        {
            if (_controlRunState[i] != ControlLinkageState.Intact || _runRedundancy[i] < _initialRunRedundancy[i])
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>
    /// Applies a hit to control run <paramref name="axis"/>. Dual-redundant runs (e.g. B-17G elevator/rudder)
    /// absorb the first severing hit by dropping redundancy <c>2 -&gt; 1</c> with 100% retained authority;
    /// a subsequent hit severs the axis.
    /// </summary>
    public void HitControlRun(
        ControlRunAxis axis,
        ControlLinkageState effect,
        double currentDeflection = 0.0,
        double restrictedCap = 0.55)
    {
        int idx = (int)axis;
        if (effect == ControlLinkageState.Intact || _controlRunState[idx] == ControlLinkageState.Severed)
        {
            return;
        }

        if (effect == ControlLinkageState.Severed)
        {
            if (_runRedundancy[idx] > 1)
            {
                _runRedundancy[idx]--;
                RaiseEvent(AirframeDamageEventFlags.CableSnapped);
                _revision++;
                return;
            }

            _runRedundancy[idx] = 0;
            _controlRunState[idx] = ControlLinkageState.Severed;
            _controlRunTravelCap[idx] = 0.0;
            RaiseEvent(AirframeDamageEventFlags.CableSnapped);
            ApplySeveredRunToSurfaces(axis);
            _equipmentFailures |= EquipmentFailureFlags.ControlCables;
            _revision++;
            return;
        }

        if (effect == ControlLinkageState.Jammed)
        {
            double clamped = DeterministicMath.Clamp(currentDeflection, -1.0, 1.0);
            _controlRunState[idx] = ControlLinkageState.Jammed;
            _controlRunJammedDeflection[idx] = clamped;
            ApplyJammedRunToSurfaces(axis, clamped);
            _equipmentFailures |= EquipmentFailureFlags.ControlCables;
            _revision++;
            return;
        }

        // Restricted / binding linkage travel cap.
        if (_controlRunState[idx] == ControlLinkageState.Intact || _controlRunState[idx] == ControlLinkageState.Restricted)
        {
            double nextCap = DeterministicMath.Clamp(restrictedCap, 0.25, 0.85);
            if (_controlRunState[idx] != ControlLinkageState.Restricted || nextCap < _controlRunTravelCap[idx])
            {
                _controlRunState[idx] = ControlLinkageState.Restricted;
                _controlRunTravelCap[idx] = DeterministicMath.Min(_controlRunTravelCap[idx], nextCap);
                _revision++;
            }
        }
    }

    /// <summary>
    /// Severs control run <paramref name="axis"/>. When <paramref name="bypassRedundancy"/> is false (default),
    /// respects dual-redundant runs (<c>2 -&gt; 1 -&gt; 0</c>); pass <c>true</c> to immediately sever all paths.
    /// </summary>
    public void SeverControlRun(ControlRunAxis axis, bool bypassRedundancy = false)
    {
        if (bypassRedundancy)
        {
            _runRedundancy[(int)axis] = System.Math.Min(_runRedundancy[(int)axis], 1);
        }
        HitControlRun(axis, ControlLinkageState.Severed);
    }

    private void ApplySeveredRunToSurfaces(ControlRunAxis axis)
    {
        switch (axis)
        {
            case ControlRunAxis.Elevator:
                if (!IsDetached(AirframePartId.ElevatorL) && !IsJammed(AirframePartId.ElevatorL))
                {
                    SetFreeFloating(AirframePartId.ElevatorL);
                }
                if (!IsDetached(AirframePartId.ElevatorR) && !IsJammed(AirframePartId.ElevatorR))
                {
                    SetFreeFloating(AirframePartId.ElevatorR);
                }
                break;
            case ControlRunAxis.Rudder:
                if (!IsDetached(AirframePartId.Rudder) && !IsJammed(AirframePartId.Rudder))
                {
                    SetFreeFloating(AirframePartId.Rudder);
                }
                break;
            case ControlRunAxis.AileronL:
                if (!IsDetached(AirframePartId.AileronL) && !IsJammed(AirframePartId.AileronL))
                {
                    SetFreeFloating(AirframePartId.AileronL);
                }
                break;
            case ControlRunAxis.AileronR:
                if (!IsDetached(AirframePartId.AileronR) && !IsJammed(AirframePartId.AileronR))
                {
                    SetFreeFloating(AirframePartId.AileronR);
                }
                break;
        }
    }

    private void ApplyJammedRunToSurfaces(ControlRunAxis axis, double deflection)
    {
        switch (axis)
        {
            case ControlRunAxis.Elevator:
                JamPart(AirframePartId.ElevatorL, deflection);
                JamPart(AirframePartId.ElevatorR, deflection);
                break;
            case ControlRunAxis.Rudder:
                JamPart(AirframePartId.Rudder, deflection);
                break;
            case ControlRunAxis.AileronL:
                JamPart(AirframePartId.AileronL, deflection);
                break;
            case ControlRunAxis.AileronR:
                JamPart(AirframePartId.AileronR, deflection);
                break;
        }
    }

    /// <summary>Independent trim tab integrity (0..1) by axis: 0=Elevator, 1=Aileron, 2=Rudder.</summary>
    public double GetTrimTabIntegrity(int trimAxis) =>
        (uint)trimAxis < TrimAxisCount ? _trimTabIntegrity[trimAxis] : 1.0;

    /// <summary>Effective trim tab authority scale (0 when lost below 0.10 integrity).</summary>
    public double EffectiveTrimTabAuthority(int trimAxis)
    {
        double integrity = GetTrimTabIntegrity(trimAxis);
        return integrity <= 0.10 ? 0.0 : integrity;
    }

    /// <summary>Damages an independent trim tab (0=Elevator, 1=Aileron, 2=Rudder) without touching primary cables.</summary>
    public void DamageTrimTab(int trimAxis, double amount)
    {
        if ((uint)trimAxis >= TrimAxisCount || amount <= 0.0)
        {
            return;
        }

        double next = DeterministicMath.Clamp(_trimTabIntegrity[trimAxis] - amount, 0.0, 1.0);
        if (next <= 0.10)
        {
            next = 0.0;
        }
        if (next != _trimTabIntegrity[trimAxis])
        {
            _trimTabIntegrity[trimAxis] = next;
            _revision++;
        }
    }

    /// <summary>Mass-balance weight integrity (0..1) for a movable control surface (1.0 for non-movable parts).</summary>
    public double GetMassBalanceIntegrity(AirframePartId part)
    {
        int idx = AirframePartHierarchy.MovableSurfaceIndex(part);
        return idx >= 0 ? _massBalanceIntegrity[idx] : 1.0;
    }

    /// <summary>Damages the mass-balance horn/weight of movable surface <paramref name="part"/>, lowering flutter onset speed.</summary>
    public void DamageMassBalance(AirframePartId part, double amount)
    {
        int idx = AirframePartHierarchy.MovableSurfaceIndex(part);
        if (idx < 0 || amount <= 0.0 || IsDetached(part))
        {
            return;
        }

        double next = DeterministicMath.Clamp(_massBalanceIntegrity[idx] - amount, 0.0, 1.0);
        if (next != _massBalanceIntegrity[idx])
        {
            _massBalanceIntegrity[idx] = next;
            _revision++;
        }
    }

    /// <summary>Restricted travel cap (0..1) for a movable control surface (1.0 when unrestricted).</summary>
    public double GetSurfaceRestrictedCap(AirframePartId part)
    {
        int idx = AirframePartHierarchy.MovableSurfaceIndex(part);
        return idx >= 0 ? _surfaceRestrictedCap[idx] : 1.0;
    }

    /// <summary>Applies hinge/bellcrank binding restriction to movable surface <paramref name="part"/>.</summary>
    public void RestrictPart(AirframePartId part, double travelCap)
    {
        int idx = AirframePartHierarchy.MovableSurfaceIndex(part);
        if (idx < 0 || IsDetached(part) || IsJammed(part) || IsFreeFloating(part))
        {
            return;
        }

        double next = DeterministicMath.Clamp(travelCap, 0.20, 0.85);
        if (next < _surfaceRestrictedCap[idx])
        {
            _surfaceRestrictedCap[idx] = next;
            _revision++;
        }
    }

    /// <summary>Records the latest aerodynamic deflection of a movable surface for impact-deflection ballistic jamming.</summary>
    public void RecordSurfaceDeflection(AirframePartId part, double deflection)
    {
        int idx = AirframePartHierarchy.MovableSurfaceIndex(part);
        if (idx >= 0)
        {
            _lastSurfaceDeflection[idx] = DeterministicMath.Clamp(deflection, -1.0, 1.0);
        }
    }

    /// <summary>Sets current normalized surface deflections across all 7 movable surfaces (simulator/test hook).</summary>
    public void SetCurrentControlDeflections(double aileron, double elevator, double rudder, double flaps)
    {
        double a = DeterministicMath.Clamp(aileron, -1.0, 1.0);
        double e = DeterministicMath.Clamp(elevator, -1.0, 1.0);
        double r = DeterministicMath.Clamp(rudder, -1.0, 1.0);
        double f = DeterministicMath.Clamp(flaps, 0.0, 1.0);
        _lastSurfaceDeflection[0] = a;
        _lastSurfaceDeflection[1] = a;
        _lastSurfaceDeflection[2] = f;
        _lastSurfaceDeflection[3] = f;
        _lastSurfaceDeflection[4] = e;
        _lastSurfaceDeflection[5] = e;
        _lastSurfaceDeflection[6] = r;
    }

    /// <summary>Most recently recorded normalized deflection of movable surface <paramref name="part"/>.</summary>
    public double CurrentSurfaceDeflection(AirframePartId part)
    {
        int idx = AirframePartHierarchy.MovableSurfaceIndex(part);
        return idx >= 0 ? _lastSurfaceDeflection[idx] : 0.0;
    }

    /// <summary>True when throttle/mixture/radiator linkages for <paramref name="engineIndex"/> are stuck.</summary>
    public bool IsEngineControlsStuck(int engineIndex)
    {
        if ((uint)engineIndex >= MaxEngines)
        {
            return false;
        }
        if ((_engineControlsStuckMask & (1 << engineIndex)) != 0)
        {
            return true;
        }
        // Legacy fallback: direct FailEquipment(EngineControls) with no per-engine bit freezes all engines.
        return _engineControlsStuckMask == 0 && IsEquipmentFailed(EquipmentFailureFlags.EngineControls);
    }

    /// <summary>Locks throttle/mixture/radiator linkages for one engine and raises the summary HUD flag.</summary>
    public void StickEngineControls(int engineIndex)
    {
        if ((uint)engineIndex >= MaxEngines)
        {
            return;
        }

        byte bit = (byte)(1 << engineIndex);
        if ((_engineControlsStuckMask & bit) == 0 || !IsEquipmentFailed(EquipmentFailureFlags.EngineControls))
        {
            _engineControlsStuckMask |= bit;
            _equipmentFailures |= EquipmentFailureFlags.EngineControls;
            _revision++;
        }
    }

    /// <summary>Irreversible low-cycle crack-growth fatigue <c>D_fat,s</c> in [0, 0.65] for wing side (0=L, 1=R).</summary>
    public double WingFatigue(int side) => (uint)side < 2u ? _wingFatigue[side] : 0.0;

    /// <summary>Adds irreversible fatigue to wing side (0=L, 1=R); never decays in flight (Spec 0157).</summary>
    public void AddWingFatigue(int side, double delta)
    {
        if ((uint)side >= 2u || delta <= 0.0)
        {
            return;
        }

        double next = DeterministicMath.Clamp(_wingFatigue[side] + delta, 0.0, MaxWingFatigue);
        if (next > _wingFatigue[side])
        {
            _wingFatigue[side] = next;
            double fatNorm = next / MaxWingFatigue;
            if (fatNorm > _overstressFraction)
            {
                _overstressFraction = DeterministicMath.Clamp(fatNorm, 0.0, 1.0);
            }
            _revision++;
        }
    }

    /// <summary>
    /// Thermal spar yield strength retention factor <c>k_T(T_spar,s)</c> in [0.05, 1.0] (0=L, 1=R).
    /// Defaults to 1.0 when cool; coupled directly into Spec 0157 bending/torsion/flutter and driven by Spec 0159 fires.
    /// </summary>
    public double SparThermalStrengthFactor(int side) =>
        (uint)side < 2u ? _sparThermalStrengthFactor[side] : 1.0;

    /// <summary>Sets thermal spar strength retention factor <c>k_T(T_spar,s)</c> for wing side (0=L, 1=R).</summary>
    public void SetSparThermalStrengthFactor(int side, double factor)
    {
        if ((uint)side >= 2u)
        {
            return;
        }

        double clamped = DeterministicMath.Clamp(factor, 0.05, 1.0);
        if (clamped != _sparThermalStrengthFactor[side])
        {
            _sparThermalStrengthFactor[side] = clamped;
            _revision++;
        }
    }

    /// <summary>Irreversible per-surface aeroelastic flutter fatigue (0..2) for a movable control surface.</summary>
    public double PartFlutterFatigue(AirframePartId part)
    {
        int idx = AirframePartHierarchy.MovableSurfaceIndex(part);
        return idx >= 0 ? _partFlutterFatigue[idx] : 0.0;
    }

    /// <summary>Irreversible per-side wing flutter fatigue (0..2) for side (0=L, 1=R).</summary>
    public double WingFlutterFatigue(int side) => (uint)side < 2u ? _wingFlutterFatigue[side] : 0.0;

    /// <summary>Irreversible per-side tailplane flutter fatigue (0..2) for side (0=L, 1=R).</summary>
    public double TailFlutterFatigue(int side) => (uint)side < 2u ? _tailFlutterFatigue[side] : 0.0;

    /// <summary>Adds irreversible flutter fatigue to movable surface <paramref name="part"/>.</summary>
    public void AddPartFlutterFatigue(AirframePartId part, double delta)
    {
        int idx = AirframePartHierarchy.MovableSurfaceIndex(part);
        if (idx < 0 || delta <= 0.0 || IsDetached(part))
        {
            return;
        }

        double next = DeterministicMath.Clamp(_partFlutterFatigue[idx] + delta, 0.0, 2.0);
        if (next > _partFlutterFatigue[idx])
        {
            _partFlutterFatigue[idx] = next;
            if (next > _flutterFatigue)
            {
                _flutterFatigue = next;
            }
        }
    }

    /// <summary>Adds irreversible flutter fatigue to wing side (0=L, 1=R).</summary>
    public void AddWingFlutterFatigue(int side, double delta)
    {
        if ((uint)side >= 2u || delta <= 0.0)
        {
            return;
        }

        double next = DeterministicMath.Clamp(_wingFlutterFatigue[side] + delta, 0.0, 2.0);
        if (next > _wingFlutterFatigue[side])
        {
            _wingFlutterFatigue[side] = next;
            if (next > _flutterFatigue)
            {
                _flutterFatigue = next;
            }
        }
    }

    /// <summary>Adds irreversible flutter fatigue to tailplane side (0=L, 1=R).</summary>
    public void AddTailFlutterFatigue(int side, double delta)
    {
        if ((uint)side >= 2u || delta <= 0.0)
        {
            return;
        }

        double next = DeterministicMath.Clamp(_tailFlutterFatigue[side] + delta, 0.0, 2.0);
        if (next > _tailFlutterFatigue[side])
        {
            _tailFlutterFatigue[side] = next;
            if (next > _flutterFatigue)
            {
                _flutterFatigue = next;
            }
        }
    }
}
