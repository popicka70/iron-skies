using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AirframeDamageState
{
    private const double LightClotHealthFloor = 0.55;
    private const double LightClotBleedCeiling = 0.006;
    private const double LightClotRatePerSec2 = 0.00025;
    private const double MaxPilotBleedRatePerSec = 0.06;
    private const double SevereWoundHealthThreshold = 0.45;
    private const double SevereWoundBleedThreshold = 0.007;

    private double _pilotHealth = 1.0;
    private double _pilotBleedRatePerSec;
    private double _pilotPainShock;
    private double _pilotTremorPhase;
    private PilotTraumaFlags _pilotTrauma = PilotTraumaFlags.None;
    private byte _lastSyncedPilotByte;

    /// <summary>Normalized pilot health in <c>[0, 1]</c> (1.0 = healthy, 0.0 = incapacitated/killed).</summary>
    public double PilotHealth => _pilotHealth;

    /// <summary>Graded pilot health status (<see cref="PilotHealthStatus"/>).</summary>
    public PilotHealthStatus PilotStatus
    {
        get
        {
            if (_pilot == PilotCondition.Killed || _pilotHealth <= 0.0)
            {
                return PilotHealthStatus.Incapacitated;
            }
            if (_pilot == PilotCondition.Ok && _pilotHealth >= 0.999)
            {
                return PilotHealthStatus.Healthy;
            }
            if (_pilotHealth <= SevereWoundHealthThreshold || _pilotBleedRatePerSec >= SevereWoundBleedThreshold)
            {
                return PilotHealthStatus.SeverelyWounded;
            }
            return PilotHealthStatus.Wounded;
        }
    }

    /// <summary>Cumulative anatomical trauma channels sustained by the pilot.</summary>
    public PilotTraumaFlags PilotTrauma => _pilotTrauma;

    /// <summary>Active bleeding rate (normalized health lost per second).</summary>
    public double PilotBleedRatePerSecond => _pilotBleedRatePerSec;

    /// <summary>True while the pilot is alive and losing health to active bleeding.</summary>
    public bool IsPilotBleeding => _pilot != PilotCondition.Killed && _pilotBleedRatePerSec > 1e-4;

    /// <summary>Transient acute pain/concussion shock in <c>[0, 1]</c> decaying over several seconds.</summary>
    public double PilotPainShock => _pilotPainShock;

    /// <summary>Deterministic tremor oscillator phase (rad) for severe wound control jitter.</summary>
    public double PilotTremorPhase => _pilotTremorPhase;

    private bool PilotIsIntact =>
        _pilot == PilotCondition.Ok
        && _pilotHealth >= 0.999
        && _pilotBleedRatePerSec == 0.0
        && _pilotPainShock == 0.0
        && _pilotTrauma == PilotTraumaFlags.None;

    /// <summary>
    /// Normalized peak stick/rudder command authority (1.0 healthy, graded 0.30..0.92 when wounded, 0.0 when killed).
    /// </summary>
    public double PilotControlAuthorityScale
    {
        get
        {
            if (_pilot == PilotCondition.Killed || _pilotHealth <= 0.0)
            {
                return 0.0;
            }
            if (_pilot == PilotCondition.Ok && _pilotHealth >= 0.999)
            {
                return 1.0;
            }
            return DeterministicMath.Clamp(0.42 + 0.58 * _pilotHealth - 0.14 * _pilotPainShock, 0.30, 0.92);
        }
    }

    /// <summary>
    /// Control input slew-rate multiplier (1.0 healthy; ~0.60 at moderate wound; lower with limb/severe trauma).
    /// </summary>
    public double PilotControlSlewScale
    {
        get
        {
            if (_pilot == PilotCondition.Killed || _pilotHealth <= 0.0)
            {
                return 0.0;
            }
            if (_pilot == PilotCondition.Ok && _pilotHealth >= 0.999)
            {
                return 1.0;
            }
            double limbFactor = (_pilotTrauma & PilotTraumaFlags.Limb) != 0 ? 0.85 : 1.0;
            return DeterministicMath.Clamp((0.32 + 0.56 * _pilotHealth) * limbFactor, 0.25, 0.82);
        }
    }

    /// <summary>
    /// Peak stick/rudder muscle force multiplier for high-<c>qbar</c> hinge-moment blowback
    /// (1.0 healthy; ~0.55 at moderate wound; lower with limb/severe trauma).
    /// </summary>
    public double PilotForceScale
    {
        get
        {
            if (_pilot == PilotCondition.Killed || _pilotHealth <= 0.0)
            {
                return 0.0;
            }
            if (_pilot == PilotCondition.Ok && _pilotHealth >= 0.999)
            {
                return 1.0;
            }
            double limbFactor = (_pilotTrauma & PilotTraumaFlags.Limb) != 0 ? 0.82 : 1.0;
            return DeterministicMath.Clamp((0.28 + 0.54 * _pilotHealth) * limbFactor, 0.22, 0.80);
        }
    }

    /// <summary>
    /// Vision impairment severity in <c>[0, 1]</c> driving subtle cockpit vignette / dimness and AI acuity loss.
    /// Exact 0.0 when healthy.
    /// </summary>
    public double PilotVisionImpairment
    {
        get
        {
            if (_pilot == PilotCondition.Killed || _pilotHealth <= 0.0)
            {
                return 1.0;
            }
            if (_pilot == PilotCondition.Ok && _pilotHealth >= 0.999)
            {
                return 0.0;
            }
            double headBonus = (_pilotTrauma & PilotTraumaFlags.Head) != 0 ? 0.18 : 0.0;
            return DeterministicMath.Clamp((1.0 - _pilotHealth) * 0.70 + _pilotPainShock * 0.28 + headBonus, 0.0, 0.92);
        }
    }

    /// <summary>Subtle control tremor amplitude (0..0.065) on severe trauma or acute shock; exact 0.0 when healthy.</summary>
    public double PilotTremorAmplitude
    {
        get
        {
            if (_pilot != PilotCondition.Wounded)
            {
                return 0.0;
            }
            if (_pilotHealth > 0.55 && _pilotPainShock <= 0.25)
            {
                return 0.0;
            }
            return DeterministicMath.Clamp(
                DeterministicMath.Max(0.0, 0.55 - _pilotHealth) * 0.08 + _pilotPainShock * 0.05,
                0.0, 0.065);
        }
    }

    private void ResetPilotState()
    {
        _pilot = PilotCondition.Ok;
        _pilotHealth = 1.0;
        _pilotBleedRatePerSec = 0.0;
        _pilotPainShock = 0.0;
        _pilotTremorPhase = 0.0;
        _pilotTrauma = PilotTraumaFlags.None;
        _lastSyncedPilotByte = 0;
    }

    /// <summary>
    /// Applies direct ballistic, shrapnel, or thermal trauma to the pilot, updating normalized health,
    /// bleeding rate, pain shock, <see cref="PilotCondition"/>, and simulation damage events (0 B alloc).
    /// </summary>
    public void ApplyPilotDamage(
        double healthLoss,
        double bleedRatePerSec,
        PilotTraumaFlags trauma,
        double painShock = 0.35)
    {
        if (_pilot == PilotCondition.Killed)
        {
            return;
        }
        double loss = double.IsFinite(healthLoss) ? DeterministicMath.Max(0.0, healthLoss) : 0.0;
        double bleed = double.IsFinite(bleedRatePerSec) ? DeterministicMath.Max(0.0, bleedRatePerSec) : 0.0;
        if (loss <= 0.0 && bleed <= 0.0 && trauma == PilotTraumaFlags.None)
        {
            return;
        }

        PilotCondition prev = _pilot;
        _pilotHealth = DeterministicMath.Clamp(_pilotHealth - loss, 0.0, 1.0);
        _pilotTrauma |= trauma;
        if (double.IsFinite(painShock) && painShock > 0.0)
        {
            _pilotPainShock = DeterministicMath.Clamp(
                DeterministicMath.Max(_pilotPainShock, painShock) + loss * 0.45, 0.0, 1.0);
        }
        if (bleed > 0.0)
        {
            _pilotBleedRatePerSec = DeterministicMath.Clamp(
                _pilotBleedRatePerSec + bleed, 0.0, MaxPilotBleedRatePerSec);
        }

        if (_pilotHealth <= 0.0)
        {
            _pilotHealth = 0.0;
            _pilotBleedRatePerSec = 0.0;
            _pilot = PilotCondition.Killed;
            if (prev != PilotCondition.Killed)
            {
                RaiseEvent(AirframeDamageEventFlags.PilotKilled);
            }
        }
        else if (_pilotHealth < 0.999)
        {
            if (_pilot == PilotCondition.Ok)
            {
                _pilot = PilotCondition.Wounded;
                RaiseEvent(AirframeDamageEventFlags.PilotWounded);
            }
        }

        _lastSyncedPilotByte = PackPilotWireByte();
        _revision++;
    }

    /// <summary>
    /// Advances deterministic pilot physiology for one fixed timestep <paramref name="dt"/>:
    /// bleeding progression (with light-wound clotting vs severe bleed-out to incapacitation),
    /// pain shock decay, severe-wound tremor phase, and 4-bit wire-sync revision bumping (0 B alloc).
    /// </summary>
    public void StepPilotPhysiology(double dt)
    {
        if (PilotIsIntact || !double.IsFinite(dt) || dt <= 0.0)
        {
            return;
        }

        if (_pilotPainShock > 0.0)
        {
            double nextShock = _pilotPainShock - (0.14 * _pilotPainShock + 0.025) * dt;
            _pilotPainShock = nextShock <= 0.001 ? 0.0 : nextShock;
        }

        if (_pilot == PilotCondition.Killed)
        {
            return;
        }

        if (PilotTremorAmplitude > 0.0)
        {
            _pilotTremorPhase += dt * 11.5;
            if (_pilotTremorPhase >= DeterministicMath.TwoPi)
            {
                _pilotTremorPhase -= DeterministicMath.TwoPi;
            }
        }

        if (_pilotBleedRatePerSec > 0.0)
        {
            _pilotHealth = DeterministicMath.Max(0.0, _pilotHealth - _pilotBleedRatePerSec * dt);
            if (_pilotHealth > LightClotHealthFloor && _pilotBleedRatePerSec < LightClotBleedCeiling)
            {
                double clotted = _pilotBleedRatePerSec - LightClotRatePerSec2 * dt;
                _pilotBleedRatePerSec = clotted <= 1e-4 ? 0.0 : clotted;
            }

            if (_pilotHealth <= 0.0)
            {
                _pilotHealth = 0.0;
                _pilotBleedRatePerSec = 0.0;
                _pilot = PilotCondition.Killed;
                RaiseEvent(AirframeDamageEventFlags.PilotKilled);
                _lastSyncedPilotByte = PackPilotWireByte();
                _revision++;
                return;
            }
        }

        byte packed = PackPilotWireByte();
        if (packed != _lastSyncedPilotByte)
        {
            _lastSyncedPilotByte = packed;
            _revision++;
        }
    }

    /// <summary>
    /// Packs pilot condition, 4-bit quantized health, and bleeding flag into byte 20 of
    /// <c>NetProtocol.NetAirframeDamage</c> with zero wire-size increase and full legacy
    /// compatibility (<c>Healthy == 0x00</c>, <c>Killed == 0x02</c>).
    /// </summary>
    public byte PackPilotWireByte()
    {
        if (_pilot == PilotCondition.Ok && _pilotHealth >= 0.999)
        {
            return (byte)PilotCondition.Ok;
        }
        if (_pilot == PilotCondition.Killed || _pilotHealth <= 0.0)
        {
            return (byte)PilotCondition.Killed;
        }

        int nibble = (int)(DeterministicMath.Clamp(_pilotHealth, 0.0, 1.0) * 15.0 + 0.5);
        if (nibble < 1) nibble = 1;
        if (nibble > 14) nibble = 14;
        byte b = (byte)((byte)PilotCondition.Wounded | 0x04 | (nibble << 3));
        if (_pilotBleedRatePerSec > 1e-4)
        {
            b |= 0x80;
        }
        return b;
    }

    /// <summary>Applies a raw byte 20 wire value (supporting both legacy 0/1/2 and packed extended pilot health).</summary>
    internal void ApplyPilotWireByte(byte raw)
    {
        if ((raw & 0x04) == 0)
        {
            PilotCondition cond = (PilotCondition)System.Math.Clamp(raw & 0x03, 0, (int)PilotCondition.Killed);
            ApplyLegacyPilotCondition(cond);
            _lastSyncedPilotByte = PackPilotWireByte();
            return;
        }

        int condBits = raw & 0x03;
        int nibble = (raw >> 3) & 0x0F;
        bool bleeding = (raw & 0x80) != 0;

        if (condBits >= (int)PilotCondition.Killed || nibble == 0)
        {
            _pilot = PilotCondition.Killed;
            _pilotHealth = 0.0;
            _pilotBleedRatePerSec = 0.0;
        }
        else
        {
            double syncedHealth = DeterministicMath.Clamp(nibble / 15.0, 1.0 / 15.0, 14.0 / 15.0);
            if (_pilot == PilotCondition.Ok || syncedHealth < _pilotHealth - 0.02)
            {
                _pilotPainShock = DeterministicMath.Max(_pilotPainShock, 0.35);
            }
            _pilot = PilotCondition.Wounded;
            _pilotHealth = syncedHealth;
            _pilotBleedRatePerSec = bleeding
                ? DeterministicMath.Max(_pilotBleedRatePerSec, 0.010)
                : 0.0;
        }
        _lastSyncedPilotByte = PackPilotWireByte();
    }

    private void ApplyLegacyPilotCondition(PilotCondition cond)
    {
        _pilot = cond;
        if (cond == PilotCondition.Ok)
        {
            _pilotHealth = 1.0;
            _pilotBleedRatePerSec = 0.0;
            _pilotPainShock = 0.0;
            _pilotTrauma = PilotTraumaFlags.None;
        }
        else if (cond == PilotCondition.Killed)
        {
            _pilotHealth = 0.0;
            _pilotBleedRatePerSec = 0.0;
        }
        else
        {
            _pilotHealth = DeterministicMath.Min(_pilotHealth, 0.55);
        }
    }
}
