using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>
/// Per-vehicle analytic blast-throw, hop, skid, rollover, and tank turret pop-off state
/// embedded by value inside <see cref="GroundVehicleInstance"/> (zero heap allocations).
/// </summary>
public struct VehicleTumbleState
{
    public bool Active;
    public bool Resting;
    public double VelEastMs;
    public double VelNorthMs;
    public double VelUpMs;
    /// <summary>Vertical height above local terrain/road surface during a blast hop (m); settles to 0.</summary>
    public double HeightOffsetM;
    public double YawRateRadS;
    public double PitchOffsetRad;
    public double PitchRateRadS;
    /// <summary>Body roll offset relative to terrain (rad); settles cleanly at 0°, ±90°, or ±180°.</summary>
    public double RollOffsetRad;
    public double RollRateRadS;
    public double AgeSeconds;

    // Optional popped tank turret ballistic trajectory (relative to hull world position at launch).
    public bool TurretPopped;
    public bool TurretResting;
    public double TurretOffsetEastM;
    public double TurretOffsetNorthM;
    public double TurretOffsetUpM;
    public double TurretVelEastMs;
    public double TurretVelNorthMs;
    public double TurretVelUpMs;
    public double TurretSpinRad;
    public double TurretSpinRateRadS;
    public double TurretPitchRad;
    public double TurretPitchRateRadS;

    public readonly bool NeedsStep => Active && (!Resting || (TurretPopped && !TurretResting));
}

/// <summary>
/// Engine-free, deterministic, zero-allocation 30 Hz analytic rigid-body blast-throw,
/// vertical hop, ground-friction skid, yaw spin, 90°/180° rollover, and tank turret pop-off
/// solver (Spec 0088 Phase 4 Step 17 / ADR-0042).
/// Strictly uses <see cref="double"/> and <see cref="DeterministicMath"/>; zero Godot <c>RigidBody3D</c>.
/// </summary>
public static class AnalyticTumbleSolver
{
    public const double GravityMs2 = 9.80665;
    public const double SkidFrictionMu = 1.15;
    public const double RolledFrictionMu = 1.65;
    public const double RestingSpeedThresholdMs = 0.18;
    public const double RestingAngularThresholdRadS = 0.05;
    public const double MaxRollRad = DeterministicMath.Pi;

    /// <summary>
    /// Converts a blast impulse (<c>equivalentTntKg * falloff</c>) into directional throw,
    /// vertical hop, yaw spin, rollover angular velocity away from the bomb epicenter,
    /// and (for lethal tank kills / ammo cook-offs) turret pop-off ballistic launch.
    /// </summary>
    public static void ApplyBlastImpulse(
        ref VehicleTumbleState state,
        double vehicleEastM,
        double vehicleNorthM,
        double vehicleYawRad,
        double blastEastM,
        double blastNorthM,
        double blastImpulseKg,
        double vehicleMassKg,
        bool isArmored,
        bool isTank,
        bool lethalOrCookoff,
        ulong seed)
    {
        if (!double.IsFinite(blastImpulseKg) || blastImpulseKg <= 0.0)
        {
            return;
        }

        double mass = DeterministicMath.Clamp(double.IsFinite(vehicleMassKg) ? vehicleMassKg : 4500.0, 800.0, 80_000.0);
        ComputeAwayDirection(vehicleEastM, vehicleNorthM, blastEastM, blastNorthM, seed, out double awayE, out double awayN);

        // Specific blast momentum proxy (higher for light trucks/cars, lower for 57-tonne Tiger I).
        double massRef = mass / 3500.0;
        double armorDamp = isArmored ? 0.58 : 1.0;
        double specific = (blastImpulseKg / DeterministicMath.Pow(massRef, 0.72)) * armorDamp;

        double u0 = HashUnit(seed ^ 0x9E37_79B9_7F4A_7C15UL);
        double u1 = HashUnit(seed ^ 0xBF58_476D_1CE4_E5B9UL);

        // Linear throw strictly away from the bomb epicenter.
        double throwSpeed = DeterministicMath.Clamp(0.45 * DeterministicMath.Sqrt(specific * 14.0), 0.35, isArmored ? 9.5 : 18.0);
        double hopSpeed = specific >= (isArmored ? 22.0 : 3.5)
            ? DeterministicMath.Clamp(0.28 * DeterministicMath.Sqrt(specific * 10.0) * (0.85 + 0.3 * u0), 0.4, isArmored ? 4.8 : 9.8)
            : 0.0;

        // Roll direction strictly away from the bomb relative to the vehicle's right-hand axis.
        double fwdE = DeterministicMath.Cos(vehicleYawRad);
        double fwdN = DeterministicMath.Sin(vehicleYawRad);
        double rightE = fwdN;
        double rightN = -fwdE;
        double latComp = awayE * rightE + awayN * rightN;
        double longComp = awayE * fwdE + awayN * fwdN;
        double rollSign = DeterministicMath.Abs(latComp) > 0.08
            ? (latComp >= 0.0 ? 1.0 : -1.0)
            : (u0 < 0.5 ? 1.0 : -1.0);

        double rollRate = 0.0;
        if (specific >= (isArmored ? 36.0 : 6.0))
        {
            // Strong blasts roll trucks 90° onto their side or 180° inverted; heavy tanks roll on close heavy hits.
            double rollScale = isArmored ? 0.48 : 0.92;
            rollRate = rollSign * DeterministicMath.Clamp(
                (1.15 + 0.42 * DeterministicMath.Sqrt(specific)) * rollScale * (0.85 + 0.35 * u1),
                0.8,
                isArmored ? 5.2 : 9.2);
        }

        double pitchSign = longComp >= 0.0 ? -1.0 : 1.0;
        double pitchRate = specific >= (isArmored ? 18.0 : 4.0)
            ? pitchSign * DeterministicMath.Clamp(0.32 * DeterministicMath.Sqrt(specific) * (0.6 + 0.6 * u0), 0.2, 3.6)
            : 0.0;

        double yawSpinSign = (latComp * longComp) >= 0.0 ? (u1 < 0.5 ? 1.0 : -1.0) : -rollSign;
        double yawRate = yawSpinSign * DeterministicMath.Clamp(
            0.28 * DeterministicMath.Sqrt(specific) * (0.6 + 0.8 * u1),
            0.15,
            isArmored ? 2.6 : 5.4);

        state.Active = true;
        state.Resting = false;
        state.VelEastMs += awayE * throwSpeed;
        state.VelNorthMs += awayN * throwSpeed;
        state.VelUpMs = DeterministicMath.Max(state.VelUpMs, hopSpeed);
        state.YawRateRadS += yawRate;
        state.PitchRateRadS += pitchRate;
        state.RollRateRadS += rollRate;
        if (state.AgeSeconds > 0.25)
        {
            state.AgeSeconds = 0.0;
        }

        if (isTank && lethalOrCookoff && !state.TurretPopped)
        {
            LaunchTurret(ref state, awayE, awayN, blastImpulseKg, seed ^ 0x517C_C1B7_2722_0A95UL);
        }
    }

