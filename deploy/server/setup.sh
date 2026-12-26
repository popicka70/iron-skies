#!/usr/bin/env bash
# Set up or update the Iron Skies dedicated server on an Ubuntu 24.04/26.04 VPS.
#
# From a checkout on your computer (copies a few small files, no secrets):
#   ssh -t <user>@<ip> 'sudo install -d -o "$USER" /opt/iron-skies'
#   tar -cz --exclude=.env Dockerfile .dockerignore deploy/server | ssh <user>@<ip> 'tar -xz -C /opt/iron-skies'
#   ssh -t <user>@<ip> sudo /opt/iron-skies/deploy/server/setup.sh
#
# Usage: setup.sh [--version X.Y.Z] [--harden-ssh]
#   --version     release to install (default: the installed one, else the latest)
#   --harden-ssh  turn SSH password login off; refused when your user has no SSH key
#
# Safe to run again: it keeps .env and installed packs, and repairs what is missing.
# It installs Docker, a firewall (SSH + the game port only) and security updates,
# downloads the server and the world packs (18 GB), then builds and starts the server.
set -euo pipefail

repo="popicka70/iron-skies"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/../.." && pwd)"
env_file="$here/.env"

say() { printf '\n==> %s\n' "$*"; }
die() { echo "error: $*" >&2; exit 1; }
setting() {  # empty on the first run, when .env does not exist yet
  [ -f "$env_file" ] || return 0
  sed -n "s/^$1=//p" "$env_file" | tail -1 | tr -d '"'
}

version=""
harden_ssh=0
while [ $# -gt 0 ]; do
  case "$1" in
    --version) [ $# -ge 2 ] || die "--version needs a value"; version="${2#v}"; shift 2 ;;
    --harden-ssh) harden_ssh=1; shift ;;
    -h|--help) sed -n '2,/^set -euo/{/^set -euo/d;s/^# \{0,1\}//;p}' "$0"; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

[ "$(id -u)" -eq 0 ] || die "run as root (sudo $0)"
[ "$(uname -m)" = x86_64 ] || die "the server package is x86-64 only, this is $(uname -m)"
command -v apt-get >/dev/null || die "this script supports Ubuntu (apt) only"
if [ "$harden_ssh" -eq 1 ]; then
  # The user who logs in, not root: sudo sets SUDO_USER.
  login_user="${SUDO_USER:-root}"
  keys="$(getent passwd "$login_user" | cut -d: -f6)/.ssh/authorized_keys"
  grep -qsE '^[^#]*(ssh-|ecdsa-|sk-)' "$keys" \
    || die "--harden-ssh: $login_user has no SSH key; run ssh-copy-id from your computer first"
fi

say "Packages: Docker, firewall, security updates"
export DEBIAN_FRONTEND=noninteractive
apt-get -o DPkg::Lock::Timeout=300 update -q
apt-get -o DPkg::Lock::Timeout=300 install -yq --no-install-recommends \
  ca-certificates curl python3 openssl ufw unattended-upgrades \
  docker.io docker-compose-v2 docker-buildx
systemctl enable --now docker
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'APT'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT

say "Server version"
[ -n "$version" ] || version="$(setting IRON_SKIES_VERSION)"
if [ -z "$version" ]; then
  # The redirect target of /releases/latest ends in the tag; no API rate limit.
  version="$(curl -fsSLI -o /dev/null -w '%{url_effective}' "https://github.com/$repo/releases/latest")"
  version="${version##*/v}"
fi
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "not a release version: '$version'"
echo "Iron Skies $version"

if [ ! -f "$env_file" ]; then
  (umask 077; sed "s/^IRON_SKIES_PASSWORD=.*/IRON_SKIES_PASSWORD=$(openssl rand -hex 8)/" "$here/env.example" > "$env_file")
  echo "created $env_file with a random join password"
fi
chmod 600 "$env_file"
port="$(setting IRON_SKIES_PORT)"; port="${port:-7777}"
mode="$(setting IRON_SKIES_MODE)"; mode="${mode:-globe}"

say "Firewall: SSH and UDP $port"
# Every port sshd listens on, so a custom SSH port is not locked out.
ssh_ports="$(sshd -T 2>/dev/null | awk '$1 == "port" {print $2}')"
for p in ${ssh_ports:-22}; do ufw allow "$p/tcp" comment SSH; done
ufw allow "$port/udp" comment 'Iron Skies'
ufw default deny incoming
ufw --force enable

say "Server package"
package="$root/build/server"
if [ "$(cat "$package/.version" 2>/dev/null)" != "$version" ]; then
  name="iron-skies-$version-server-linux-x86_64"
  url="https://github.com/$repo/releases/download/v$version"
  mkdir -p "$root/build"
  stage="$(mktemp -d "$root/build/.stage.XXXXXX")"
  trap 'rm -rf "$stage"' EXIT
  curl -fL --retry 5 -o "$stage/$name.tar.gz" "$url/$name.tar.gz"
  curl -fsSL --retry 5 -o "$stage/SHA256SUMS" "$url/SHA256SUMS"
  (cd "$stage" && grep -F " $name.tar.gz" SHA256SUMS | sha256sum -c -) || die "checksum of $name.tar.gz is wrong"
  tar -xzf "$stage/$name.tar.gz" -C "$stage" --no-same-owner
  echo "$version" > "$stage/$name/.version"
  rm -rf "$package"
  mv "$stage/$name" "$package"
  chmod -R a+rX "$package"
fi
echo "$package: $version"

if [ "$mode" = globe ]; then
  say "World packs (18 GB download, 24 GB on disk; continues after an interruption)"
  mkdir -p "$root/packs"
  need_mb=$(( 28000 - $(du -sm "$root/packs" | cut -f1) ))
  free_mb="$(df -Pm "$root/packs" | awk 'NR == 2 {print $4}')"
  [ "$free_mb" -ge "$need_mb" ] || die "need $need_mb MB free on $root, have $free_mb MB (an LVM install may have left disk space unused: see vgs)"
  "$package/install-world-packs.sh" --profile server --packs-dir "$root/packs"
  chmod -R a+rX "$root/packs"
fi

say "Build and start"
sed -i "s/^IRON_SKIES_VERSION=.*/IRON_SKIES_VERSION=$version/" "$env_file"
cd "$here"
docker compose build --pull
docker compose up -d
docker image prune -f >/dev/null

if [ "$harden_ssh" -eq 1 ]; then
  say "SSH: keys only"
  # 00-: sshd uses the first value it reads, and cloud images set their own in 50-.
  printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\n' \
    > /etc/ssh/sshd_config.d/00-iron-skies.conf
  sshd -t || { rm /etc/ssh/sshd_config.d/00-iron-skies.conf; die "sshd rejects the new settings; removed them"; }
  systemctl reload ssh 2>/dev/null || systemctl restart ssh
  echo "password login is off; test a new SSH session before you close this one"
fi

say "Waiting for the server"
id="$(docker compose ps -q server)"
for _ in $(seq 1 60); do
  state="$(docker inspect -f '{{.State.Health.Status}} {{.RestartCount}}' "$id")"
  case "$state" in
    "healthy 0") break ;;
    *" 0") sleep 5 ;;
    *) docker compose logs --tail 40; die "the server keeps restarting" ;;
  esac
done
[ "${state% *}" = healthy ] || { docker compose logs --tail 40; die "the server did not start in 5 minutes"; }

docker compose logs --tail 5
echo
echo "Iron Skies $version is running on UDP $port ($mode)."
echo "Join password: sudo grep PASSWORD $env_file"
echo "Logs:          sudo docker compose -f $here/compose.yaml logs -f"
