#!/usr/bin/env bash
# Set up or update the Iron Skies dedicated server on an Ubuntu 24.04/26.04 VPS.
#
# From a checkout on your computer (copies a few small files, no secrets):
#   ssh -t <user>@<ip> 'sudo install -d -o "$USER" /opt/iron-skies'
#   tar -cz --exclude=.env --exclude=deploy/server/data Dockerfile .dockerignore deploy/server | ssh <user>@<ip> 'tar -xz -C /opt/iron-skies'
#   ssh -t <user>@<ip> sudo /opt/iron-skies/deploy/server/setup.sh
#
# Usage: setup.sh [--version X.Y.Z] [--harden-ssh]
#   --version     release to install (default: the installed one, else the latest)
#   --harden-ssh  turn SSH password login off; refused when your user has no SSH key
#
# Safe to run again: it keeps .env, persistent /data state, and installed packs,
# and repairs what is missing. It installs Docker, a firewall (SSH + the game port
# only) and security updates, downloads the server and the world packs (18 GB),
# then builds and starts the server.
set -euo pipefail

repo="popicka70/iron-skies"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/../.." && pwd)"
env_file="$here/.env"
stage=""

say() { printf '\n==> %s\n' "$*"; }
die() { echo "error: $*" >&2; exit 1; }
setting() {  # empty on the first run, when .env does not exist yet
  [ -f "$env_file" ] || return 0
  sed -n "s/^$1=//p" "$env_file" | tail -1 | tr -d "\"'"
}

set_setting() {  # update KEY=VALUE in place or append if absent; safe for / | & \ in values
  local key="$1" val="$2" tmp found=0 line
  case "$val" in
    *$'\n'*) die "$key must not contain newlines" ;;
  esac
  tmp="$(mktemp "$here/.env.XXXXXX")"
  chmod 600 "$tmp"
  if [ -f "$env_file" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
      case "$line" in
        "$key"=*)
          printf '%s=%s\n' "$key" "$val" >> "$tmp"
          found=1
          ;;
        *)
          printf '%s\n' "$line" >> "$tmp"
          ;;
      esac
    done < "$env_file"
  fi
  if [ "$found" -eq 0 ]; then
    printf '%s=%s\n' "$key" "$val" >> "$tmp"
  fi
  mv "$tmp" "$env_file"
  chmod 600 "$env_file"
}

ensure_setting_present() {
  local key="$1" default_val="$2"
  if ! grep -q "^${key}=" "$env_file"; then
    printf '%s=%s\n' "$key" "$default_val" >> "$env_file"
  fi
}

is_blank() {
  [ -z "$(printf '%s' "$1" | tr -d ' \t\r\n')" ]
}

