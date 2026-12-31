using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game;

/// <summary>
/// ADR-0066 Pillar 2 client-side sequence-acknowledged prediction buffer, bounded input replay,
/// legacy latency-compensated fallback, and render-space error smoothing (zero 30 Hz cockpit judder).
/// </summary>
public sealed partial class MultiplayerMain
{
    private readonly ClientPredictionBuffer _predictionBuffer = new();
    private readonly PredictedFrameEntry[] _replayScratch = new PredictedFrameEntry[ClientPredictionBuffer.Capacity];
    private readonly AirframeAndPropulsionSnapshot _reconcileDamageSnapshot = new();
    private RenderPoseErrorSmoother _gridErrorSmoother;
    private RenderPoseErrorSmoother _ecefErrorSmoother;
    private int _subStepsSinceLastInputSend;
    private double _estimatedRttSeconds = 0.04;
    private bool _hasEstimatedRtt;
    private bool _hudDirty;
    private long _reconcileDeadbandCount;
    private long _reconcileReplayCount;
    private long _reconcileSnapCount;
    private uint _lastProcessedAckSequence;

    private void ResetLocalPredictionState()
    {
        _predictionBuffer.Clear();
        _gridErrorSmoother.Reset();
        _ecefErrorSmoother.Reset();
        _hasLocalRenderTransform = false;
        _subStepsSinceLastInputSend = 0;
        _lastProcessedAckSequence = 0;
        _hudDirty = true;
    }

    private void DecayLocalRenderErrorSmoothers(double dt)
    {
        _gridErrorSmoother.Decay(dt, LocalReconciliationPolicy.SmoothingTauSeconds);
        _ecefErrorSmoother.Decay(dt, LocalReconciliationPolicy.SmoothingTauSeconds);
    }

    private void RecordPredictedInputFrame(uint sequence, Controls controls, double sentClockSeconds)
    {
        if (_localSim is null || sequence == 0)
        {
            return;
        }

        int subSteps = _subStepsSinceLastInputSend > 0 ? _subStepsSinceLastInputSend : 8;
        _subStepsSinceLastInputSend = 0;

        Vec3 pos = _localGlobe is { } g ? g.PositionEcef : _localSim.State.Position;
        Vec3 vel = _localGlobe is { } gv ? gv.VelocityEcef : _localSim.State.VelocityEnu;
        Quat ori = _localGlobe is { } go ? go.OrientationEcef : _localSim.State.Orientation;
        _predictionBuffer.Record(new PredictedFrameEntry
        {
            Sequence = sequence,
            Controls = controls,
            SimTick = _tick,
            SubSteps = subSteps,
            Position = pos,
            Velocity = vel,
            Orientation = ori,
            AngularVelocity = _localSim.State.AngularVelocityBody,
            SentTimeSeconds = sentClockSeconds,
        });
    }

