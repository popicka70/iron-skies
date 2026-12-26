using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

public sealed partial class StoreSystem
{
    public const double MinTrainIntervalSeconds = 0.10;
    public const double MaxTrainIntervalSeconds = 2.50;
    public const double SkipMaxGrazeAngleRad = 12.0 * DeterministicMath.DegToRad;
    public const double SkipMinHorizontalSpeedMs = 75.0;
    public const double SkipTangentialRetention = 0.76;
    public const double SkipNormalRestitution = 0.42;
    public const int MaxSkipBounces = 3;

    private BombFuzeMode _fuzeMode = BombFuzeMode.Auto;
    private StationGroupFilter _stationGroup = StationGroupFilter.All;
    private bool _bayInterlockEnabled;
    private double _bayOpenFraction;
    private bool _pendingInternalJettison;
    private int _lastSkipBounceCount;

    /// <summary>Currently selected fuze preset applied to newly released bombs.</summary>
    public BombFuzeMode FuzeMode => _fuzeMode;

    /// <summary>Active station group filter for normal release commands.</summary>
    public StationGroupFilter StationGroup => _stationGroup;

    /// <summary>True when a configured bomb bay enforces the closed-door release interlock.</summary>
    public bool BayInterlockEnabled => _bayInterlockEnabled;

    /// <summary>Current normalized bomb-bay door opening fraction in [0, 1].</summary>
    public double BayOpenFraction => _bayOpenFraction;

    /// <summary>True while internal bay stations are blocked by doors open &lt; 0.90.</summary>
    public bool IsBayInterlockActive =>
        _bayInterlockEnabled && _bayOpenFraction < BombBayState.ReleaseInterlockThreshold;

    /// <summary>True after emergency jettison deferred internal stores waiting for bay doors to open.</summary>
    public bool HasPendingInternalJettison => _pendingInternalJettison;

    /// <summary>Skip bounce count recorded on the most recent water ricochet.</summary>
    public int LastSkipBounceCount => _lastSkipBounceCount;

    public void ConfigureBombBay(bool hasBay)
    {
        _bayInterlockEnabled = hasBay;
        if (!hasBay)
        {
            _bayOpenFraction = 0.0;
            _pendingInternalJettison = false;
        }
    }

    public void SetBayOpenFraction(double fraction) =>
        _bayOpenFraction = DeterministicMath.Clamp(fraction, 0.0, 1.0);

    public void SetFuzeMode(BombFuzeMode mode) => _fuzeMode = mode;

    public void SetReleaseMode(ReleaseMode mode)
    {
        _mode = mode;
        if (mode != ReleaseMode.Train)
        {
            _trainActive = false;
            _trainCountdown = 0.0;
        }
    }

    public void SetStationGroup(StationGroupFilter group) => _stationGroup = group;

    public void ResetSkipBounceCount() => _lastSkipBounceCount = 0;

    /// <summary>Cycles <c>Single -&gt; Pairs -&gt; Train -&gt; Salvo -&gt; Single</c>.</summary>
    public ReleaseMode CycleReleaseMode()
    {
        ReleaseMode next = _mode switch
        {
            ReleaseMode.Single => ReleaseMode.Pairs,
            ReleaseMode.Pairs => ReleaseMode.Train,
            ReleaseMode.Train => ReleaseMode.Salvo,
            _ => ReleaseMode.Single,
        };
        SetReleaseMode(next);
        return next;
    }

    /// <summary>Adjusts intervalometer stick interval clamped to <c>[0.10, 2.50]</c> s.</summary>
    public double AdjustTrainInterval(double deltaSeconds)
    {
        if (!double.IsFinite(deltaSeconds))
        {
            return _releaseIntervalSeconds;
        }

        double baseValue = EffectiveTrainInterval();
        _releaseIntervalSeconds = DeterministicMath.Clamp(
            baseValue + deltaSeconds,
            MinTrainIntervalSeconds,
            MaxTrainIntervalSeconds);
        return _releaseIntervalSeconds;
    }

    /// <summary>Cycles <c>Auto -&gt; Safe -&gt; Instant -&gt; ShortDelay -&gt; LowLevel -&gt; Skip -&gt; Auto</c>.</summary>
    public BombFuzeMode CycleFuzeMode()
    {
        _fuzeMode = _fuzeMode switch
        {
            BombFuzeMode.Auto => BombFuzeMode.Safe,
            BombFuzeMode.Safe => BombFuzeMode.Instant,
            BombFuzeMode.Instant => BombFuzeMode.ShortDelay,
            BombFuzeMode.ShortDelay => BombFuzeMode.LowLevel,
            BombFuzeMode.LowLevel => BombFuzeMode.Skip,
            _ => BombFuzeMode.Auto,
        };
        return _fuzeMode;
    }

