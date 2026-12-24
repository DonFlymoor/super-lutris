"""Keeps the settings only this fork has out of Lutris' own configuration files, so that Lutris itself can
use the same files: each file has a sidecar next to it for them, like games/foo-123.super.yml for
games/foo-123.yml, system.super.yml and runners/wine.super.yml. Lutris never reads the sidecars.

Settings that the fork shows on pages of their own, but that came out of one of Lutris' own fields (a
variable in the environment table, a tool in the command prefix, a gamescope option in 'Custom Settings'),
go back into that field on saving, so that Lutris keeps them. Those set with the fork's controls stay in
the sidecar, and only this fork uses them.
"""

import os
from typing import Any

from lutris.util import launch_string
from lutris.util.yaml import read_yaml_from_file, write_yaml_to_file

SUFFIX = ".super"
# Lutris 0.5.23's own gamescope settings. The fork's other gamescope_* settings are its own.
STOCK_GAMESCOPE = {
    "gamescope",
    "gamescope_hdr",
    "gamescope_force_grab_cursor",
    "gamescope_output_res",
    "gamescope_game_res",
    "gamescope_window_mode",
    "gamescope_fsr_sharpness",
    "gamescope_fps_limiter",
    "gamescope_flags",
}
# Wine's X11 driver options, which Lutris 0.5.23 doesn't have (wine.X11_DRIVER_OPTIONS)
X11_DRIVER_KEYS = {
    "UseEGL",
    "UseTakeFocus",
    "Managed",
    "Decorated",
    "GrabFullscreen",
    "GrabPointer",
    "UseXRandR",
    "EmulateModeset",
}
# Lutris' own fields that the fork takes settings out of
ENV = "env"
PREFIX = "prefix_command"
GAMESCOPE_FLAGS = "gamescope_flags"
# Lutris' own tool settings that the command prefix can also hold, and their command there
STOCK_TOOLS = {"gamemode": "gamemoderun", "mangohud": "mangohud"}
MISSING = object()  # a setting that wasn't there


def get_path(config_path: str) -> str:
    base, extension = os.path.splitext(config_path)
    return base + SUFFIX + extension


def is_own_key(section: str, key: str) -> bool:
    """Whether a setting is one of the fork's, which Lutris doesn't know"""
    if section == "system":
        return ":" in key or (key.startswith("gamescope_") and key not in STOCK_GAMESCOPE)
    if section == "game":
        return False
    return key in X11_DRIVER_KEYS  # a runner's section


def load(config_path: str) -> dict[str, Any]:
    content = read_yaml_from_file(get_path(config_path))
    return content if isinstance(content, dict) else {}


def merge(level: dict[str, Any], own: dict[str, Any]) -> None:
    """Add the sidecar's settings to those read from Lutris' file"""
    for section, values in own.items():
        if isinstance(values, dict) and values:
            if not isinstance(level.get(section), dict):
                level[section] = {}
            level[section].update(values)


def _fold_back(system: dict[str, Any], origins: dict[str, str], originals: dict[str, Any]) -> dict[str, Any]:
    """Put the settings that came out of Lutris' own fields back into them. GameMode and MangoHud have a
    setting of Lutris' own too: that gets back the value it had before, unless the tool was turned off."""
    from lutris.util.flags.values import get_environment
    from lutris.util.game_tools import TOOLS
    from lutris.util.gamescope_options import get_arguments, get_gamescope_names

    taken = {
        field: {key: system[key] for key, origin in origins.items() if origin == field and key in system}
        for field in (ENV, PREFIX, GAMESCOPE_FLAGS)
    }
    result = {key: value for key, value in system.items() if key not in origins}
    if taken[ENV]:
        result[ENV] = get_environment({ENV: system.get(ENV) or {}, **taken[ENV]})
    if PREFIX in origins.values():
        commands = {**STOCK_TOOLS, **{tool.key: tool.command for tool in TOOLS if tool.command}}
        tools = [commands[key] for key, value in taken[PREFIX].items() if value and key in commands]
        for key in STOCK_TOOLS:
            if origins.get(key) == PREFIX:
                original = originals.get(key, MISSING)
                if not system.get(key):
                    result[key] = system.get(key, False)
                elif original is not MISSING:
                    result[key] = original
        result[PREFIX] = " ".join([*tools, *launch_string.split(system.get(PREFIX) or "")])
    if taken[GAMESCOPE_FLAGS]:
        arguments = get_arguments(taken[GAMESCOPE_FLAGS], get_gamescope_names())
        result[GAMESCOPE_FLAGS] = " ".join([*arguments, *launch_string.split(system.get(GAMESCOPE_FLAGS) or "")])
    return result


def split(
    config: dict[str, Any], origins: dict[str, str], originals: dict[str, Any] | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """What goes into Lutris' file, and what into the sidecar. 'origins' are the settings that came out of
    Lutris' own fields, and the field each came from; 'originals' what those of Lutris' own were before."""
    stock: dict[str, Any] = {}
    own: dict[str, Any] = {}
    for section, values in config.items():
        if not isinstance(values, dict):
            stock[section] = values
            continue
        if section == "system":
            values = _fold_back(values, origins, originals or {})
        stock[section] = {key: value for key, value in values.items() if not is_own_key(section, key)}
        extra = {key: value for key, value in values.items() if is_own_key(section, key)}
        if extra:
            own[section] = extra
    return stock, own


def save(config_path: str, own: dict[str, Any]) -> None:
    """Write the sidecar, or remove it when there is nothing in it"""
    path = get_path(config_path)
    if own:
        write_yaml_to_file(own, path)
    elif os.path.exists(path):
        os.remove(path)


def remove(config_path: str) -> None:
    save(config_path, {})


def rename(old_path: str, new_path: str) -> None:
    if os.path.exists(get_path(old_path)):
        os.rename(get_path(old_path), get_path(new_path))


def duplicate(source_path: str, new_path: str) -> None:
    if os.path.exists(get_path(source_path)):
        with open(get_path(source_path), "rb") as source, open(get_path(new_path), "wb") as target:
            target.write(source.read())
