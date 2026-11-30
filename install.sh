#!/bin/sh
# Builds the USB Link package from this checkout and installs it on a
# Cardputer Zero. Run on the device: sudo ./install.sh
set -eu

[ "$#" -eq 0 ] || { echo "usage: sudo $0" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || { echo "run as root: sudo $0" >&2; exit 1; }
cd "$(dirname "$0")"

OUTDIR=$(mktemp -d)
trap 'rm -rf "$OUTDIR"' EXIT
chmod 755 "$OUTDIR"
DEB=$(OUTDIR=$OUTDIR packaging/build-deb.sh)
apt-get install --reinstall --allow-downgrades -o Dpkg::Options::=--force-confold "$DEB"
echo "USB Link installed. Open the app to start USB Ethernet."
