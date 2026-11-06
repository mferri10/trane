#!/usr/bin/env bash
# Set up a fresh Debian host for Trane. Run on the host: `sudo bash provision.sh <domain>`.
# Idempotent: a second run changes nothing it already did. scripts/push-cloud.sh then fills /srv/trane.
set -euo pipefail
DOMAIN=${1:?usage: provision.sh <domain>}
HERE=$(cd "$(dirname "$0")" && pwd)

export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q rsync sqlite3 ufw unattended-upgrades curl ca-certificates debian-keyring debian-archive-keyring apt-transport-https gnupg

# Caddy from its own apt repository (Debian's is old).
if [ ! -f /etc/apt/sources.list.d/caddy-stable.list ]; then
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -q
fi
apt-get install -y -q caddy

# uv, system-wide.
if [ ! -x /usr/local/bin/uv ]; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
fi

# The trane user owns /srv/trane. It may restart its own service, nothing else.
id trane >/dev/null 2>&1 || useradd --system --create-home --home-dir /srv/trane --shell /bin/bash trane
install -d -o trane -g trane -m 750 /srv/trane /srv/trane/app /srv/trane/app/data /srv/trane/music /srv/trane/.cache
install -d -o trane -g trane -m 700 /srv/trane/.ssh
# The keys of the account that ran sudo (OVH: `debian`), else root's.
KEYS=/root/.ssh/authorized_keys
[ -n "${SUDO_USER:-}" ] && [ -s "$(getent passwd "$SUDO_USER" | cut -d: -f6)/.ssh/authorized_keys" ] && KEYS="$(getent passwd "$SUDO_USER" | cut -d: -f6)/.ssh/authorized_keys"
install -m 600 -o trane -g trane "$KEYS" /srv/trane/.ssh/authorized_keys
cat > /etc/sudoers.d/trane <<'S'
trane ALL=(root) NOPASSWD: /usr/bin/systemctl restart trane, /usr/bin/systemctl is-active trane, /usr/bin/journalctl -u trane *
S
chmod 440 /etc/sudoers.d/trane

# The service. Its URL feeds the invite links.
[ -f /etc/default/trane ] || printf 'TRANE_URL=https://%s\n' "$DOMAIN" > /etc/default/trane
install -m 644 "$HERE/trane.service" /etc/systemd/system/trane.service
printf 'TRANE_DOMAIN=%s\n' "$DOMAIN" > /etc/default/caddy
mkdir -p /etc/systemd/system/caddy.service.d
printf '[Service]\nEnvironmentFile=/etc/default/caddy\n' > /etc/systemd/system/caddy.service.d/domain.conf
install -d -o caddy -g caddy /var/log/caddy
install -m 644 "$HERE/Caddyfile" /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl enable trane caddy
systemctl restart caddy

# SSH by key only. A drop-in that sorts first, since sshd keeps the first value it reads and cloud images ship their own.
# The firewall opens SSH, HTTP (the certificate challenge and the redirect) and HTTPS (TCP and QUIC).
mkdir -p /etc/ssh/sshd_config.d
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\n' > /etc/ssh/sshd_config.d/00-trane.conf
sed -i -E 's/^#?PasswordAuthentication .*/PasswordAuthentication no/' /etc/ssh/sshd_config
sshd -t
systemctl reload ssh || systemctl reload sshd
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable
echo "provisioned for $DOMAIN"