    private void ReconcileLocalWithPrediction(NetSnapshot snapshot, NetPlayerState server)
    {
        if (_localSim is null)
        {
            return;
        }

        if (_localServerHealth <= 0.0 && server.Health > 0.0)
        {
            RespawnLocal(server);
            _localServerHealth = server.Health;
            SyncLocalHealthAndDamageFromServer(server);
            return;
        }

        bool healthChanged = Math.Abs(server.Health - _localServerHealth) > 0.5;
        _localServerHealth = server.Health;

        Vec3 authPos = snapshot.HasHighPrecisionSelfPose ? snapshot.SelfExactPosition : server.Position;
        Vec3 authVel = server.Velocity;
        Quat authOri = server.Orientation;
        Vec3 authAngVel = snapshot.HasHighPrecisionSelfPose ? snapshot.SelfExactAngularVelocity : server.AngularVelocity;

        uint ackSeq = snapshot.AckInputSequence;
        PreInputReconciliationAction preInputAction = LocalReconciliationPolicy.ClassifyPreInputSnapshot(
            ackSeq, snapshot.HasHighPrecisionSelfPose, _lastProcessedAckSequence, _predictionBuffer.Count);
        if (preInputAction == PreInputReconciliationAction.AdoptAuthoritativePose)
        {
            // Server has not yet received our first control frame (e.g. client finished spawn warmup
            // after Welcome). Adopt the authoritative pose and RPM cleanly instead of blending with
            // LegacySmooth and triggering a large HardSnap once seq=1 is acknowledged.
            SetLocalPhysicsPose(authPos, authVel, authOri, authAngVel);
            _localSim.SyncNetworkEngineRpm(server.Rpm, server.EngineRpm);
            _gridErrorSmoother.Reset();
            _ecefErrorSmoother.Reset();
            ResetRenderPoseTrackToCurrent();
            _reconcileDeadbandCount++;
        }
        else if (preInputAction == PreInputReconciliationAction.WaitForFirstAck
            || (ackSeq > 0 && ackSeq <= _lastProcessedAckSequence))
        {
            // Server has not yet processed our first buffered input (modern server) or re-acknowledged
            // an already-reconciled input sequence (e.g. a server tick ran before the next 30 Hz input
            // packet arrived, or an older snapshot arrived out of order). Never drop into the legacy
            // latency-blending path (which corrupts local physics); only intervene if true divergence
            // breaches the hard-snap safety threshold.
            double oneWayLat = _hasEstimatedRtt
                ? Math.Clamp(_estimatedRttSeconds * 0.5, 0.0, LocalReconciliationPolicy.MaxOneWayLatencySeconds)
                : LocalReconciliationPolicy.LegacyOneWayLatencyFallbackSeconds;
            Vec3 projectedPos = LocalReconciliationPolicy.ForwardProjectLegacyPose(authPos, authVel, oneWayLat);
            Vec3 curPos = _localGlobe is { } g ? g.PositionEcef : _localSim.State.Position;
            Quat curOri = _localGlobe is { } go ? go.OrientationEcef : _localSim.State.Orientation;
            ReconciliationAction safety = LocalReconciliationPolicy.Evaluate(
                curPos, curOri, projectedPos, authOri, hasAcknowledgedHistory: false, out _, out _);
            if (safety == ReconciliationAction.HardSnap)
            {
                _reconcileSnapCount++;
                ApplyHardSnapToAuthoritativePose(authPos, authVel, authOri, authAngVel);
            }
            else
            {
                _reconcileDeadbandCount++;
            }
        }
        else if (ackSeq > 0 && _predictionBuffer.TryGet(ackSeq, out PredictedFrameEntry predicted))
        {
            _lastProcessedAckSequence = ackSeq;
            double now = RemotePoseClockSeconds();
            double rttSample = Math.Clamp(now - predicted.SentTimeSeconds, 0.0, 1.0);
            _estimatedRttSeconds = _hasEstimatedRtt
                ? (_estimatedRttSeconds * 0.85 + rttSample * 0.15)
                : rttSample;
            _hasEstimatedRtt = true;

            ReconciliationAction action = LocalReconciliationPolicy.Evaluate(
                predicted.Position,
                predicted.Orientation,
                authPos,
                authOri,
                hasAcknowledgedHistory: true,
                out _,
                out _);

            switch (action)
            {
                case ReconciliationAction.DeadbandIgnore:
                    _reconcileDeadbandCount++;
                    _predictionBuffer.AcknowledgeUpTo(ackSeq);
                    break;

                case ReconciliationAction.ReplayAndSmooth:
                    _reconcileReplayCount++;
                    ApplyPredictedReplayWithSmoothing(ackSeq, authPos, authVel, authOri, authAngVel);
                    _predictionBuffer.AcknowledgeUpTo(ackSeq);
                    break;

                case ReconciliationAction.HardSnap:
                    _reconcileSnapCount++;
                    ApplyHardSnapToAuthoritativePose(authPos, authVel, authOri, authAngVel);
                    break;
            }
        }
        else
        {
            if (ackSeq > _lastProcessedAckSequence)
            {
                _lastProcessedAckSequence = ackSeq;
            }

            // Legacy server (AckInputSequence == 0) or sequence aged out of the 128-entry buffer:
            // forward-project by estimated one-way latency and smooth in render space.
            double oneWayLat = _hasEstimatedRtt
                ? Math.Clamp(_estimatedRttSeconds * 0.5, 0.0, LocalReconciliationPolicy.MaxOneWayLatencySeconds)
                : LocalReconciliationPolicy.LegacyOneWayLatencyFallbackSeconds;
            Vec3 projectedPos = LocalReconciliationPolicy.ForwardProjectLegacyPose(authPos, authVel, oneWayLat);
            Vec3 curPos = _localGlobe is { } g ? g.PositionEcef : _localSim.State.Position;
            Quat curOri = _localGlobe is { } go ? go.OrientationEcef : _localSim.State.Orientation;

            ReconciliationAction action = LocalReconciliationPolicy.Evaluate(
                curPos,
                curOri,
                projectedPos,
                authOri,
                hasAcknowledgedHistory: false,
                out _,
                out _);

            switch (action)
            {
                case ReconciliationAction.DeadbandIgnore:
                    _reconcileDeadbandCount++;
                    break;

                case ReconciliationAction.LegacySmooth:
                    _reconcileReplayCount++;
                    ApplyLegacyBlendWithRenderSmoothing(projectedPos, authVel, authOri, authAngVel);
                    break;

                case ReconciliationAction.HardSnap:
                    _reconcileSnapCount++;
                    ApplyHardSnapToAuthoritativePose(authPos, authVel, authOri, authAngVel);
                    break;
            }

            if (ackSeq > 0)
            {
                _predictionBuffer.AcknowledgeUpTo(ackSeq);
            }
        }

        SyncLocalHealthAndDamageFromServer(server);
        if (healthChanged)
        {
            _hudDirty = true;
        }
    }

