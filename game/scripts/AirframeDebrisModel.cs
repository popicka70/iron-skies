using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Client-only pooled rigid-body airframe debris model (ADR-0020, ADR-0021).
/// Strictly visual: fixed 96-piece ring pool with zero heap allocations after construction.
/// </summary>
public sealed class AirframeDebrisModel
{
    public const int MaxPieces = 96;
    /// <summary>
    /// Leak guard only: chunks normally live until they reach the ground. Terminal speed is about
    /// 47 m/s, so this covers a fall from roughly 11 km.
    /// </summary>
    public const double MaxLifetimeS = 240.0;

    public struct Piece
    {
        public bool Active;
        public AirframePartId PartId;
        public Vec3 Position;
        public Vec3 Velocity;
        public Quat Orientation;
        public Vec3 AngularVelBody;
        public Vec3 HalfExtents;
        public float AgeSeconds;
    }

    private readonly Piece[] _pieces = new Piece[MaxPieces];
    private int _cursor;
    private int _activeCount;

    public int ActiveCount => _activeCount;
    public ReadOnlySpan<Piece> Pieces => _pieces;

    public void Reset()
    {
        for (int i = 0; i < MaxPieces; i++)
        {
            _pieces[i].Active = false;
        }
        _cursor = 0;
        _activeCount = 0;
    }

    public void SpawnForDetachedMask(
        uint previousMask,
        uint newMask,
        Vec3 aircraftPosition,
        Quat aircraftOrientation,
        Vec3 aircraftVelocity,
        uint seed = 1u)
    {
        uint added = newMask & ~previousMask;
        if (added == 0u)
        {
            return;
        }

        uint rngState = seed ^ newMask;
        for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
        {
            if ((added & (1u << i)) == 0u)
            {
                continue;
            }

            var part = (AirframePartId)i;
            // Spawn primary aerodynamic / tail / control / gear chunks; skip internal tanks & pilot.
            if (part is AirframePartId.FuelTankMain or AirframePartId.FuelTankWingL
                or AirframePartId.FuelTankWingR or AirframePartId.Cockpit)
            {
                continue;
            }

            rngState = rngState * 1664525u + 1013904223u;
            double jx = ((rngState & 0xFF) / 255.0 - 0.5) * 4.0;
            double jy = (((rngState >> 8) & 0xFF) / 255.0 - 0.5) * 8.0;
            double jz = (((rngState >> 16) & 0xFF) / 255.0 - 0.5) * 6.0;

            (Vec3 offsetBody, Vec3 extents, double sideBias) = ApproxPartGeometry(part);
            Vec3 worldPos = aircraftPosition + aircraftOrientation.Rotate(offsetBody);
            Vec3 ejectLocal = new(-3.5 + jx, sideBias * 6.0 + jy, -2.5 + jz);
            Vec3 worldVel = aircraftVelocity * 0.85 + aircraftOrientation.Rotate(ejectLocal);

            _pieces[_cursor] = new Piece
            {
                Active = true,
                PartId = part,
                Position = worldPos,
                Velocity = worldVel,
                Orientation = aircraftOrientation,
                AngularVelBody = new Vec3(2.4 + sideBias * 1.5, -1.9 + jx * 0.4, 2.1 + jy * 0.3),
                HalfExtents = extents,
                AgeSeconds = 0.0f,
            };
            _cursor = (_cursor + 1) % MaxPieces;
        }

        RecountActive();
    }

    public void Step(double dt, Func<Vec3, double>? groundHeightAt = null)
    {
        if (dt <= 0.0)
        {
            return;
        }

        int alive = 0;
        for (int i = 0; i < MaxPieces; i++)
        {
            ref Piece p = ref _pieces[i];
            if (!p.Active)
            {
                continue;
            }

            p.AgeSeconds += (float)dt;
            if (p.AgeSeconds >= MaxLifetimeS)
            {
                p.Active = false;
                continue;
            }

            // Flat-plate aerodynamic drag decelerates detached chunks rapidly in ENU air.
            double speed = p.Velocity.Length;
            if (speed > 0.5)
            {
                double dragDecel = 0.0045 * speed * speed;
                double drop = System.Math.Min(speed, dragDecel * dt);
                p.Velocity *= (speed - drop) / speed;
            }

            // Flat-screen Iron Skies ENU terrain uses +Z up, so gravity acts along -Z.
            p.Velocity = new Vec3(p.Velocity.X, p.Velocity.Y, p.Velocity.Z - 9.80665 * dt);
            p.Position += p.Velocity * dt;
            p.Orientation = Quat.Integrate(p.Orientation, p.AngularVelBody, dt);

            if (groundHeightAt is not null)
            {
                double groundZ = groundHeightAt(p.Position);
                if (p.Position.Z <= groundZ)
                {
                    p.Active = false;
                    continue;
                }
            }

            alive++;
        }

        _activeCount = alive;
    }

