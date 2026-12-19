#!/usr/bin/env bash
set -euo pipefail

# Leave empty to authenticate interactively via the login URL printed to MOTD and log.
TAILSCALE_AUTH_KEY="${TAILSCALE_AUTH_KEY:-}"
HOSTNAME_PREFIX="${HOSTNAME_PREFIX:-vultr}"
ENABLE_TAILSCALE_SSH="${ENABLE_TAILSCALE_SSH:-true}"
LOG_FILE="/var/log/tailscale-startup.log"
METADATA_BASE="http://169.254.169.254/v1"

log() {
    printf '[%s] %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*" | tee -a "$LOG_FILE"
}

fetch_metadata() {
    curl -fsS --connect-timeout 2 --max-time 5 "${METADATA_BASE}/${1}" 2>/dev/null || true
}

sanitize_label() {
    printf '%s' "$1" | tr '[:upper:]' '[:lower:]' | sed 's/[^a-z0-9-]/-/g; s/--*/-/g; s/^-//; s/-$//'
}

if [ "$(id -u)" -ne 0 ]; then
    echo "Error: must run as root." >&2
    exit 1
fi

touch "$LOG_FILE"
chmod 600 "$LOG_FILE"

REGION="$(sanitize_label "$(fetch_metadata region/regioncode)")"
INSTANCE_ID="$(sanitize_label "$(fetch_metadata instanceid)")"
SHORT_ID="${INSTANCE_ID:0:6}"

if [ -n "$REGION" ] && [ -n "$SHORT_ID" ]; then
    TS_HOSTNAME="${HOSTNAME_PREFIX}-${REGION}-${SHORT_ID}"
elif [ -n "$REGION" ]; then
    TS_HOSTNAME="${HOSTNAME_PREFIX}-${REGION}"
else
    TS_HOSTNAME="${HOSTNAME_PREFIX}-$(sanitize_label "$(hostname -s)")"
fi

log "Configuring Tailscale exit node with hostname: ${TS_HOSTNAME}"

if ! command -v curl >/dev/null 2>&1 || ! command -v ethtool >/dev/null 2>&1; then
    if command -v apt-get >/dev/null 2>&1; then
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -y
        apt-get install -y curl ethtool
    elif command -v dnf >/dev/null 2>&1; then
        dnf install -y curl ethtool
    fi
fi

if ! command -v tailscale >/dev/null 2>&1; then
    log "Installing Tailscale..."
    curl -fsSL https://tailscale.com/install.sh | sh
fi

log "Enabling IPv4 and IPv6 forwarding..."
cat >/etc/sysctl.d/99-tailscale.conf <<'EOF'
net.ipv4.ip_forward = 1
net.ipv6.conf.all.forwarding = 1
EOF
sysctl -p /etc/sysctl.d/99-tailscale.conf

NETDEV="$(ip -4 route show default | awk '/default/ {print $5; exit}')"
if [ -n "$NETDEV" ] && command -v ethtool >/dev/null 2>&1; then
    log "Enabling UDP GRO forwarding on ${NETDEV}..."
    ethtool -K "$NETDEV" rx-udp-gro-forwarding on rx-gro-list off || true

    cat >/etc/systemd/system/tailscale-udp-gro.service <<EOF
[Unit]
Description=Enable UDP GRO forwarding for Tailscale exit node
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/bin/sh -c 'ethtool -K ${NETDEV} rx-udp-gro-forwarding on rx-gro-list off || true'
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    systemctl enable tailscale-udp-gro.service
fi

log "Configuring firewall..."
if command -v ufw >/dev/null 2>&1; then
    if [ -f /etc/default/ufw ]; then
        sed -i 's/^DEFAULT_FORWARD_POLICY=.*/DEFAULT_FORWARD_POLICY="ACCEPT"/' /etc/default/ufw
    fi
    ufw allow 22/tcp comment 'SSH'
    ufw allow 41641/udp comment 'Tailscale'
    ufw allow in on tailscale0 comment 'Tailscale interface'
    if [ -n "$NETDEV" ]; then
        ufw route allow in on tailscale0 out on "$NETDEV" comment 'Tailscale exit node forwarding'
    fi
    ufw --force enable
    ufw reload
elif command -v firewall-cmd >/dev/null 2>&1 && systemctl is-active --quiet firewalld; then
    firewall-cmd --permanent --add-service=ssh
    firewall-cmd --permanent --add-port=41641/udp
    firewall-cmd --permanent --add-masquerade
    firewall-cmd --permanent --zone=trusted --add-interface=tailscale0
    firewall-cmd --reload
else
    log "No supported firewall manager (ufw/firewalld) active; relying on Tailscale iptables rules."
fi

systemctl enable --now tailscaled

UP_ARGS=(--advertise-exit-node --hostname="$TS_HOSTNAME")
if [ "$ENABLE_TAILSCALE_SSH" = "true" ]; then
    UP_ARGS+=(--ssh)
fi

if [ -n "$TAILSCALE_AUTH_KEY" ]; then
    log "Authenticating with provided Tailscale auth key..."
    tailscale up "${UP_ARGS[@]}" --authkey="$TAILSCALE_AUTH_KEY"
    log "Tailscale is up. Approve the exit node in https://login.tailscale.com/admin/machines"
else
    AUTH_LOG="/var/log/tailscale-auth.log"
    : >"$AUTH_LOG"
    chmod 600 "$AUTH_LOG"

    log "Starting interactive Tailscale login in background..."
    nohup tailscale up "${UP_ARGS[@]}" >"$AUTH_LOG" 2>&1 &

    AUTH_URL=""
    for _ in $(seq 1 15); do
        AUTH_URL="$(grep -oE 'https://login\.tailscale\.com/a/[A-Za-z0-9]+' "$AUTH_LOG" | head -n 1 || true)"
        if [ -n "$AUTH_URL" ]; then
            break
        fi
        sleep 1
    done

    if [ -n "$AUTH_URL" ]; then
        cat >/etc/motd <<EOF

====================================================================
Tailscale Exit Node Setup (${TS_HOSTNAME})
Authenticate this server:
  ${AUTH_URL}

After authenticating, approve it as an exit node at:
  https://login.tailscale.com/admin/machines
====================================================================

EOF
        log "Auth URL ready: ${AUTH_URL}"
    else
        cat >/etc/motd <<EOF

====================================================================
Tailscale Exit Node Setup (${TS_HOSTNAME})
Waiting for login URL. Run:
  cat ${AUTH_LOG}
Or re-run:
  tailscale up ${UP_ARGS[*]}
====================================================================

EOF
        log "Auth URL not captured within 15s; check ${AUTH_LOG}."
    fi
fi

log "Startup script completed."
