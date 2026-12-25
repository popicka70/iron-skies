using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

public sealed partial class GunnerSystem
{
    private const double FlexibleGDegradeStart = 1.5;
    private const double FlexibleGPinThreshold = 3.5;
    private const double OpenSlipstreamRefQbarPa = 7_500.0;
    private const double EnclosedSlipstreamRefQbarPa = 25_000.0;
    private const double MinSlipstreamRateFactor = 0.15;
    private const double DefaultPoweredMinAccelDegPerSec2 = 180.0;
    private const double DefaultPoweredAccelRateFactor = 4.5;

    private double _dynamicPressurePa;
    private double _indicatedAirspeedMs;
    private double _loadFactorG = 1.0;

    private sealed partial class MountState
    {
        public double AzimuthVelDegPerSec;
        public double ElevationVelDegPerSec;
        public double AngularSpeedDegPerSec;
        public bool IsCutout;
        public bool TriggerBlockedByCutout;
    }

    /// <summary>Current dynamic pressure (Pa) applied to flexible-mount slipstream drag.</summary>
    public double FlightDynamicPressurePa => _dynamicPressurePa;

    /// <summary>Current indicated airspeed (m/s) applied to convective barrel cooling.</summary>
    public double FlightIndicatedAirspeedMs => _indicatedAirspeedMs;

    /// <summary>Current aircraft load factor (G) applied to flexible-mount gunner tracking.</summary>
    public double FlightLoadFactorG => _loadFactorG;

    /// <summary>
    /// Updates aerodynamic and inertial flight environment for subsequent <see cref="Step"/> calls.
    /// Zero allocations.
    /// </summary>
    public void SetFlightEnvironment(
        double dynamicPressurePa,
        double indicatedAirspeedMs,
        double loadFactorG)
    {
        double qbar = double.IsFinite(dynamicPressurePa) && dynamicPressurePa > 0.0
            ? dynamicPressurePa
            : 0.0;
        double ias = double.IsFinite(indicatedAirspeedMs) && indicatedAirspeedMs > 0.0
            ? indicatedAirspeedMs
            : 0.0;

        if (ias <= 0.0 && qbar > 0.0)
        {
            ias = DeterministicMath.Sqrt(2.0 * qbar / Isa.SeaLevelDensityKgM3);
        }
        else if (qbar <= 0.0 && ias > 0.0)
        {
            qbar = 0.5 * Isa.SeaLevelDensityKgM3 * ias * ias;
        }

        _dynamicPressurePa = qbar;
        _indicatedAirspeedMs = ias;
        _loadFactorG = double.IsFinite(loadFactorG) ? loadFactorG : 1.0;
    }

    public double MountAzimuthVelDegPerSec(int index) => _mounts[index].AzimuthVelDegPerSec;
    public double MountElevationVelDegPerSec(int index) => _mounts[index].ElevationVelDegPerSec;
    public double MountAngularSpeedDegPerSec(int index) => _mounts[index].AngularSpeedDegPerSec;

    /// <summary>
    /// Samples the optional 36-element elevation profile lift cam (<see cref="GunMountDefinition.ProfileCamMinElDeg"/>)
    /// using linear wrap-safe interpolation every 10° of body azimuth <c>[0°, 360°)</c>. Zero allocations.
    /// </summary>
    public static double SampleProfileCamMinElDeg(GunMountDefinition def, double azimuthDeg)
    {
        double[]? cam = def.ProfileCamMinElDeg;
        if (cam is null || cam.Length != 36)
        {
            return def.ElevationMinDeg;
        }

        double wrapped = azimuthDeg % 360.0;
        if (wrapped < 0.0)
        {
            wrapped += 360.0;
        }

        double scaled = wrapped * 0.1;
        int idx0 = (int)DeterministicMath.Floor(scaled);
        if (idx0 >= 36)
        {
            idx0 = 0;
        }

        int idx1 = idx0 == 35 ? 0 : idx0 + 1;
        double frac = scaled - idx0;
        double lifted = DeterministicMath.Lerp(cam[idx0], cam[idx1], frac);
        return DeterministicMath.Clamp(lifted, def.ElevationMinDeg, def.ElevationMaxDeg);
    }

