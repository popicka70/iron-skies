using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>
/// Per-player authoritative health ledger for the headless multiplayer server
/// (spec 0027 phase 1, step 3 / ADR-0017 G7). Composes attacker projectile damage,
/// cumulative fire burn damage, and in-step simulation health loss (such as a
/// structure or forest-canopy crash inside <c>AircraftSimulator.Step</c>) without
/// overwriting in-step losses or allocating on the hot path.
/// </summary>
public sealed class ServerHealthLedger
{
    private double _burnDamage;
    private double _inStepLoss;

    /// <summary>Cumulative structural fire burn damage since spawn/respawn.</summary>
    public double BurnDamage => _burnDamage;

    /// <summary>Cumulative health removed inside <c>AircraftSimulator.Step</c> since spawn/respawn.</summary>
    public double InStepLoss => _inStepLoss;

    /// <summary>
    /// Records any health drop that occurred during a single simulation step
    /// (<c>max(0, healthBeforeStep - healthAfterStep)</c>).
    /// </summary>
    public void RecordStepLoss(double healthBeforeStep, double healthAfterStep)
    {
        double loss = healthBeforeStep - healthAfterStep;
        if (loss > 0.0)
        {
            _inStepLoss += loss;
        }
    }

    /// <summary>
    /// Advances cumulative burn damage by <paramref name="structuralBurnPerSecond"/> *
    /// <paramref name="dt"/> and returns the authoritative remaining structural health.
    /// When <see cref="InStepLoss"/> is zero, evaluates the exact legacy expression
    /// (<c>structuralHealth - attackerDamage - burnDamage</c>) for bit-identical output.
    /// </summary>
    public double ComposeHealth(
        double structuralHealth,
        double attackerDamage,
        double structuralBurnPerSecond,
        double dt)
    {
        _burnDamage += structuralBurnPerSecond * dt;
        double remaining = _inStepLoss == 0.0
            ? structuralHealth - attackerDamage - _burnDamage
            : structuralHealth - attackerDamage - _burnDamage - _inStepLoss;
        return DeterministicMath.Clamp(remaining, 0.0, structuralHealth);
    }

    /// <summary>Clears accumulated burn and in-step losses on respawn.</summary>
    public void Reset()
    {
        _burnDamage = 0.0;
        _inStepLoss = 0.0;
    }
}