    /// <summary>
    /// Launches a spinning tank turret proxy ballistically on lethal tank blast or ammo cook-off.
    /// </summary>
    public static void LaunchTurret(
        ref VehicleTumbleState state,
        double dirEast,
        double dirNorth,
        double intensityKg,
        ulong seed)
    {
        if (state.TurretPopped)
        {
            return;
        }

        double len = DeterministicMath.Sqrt(dirEast * dirEast + dirNorth * dirNorth);
        double dE;
        double dN;
        if (len > 1e-6)
        {
            dE = dirEast / len;
            dN = dirNorth / len;
        }
        else
        {
            double ang = HashUnit(seed ^ 0x2545_F491_4F6C_DD1DUL) * DeterministicMath.TwoPi;
            dE = DeterministicMath.Cos(ang);
            dN = DeterministicMath.Sin(ang);
        }

        double u0 = HashUnit(seed ^ 0xD1B5_4A32_D192_ED03UL);
        double u1 = HashUnit(seed ^ 0xA24B_AED4_963E_E407UL);
        double power = DeterministicMath.Clamp(double.IsFinite(intensityKg) ? intensityKg : 80.0, 20.0, 1500.0);
        double cbrtP = DeterministicMath.Pow(power, 1.0 / 3.0);

        double vUp = DeterministicMath.Clamp(7.5 + 0.95 * cbrtP + 3.0 * u0, 7.5, 17.5);
        double vHoriz = DeterministicMath.Clamp(2.0 + 0.45 * cbrtP + 2.4 * u1, 2.0, 8.5);

        state.Active = true;
        state.TurretPopped = true;
        state.TurretResting = false;
        state.TurretOffsetEastM = 0.0;
        state.TurretOffsetNorthM = 0.0;
        state.TurretOffsetUpM = 1.8; // Nominal tank turret ring height above ground
        state.TurretVelEastMs = dE * vHoriz;
        state.TurretVelNorthMs = dN * vHoriz;
        state.TurretVelUpMs = vUp;
        state.TurretSpinRad = 0.0;
        state.TurretSpinRateRadS = (u0 < 0.5 ? -1.0 : 1.0) * (3.5 + 5.5 * u1);
        state.TurretPitchRad = 0.0;
        state.TurretPitchRateRadS = 2.8 + 4.2 * u0;
    }

