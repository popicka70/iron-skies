using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private const double GunnerFireTracerRelevanceMeters = 12_000.0;
    private const double GunnerFireTracerRelevanceSq = GunnerFireTracerRelevanceMeters * GunnerFireTracerRelevanceMeters;
    private const double GunnerFireMuzzleRelevanceMeters = 3_500.0;
    private const double GunnerFireMuzzleRelevanceSq = GunnerFireMuzzleRelevanceMeters * GunnerFireMuzzleRelevanceMeters;

    private static readonly Dictionary<string, GunMountDefinition[]?> s_gunnerMountCache = new(StringComparer.Ordinal);
    private readonly byte[] _gunnerFireLegacyScratch = new byte[NetProtocol.GunnerFireLegacyByteLength];
    private readonly byte[] _gunnerFireExtendedScratch = new byte[NetProtocol.GunnerFireExtendedByteLength];

    private static GunMountDefinition[]? GetCachedGunnerMounts(AircraftDefinition definition)
    {
        if (s_gunnerMountCache.TryGetValue(definition.Id, out GunMountDefinition[]? cached))
        {
            return cached;
        }

        string path = $"res://assets/aircraft/{definition.Id}/gunners.json";
        if (!FileAccess.FileExists(path))
        {
            s_gunnerMountCache[definition.Id] = null;
            return null;
        }

        try
        {
            GunMountDefinition[] mounts = GunnerLoader.Parse(FileAccess.GetFileAsString(path));
            GunMountDefinition[]? result = mounts.Length == 0 ? null : mounts;
            s_gunnerMountCache[definition.Id] = result;
            return result;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load {definition.Id} gunners: {error.Message}");
            return null;
        }
    }

    private static void PopulateCombatSyncState(ServerPlayer player, NetPlayerState state)
    {
        state.WeaponsFiring = player.Controls.Fire
            && player.Sim.Health > 0.0
            && player.Sim.Weapons.TotalAmmo > 0;
    }

    /// <summary>
    /// Broadcasts one cosmetic defensive-gun fire event (<see cref="NetProtocol.TypeGunnerFire"/>)
    /// to nearby peers only, using Channel 1 unreliable delivery and reused scratch buffers (0 B
    /// heap allocation per shot, zero Channel-0 head-of-line blocking under bomber swarms).
    /// Authoritative damage remains server-side and is delivered reliably via airframe damage and snapshots.
    /// </summary>
    private void BroadcastGunnerFire(in NetGunnerFire fire, Vec3 shooterPosition, byte humanShooterId)
    {
        if (_players.Count == 0)
        {
            return;
        }

        double maxDistSq = fire.TracerColor != TracerColorKind.None
            ? GunnerFireTracerRelevanceSq
            : GunnerFireMuzzleRelevanceSq;

        bool hasBallistics = fire.CaliberMm > 0.0f || fire.TracerColor != TracerColorKind.None;
        byte[]? encoded = null;

        foreach ((long peerId, ServerPlayer recipient) in _players)
        {
            if (recipient.Id != humanShooterId)
            {
                Vec3 delta = Position(recipient) - shooterPosition;
                if (delta.LengthSquared > maxDistSq)
                {
                    continue;
                }
            }

            if (encoded is null)
            {
                encoded = hasBallistics ? _gunnerFireExtendedScratch : _gunnerFireLegacyScratch;
                NetProtocol.EncodeGunnerFireInto(in fire, encoded);
            }

            _multiplayer.SendBytes(encoded, (int)peerId, MultiplayerPeer.TransferModeEnum.Unreliable, 1);
            _bytesThisSecond += encoded.Length;
        }
    }

    /// <summary>
    /// Broadcasts one defensive-gun fire event per mount whose ammunition dropped this step
    /// (Spec 0093 Step 4): computes the actual barrel-tip muzzle in ENU or WGS84 ECEF
    /// (<c>--globe</c>) and attaches real cartridge caliber and tracer color from the mount's belt.
    /// </summary>
    private void SendGunnerFireWithBallistics(ServerPlayer player, GunnerSystem gunner)
    {
        if (player.LastAmmo.Length != gunner.MountCount)
        {
            player.LastAmmo = new int[gunner.MountCount];
            for (int m = 0; m < gunner.MountCount; m++)
            {
                player.LastAmmo[m] = gunner.MountAmmo(m);
            }

            return;
        }

        Vec3 basePos = player.Globe?.PositionEcef ?? player.Sim.State.Position;
        Quat baseOri = player.Globe?.OrientationEcef ?? player.Sim.State.Orientation;

        for (int m = 0; m < gunner.MountCount; m++)
        {
            int ammo = gunner.MountAmmo(m);
            if (ammo >= player.LastAmmo[m])
            {
                continue;
            }

            player.PendingPriorityEvent = true;

            int firedCount = gunner.MountFiredCount(m);
            int barrelCount = System.Math.Max(1, gunner.MountGunCount(m));
            int barrelIdx = firedCount > 0 ? ((firedCount - 1) % barrelCount) : 0;
            Vec3 muzzleBody = gunner.MountBarrelMuzzleBody(m, barrelIdx);
            Vec3 muzzle = basePos + baseOri.Rotate(muzzleBody);
            Vec3 direction = baseOri.Rotate(gunner.MountAimDirBody(m)).NormalizedOrZero();

            GunMountDefinition mountDef = gunner.MountDefinition(m);
            float caliberMm = MuzzleFlashVisualModel.InferCaliberMm(mountDef.Gun);
            TracerColorKind tracerColor = ResolveMountFiredTracerColor(mountDef.Gun, firedCount);

            var fire = new NetGunnerFire
            {
                ShooterId = player.Id,
                MountIndex = (byte)m,
                MuzzlePosition = muzzle,
                Direction = direction,
                CaliberMm = caliberMm,
                TracerColor = tracerColor,
            };
            BroadcastGunnerFire(in fire, basePos, humanShooterId: player.Id);
        }

        for (int m = 0; m < gunner.MountCount; m++)
        {
            player.LastAmmo[m] = gunner.MountAmmo(m);
        }
    }

    private static TracerColorKind ResolveMountFiredTracerColor(WeaponDefinition gun, int firedCount)
    {
        if (!string.IsNullOrWhiteSpace(gun.BeltId)
            && AmmoCatalog.Catalogue is { } catalogue
            && catalogue.TryGetBelt(gun.BeltId, out BeltDefinition belt)
            && belt.Rounds.Length > 0)
        {
            int idx = firedCount > 0 ? ((firedCount - 1) % belt.Rounds.Length) : 0;
            return belt.Rounds[idx].TracerColor;
        }

        return (firedCount % 5) == 0 ? TracerColorKind.RedHeadlight : TracerColorKind.None;
    }
}