    /// <summary>
    /// Computes the flexible-mount load-factor tracking multiplier in <c>[0, 1]</c>:
    /// <c>1.0</c> up to <c>1.5 G</c>, linear slowdown to <c>0.0</c> (pinned) at <c>&gt;= 3.5 G</c>.
    /// Powered turrets are unaffected in this range and return <c>1.0</c>.
    /// </summary>
    public static double ComputeLoadFactorScale(bool powered, double loadFactorG)
    {
        if (powered)
        {
            return 1.0;
        }

        double g = DeterministicMath.Abs(loadFactorG);
        if (g <= FlexibleGDegradeStart)
        {
            return 1.0;
        }

        if (g >= FlexibleGPinThreshold)
        {
            return 0.0;
        }

        return 1.0 - (g - FlexibleGDegradeStart) / (FlexibleGPinThreshold - FlexibleGDegradeStart);
    }

    /// <summary>
    /// Computes the aerodynamic slipstream slew-rate multiplier in <c>[0.15, 1.0]</c> for flexible
    /// mounts as a function of dynamic pressure <paramref name="dynamicPressurePa"/> and
    /// <c>sin(angleToAirflow)</c> relative to the longitudinal fuselage axis <c>±X</c>.
    /// </summary>
    public static double ComputeSlipstreamScale(
        GunMountDefinition def, Vec3 currentDirBody, double dynamicPressurePa)
    {
        if (def.Powered || dynamicPressurePa <= 0.0)
        {
            return 1.0;
        }

        // Airflow aligns along fuselage longitudinal axis (±X); perpendicular component is sin(theta).
        double sinAngle = DeterministicMath.Sqrt(
            currentDirBody.Y * currentDirBody.Y + currentDirBody.Z * currentDirBody.Z);
        double effectiveQbar = dynamicPressurePa * sinAngle;
        double refQbar = def.IsOpenSlipstream ? OpenSlipstreamRefQbarPa : EnclosedSlipstreamRefQbarPa;
        double scale = 1.0 / (1.0 + effectiveQbar / refQbar);
        return DeterministicMath.Clamp(scale, MinSlipstreamRateFactor, 1.0);
    }

    private void InitMountStartPose(MountState m)
    {
        GunMountDefinition def = m.Def;
        GetAzimuthArcBounds(def, out double centerDeg, out double halfSpanDeg, out bool isFull360);

        double az = def.StartAzimuthDeg.HasValue
            ? ClampAzimuthToArc(def, def.StartAzimuthDeg.Value)
            : centerDeg;
        double el = def.StartElevationDeg.HasValue
            ? DeterministicMath.Clamp(def.StartElevationDeg.Value, def.ElevationMinDeg, def.ElevationMaxDeg)
            : DeterministicMath.Clamp(0.0, def.ElevationMinDeg, def.ElevationMaxDeg);

        el = DeterministicMath.Max(el, SampleProfileCamMinElDeg(def, az));

        // If no explicit start angle was authored and the default midpoint falls inside an occlusion
        // cone (e.g. ju52-3m dorsal facing forward at 0 deg), pick a safe un-occluded starting pose.
        if (!def.StartAzimuthDeg.HasValue && !def.StartElevationDeg.HasValue
            && IsOccluded(m, FromAzEl(az, el)))
        {
            FindUnoccludedStartPose(m, centerDeg, halfSpanDeg, isFull360, ref az, ref el);
        }

        m.AzimuthDeg = az;
        m.ElevationDeg = el;
        m.IsCutout = IsOccluded(m, FromAzEl(az, el));
    }

