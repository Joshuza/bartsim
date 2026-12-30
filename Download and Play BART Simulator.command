#!/bin/bash
set -e

# Find Node in the same places as the macOS game launcher.
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
if ! command -v node >/dev/null || ! command -v npm >/dev/null ||
    ! node -e 'const [major, minor] = process.versions.node.split(".").map(Number); process.exit(major > 22 || (major === 22 && minor >= 12) ? 0 : 1)'; then
    echo "Install Node.js LTS (22.12 or later) from https://nodejs.org/ and reopen this launcher."
    exit 1
fi

builds="$HOME/Library/Application Support/BART Simulator/Builds"
mkdir -p "$builds"
folder="$(mktemp -d "$builds/bartsim.XXXXXX")"
archive="$folder/bartsim-main.zip"

echo "Downloading the latest BART Simulator from GitHub..."
curl --fail --silent --show-error --location --retry 2 --proto '=https' --proto-redir '=https' \
    'https://github.com/Joshuza/bartsim/archive/refs/heads/main.zip' --output "$archive"

echo "Extracting BART Simulator..."
unzip -q "$archive" -d "$folder"
game="$folder/bartsim-main"
if [ ! -f "$game/Play BART Simulator.command" ] || [ ! -f "$game/sim/package.json" ]; then
    echo "The downloaded ZIP is missing the macOS launcher or game files."
    exit 1
fi
rm -- "$archive"
printf 'Game folder: %s\n' "$game"
exec /bin/bash "$game/Play BART Simulator.command"
