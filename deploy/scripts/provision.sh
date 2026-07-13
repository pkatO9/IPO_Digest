#!/usr/bin/env bash
# One-time provisioning for a fresh Ubuntu 24.04 Azure VM.
# Installs Docker Engine + Compose plugin, creates a non-root deploy user,
# locks down ufw to 22/80/443, and enables unattended security upgrades.
# Idempotent — safe to re-run.
#
# Usage: sudo bash provision.sh
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
    echo "ERROR: run with sudo (sudo bash provision.sh)" >&2
    exit 1
fi

DEPLOY_USER=${DEPLOY_USER:-deploy}
export DEBIAN_FRONTEND=noninteractive

echo "==> Base packages"
apt-get update -y
apt-get install -y ca-certificates curl gnupg ufw unattended-upgrades git

echo "==> Docker Engine + Compose plugin (official Docker apt repo)"
install -m 0755 -d /etc/apt/keyrings
if [[ ! -f /etc/apt/keyrings/docker.asc ]]; then
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
fi
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    > /etc/apt/sources.list.d/docker.list
apt-get update -y
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker

echo "==> Deploy user: $DEPLOY_USER"
if ! id "$DEPLOY_USER" &>/dev/null; then
    adduser --disabled-password --gecos "" "$DEPLOY_USER"
fi
usermod -aG docker "$DEPLOY_USER"

# Let the deploy user log in with the same key(s) as the user who ran sudo
INVOKER_HOME=$(getent passwd "${SUDO_USER:-root}" | cut -d: -f6)
DEPLOY_HOME=$(getent passwd "$DEPLOY_USER" | cut -d: -f6)
if [[ -f "$INVOKER_HOME/.ssh/authorized_keys" && ! -f "$DEPLOY_HOME/.ssh/authorized_keys" ]]; then
    install -d -m 700 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$DEPLOY_HOME/.ssh"
    install -m 600 -o "$DEPLOY_USER" -g "$DEPLOY_USER" \
        "$INVOKER_HOME/.ssh/authorized_keys" "$DEPLOY_HOME/.ssh/authorized_keys"
    echo "    copied authorized_keys from ${SUDO_USER:-root}"
fi

echo "==> Firewall (ufw): allow 22/80/443 only"
# Note: Docker punches its own iptables holes for published ports, bypassing
# ufw. Our compose file only publishes 80/443 (Caddy), which are allowed here
# anyway, so ufw and reality agree — keep it that way if you add services.
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

echo "==> Unattended security upgrades"
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
systemctl enable --now unattended-upgrades

echo
echo "Provisioning complete."
echo "  - Docker: $(docker --version)"
echo "  - Compose: $(docker compose version --short)"
echo "  - ufw: $(ufw status | head -1)"
echo
echo "Next: reconnect as '$DEPLOY_USER' (ssh $DEPLOY_USER@<vm-ip>) and follow DEPLOY.md."
