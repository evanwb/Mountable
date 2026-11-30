# Mountable USB Ethernet

Mountable gives the Cardputer Zero a direct Ethernet link over USB-C2 without
Wi-Fi, ADB, or the internal Ethernet chip. The Cardputer Zero uses
`10.55.0.1/24` and DHCP assigns `10.55.0.2` to the connected host. The host
keeps its existing default route and DNS settings.

## Install

This branch builds two ARM64 Debian packages. Use the store build for the
password prompt when the app needs to start its service. The full build runs
the service as a systemd unit. You can download both from the workflow's
`packages` artifact when a GitHub Actions build is available, or build them
with `dpkg-deb` installed:

```sh
sh packaging/build-deb.sh store
sh packaging/build-deb.sh full
```

If another Mountable build is installed, stop USB networking or unmount its
drive in the existing app before upgrading. This package uses the same package
name. It leaves existing disk images in `/srv/mountable`.

Copy the chosen package from `dist/` to the Cardputer Zero. For the store
build, run:

```sh
sudo apt install ./mountable_0.1.2_arm64.deb
```

## Connect and disconnect

1. Set the left-side Host/Slave switch to **Slave**.
2. Connect the host to **USB-C2** with a data cable.
3. Open **Mountable**, enter the device password if prompted, and press **S**.
4. Press **X** in Mountable to stop USB Ethernet and restore the gadgets and ADB
   services that were paused. **Esc** closes the app while leaving USB Ethernet
   running.

The screen distinguishes a started gadget waiting for a cable from a
configured USB connection. If the host supports the gadget's Ethernet
function, it receives its address by DHCP.

USB device mode must be available. On Raspberry Pi OS builds that leave it
off, enable `dtoverlay=dwc2` under `[all]` in
`/boot/firmware/config.txt` and reboot.

## License

Mountable is free software under the GNU General Public License, version 3.
See [LICENSE](LICENSE).
