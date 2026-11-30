# USB Link

USB Link gives the Cardputer Zero a direct Ethernet link over USB-C2 without
Wi-Fi, ADB, or the internal Ethernet chip. The Cardputer Zero uses
`10.55.0.1/24` and DHCP assigns `10.55.0.2` to the connected host. The host
keeps its existing default route and DNS settings.

## Install

USB Link comes in one ARM64 Debian package. Its systemd service starts at
boot, and the app opens without a password prompt when the service is running.
USB Ethernet starts when you press **S**.

Download the `usb-link_*_arm64.deb` file from a successful GitHub Actions build, or
build the package locally with `dpkg-deb` installed:

```sh
sh packaging/build-deb.sh
```

Stop any other app presenting storage or Ethernet over USB before pressing
**S**. If the other app is gone and its gadget is still active, reboot the
Cardputer to release the USB controller.

Copy the package to the Cardputer Zero and run:

```sh
sudo apt install ./usb-link_0.1.7_arm64.deb
```

## Connect and disconnect

1. Set the left-side Host/Slave switch to **Slave**.
2. Connect the host to **USB-C2** with a data cable.
3. Open **USB Link** and press **S**.
4. Press **X** in USB Link to stop USB Ethernet and restore the gadgets and ADB
   services that were paused. **Esc** closes the app while leaving USB Ethernet
   running.

The screen distinguishes a started gadget waiting for a cable from a
configured USB connection. If the host supports the gadget's Ethernet
function, it receives its address by DHCP.

USB device mode must be available. On Raspberry Pi OS builds that leave it
off, enable `dtoverlay=dwc2` under `[all]` in
`/boot/firmware/config.txt` and reboot.

## License

USB Link is free software under the GNU General Public License, version 3.
See [LICENSE](LICENSE).
