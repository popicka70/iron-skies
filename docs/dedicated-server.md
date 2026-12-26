# Dedicated server

## Build

```bash
./tools/export_builds.sh
```

Outputs:

```
build/linux/iron-skies.sh                  client wrapper (sets DOTNET_GCgen0size=0x400000)
build/linux/iron-skies.x86_64              client (launcher)
build/windows/iron-skies.cmd               client wrapper (sets DOTNET_GCgen0size=0x400000)
build/windows/iron-skies.exe               client (launcher)
build/server/iron-skies-server.sh          server wrapper (sets DOTNET_GCgen0size=0x400000)
build/server/iron-skies-server.x86_64      dedicated server
```

The server package needs the **.NET 10 runtime** installed; the Docker image below
includes it.

## Run the exported server

```bash
cd build/server
./iron-skies-server.sh --headless -- --server --port 7777 \
  --name "Normandy 1944" --password secret
```

User arguments go after `--` (`OS.GetCmdlineUserArgs`); the launcher dispatches to the
multiplayer server scene and never shows the menu. The server listens on **UDP 7777**.

The server answers LAN discovery queries on **UDP 7778**, so the launcher's server
browser lists it automatically. Pass `--discovery-port 0` to disable discovery.

Clients connect with the launcher's *Join Server* screen or:

```bash
godot --path game scenes/Multiplayer.tscn -- --connect <server-ip> --port 7777
```

## Deploy on a VPS

`deploy/server/` sets up one server on an Ubuntu 24.04 or 26.04 x86-64 VPS. In the Ubuntu
installer turn **LVM off** (it leaves half of the disk unused), install the OpenSSH server
and do not select the Docker snap. From a checkout on your computer (`<user>` may be `root`):

```bash
ssh-copy-id <user>@<ip>
ssh -t <user>@<ip> 'sudo install -d -o "$USER" /opt/iron-skies'
tar -cz --exclude=.env Dockerfile .dockerignore deploy/server \
  | ssh <user>@<ip> 'tar -xz -C /opt/iron-skies'
ssh -t <user>@<ip> sudo /opt/iron-skies/deploy/server/setup.sh --harden-ssh
```

`setup.sh` installs Docker, a firewall that admits only SSH and the game port, and
automatic security updates. It downloads the latest server release (SHA-256 checked) and
the world packs (18 GB, resumed after an interruption), then builds the image and starts
the server. `--harden-ssh` turns password login off; it is refused when your user has no key.

The settings are in `/opt/iron-skies/deploy/server/.env` (mode 600), with a random join
password after the first run. In `/opt/iron-skies/deploy/server`:

```bash
sudo grep PASSWORD .env                  # the join password
sudo nano .env; sudo docker compose up -d   # change a setting
sudo docker compose logs -f
sudo ./setup.sh --version 1.4.0          # update; clients need the same version
sudo docker compose down                 # stop
```

**Joining:** enter the address and password on the launcher's *Join Server* screen. The
launcher asks the server whether it runs the flat map or `--globe`; for a globe server the
player needs the world packs. Server and players need the same game version. Release 1.3.1
and older cannot join a globe server from the launcher; start those with:

```bash
./iron-skies.sh -- --connect <ip> --port 7777 --globe --password <password>
```

(`iron-skies.cmd` on Windows.) Game traffic, except the password check, is not encrypted.

### Size of the host

Measured 2026-12-26 for the server alone, on a Ryzen 7 5800X3D core; the container ran in
an Ubuntu 26.04 VM with 2 vCPU and 4 GB:

| Mode | Players | CPU (one core = 100%) | RAM | Outbound |
| --- | --- | --- | --- | --- |
| flat | 16 | 8% (20% while joining) | 233 MB | 190 KB/s |
| flat | 64 | 52% (82% while joining) | 276 MB | 1.5 MB/s |
| `--globe`, container with all packs | 0 | under 1% | 1.4 GB | – |
| `--globe`, container with all packs | 16 | 12% (joining costs up to a full core) | 1.5 GB | 100–145 KB/s |

A small VPS (2 shared vCPU at 2 GHz, 3.4 GB usable RAM) ran 16 `--globe` players over the
Internet for three minutes at 16-18% of one core, 1.5 GB RAM and 5-6 ms per tick.

Take 2 vCPU, 4 GB RAM and 40 GB disk for 16 players on `--globe`. The simulation runs on
one thread, so a fast core counts more than many. Each player can hold up to 46 MB of
height pages when players are far apart: about 2.2 GB for 16 players, 4.4 GB for 64 (raise
`IRON_SKIES_MEMORY` then; the default limit is 3 GB). Do not
set a CPU limit, because throttling shows as lag. Heavy combat, long sessions and 64
players on `--globe` are not measured yet.

### Container by hand

```bash
docker build -t iron-skies-server .     # needs build/server/ from an export or a release
docker run -d --init --network host -v /path/to/packs:/packs:ro iron-skies-server
```

The image runs as an unprivileged user and does not contain the world packs. It reads
`IRON_SKIES_MODE` (`globe` or `flat`), `_PORT`, `_NAME`, `_PASSWORD` and `_WEATHER`; other
server flags go after the image name. Use the host network: Docker's published ports
bypass `ufw`. LAN discovery is off in the container.

## Host & Play

The launcher's **Host & Play** starts `iron-skies-server.x86_64 --headless -- --server
--hosted --port <port>` as a subprocess and connects to it. The `--hosted` flag makes the
server exit after 8 seconds without players. The manager kills the process when the game
quits.

## Configuration

- Port: `--port <n>` (default 7777).
- Name: `--name <text>` (shown in the LAN browser).
- Password: `--password <text>` (challenge/response; the browser marks it `[PW]`).
- Discovery: `--discovery-port <n>` (default 7778, `0` disables).
- Player cap: 64.
- Spawns: four named positions plus a circle for additional players.
- Sessions, bans, whitelist, admin console and the Internet registry: see
  [multiplayer.md](multiplayer.md). There is no flag for a lower player cap.
