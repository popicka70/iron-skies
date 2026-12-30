using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Single source of truth for the 40-dimensional observation vector shared between
/// the headless training harness (<c>tools/ai_training/env/EnvSlot.cs</c>) and runtime
/// <see cref="LearnedPilot"/> inference. Pure IEEE 754 <c>double</c>, deterministic,
/// zero heap allocation.
/// </summary>
public static class PolicyObservationBuilder
{
    public const int ObservationDim = 40;
    public const int ActionDim = 5;

    /// <summary>
    /// Writes all 40 normalized observation channels into <paramref name="obs"/>.
    /// </summary>
    public static void Write(
        Span<double> obs,
        in AircraftState state,
        in FlightTelemetry telemetry,
        double lastThrottle,
        double healthNormalized,
        double ammoNormalized,
        double engine0Integrity,
        double wingIntegrityAsymmetry,
        in PilotVision vision,
        in PerceivedContact contact,
        double memorySeconds,
        double aglMeters = -1.0,
        double projectedAgl4sMeters = -1.0,
        double vneRatio = 0.0,
        double machRatio = 0.0,
        double gLimitRatio = 0.0,
        double thrustToWeight = 0.25,
        double stallMargin = 1.5,
        double overspeedStress = 0.0)
    {
        if (obs.Length < ObservationDim)
        {
            throw new ArgumentException($"Observation span must have length >= {ObservationDim}.", nameof(obs));
        }

        Vec3 fwd = state.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = state.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -state.Orientation.Rotate(Vec3.UnitZ);

        obs[0] = ClampFinite(telemetry.SpeedMs / 250.0, 0.0, 2.5);
        obs[1] = ClampFinite(state.Position.Z / 10_000.0, 0.0, 2.0);
        obs[2] = ClampFinite(state.VelocityEnu.Z / 50.0, -3.0, 3.0);
        obs[3] = ClampFinite(telemetry.AlphaRad / 0.35, -3.0, 3.0);
        obs[4] = ClampFinite(telemetry.BetaRad / 0.35, -3.0, 3.0);
        obs[5] = ClampFinite((telemetry.LoadFactorG - 1.0) / 8.0, -2.0, 3.0);
        obs[6] = ClampFinite(state.AngularVelocityBody.X / 4.0, -3.0, 3.0);
        obs[7] = ClampFinite(state.AngularVelocityBody.Y / 2.0, -3.0, 3.0);
        obs[8] = ClampFinite(state.AngularVelocityBody.Z / 2.0, -3.0, 3.0);
        obs[9] = ClampFinite(fwd.Z, -1.0, 1.0);
        obs[10] = ClampFinite(right.Z, -1.0, 1.0);
        obs[11] = ClampFinite(-up.Z, -1.0, 1.0);
        obs[12] = ClampFinite(lastThrottle, 0.0, 1.0);
        obs[13] = ClampFinite(healthNormalized, 0.0, 1.0);
        obs[14] = ClampFinite(ammoNormalized, 0.0, 1.0);
        obs[15] = ClampFinite(engine0Integrity, 0.0, 1.0);
        obs[16] = ClampFinite(wingIntegrityAsymmetry, -1.0, 1.0);
        obs[17] = ClampFinite(telemetry.BuffetIntensity, 0.0, 2.0);

        obs[18] = ClampFinite(vision.Acuity, 0.0, 1.0);
        obs[19] = ClampFinite(vision.FieldOfViewScale, 0.0, 1.0);
        obs[20] = ClampFinite(vision.Blackout, 0.0, 1.0);
        obs[21] = ClampFinite(vision.Redout, 0.0, 1.0);

        if (!contact.Known)
        {
            obs.Slice(22, 10).Clear();
        }
        else
        {
            double range = contact.RelativePosition.Length;
            Vec3 relDirBody = range > 1e-6
                ? state.Orientation.InverseRotate(contact.RelativePosition / range)
                : Vec3.UnitX;
            Vec3 relVelBody = state.Orientation.InverseRotate(contact.RelativeVelocity);
            double memDenom = DeterministicMath.Max(1.0, memorySeconds);

            obs[22] = 1.0;
            obs[23] = contact.Visible ? 1.0 : 0.0;
            obs[24] = ClampFinite(relDirBody.X, -1.0, 1.0);
            obs[25] = ClampFinite(relDirBody.Y, -1.0, 1.0);
            obs[26] = ClampFinite(relDirBody.Z, -1.0, 1.0);
            obs[27] = ClampFinite(range / 4000.0, 0.0, 1.0);
            obs[28] = ClampFinite(relVelBody.X / 200.0, -1.0, 1.0);
            obs[29] = ClampFinite(relVelBody.Y / 200.0, -1.0, 1.0);
            obs[30] = ClampFinite(relVelBody.Z / 200.0, -1.0, 1.0);
            obs[31] = ClampFinite(contact.SecondsSinceSeen / memDenom, 0.0, 1.0);
        }

        double effAgl = aglMeters >= 0.0 ? aglMeters : state.Position.Z;
        double effProjAgl4s = aglMeters >= 0.0
            ? projectedAgl4sMeters
            : effAgl + state.VelocityEnu.Z * 4.0;
        obs[32] = ClampFinite(effAgl / 2000.0, 0.0, 2.0);
        obs[33] = ClampFinite(effProjAgl4s / 1000.0, -1.0, 2.0);
        obs[34] = ClampFinite(vneRatio, 0.0, 1.5);
        obs[35] = ClampFinite(machRatio, 0.0, 1.5);
        obs[36] = ClampFinite(gLimitRatio, -1.5, 2.0);
        obs[37] = ClampFinite(thrustToWeight, -0.5, 1.5);
        obs[38] = ClampFinite(stallMargin, -0.5, 3.0);
        obs[39] = ClampFinite(overspeedStress, 0.0, 1.5);
    }

