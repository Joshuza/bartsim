#!/bin/bash
set -e

cd -- "$(dirname -- "$0")"
if [ ! -f sim/package.json ]; then
    echo "Extract the whole BART Simulator ZIP before running this launcher."
    exit 1
fi

# Finder may start Terminal without Homebrew's bin directory on PATH.
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
if ! command -v node >/dev/null || ! command -v npm >/dev/null ||
    ! node -e 'const [major, minor] = process.versions.node.split(".").map(Number); process.exit(major > 22 || (major === 22 && minor >= 12) ? 0 : 1)'; then
    echo "BART Simulator needs Node.js 22.12 or later with npm."
    echo "Install the LTS version from https://nodejs.org/ and reopen this launcher."
    exit 1
fi

cd sim
stamp=node_modules/.bartsim-launcher-lock.json
if [ ! -x node_modules/.bin/vite ] || ! cmp -s package-lock.json "$stamp"; then
    echo "Installing BART Simulator dependencies. This can take a minute..."
    rm -f -- "$stamp"
    npm ci --include=dev
    cp package-lock.json "$stamp"
fi

echo "Starting BART Simulator. Keep this window open while playing."
exec npm run dev -- --host 127.0.0.1 --no-strictPort --open