    /// <summary>Cycles <c>All -&gt; InternalBay -&gt; ExternalRacks -&gt; All</c>.</summary>
    public StationGroupFilter CycleStationGroup()
    {
        _stationGroup = _stationGroup switch
        {
            StationGroupFilter.All => StationGroupFilter.InternalBay,
            StationGroupFilter.InternalBay => StationGroupFilter.ExternalRacks,
            _ => StationGroupFilter.All,
        };
        return _stationGroup;
    }

    /// <summary>Returns the first remaining non-drop-tank ordnance definition for sight calculations.</summary>
    public StoreDefinition? PrimaryOrdnance()
    {
        for (int i = 0; i < _stations.Count; i++)
        {
            Station s = _stations[i];
            if (s.Remaining > 0 && !s.Store.IsDropTank && CanReleaseStation(s))
            {
                return s.Store;
            }
        }

        for (int i = 0; i < _stations.Count; i++)
        {
            Station s = _stations[i];
            if (s.Remaining > 0 && !s.Store.IsDropTank)
            {
                return s.Store;
            }
        }

        return _stations.Count > 0 ? _stations[0].Store : null;
    }

    /// <summary>True if at least one internal station still carries stores.</summary>
    public bool HasRemainingInternalStores()
    {
        for (int i = 0; i < _stations.Count; i++)
        {
            if (_stations[i].Internal && _stations[i].Remaining > 0)
            {
                return true;
            }
        }

        return false;
    }

    private bool CanReleaseStation(Station station)
    {
        if (_stationGroup == StationGroupFilter.InternalBay && !station.Internal)
        {
            return false;
        }

        if (_stationGroup == StationGroupFilter.ExternalRacks && station.Internal)
        {
            return false;
        }

        if (station.Internal && !station.Store.IsParatroop && IsBayInterlockActive)
        {
            return false;
        }

        return true;
    }

    private void StepPendingInternalJettison(
        Quat orientation, Vec3 position, Vec3 velocity, ICombatFrame? frame)
    {
        if (!_pendingInternalJettison)
        {
            return;
        }

        if (!HasRemainingInternalStores())
        {
            _pendingInternalJettison = false;
            return;
        }

        if (IsBayInterlockActive)
        {
            return;
        }

        for (int i = 0; i < _stations.Count; i++)
        {
            Station s = _stations[i];
            if (!s.Internal)
            {
                continue;
            }

            while (s.Remaining > 0)
            {
                Spawn(s, orientation, position, velocity, frame);
                s.Remaining--;
            }
        }

        _pendingInternalJettison = false;
    }

    private void InitializeBombingSlot(FallingStore slot, StoreDefinition store)
    {
        slot.FuzeMode = _fuzeMode;
        slot.SkipBounces = 0;
        slot.SkipDelayActive = false;
        slot.SkipDelayRemaining = 0.0;
        if (store.IsDropTank)
        {
            slot.EffectiveFuzeDelay = 0.0;
            slot.IsSafeDud = false;
            return;
        }

        slot.IsSafeDud = _fuzeMode == BombFuzeMode.Safe;
        slot.EffectiveFuzeDelay = BombingSpec.ResolveFuzeDelaySeconds(_fuzeMode, store.FuzeDelaySeconds);
        if (slot.IsSafeDud)
        {
            slot.Inert = true;
        }
    }

    private bool StepSkipDelayCountdown(FallingStore store, double dt)
    {
        if (!store.SkipDelayActive)
        {
            return false;
        }

        store.SkipDelayRemaining -= dt;
        if (store.SkipDelayRemaining <= 0.0)
        {
            store.SkipDelayActive = false;
            store.SkipDelayRemaining = 0.0;
            if (!store.Inert && !store.IsSafeDud)
            {
                Detonate(store, store.Position);
            }
            store.Active = false;
            return true;
        }

        return false;
    }