    /// <summary>
    /// Populates the 40-dim observation vector from a live <see cref="AircraftSimulator"/>
    /// and optional <see cref="PilotPerception"/> (falling back to <paramref name="directToTarget"/>
    /// and <paramref name="directTargetVelocityEnu"/> when perception is disabled).
    /// </summary>
    public static void WriteFromSimulator(
        Span<double> obs,
        AircraftSimulator sim,
        PilotPerception? perception,
        double lastThrottle,
        double initialAmmo,
        Vec3 directToTarget,
        Vec3 directTargetVelocityEnu)
    {
        AircraftState state = sim.State;
        FlightTelemetry tm = sim.Telemetry;
        double healthNorm = sim.Health / DeterministicMath.Max(1.0, sim.Definition.StructuralHealth);
        double ammoNorm = initialAmmo > 0.0 ? sim.Weapons.TotalAmmo / initialAmmo : 0.0;
        double minEngineIntegrity = sim.AirframeDamage.EngineIntegrityAt(0);
        int engineCount = System.Math.Clamp(sim.EngineCount, 1, AirframeDamageState.MaxEngines);
        for (int e = 1; e < engineCount; e++)
        {
            double ei = sim.AirframeDamage.EngineIntegrityAt(e);
            if (ei < minEngineIntegrity)
            {
                minEngineIntegrity = ei;
            }
        }
        double engine0 = minEngineIntegrity;
        double leftWing = 0.5 * (sim.AirframeDamage.GetIntegrity(AirframePartId.WingInnerL)
            + sim.AirframeDamage.GetIntegrity(AirframePartId.WingOuterL));
        double rightWing = 0.5 * (sim.AirframeDamage.GetIntegrity(AirframePartId.WingInnerR)
            + sim.AirframeDamage.GetIntegrity(AirframePartId.WingOuterR));
        double wingAsym = 0.5 * (leftWing - rightWing);

        PilotVision vision;
        PerceivedContact contact;
        double memorySeconds;
        if (perception is not null)
        {
            vision = perception.Vision;
            contact = perception.Contact;
            memorySeconds = perception.Profile.MemorySeconds;
        }
        else
        {
            vision = new PilotVision(Acuity: 1.0, FieldOfViewScale: 1.0, Blackout: 0.0, Redout: 0.0);
            contact = new PerceivedContact(
                Known: true,
                Visible: true,
                RelativePosition: directToTarget,
                RelativeVelocity: directTargetVelocityEnu - state.VelocityEnu,
                SecondsSinceSeen: 0.0);
            memorySeconds = 12.0;
        }

        double g0 = sim.GroundHeightAt(state.Position.X, state.Position.Y);
        double g25 = sim.GroundHeightAt(
            state.Position.X + state.VelocityEnu.X * 2.5,
            state.Position.Y + state.VelocityEnu.Y * 2.5);
        double g50 = sim.GroundHeightAt(
            state.Position.X + state.VelocityEnu.X * 5.0,
            state.Position.Y + state.VelocityEnu.Y * 5.0);
        double groundAhead = DeterministicMath.Max(g0, DeterministicMath.Max(g25, g50));
        double aglM = DeterministicMath.Max(0.0, state.Position.Z - g0);
        double projAgl4s = (state.Position.Z + state.VelocityEnu.Z * 4.0) - groundAhead;

        double easMs = tm.DynamicPressurePa > 0.0
            ? DeterministicMath.Sqrt(2.0 * tm.DynamicPressurePa / Isa.SeaLevelDensityKgM3)
            : tm.SpeedMs;
        double vneMs = sim.Definition.VneIasMs > 0.0 ? sim.Definition.VneIasMs : 210.0;
        double vneRatio = easMs / vneMs;
        double critMach = sim.Definition.CriticalMachLimit > 0.0 ? sim.Definition.CriticalMachLimit : 0.80;
        double machRatio = tm.Mach / critMach;
        double limPosG = sim.Definition.LimitLoadPositiveG > 0.0 ? sim.Definition.LimitLoadPositiveG : 7.5;
        double limNegG = sim.Definition.LimitLoadNegativeG < 0.0 ? -sim.Definition.LimitLoadNegativeG : 3.5;
        double gLimitRatio = tm.LoadFactorG >= 0.0 ? tm.LoadFactorG / limPosG : tm.LoadFactorG / limNegG;
        double weightN = DeterministicMath.Max(1.0, state.MassKg * 9.81);
        double thrustToWeight = tm.ThrustN / weightN;
        double wingArea = DeterministicMath.Max(1.0, sim.Definition.WingAreaM2);
        double vStall = DeterministicMath.Sqrt(2.0 * weightN / (Isa.SeaLevelDensityKgM3 * wingArea * 1.35));
        double stallMargin = (easMs - vStall) / DeterministicMath.Max(10.0, vStall);
        double overspeedStress = DeterministicMath.Max(
            sim.AirframeDamage.OverstressFraction * 4.0,
            sim.AirframeDamage.FlutterFatigue);

        Write(
            obs,
            in state,
            in tm,
            lastThrottle,
            healthNorm,
            ammoNorm,
            engine0,
            wingAsym,
            in vision,
            in contact,
            memorySeconds,
            aglM,
            projAgl4s,
            vneRatio,
            machRatio,
            gLimitRatio,
            thrustToWeight,
            stallMargin,
            overspeedStress);
    }

    public static double ClampFinite(double x, double min, double max) =>
        double.IsFinite(x) ? DeterministicMath.Clamp(x, min, max) : 0.0;
}
