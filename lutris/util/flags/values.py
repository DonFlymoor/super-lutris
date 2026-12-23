"""Reads and writes flags in the system options.

Each flag has an option of its own, like the ones Lutris already had. The 'Environment variables' table is for what
has none; split_env() takes the others out of it. get_environment() makes the game's variables from both. Some hold
several settings, like DXVK_CONFIG; those are taken apart and put together here.
"""

from typing import Any

from lutris.util.flags.catalog import Flag, get_catalog
from lutris.util.flags.curated import RUNNER_OPTIONS
from lutris.util.game_tools import TOOL_LAYERS

# target: (variable, separator between settings, what to put between name and value)
PACKED = {
    "dxvk": ("DXVK_CONFIG", ";", " = "),
    "vkd3d": ("VKD3D_CONFIG", ",", "="),
    "wined3d": ("WINE_D3D_CONFIG", ",", "="),
    "mangohud": ("MANGOHUD_CONFIG", ",", "="),
}
Settings = list[tuple[str, str | None]]


def _unpack(target: str, text: str) -> Settings:
    items = []
    for item in text.split(PACKED[target][1]):
        if item.strip():
            name, equals, value = item.partition("=")
            items.append((name.strip(), value.strip() if equals else None))
    return items


def _pack(target: str, items: Settings) -> str:
    _variable, separator, equals = PACKED[target]
    if target == "mangohud" and items and items[0][0] != "read_cfg":
        # Without this MangoHud ignores the user's MangoHud.conf
        items = [("read_cfg", None), *(item for item in items if item[0] != "read_cfg")]
    return separator.join(name if value is None else name + equals + value for name, value in items)


def get_gamescope_option(name: str) -> str:
    """The system option for one of gamescope's, named like Lutris' own: --adaptive-sync is
    gamescope_adaptive_sync"""
    return "gamescope_" + name.lstrip("-").replace("-", "_")


def get_option(flag: Flag) -> str:
    return get_gamescope_option(flag.name) if flag.target == "gamescope" else flag.key


def get_value(flag: Flag, system_config: dict[str, Any]) -> str | None:
    """The flag's value, or None if it isn't set. Flags without a value of their own have '1'."""
    value = system_config.get(get_option(flag))
    if isinstance(value, bool):
        return "1" if value else "0"
    return str(value) if value else None


def set_value(flag: Flag, raw_system_config: dict[str, Any], value: str | None) -> None:
    """Set or, with None, remove a flag. Follow this with update_cascaded_config()."""
    if value is None:
        raw_system_config.pop(get_option(flag), None)
    else:
        raw_system_config[get_option(flag)] = not is_off(value) if flag.type == "flag" else value


def split_env(env: dict[str, Any], runner: str | None, tools_only: bool = False) -> tuple[dict[str, Any], dict]:
    """The options for the variables that have a control, and the other variables. 'tools_only' is for the
    runner's and global options, which have the Game Tools page but no Flags page."""

    def has_control(key: str) -> bool:
        flag = get_catalog().get(key)
        if not flag or flag.layer in TOOL_LAYERS:
            return bool(flag)
        return not tools_only and (flag.name not in RUNNER_OPTIONS or runner == "steam")

    options: dict[str, Any] = {}
    others: dict[str, Any] = {}
    targets = {variable: target for target, (variable, _separator, _equals) in PACKED.items()}
    for name, value in env.items():
        target = targets.get(name)
        if target:
            items = _unpack(target, str(value or ""))
            if target == "mangohud" and ("read_cfg", None) not in items:
                others[name] = value  # it replaces MangoHud.conf, and the options add to that
                continue
            own = [item for item in items if has_control(f"{target}:{item[0]}")]
            options.update({f"{target}:{key}": True if setting is None else setting for key, setting in own})
            items = [item for item in items if item not in own]
            if items and items != [("read_cfg", None)]:
                others[name] = _pack(target, items)
        elif value not in (None, "") and has_control("env:" + name):
            options["env:" + name] = str(value)
        else:
            others[name] = value
    return options, others


def get_environment(system_config: dict[str, Any]) -> dict[str, str]:
    """The variables for the game, from the table and the options"""
    env = {name: value for name, value in (system_config.get("env") or {}).items() if name}
    packed: dict[str, Settings] = {}
    for key, value in system_config.items():
        flag = get_catalog().get(key) if ":" in key else None
        if not flag or value in (None, False, ""):
            continue
        if flag.target in PACKED:
            packed.setdefault(flag.target, []).append((flag.name, None if value is True else str(value)))
        else:
            env[flag.name] = "1" if value is True else str(value)
    for target, items in packed.items():
        variable, names = PACKED[target][0], {name for name, _value in items}
        others = [item for item in _unpack(target, str(env.get(variable) or "")) if item[0] not in names]
        env[variable] = _pack(target, others + items)
    return env


OFF_VALUES = {"", "0", "false", "off", "no"}


def is_off(value: str) -> bool:
    return value.strip().lower() in OFF_VALUES


def get_switch_values(flag: Flag) -> tuple[str, str] | None:
    """What a flag that is either on or off is set to for that, or None if it takes other values"""
    names = {value for _label, value in flag.choices}
    if {"ON", "OFF"} <= names <= {"ON", "OFF", "DEFAULT"}:
        return "ON", "OFF"
    if flag.type == "bool" and not flag.choices:
        return ("True", "False") if flag.target == "dxvk" else ("1", "0")
    return ("1", "0") if flag.type == "flag" else None
