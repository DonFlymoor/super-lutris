"""A launcher in front of Steam games, so that their options can change while Steam is running.

Steam keeps its settings in memory and overwrites them when it closes, so its launch options can only be
changed while it is closed. Lutris therefore writes them once, as a call to a small script it owns:
    '.../steam-launch/launch' APPID %command%
and the script reads the game's options from a file next to it, which Lutris can rewrite at any time.

Both files are in Lutris' configuration folder. The script is copied there, rather than installed with the
package, so that it works the same however Lutris was installed, and games still start without Lutris.
"""

import os
import shlex
import stat
from importlib import resources

from lutris import settings
from lutris.util import launch_string
from lutris.util.launch_string import DLL_OVERRIDES, LaunchString
from lutris.util.steam.config import get_steam_dir

FOLDER = "steam-launch"
WRAPPER = "launch"
HEADER = (
    "# Written by Lutris for Steam app %s: the options Lutris hands to the game.\n"
    "# Lutris rewrites this file; change the game's options in Lutris instead.\n"
)


def get_folder() -> str:
    return os.path.join(settings.CONFIG_DIR, FOLDER)


def get_wrapper_path() -> str:
    return os.path.join(get_folder(), WRAPPER)


def get_options_path(appid: str) -> str:
    return os.path.join(get_folder(), "%s.sh" % appid)


def is_supported() -> bool:
    """Flatpak's Steam can't see Lutris' configuration folder, so the options have to go into Steam itself"""
    return "/.var/app/com.valvesoftware.Steam/" not in (get_steam_dir() or "")


def get_wrapper_text() -> str:
    return resources.files("lutris.util.steam").joinpath("launch_wrapper.sh").read_text(encoding="utf-8")


def _write(path: str, text: str, mode: int) -> None:
    """Replace the file in one step, so that a game starting meanwhile never reads half of it"""
    try:
        with open(path, encoding="utf-8") as current:
            if current.read() == text and stat.S_IMODE(os.stat(path).st_mode) == mode:
                return
    except (OSError, UnicodeDecodeError):
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp_path = path + ".lutris-tmp"
    with open(temp_path, "w", encoding="utf-8") as temp_file:
        temp_file.write(text)
    os.chmod(temp_path, mode)
    os.replace(temp_path, path)


def install_wrapper() -> None:
    _write(get_wrapper_path(), get_wrapper_text(), 0o755)


def get_token(appid: str) -> LaunchString:
    """What goes into Steam's launch options"""
    return LaunchString([], [shlex.quote(get_wrapper_path()), appid], [])


def render_options(appid: str, additions: LaunchString) -> str:
    """The script fragment that adds these options to the command Steam gives the launcher.

    The pieces are already in shell syntax, the way they would be written in Steam's launch options, and
    the fragment is read by a shell too, so they mean the same in both.
    """
    lines = [HEADER % appid]
    for token in additions.env:
        name, _equals, value = token.partition("=")
        if name == DLL_OVERRIDES:  # added to those set in Steam, as Lutris does in Steam's options
            value = shlex.quote(launch_string.unquote(value))
            lines.append('%s="${%s:+$%s;}"%s; export %s\n' % (name, name, name, value, name))
        else:
            lines.append("export %s\n" % token)
    if additions.wrapper or additions.args:
        lines.append("set -- %s\n" % " ".join([*additions.wrapper, '"$@"', *additions.args]))
    return "".join(lines)


def write_options(appid: str, additions: LaunchString) -> None:
    """Write what the launcher adds; nothing to add removes the file, which makes the launcher change nothing"""
    install_wrapper()
    if additions.env or additions.wrapper or additions.args:
        _write(get_options_path(appid), render_options(appid, additions), 0o644)
    else:
        remove_options(appid)


def remove_options(appid: str) -> None:
    if os.path.exists(get_options_path(appid)):
        os.remove(get_options_path(appid))
