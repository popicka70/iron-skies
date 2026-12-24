using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private static void PopulateCombatSyncState(ServerPlayer player, NetPlayerState state)
    {
        state.WeaponsFiring = player.Controls.Fire
            && player.Sim.Health > 0.0
            && player.Sim.Weapons.TotalAmmo > 0;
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

            byte[] data = NetProtocol.EncodeGunnerFire(new NetGunnerFire
            {
                ShooterId = player.Id,
                MountIndex = (byte)m,
                MuzzlePosition = muzzle,
                Direction = direction,
                CaliberMm = caliberMm,
                TracerColor = tracerColor,
            });
            foreach (long peerId in _players.Keys)
            {
                _multiplayer.SendBytes(
                    data, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
            }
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
