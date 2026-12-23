"""Reads and writes flags in the system options.

Variables are in the 'Environment variables' table, where they reach the game the way they always did. Some hold
several settings, like DXVK_CONFIG; those are taken apart and put together here. Each of gamescope's options has a
system option, like the ones Lutris already had, and get_gamescope_args() passes them on.
"""

from typing import Any

from lutris.util.flags.catalog import Flag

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


def get_value(flag: Flag, system_config: dict[str, Any]) -> str | None:
    """The flag's value, or None if it isn't set. Flags without a value of their own have '1'."""
    if flag.target == "gamescope":
        value = system_config.get(get_gamescope_option(flag.name))
        if isinstance(value, bool):
            return "1" if value else "0"
        return str(value) if value else None
    env = system_config.get("env") or {}
    if flag.target in PACKED:
        for name, value in _unpack(flag.target, str(env.get(PACKED[flag.target][0]) or "")):
            if name == flag.name:
                return "1" if value is None else value
        return None
    value = env.get(flag.name)
    return None if value is None else str(value)


def set_value(flag: Flag, system_config: dict[str, Any], raw_system_config: dict[str, Any], value: str | None) -> None:
    """Set or, with None, remove a flag. 'system_config' has the values from all levels, and
    'raw_system_config' is the level to change. Follow this with update_cascaded_config()."""
    if flag.target == "gamescope":
        option = get_gamescope_option(flag.name)
        if value is None:
            raw_system_config.pop(option, None)
        else:
            raw_system_config[option] = not is_off(value) if flag.type == "flag" else value
        return

    env = dict(raw_system_config.get("env") or {})
    if flag.target in PACKED:
        variable = PACKED[flag.target][0]
        text = str((system_config.get("env") or {}).get(variable) or "")
        items = [item for item in _unpack(flag.target, text) if item[0] != flag.name]
        if value is not None:
            items.append((flag.name, None if flag.type == "flag" else value))
        if items == [("read_cfg", None)]:
            items = []
        _set_or_remove(env, variable, _pack(flag.target, items))
    else:
        _set_or_remove(env, flag.name, value)
    _set_or_remove(raw_system_config, "env", env)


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


def _set_or_remove(config: dict[str, Any], key: str, value: Any) -> None:
    if value:
        config[key] = value
    else:
        config.pop(key, None)