configure_env() {
  local auth client_id issuer owner password auth_input
  if [ ! -f "$env_file" ]; then
    auth="${IRON_SKIES_AUTH:-}"
    client_id="${IRON_SKIES_OIDC_CLIENT_ID:-}"
    issuer="${IRON_SKIES_OIDC_ISSUER:-}"
    owner="${IRON_SKIES_OWNER:-}"
    password="${IRON_SKIES_PASSWORD:-}"

    if [ -t 0 ] && [ -z "$auth" ]; then
      printf 'Access mode [password/open/oidc/oidc-whitelist] (default: password): '
      read -r auth_input || auth_input=""
      auth="${auth_input:-password}"
      if [ "$auth" = "oidc" ] || [ "$auth" = "oidc-whitelist" ]; then
        if is_blank "$client_id"; then
          printf 'OIDC client ID (required): '
          read -r client_id || client_id=""
        fi
        if [ -z "$issuer" ]; then
          printf 'OIDC issuer URL [https://accounts.google.com]: '
          read -r issuer || issuer=""
        fi
        if [ -z "$owner" ]; then
          printf 'Server owner (verified email or iss|sub, optional): '
          read -r owner || owner=""
        fi
      fi
    elif [ -t 0 ] && { [ "$auth" = "oidc" ] || [ "$auth" = "oidc-whitelist" ]; } && is_blank "$client_id"; then
      printf 'OIDC client ID (required): '
      read -r client_id || client_id=""
    fi

    case "$auth" in
      ''|open|password) ;;
      oidc|oidc-whitelist)
        if is_blank "$client_id"; then
          die "IRON_SKIES_AUTH=$auth requires IRON_SKIES_OIDC_CLIENT_ID"
        fi
        ;;
      *) die "IRON_SKIES_AUTH must be 'open', 'password', 'oidc', or 'oidc-whitelist', got '$auth'" ;;
    esac

    (umask 077; cp "$here/env.example" "$env_file")

    case "$auth" in
      oidc|oidc-whitelist)
        set_setting IRON_SKIES_AUTH "$auth"
        set_setting IRON_SKIES_OIDC_CLIENT_ID "$client_id"
        [ -z "$issuer" ] || set_setting IRON_SKIES_OIDC_ISSUER "$issuer"
        [ -z "$owner" ] || set_setting IRON_SKIES_OWNER "$owner"
        [ -z "${IRON_SKIES_ADMINS:-}" ] || set_setting IRON_SKIES_ADMINS "$IRON_SKIES_ADMINS"
        [ -z "${IRON_SKIES_OIDC_ADMIN_CLAIM:-}" ] || set_setting IRON_SKIES_OIDC_ADMIN_CLAIM "$IRON_SKIES_OIDC_ADMIN_CLAIM"
        [ -z "${IRON_SKIES_OIDC_ADMIN_ROLE:-}" ] || set_setting IRON_SKIES_OIDC_ADMIN_ROLE "$IRON_SKIES_OIDC_ADMIN_ROLE"
        [ -z "${IRON_SKIES_DATA_DIR:-}" ] || set_setting IRON_SKIES_DATA_DIR "$IRON_SKIES_DATA_DIR"
        echo "created $env_file configured for $auth authentication"
        ;;
      open)
        set_setting IRON_SKIES_AUTH "open"
        [ -z "${IRON_SKIES_DATA_DIR:-}" ] || set_setting IRON_SKIES_DATA_DIR "$IRON_SKIES_DATA_DIR"
        echo "created $env_file configured for open access"
        ;;
      ''|password)
        [ -z "$auth" ] || set_setting IRON_SKIES_AUTH "$auth"
        [ -z "${IRON_SKIES_DATA_DIR:-}" ] || set_setting IRON_SKIES_DATA_DIR "$IRON_SKIES_DATA_DIR"
        if [ -z "$password" ]; then
          password="$(openssl rand -hex 8)"
          set_setting IRON_SKIES_PASSWORD "$password"
          echo "created $env_file with a random join password"
        else
          set_setting IRON_SKIES_PASSWORD "$password"
          echo "created $env_file configured for password authentication"
        fi
        ;;
    esac
  else
    # Preserve existing .env settings; append any new OIDC/operation keys missing from older installs.
    ensure_setting_present IRON_SKIES_AUTH ""
    ensure_setting_present IRON_SKIES_OIDC_CLIENT_ID ""
    ensure_setting_present IRON_SKIES_OIDC_ISSUER ""
    ensure_setting_present IRON_SKIES_OWNER ""
    ensure_setting_present IRON_SKIES_ADMINS ""
    ensure_setting_present IRON_SKIES_OIDC_ADMIN_CLAIM ""
    ensure_setting_present IRON_SKIES_OIDC_ADMIN_ROLE ""
    ensure_setting_present IRON_SKIES_DATA_DIR "./data"
    ensure_setting_present IRON_SKIES_OPERATION ""
    ensure_setting_present IRON_SKIES_OPERATION_PLAYLIST ""
    ensure_setting_present IRON_SKIES_OPERATIONS_DIR ""
    ensure_setting_present IRON_SKIES_PLAY_MODE ""
    ensure_setting_present IRON_SKIES_COOP_SIDE ""
    ensure_setting_present IRON_SKIES_CAMPAIGN_MODE "rotating"
    ensure_setting_present IRON_SKIES_CAMPAIGN_DB "/data/campaign.db"
    ensure_setting_present IRON_SKIES_LOGBOOK_DB "/data/pilot-logbook.db"
    ensure_setting_present IRON_SKIES_TRAFFIC_DENSITY ""
  fi

  chmod 600 "$env_file"
  auth="$(setting IRON_SKIES_AUTH)"
  case "$auth" in
    ''|open|password) ;;
    oidc|oidc-whitelist)
      client_id="$(setting IRON_SKIES_OIDC_CLIENT_ID)"
      if is_blank "$client_id"; then
        die "IRON_SKIES_AUTH=$auth in $env_file requires IRON_SKIES_OIDC_CLIENT_ID"
      fi
      ;;
    *) die "invalid IRON_SKIES_AUTH='$auth' in $env_file (expected open, password, oidc, or oidc-whitelist)" ;;
  esac
}

resolve_data_dir() {
  local dir
  dir="$(setting IRON_SKIES_DATA_DIR)"
  dir="${dir:-./data}"
  case "$dir" in
    /*) printf '%s\n' "$dir" ;;
    *) printf '%s\n' "$here/$dir" ;;
  esac
}

ensure_data_dir() {
  local dir="$1"
  mkdir -p "$dir"
  if [ "$(id -u)" -eq 0 ]; then
    # Container runs as unprivileged user 'app' (uid/gid 1654 in Dockerfile).
    chown 1654:1654 "$dir"
  fi
  chmod 0700 "$dir"
}

main() {
  local version="" harden_ssh=0 login_user keys port mode auth data_dir
  local ssh_ports p package name url need_mb free_mb id state effective_auth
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

  configure_env
  port="$(setting IRON_SKIES_PORT)"; port="${port:-7777}"
  mode="$(setting IRON_SKIES_MODE)"; mode="${mode:-globe}"
  auth="$(setting IRON_SKIES_AUTH)"

  data_dir="$(resolve_data_dir)"
  say "Persistent state directory ($data_dir)"
  ensure_data_dir "$data_dir"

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
    trap 'rm -rf "${stage:-}"' EXIT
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
  set_setting IRON_SKIES_VERSION "$version"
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
  effective_auth="$auth"
  if [ -z "$effective_auth" ]; then
    if [ -n "$(setting IRON_SKIES_PASSWORD)" ]; then
      effective_auth="password"
    else
      effective_auth="open"
    fi
  fi
  echo "Iron Skies $version is running on UDP $port ($mode, auth: $effective_auth)."
  case "$effective_auth" in
    oidc|oidc-whitelist)
      echo "Access state:  $data_dir"
      ;;
    password)
      echo "Join password: sudo grep PASSWORD $env_file"
      ;;
  esac
  echo "Logs:          sudo docker compose -f $here/compose.yaml logs -f"
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  main "$@"
fi
