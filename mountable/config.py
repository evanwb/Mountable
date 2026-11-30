"""Paths and socket access shared by the service and the UI."""

import grp
import os
from pathlib import Path

RUN_DIR = Path(os.environ.get("MOUNTABLE_RUN_DIR", "/run/mountable"))
SOCKET_PATH = RUN_DIR / "mountable.sock"
START_HELPER = Path(__file__).resolve().parent.parent / "start-service"
ACCESS_GROUP = "sudo"


def access_gid():
    """The access group's id, or None where the group does not exist."""
    try:
        return grp.getgrnam(ACCESS_GROUP).gr_gid
    except KeyError:
        return None
