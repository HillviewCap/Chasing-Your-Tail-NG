#!/bin/bash

# TRULY CLEAN Kismet startup - NO pkill commands whatsoever!
cd /home/kali/Chasing-Your-Tail-NG

echo "$(date): Starting Kismet without any cleanup..."

# Check if wlan1mon exists
if ! ip link show wlan1mon &> /dev/null; then
    echo "$(date): wlan1mon not found, starting monitor mode..."
    
    # Check if wlan1 exists
    if ip link show wlan1 &> /dev/null; then
        sudo airmon-ng start wlan1
        sleep 2
    else
        echo "$(date): ERROR - wlan1 interface not found!"
        exit 1
    fi
    
    # Verify wlan1mon is now available
    if ip link show wlan1mon &> /dev/null; then
        echo "$(date): Monitor mode started successfully on wlan1mon"
    else
        echo "$(date): ERROR - Failed to create wlan1mon interface!"
        exit 1
    fi
else
    echo "$(date): wlan1mon interface already exists"
fi

# Just start Kismet directly - no process killing!
sudo /usr/bin/kismet -c wlan1mon --daemonize

sleep 3

if pgrep -f kismet >/dev/null; then
    echo "SUCCESS - Kismet running"
    echo "Web interface: http://localhost:2501"
else
    echo "FAILED - Kismet not running"
fi