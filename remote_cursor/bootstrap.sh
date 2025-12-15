#!/bin/bash
# Complete bootstrap script for remote cursor VM
# Installs desktop environment, RDP, VS Code, and Cursor

set -e

echo "=== Starting VM Bootstrap ==="

export DEBIAN_FRONTEND=noninteractive

# RDP Password - can be set via environment variable or use default
# Set RDP_PASSWORD environment variable when creating instance to customize
RDP_PASSWORD="${RDP_PASSWORD:-ChangeMe123!}"

# Update system
echo "Updating system..."
apt-get update -y
apt-get upgrade -y

# Install basic tools
echo "Installing basic tools..."
apt-get install -y curl wget git build-essential software-properties-common apt-transport-https ca-certificates gnupg lsb-release

# Install XFCE desktop environment (lightweight)
echo "Installing XFCE desktop..."
apt-get install -y xfce4 xfce4-goodies

# Install xrdp (RDP server)
echo "Installing xrdp..."
apt-get install -y xrdp

# Configure xrdp
echo "Configuring xrdp..."
echo "xfce4-session" > /home/ubuntu/.xsession
chown ubuntu:ubuntu /home/ubuntu/.xsession
systemctl enable xrdp
systemctl start xrdp

# Set password for ubuntu user (change this after first login!)
echo "Setting RDP password..."
echo "ubuntu:${RDP_PASSWORD}" | chpasswd
echo "⚠ Default password set - CHANGE IT after first login!"

# Install VS Code
echo "=== Installing VS Code ==="
wget -qO- https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor > /tmp/packages.microsoft.gpg
install -o root -g root -m 644 /tmp/packages.microsoft.gpg /etc/apt/trusted.gpg.d/
sh -c 'echo "deb [arch=amd64,arm64,armhf signed-by=/etc/apt/trusted.gpg.d/packages.microsoft.gpg] https://packages.microsoft.com/repos/code stable main" > /etc/apt/sources.list.d/vscode.list'
apt-get update -y
apt-get install -y code
echo "✓ VS Code installed"

# Install Cursor
echo "=== Installing Cursor ==="
cd /tmp

CURSOR_INSTALLED=false
CURSOR_DEB_URL="https://downloader.cursor.sh/linux/deb/x64"

# Try direct download
if wget -q --spider "$CURSOR_DEB_URL" 2>/dev/null; then
    echo "Downloading Cursor..."
    if wget -O cursor.deb "$CURSOR_DEB_URL" 2>/dev/null; then
        if [ -f cursor.deb ] && [ -s cursor.deb ]; then
            apt-get install -y ./cursor.deb || dpkg -i cursor.deb || true
            apt-get install -f -y
            if command -v cursor &> /dev/null; then
                CURSOR_INSTALLED=true
                echo "✓ Cursor installed successfully"
            fi
            rm -f cursor.deb
        fi
    fi
fi

# Fallback: try GitHub releases
if [ "$CURSOR_INSTALLED" = false ]; then
    echo "Trying alternative download method..."
    CURSOR_VERSION=$(curl -s https://api.github.com/repos/getcursor/cursor/releases/latest 2>/dev/null | grep '"tag_name":' | sed -E 's/.*"([^"]+)".*/\1/' | head -1)
    if [ -n "$CURSOR_VERSION" ]; then
        CURSOR_URL="https://github.com/getcursor/cursor/releases/download/${CURSOR_VERSION}/cursor_${CURSOR_VERSION}_amd64.deb"
        if wget -q --spider "$CURSOR_URL" 2>/dev/null; then
            wget -O cursor.deb "$CURSOR_URL"
            if [ -f cursor.deb ] && [ -s cursor.deb ]; then
                apt-get install -y ./cursor.deb || dpkg -i cursor.deb || true
                apt-get install -f -y
                if command -v cursor &> /dev/null; then
                    CURSOR_INSTALLED=true
                    echo "✓ Cursor installed successfully"
                fi
                rm -f cursor.deb
            fi
        fi
    fi
fi

if [ "$CURSOR_INSTALLED" = false ]; then
    echo "⚠ Could not automatically install Cursor"
    echo "  Install manually after connecting: wget https://downloader.cursor.sh/linux/deb/x64 -O cursor.deb && sudo dpkg -i cursor.deb"
fi

# Install Docker (optional, for future use)
echo "=== Installing Docker ==="
mkdir -p /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null
apt-get update -y
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
usermod -aG docker ubuntu
echo "✓ Docker installed"

# Clean up
rm -f /tmp/packages.microsoft.gpg

echo ""
echo "=== Bootstrap Complete! ==="
echo "✓ Desktop environment (XFCE) ready"
echo "✓ RDP server running"
echo "✓ VS Code installed"
if [ "$CURSOR_INSTALLED" = true ]; then
    echo "✓ Cursor installed"
else
    echo "⚠ Cursor needs manual installation"
fi
echo "✓ Docker installed"
echo ""
echo "You can now connect via RDP:"
echo "  Host: <instance-ip>"
echo "  Username: ubuntu"
echo "  Password: ChangeMe123! (⚠ CHANGE THIS!)"

