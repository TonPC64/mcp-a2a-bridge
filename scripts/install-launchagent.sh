#!/bin/zsh
# Usage: scripts/install-launchagent.sh scripts/com.claude-planner.plist
# Fills __HOME__ with your home dir, installs it as com.example.<name>.plist's launchd label, and (re)starts it.
set -euo pipefail
src="${1:?usage: $0 <plist>}"
label=$(/usr/libexec/PlistBuddy -c 'Print :Label' "$src")
dest="$HOME/Library/LaunchAgents/$label.plist"
sed "s|__HOME__|$HOME|g" "$src" > "$dest"
plutil -lint "$dest"
launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
sleep 2
launchctl bootstrap "gui/$(id -u)" "$dest"
echo "installed $label"
