#!/usr/bin/env bash
# ==============================================================================
# Budhanilkantha Municipality Grievance Management System (CGMS)
# Production Server Hardening Script (Ubuntu / Debian LTS)
# ==============================================================================
set -euo pipefail

echo "================================================================="
echo "  Budhanilkantha Municipality CGMS Server Hardening Script       "
echo "================================================================="

if [[ $EUID -ne 0 ]]; then
   echo "[-] This script must be run as root (use sudo)."
   exit 1
fi

# 1. Update OS and Install Core Security Packages
echo "[*] Step 1: Updating packages and installing security utilities..."
apt-get update -y
apt-get install -y \
    ufw \
    fail2ban \
    unattended-upgrades \
    logwatch \
    libpam-pwquality \
    apparmor \
    apparmor-utils

# 2. Configure Automatic Security Updates
echo "[*] Step 2: Configuring unattended-upgrades for automatic security patches..."
cat << 'EOF' > /etc/apt/apt.conf.d/50unattended-upgrades
Unattended-Upgrade::Allowed-Origins {
    "${distro_id}:${distro_codename}-security";
    "${distro_id}ESMApps:${distro_codename}-apps-security";
    "${distro_id}ESM:${distro_codename}-infra-security";
};
Unattended-Upgrade::Package-Blacklist {
};
Unattended-Upgrade::AutoFixInterruptedDpkg "true";
Unattended-Upgrade::MinimalSteps "true";
Unattended-Upgrade::InstallOnShutdown "false";
Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
Unattended-Upgrade::Remove-New-Unused-Dependencies "true";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
Unattended-Upgrade::Automatic-Reboot "false";
EOF

cat << 'EOF' > /etc/apt/apt.conf.d/20auto-upgrades
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::Download-Upgradeable-Packages "1";
APT::Periodic::AutocleanInterval "7";
EOF

# 3. Dedicated CGMS Application User
echo "[*] Step 3: Ensuring dedicated non-root application user 'cgms' exists..."
if ! id "cgms" &>/dev/null; then
    useradd -m -s /bin/bash -U cgms
    echo "[+] Created service user: cgms"
else
    echo "[*] Service user 'cgms' already exists."
fi

# Add www-data (Nginx) to cgms group so it can serve static/dist assets
usermod -aG cgms www-data || true

# Ensure correct file permissions for deployment paths
mkdir -p /var/www/cgms
mkdir -p /var/log/cgms
mkdir -p /var/run/celery
mkdir -p /var/backups/cgms
chown -R cgms:cgms /var/www/cgms /var/log/cgms /var/run/celery /var/backups/cgms
chmod 755 /var/www/cgms
chmod 750 /var/log/cgms /var/run/celery /var/backups/cgms

# 4. Kernel / Sysctl Hardening
echo "[*] Step 4: Applying hardened kernel sysctl parameters..."
cat << 'EOF' > /etc/sysctl.d/99-cgms-security.conf
# TCP SYN Flood Protection
net.ipv4.tcp_syncookies = 1
net.ipv4.tcp_syn_retries = 2
net.ipv4.tcp_synack_retries = 2
net.ipv4.tcp_max_syn_backlog = 4096

# Disable IP Forwarding (this is an app server, not a router)
net.ipv4.ip_forward = 0
net.ipv6.conf.all.forwarding = 0

# IP Spoofing protection & Reverse Path Filtering
net.ipv4.conf.all.rp_filter = 1
net.ipv4.conf.default.rp_filter = 1

# Ignore ICMP Echo Broadcasts (Smurf attacks)
net.ipv4.icmp_echo_ignore_broadcasts = 1
net.ipv4.icmp_ignore_bogus_error_responses = 1

# Ignore ICMP Redirects (prevents MITM route alteration)
net.ipv4.conf.all.accept_redirects = 0
net.ipv4.conf.default.accept_redirects = 0
net.ipv6.conf.all.accept_redirects = 0
net.ipv6.conf.default.accept_redirects = 0
net.ipv4.conf.all.send_redirects = 0
net.ipv4.conf.default.send_redirects = 0

# Log Martians (spoofed, source-routed, or impossible packets)
net.ipv4.conf.all.log_martians = 1
net.ipv4.conf.default.log_martians = 1

# File Descriptor & Socket Max Limits
fs.file-max = 2097152
net.core.somaxconn = 65535
EOF
sysctl -p /etc/sysctl.d/99-cgms-security.conf || true

# 5. Security Limits (File Descriptors)
echo "[*] Step 5: Setting file descriptor limits for cgms application user..."
cat << 'EOF' > /etc/security/limits.d/cgms.conf
cgms soft nofile 65535
cgms hard nofile 65535
cgms soft nproc 4096
cgms hard nproc 4096
EOF

# 6. UFW Firewall Configuration
echo "[*] Step 6: Configuring UFW firewall (allow 22, 80, 443; deny everything else)..."
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment "SSH administration"
ufw allow 80/tcp comment "HTTP (Let's Encrypt / Certbot & redirect)"
ufw allow 443/tcp comment "HTTPS Production Traffic"
ufw --force enable

# 7. Fail2Ban Configuration
echo "[*] Step 7: Configuring fail2ban jail for SSH and Nginx..."
cat << 'EOF' > /etc/fail2ban/jail.local
[DEFAULT]
bantime = 1h
findtime = 10m
maxretry = 5
banaction = ufw

[sshd]
enabled = true
port = 22
maxretry = 3
findtime = 15m
bantime = 24h

[nginx-http-auth]
enabled = true
port = http,https
logpath = /var/log/nginx/error.log

[nginx-limit-req]
enabled = true
port = http,https
logpath = /var/log/nginx/error.log
findtime = 10m
maxretry = 10
bantime = 2h
EOF
systemctl enable fail2ban
systemctl restart fail2ban

echo "================================================================="
echo "[+] CGMS Server Hardening Complete!"
echo "    - Firewall: Ports 22, 80, 443 open. All other ports blocked."
echo "    - Auto-updates: Security patches configured via unattended-upgrades."
echo "    - Fail2ban: Active for SSH & Nginx rate-limiting."
echo "    - Kernel: SYN cookies enabled, redirects disabled, martians logged."
echo "================================================================="
