"""Hands the options a game has in Lutris to Steam, for games that Steam starts itself.

What the user typed in Steam is kept. To be able to take back what Lutris added, that is remembered in
the game's extended configuration, under 'steam':
    manage: whether Lutris sets the launch options
    compat_tool: the tool to use; missing if Lutris leaves it alone
    applied: what Lutris last added to the launch options
    pending: true when it couldn't be written yet, because Steam was running
"""

import shlex
from typing import Any

from lutris.config import LutrisConfig
from lutris.runner_interpreter import get_gamescope_args, get_mangohud_conf
from lutris.util import extended_config, launch_string, system
from lutris.util.flags.values import get_environment
from lutris.util.game_tools import get_wrappers
from lutris.util.launch_args import quote_env
from lutris.util.launch_string import DLL_OVERRIDES, LaunchString
from lutris.util.linux import LINUX_SYSTEM
from lutris.util.reshade import get_dll_overrides
from lutris.util.steam import launch_settings


def is_managed(extended: dict[str, Any]) -> bool:
    return bool((extended.get("steam") or {}).get("manage"))


def adds_options(config: LutrisConfig) -> bool:
    return is_managed(config.extended) or bool(get_dll_overrides(config))


def needs_apply(config: LutrisConfig) -> bool:
    """Whether the launch has to hand options to Steam: those Lutris adds, or a change that waited for Steam
    to be closed, which can also be taking back what Lutris added"""
    return adds_options(config) or bool((config.extended.get("steam") or {}).get("pending"))


def get_lutris_options(config: LutrisConfig) -> LaunchString:
    """The game's options in Lutris, as launch options for Steam. ReShade needs its DLL override in any case."""
    system_config = config.system_config
    env = get_environment(system_config) if is_managed(config.extended) else {}
    overrides = ["%s=%s" % item for item in get_dll_overrides(config).items()]
    if overrides:
        env[DLL_OVERRIDES] = ";".join(filter(None, [env.get(DLL_OVERRIDES), *overrides]))
    if not is_managed(config.extended):
        return LaunchString(quote_env(env))
    command = [launch_string.COMMAND]
    mangohud, _mangohud_env = get_mangohud_conf(system_config)
    command = (mangohud or []) + command
    command = shlex.split(system_config.get("prefix_command") or "") + get_wrappers(system_config) + command
    if system_config.get("gamemode") and LINUX_SYSTEM.gamemode_available():
        command.insert(0, "gamemoderun")
    if system_config.get("gamescope") and system.can_find_executable("gamescope"):
        command = get_gamescope_args(command, system_config)
        if system_config.get("gamescope_hdr"):
            env.setdefault("DXVK_HDR", "1")
    wrapper = [shlex.quote(token) for token in command[:-1]]
    return LaunchString(quote_env(env), wrapper, launch_string.split(config.game_config.get("args") or ""))


def get_own_options(config: LutrisConfig, current: str) -> LaunchString:
    """The part of Steam's launch options that isn't Lutris'"""
    applied = (config.extended.get("steam") or {}).get("applied") or ""
    return launch_string.without(launch_string.parse(current), launch_string.parse(applied))


def get_wanted_options(config: LutrisConfig, current: str) -> str:
    own = get_own_options(config, current)
    if not adds_options(config):
        return str(own)
    return str(launch_string.merge(own, get_additions(config, current)))


def get_additions(config: LutrisConfig, current: str) -> LaunchString:
    return launch_string.get_additions(get_own_options(config, current), get_lutris_options(config))


def apply(appid: str, config: LutrisConfig, steam_is_running: bool) -> None:
    """Write to Steam's settings what the game's configuration asks for. Raises SteamRunningError, and
    leaves it for the next start, if something has to change while Steam is running."""
    steam = dict(config.extended.get("steam") or {})
    if not steam and not adds_options(config):
        return  # never touched
    current = launch_settings.get_launch_options(appid)
    touches_options = adds_options(config) or steam.get("applied")
    wanted = get_wanted_options(config, current) if touches_options else None
    applied = str(get_additions(config, current)) if adds_options(config) else ""
    try:
        launch_settings.save(appid, wanted, steam.get("compat_tool"), steam_is_running)
    except launch_settings.SteamRunningError:
        steam["pending"] = True
        raise
    else:
        steam.pop("pending", None)
        steam["applied"] = applied
        steam = {key: value for key, value in steam.items() if value or key == "compat_tool"}
    finally:
        config.extended["steam"] = steam
        if config.game_config_id:
            extended_config.save(config.game_config_id, config.extended)
