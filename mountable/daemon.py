"""Root service for USB Ethernet, accessed through one JSON request per socket connection."""

import argparse
import json
import os
import socketserver
import sys
import threading
import time

from . import usbnet
from .config import ACCESS_GROUP, RUN_DIR, SOCKET_PATH, access_gid

_usb_lock = threading.Lock()


def cmd_status(_):
    return {"net": usbnet.status()}


def cmd_net_status(_):
    return usbnet.status()


def cmd_net_up(_):
    with _usb_lock:
        return usbnet.up()


def cmd_net_down(_):
    with _usb_lock:
        return usbnet.down()


COMMANDS = {
    name[4:]: fn for name, fn in globals().items() if name.startswith("cmd_")
}


IDLE_EXIT = 90   # seconds with no app or USB network before stopping
_last_request = time.monotonic()


def _exit_when_idle(server):
    global _last_request
    while True:
        time.sleep(15)
        with _usb_lock:
            usb_busy = usbnet.status()["up"]
        if usb_busy:
            _last_request = time.monotonic()
        elif time.monotonic() - _last_request > IDLE_EXIT:
            server.shutdown()
            return


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        global _last_request
        _last_request = time.monotonic()
        try:
            request = json.loads(self.rfile.readline(65536))
            reply = {"ok": True, **COMMANDS[request["cmd"]](request)}
        except (ValueError, KeyError, TypeError, OSError, usbnet.UsbNetError) as e:
            reply = {"ok": False, "error": str(e) or type(e).__name__}
        try:
            self.wfile.write(json.dumps(reply).encode() + b"\n")
        except OSError:
            pass


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def main():
    parser = argparse.ArgumentParser(prog="mountable.daemon", description="Mountable service")
    parser.add_argument("--exit-when-idle", action="store_true",
                        help="stop once the app has closed and USB network is down")
    parser.add_argument("--owner", type=int, metavar="UID", default=0,
                        help="user who may use the service without being in the access group")
    args = parser.parse_args()
    if os.geteuid() != 0:
        sys.exit("mountable service must run as root")
    gid = access_gid()
    if gid is None:
        print(f"group {ACCESS_GROUP} does not exist: only root and the owner can use the service",
              file=sys.stderr)
        gid = 0
    RUN_DIR.mkdir(parents=True, exist_ok=True)

    SOCKET_PATH.unlink(missing_ok=True)
    with Server(str(SOCKET_PATH), Handler) as server:
        os.chown(SOCKET_PATH, args.owner, gid)
        os.chmod(SOCKET_PATH, 0o660)
        if args.exit_when_idle:
            threading.Thread(target=_exit_when_idle, args=(server,), daemon=True).start()
        server.serve_forever()
    SOCKET_PATH.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
