"""Which of gamescope's options Lutris has a setting of its own for.

Everything ends up on one gamescope command line, where the last value wins. An option should therefore
be set in one place only: its own setting if there is one, and 'Custom Settings' if not.
"""

import re
from collections.abc import Collection
from gettext import gettext as _
from typing import Any

from lutris.util import cache_single, system
from lutris.util.flags.catalog import Flag, get_catalog
from lutris.util.flags.curated import GAMESCOPE_SHORT
from lutris.util.flags.values import get_gamescope_option, get_value, is_off
from lutris.util.launch_string import unquote

RESOLUTIONS = {
    "gamescope_output_res": (("-W", "--output-width"), ("-H", "--output-height")),
    "gamescope_game_res": (("-w", "--nested-width"), ("-h", "--nested-height")),
}
# names: (setting, its value, or None if the option has one)
SIMPLE: dict[tuple[str, ...], tuple[str, Any]] = {
    ("-r", "--nested-refresh"): ("gamescope_fps_limiter", None),
    ("-f", "--fullscreen"): ("gamescope_window_mode", "-f"),
    ("-b", "--borderless"): ("gamescope_window_mode", "-b"),
    ("--hdr-enabled",): ("gamescope_hdr", True),
    ("--force-grab-cursor",): ("gamescope_force_grab_cursor", True),
    ("--mangoapp",): ("mangohud", True),
}
SHARPNESS = ("--fsr-sharpness", "--sharpness")
FILTER = ("-F", "--filter")


def _take(tokens: list[str], names: tuple[str, ...], has_value: bool) -> tuple[str | None, list[str]]:
    """The last value of an option, and the tokens without it"""
    value, rest, index = None, [], 0
    while index < len(tokens):
        name, equals, inline = tokens[index].partition("=")
        if name not in names:
            rest.append(tokens[index])
        elif not has_value:
            value = name
        elif equals:
            value = unquote(inline)
        elif index + 1 < len(tokens):
            index += 1
            value = unquote(tokens[index])
        else:
            rest.append(tokens[index])
        index += 1
    return value, rest


@cache_single
def get_gamescope_names() -> set[str]:
    """The options the installed gamescope has."""
    if not system.can_find_executable("gamescope"):
        return set()
    stdout, stderr = system.execute_with_error(["gamescope", "--help"])
    return set(re.findall(r"--[a-z][a-z0-9-]+", stdout + stderr))


def get_flags(names: Collection[str]) -> list[Flag]:
    """The options that are switches and fields on the Game Tools page, of those the installed gamescope has"""
    return [flag for flag in get_catalog().values() if flag.target == "gamescope" and flag.name in names]


def get_arguments(system_config: dict[str, Any], names: Collection[str]) -> list[str]:
    """The command line for those options. Gamescope doesn't start with an option it doesn't know, so others
    are left out."""
    arguments = []
    for flag in get_flags(names):
        value = get_value(flag, system_config)
        if value is not None and not (flag.type == "flag" and is_off(value)):
            arguments += [flag.name] if flag.type == "flag" else [flag.name, value]
    return arguments


def extract(tokens: list[str], names: Collection[str] = ()) -> tuple[dict[str, Any], list[str]]:
    """Take gamescope's options apart into Lutris' settings, and what has to go in Custom Settings. 'names' are
    the options the installed gamescope has."""
    found: dict[str, Any] = {}
    for option, (width_names, height_names) in RESOLUTIONS.items():
        width, rest = _take(tokens, width_names, True)
        height, rest = _take(rest, height_names, True)
        if width and height:  # the setting needs both
            found[option] = "%sx%s" % (width, height)
            tokens = rest
    for spellings, (option, fixed) in SIMPLE.items():
        value, tokens = _take(tokens, spellings, fixed is None)
        if value is not None:
            found[option] = value if fixed is None else fixed
    # FSR Level also selects the FSR filter, so it doesn't fit the sharpness of another one
    sharpness, rest = _take(tokens, SHARPNESS, True)
    scaler_filter, rest = _take(rest, FILTER, True)
    if sharpness and scaler_filter == "fsr":
        found["gamescope_fsr_sharpness"] = sharpness
        tokens = rest
    for flag in get_flags(names):
        value, tokens = _take(tokens, (flag.name, GAMESCOPE_SHORT.get(flag.name, flag.name)), flag.type != "flag")
        if value is not None:
            found[get_gamescope_option(flag.name)] = True if flag.type == "flag" else value
    return found, tokens


def get_filter_warning(_option_key: str, config: Any) -> str | None:
    if config.system_config.get("gamescope_fsr_sharpness"):
        return _("Not used, because 'FSR Level' selects the FSR filter.")
    return None


def get_framerate_warning(_option_key: str, config: Any) -> str | None:
    if config.system_config.get("gamescope_fps_limiter"):
        return _(
            "'Framerate Limiter' sets the refresh rate that this divides, so the result can be lower than either."
        )
    return None
