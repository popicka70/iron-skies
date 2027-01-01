using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

public sealed partial class EngineAudio
{
    private readonly double[] _slotCalibersMm = new double[16];
    private double _lastGroundContactDamage = -1.0;
    private double _groundCrunchCooldownSec;
    private double _waterSmashCooldownSec;

    /// <summary>Triggers a physically typed airframe damage impact sound (zero-alloc).</summary>
    public void TriggerDamageImpact(
        SpitfireAudioMath.DamageImpactKind kind,
        double bodyY,
        double strength = 1.0)
    {
        lock (_synthLock)
        {
            _soundscape?.TriggerDamageImpact(kind, bodyY, strength);
        }
    }

    private void SyncWeaponAndDamageAudioEvents(
        AircraftSimulator sim,
        DamageTarget? playerTarget,
        out double activeFire,
        out double flutterIntensity,
        out bool extDischarging)
    {
        SpitfireSoundscapeSynth soundscape = _soundscape!;
        const double frameDt = 1.0 / 60.0;
        if (_groundCrunchCooldownSec > 0.0) _groundCrunchCooldownSec = Math.Max(0.0, _groundCrunchCooldownSec - frameDt);
        if (_waterSmashCooldownSec > 0.0) _waterSmashCooldownSec = Math.Max(0.0, _waterSmashCooldownSec - frameDt);

        // 1. Sync weapon shot audio 1:1 to authoritative round spawns (read-only).
        WeaponSystem weapons = sim.Weapons;
        int slots = soundscape.Profile.HasForwardGuns ? Math.Min(weapons.SlotCount, _lastSlotFired.Length) : 0;
        if (slots > 0)
        {
            if (!_weaponTrackerInit)
            {
                for (int s = 0; s < slots; s++)
                {
                    _lastSlotFired[s] = weapons.SlotFiredCount(s);
                }
                _weaponTrackerInit = true;
            }
            else
            {
                for (int s = 0; s < slots; s++)
                {
                    int now = weapons.SlotFiredCount(s);
                    int deltaShots = now - _lastSlotFired[s];
                    if (deltaShots < 0)
                    {
                        _lastSlotFired[s] = now;
                        continue;
                    }
                    int emit = Math.Min(deltaShots, 2); // Cap catch-up on frame hitch to avoid burst stack
                    if (emit > 0)
                    {
                        lock (_synthLock)
                        {
                            for (int k = 0; k < emit; k++)
                            {
                                soundscape.TriggerGunShot(_slotCalibres[s], _slotPans[s], 1.0, _slotCalibersMm[s]);
                            }
                        }
                    }
                    _lastSlotFired[s] = now;
                }
            }
        }

        // 2. Drain deterministic airframe damage events (blasts, ground/water crashes, ullage blasts,
        //    ammo cook-offs, spar cracks, cable snaps) BEFORE checking ballistic hits so explosions
        //    and fire burns NEVER trigger generic bullet/bell sounds (Spec 0187).
        FlightTelemetry tel = sim.Telemetry;
        AirframeDamageState af = sim.AirframeDamage;
        AirframeDamageEventFlags dmgEvents = af.ConsumeAudioEvents();
        activeFire = af.IsIntact ? sim.Damage.Fire : af.MaxFireIntensity();
        extDischarging = af.EngineExtinguisherActiveMask != 0;

        bool handledTypedEvent = false;
        if ((dmgEvents & AirframeDamageEventFlags.BlastShockHit) != 0)
        {
            handledTypedEvent = true;
            double blastY = af.LastBlastBodyY;
            double blastStr = af.LastBlastStrength > 0.0 ? af.LastBlastStrength : 0.95;
            lock (_synthLock)
            {
                soundscape.TriggerDamageImpact(SpitfireAudioMath.DamageImpactKind.ExplosionBlast, blastY, blastStr);
            }
        }
        if ((dmgEvents & AirframeDamageEventFlags.WaterImpactHit) != 0 && _waterSmashCooldownSec <= 0.0)
        {
            handledTypedEvent = true;
            _waterSmashCooldownSec = 0.22;
            lock (_synthLock)
            {
                soundscape.TriggerDamageImpact(SpitfireAudioMath.DamageImpactKind.WaterSmash, 0.0, 1.05);
            }
        }
        if ((dmgEvents & AirframeDamageEventFlags.GroundImpactHit) != 0 && _groundCrunchCooldownSec <= 0.0)
        {
            handledTypedEvent = true;
            _groundCrunchCooldownSec = 0.16;
            lock (_synthLock)
            {
                soundscape.TriggerDamageImpact(SpitfireAudioMath.DamageImpactKind.GroundCrunch, 0.0, 1.0);
            }
        }
        if ((dmgEvents & AirframeDamageEventFlags.FuelTankUllageExplosion) != 0)
        {
            handledTypedEvent = true;
            lock (_synthLock)
            {
                soundscape.TriggerDamageImpact(SpitfireAudioMath.DamageImpactKind.FuelUllageBlast, 0.0, 1.15);
            }
        }
        if ((dmgEvents & AirframeDamageEventFlags.AmmoCookOff) != 0)
        {
            handledTypedEvent = true;
            lock (_synthLock)
            {
                soundscape.TriggerDamageImpact(SpitfireAudioMath.DamageImpactKind.AmmoCookOffPop, 0.0, 0.95);
            }
        }

        // Catch ground/water contact damage deltas in case an impact arrived via multiplayer sync.
        double curGroundDmg = sim.GroundContactDamage;
        if (_lastGroundContactDamage >= 0.0 && curGroundDmg > _lastGroundContactDamage + 0.5)
        {
            if (sim.IsDitched && _waterSmashCooldownSec <= 0.0)
            {
                handledTypedEvent = true;
                _waterSmashCooldownSec = 0.22;
                lock (_synthLock)
                {
                    soundscape.TriggerDamageImpact(SpitfireAudioMath.DamageImpactKind.WaterSmash, 0.0, 1.0);
                }
            }
            else if (!sim.IsDitched && _groundCrunchCooldownSec <= 0.0)
            {
                handledTypedEvent = true;
                _groundCrunchCooldownSec = 0.16;
                lock (_synthLock)
                {
                    soundscape.TriggerDamageImpact(SpitfireAudioMath.DamageImpactKind.GroundCrunch, 0.0, 0.95);
                }
            }
        }
        _lastGroundContactDamage = curGroundDmg;

        // 3. Sync own-airframe ballistic impacts typed by striking caliber & explosive filler.
        bool recordedBallisticHit = false;
        if (playerTarget is not null)
        {
            int hitTotal = playerTarget.HitPointTotal;
            if (hitTotal < _lastHitTotal)
            {
                _lastHitTotal = hitTotal;
            }
            else if (hitTotal > _lastHitTotal)
            {
                recordedBallisticHit = true;
                int newHits = Math.Min(hitTotal - _lastHitTotal, 4);
                int count = playerTarget.HitPointCount;
                for (int h = 0; h < newHits; h++)
                {
                    int idx = (hitTotal - 1 - h) % DamageTarget.MaxRecordedHitPoints;
                    double bodyY = count > 0 ? playerTarget.HitPointBody(idx).Y : 0.0;
                    double calMm = count > 0 ? playerTarget.HitPointCaliberMm(idx) : 12.7;
                    bool isExp = count > 0 && playerTarget.HitPointExplosive(idx);
                    SpitfireAudioMath.DamageImpactKind kind = SpitfireAudioMath.ClassifyBallisticImpact(calMm, isExp);
                    double strength = calMm >= 28.0 ? 1.25 : (calMm >= 18.0 ? 1.05 : 0.95);
                    lock (_synthLock)
                    {
                        soundscape.TriggerDamageImpact(kind, bodyY, strength);
                    }
                }
                _lastHitTotal = hitTotal;
            }
        }

        // Multiplayer fallback ONLY when playerTarget is unavailable: never fire on continuous fire burns,
        // ground/water contacts, or already-handled blast shocks — only on sudden discrete ballistic HP drops.
        if (playerTarget is null && !handledTypedEvent && !recordedBallisticHit
            && activeFire <= 0.01 && _lastPlayerHealth >= 0.0)
        {
            double drop = _lastPlayerHealth - sim.Health;
            if (drop > 2.0)
            {
                SpitfireAudioMath.DamageImpactKind fallbackKind = drop >= 14.0
                    ? SpitfireAudioMath.DamageImpactKind.CannonShellHit
                    : (drop >= 6.0
                        ? SpitfireAudioMath.DamageImpactKind.HeavyBulletHit
                        : SpitfireAudioMath.DamageImpactKind.LightBulletHit);
                double str = Math.Clamp(0.65 + drop / 28.0, 0.65, 1.25);
                lock (_synthLock)
                {
                    soundscape.TriggerDamageImpact(fallbackKind, 0.0, str);
                }
            }
        }
        _lastPlayerHealth = sim.Health;

        // 4. Structural spar crack, wing/tail detachment, cable snap, and flutter cues.
        uint detachedMask = af.DetachedMask;
        bool newlyDetached = _audioDamageTrackerInit && (detachedMask & ~_prevAudioDetachedMask) != 0u;
        _prevAudioDetachedMask = detachedMask;
        if (newlyDetached || (dmgEvents & AirframeDamageEventFlags.SparYieldCrack) != 0)
        {
            lock (_synthLock) soundscape.TriggerSparCrack(detached: newlyDetached);
        }
        if ((dmgEvents & AirframeDamageEventFlags.CableSnapped) != 0)
        {
            lock (_synthLock) soundscape.TriggerCableSnap();
        }
        if ((dmgEvents & AirframeDamageEventFlags.FlutterOnset) != 0
            || (_audioDamageTrackerInit && af.FlutterFatigue > _prevAudioFlutterFatigue + 1e-5))
        {
            _flutterAudioHoldSec = 0.45;
        }
        else if (_flutterAudioHoldSec > 0.0)
        {
            _flutterAudioHoldSec = Math.Max(0.0, _flutterAudioHoldSec - frameDt);
        }
        _prevAudioFlutterFatigue = af.FlutterFatigue;
        _audioDamageTrackerInit = true;
        flutterIntensity = _flutterAudioHoldSec > 0.0
            ? Math.Clamp(0.45 + af.FlutterFatigue * 0.55, 0.0, 1.0)
            : (af.FlutterFatigue > 0.25 && tel.SpeedMs > 60.0 ? Math.Clamp((af.FlutterFatigue - 0.25) * 0.65, 0.0, 0.65) : 0.0);
    }
}