    private void RecountActive()
    {
        int count = 0;
        for (int i = 0; i < MaxPieces; i++)
        {
            if (_pieces[i].Active)
            {
                count++;
            }
        }
        _activeCount = count;
    }

    private static (Vec3 offset, Vec3 halfExtents, double sideBias) ApproxPartGeometry(AirframePartId part) => part switch
    {
        AirframePartId.FuselageRear => (new Vec3(-3.1, 0.0, 0.10), new Vec3(1.55, 0.36, 0.42), 0.0),
        AirframePartId.WingInnerL => (new Vec3(0.0, -1.75, 0.0), new Vec3(0.95, 1.35, 0.065), -1.0),
        AirframePartId.WingInnerR => (new Vec3(0.0, 1.75, 0.0), new Vec3(0.95, 1.35, 0.065), 1.0),
        AirframePartId.WingOuterL => (new Vec3(-0.1, -4.15, -0.05), new Vec3(0.68, 1.55, 0.05), -1.2),
        AirframePartId.WingOuterR => (new Vec3(-0.1, 4.15, -0.05), new Vec3(0.68, 1.55, 0.05), 1.2),
        AirframePartId.AileronL => (new Vec3(-0.75, -4.0, -0.05), new Vec3(0.22, 1.15, 0.03), -0.9),
        AirframePartId.AileronR => (new Vec3(-0.75, 4.0, -0.05), new Vec3(0.22, 1.15, 0.03), 0.9),
        AirframePartId.FlapL => (new Vec3(-0.75, -1.9, 0.05), new Vec3(0.26, 1.05, 0.032), -0.6),
        AirframePartId.FlapR => (new Vec3(-0.75, 1.9, 0.05), new Vec3(0.26, 1.05, 0.032), 0.6),
        AirframePartId.TailplaneL => (new Vec3(-4.2, -0.9, 0.2), new Vec3(0.48, 0.85, 0.038), -0.7),
        AirframePartId.TailplaneR => (new Vec3(-4.2, 0.9, 0.2), new Vec3(0.48, 0.85, 0.038), 0.7),
        AirframePartId.ElevatorL => (new Vec3(-4.65, -0.9, 0.2), new Vec3(0.20, 0.78, 0.03), -0.7),
        AirframePartId.ElevatorR => (new Vec3(-4.65, 0.9, 0.2), new Vec3(0.20, 0.78, 0.03), 0.7),
        AirframePartId.Fin => (new Vec3(-4.2, 0.0, 0.7), new Vec3(0.58, 0.038, 0.65), 0.2),
        AirframePartId.Rudder => (new Vec3(-4.65, 0.0, 0.7), new Vec3(0.28, 0.032, 0.58), -0.2),
        AirframePartId.GearMainL => (new Vec3(0.3, -1.1, -0.7), new Vec3(0.18, 0.16, 0.52), -0.5),
        AirframePartId.GearMainR => (new Vec3(0.3, 1.1, -0.7), new Vec3(0.18, 0.16, 0.52), 0.5),
        AirframePartId.GearTailOrNose => (new Vec3(-4.1, 0.0, -0.2), new Vec3(0.14, 0.10, 0.28), 0.0),
        AirframePartId.Propeller0 => (new Vec3(2.9, 0.0, 0.0), new Vec3(0.09, 1.15, 0.12), -0.4),
        AirframePartId.Propeller1 => (new Vec3(1.6, -2.5, 0.0), new Vec3(0.09, 1.15, 0.12), -0.8),
        AirframePartId.Propeller2 => (new Vec3(1.6, 2.5, 0.0), new Vec3(0.09, 1.15, 0.12), 0.8),
        AirframePartId.Propeller3 => (new Vec3(1.2, 4.8, 0.0), new Vec3(0.09, 1.15, 0.12), 1.0),
        _ => (Vec3.Zero, new Vec3(0.45, 0.35, 0.05), 0.0),
    };
}
