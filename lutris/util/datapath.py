"""Utility to get the path of Lutris assets"""

# Standard Library
import os
import sys

# Lutris Modules
from lutris.util import system


def get() -> str:
    """Return the path for the resources."""
    launch_path = os.path.realpath(sys.path[0])
    # A copy of Lutris with its own folder for its modules, like /usr/lib/super-lutris, has its own data in
    # /usr/share/super-lutris, so that it can be installed next to Lutris
    private_data = os.path.normpath(os.path.join(launch_path, "../../share", os.path.basename(launch_path)))
    if os.path.basename(os.path.dirname(launch_path)) == "lib" and os.path.isdir(private_data):
        data_path = private_data
    elif launch_path.startswith("/usr/local") and os.path.isdir("/usr/local/share/lutris"):
        data_path = "/usr/local/share/lutris"
    elif launch_path.startswith("/usr") and os.path.isdir("/usr/share/lutris"):
        data_path = "/usr/share/lutris"
    elif system.path_exists(os.path.normpath(os.path.join(sys.path[0], "share"))):
        data_path = os.path.normpath(os.path.join(sys.path[0], "share/lutris"))
    elif system.path_exists(os.path.normpath(os.path.join(launch_path, "../../share/lutris"))):
        data_path = os.path.normpath(os.path.join(launch_path, "../../share/lutris"))
    else:
        import lutris

        lutris_module = lutris.__file__
        data_path = os.path.join(os.path.dirname(os.path.dirname(lutris_module)), "share/lutris")
    if not system.path_exists(data_path):
        raise IOError("data_path can't be found at : %s" % data_path)
    return data_path