    private void ApplyPredictedReplayWithSmoothing(
        uint ackSequence,
        Vec3 authPos,
        Vec3 authVel,
        Quat authOri,
        Vec3 authAngVel)
    {
        double alpha = CurrentRenderPoseAlpha();
        CaptureCurrentVisualPose(alpha, out Vec3 oldVisPos, out Quat oldVisOri);

        SetLocalPhysicsPose(authPos, authVel, authOri, authAngVel);

        int unackedCount = _predictionBuffer.CopyUnacknowledged(ackSequence, _replayScratch);
        int totalSteps = 0;
        const int maxSteps = LocalReconciliationPolicy.MaxReplaySubStepsPerSnapshot;

        // Spec 0160 §1: Snapshot cumulative damage, engine thermal/wear, and fuel state before
        // replaying unacknowledged ticks so reconciliation never double-steps leaks, fire, or wear (0 B alloc).
        _reconcileDamageSnapshot.Capture(_localSim!);
        try
        {
            for (int i = 0; i < unackedCount && totalSteps < maxSteps; i++)
            {
                ref readonly PredictedFrameEntry frame = ref _replayScratch[i];
                int steps = Math.Clamp(frame.SubSteps, 1, 16);
                Controls frameControls = frame.Controls;
                Controls replayControls = LocalReconciliationPolicy.StripCombatSideEffects(in frameControls);
                ApplyLocalWeatherSimOnly();
                for (int s = 0; s < steps && totalSteps < maxSteps; s++)
                {
                    StepLocal(replayControls);
                    totalSteps++;
                }

                Vec3 curPos = _localGlobe is { } g ? g.PositionEcef : _localSim!.State.Position;
                Vec3 curVel = _localGlobe is { } gv ? gv.VelocityEcef : _localSim!.State.VelocityEnu;
                Quat curOri = _localGlobe is { } go ? go.OrientationEcef : _localSim!.State.Orientation;
                _predictionBuffer.TryUpdatePose(
                    frame.Sequence, curPos, curVel, curOri, _localSim!.State.AngularVelocityBody);
            }

            int tailSteps = Math.Min(_subStepsSinceLastInputSend, maxSteps - totalSteps);
            if (tailSteps > 0)
            {
                Controls tailControls = LocalReconciliationPolicy.StripCombatSideEffects(in _lastAppliedControls);
                ApplyLocalWeatherSimOnly();
                for (int s = 0; s < tailSteps; s++)
                {
                    StepLocal(tailControls);
                }
            }
        }
        finally
        {
            _reconcileDamageSnapshot.Restore(_localSim!);
        }

        RebaseRenderPoseTrackContinuously();
        CaptureReconciliationCorrection(alpha, oldVisPos, oldVisOri);
    }