    /// <summary>
    /// Advances hull blast throw, vertical hop, friction skid, 90°/180° rollover, and
    /// popped turret ballistics by <paramref name="dtSeconds"/> with zero allocations.
    /// </summary>
    public static void Step(
        ref VehicleTumbleState state,
        double dtSeconds,
        ref double eastM,
        ref double northM,
        ref double yawRad,
        double slopeEast,
        double slopeNorth)
    {
        if (!state.Active || dtSeconds <= 0.0 || !double.IsFinite(dtSeconds))
        {
            return;
        }

        if (!state.Resting)
        {
            StepHull(ref state, dtSeconds, ref eastM, ref northM, ref yawRad, slopeEast, slopeNorth);
        }

        if (state.TurretPopped && !state.TurretResting)
        {
            StepTurret(ref state, dtSeconds);
        }
    }

    private static void StepHull(
        ref VehicleTumbleState state,
        double dt,
        ref double eastM,
        ref double northM,
        ref double yawRad,
        double slopeEast,
        double slopeNorth)
    {
        state.AgeSeconds += dt;
        bool airborne = state.HeightOffsetM > 0.02 || state.VelUpMs > 0.0;
        if (airborne)
        {
            state.VelUpMs -= GravityMs2 * dt;
            state.HeightOffsetM += state.VelUpMs * dt;
            eastM += state.VelEastMs * dt;
            northM += state.VelNorthMs * dt;

            if (state.HeightOffsetM <= 0.0)
            {
                state.HeightOffsetM = 0.0;
                double impactV = -state.VelUpMs;
                if (impactV > 3.2)
                {
                    // One small damped chassis bounce on hard drop, with heavy skid energy loss.
                    state.VelUpMs = impactV * 0.22;
                    state.VelEastMs *= 0.62;
                    state.VelNorthMs *= 0.62;
                    state.PitchRateRadS *= 0.55;
                }
                else
                {
                    state.VelUpMs = 0.0;
                    state.VelEastMs *= 0.58;
                    state.VelNorthMs *= 0.58;
                }
            }
        }
        else
        {
            state.HeightOffsetM = 0.0;
            double gravE = -GravityMs2 * slopeEast;
            double gravN = -GravityMs2 * slopeNorth;
            double mu = DeterministicMath.Abs(state.RollOffsetRad) > 0.55 ? RolledFrictionMu : SkidFrictionMu;
            double frictionAccel = mu * GravityMs2;

            double speed = DeterministicMath.Sqrt(state.VelEastMs * state.VelEastMs + state.VelNorthMs * state.VelNorthMs);
            if (speed > 1e-4)
            {
                double invS = 1.0 / speed;
                double dirE = state.VelEastMs * invS;
                double dirN = state.VelNorthMs * invS;
                double nextVE = state.VelEastMs + (gravE - dirE * frictionAccel) * dt;
                double nextVN = state.VelNorthMs + (gravN - dirN * frictionAccel) * dt;
                double dot = nextVE * dirE + nextVN * dirN;
                if (dot <= 0.0 && DeterministicMath.Sqrt(gravE * gravE + gravN * gravN) <= frictionAccel)
                {
                    double stopT = DeterministicMath.Min(dt, speed / DeterministicMath.Max(1e-4, frictionAccel));
                    eastM += state.VelEastMs * stopT * 0.5;
                    northM += state.VelNorthMs * stopT * 0.5;
                    state.VelEastMs = 0.0;
                    state.VelNorthMs = 0.0;
                }
                else
                {
                    eastM += 0.5 * (state.VelEastMs + nextVE) * dt;
                    northM += 0.5 * (state.VelNorthMs + nextVN) * dt;
                    state.VelEastMs = nextVE;
                    state.VelNorthMs = nextVN;
                }
            }
            else
            {
                double slopeMag = DeterministicMath.Sqrt(gravE * gravE + gravN * gravN);
                if (slopeMag > frictionAccel)
                {
                    state.VelEastMs += gravE * dt;
                    state.VelNorthMs += gravN * dt;
                    eastM += state.VelEastMs * dt;
                    northM += state.VelNorthMs * dt;
                }
                else
                {
                    state.VelEastMs = 0.0;
                    state.VelNorthMs = 0.0;
                }
            }
        }

        // Yaw spin damping.
        double yawDamp = DeterministicMath.Exp((airborne ? -0.9 : -3.6) * dt);
        yawRad = WrapAngle(yawRad + state.YawRateRadS * dt);
        state.YawRateRadS *= yawDamp;

        // Pitch offset damps back to 0° (terrain-aligned) on ground.
        double pitchSpring = airborne ? 0.0 : -state.PitchOffsetRad * 9.5;
        state.PitchRateRadS = (state.PitchRateRadS + pitchSpring * dt) * DeterministicMath.Exp((airborne ? -0.6 : -4.2) * dt);
        state.PitchOffsetRad = DeterministicMath.Clamp(state.PitchOffsetRad + state.PitchRateRadS * dt, -0.75, 0.75);

        // Rollover stabilization into natural stable rest angles: 0° upright, ±90° side rest, or ±180° inverted.
        double absRoll = DeterministicMath.Abs(state.RollOffsetRad);
        double rollSign = state.RollOffsetRad >= 0.0 ? 1.0 : -1.0;
        double targetRoll = absRoll < 0.62
            ? 0.0
            : (absRoll < 2.28 ? rollSign * DeterministicMath.HalfPi : rollSign * DeterministicMath.Pi);
        double rollSpring = airborne ? 0.0 : (targetRoll - state.RollOffsetRad) * 8.0;
        double rollDamp = DeterministicMath.Exp((airborne ? -0.55 : -3.0) * dt);
        state.RollRateRadS = (state.RollRateRadS + rollSpring * dt) * rollDamp;
        state.RollOffsetRad = DeterministicMath.Clamp(state.RollOffsetRad + state.RollRateRadS * dt, -MaxRollRad, MaxRollRad);

        double curSpeed = DeterministicMath.Sqrt(state.VelEastMs * state.VelEastMs + state.VelNorthMs * state.VelNorthMs);
        bool rollSettled = DeterministicMath.Abs(state.RollOffsetRad - targetRoll) < 0.04;
        if (!airborne
            && state.HeightOffsetM <= 0.0
            && curSpeed < RestingSpeedThresholdMs
            && DeterministicMath.Abs(state.YawRateRadS) < RestingAngularThresholdRadS
            && DeterministicMath.Abs(state.PitchRateRadS) < RestingAngularThresholdRadS
            && DeterministicMath.Abs(state.RollRateRadS) < RestingAngularThresholdRadS
            && rollSettled
            && state.AgeSeconds > 0.35)
        {
            state.VelEastMs = 0.0;
            state.VelNorthMs = 0.0;
            state.VelUpMs = 0.0;
            state.HeightOffsetM = 0.0;
            state.YawRateRadS = 0.0;
            state.PitchRateRadS = 0.0;
            state.PitchOffsetRad = 0.0;
            state.RollRateRadS = 0.0;
            state.RollOffsetRad = targetRoll;
            state.Resting = true;
        }
    }

