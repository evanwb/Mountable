#!/bin/sh
# Builds the ARM64 Debian package for the Cardputer Zero with its systemd service.
# Usage: packaging/build-deb.sh
# Prints the path to dist/usb-link_<version>_arm64.deb. Set OUTDIR to change
# the output directory. Needs dpkg-deb.
set -eu
[ "$#" -eq 0 ] || { echo "usage: $0" >&2; exit 1; }
cd "$(dirname "$0")/.."

PACKAGE=usb-link
VERSION=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' usb_link/__init__.py)
OUTDIR=${OUTDIR:-dist}
[ -n "$VERSION" ] || { echo "could not read the version from usb_link/__init__.py" >&2; exit 1; }

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
chmod 755 "$STAGE"

LIB=$STAGE/usr/lib/$PACKAGE
LAUNCHER=$STAGE/usr/share/APPLaunch

install -d "$LIB/usb_link/ui"
install -m 644 usb_link/*.py "$LIB/usb_link/"
install -m 644 usb_link/ui/*.py "$LIB/usb_link/ui/"

install -m 755 packaging/start-service "$LIB/start-service"
install -D -m 755 packaging/usb-link "$STAGE/usr/bin/usb-link"
install -D -m 644 packaging/usb-link.service "$STAGE/usr/lib/systemd/system/usb-link.service"
install -D -m 644 packaging/usb-link.desktop "$LAUNCHER/applications/usb-link.desktop"
install -D -m 644 packaging/usb-link.png "$LAUNCHER/share/images/usb-link.png"
install -D -m 644 packaging/debian/copyright "$STAGE/usr/share/doc/$PACKAGE/copyright"

install -d "$STAGE/DEBIAN"
install -m 755 packaging/debian/preinst packaging/debian/postinst packaging/debian/prerm packaging/debian/postrm "$STAGE/DEBIAN/"
SIZE=$(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)
cat > "$STAGE/DEBIAN/control" <<CONTROL
Package: $PACKAGE
Version: $VERSION
Architecture: arm64
Maintainer: Pedro Santos <8346634+s0liton@users.noreply.github.com>
Section: utils
Priority: optional
Installed-Size: $SIZE
Depends: python3 (>= 3.9), python3-pygame, python3-evdev, fonts-dejavu-core, iproute2, kmod, systemd, sudo, dnsmasq-base
Conflicts: mountable
Homepage: https://github.com/evanwb/Mountable
Description: Direct USB Ethernet for the Cardputer Zero
 Creates a private USB Ethernet link using the Cardputer Zero's USB-C2
 port, with DHCP for the connected computer.
CONTROL

mkdir -p "$OUTDIR"
DEB=$OUTDIR/${PACKAGE}_${VERSION}_arm64.deb
dpkg-deb --root-owner-group -Zxz --build "$STAGE" "$DEB" >/dev/null
echo "$DEB"
