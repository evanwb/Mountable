#!/bin/sh
# Builds the Debian package for the Cardputer Zero.
# Usage: packaging/build-deb.sh [store|full]
#
#   store  (default) no system service: the app asks for the device password
#          when it opens and starts the service for as long as it is needed.
#          This is the build the Cardputer Zero store accepts.
#   full   also installs the service to run all the time as root, so the app
#          never asks for a password.
#
# Writes dist/usb-link_<version>_arm64.deb, or usb-link-full_<version>_arm64.deb
# for the full build, and prints its path. Both are the package "usb-link"
# at the same version. Set OUTDIR to change the directory. Needs dpkg-deb.
set -eu
cd "$(dirname "$0")/.."

PACKAGE=usb-link
VERSION=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' usb_link/__init__.py)
VARIANT=${1:-store}
case $VARIANT in
    store) FILE=$PACKAGE ;;
    full) FILE=$PACKAGE-full ;;
    *) echo "usage: $0 [store|full]" >&2; exit 1 ;;
esac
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
if [ "$VARIANT" = full ]; then
    install -D -m 644 packaging/usb-link.service "$STAGE/usr/lib/systemd/system/usb-link.service"
fi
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
DEB=$OUTDIR/${FILE}_${VERSION}_arm64.deb
dpkg-deb --root-owner-group -Zxz --build "$STAGE" "$DEB" >/dev/null
echo "$DEB"