    private void FindUnoccludedStartPose(
        MountState m,
        double centerDeg,
        double halfSpanDeg,
        bool isFull360,
        ref double az,
        ref double el)
    {
        GunMountDefinition def = m.Def;
        if (isFull360)
        {
            double aftAz = NormalizeDeg(centerDeg + 180.0);
            double aftEl = DeterministicMath.Max(el, SampleProfileCamMinElDeg(def, aftAz));
            if (!IsOccluded(m, FromAzEl(aftAz, aftEl)))
            {
                az = aftAz;
                el = aftEl;
                return;
            }
        }

        for (double delta = 15.0; delta <= halfSpanDeg + 1e-6; delta += 15.0)
        {
            double step = DeterministicMath.Min(delta, halfSpanDeg);
            for (int sign = 1; sign >= -1; sign -= 2)
            {
                double candAz = NormalizeDeg(centerDeg + sign * step);
                double candEl = DeterministicMath.Max(el, SampleProfileCamMinElDeg(def, candAz));
                if (!IsOccluded(m, FromAzEl(candAz, candEl)))
                {
                    az = candAz;
                    el = candEl;
                    return;
                }
            }
        }

        for (double lift = el + 15.0; lift <= def.ElevationMaxDeg + 1e-6; lift += 15.0)
        {
            double candEl = DeterministicMath.Min(lift, def.ElevationMaxDeg);
            if (!IsOccluded(m, FromAzEl(az, candEl)))
            {
                el = candEl;
                return;
            }
        }
    }

    private void InitMountKinematics(MountState m)
    {
        m.AzimuthVelDegPerSec = 0.0;
        m.ElevationVelDegPerSec = 0.0;
        m.AngularSpeedDegPerSec = 0.0;
    }

    private void StepMountKinematics(
        MountState m, double targetAzDeg, double targetElDeg, double dt, bool clampToArc)
    {
        if (dt <= 0.0)
        {
            return;
        }

        GunMountDefinition def = m.Def;
        double oldAz = m.AzimuthDeg;
        double oldEl = m.ElevationDeg;

        Vec3 curDir = FromAzEl(oldAz, oldEl);
        double gScale = ComputeLoadFactorScale(def.Powered, _loadFactorG);
        double slipScale = ComputeSlipstreamScale(def, curDir, _dynamicPressurePa);
        double rateScale = gScale * slipScale;

        double maxAzRate = def.TraverseRateDegPerSec * rateScale;
        double maxElRate = def.ElevationRateDegPerSec * rateScale;

        bool useInertia = def.Powered || def.SlewAccelDegPerSec2.HasValue;
        double azAccel = def.SlewAccelDegPerSec2
            ?? DeterministicMath.Max(DefaultPoweredMinAccelDegPerSec2, def.TraverseRateDegPerSec * DefaultPoweredAccelRateFactor);
        double elAccel = def.SlewAccelDegPerSec2
            ?? DeterministicMath.Max(DefaultPoweredMinAccelDegPerSec2, def.ElevationRateDegPerSec * DefaultPoweredAccelRateFactor);

        // 1. Azimuth traverse (wrap-safe for full 360°, strictly arc-bounded for limited arcs).
        GetAzimuthArcBounds(def, out double centerDeg, out double halfSpanDeg, out bool isFull360);
        if (isFull360 || !clampToArc)
        {
            double errAz = NormalizeDeg(targetAzDeg - oldAz);
            double nextAz;
            if (useInertia)
            {
                double nextVel = StepInertialVelocity(m.AzimuthVelDegPerSec, errAz, maxAzRate, azAccel, dt, out double stepAz);
                m.AzimuthVelDegPerSec = nextVel;
                nextAz = NormalizeDeg(oldAz + stepAz);
            }
            else
            {
                double stepAz = DeterministicMath.Clamp(errAz, -maxAzRate * dt, maxAzRate * dt);
                nextAz = NormalizeDeg(oldAz + stepAz);
                m.AzimuthVelDegPerSec = stepAz / dt;
            }

            m.AzimuthDeg = nextAz;
        }
        else
        {
            double curOffset = DeterministicMath.Clamp(NormalizeDeg(oldAz - centerDeg), -halfSpanDeg, halfSpanDeg);
            double tgtOffset = DeterministicMath.Clamp(NormalizeDeg(targetAzDeg - centerDeg), -halfSpanDeg, halfSpanDeg);
            double errOffset = tgtOffset - curOffset;
            double nextOffset;
            if (useInertia)
            {
                double nextVel = StepInertialVelocity(m.AzimuthVelDegPerSec, errOffset, maxAzRate, azAccel, dt, out double stepAz);
                nextOffset = curOffset + stepAz;
                if (nextOffset < -halfSpanDeg)
                {
                    nextOffset = -halfSpanDeg;
                    if (nextVel < 0.0) nextVel = 0.0;
                }
                else if (nextOffset > halfSpanDeg)
                {
                    nextOffset = halfSpanDeg;
                    if (nextVel > 0.0) nextVel = 0.0;
                }

                m.AzimuthVelDegPerSec = nextVel;
            }
            else
            {
                double stepAz = DeterministicMath.Clamp(errOffset, -maxAzRate * dt, maxAzRate * dt);
                nextOffset = DeterministicMath.Clamp(curOffset + stepAz, -halfSpanDeg, halfSpanDeg);
                m.AzimuthVelDegPerSec = (nextOffset - curOffset) / dt;
            }

            m.AzimuthDeg = NormalizeDeg(centerDeg + nextOffset);
        }

        // 2. Elevation with smooth ProfileCamMinElDeg lift floor at the new azimuth.
        double camMinEl = SampleProfileCamMinElDeg(def, m.AzimuthDeg);
        double clampedTargetEl = DeterministicMath.Clamp(targetElDeg, camMinEl, def.ElevationMaxDeg);
        double errEl = clampedTargetEl - oldEl;
        double nextEl;
        if (useInertia)
        {
            double nextVel = StepInertialVelocity(m.ElevationVelDegPerSec, errEl, maxElRate, elAccel, dt, out double stepEl);
            nextEl = oldEl + stepEl;
            if (nextEl < camMinEl)
            {
                // Profile cam track mechanically lifts the barrel up and over the fin.
                nextEl = camMinEl;
                if (nextVel < 0.0) nextVel = 0.0;
            }
            else if (nextEl > def.ElevationMaxDeg)
            {
                nextEl = def.ElevationMaxDeg;
                if (nextVel > 0.0) nextVel = 0.0;
            }

            m.ElevationVelDegPerSec = nextVel;
        }
        else
        {
            double stepEl = DeterministicMath.Clamp(errEl, -maxElRate * dt, maxElRate * dt);
            nextEl = DeterministicMath.Clamp(oldEl + stepEl, camMinEl, def.ElevationMaxDeg);
            m.ElevationVelDegPerSec = (nextEl - oldEl) / dt;
        }

        m.ElevationDeg = nextEl;

        double actualAzRate = NormalizeDeg(m.AzimuthDeg - oldAz) / dt;
        double actualElRate = (m.ElevationDeg - oldEl) / dt;
        m.AngularSpeedDegPerSec = DeterministicMath.Sqrt(
            actualAzRate * actualAzRate + actualElRate * actualElRate);
    }