    private bool TryHandleBombingContact(
        FallingStore store,
        Vec3 contact,
        ImpactMediumKind medium,
        ICombatFrame? frame,
        Vec3 impactVel)
    {
        // 1. Water-skip ricochet for eligible bombs (explicit Instant nose fuze detonates on splash).
        if (medium == ImpactMediumKind.Water
            && store.Store.Kind == StoreKind.Bomb
            && store.Store.EffectiveSkipCapable
            && store.FuzeMode != BombFuzeMode.Instant
            && store.SkipBounces < MaxSkipBounces)
        {
            Vec3 up = frame is null ? Vec3.UnitZ : contact.NormalizedOrZero();
            if (up.LengthSquared < 0.5)
            {
                up = Vec3.UnitZ;
            }

            double vNormal = impactVel.Dot(up);
            if (vNormal < 0.0)
            {
                Vec3 vHoriz = impactVel - up * vNormal;
                double horizSpeed = vHoriz.Length;
                double grazeRad = DeterministicMath.Atan2(DeterministicMath.Abs(vNormal), horizSpeed);
                if (horizSpeed >= SkipMinHorizontalSpeedMs && grazeRad <= SkipMaxGrazeAngleRad)
                {
                    store.SkipBounces++;
                    _lastSkipBounceCount = store.SkipBounces;
                    store.Position = contact + up * 0.05;
                    store.Velocity = vHoriz * SkipTangentialRetention + up * (-vNormal * SkipNormalRestitution);

                    if (!store.SkipDelayActive && !store.Inert && !store.IsSafeDud)
                    {
                        double skipDelay = store.FuzeMode switch
                        {
                            BombFuzeMode.Skip => 8.0,
                            BombFuzeMode.LowLevel => 4.5,
                            BombFuzeMode.ShortDelay => 0.12,
                            _ => store.EffectiveFuzeDelay > 0.0 ? store.EffectiveFuzeDelay : 4.5,
                        };
                        store.EffectiveFuzeDelay = skipDelay;
                        store.SkipDelayActive = true;
                        store.SkipDelayRemaining = skipDelay;
                    }

                    EmitImpactFx(new DetonationEvent(
                        contact,
                        Radius: 3.5,
                        ExplosiveKg: 0.0,
                        Warhead: store.Store.WarheadClass,
                        Filler: store.Store.ExplosiveFiller,
                        Medium: ImpactMediumKind.Water,
                        FuzeDelaySeconds: store.SkipDelayActive ? store.SkipDelayRemaining : 0.0,
                        ImpactVelocity: impactVel,
                        IsBuriedOrInterior: false,
                        FuelMassKg: 0.0,
                        EventKind: DetonationEventKind.KineticImpact));
                    return true;
                }
            }
        }

        // 2. Arming-vane safety dud (skipped when ArmingVaneMinSeconds == 0, preserving legacy tests).
        if (!store.Inert
            && !store.IsSafeDud
            && store.Store.Kind == StoreKind.Bomb
            && store.Store.ArmingVaneMinSeconds > 0.0
            && store.Age < store.Store.ArmingVaneMinSeconds
            && !store.SkipDelayActive)
        {
            EmitImpactFx(new DetonationEvent(
                contact,
                Radius: 2.5,
                ExplosiveKg: 0.0,
                Warhead: store.Store.WarheadClass,
                Filler: store.Store.ExplosiveFiller,
                Medium: medium,
                FuzeDelaySeconds: 0.0,
                ImpactVelocity: impactVel,
                IsBuriedOrInterior: medium != ImpactMediumKind.Water,
                FuelMassKg: 0.0,
                EventKind: DetonationEventKind.KineticImpact));
            store.Active = false;
            return true;
        }

        return false;
    }

    private void ReleaseRockets(ReleaseMode mode, Quat orientation, Vec3 position, Vec3 velocity, ICombatFrame? frame)
    {
        if (mode == ReleaseMode.Salvo)
        {
            for (int i = 0; i < _stations.Count; i++)
            {
                Station s = _stations[i];
                if (!s.Store.IsRocket || !CanReleaseStation(s))
                {
                    continue;
                }

                while (s.Remaining > 0)
                {
                    Spawn(s, orientation, position, velocity, frame);
                    s.Remaining--;
                }
            }

            return;
        }

        if (mode == ReleaseMode.Pairs)
        {
            // Prefer one port + one starboard rocket so underwing rocket pairs launch symmetrically.
            Station? left = null;
            Station? right = null;
            for (int i = 0; i < _stations.Count; i++)
            {
                Station s = _stations[i];
                if (s.Remaining <= 0 || !s.Store.IsRocket || !CanReleaseStation(s))
                {
                    continue;
                }

                if (left is null && s.PositionBody.Y < -0.05)
                {
                    left = s;
                }
                else if (right is null && s.PositionBody.Y > 0.05)
                {
                    right = s;
                }

                if (left is not null && right is not null)
                {
                    break;
                }
            }

            if (left is not null && right is not null)
            {
                Spawn(left, orientation, position, velocity, frame);
                left.Remaining--;
                Spawn(right, orientation, position, velocity, frame);
                right.Remaining--;
                return;
            }
        }

        int toRelease = mode == ReleaseMode.Pairs ? 2 : 1;
        for (int i = 0; i < _stations.Count && toRelease > 0; i++)
        {
            Station s = _stations[i];
            if (!s.Store.IsRocket || !CanReleaseStation(s))
            {
                continue;
            }

            while (s.Remaining > 0 && toRelease > 0)
            {
                Spawn(s, orientation, position, velocity, frame);
                s.Remaining--;
                toRelease--;
            }
        }
    }
}