    private static void StepTurret(ref VehicleTumbleState state, double dt)
    {
        state.TurretVelUpMs -= GravityMs2 * dt;
        state.TurretOffsetEastM += state.TurretVelEastMs * dt;
        state.TurretOffsetNorthM += state.TurretVelNorthMs * dt;
        state.TurretOffsetUpM += state.TurretVelUpMs * dt;
        state.TurretSpinRad = WrapAngle(state.TurretSpinRad + state.TurretSpinRateRadS * dt);
        state.TurretPitchRad = WrapAngle(state.TurretPitchRad + state.TurretPitchRateRadS * dt);

        if (state.TurretOffsetUpM <= 0.0)
        {
            state.TurretOffsetUpM = 0.0;
            state.TurretVelEastMs = 0.0;
            state.TurretVelNorthMs = 0.0;
            state.TurretVelUpMs = 0.0;
            state.TurretSpinRateRadS = 0.0;
            state.TurretPitchRateRadS = 0.0;
            state.TurretResting = true;
        }
    }

    private static void ComputeAwayDirection(
        double vehE, double vehN, double blastE, double blastN, ulong seed, out double awayE, out double awayN)
    {
        double de = vehE - blastE;
        double dn = vehN - blastN;
        double dist = DeterministicMath.Sqrt(de * de + dn * dn);
        if (dist > 1e-4)
        {
            awayE = de / dist;
            awayN = dn / dist;
            return;
        }

        double angle = HashUnit(seed ^ 0x3C6E_F372_FE94_F82BUL) * DeterministicMath.TwoPi;
        awayE = DeterministicMath.Cos(angle);
        awayN = DeterministicMath.Sin(angle);
    }

    private static double WrapAngle(double rad) =>
        rad - DeterministicMath.TwoPi * DeterministicMath.Floor(rad / DeterministicMath.TwoPi + 0.5);

    private static double HashUnit(ulong x)
    {
        ulong z = (x ^ (x >> 30)) * 0xBF58_476D_1CE4_E5B9UL;
        z = (z ^ (z >> 27)) * 0x94D0_49BB_1331_11EBUL;
        z ^= z >> 31;
        return (z >> 11) * (1.0 / 9007199254740992.0);
    }
}