    /// <summary>
    /// Discrete-time zero-overshoot acceleration/deceleration velocity step for powered turrets.
    /// Accelerates at <paramref name="accel"/> up to <paramref name="maxRate"/> and tracks the
    /// exact discrete braking curve into <paramref name="error"/> = 0 without oscillation.
    /// </summary>
    private static double StepInertialVelocity(
        double currentVel, double error, double maxRate, double accel, double dt, out double step)
    {
        if (maxRate <= 0.0 || accel <= 0.0)
        {
            step = 0.0;
            return 0.0;
        }

        double absErr = DeterministicMath.Abs(error);
        if (absErr <= 1e-9 && DeterministicMath.Abs(currentVel) <= accel * dt)
        {
            step = error;
            return 0.0;
        }

        double aDt = accel * dt;
        double disc = 2.0 * accel * absErr + 0.25 * aDt * aDt;
        double brakeSpeed = DeterministicMath.Max(0.0, DeterministicMath.Sqrt(disc) - 0.5 * aDt);
        double desiredSpeed = DeterministicMath.Min(maxRate, DeterministicMath.Min(brakeSpeed, absErr / dt));
        double desiredVel = DeterministicMath.Sign(error) * desiredSpeed;
        double nextVel = MoveToward(currentVel, desiredVel, aDt);

        step = nextVel * dt;
        if (absErr <= DeterministicMath.Abs(step)
            && DeterministicMath.Sign(step) == DeterministicMath.Sign(error)
            && DeterministicMath.Abs(nextVel) <= aDt * 1.5)
        {
            step = error;
            return 0.0;
        }

        return nextVel;
    }
}
