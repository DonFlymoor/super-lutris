"""The compatibility tools that Steam can run a game with"""

import glob
import os
import re

from lutris.util.steam.config import get_steam_dir, get_steamapps_dirs
from lutris.util.steam.launch_settings import SteamConfigError, _parse, _read

SYSTEM_TOOLS_DIRS = ("/usr/share/steam/compatibilitytools.d", "/usr/local/share/steam/compatibilitytools.d")


def _get_valve_name(folder_name: str) -> str | None:
    """Steam's internal name for a Proton it installed itself; those bring no description file."""
    if folder_name == "Proton - Experimental":
        return "proton_experimental"
    if folder_name == "Proton Hotfix":
        return "proton_hotfix"
    match = re.match(r"Proton (\d+)\.(\d+)", folder_name)
    if match:
        return "proton_" + match[1] + (match[2] if match[2] != "0" else "")
    return None


def get_compat_tools() -> dict[str, tuple[str, str]]:
    """Internal name: (name to show, folder)"""
    tools: dict[str, tuple[str, str]] = {}
    tool_dirs = [*SYSTEM_TOOLS_DIRS, os.path.join(get_steam_dir() or "", "compatibilitytools.d")]
    for tool_dir in tool_dirs:
        for path in sorted(glob.glob(os.path.join(glob.escape(tool_dir), "*", "compatibilitytool.vdf"))):
            try:
                root = _parse(_read(path))
                entries = root.children[0].children[0].children
            except (SteamConfigError, IndexError):
                continue
            for entry in entries:
                values = {child.key: child.value or "" for child in entry.children}
                folder = os.path.normpath(os.path.join(os.path.dirname(path), values.get("install_path") or "."))
                tools[entry.key] = (values.get("display_name") or entry.key, folder)
    for steamapps in get_steamapps_dirs():
        for folder in sorted(glob.glob(os.path.join(glob.escape(steamapps), "common", "Proton*"))):
            name = _get_valve_name(os.path.basename(folder))
            if name and os.path.isfile(os.path.join(folder, "proton")):
                tools.setdefault(name, (os.path.basename(folder), folder))
    return tools