    private void ApplyLegacyBlendWithRenderSmoothing(
        Vec3 targetPos, Vec3 targetVel, Quat targetOri, Vec3 targetAngVel)
    {
        double alpha = CurrentRenderPoseAlpha();
        CaptureCurrentVisualPose(alpha, out Vec3 oldVisPos, out Quat oldVisOri);

        const double blend = 0.25;
        AircraftState state = _localSim!.State;
        if (_localGlobe is { } globe)
        {
            globe.SetNetworkPose(
                state,
                Lerp(globe.PositionEcef, targetPos, blend),
                Lerp(globe.VelocityEcef, targetVel, blend),
                Quat.Nlerp(globe.OrientationEcef, targetOri, blend));
            state.AngularVelocityBody = Lerp(state.AngularVelocityBody, targetAngVel, blend);
        }
        else
        {
            state.Position = Lerp(state.Position, targetPos, blend);
            state.VelocityEnu = Lerp(state.VelocityEnu, targetVel, blend);
            state.Orientation = Quat.Nlerp(state.Orientation, targetOri, blend);
            state.AngularVelocityBody = Lerp(state.AngularVelocityBody, targetAngVel, blend);
        }

        RebaseRenderPoseTrackContinuously();
        CaptureReconciliationCorrection(alpha, oldVisPos, oldVisOri);
    }

    private void ApplyHardSnapToAuthoritativePose(
        Vec3 authPos, Vec3 authVel, Quat authOri, Vec3 authAngVel)
    {
        SetLocalPhysicsPose(authPos, authVel, authOri, authAngVel);
        _predictionBuffer.Clear();
        _gridErrorSmoother.Reset();
        _ecefErrorSmoother.Reset();
        _subStepsSinceLastInputSend = 0;
        ResetRenderPoseTrackToCurrent();
    }

    private void SetLocalPhysicsPose(Vec3 pos, Vec3 vel, Quat ori, Vec3 angVel)
    {
        AircraftState state = _localSim!.State;
        if (_localGlobe is { } globe)
        {
            globe.SetNetworkPose(state, pos, vel, ori);
            state.AngularVelocityBody = angVel;
        }
        else
        {
            state.Position = pos;
            state.VelocityEnu = vel;
            state.Orientation = ori;
            state.AngularVelocityBody = angVel;
        }

        // Clear filtered d(alpha)/dt history explicitly because GlobeFlight.Step calls ReframePose
        // before AircraftSimulator.Step, which would otherwise mask the non-physical pose jump and
        // inject a spurious CmAlphaDot pitch-damping impulse on the first replayed substep.
        _localSim.ResetAlphaDotState();
    }

    private void CaptureCurrentVisualPose(double alpha, out Vec3 visPos, out Quat visOri)
    {
        if (_localGlobe is not null)
        {
            RenderPose baseEcef = EvaluateLocalEcefBasePose(alpha);
            _ecefErrorSmoother.Apply(baseEcef.Position, baseEcef.Orientation, out visPos, out visOri);
        }
        else
        {
            RenderPose baseGrid = EvaluateLocalGridBasePose(alpha);
            _gridErrorSmoother.Apply(baseGrid.Position, baseGrid.Orientation, out visPos, out visOri);
        }
    }

    private void CaptureReconciliationCorrection(double alpha, Vec3 oldVisPos, Quat oldVisOri)
    {
        if (_localGlobe is not null)
        {
            RenderPose newBaseEcef = EvaluateLocalEcefBasePose(alpha);
            _ecefErrorSmoother.CaptureCorrection(
                oldVisPos, oldVisOri, newBaseEcef.Position, newBaseEcef.Orientation);
            _gridErrorSmoother.Reset();
        }
        else
        {
            RenderPose newBaseGrid = EvaluateLocalGridBasePose(alpha);
            _gridErrorSmoother.CaptureCorrection(
                oldVisPos, oldVisOri, newBaseGrid.Position, newBaseGrid.Orientation);
            _ecefErrorSmoother.Reset();
        }
    }

    private void SyncLocalHealthAndDamageFromServer(NetPlayerState server)
    {
        if (_localSim is null)
        {
            return;
        }

        if (_localGlobe is not null)
        {
            _serverDamage |= server.Health < _definition.StructuralHealth - 1.0;
        }

        _localSim.Health = server.Health;
        if (_localSim.AirframeDamage.IsIntact)
        {
            _localSim.Damage.SetComponents(
                server.EngineDamage / 255.0,
                server.ControlDamage / 255.0,
                server.FuelDamage / 255.0);
            _localSim.Damage.SetFire(server.Fire / 255.0);
            if (_globe && server.EngineDamagePerEngine.Length == _netEngineDamage.Length)
            {
                for (int i = 0; i < _netEngineDamage.Length; i++)
                {
                    _netEngineDamage[i] = server.EngineDamagePerEngine[i] / 255.0;
                }
                _localSim.Damage.SetEngineComponents(_netEngineDamage);
            }
        }
    }
}
