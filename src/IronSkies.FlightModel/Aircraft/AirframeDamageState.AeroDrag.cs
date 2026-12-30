using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AirframeDamageState
{
    private const uint AeroOrControlPartMask =
        (1u << (int)AirframePartId.WingInnerL) | (1u << (int)AirframePartId.WingInnerR) |
        (1u << (int)AirframePartId.WingOuterL) | (1u << (int)AirframePartId.WingOuterR) |
        (1u << (int)AirframePartId.TailplaneL) | (1u << (int)AirframePartId.TailplaneR) |
        (1u << (int)AirframePartId.Fin) |
        (1u << (int)AirframePartId.FuselageFront) | (1u << (int)AirframePartId.FuselageCenter) |
        (1u << (int)AirframePartId.FuselageRear) | (1u << (int)AirframePartId.Cockpit) |
        (1u << (int)AirframePartId.AileronL) | (1u << (int)AirframePartId.AileronR) |
        (1u << (int)AirframePartId.ElevatorL) | (1u << (int)AirframePartId.ElevatorR) |
        (1u << (int)AirframePartId.Rudder) |
        (1u << (int)AirframePartId.FlapL) | (1u << (int)AirframePartId.FlapR) |
        (1u << (int)AirframePartId.Engine0) | (1u << (int)AirframePartId.Engine1) |
        (1u << (int)AirframePartId.Engine2) | (1u << (int)AirframePartId.Engine3);

    /// <summary>
    /// Returns true if any lifting surface, control surface, fuselage/cockpit/nacelle battle-drag part,
    /// twin-fin/rudder half, or stick-free stability factor has departed from its intact baseline.
    /// Non-aerodynamic damage (e.g. gear struts, pilot, radio, fuel leak alone) keeps the calibrated
    /// intact aerodynamic polar untouched (0 ULP).
    /// </summary>
    public bool HasAerodynamicOrControlDamage()
    {
        if (IsIntact)
        {
            return false;
        }
        if (((_detachedMask | _jammedMask | _freeMask) & AeroOrControlPartMask) != 0u)
        {
            return true;
        }
        if (_elevatorStickFreeFactor < 1.0 || _rudderStickFreeFactor < 1.0)
        {
            return true;
        }
        if (HasControlLinkageOrTrimDamage())
        {
            return true;
        }
        if (_fabricBurnFraction[0] > 0.0 || _fabricBurnFraction[1] > 0.0)
        {
            return true;
        }
        if (_finCount >= 2 && (_finHalfIntegrity[0] < 1.0 || _finHalfIntegrity[1] < 1.0
            || _rudderHalfIntegrity[0] < 1.0 || _rudderHalfIntegrity[1] < 1.0))
        {
            return true;
        }
        for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
        {
            if ((AeroOrControlPartMask & (1u << i)) == 0u)
            {
                continue;
            }
            if (_integrity[i] < 1.0 || _partHoleAreaM2[i] > 0.0)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Number of vertical fins (1 for single-fin, 2 for twin-fin aircraft; Spec 0156).</summary>
    public int FinCount => _finCount;

    /// <summary>Stick-free longitudinal stability factor <c>F_free,e</c> (defaults to 1.0; Spec 0157 hook).</summary>
    public double ElevatorStickFreeFactor
    {
        get => _elevatorStickFreeFactor;
        set
        {
            double next = DeterministicMath.Clamp(value, 0.50, 1.0);
            if (next != _elevatorStickFreeFactor)
            {
                _elevatorStickFreeFactor = next;
                _revision++;
            }
        }
    }

    /// <summary>Stick-free directional stability factor <c>F_free,r</c> (defaults to 1.0; Spec 0157 hook).</summary>
    public double RudderStickFreeFactor
    {
        get => _rudderStickFreeFactor;
        set
        {
            double next = DeterministicMath.Clamp(value, 0.50, 1.0);
            if (next != _rudderStickFreeFactor)
            {
                _rudderStickFreeFactor = next;
                _revision++;
            }
        }
    }

    /// <summary>Sets vertical fin count (1 or 2) without resetting current damage state.</summary>
    public void ConfigureFinCount(int finCount) => _finCount = finCount >= 2 ? 2 : 1;

    /// <summary>Sets reference wing area (m²) used by parameterless <see cref="ParasiteDragIncrement()"/>.</summary>
    public void SetReferenceWingAreaM2(double wingAreaM2) =>
        _referenceWingAreaM2 = DeterministicMath.Max(1.0, wingAreaM2);

    /// <summary>Accumulated skin perforation area (m²) recorded on <paramref name="part"/>.</summary>
    public double PartHoleAreaM2(AirframePartId part) => _partHoleAreaM2[(int)part];

    /// <summary>Area-weighted exit petaling drag multiplier recorded on <paramref name="part"/> (1.0 AP, 1.6-2.4 HE, 2.8-3.5 fabric).</summary>
    public double PartPetalFactor(AirframePartId part) => _partPetalFactor[(int)part];

    /// <summary>Integrity (0..1) of fin half <paramref name="finIndex"/> (0 = port fin, 1 = starboard fin).</summary>
    public double FinHalfIntegrity(int finIndex) =>
        (uint)finIndex < 2u ? _finHalfIntegrity[finIndex] : _integrity[(int)AirframePartId.Fin];

    /// <summary>Integrity (0..1) of rudder half <paramref name="finIndex"/> (0 = port, 1 = starboard).</summary>
    public double RudderHalfIntegrity(int finIndex) =>
        (uint)finIndex < 2u ? _rudderHalfIntegrity[finIndex] : _integrity[(int)AirframePartId.Rudder];

    /// <summary>Combined twin-fin + twin-rudder effectiveness (0..1): each surviving fin drives its own rudder.</summary>
    public double EffectiveTwinRudderScale()
    {
        if (IsDetached(AirframePartId.Fin) || IsDetached(AirframePartId.Rudder))
        {
            return 0.0;
        }
        if (_finCount < 2)
        {
            return _integrity[(int)AirframePartId.Fin] * _integrity[(int)AirframePartId.Rudder];
        }
        return 0.5 * (_finHalfIntegrity[0] * _rudderHalfIntegrity[0]
            + _finHalfIntegrity[1] * _rudderHalfIntegrity[1]);
    }

    /// <summary>Damages one half (0 = port, 1 = starboard) of a twin-fin rudder independently.</summary>
    public void DamageRudderHalf(int finIndex, double amount, double holeAreaM2 = -1.0, double petalFactor = 1.6)
    {
        if (_finCount < 2 || (uint)finIndex >= 2u)
        {
            DamagePart(AirframePartId.Rudder, amount, holeAreaM2, petalFactor);
            return;
        }
        if (amount <= 0.0 || IsDetached(AirframePartId.Rudder) || _rudderHalfIntegrity[finIndex] <= 0.0)
        {
            return;
        }

        double next = DeterministicMath.Clamp(_rudderHalfIntegrity[finIndex] - amount, 0.0, 1.0);
        if (next <= 0.12)
        {
            next = 0.0;
        }
        _rudderHalfIntegrity[finIndex] = next;

        double hole = holeAreaM2 >= 0.0 ? holeAreaM2 : NominalPartAreaM2(AirframePartId.Rudder) * 0.5 * amount;
        if (hole > 0.0)
        {
            RecordSkinPerforation(AirframePartId.Rudder, hole, petalFactor);
        }

        _integrity[(int)AirframePartId.Rudder] = 0.5 * (_rudderHalfIntegrity[0] + _rudderHalfIntegrity[1]);
        _revision++;

        if (_rudderHalfIntegrity[0] <= 0.12 && _rudderHalfIntegrity[1] <= 0.12)
        {
            DetachPart(AirframePartId.Rudder);
        }
    }

    /// <summary>Effective vertical fin integrity (0..1), supporting twin-fin partial survival.</summary>
    public double EffectiveFinIntegrity()
    {
        if (IsDetached(AirframePartId.Fin))
        {
            return 0.0;
        }
        return _finCount >= 2
            ? 0.5 * (_finHalfIntegrity[0] + _finHalfIntegrity[1])
            : _integrity[(int)AirframePartId.Fin];
    }

    /// <summary>Records skin perforation area and petaling multiplier on <paramref name="part"/> (zero allocations).</summary>
    public void RecordSkinPerforation(AirframePartId part, double holeAreaM2, double petalFactor)
    {
        if (holeAreaM2 <= 0.0 || !double.IsFinite(holeAreaM2))
        {
            return;
        }

        int idx = (int)part;
        double added = DeterministicMath.Clamp(holeAreaM2, 0.0, 2.0);
        double clampedPetal = double.IsFinite(petalFactor)
            ? DeterministicMath.Clamp(petalFactor, 1.0, 3.5)
            : 1.0;
        double prevArea = _partHoleAreaM2[idx];
        double newArea = DeterministicMath.Clamp(prevArea + added, 0.0, 4.0);
        if (newArea > 0.0)
        {
            _partPetalFactor[idx] = (prevArea * _partPetalFactor[idx] + added * clampedPetal) / newArea;
            _partHoleAreaM2[idx] = newArea;
        }
    }

    /// <summary>
    /// Damages one half (0 = port, 1 = starboard) of a twin-fin aircraft so losing one fin
    /// retains ~50% vertical-tail effectiveness while losing both detaches <c>Fin</c>.
    /// </summary>
    public void DamageFinHalf(int finIndex, double amount, double holeAreaM2 = -1.0, double petalFactor = 1.6)
    {
        if (_finCount < 2 || (uint)finIndex >= 2u)
        {
            DamagePart(AirframePartId.Fin, amount, holeAreaM2, petalFactor);
            return;
        }
        if (amount <= 0.0 || IsDetached(AirframePartId.Fin) || _finHalfIntegrity[finIndex] <= 0.0)
        {
            return;
        }

        double next = DeterministicMath.Clamp(_finHalfIntegrity[finIndex] - amount, 0.0, 1.0);
        if (next <= 0.05)
        {
            next = 0.0;
            _rudderHalfIntegrity[finIndex] = 0.0;
            _integrity[(int)AirframePartId.Rudder] = 0.5 * (_rudderHalfIntegrity[0] + _rudderHalfIntegrity[1]);
        }
        _finHalfIntegrity[finIndex] = next;

        double hole = holeAreaM2 >= 0.0 ? holeAreaM2 : NominalPartAreaM2(AirframePartId.Fin) * 0.5 * amount;
        if (hole > 0.0)
        {
            RecordSkinPerforation(AirframePartId.Fin, hole, petalFactor);
        }

        _integrity[(int)AirframePartId.Fin] = 0.5 * (_finHalfIntegrity[0] + _finHalfIntegrity[1]);
        _revision++;

        if (_finHalfIntegrity[0] <= 0.05 && _finHalfIntegrity[1] <= 0.05)
        {
            DetachPart(AirframePartId.Fin);
        }
        else if (!IsDetached(AirframePartId.Rudder)
            && _rudderHalfIntegrity[0] <= 0.12 && _rudderHalfIntegrity[1] <= 0.12)
        {
            DetachPart(AirframePartId.Rudder);
        }
    }

    /// <summary>Detaches one vertical fin half on a twin-fin aircraft (or the sole fin on single-fin).</summary>
    public void DetachFinHalf(int finIndex)
    {
        if (_finCount < 2 || (uint)finIndex >= 2u)
        {
            DetachPart(AirframePartId.Fin);
            return;
        }
        if (IsDetached(AirframePartId.Fin))
        {
            return;
        }

        _finHalfIntegrity[finIndex] = 0.0;
        _rudderHalfIntegrity[finIndex] = 0.0;
        _integrity[(int)AirframePartId.Fin] = 0.5 * (_finHalfIntegrity[0] + _finHalfIntegrity[1]);
        _integrity[(int)AirframePartId.Rudder] = 0.5 * (_rudderHalfIntegrity[0] + _rudderHalfIntegrity[1]);
        _revision++;

        if (_finHalfIntegrity[0] <= 0.05 && _finHalfIntegrity[1] <= 0.05)
        {
            DetachPart(AirframePartId.Fin);
        }
        else if (!IsDetached(AirframePartId.Rudder)
            && _rudderHalfIntegrity[0] <= 0.12 && _rudderHalfIntegrity[1] <= 0.12)
        {
            DetachPart(AirframePartId.Rudder);
        }
    }

    /// <summary>
    /// Total parasite battle drag increment <c>ΔC_D0</c> across attached skin perforations,
    /// petaling, shattered canopy, damaged fuselage/nacelles, and exposed detachment stubs
    /// (Spec 0156). Uses configured reference wing area.
    /// </summary>
    public double ParasiteDragIncrement() => ParasiteDragIncrement(_referenceWingAreaM2);

    /// <summary>Total parasite battle drag increment <c>ΔC_D0</c> normalized by <paramref name="wingAreaM2"/>.</summary>
    public double ParasiteDragIncrement(double wingAreaM2)
    {
        double areaRef = DeterministicMath.Max(4.0, wingAreaM2);
        double cd = 0.0;
        for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
        {
            cd += PartBattleDragCd((AirframePartId)i, areaRef);
        }
        return DeterministicMath.Clamp(cd, 0.0, 0.25);
    }

    /// <summary>Per-part parasite battle drag increment <c>ΔC_D0,p</c> normalized by <paramref name="wingAreaM2"/>.</summary>
    public double PartBattleDragCd(AirframePartId part, double wingAreaM2)
    {
        int idx = (int)part;
        if (part is AirframePartId.Engine0 or AirframePartId.Engine1
            or AirframePartId.Engine2 or AirframePartId.Engine3)
        {
            int engIdx = idx - (int)AirframePartId.Engine0;
            if (engIdx >= _engineCount)
            {
                return 0.0;
            }
        }

        bool isBattleDragPart = part is
            AirframePartId.WingInnerL or AirframePartId.WingInnerR or
            AirframePartId.WingOuterL or AirframePartId.WingOuterR or
            AirframePartId.TailplaneL or AirframePartId.TailplaneR or
            AirframePartId.Fin or
            AirframePartId.FuselageFront or AirframePartId.FuselageCenter or AirframePartId.FuselageRear or
            AirframePartId.Cockpit or
            AirframePartId.Engine0 or AirframePartId.Engine1 or
            AirframePartId.Engine2 or AirframePartId.Engine3;
        if (!isBattleDragPart)
        {
            return 0.0;
        }

        if (IsDetached(part))
        {
            return ExposedStubDragCd(part);
        }

        double areaRef = DeterministicMath.Max(4.0, wingAreaM2);
        double holeArea = _partHoleAreaM2[idx];
        double petal = _partPetalFactor[idx];
        double integrity = part == AirframePartId.Fin ? EffectiveFinIntegrity() : _integrity[idx];
        if (holeArea <= 0.0 && integrity < 0.999)
        {
            holeArea = NominalPartAreaM2(part) * (1.0 - integrity);
            petal = 1.6;
        }

        double cdHole = part switch
        {
            AirframePartId.Cockpit => 2.0,
            AirframePartId.Engine0 or AirframePartId.Engine1
                or AirframePartId.Engine2 or AirframePartId.Engine3 => 1.8,
            AirframePartId.FuselageFront or AirframePartId.FuselageCenter
                or AirframePartId.FuselageRear => 1.5,
            _ => 1.6,
        };

        double cd = holeArea > 0.0 ? petal * cdHole * (holeArea / areaRef) : 0.0;

        // Shattered/blown canopy open-cockpit wake disruption.
        if (part == AirframePartId.Cockpit && integrity < 0.65)
        {
            cd += 0.006 * (1.0 - integrity / 0.65);
        }

        // Twin-fin aircraft with 1 of 2 fins completely sheared off carries an exposed fin stub.
        if (part == AirframePartId.Fin && _finCount >= 2)
        {
            bool leftLost = _finHalfIntegrity[0] <= 0.05;
            bool rightLost = _finHalfIntegrity[1] <= 0.05;
            if (leftLost ^ rightLost)
            {
                cd += 0.008;
            }
        }

        // Burned-off doped fabric skin on geodetic/lattice airframes exposes open ribs (Spec 0159).
        if (part == AirframePartId.WingInnerL && _fabricBurnFraction[0] > 0.0)
        {
            cd += 0.032 * _fabricBurnFraction[0];
        }
        else if (part == AirframePartId.WingInnerR && _fabricBurnFraction[1] > 0.0)
        {
            cd += 0.032 * _fabricBurnFraction[1];
        }

        return cd;
    }

    private double ExposedStubDragCd(AirframePartId part)
    {
        return part switch
        {
            AirframePartId.WingInnerL or AirframePartId.WingInnerR => 0.026,
            AirframePartId.WingOuterL => IsDetached(AirframePartId.WingInnerL) ? 0.0 : 0.018,
            AirframePartId.WingOuterR => IsDetached(AirframePartId.WingInnerR) ? 0.0 : 0.018,
            AirframePartId.TailplaneL or AirframePartId.TailplaneR =>
                IsDetached(AirframePartId.FuselageRear) ? 0.0 : 0.010,
            AirframePartId.Fin => IsDetached(AirframePartId.FuselageRear) ? 0.0 : 0.012,
            AirframePartId.FuselageRear => 0.032,
            AirframePartId.FuselageFront => 0.028,
            AirframePartId.Engine0 or AirframePartId.Engine1
                or AirframePartId.Engine2 or AirframePartId.Engine3 => EngineStubDragCd(part),
            _ => 0.0,
        };
    }

    private double EngineStubDragCd(AirframePartId enginePart)
    {
        uint bit = AirframePartHierarchy.Mask(enginePart);
        // Avoid double-counting when the engine went away with an already-detached inner wing.
        if ((IsDetached(AirframePartId.WingInnerL) && (_cascadeMasks[(int)AirframePartId.WingInnerL] & bit) != 0u)
            || (IsDetached(AirframePartId.WingInnerR) && (_cascadeMasks[(int)AirframePartId.WingInnerR] & bit) != 0u))
        {
            return 0.0;
        }
        return 0.012;
    }

    private static double NominalPartAreaM2(AirframePartId part) => part switch
    {
        AirframePartId.WingInnerL or AirframePartId.WingInnerR => 0.28,
        AirframePartId.WingOuterL or AirframePartId.WingOuterR => 0.22,
        AirframePartId.TailplaneL or AirframePartId.TailplaneR => 0.14,
        AirframePartId.Fin => 0.14,
        AirframePartId.FuselageFront or AirframePartId.FuselageCenter or AirframePartId.FuselageRear => 0.24,
        AirframePartId.Cockpit => 0.20,
        AirframePartId.Engine0 or AirframePartId.Engine1
            or AirframePartId.Engine2 or AirframePartId.Engine3 => 0.18,
        _ => 0.0,
    };
}
